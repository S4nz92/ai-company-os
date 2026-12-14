"""n8n: un error HTTP del webhook no puede darse por una llamada correcta."""
import httpx
import pytest

from app.tools import builtin
from app.tools.registry import ToolContext, ToolError

from .helpers import agent, make_task


def _ctx(db, monkeypatch, status):
    monkeypatch.setenv("AICOS_N8N_WEBHOOK_URL", "http://n8n.test/webhook/x")
    from app.core.config import reset_settings_cache
    reset_settings_cache()
    monkeypatch.setattr(httpx.Client, "post", lambda self, url, **kw: httpx.Response(status))
    return ToolContext(db, agent(db, "marketing_lead"), make_task(db, "marketing_lead"))


def test_n8n_ok(db, monkeypatch):
    assert builtin.n8n_trigger(_ctx(db, monkeypatch, 200), {"event": "e"}) == {"status_code": 200}


def test_n8n_http_error_is_a_failure(db, monkeypatch):
    with pytest.raises(ToolError, match="404"):
        builtin.n8n_trigger(_ctx(db, monkeypatch, 404), {"event": "e"})
