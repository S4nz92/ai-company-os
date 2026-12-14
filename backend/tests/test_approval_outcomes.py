"""Rechazar y pedir cambios: efecto sobre la tarea, auditoría y reintentos posteriores."""
from sqlalchemy import select

from app.approvals import service as approvals
from app.database.models import AuditLog, Outbound
from app.tasks import service as ts

from .helpers import call, make_task, owner

PAY = {"payee": "Proveedor SL", "amount": 1200.0, "currency": "EUR", "concept": "Hosting anual"}


def _waiting_task(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    for st in ("assigned", "in_execution", "requires_approval"):
        ts.transition(db, t, st)
    db.commit()
    return t, out.approval_id


def test_reject_sends_task_to_rejected_and_audits(db):
    t, aid = _waiting_task(db)
    approvals.resolve(db, owner(db), aid, "reject", "demasiado caro")
    db.commit()
    db.refresh(t)
    assert t.status == "rejected" and "demasiado caro" in t.last_error
    assert db.scalar(select(Outbound.id)) is None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "approval.rejected")) is not None


def test_request_changes_returns_task_with_feedback_and_allows_new_request(db):
    t, aid = _waiting_task(db)
    approvals.resolve(db, owner(db), aid, "changes", "baja el importe")
    db.commit()
    db.refresh(t)
    assert t.status == "assigned" and t.feedback[-1]["text"] == "baja el importe"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "approval.changes_requested")) is not None
    again = call(db, "finance_lead", "make_payment", {**PAY, "amount": 900.0}, t)  # no queda bloqueado como un rechazo
    assert again.status == "approval_required" and again.approval_id != aid
