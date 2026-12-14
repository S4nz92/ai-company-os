# Manual de administración
- **Roles**: owner (todo, L3, permisos de agentes, presupuesto) · admin (config, finanzas, aprobaciones L2) · manager (crear proyectos/tareas/documentos, CRM) · viewer (lectura).
- **Modelos**: proveedores (mock/ollama/openai_compat/anthropic), perfiles con precio por M tokens, modelo principal y alternativo por agente, límites por agente (`max_steps`, `max_cost_usd_per_task`) y presupuesto mensual global (el backend bloquea tareas al agotarlo).
- **Agentes**: activar/desactivar; cambiar permisos (acciones) solo el propietario y queda auditado.
- **Herramientas**: activar/desactivar; cada una declara su acción de política y límite por minuto.
- **Alertas**: errores de modelo repetidos, tareas bloqueadas/sin latido, presupuesto IA ≥80 %, aprobaciones >4 h, agentes inactivos con cola, worker caído.
- **Auditoría**: `Auditoría → Verificar integridad` recalcula la cadena de hashes.
- **Backups**: `aicos backup` (pg_dump comprimido en `backups/`); restaurar con `aicos restore <fichero>` (pide confirmación). Probar la restauración periódicamente en un entorno aparte. Respalda también `.env` (sin él los secretos cifrados no se pueden descifrar).
- **Rotación de `AICOS_SECRETS_KEY`**: no automatizada; volver a introducir las API keys tras cambiarla.
- **Recuperación**: si el worker muere, las tareas `in_execution` sin latido (>`AICOS_TASK_STALE_SECONDS`) vuelven a la cola y se reanudan desde su checkpoint.
