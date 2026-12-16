"""Aprobar/rechazar desde Telegram: solo el chat del propietario, nunca nivel 3, y con las reglas de siempre."""
from sqlalchemy import select

from app.core import telegram_bot as tb
from app.core.config import reset_settings_cache
from app.database.models import Approval

from .helpers import call, make_task

PAY = {"payee": "Proveedor SL", "amount": 1200.0, "currency": "EUR", "concept": "Hosting anual"}


def _cfg(monkeypatch):
    monkeypatch.setenv("AICOS_TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("AICOS_TELEGRAM_CHAT_ID", "42")
    reset_settings_cache()


def _cb(kind, ap_id, chat=42, user=42):
    return {"id": "c1", "data": f"{kind}:{ap_id}", "from": {"id": user}, "message": {"chat": {"id": chat}}}


def _pending(db, agent_key, tool, args):
    call(db, agent_key, tool, args, make_task(db, agent_key))
    return db.scalar(select(Approval).order_by(Approval.created_at.desc()))


def test_buttons_only_up_to_level_2():
    assert tb.buttons_for("x", 2) and tb.buttons_for("x", 1)
    assert tb.buttons_for("x", 3) is None


def test_owner_approves_level2(db, monkeypatch):
    _cfg(monkeypatch)
    ap = _pending(db, "marketing_lead", "n8n_trigger", {"event": "e"})
    assert ap.level == 2 and ap.status == "pending"
    assert tb.handle_callback(_cb("ap", ap.id)).startswith("✅")
    db.expire_all()
    assert db.get(Approval, ap.id).status == "approved"


def test_owner_rejects_level2(db, monkeypatch):
    _cfg(monkeypatch)
    ap = _pending(db, "marketing_lead", "n8n_trigger", {"event": "e"})
    assert tb.handle_callback(_cb("rj", ap.id)).startswith("❌")
    db.expire_all()
    assert db.get(Approval, ap.id).status == "rejected"


def test_other_chat_is_ignored(db, monkeypatch):
    _cfg(monkeypatch)
    ap = _pending(db, "marketing_lead", "n8n_trigger", {"event": "e"})
    assert tb.handle_callback(_cb("ap", ap.id, chat=99, user=99)) == ""
    assert tb.handle_callback(_cb("ap", ap.id, chat=42, user=99)) == ""  # mensaje reenviado a un grupo
    db.expire_all()
    assert db.get(Approval, ap.id).status == "pending"


def test_level3_is_never_resolved_from_telegram(db, monkeypatch):
    _cfg(monkeypatch)
    ap = _pending(db, "finance_lead", "make_payment", PAY)
    assert ap.level == 3
    assert "nivel 3" in tb.handle_callback(_cb("ap", ap.id))
    db.expire_all()
    assert db.get(Approval, ap.id).status == "pending"


def test_second_press_does_not_redo(db, monkeypatch):
    _cfg(monkeypatch)
    ap = _pending(db, "marketing_lead", "n8n_trigger", {"event": "e"})
    tb.handle_callback(_cb("ap", ap.id))
    assert tb.handle_callback(_cb("rj", ap.id)).startswith("No se pudo")
