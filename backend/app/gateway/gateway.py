"""Gestor de modelos: resolución por agente, fallbacks, límites de coste/uso, latencia y registro de llamadas."""
from __future__ import annotations

import datetime as dt
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.crypto import decrypt_secret
from ..core.logging import get_correlation_id
from ..database.base import utcnow
from ..database.models import Agent, LLMCall, ModelProfile, Setting
from .providers import PROVIDERS, LLMResult, ProviderError


class BudgetExceeded(Exception):
    pass


class AllModelsFailed(Exception):
    pass


def monthly_budget(db: Session) -> float:
    s = db.get(Setting, "ai_monthly_budget_usd")
    return float(s.value) if s and s.value is not None else get_settings().ai_monthly_budget_usd


def month_spend(db: Session) -> float:
    start = utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return float(db.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.ts >= start)) or 0.0)


def task_spend(db: Session, task_id: str) -> float:
    return float(db.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.task_id == task_id)) or 0.0)


def _candidates(db: Session, agent: Agent) -> list[ModelProfile]:
    ids = [agent.model_profile_id, *(agent.fallback_profile_ids or [])]
    out = []
    for i in ids:
        if i and (p := db.get(ModelProfile, i)) and p.enabled and p.provider.enabled:
            out.append(p)
    return out


def chat(db: Session, agent: Agent, messages: list[dict], *, task_id: str | None = None, purpose: str = "act", meta: dict | None = None, prefer_fallback: bool = False) -> LLMResult:
    # Límites de coste (aplicados en backend, no en el prompt)
    if month_spend(db) >= monthly_budget(db):
        raise BudgetExceeded("Presupuesto mensual de IA agotado")
    lim = agent.limits or {}
    if task_id and lim.get("max_cost_usd_per_task") is not None and task_spend(db, task_id) >= float(lim["max_cost_usd_per_task"]):
        raise BudgetExceeded("Límite de coste por tarea superado")
    cands = _candidates(db, agent)
    if prefer_fallback and len(cands) > 1:  # el principal ya no entregó en intentos previos: se prueba antes el respaldo
        cands = cands[1:] + cands[:1]
    if not cands:
        raise AllModelsFailed(f"El agente '{agent.key}' no tiene ningún modelo habilitado")
    errors: list[str] = []
    for prof in cands:
        if prof.rate_limit_per_min:
            n = db.scalar(select(func.count()).select_from(LLMCall).where(LLMCall.profile_id == prof.id, LLMCall.ts >= utcnow() - dt.timedelta(minutes=1))) or 0
            if n >= prof.rate_limit_per_min:
                errors.append(f"{prof.key}: límite de uso por minuto")
                continue
        prov = prof.provider
        impl = PROVIDERS.get(prov.kind)
        if impl is None:
            errors.append(f"{prof.key}: proveedor desconocido {prov.kind}")
            continue
        t0 = time.monotonic()
        try:
            api_key = decrypt_secret(prov.api_key_enc) if prov.api_key_enc else None
            res = impl.chat(base_url=prov.base_url, api_key=api_key, model=prof.model_name, messages=messages, max_tokens=prof.max_tokens,
                            temperature=prof.temperature, timeout=prof.timeout_s, meta=meta, config=prov.config or {})
        except Exception as e:  # noqa: BLE001 - se registra y se prueba el siguiente modelo
            ms = int((time.monotonic() - t0) * 1000)
            msg = f"{type(e).__name__}: {e}"[:300]
            db.add(LLMCall(agent_id=agent.id, task_id=task_id, profile_id=prof.id, provider_kind=prov.kind, model_name=prof.model_name, purpose=purpose,
                           latency_ms=ms, status="error", error=msg, correlation_id=get_correlation_id()))
            db.commit()
            errors.append(f"{prof.key}: {msg}")
            continue
        ms = int((time.monotonic() - t0) * 1000)
        cost = res.tokens_in * prof.cost_in_per_mtok / 1e6 + res.tokens_out * prof.cost_out_per_mtok / 1e6
        db.add(LLMCall(agent_id=agent.id, task_id=task_id, profile_id=prof.id, provider_kind=prov.kind, model_name=prof.model_name, purpose=purpose,
                       tokens_in=res.tokens_in, tokens_out=res.tokens_out, cost_usd=cost, latency_ms=ms, status="ok", correlation_id=get_correlation_id()))
        db.commit()
        return res
    raise AllModelsFailed("; ".join(errors) or "sin modelos disponibles")
