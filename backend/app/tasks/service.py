"""Máquina de estados de tareas, dependencias, evidencias y correcciones."""
from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.logging import get_correlation_id
from ..database.base import utcnow
from ..database.models import Agent, Evidence, Project, Task, TaskDependency, TaskEvent
from ..security.audit import audit
from .criteria import merge_criteria

STATUSES = ("pending", "assigned", "in_execution", "in_review", "requires_approval", "blocked", "completed", "rejected", "cancelled")
ALLOWED: dict[str, set[str]] = {
    "pending": {"assigned", "blocked", "cancelled"},
    "assigned": {"in_execution", "blocked", "cancelled", "pending"},
    "in_execution": {"in_review", "requires_approval", "blocked", "assigned", "cancelled"},
    "in_review": {"completed", "rejected", "blocked", "assigned", "cancelled"},
    "requires_approval": {"assigned", "rejected", "cancelled", "blocked"},
    "blocked": {"assigned", "pending", "cancelled"},
    "rejected": {"assigned", "cancelled", "completed"},
    "completed": set(),
    "cancelled": set(),
}
PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class TaskError(Exception):
    pass


def record_event(db: Session, task: Task, event: str, actor_type: str = "system", actor_id: str | None = None, data: dict | None = None) -> None:
    db.add(TaskEvent(task_id=task.id, actor_type=actor_type, actor_id=actor_id, event=event, data=data or {}, correlation_id=get_correlation_id()))


def add_evidence(db: Session, task_id: str, kind: str, summary: str, ref_type: str | None = None, ref_id: str | None = None, data: dict | None = None) -> Evidence:
    ev = Evidence(task_id=task_id, kind=kind, summary=summary[:500], ref_type=ref_type, ref_id=ref_id, data=data or {})
    db.add(ev)
    db.flush()
    return ev


def evidence_count(db: Session, task_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Evidence).where(Evidence.task_id == task_id)) or 0


def transition(db: Session, task: Task, new: str, actor_type: str = "system", actor_id: str | None = None, reason: str = "") -> Task:
    old = task.status
    if new == old:
        return task
    if new not in ALLOWED.get(old, set()):
        raise TaskError(f"Transición no permitida: {old} → {new}")
    if new == "completed":
        v = task.validation or {}
        if not v.get("passed") or evidence_count(db, task.id) == 0:
            raise TaskError("Una tarea solo puede completarse con validación superada y evidencias registradas")
    now = utcnow()
    task.status = new
    if new == "in_execution" and not task.started_at:
        task.started_at = now
    if new == "completed":
        task.completed_at = now
    if new in ("assigned", "pending", "blocked", "requires_approval", "in_review", "rejected", "completed", "cancelled"):
        task.locked_by = None
        task.locked_at = None
    record_event(db, task, f"status:{new}", actor_type, actor_id, {"from": old, "reason": reason})
    audit(db, actor_type, actor_id, "task.transition", "task", task.id, {"from": old, "to": new, "reason": reason})
    db.flush()
    if new == "completed":
        from ..orchestration.hooks import on_task_completed

        on_task_completed(db, task)
    return task


def create_task(
    db: Session,
    project: Project,
    title: str,
    *,
    description: str = "",
    assignee: Agent | None = None,
    depends_on: list[str] | None = None,
    requirements: list[str] | None = None,
    acceptance_criteria: list[dict] | None = None,
    deliverable_type: str | None = None,
    kind: str = "work",
    priority: str = "medium",
    due_days: int | None = None,
    creator_type: str = "system",
    creator_id: str | None = None,
    delegated_by: Agent | None = None,
    parent_task_id: str | None = None,
    step_key: str | None = None,
    context: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
    correction_round: int = 0,
) -> Task:
    if idempotency_key:
        existing = db.scalar(select(Task).where(Task.idempotency_key == idempotency_key))
        if existing:
            return existing  # prevención de duplicados
    for dep_id in depends_on or []:
        if db.get(Task, dep_id) is None:
            raise TaskError(f"Dependencia inexistente: {dep_id}")
    t = Task(
        project_id=project.id, department_id=assignee.department_id if assignee else None, assignee_agent_id=assignee.id if assignee else None,
        creator_type=creator_type, creator_id=creator_id, delegated_by_agent_id=delegated_by.id if delegated_by else None,
        parent_task_id=parent_task_id, kind=kind, step_key=step_key, title=title[:300], description=description,
        requirements=requirements or [], acceptance_criteria=merge_criteria(deliverable_type, kind, acceptance_criteria),
        deliverable_type=deliverable_type, priority=priority if priority in PRIORITY_ORDER else "medium", status="pending",
        due_date=utcnow() + dt.timedelta(days=due_days) if due_days else None, context=context or {}, idempotency_key=idempotency_key,
        max_attempts=max_attempts, correction_round=correction_round,
    )
    db.add(t)
    db.flush()
    for dep_id in dict.fromkeys(depends_on or []):
        db.add(TaskDependency(task_id=t.id, depends_on_id=dep_id))
    db.flush()
    record_event(db, t, "created", creator_type, creator_id, {"assignee": assignee.key if assignee else None, "depends_on": depends_on or []})
    audit(db, creator_type, creator_id, "task.created", "task", t.id, {"title": t.title, "project_id": project.id, "assignee": assignee.key if assignee else None,
                                                                          "delegated_by": delegated_by.key if delegated_by else None})
    return t


