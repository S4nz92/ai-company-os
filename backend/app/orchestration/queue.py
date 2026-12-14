"""Cola de ejecución respaldada por base de datos: reclamación atómica, bloqueos, reintentos con backoff y recuperación."""
from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..database.base import utcnow
from ..database.models import Agent, Alert, Message, ResourceLock, Task
from ..security.audit import audit
from ..tasks import service as ts

log = logging.getLogger("aicos.queue")
PRIO = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _lock_agent(db: Session, agent_id: str, holder: str, ttl: int = 600) -> bool:
    """Un agente ejecuta una sola tarea a la vez (bloqueo exclusivo por PK)."""
    db.execute(ResourceLock.__table__.delete().where(ResourceLock.resource_key == f"agent:{agent_id}", ResourceLock.expires_at < utcnow()))
    db.add(ResourceLock(resource_key=f"agent:{agent_id}", holder=holder, expires_at=utcnow() + dt.timedelta(seconds=ttl)))
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def release_agent(db: Session, agent_id: str, holder: str | None = None) -> None:
    q = ResourceLock.__table__.delete().where(ResourceLock.resource_key == f"agent:{agent_id}")
    if holder:
        q = q.where(ResourceLock.holder == holder)
    db.execute(q)
    db.commit()


def claim_next(db: Session, worker_id: str) -> Task | None:
    now = utcnow()
    cands = db.scalars(select(Task).where(Task.status == "assigned", (Task.next_attempt_at.is_(None)) | (Task.next_attempt_at <= now))).all()
    cands = sorted(cands, key=lambda t: (PRIO.get(t.priority, 2), t.created_at))
    for t in cands:
        agent = db.get(Agent, t.assignee_agent_id) if t.assignee_agent_id else None
        if not agent or not agent.enabled:
            continue
        if not _lock_agent(db, agent.id, worker_id):
            continue
        res = db.execute(
            update(Task).where(Task.id == t.id, Task.status == "assigned").values(status="in_execution", locked_by=worker_id, locked_at=now, heartbeat_at=now, attempts=Task.attempts + 1,
                                                                                    started_at=t.started_at or now, last_error=None)
        )
        db.commit()
        if res.rowcount != 1:  # otro worker la reclamó primero: sin ejecuciones duplicadas
            release_agent(db, agent.id, worker_id)
            continue
        db.refresh(t)
        agent.status, agent.current_task_id, agent.last_active_at = "working", t.id, now
        ts.record_event(db, t, "claimed", "system", None, {"worker": worker_id, "attempt": t.attempts})
        db.commit()
        return t
    return None


def claim_review(db: Session, worker_id: str) -> Task | None:
    from ..quality.service import pick_reviewer

    for t in db.scalars(select(Task).where(Task.status == "in_review", Task.review_locked_by.is_(None)).order_by(Task.created_at)).all():
        if ts.open_delegated_children(db, t):
            continue  # el delegante responde de sus subtareas: no se revisa hasta que estén completas
        if pick_reviewer(db, t) is None:
            continue
        res = db.execute(update(Task).where(Task.id == t.id, Task.status == "in_review", Task.review_locked_by.is_(None)).values(review_locked_by=worker_id, review_heartbeat_at=utcnow()))
        db.commit()
        if res.rowcount == 1:
            db.refresh(t)
            return t
    return None


def finish_agent(db: Session, agent_id: str, status: str = "idle") -> None:
    a = db.get(Agent, agent_id)
    if a:
        a.status, a.current_task_id, a.last_active_at = status, None, utcnow()
    release_agent(db, agent_id)


def handle_failure(db: Session, task: Task, error: str, *, fatal: bool = False) -> None:
    """Reintento con backoff exponencial; al agotar intentos, bloquea, alerta y avisa."""
    s = get_settings()
    db.rollback()
    task = db.get(Task, task.id)  # type: ignore[assignment]
    task.last_error = error[:1000]
    if not fatal and task.attempts < task.max_attempts:
        task.next_attempt_at = utcnow() + dt.timedelta(seconds=s.retry_base_seconds * (2 ** (task.attempts - 1)))
        ts.transition(db, task, "assigned", "system", None, f"Reintento tras error: {error[:200]}")
    else:
        ts.transition(db, task, "blocked", "system", None, f"Bloqueada: {error[:200]}")
        db.add(Alert(kind="task_blocked", severity="critical", message=f"Tarea bloqueada: {task.title} — {error[:200]}", entity_type="task", entity_id=task.id, dedupe_key=f"task_blocked:{task.id}"))
        from ..core.notify import notify_owner

        notify_owner(f"⛔ Tarea bloqueada: {task.title}\n{error[:300]}")
        db.add(Message(project_id=task.project_id, task_id=task.id, sender_type="system", recipient_user=True, type="blocker", priority="high", subject=f"Bloqueo: {task.title}", content=error[:1000]))
    audit(db, "system", None, "task.failure", "task", task.id, {"error": error[:300], "attempts": task.attempts, "fatal": fatal}, "error")
    db.commit()


def recover_stale(db: Session) -> int:
    """Recupera tareas cuyo worker murió: vuelven a 'assigned' y reanudan desde el último checkpoint."""
    s = get_settings()
    cutoff = utcnow() - dt.timedelta(seconds=s.task_stale_seconds)
    n = 0
    for t in db.scalars(select(Task).where(Task.status == "in_execution", Task.heartbeat_at < cutoff)).all():
        ag = t.assignee_agent_id
        if t.attempts >= t.max_attempts:
            handle_failure(db, t, "Worker no respondió y se agotaron los intentos", fatal=True)
        else:
            ts.transition(db, t, "assigned", "system", None, "Recuperada tras inactividad del worker (se reanuda desde el último checkpoint)")
            t.next_attempt_at = None
        if ag:
            finish_agent(db, ag)
        n += 1
    for t in db.scalars(select(Task).where(Task.status == "in_review", Task.review_locked_by.is_not(None), Task.review_heartbeat_at < cutoff)).all():
        t.review_locked_by = None
        n += 1
    db.execute(ResourceLock.__table__.delete().where(ResourceLock.expires_at < utcnow()))
    db.commit()
    return n
