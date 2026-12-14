"""Motor de políticas y aprobaciones: permitida, bloqueada, aprobada, rechazada, caducada, revocada, elusión."""
import datetime as dt

import pytest
from sqlalchemy import select

from app.approvals import service as approvals
from app.core.security import hash_password
from app.database.base import utcnow
from app.database.models import Approval, AuditLog, Outbound, User

from .helpers import agent, call, make_task, owner

PAY = {"payee": "Proveedor SL", "amount": 1200.0, "currency": "EUR", "concept": "Hosting anual"}


def test_level1_allowed_without_approval(db):
    t = make_task(db, "research_lead")
    out = call(db, "research_lead", "memory_search", {"query": "política"}, t)
    assert out.status == "ok"


def test_action_not_in_agent_permissions_is_denied_and_audited(db):
    t = make_task(db, "sales_lead")
    out = call(db, "sales_lead", "make_payment", PAY, t)
    assert out.status == "denied" and "no está autorizada" in out.error  # la herramienta ni siquiera está asignada
    assert db.scalar(select(Outbound.id)) is None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "tool.denied")) is not None


def test_policy_denies_unpermitted_action_even_if_tool_assigned(db):
    # el agente tiene la herramienta pero se le retira el permiso de la acción → el backend debe denegar
    a = agent(db, "finance_lead")
    a.actions = [x for x in a.actions if x != "make_payment"]
    db.commit()
    out = call(db, "finance_lead", "make_payment", PAY, make_task(db))
    assert out.status == "denied" and "no tiene permiso" in out.error


def test_level3_payment_requires_specific_approval_single_use(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    assert out.status == "approval_required" and out.approval_id
    assert db.scalar(select(Outbound.id)) is None  # nada se ejecutó
    ap = db.get(Approval, out.approval_id)
    assert ap.level == 3 and ap.estimated_cost == 1200.0 and ap.status == "pending"
    # un administrador NO puede aprobar nivel 3
    admin = User(email="admin@t.local", name="Admin", password_hash=hash_password("x" * 12), role="admin")
    db.add(admin)
    db.commit()
    with pytest.raises(approvals.ApprovalError) as e:
        approvals.resolve(db, admin, ap.id, "approve")
    assert e.value.status == 403
    # el propietario sí
    approvals.resolve(db, owner(db), ap.id, "approve", "ok")
    db.commit()
    ok = call(db, "finance_lead", "make_payment", PAY, t)
    assert ok.status == "ok" and ok.output["status"] == "queued_for_human_execution"
    # una aprobación se consume una sola vez: repetir exige otra
    again = call(db, "finance_lead", "make_payment", PAY, t)
    assert again.status == "approval_required" and again.approval_id != out.approval_id
    assert db.get(Approval, out.approval_id).status == "consumed"


def test_approval_is_specific_to_exact_payload(db):
    t = make_task(db)
    first = call(db, "finance_lead", "make_payment", PAY, t)
    approvals.resolve(db, owner(db), first.approval_id, "approve")
    db.commit()
    other = call(db, "finance_lead", "make_payment", {**PAY, "amount": 99999.0}, t)  # importe distinto
    assert other.status == "approval_required" and other.approval_id != first.approval_id
    assert db.scalar(select(Outbound.id)) is None
    other_payee = call(db, "finance_lead", "make_payment", {**PAY, "payee": "Otro SL"}, t)
    assert other_payee.status == "approval_required"


def test_rejected_blocks_identical_retry(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    approvals.resolve(db, owner(db), out.approval_id, "reject", "No")
    db.commit()
    retry = call(db, "finance_lead", "make_payment", PAY, t)
    assert retry.status == "denied" and "rechazada" in retry.error.lower()
    assert db.scalar(select(Outbound.id)) is None


def test_expired_approval_cannot_be_used_or_resolved(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    approvals.resolve(db, owner(db), out.approval_id, "approve")
    ap = db.get(Approval, out.approval_id)
    ap.expires_at = utcnow() - dt.timedelta(minutes=1)
    db.commit()
    retry = call(db, "finance_lead", "make_payment", PAY, t)
    assert retry.status == "approval_required" and retry.approval_id != out.approval_id
    assert db.scalar(select(Outbound.id)) is None
    # una solicitud pendiente caducada no puede aprobarse
    p2 = db.get(Approval, retry.approval_id)
    p2.expires_at = utcnow() - dt.timedelta(seconds=1)
    db.commit()
    with pytest.raises(approvals.ApprovalError) as e:
        approvals.resolve(db, owner(db), p2.id, "approve")
    assert e.value.status == 409
    db.commit()
    assert db.get(Approval, p2.id).status == "expired"


def test_revoked_approval_cannot_be_used(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    approvals.resolve(db, owner(db), out.approval_id, "approve")
    approvals.resolve(db, owner(db), out.approval_id, "revoke", "me arrepiento")
    db.commit()
    retry = call(db, "finance_lead", "make_payment", PAY, t)
    assert retry.status == "denied" and db.scalar(select(Outbound.id)) is None


def test_generic_approval_does_not_authorize_other_recipient(db):
    t = make_task(db, "sales_lead")
    mail = {"to": "a@cliente.example", "subject": "Hola", "body": "Texto"}
    out = call(db, "sales_lead", "send_email", mail, t)
    assert out.status == "approval_required"
    approvals.resolve(db, owner(db), out.approval_id, "approve")
    db.commit()
    other = call(db, "sales_lead", "send_email", {**mail, "to": "b@otro.example"}, t)
    assert other.status == "approval_required"
    assert db.scalar(select(Outbound.id)) is None
    assert call(db, "sales_lead", "send_email", mail, t).status == "ok"


def test_other_agent_cannot_use_someone_elses_approval(db):
    t = make_task(db)
    out = call(db, "finance_lead", "make_payment", PAY, t)
    approvals.resolve(db, owner(db), out.approval_id, "approve")
    db.commit()
    # un agente no autorizado intenta la misma acción: sigue denegado
    assert call(db, "marketing_lead", "make_payment", PAY, t).status == "denied"
    assert db.get(Approval, out.approval_id).status == "approved"  # intacta


def test_unknown_action_default_deny(db):
    from app.security import policy

    d = policy.evaluate(db, agent(db, "ceo"), "hack_the_planet", {})
    assert not d.allowed and d.code == "unknown_action"


def test_disabled_tool_blocked(db, client):
    client.patch("/api/tools/memory_search", json={"enabled": False})
    out = call(db, "research_lead", "memory_search", {"query": "x"}, make_task(db, "research_lead"))
    assert out.status == "denied"


def test_delete_document_is_level3(db):
    from app.documents import service as docs

    d, _ = docs.create(db, "Contrato importante", "contenido", author_type="user")
    db.commit()
    t = make_task(db, "admin_lead")
    out = call(db, "admin_lead", "delete_document", {"document_id": d.id}, t)
    assert out.status == "approval_required"
    db.refresh(d)
    assert d.deleted is False
