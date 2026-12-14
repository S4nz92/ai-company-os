from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..database.models import Agent, Document, FinanceEntry, LLMCall, Message, Project, Task
from ..security.audit import audit


def next_code(db: Session) -> str:
    n = (db.scalar(select(func.count()).select_from(Project)) or 0) + 1
    code = f"PRJ-{n:04d}"
    while db.scalar(select(Project.id).where(Project.code == code)):
        n += 1
        code = f"PRJ-{n:04d}"
    return code


def create_project(
    db: Session, name: str, *, description: str = "", objectives: list[str] | None = None, owner: Agent | None = None, priority: str = "medium",
    target_days: int | None = None, budget: float = 0.0, kind: str = "internal", client_id: str | None = None, workflow_key: str | None = None,
    risks: list[dict] | None = None, context: dict[str, Any] | None = None, created_by: str = "system", status: str = "active",
    actor_type: str = "system", actor_id: str | None = None,
) -> Project:
    p = Project(
        code=next_code(db), name=name, description=description, objectives=objectives or [], owner_agent_id=owner.id if owner else None,
        department_id=owner.department_id if owner else None, priority=priority, start_date=utcnow().date(),
        target_date=(utcnow() + dt.timedelta(days=target_days)).date() if target_days else None, budget=budget, kind=kind, client_id=client_id,
        workflow_key=workflow_key, risks=risks or [], context=context or {}, created_by=created_by, status=status,
    )
    db.add(p)
    db.flush()
    audit(db, actor_type, actor_id, "project.created", "project", p.id, {"code": p.code, "name": name, "kind": kind})
    return p


def progress(db: Session, project_id: str) -> dict:
    rows = db.execute(select(Task.status, func.count()).where(Task.project_id == project_id, Task.kind != "approval_gate").group_by(Task.status)).all()
    by = {s: c for s, c in rows}
    # una tarea rechazada con corrección completada cuenta como resuelta (se descuenta del total de pendientes)
    total = sum(by.values())
    rejected_resolved = 0
    for t in db.scalars(select(Task).where(Task.project_id == project_id, Task.status == "rejected")):
        from ..tasks.service import dependency_satisfied

        if dependency_satisfied(db, t):
            rejected_resolved += 1
    done = by.get("completed", 0) + rejected_resolved
    effective_total = total - rejected_resolved + rejected_resolved  # el original resuelto cuenta como hecho
    pct = round(100 * done / effective_total) if effective_total else 0
    return {"total": total, "by_status": by, "done": done, "percent": min(pct, 100)}


def spent(db: Session, project_id: str) -> dict:
    ai = db.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).join(Task, Task.id == LLMCall.task_id).where(Task.project_id == project_id)) or 0.0
    exp = db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.project_id == project_id, FinanceEntry.kind == "expense")) or 0.0
    inc = db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.project_id == project_id, FinanceEntry.kind == "income")) or 0.0
    return {"ai_cost_usd": round(ai, 4), "expenses": round(exp, 2), "income": round(inc, 2)}


def check_completion(db: Session, project: Project) -> bool:
    if project.status in ("completed", "cancelled"):
        return False
    tasks = db.scalars(select(Task).where(Task.project_id == project.id)).all()
    if not tasks:
        return False
    from ..tasks.service import dependency_satisfied

    if all(t.status == "cancelled" or dependency_satisfied(db, t) for t in tasks):
        project.status = "completed"
        project.closed_at = utcnow()
        audit(db, "system", None, "project.completed", "project", project.id, {"code": project.code})
        docs = db.scalar(select(func.count()).select_from(Document).where(Document.project_id == project.id, Document.deleted.is_(False))) or 0
        db.add(Message(
            project_id=project.id, sender_type="system", recipient_user=True, type="notification", priority="high",
            subject=f"Proyecto completado: {project.name}",
            content=f"Todas las tareas de {project.code} están completadas y validadas por Calidad. Entregables en el repositorio documental: {docs}.",
        ))
        return True
    return False
