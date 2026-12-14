const ACTIONS: Record<string, string> = {
  "task.created": "creó una tarea", "task.transition": "cambió el estado de una tarea", "task.failure": "registró un fallo de tarea", "task.reassigned": "reasignó una tarea",
  "approval.requested": "solicitó una aprobación", "approval.approved": "aprobó una solicitud", "approval.rejected": "rechazó una solicitud", "approval.changes_requested": "pidió cambios",
  "approval.expired": "caducó una aprobación", "approval.revoked": "revocó una aprobación", "policy.approval_consumed": "ejecutó una acción aprobada", "policy.deny": "acción denegada por política",
  "quality.review": "validó un entregable", "project.created": "creó un proyecto", "project.completed": "completó un proyecto", "document.created": "creó un documento", "document.versioned": "versionó un documento",
  "memory.added": "añadió memoria", "workflow.client_onboarding.started": "inició la preventa de un cliente", "opportunity.won": "ganó una oportunidad", "auth.login": "inició sesión", "auth.login_failed": "intento de acceso fallido",
  "tool.denied": "herramienta denegada", "security.prompt_injection_flagged": "inyección de instrucciones detectada", "objective.created": "creó un objetivo", "finance.entry": "registró un movimiento contable",
};
export function humanAction(a: string): string {
  if (ACTIONS[a]) return ACTIONS[a];
  if (a.startsWith("tool.")) return `usó la herramienta ${a.slice(5)}`;
  return a;
}
export const DEPT_ORDER = ["direction", "operations", "quality", "research", "strategy", "development", "design", "marketing", "sales", "finance", "administration", "support"];
export const STATUS_ORDER = ["pending", "assigned", "in_execution", "in_review", "requires_approval", "blocked", "rejected", "completed"];
export const MSG_TYPES: Record<string, string> = {
  new_task: "Nueva tarea", info_request: "Solicitud de información", delivery: "Entrega", review_request: "Solicitud de revisión", incident: "Incidencia", blocker: "Bloqueo",
  approval_request: "Solicitud de aprobación", resolution: "Resolución", notification: "Notificación",
};
