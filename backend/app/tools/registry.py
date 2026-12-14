"""Registro de herramientas extensible + gestor de ejecución (permisos, validación, límites, registro)."""
from __future__ import annotations

import datetime as dt
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import jsonschema
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.crypto import redact
from ..core.logging import get_correlation_id
from ..database.base import utcnow
from ..database.models import Agent, Task, ToolDef, ToolExecution
from ..security import policy
from ..security.audit import audit

log = logging.getLogger("aicos.tools")


class ToolError(Exception):
    """Error esperado de una herramienta (mensaje apto para el agente)."""


@dataclass
class ToolContext:
    db: Session
    agent: Agent
    task: Task | None


@dataclass
class ToolSpec:
    key: str
    name: str
    description: str
    action: str
    input_schema: dict
    handler: Callable[[ToolContext, dict], dict]
    output_schema: dict = field(default_factory=lambda: {"type": "object"})
    untrusted_output: bool = False
    rate_per_min: int = 30
    connector: str = "internal"
    describe: Callable[[ToolContext, dict], tuple[str, float, list]] | None = None


TOOLS: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    TOOLS[spec.key] = spec
    return spec


def sync_tool_defs(db: Session) -> None:
    """Persiste el catálogo en BD conservando el flag 'enabled' que haya fijado el administrador."""
    from . import builtin  # noqa: F401  (registra las herramientas)

    for s in TOOLS.values():
        row = db.get(ToolDef, s.key)
        if row is None:
            db.add(ToolDef(key=s.key, name=s.name, description=s.description, action=s.action, connector=s.connector, input_schema=s.input_schema,
                           output_schema=s.output_schema, limits={"rate_per_min": s.rate_per_min}, enabled=True))
        else:
            row.name, row.description, row.action, row.connector = s.name, s.description, s.action, s.connector
            row.input_schema, row.output_schema, row.limits = s.input_schema, s.output_schema, {"rate_per_min": s.rate_per_min}
    db.flush()


@dataclass
class ToolOutcome:
    status: str  # ok | error | denied | approval_required
    output: dict = field(default_factory=dict)
    error: str | None = None
    approval_id: str | None = None
    execution_id: str | None = None
    untrusted: bool = False


def _record(ctx: ToolContext, key: str, status: str, inp: dict, out: dict, error: str | None, ms: int, approval_id: str | None = None) -> ToolExecution:
    ex = ToolExecution(tool_key=key, agent_id=ctx.agent.id, task_id=ctx.task.id if ctx.task else None, status=status, input=redact(inp),
                       output=redact(out) if status == "ok" else {}, error=error, approval_id=approval_id, duration_ms=ms, correlation_id=get_correlation_id())
    ctx.db.add(ex)
    ctx.db.flush()
    return ex


def _cap(out: dict, limit: int = 20000) -> dict:
    s = json.dumps(out, default=str, ensure_ascii=False)
    if len(s) <= limit:
        return out
    return {"truncated": True, "preview": s[:limit]}


def execute(ctx: ToolContext, key: str, args: Any) -> ToolOutcome:
    from . import builtin  # noqa: F401

    db, agent = ctx.db, ctx.agent
    args = args if isinstance(args, dict) else {}
    spec = TOOLS.get(key)
    if spec is None:
        audit(db, "agent", agent.id, "tool.denied", "tool", key, {"reason": "unknown_tool"}, "denied")
        return ToolOutcome("denied", error=f"Herramienta inexistente: {key}")
    row = db.get(ToolDef, key)
    if row is not None and not row.enabled:
        _record(ctx, key, "denied", args, {}, "Herramienta deshabilitada", 0)
        return ToolOutcome("denied", error="Herramienta deshabilitada por el administrador")
    if key not in (agent.tools or []):
        audit(db, "agent", agent.id, "tool.denied", "tool", key, {"reason": "not_authorized_for_agent"}, "denied")
        _record(ctx, key, "denied", args, {}, "Herramienta no autorizada para este agente", 0)
        return ToolOutcome("denied", error=f"La herramienta '{key}' no está autorizada para el agente '{agent.key}'")
    try:
        jsonschema.validate(args, spec.input_schema)
    except jsonschema.ValidationError as e:
        _record(ctx, key, "error", args, {}, f"Entrada inválida: {e.message}", 0)
        return ToolOutcome("error", error=f"Entrada inválida: {e.message}")
    n = db.scalar(select(func.count()).select_from(ToolExecution).where(ToolExecution.agent_id == agent.id, ToolExecution.tool_key == key,
                                                                          ToolExecution.ts >= utcnow() - dt.timedelta(minutes=1))) or 0
    if n >= spec.rate_per_min:
        _record(ctx, key, "denied", args, {}, "Límite de uso por minuto", 0)
        return ToolOutcome("denied", error="Límite de uso de la herramienta alcanzado; inténtalo más tarde")

    desc, cost, affected = (spec.describe(ctx, args) if spec.describe else (None, 0.0, []))
    decision = policy.evaluate(db, agent, spec.action, args, task=ctx.task, description=desc, estimated_cost=cost, affected_data=affected)
    if not decision.allowed:
        if decision.requires_approval:
            ex = _record(ctx, key, "approval_required", args, {}, decision.reason, 0, decision.approval_id)
            return ToolOutcome("approval_required", error=decision.reason, approval_id=decision.approval_id, execution_id=ex.id)
        ex = _record(ctx, key, "denied", args, {}, decision.reason, 0, decision.approval_id)
        return ToolOutcome("denied", error=decision.reason, execution_id=ex.id)

    t0 = time.monotonic()
    try:
        out = _cap(spec.handler(ctx, args))
        ms = int((time.monotonic() - t0) * 1000)
        ex = _record(ctx, key, "ok", args, out, None, ms, decision.approval_id)
        audit(db, "agent", agent.id, f"tool.{key}", "tool_execution", ex.id, {"task_id": ctx.task.id if ctx.task else None, "approval_id": decision.approval_id})
        if ctx.task:
            from ..tasks.service import add_evidence

            add_evidence(db, ctx.task.id, "tool_execution", f"{key} ejecutada correctamente", "tool_execution", ex.id, {"tool": key, "approval_id": decision.approval_id})
        return ToolOutcome("ok", output=out, execution_id=ex.id, untrusted=spec.untrusted_output, approval_id=decision.approval_id)
    except ToolError as e:
        db.rollback()  # deshace efectos parciales (incluido el consumo de la aprobación: nada llegó a ejecutarse)
        ex = _record(ctx, key, "error", args, {}, str(e), int((time.monotonic() - t0) * 1000), decision.approval_id)
        return ToolOutcome("error", error=str(e), execution_id=ex.id)
    except Exception as e:  # noqa: BLE001
        log.exception("Fallo inesperado en herramienta %s", key)
        db.rollback()
        ex = _record(ctx, key, "error", args, {}, f"Fallo interno: {type(e).__name__}", int((time.monotonic() - t0) * 1000), decision.approval_id)
        return ToolOutcome("error", error=f"Fallo interno de la herramienta ({type(e).__name__})", execution_id=ex.id)
