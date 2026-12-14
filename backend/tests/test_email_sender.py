"""El correo dice qué agente lo envía (nombre en el remitente y firma en el cuerpo)."""
import smtplib

from app.core.config import reset_settings_cache
from app.tools import builtin
from app.tools.registry import ToolContext

from .helpers import agent, make_task


def test_email_shows_sending_agent(db, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setenv("AICOS_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AICOS_SMTP_FROM", "buzon@test.local")
    reset_settings_cache()
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    a = agent(db, "sales_lead")
    out = builtin.send_email(ToolContext(db, a, make_task(db, "sales_lead")), {"to": "x@test.local", "subject": "Hola", "body": "Texto"})
    reset_settings_cache()
    assert out["delivery"] == "sent"
    msg = sent[0]
    assert a.name in str(msg["From"]) and "buzon@test.local" in str(msg["From"])
    assert a.role_title in msg.get_content() and "agente de IA" in msg.get_content()
