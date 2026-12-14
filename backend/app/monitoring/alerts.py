"""Alertas calculadas desde el estado real: errores repetidos, bloqueos, costes, agentes inactivos, aprobaciones, servicios."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..database.base import utcnow
from ..database.models import Agent, Alert, Approval, LLMCall, Setting, Task, ToolExecution
from ..gateway.gateway import month_spend, monthly_budget


def _raise(db: Session, kind: str, key: str, msg: str, sev: str = "warning", et: str | None = None, eid: str | None = None) -> None:
    ex = db.scalar(select(Alert).where(Alert.dedupe_key == key, Alert.status.in_(("open", "ack"))))
    if ex:
        ex.message = msg
        return
    db.add(Alert(kind=kind, severity=sev, message=msg, entity_type=et, entity_id=eid, dedupe_key=key))


def _resolve(db: Session, key: str) -> None:
    for a in db.scalars(select(Alert).where(Alert.dedupe_key == key, Alert.status.in_(("open", "ack")))):
        a.status, a.resolved_at = "resolved", utcnow()


def evaluate_alerts(db: Session) -> None:
    now = utcnow()
    # tareas bloqueadas (las crea además handle_failure; aquí se auto-resuelven)
    for a in db.scalars(select(Alert).where(Alert.kind == "task_blocked", Alert.status == "open")):
        t = db.get(Task, a.entity_id) if a.entity_id else None
        if t and t.status != "blocked":
            a.status, a.resolved_at = "resolved", now
    # errores repetidos de LLM / herramientas
    since = now - dt.timedelta(minutes=15)
    llm_err = db.scalar(select(func.count()).select_from(LLMCall).where(LLMCall.status == "error", LLMCall.ts >= since)) or 0
    (_raise(db, "llm_errors", "llm_errors", f"{llm_err} errores de modelo en 15 min", "critical") if llm_err >= 3 else _resolve(db, "llm_errors"))
    tool_err = db.scalar(select(func.count()).select_from(ToolExecution).where(ToolExecution.status == "error", ToolExecution.ts >= since)) or 0
    (_raise(db, "tool_errors", "tool_errors", f"{tool_err} errores de herramientas en 15 min", "warning") if tool_err >= 5 else _resolve(db, "tool_errors"))
    # costes
    spend, budget = month_spend(db), monthly_budget(db)
    if budget > 0 and spend >= 0.8 * budget:
        _raise(db, "ai_budget", "ai_budget", f"Consumo de IA {spend:.2f} USD = {100 * spend / budget:.0f}% del presupuesto mensual ({budget:.2f})", "critical" if spend >= budget else "warning")
    else:
        _resolve(db, "ai_budget")
    # aprobaciones pendientes antiguas
    old = db.scalar(select(func.count()).select_from(Approval).where(Approval.status == "pending", Approval.created_at < now - dt.timedelta(hours=4))) or 0
    (_raise(db, "approvals_pending", "approvals_pending", f"{old} aprobación(es) llevan más de 4 h sin resolver", "warning") if old else _resolve(db, "approvals_pending"))
    # tareas atascadas en ejecución
    stuck = db.scalar(select(func.count()).select_from(Task).where(Task.status == "in_execution", Task.heartbeat_at < now - dt.timedelta(seconds=get_settings().task_stale_seconds))) or 0
    (_raise(db, "stuck_tasks", "stuck_tasks", f"{stuck} tarea(s) sin latido: posible worker caído", "critical") if stuck else _resolve(db, "stuck_tasks"))
    # agentes con tareas asignadas pero inactivos
    for ag in db.scalars(select(Agent).where(Agent.enabled.is_(True))):
        waiting = db.scalar(select(func.count()).select_from(Task).where(Task.assignee_agent_id == ag.id, Task.status == "assigned", Task.created_at < now - dt.timedelta(minutes=30))) or 0
        key = f"agent_idle:{ag.id}"
        (_raise(db, "agent_idle", key, f"{ag.name} tiene {waiting} tarea(s) asignadas sin atender desde hace >30 min", "warning", "agent", ag.id) if waiting and ag.status == "idle" else _resolve(db, key))
    # worker caído
    hb = db.get(Setting, "worker_heartbeat")
    alive = False
    if hb and hb.value:
        try:
            alive = (now - dt.datetime.fromisoformat(hb.value["ts"])).total_seconds() < 30
        except Exception:  # noqa: BLE001
            alive = False
    pending_work = db.scalar(select(func.count()).select_from(Task).where(Task.status.in_(("assigned", "in_review")))) or 0
    (_raise(db, "worker_down", "worker_down", "El worker no responde y hay trabajo en cola", "critical") if (not alive and pending_work) else _resolve(db, "worker_down"))
