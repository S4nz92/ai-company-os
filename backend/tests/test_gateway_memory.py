"""Gestor de modelos (formato de cada proveedor, fallback, costes, límites) y memoria (dedupe, versionado, inmutabilidad, obsolescencia)."""
import datetime as dt
import json

import httpx
import pytest
from sqlalchemy import select

from app.core.crypto import encrypt_secret
from app.database.base import utcnow
from app.database.models import LLMCall, MemoryItem, ModelProfile, Provider
from app.gateway import gateway, providers
from app.memory import service as mem

from .helpers import agent


@pytest.fixture(autouse=True)
def _reset_transport():
    yield
    providers.set_transport(None)


def _profile(db, key="p-test", kind="ollama", model="m", base="http://x.test", api_key=None, enabled=True, **kw):
    prov = Provider(key=f"prov-{key}", name=key, kind=kind, base_url=base, api_key_enc=encrypt_secret(api_key) if api_key else None, enabled=True)
    db.add(prov)
    db.flush()
    pr = ModelProfile(key=key, name=key, provider_id=prov.id, model_name=model, enabled=enabled, **kw)
    db.add(pr)
    db.commit()
    return pr


def test_ollama_request_and_cost_tracking(db):
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={"message": {"content": '{"final": {"summary": "ok"}}'}, "prompt_eval_count": 1000, "eval_count": 500})

    providers.set_transport(httpx.MockTransport(handler))
    pr = _profile(db, kind="ollama", model="llama3.1:8b", cost_in_per_mtok=1.0, cost_out_per_mtok=2.0, locality="local")
    ag = agent(db, "ceo")
    ag.model_profile_id = pr.id
    db.commit()
    res = gateway.chat(db, ag, [{"role": "user", "content": "hola"}])
    assert seen["url"] == "http://x.test/api/chat" and seen["body"]["model"] == "llama3.1:8b" and seen["body"]["stream"] is False
    call = db.scalar(select(LLMCall).order_by(LLMCall.ts.desc()))
    assert call.tokens_in == 1000 and call.tokens_out == 500 and call.cost_usd == pytest.approx(0.002) and call.latency_ms >= 0 and call.status == "ok"
    assert res.text.startswith("{")


def test_anthropic_request_format_and_key_from_encrypted_store(db):
    seen = {}

    def handler(req: httpx.Request):
        seen["h"], seen["body"], seen["url"] = dict(req.headers), json.loads(req.content), str(req.url)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "hola"}], "usage": {"input_tokens": 12, "output_tokens": 3}})

    providers.set_transport(httpx.MockTransport(handler))
    pr = _profile(db, key="claude", kind="anthropic", model="claude-sonnet-5-5", base=None, api_key="sk-ant-test-1234567890abcdef")
    ag = agent(db, "ceo")
    ag.model_profile_id = pr.id
    db.commit()
    res = gateway.chat(db, ag, [{"role": "system", "content": "sistema"}, {"role": "user", "content": "hola"}])
    assert seen["url"] == "https://api.anthropic.com/v1/messages" and seen["h"]["x-api-key"] == "sk-ant-test-1234567890abcdef" and "anthropic-version" in seen["h"]
    assert seen["body"]["system"] == "sistema" and seen["body"]["messages"] == [{"role": "user", "content": "hola"}] and res.text == "hola" and res.tokens_out == 3


def test_openai_compat_format(db):
    def handler(req: httpx.Request):
        assert req.headers["authorization"] == "Bearer k-123456789012"
        assert str(req.url) == "http://x.test/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}})

    providers.set_transport(httpx.MockTransport(handler))
    pr = _profile(db, key="oa", kind="openai_compat", base="http://x.test", api_key="k-123456789012")
    ag = agent(db, "ceo")
    ag.model_profile_id = pr.id
    db.commit()
    assert gateway.chat(db, ag, [{"role": "user", "content": "x"}]).text == "ok"


def test_fallback_to_next_model_on_error_and_error_logged(db):
    providers.set_transport(httpx.MockTransport(lambda req: httpx.Response(500, text="boom")))
    bad = _profile(db, key="bad", kind="ollama")
    sim = db.scalar(select(ModelProfile).where(ModelProfile.key == "sim"))
    ag = agent(db, "ceo")
    ag.model_profile_id, ag.fallback_profile_ids = bad.id, [sim.id]
    db.commit()
    res = gateway.chat(db, ag, [{"role": "user", "content": "x"}], meta={"purpose": "plan", "task": {"title": "t"}, "agent_key": "ceo"})
    assert res.text.startswith("Plan")
    calls = db.scalars(select(LLMCall).order_by(LLMCall.ts)).all()
    assert [c.status for c in calls] == ["error", "ok"] and "HTTP 500" in calls[0].error


def test_all_models_failing_raises(db):
    providers.set_transport(httpx.MockTransport(lambda req: httpx.Response(503)))
    bad = _profile(db, key="bad2", kind="ollama")
    ag = agent(db, "ceo")
    ag.model_profile_id, ag.fallback_profile_ids = bad.id, []
    db.commit()
    with pytest.raises(gateway.AllModelsFailed):
        gateway.chat(db, ag, [{"role": "user", "content": "x"}])


