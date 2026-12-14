# Registro de avance — AI Company OS (punto de reanudación)

Fecha: 2026-12-14 · Ubicación: `/home/user/ai-company-os` (sin commit ni push; no es repositorio remoto).
Documento factual: todo lo marcado como verificado se ejecutó en la sesión; lo demás se indica como no probado/pendiente.

## 1. Qué existe
- `backend/` FastAPI + SQLAlchemy + LangGraph (app/: api, core, database, security, approvals, agents, gateway, tools, tasks, projects, quality, orchestration, memory, documents, finance, monitoring). Migración Alembic `0001_esquema_inicial`. `app/worker_main.py` = worker independiente.
- `frontend/` React 19 + TS + Vite (features/: office, dashboard, agents, org, projects, tasks, approvals, messages, crm, finance, documents, audit, settings, auth).
- `infrastructure/scripts/` make_env.py, aicos.sh, aicos.ps1 · `docker-compose.yml`, Dockerfiles, nginx.conf, `.env.example`, LICENSE (MIT), `.gitignore`.
- `documentation/`: ARQUITECTURA, INSTALACION, ADMINISTRACION, USO, SEGURIDAD, PRUEBAS, ESTADO, y este PROGRESO.
- Entorno local de trabajo: `.venv/` (Python 3.13) y `frontend/node_modules` (no versionar).

## 2. Resultados verificados
- Backend pytest: 66 passed en SQLite y 66 passed en PostgreSQL 16 + Redis 7 reales.
- Frontend vitest: 9 passed; `tsc --noEmit` y `vite build` OK.
- Alembic upgrade→downgrade base→upgrade→check: OK.
- API y worker separados sobre BD migrada: un objetivo completó 6 tareas.
- pg_dump/psql backup y restore: OK. `docker compose config`: válido.
- Capturas Playwright contra backend real: sin errores de consola.
- Corregido en la sesión: sandbox escribía en /etc como root (ahora usuario nobody tras `unshare -n`); carrera de siembra API/worker (el worker ya no siembra y la semilla tolera IntegrityError).

## 3. Decisiones de diseño clave
- Modelo por defecto: proveedor `mock` simulado y determinista (no es IA real). Proveedores reales (Ollama, Anthropic, OpenAI-compatible) implementados pero solo probados con transporte HTTP simulado.
- Cola de tareas en PostgreSQL (claim atómico + bloqueo por agente); Redis opcional solo para límites de ritmo.
- Políticas L1/L2/L3 en backend; aprobación = hash exacto de acción+payload, un solo uso, caduca, revocable; L3 solo propietario.
- Tarea `completed` solo con validación de Calidad superada y evidencias. Calidad nunca valida su propio trabajo ni recibe tareas de ejecución.
- Contabilidad: ingresos/gastos oficiales los introduce una persona; los agentes solo registran estimaciones.
- Flujos: cliente nuevo (preventa → aprobación de envío → CRM "Cliente acepta" → proyecto de entrega planificado por el PM) y objetivos (CEO → COO → plan).

## 4. NO probado
`docker compose up` real (no hay demonio Docker en el entorno), Windows 11, proveedores de IA reales, SMTP real, n8n real, carga alta, navegadores distintos de Chromium.

## 5. NO implementado (ver ESTADO.md)
Langfuse · pgvector en BD (v1 compara embeddings hash en la app) · herramientas Playwright/calendario/formularios/Git · integración bancaria y firma · sandbox en contenedor · HTTPS integrado, 2FA/SSO · crear/eliminar agentes desde la UI · WebSocket (la UI sondea) · pruebas E2E de navegador automatizadas · notificaciones push/email al propietario · i18n.

## 6. Cómo reanudar
```bash
cd /home/user/ai-company-os
. .venv/bin/activate
cd backend && python -m pytest tests -q                      # 66 tests (SQLite)
# PostgreSQL de prueba: initdb en /tmp/pgdata, puerto 55432, usuario aicos/aicos-test-pw, BD aicos_test
# AICOS_TEST_DATABASE_URL=postgresql://aicos:aicos-test-pw@127.0.0.1:55432/aicos_test AICOS_REDIS_URL=redis://127.0.0.1:56379/0 python -m pytest tests -q
uvicorn app.main:app --port 8000                              # login dev: owner@example.com / owner-dev-password
cd ../frontend && npm run dev                                 # http://localhost:5173
```
(El PostgreSQL y Redis de /tmp se detuvieron al terminar; hay que volver a levantarlos si se quiere repetir la prueba contra ellos.)

## 7. Siguientes pasos sugeridos (no iniciados)
1. Ejecutar `docker compose up` en una máquina con Docker y corregir lo que falle.
2. Configurar un modelo real y comprobar la calidad de las salidas de los agentes.
3. Decidir sobre git (commit/repositorio) — aún no hecho.
4. Cubrir lo pendiente de la sección 5 según prioridad del negocio.
