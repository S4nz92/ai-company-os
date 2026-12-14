from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.crypto import encrypt_secret
from ..core.ratelimit import get_redis
from ..database.base import utcnow
from ..database.models import (
    Agent, Alert, Approval, AuditLog, LLMCall, Message, ModelProfile, Project, Provider, Setting, Task, ToolDef, ToolExecution, User,
)
from ..database.session import get_db
from ..gateway import gateway
from ..gateway.providers import PROVIDERS
from ..monitoring.alerts import evaluate_alerts
from ..orchestration import workflows
from ..projects import service as proj
from ..finance import service as fin
from ..security import audit as audit_mod
from ..security.audit import audit
from ..security.policy import ACTIONS
from ..tools.registry import TOOLS
from .common import current_user, require, to_dict

router = APIRouter(prefix="/api")


# ───────────────────────── Workflows ─────────────────────────
class OnboardIn(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    contact_name: str = Field(min_length=1, max_length=160)
    contact_email: str
    need: str = Field(min_length=3)
    industry: str = ""
    website: str = ""
    scope_items: list[dict] | None = None
    simulate_defect: bool = False


@router.post("/workflows/client-onboarding", status_code=201)
def client_onboarding(body: OnboardIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    return workflows.start_client_onboarding(db, user, **body.model_dump())


class ObjectiveIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""


@router.post("/objectives", status_code=201)
def new_objective(body: ObjectiveIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    return workflows.start_objective(db, user, body.title, body.description)


# ───────────────────────── Modelos y proveedores ─────────────────────────
def _provider_view(p: Provider) -> dict:
    return to_dict(p, has_api_key=bool(p.api_key_enc))


@router.get("/models/providers")
def providers(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return [_provider_view(p) for p in db.scalars(select(Provider))]


class ProviderIn(BaseModel):
    key: str | None = None
    name: str | None = None
    kind: str | None = None
    base_url: str | None = None
    api_key: str | None = None  # solo escritura
    enabled: bool | None = None
    config: dict | None = None


@router.post("/models/providers", status_code=201)
def create_provider(body: ProviderIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if not (body.key and body.name and body.kind in PROVIDERS):
        raise HTTPException(400, f"Indica key, name y kind ({', '.join(PROVIDERS)})")
    p = Provider(key=body.key, name=body.name, kind=body.kind, base_url=body.base_url, enabled=body.enabled if body.enabled is not None else True, config=body.config or {},
                 api_key_enc=encrypt_secret(body.api_key) if body.api_key else None)
    db.add(p)
    db.flush()
    audit(db, "user", user.id, "provider.created", "provider", p.id, {"kind": p.kind, "has_key": bool(body.api_key)})
    db.commit()
    return _provider_view(p)


@router.patch("/models/providers/{pid}")
def patch_provider(pid: str, body: ProviderIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    p = db.get(Provider, pid)
    if not p:
        raise HTTPException(404, "Proveedor no encontrado")
    changes = {}
    for f in ("name", "base_url", "enabled", "config"):
        v = getattr(body, f)
        if v is not None:
            setattr(p, f, v)
            changes[f] = v
    if body.api_key is not None:
        p.api_key_enc = encrypt_secret(body.api_key) if body.api_key else None
        changes["api_key"] = "(actualizada)" if body.api_key else "(eliminada)"
    audit(db, "user", user.id, "provider.updated", "provider", p.id, changes)
    db.commit()
    return _provider_view(p)


@router.post("/models/providers/{pid}/test")
def test_provider(pid: str, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    from ..core.crypto import decrypt_secret

    p = db.get(Provider, pid)
    prof = db.scalar(select(ModelProfile).where(ModelProfile.provider_id == pid))
    if not p or not prof:
        raise HTTPException(404, "Proveedor o perfil de modelo no encontrado")
    t0 = dt.datetime.now()
    try:
        r = PROVIDERS[p.kind].chat(base_url=p.base_url, api_key=decrypt_secret(p.api_key_enc) if p.api_key_enc else None, model=prof.model_name,
                                   messages=[{"role": "user", "content": "Responde solo: ok"}], max_tokens=16, temperature=0, timeout=20, meta={"purpose": "plan", "task": {"title": "test"}, "agent_key": "test"}, config=p.config or {})
        return {"ok": True, "latency_ms": int((dt.datetime.now() - t0).total_seconds() * 1000), "sample": r.text[:80]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}


@router.get("/models/profiles")
def profiles(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [to_dict(m, provider_key=m.provider.key, provider_kind=m.provider.kind, provider_enabled=m.provider.enabled) for m in db.scalars(select(ModelProfile))]


class ProfileIn(BaseModel):
    key: str | None = None
    name: str | None = None
    provider_id: str | None = None
    model_name: str | None = None
    locality: str | None = None
    context_window: int | None = None
    cost_in_per_mtok: float | None = None
    cost_out_per_mtok: float | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    timeout_s: int | None = None
    rate_limit_per_min: int | None = None
    enabled: bool | None = None


@router.post("/models/profiles", status_code=201)
def create_profile(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if not (body.key and body.name and body.provider_id and body.model_name):
        raise HTTPException(400, "Indica key, name, provider_id y model_name")
    m = ModelProfile(**{k: v for k, v in body.model_dump().items() if v is not None})
    db.add(m)
    db.flush()
    audit(db, "user", user.id, "model_profile.created", "model_profile", m.id, {"model": m.model_name})
    db.commit()
    return to_dict(m)


@router.patch("/models/profiles/{mid}")
def patch_profile(mid: str, body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    m = db.get(ModelProfile, mid)
    if not m:
        raise HTTPException(404, "Perfil no encontrado")
    ch = {k: v for k, v in body.model_dump().items() if v is not None and k not in ("key", "provider_id")}
    for k, v in ch.items():
        setattr(m, k, v)
    audit(db, "user", user.id, "model_profile.updated", "model_profile", m.id, ch)
    db.commit()
    return to_dict(m)


@router.get("/models/usage")
def usage(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    by_model = db.execute(select(LLMCall.model_name, LLMCall.provider_kind, func.count(), func.coalesce(func.sum(LLMCall.cost_usd), 0.0), func.coalesce(func.avg(LLMCall.latency_ms), 0.0),
                                 func.coalesce(func.sum(LLMCall.tokens_in), 0), func.coalesce(func.sum(LLMCall.tokens_out), 0)).group_by(LLMCall.model_name, LLMCall.provider_kind)).all()
    errs = db.scalar(select(func.count()).select_from(LLMCall).where(LLMCall.status == "error")) or 0
    return {"month_spend_usd": round(gateway.month_spend(db), 4), "monthly_budget_usd": gateway.monthly_budget(db), "errors": errs,
            "by_model": [{"model": m, "provider": p, "calls": n, "cost_usd": round(float(c), 4), "avg_latency_ms": int(l), "tokens_in": int(ti), "tokens_out": int(to)} for m, p, n, c, l, ti, to in by_model]}


class BudgetIn(BaseModel):
    monthly_budget_usd: float = Field(ge=0)


@router.put("/settings/budget")
def set_budget(body: BudgetIn, db: Session = Depends(get_db), user: User = Depends(require("owner"))):
    s = db.get(Setting, "ai_monthly_budget_usd") or Setting(key="ai_monthly_budget_usd", value=0)
    s.value = body.monthly_budget_usd
    db.add(s)
    audit(db, "user", user.id, "settings.budget", "setting", "ai_monthly_budget_usd", {"value": body.monthly_budget_usd})
    db.commit()
    return {"monthly_budget_usd": body.monthly_budget_usd}


# ───────────────────────── Herramientas y políticas ─────────────────────────
@router.get("/tools")
def tools(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = {t.key: t for t in db.scalars(select(ToolDef))}
    stats = {k: (n, e) for k, n, e in db.execute(select(ToolExecution.tool_key, func.count(), func.sum(func.coalesce(ToolExecution.duration_ms, 0)))
                                                  .where(ToolExecution.status == "ok").group_by(ToolExecution.tool_key)).all()}
    users = {}
    for a in db.scalars(select(Agent)):
        for k in a.tools or []:
            users.setdefault(k, []).append(a.key)
    out = []
    for k, spec in TOOLS.items():
        r = rows.get(k)
        out.append({"key": k, "name": spec.name, "description": spec.description, "action": spec.action, "level": ACTIONS[spec.action].level, "connector": spec.connector,
                    "enabled": r.enabled if r else True, "input_schema": spec.input_schema, "rate_per_min": spec.rate_per_min, "untrusted_output": spec.untrusted_output,
                    "executions": stats.get(k, (0, 0))[0], "agents": users.get(k, [])})
    return out


class ToolPatch(BaseModel):
    enabled: bool


@router.patch("/tools/{key}")
def patch_tool(key: str, body: ToolPatch, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    t = db.get(ToolDef, key)
    if not t:
        raise HTTPException(404, "Herramienta no encontrada")
    t.enabled = body.enabled
    audit(db, "user", user.id, "tool.toggled", "tool", key, {"enabled": body.enabled})
    db.commit()
    return {"key": key, "enabled": t.enabled}


@router.get("/tools/executions")
def tool_executions(status: str | None = None, limit: int = 100, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    q = select(ToolExecution).order_by(ToolExecution.ts.desc()).limit(min(limit, 500))
    if status:
        q = q.where(ToolExecution.status == status)
    names = {a.id: a.name for a in db.scalars(select(Agent))}
    return [to_dict(e, agent_name=names.get(e.agent_id or "")) for e in db.scalars(q)]


CONNECTORS = [
    ("internal", "Herramientas internas (memoria, documentos, tareas, CRM, finanzas)", "implemented", "Operativo"),
    ("sandbox", "Ejecución de código aislada", "implemented", "Aislamiento básico por proceso (no contenedor)"),
    ("web", "Navegador web (lectura HTTP con protección SSRF)", "implemented", "Lectura simple; sin JavaScript"),
    ("email", "Correo electrónico", "configurable", "Bandeja de salida + SMTP si se configura AICOS_SMTP_HOST; sin SMTP no se envía nada"),
    ("n8n", "Automatizaciones n8n", "configurable", "Requiere URL de webhook de n8n"),
    ("playwright", "Automatización web con Playwright", "not_implemented", "Pendiente"),
    ("calendar", "Calendario", "not_implemented", "Pendiente"),
    ("forms", "Formularios", "not_implemented", "Pendiente"),
    ("git", "Git / herramientas de desarrollo", "not_implemented", "Pendiente (el agente de desarrollo solo usa el sandbox)"),
    ("finance", "Pagos / banca", "not_implemented", "Sin integración bancaria: las órdenes de pago se registran para ejecución humana"),
]


@router.get("/connectors")
def connectors(_: User = Depends(current_user)):
    s = get_settings()
    out = []
    for k, n, st, note in CONNECTORS:
        if k == "email":
            st = "configured" if s.smtp_host else "configurable"
        if k == "n8n":
            st = "configured" if s.n8n_webhook_url else "configurable"
        out.append({"key": k, "name": n, "status": st, "note": note})
    return out


@router.get("/policy")
def policy_catalog(_: User = Depends(current_user)):
    return [{"action": k, "level": v.level, "description": v.description, "risks": list(v.risks)} for k, v in sorted(ACTIONS.items(), key=lambda kv: (kv[1].level, kv[0]))]


# ───────────────────────── Auditoría y monitorización ─────────────────────────
@router.get("/audit")
def audit_list(action: str | None = None, outcome: str | None = None, actor_id: str | None = None, entity_id: str | None = None, limit: int = 100, offset: int = 0,
               db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    q = select(AuditLog).order_by(AuditLog.seq.desc()).limit(min(limit, 500)).offset(offset)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    if outcome:
        q = q.where(AuditLog.outcome == outcome)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    names = {a.id: a.name for a in db.scalars(select(Agent))} | {u.id: u.name for u in db.scalars(select(User))}
    total = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    return {"total": total, "items": [to_dict(x, exclude=("prev_hash",), actor_name=names.get(x.actor_id or "", "Sistema" if x.actor_type == "system" else None)) for x in db.scalars(q)]}


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return audit_mod.verify_chain(db)


@router.get("/alerts")
def alerts(status: str = "open", db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = select(Alert).order_by(Alert.created_at.desc()).limit(100)
    if status != "all":
        q = q.where(Alert.status.in_(status.split(",")))
    return [to_dict(a) for a in db.scalars(q)]


@router.post("/alerts/{aid}/ack")
def ack_alert(aid: str, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    a = db.get(Alert, aid)
    if not a:
        raise HTTPException(404, "Alerta no encontrada")
    a.status = "ack"
    audit(db, "user", user.id, "alert.ack", "alert", aid, {})
    db.commit()
    return to_dict(a)


def _services(db: Session) -> list[dict]:
    s = get_settings()
    out = [{"name": "API", "status": "ok"}]
    try:
        db.execute(select(1))
        out.append({"name": "Base de datos", "status": "ok", "detail": db.bind.dialect.name})
    except Exception as e:  # noqa: BLE001
        out.append({"name": "Base de datos", "status": "down", "detail": str(e)[:100]})
    if s.redis_url:
        r = get_redis()
        out.append({"name": "Redis", "status": "ok" if r else "down", "detail": "límites de uso"})
    else:
        out.append({"name": "Redis", "status": "not_configured", "detail": "límites de uso en memoria"})
    hb = db.get(Setting, "worker_heartbeat")
    alive = False
    if hb and hb.value:
        try:
            alive = (utcnow() - dt.datetime.fromisoformat(hb.value["ts"])).total_seconds() < 30
        except Exception:  # noqa: BLE001
            pass
    out.append({"name": "Worker de agentes", "status": "ok" if alive else "down", "detail": hb.value.get("id") if hb and hb.value else "sin latido"})
    ollama = db.scalar(select(Provider).where(Provider.kind == "ollama"))
    out.append({"name": "Ollama", "status": "optional", "detail": "no comprobado (modelos locales opcionales)" if ollama else "no configurado"})
    out.append({"name": "Langfuse", "status": "not_implemented", "detail": "Pendiente: trazas internas disponibles en Auditoría y Modelos"})
    return out


@router.get("/monitoring/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(current_user)):
    evaluate_alerts(db)
    db.commit()
    now = utcnow()
    task_counts = {s: c for s, c in db.execute(select(Task.status, func.count()).group_by(Task.status)).all()}
    agent_counts = {s: c for s, c in db.execute(select(Agent.status, func.count()).where(Agent.enabled.is_(True)).group_by(Agent.status)).all()}
    projects = db.scalars(select(Project).where(Project.status.in_(("planning", "active")))).all()
    pend = db.scalar(select(func.count()).select_from(Approval).where(Approval.status == "pending")) or 0
    day = now - dt.timedelta(hours=24)
    calls, tok, cost, lat = db.execute(select(func.count(), func.coalesce(func.sum(LLMCall.tokens_in + LLMCall.tokens_out), 0), func.coalesce(func.sum(LLMCall.cost_usd), 0.0),
                                              func.coalesce(func.avg(LLMCall.latency_ms), 0.0)).where(LLMCall.ts >= day)).one()
    unread = db.scalar(select(func.count()).select_from(Message).where(Message.recipient_user.is_(True), Message.status == "unread")) or 0
    done_today = db.scalar(select(func.count()).select_from(Task).where(Task.status == "completed", Task.completed_at >= day)) or 0
    f = fin.summary(db)
    recent = db.scalars(select(AuditLog).where(AuditLog.outcome != "ok").order_by(AuditLog.seq.desc()).limit(5)).all()
    names = {a.id: a.name for a in db.scalars(select(Agent))}
    act = db.scalars(select(AuditLog).order_by(AuditLog.seq.desc()).limit(14)).all()
    blocked = db.scalars(select(Task).where(Task.status.in_(("blocked", "rejected"))).order_by(Task.updated_at.desc()).limit(8)).all()
    return {
        "agents": {"total": sum(agent_counts.values()), "by_status": agent_counts},
        "tasks": {"total": sum(task_counts.values()), "by_status": task_counts, "completed_24h": done_today},
        "projects": {"active": len(projects), "items": [{"id": p.id, "code": p.code, "name": p.name, "status": p.status, "progress": proj.progress(db, p.id)["percent"]} for p in projects[:8]]},
        "approvals_pending": pend, "messages_unread": unread,
        "ai": {"calls_24h": calls, "tokens_24h": int(tok), "cost_24h_usd": round(float(cost), 4), "avg_latency_ms": int(lat), "month_spend_usd": round(gateway.month_spend(db), 4),
               "monthly_budget_usd": gateway.monthly_budget(db)},
        "finance": {"income": f["income"], "expenses": f["expenses"], "ai_cost": f["ai_cost"], "profit": f["profit"]},
        "alerts": [to_dict(a) for a in db.scalars(select(Alert).where(Alert.status == "open").order_by(Alert.created_at.desc()).limit(8))],
        "blocked_tasks": [{"id": t.id, "title": t.title, "status": t.status, "error": t.last_error} for t in blocked],
        "activity": [{"seq": x.seq, "ts": x.ts.isoformat(), "action": x.action, "actor": names.get(x.actor_id or "", "Sistema" if x.actor_type == "system" else "Propietario"), "outcome": x.outcome,
                      "entity_type": x.entity_type, "entity_id": x.entity_id} for x in act],
        "security_events": [{"ts": x.ts.isoformat(), "action": x.action, "data": x.data} for x in recent],
        "services": _services(db),
    }


@router.get("/office/live")
def office_live(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Estado en vivo de la oficina: cada agente con su tarea actual y último mensaje (ligero, para sondeo frecuente)."""
    msgs = db.scalars(select(Message).order_by(Message.created_at.desc()).limit(60)).all()
    last_by_agent: dict[str, Message] = {}
    for m in msgs:
        if m.sender_type == "agent" and m.sender_id and m.sender_id not in last_by_agent:
            last_by_agent[m.sender_id] = m
    pending_by_agent = {a: n for a, n in db.execute(select(Approval.requested_by_id, func.count()).where(Approval.status == "pending").group_by(Approval.requested_by_id)).all()}
    items = []
    for a in db.scalars(select(Agent).join(Agent.department).order_by(Agent.name)):
        cur = db.get(Task, a.current_task_id) if a.current_task_id else None
        if not cur and a.status == "waiting_approval":
            cur = db.scalar(select(Task).where(Task.assignee_agent_id == a.id, Task.status == "requires_approval").limit(1))
        lm = last_by_agent.get(a.id)
        queued = db.scalar(select(func.count()).select_from(Task).where(Task.assignee_agent_id == a.id, Task.status.in_(("assigned", "pending")))) or 0
        items.append({"id": a.id, "key": a.key, "name": a.name, "role_title": a.role_title, "avatar": a.avatar, "department_key": a.department.key, "status": a.status if a.enabled else "offline",
                      "task": {"id": cur.id, "title": cur.title, "status": cur.status} if cur else None, "queued": queued, "pending_approvals": pending_by_agent.get(a.id, 0),
                      "last_message": {"subject": lm.subject, "type": lm.type, "ts": lm.created_at.isoformat()} if lm else None})
    flow = []
    for m in msgs[:12]:
        flow.append({"id": m.id, "ts": m.created_at.isoformat(), "type": m.type, "subject": m.subject, "from": m.sender_id if m.sender_type == "agent" else m.sender_type, "to": m.recipient_agent_id or ("user" if m.recipient_user else None)})
    return {"agents": items, "flow": flow, "ts": utcnow().isoformat()}
