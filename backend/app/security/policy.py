"""Motor de políticas: decide en el BACKEND qué puede hacer cada agente.

Nivel 1 = autonomía · Nivel 2 = revisión humana previa · Nivel 3 = autorización obligatoria.
Las aprobaciones son específicas (hash de la acción + datos), caducan, se consumen una sola vez y pueden revocarse.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..database.base import utcnow
from ..database.models import Agent, Approval, Task
from .audit import audit


@dataclass(frozen=True)
class ActionDef:
    level: int
    description: str
    risks: tuple[str, ...] = ()


ACTIONS: dict[str, ActionDef] = {
    # Nivel 1 — autonomía
    "research": ActionDef(1, "Investigar información"),
    "web_fetch": ActionDef(1, "Leer una página web pública (contenido no confiable)"),
    "memory_read": ActionDef(1, "Consultar memoria empresarial"),
    "memory_write": ActionDef(1, "Escribir en la memoria empresarial"),
    "read_document": ActionDef(1, "Leer documentos"),
    "create_document": ActionDef(1, "Crear documentos internos"),
    "update_document": ActionDef(1, "Crear nuevas versiones de documentos internos"),
    "create_task": ActionDef(1, "Crear tareas"),
    "delegate_task": ActionDef(1, "Delegar subtareas (si el agente está autorizado)"),
    "plan_project": ActionDef(1, "Planificar proyectos y tareas"),
    "send_internal_message": ActionDef(1, "Enviar mensajes internos"),
    "run_code_sandbox": ActionDef(1, "Ejecutar código en el sandbox aislado"),
    "crm_write": ActionDef(1, "Registrar datos internos en el CRM (borradores)"),
    "finance_estimate": ActionDef(1, "Calcular y registrar ESTIMACIONES financieras (no contabilidad oficial)"),
    "generate_report": ActionDef(1, "Generar informes internos"),
    # Nivel 2 — revisión humana antes de producción
    "send_commercial_email": ActionDef(2, "Enviar comunicación comercial por email", ("Comunicación externa en nombre de la empresa",)),
    "send_proposal": ActionDef(2, "Enviar una propuesta comercial al cliente", ("Compromiso comercial visible al cliente", "Precio y alcance expuestos")),
    "publish_content": ActionDef(2, "Publicar contenido", ("Contenido público bajo la marca",)),
    "launch_campaign": ActionDef(2, "Lanzar una campaña", ("Gasto publicitario", "Reputación de marca")),
    "modify_client_site": ActionDef(2, "Modificar la página de un cliente", ("Cambio en producción de un tercero",)),
    "issue_external_document": ActionDef(2, "Emitir un documento externo", ("Documento con validez frente a terceros",)),
    "call_external_automation": ActionDef(2, "Lanzar una automatización externa (n8n/webhook)", ("Efectos laterales en sistemas externos",)),
    # Nivel 3 — autorización obligatoria explícita
    "make_payment": ActionDef(3, "Realizar un pago", ("Salida de dinero irreversible",)),
    "hire_service": ActionDef(3, "Contratar un servicio", ("Compromiso económico",)),
    "sign_contract": ActionDef(3, "Firmar un contrato", ("Obligación legal",)),
    "commit_financials": ActionDef(3, "Asumir un compromiso económico", ("Compromiso económico",)),
    "delete_data": ActionDef(3, "Borrar información importante", ("Pérdida de datos",)),
    "change_admin_permissions": ActionDef(3, "Cambiar permisos administrativos", ("Escalada de privilegios",)),
    "legal_action": ActionDef(3, "Ejecutar una acción legal", ("Consecuencias legales",)),
    "financial_operation": ActionDef(3, "Realizar una operación financiera", ("Operación bancaria/financiera",)),
    "share_confidential_data": ActionDef(3, "Compartir datos confidenciales con terceros", ("Fuga de información",)),
}


def action_level(action_key: str) -> int | None:
    a = ACTIONS.get(action_key)
    return a.level if a else None


def payload_hash(action_key: str, payload: dict) -> str:
    canon = json.dumps({"action": action_key, "payload": payload}, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)
    return hashlib.sha256(canon.encode()).hexdigest()


@dataclass
class Decision:
    allowed: bool
    requires_approval: bool = False
    level: int = 1
    reason: str = ""
    approval_id: str | None = None
    code: str = "ok"  # ok|unknown_action|not_permitted|agent_disabled|approval_required|rejected|consumed
    meta: dict = field(default_factory=dict)


def _consume(db: Session, approval_id: str) -> bool:
    """Consumo atómico de un solo uso: solo prospera si sigue 'approved' y vigente."""
    now = utcnow()
    res = db.execute(
        update(Approval)
        .where(Approval.id == approval_id, Approval.status == "approved", Approval.expires_at > now)
        .values(status="consumed", consumed_at=now)
    )
    return res.rowcount == 1


def evaluate(
    db: Session,
    agent: Agent,
    action_key: str,
    payload: dict,
    *,
    task: Task | None = None,
    description: str | None = None,
    estimated_cost: float = 0.0,
    affected_data: list | None = None,
    create_request: bool = True,
) -> Decision:
    adef = ACTIONS.get(action_key)
    if adef is None:
        audit(db, "agent", agent.id, "policy.deny", "action", action_key, {"reason": "unknown_action"}, "denied")
        return Decision(False, level=0, reason=f"Acción desconocida '{action_key}': denegada por defecto", code="unknown_action")
    if not agent.enabled or agent.status == "offline":
        audit(db, "agent", agent.id, "policy.deny", "action", action_key, {"reason": "agent_disabled"}, "denied")
        return Decision(False, level=adef.level, reason="Agente deshabilitado", code="agent_disabled")
    if action_key not in (agent.actions or []):
        audit(db, "agent", agent.id, "policy.deny", "action", action_key, {"reason": "not_permitted"}, "denied")
        return Decision(False, level=adef.level, reason=f"El agente '{agent.key}' no tiene permiso para '{action_key}'", code="not_permitted")
    if adef.level == 1:
        return Decision(True, level=1)

    h = payload_hash(action_key, payload)
    now = utcnow()
    approved = db.scalars(
        select(Approval)
        .where(Approval.payload_hash == h, Approval.status == "approved", Approval.requested_by_id == agent.id, Approval.expires_at > now)
        .order_by(Approval.created_at)
    ).first()
    if approved and _consume(db, approved.id):
        audit(db, "agent", agent.id, "policy.approval_consumed", "approval", approved.id, {"action": action_key})
        return Decision(True, level=adef.level, approval_id=approved.id, reason="Aprobación específica consumida")

    latest = db.scalars(
        select(Approval).where(Approval.payload_hash == h, Approval.requested_by_id == agent.id).order_by(Approval.created_at.desc())
    ).first()
    if latest and latest.status == "pending" and latest.expires_at > now:
        return Decision(False, True, adef.level, "Pendiente de aprobación humana", latest.id, "approval_required")
    if latest and latest.status == "rejected":
        return Decision(False, False, adef.level, f"Acción rechazada por el propietario: {latest.resolution_note or 's/n'}", latest.id, "rejected")
    if latest and latest.status == "revoked":
        return Decision(False, False, adef.level, "La aprobación fue revocada", latest.id, "rejected")
    if not create_request:
        return Decision(False, True, adef.level, "Requiere aprobación", None, "approval_required")

    ap = Approval(
        action_key=action_key, level=adef.level, description=description or adef.description,
        requested_by_type="agent", requested_by_id=agent.id, task_id=task.id if task else None,
        project_id=task.project_id if task else None, risks=list(adef.risks), estimated_cost=estimated_cost,
        affected_data=affected_data or [], payload=payload, payload_hash=h, status="pending",
        expires_at=now + dt.timedelta(hours=get_settings().approval_ttl_hours),
        correlation_id=None,
    )
    from ..core.logging import get_correlation_id

    ap.correlation_id = get_correlation_id()
    db.add(ap)
    db.flush()
    audit(db, "agent", agent.id, "approval.requested", "approval", ap.id, {"action": action_key, "level": adef.level, "task_id": ap.task_id})
    from ..core.notify import notify_owner

    from ..core.telegram_bot import MAX_LEVEL, buttons_for

    tail = "Responde aquí." if adef.level <= MAX_LEVEL else "Por su importe/riesgo, resuélvelo en la app (Aprobaciones)."
    notify_owner(f"🔔 {agent.name} ({agent.role_title}) pide aprobación nivel {adef.level}:\n{ap.description}\n\n{tail}", buttons=buttons_for(ap.id, adef.level))
    return Decision(False, True, adef.level, "Se ha solicitado aprobación humana", ap.id, "approval_required")
