"""Con prefer_fallback el gestor prueba antes el modelo de respaldo (reintentos tras un fallo de calidad)."""
from sqlalchemy import select

from app.database.models import Agent, LLMCall, ModelProfile
from app.gateway import gateway

from .helpers import agent


def test_prefer_fallback_uses_second_profile_first(db):
    a = agent(db, "research_lead")
    sim = db.scalar(select(ModelProfile).where(ModelProfile.key == "sim"))
    other = ModelProfile(key="otro-sim", name="otro", provider_id=sim.provider_id, model_name="mock-otro", enabled=True)
    db.add(other)
    db.flush()
    a.model_profile_id, a.fallback_profile_ids = sim.id, [other.id]
    db.commit()
    gateway.chat(db, a, [{"role": "user", "content": "hola"}], purpose="plan", meta={"purpose": "plan", "task": {"title": "t"}, "agent_key": a.key}, prefer_fallback=True)
    assert db.scalars(select(LLMCall).order_by(LLMCall.ts.desc())).first().model_name == "mock-otro"