def dependencies(db: Session, task_id: str) -> list[Task]:
    ids = db.scalars(select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task_id)).all()
    return [db.get(Task, i) for i in ids]  # type: ignore[misc]


def correction_chain(db: Session, task: Task) -> list[Task]:
    return list(db.scalars(select(Task).where(Task.parent_task_id == task.id, Task.kind == "correction").order_by(Task.created_at)))


def effective_task(db: Session, task: Task) -> Task:
    """Última versión válida de una tarea (si fue rechazada y corregida, su corrección)."""
    cur = task
    while cur.status == "rejected":
        chain = correction_chain(db, cur)
        if not chain:
            break
        cur = chain[-1]
    return cur


def dependency_satisfied(db: Session, dep: Task) -> bool:
    if dep.status == "completed":
        return True
    if dep.status == "rejected":
        eff = effective_task(db, dep)
        return eff is not dep and eff.status == "completed"
    return False


def dependency_dead(db: Session, dep: Task) -> bool:
    if dep.status == "cancelled":
        return True
    if dep.status == "rejected":
        eff = effective_task(db, dep)
        return eff is dep or eff.status in ("cancelled",) or (eff.status == "rejected" and not correction_chain(db, eff))
    return False


def promote_ready(db: Session) -> int:
    """pending→assigned si hay responsable y dependencias satisfechas; pending→blocked si una dependencia murió."""
    n = 0
    for t in db.scalars(select(Task).where(Task.status == "pending")).all():
        if not t.assignee_agent_id:
            continue
        deps = dependencies(db, t.id)
        if any(dependency_dead(db, d) for d in deps):
            t.last_error = "Una dependencia fue cancelada o rechazada definitivamente"
            transition(db, t, "blocked", "system", None, t.last_error)
            n += 1
        elif all(dependency_satisfied(db, d) for d in deps):
            transition(db, t, "assigned", "system", None, "Dependencias satisfechas")
            n += 1
    return n


def open_delegated_children(db: Session, task: Task) -> int:
    return db.scalar(
        select(func.count()).select_from(Task).where(
            Task.parent_task_id == task.id, Task.delegated_by_agent_id.is_not(None), Task.status.notin_(("completed", "cancelled"))
        )
    ) or 0


def create_correction(db: Session, task: Task, failures: list[str]) -> Task | None:
    from ..core.config import get_settings

    if task.correction_round + 1 > get_settings().max_correction_rounds:
        return None
    project = db.get(Project, task.project_id)
    assert project is not None
    assignee = db.get(Agent, task.assignee_agent_id) if task.assignee_agent_id else None
    base_title = task.title.split("] ", 1)[1] if task.title.startswith("[Corrección") else task.title
    base_kind = (task.context or {}).get("base_kind") or task.kind
    corr = create_task(
        db, project, f"[Corrección {task.correction_round + 1}] {base_title}",
        description=f"Corrige la tarea rechazada por Calidad.\n\nFallos detectados:\n" + "\n".join(f"- {f}" for f in failures) + f"\n\nTarea original: {task.description}",
        assignee=assignee, requirements=task.requirements, acceptance_criteria=task.acceptance_criteria, deliverable_type=task.deliverable_type,
        kind="correction", priority="high", creator_type="system", parent_task_id=task.id, step_key=task.step_key,
        context={**(task.context or {}), "failures": failures, "original_task_id": task.id, "base_kind": base_kind}, correction_round=task.correction_round + 1,
        max_attempts=task.max_attempts,
    )
    corr.feedback = [{"from": "quality", "text": f, "ts": utcnow().isoformat()} for f in failures]
    return corr


def task_view_counts(db: Session) -> dict[str, int]:
    rows = db.execute(select(Task.status, func.count()).group_by(Task.status)).all()
    return {s: c for s, c in rows}
