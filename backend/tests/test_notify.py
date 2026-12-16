"""Avisos por Telegram: envío, silencio si no está configurado, no rompe si falla y se dispara al pedir aprobación."""
import httpx

from app.core import notify
from app.core.config import reset_settings_cache

from .helpers import call, make_task

PAY = {"payee": "Proveedor SL", "amount": 1200.0, "currency": "EUR", "concept": "Hosting anual"}


def _cfg(monkeypatch, on=True):
    for k, v in (("AICOS_TELEGRAM_BOT_TOKEN", "123:abc"), ("AICOS_TELEGRAM_CHAT_ID", "42")):
        monkeypatch.setenv(k, v) if on else monkeypatch.delenv(k, raising=False)
    reset_settings_cache()


def test_not_configured_sends_nothing(monkeypatch):
    _cfg(monkeypatch, on=False)
    assert notify.notify_owner("hola") is False


def test_sends_to_telegram_and_survives_failure(monkeypatch):
    _cfg(monkeypatch)
    calls = []
    monkeypatch.setattr(httpx, "post", lambda url, **kw: calls.append((url, kw["json"])) or httpx.Response(200, request=httpx.Request("POST", url)))
    assert notify.notify_owner("hola", wait=True) is True
    assert calls == [("https://api.telegram.org/bot123:abc/sendMessage", {"chat_id": "42", "text": "hola"})]

    def boom(url, **kw):
        raise httpx.ConnectError("sin red")
    monkeypatch.setattr(httpx, "post", boom)
    assert notify.notify_owner("hola", wait=True) is True  # no lanza
    reset_settings_cache()


def test_approval_request_notifies_owner(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notify, "notify_owner", lambda text, wait=False, buttons=None: sent.append(text))
    out = call(db, "finance_lead", "make_payment", PAY, make_task(db))
    assert out.status == "approval_required"
    assert len(sent) == 1 and "aprobación nivel 3" in sent[0]
