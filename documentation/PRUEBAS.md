# Informe de pruebas (ejecutado en este entorno)
| Suite | Resultado |
|---|---|
| Backend (pytest) sobre **SQLite** | 66 passed |
| Backend (pytest) sobre **PostgreSQL 16 + Redis 7 reales** | 66 passed |
| Frontend (vitest) | 9 passed |
| Typecheck TypeScript / build Vite | OK |
| Alembic: upgrade → downgrade base → upgrade → `check` | OK (sin diferencias) |
| API y worker en procesos separados sobre BD migrada (objetivo completo) | OK (6 tareas completadas) |
| Backup/restore con `pg_dump`/`psql` (mismos comandos que los scripts) | OK |
| `docker compose config` | válido |
| Captura de pantalla con Playwright contra backend real | OK, sin errores de consola |

Cobertura por área: **E2E empresarial** (cliente→investigación→análisis→costes→propuesta→aprobación→proyecto→ejecución→defecto detectado por QA→corrección→revalidación→informe→rentabilidad, auditoría íntegra) · **aprobaciones** (permitida, bloqueada, aprobada, rechazada, caducada, revocada, payload distinto, otro agente, acción desconocida, herramienta deshabilitada, L3 solo propietario) · **seguridad** (401, RBAC, rate limit, secretos, inyección, SSRF, sandbox, confidencialidad, manipulación de auditoría, validación) · **orquestación** (dependencias, completitud con evidencia, independencia QA, delegación, claims atómicos concurrentes, 1 tarea/agente, locks, versionado, recuperación, backoff, presupuesto, aislamiento de fallos, flujo de objetivos) · **modelos** (formato Ollama/Anthropic/OpenAI-compat con transporte simulado, fallback, costes, límites) · **memoria** (dedupe, versionado, inmutabilidad, obsolescencia, acceso).
## No probado
`docker compose up` real (no hay daemon Docker en este entorno; solo se validó la sintaxis) · proveedores de IA reales (solo transportes simulados) · SMTP real · n8n real · Windows 11 · carga/concurrencia alta · navegadores distintos de Chromium · el test de red del sandbox depende del kernel.
## Cómo ejecutar
`cd backend && pytest` · con PostgreSQL: `AICOS_TEST_DATABASE_URL=postgresql://... AICOS_REDIS_URL=redis://... pytest` · `cd frontend && npm test`.