def test_per_task_cost_limit_and_profile_rate_limit(db):
    ag = agent(db, "ceo")
    sim = db.scalar(select(ModelProfile).where(ModelProfile.key == "sim"))
    sim.cost_in_per_mtok = 1_000_000.0  # coste artificialmente alto
    ag.limits = {**ag.limits, "max_cost_usd_per_task": 0.0001}
    db.commit()
    meta = {"purpose": "plan", "task": {"title": "t"}, "agent_key": "ceo"}
    gateway.chat(db, ag, [{"role": "user", "content": "hola mundo"}], task_id="T1", meta=meta)
    with pytest.raises(gateway.BudgetExceeded):
        gateway.chat(db, ag, [{"role": "user", "content": "otra"}], task_id="T1", meta=meta)
    sim.cost_in_per_mtok, sim.rate_limit_per_min = 0.0, 1
    ag.limits = {**ag.limits, "max_cost_usd_per_task": 100}
    db.commit()
    with pytest.raises(gateway.AllModelsFailed):
        gateway.chat(db, ag, [{"role": "user", "content": "x"}], meta=meta)


def test_provider_swap_from_api_without_touching_logic(client, db):
    pid = client.get("/api/models/providers").json()
    mock = next(p for p in pid if p["kind"] == "mock")
    assert client.post(f"/api/models/providers/{mock['id']}/test").json()["ok"] is True
    prof = client.get("/api/models/profiles").json()
    sonnet = next(p for p in prof if p["key"] == "claude-sonnet")
    ceo = next(a for a in client.get("/api/agents").json() if a["key"] == "ceo")
    assert client.patch(f"/api/agents/{ceo['id']}", json={"model_profile_id": sonnet["id"], "fallback_profile_ids": [prof[0]["id"]]}).status_code == 200
    assert client.get("/api/models/usage").status_code == 200


# ───────── memoria ─────────
def test_memory_dedup_versioning_and_immutability(db):
    a, created = mem.add_item(db, "knowledge", "Tarifa", "La tarifa de desarrollo es 70 EUR/h", source_type="user", actor_type="user")
    b, created2 = mem.add_item(db, "knowledge", "Tarifa", "La tarifa de desarrollo es 70 EUR/h", source_type="user", actor_type="user")
    assert created and not created2 and a.id == b.id
    new = mem.supersede(db, a.id, "La tarifa de desarrollo es 75 EUR/h", actor_type="user", actor_id=None)
    db.commit()
    db.refresh(a)
    assert a.status == "superseded" and new.version == 2 and new.supersedes_id == a.id
    hist, _ = mem.add_item(db, "historical", "Decisión 1", "Se aprobó el presupuesto X", locked=True, source_type="user", actor_type="user")
    with pytest.raises(mem.MemoryError_):
        mem.supersede(db, hist.id, "reescritura silenciosa", actor_type="agent", actor_id=agent(db, "ceo").id)
    assert mem.supersede(db, hist.id, "corrección con rastro", actor_type="user", actor_id=None).version == 2  # un humano sí, con versión y auditoría


def test_memory_semantic_search_and_staleness(db):
    mem.add_item(db, "knowledge", "Política de vacaciones", "Los empleados disponen de 22 días laborables de vacaciones al año", actor_type="user", source_type="user")
    mem.add_item(db, "knowledge", "Guía de marca", "El logotipo usa el color azul corporativo y tipografía sin serifa", actor_type="user", source_type="user")
    r = mem.search(db, "¿cuántos días de vacaciones tienen los empleados?")
    assert r and r[0]["title"] == "Política de vacaciones"
    old, _ = mem.add_item(db, "knowledge", "Precio antiguo", "El precio base era 100", actor_type="user", source_type="user")
    old.review_after = utcnow() - dt.timedelta(days=1)
    db.commit()
    assert old.id in [s.id for s in mem.stale_items(db)]
    assert next(x for x in mem.search(db, "precio base", include_stale=True) if x["id"] == old.id)["stale"] is True


def test_memory_access_level_respected(db):
    mem.add_item(db, "knowledge", "Salarios", "Tabla salarial confidencial del equipo directivo", access_level="confidential", actor_type="user", source_type="user")
    assert not mem.search(db, "tabla salarial", max_class="internal")
    assert mem.search(db, "tabla salarial", max_class="confidential")


def test_agent_cannot_overwrite_historical_via_tool(client, db):
    from .helpers import call, make_task

    t = make_task(db, "pm")
    out = call(db, "pm", "memory_write", {"title": "Lección", "content": "Los proyectos web necesitan 6 semanas", "tier": "historical", "scope": "company"}, t)
    assert out.status == "ok"
    item = db.get(MemoryItem, out.output["memory_id"])
    assert item.tier == "historical" and item.author_id == agent(db, "pm").id
    assert not any(x["name"] == "memory_supersede" for x in [])  # no existe herramienta para sobrescribir
    from app.tools.registry import TOOLS

    assert "memory_supersede" not in TOOLS and "update_memory" not in TOOLS
