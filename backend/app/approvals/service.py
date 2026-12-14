"""Resolución humana de aprobaciones: aprobar, rechazar, pedir cambios, revocar, caducar."""
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..database.models import Approval, Message, Task, User
from ..security.audit import audit


class ApprovalError(Exception):
    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


def _authority(user: User, approval: Approval) -> None:
    if approval.level >= 3 and user.role != "owner":
        raise ApprovalError("Las acciones de nivel 3 solo puede autorizarlas el propietario", 403)
    if user.role not in ("owner", "admin"):
        raise ApprovalError("No tienes autoridad para resolver aprobaciones", 403)


def expire_due(db: Session) -> int:
    now = utcnow()
    due = db.scalars(select(Approval).where(Approval.status.in_(("pending", "approved")), Approval.expires_at <= now)).all()
    for ap in due:
        was = ap.status
        ap.status = "expired"
        audit(db, "system", None, "approval.expired", "approval", ap.id, {"was": was})
        _on_closed(db, ap, "expired")
    return len(due)


def _on_closed(db: Session, ap: Approval, outcome: str, note: str | None = None) -> None:
    """Efectos sobre la tarea vinculada cuando una aprobación pendiente se cierra sin ejecutarse."""
    if not ap.task_id:
        return
    task = db.get(Task, ap.task_id)
    if not task or task.status != "requires_approval":
        return
    from ..tasks import service as ts

    if outcome == "approved":
        ts.transition(db, task, "assigned", "system", None, "Aprobación concedida; se reanuda la tarea")
        task.next_attempt_at = None
    elif outcome == "changes_requested":
        task.feedback = [*(task.feedback or []), {"from": "owner", "text": note or "Se solicitan cambios", "ts": utcnow().isoformat()}]
        task.checkpoint = {**(task.checkpoint or {}), "pending": None}
        ts.transition(db, task, "assigned", "system", None, "Cambios solicitados por el propietario")
    elif outcome in ("rejected", "revoked", "expired"):
        task.last_error = f"Aprobación {outcome}: {note or ''}".strip()
        task.checkpoint = {**(task.checkpoint or {}), "pending": None}
        ts.transition(db, task, "rejected", "system", None, f"Aprobación {outcome}")
    db.add(Message(project_id=task.project_id, task_id=task.id, sender_type="system", recipient_agent_id=task.assignee_agent_id,
                   type="resolution", subject=f"Aprobación {outcome}", content=note or "", priority="high"))


def resolve(db: Session, user: User, approval_id: str, decision: str, note: str | None = None) -> Approval:
    ap = db.get(Approval, approval_id)
    if not ap:
        raise ApprovalError("Aprobación no encontrada", 404)
    _authority(user, ap)
    now = utcnow()
    if decision == "revoke":
        if ap.status != "approved":
            raise ApprovalError("Solo se pueden revocar aprobaciones concedidas y aún no consumidas", 409)
        ap.status, ap.resolution_note, ap.resolved_at, ap.approver_user_id = "revoked", note, now, user.id
        audit(db, "user", user.id, "approval.revoked", "approval", ap.id, {"note": note})
        return ap
    if ap.status != "pending":
        raise ApprovalError(f"La aprobación ya está en estado '{ap.status}'", 409)
    if ap.expires_at <= now:
        ap.status = "expired"
        audit(db, "system", None, "approval.expired", "approval", ap.id, {})
        _on_closed(db, ap, "expired")
        db.commit()
        raise ApprovalError("La solicitud ha caducado", 409)
    new_status = {"approve": "approved", "reject": "rejected", "changes": "changes_requested"}.get(decision)
    if not new_status:
        raise ApprovalError("Decisión no válida", 400)
    ap.status, ap.resolution_note, ap.resolved_at, ap.approver_user_id = new_status, note, now, user.id
    audit(db, "user", user.id, f"approval.{new_status}", "approval", ap.id, {"note": note, "action": ap.action_key, "level": ap.level})
    _on_closed(db, ap, {"approved": "approved", "rejected": "rejected", "changes_requested": "changes_requested"}[new_status], note)
    return ap
