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

## 6b. Sesión 2026-12-14 (Windows 11, sin Docker ni git)
- Repo bajado como zip a `C:\Users\secur\Desktop\PROYECTOS CLAUDE\ai-company-os` (sin `.git`; el remoto es `S4nz92/ai-company-os`, rama `master`).
- Corregido: `backend/app/tools/sandbox.py` importaba `resource`/`geteuid`/`preexec_fn`/`unshare` (solo Linux) y rompía la recolección de tests en Windows. Ahora es portable; en Windows el sandbox corre SIN límites ni aislamiento de red (solo para desarrollo; el real es Linux/Docker). El test de sandbox salta las comprobaciones de red y de escritura en `/etc` fuera de Linux.
- Verificado en Windows (Python 3.12, SQLite): backend 66 passed; frontend 9 passed y `tsc --noEmit` OK.
- Docker Desktop 4.102 (engine 29.10.1) y WSL 3.0.5 instalados con winget (tras habilitar WSL y Plataforma de máquina virtual y reiniciar).
- Verificado en esta máquina: `make_env.py` + `docker compose up -d --build` OK; postgres, redis, api sanos, worker iniciado y web sirviendo en :8080; login del propietario y listado de 13 agentes OK tanto por la API (:8000) como por el proxy nginx (:8080/api). Healthcheck de la API: `/health`.
- Objetivo completo en Docker (vía `POST /api/objectives` por nginx): worker en contenedor completó las 6 tareas (interpretar, plan operativo, investigación, estrategia, comunicación, informe) con el modelo mock.
- Corregido: el worker heredaba el HEALTHCHECK de la API (:8000) y salía `unhealthy`; `docker-compose.yml` lo desactiva para ese servicio.
- UI verificada en navegador (stack Docker, http://127.0.0.1:8080): login y las 12 secciones (Oficina, Dashboard, Tareas, Proyectos, Aprobaciones, Comunicación, Agentes, Organigrama, CRM, Finanzas, Documentación, Auditoría, Configuración) cargan con datos reales y sin errores de consola; "Verificar integridad" → cadena íntegra, 60 registros. Vista a ancho de panel estrecho (~480 px) correcta.
- Escrituras desde la UI verificadas (Docker, modelo mock, cliente ficticio example.com): "Nuevo cliente" → PRJ-0002 preventa (5 tareas) → aprobación L2 `send_proposal` (8.231,25 €) en pantalla → aprobar → CRM "Propuesta" → "Cliente acepta" → PRJ-0003 entrega (8/8 tareas completadas). Sin errores de consola. El `confirm()` de "Cliente acepta" hay que responderlo manualmente (el panel del navegador lo cancela por defecto). No hay SMTP configurado: la propuesta no sale de la bandeja interna.
- Datos de prueba creados en la BD de Docker: cliente "Empresa Prueba SL", PRJ-0001/0002/0003 (borrar con `docker compose down -v` si se quiere partir de cero).
- No verificado: registrar ingresos/gastos en Finanzas desde la UI (la rentabilidad sigue en 0 porque la contabilidad oficial la introduce una persona), rechazar/solicitar cambios en aprobaciones, backup/restore en contenedor, IA real.
- Sigue sin probarse (en Docker): PostgreSQL/Redis reales en esta máquina, IA real.

## 6c. Prueba de modelo real (2026-12-14): Ollama + qwen2.5:3b en CPU
- Instalado con winget: Ollama 0.40.22; modelo `qwen2.5:3b` (1,9 GB). PC: i5-1335U, 15,6 GB RAM, sin GPU dedicada.
- Config aplicada por API (persistida en la BD Docker, no en el repo): proveedor `ollama` con base_url `http://host.docker.internal:11434` (desde contenedor, `localhost` no es el host); perfil `ollama-llama3` cambiado a `qwen2.5:3b`, timeout 300 s, max_tokens 1500, habilitado. "Probar proveedor": OK (1,3 s). El contenedor api alcanza el host.
- Prueba: objetivo "Estudio de mercado… Aragón" (PRJ-0004) con el agente de Investigación (`research_lead`) usando qwen2.5:3b y el simulado de respaldo. Las llamadas tardan ~20–35 s cada una. El COO planificó correctamente (tareas interpretar y plan operativo completadas), pero la tarea de Investigación NO se completó: intento 1 «Tiempo máximo de ejecución superado» (`max_runtime`, runtime.py:174); intento 2 «máximo de pasos (12) sin finalizar» (el modelo repite `web_fetch`, llama a una herramienta inexistente y no entrega el informe con las 5 secciones exigidas). 0 errores del proveedor: el transporte funciona; falla el rendimiento/capacidad del modelo pequeño.
- Conclusión: el cableado de Ollama funciona, pero 3B en CPU no sirve para agentes con herramientas. Se devolvió `research_lead` al modelo simulado. Opciones: probar un modelo mayor/otra máquina con GPU, o usar API externa (Anthropic) para los agentes; subir `max_runtime`/`max_steps` solo si se usa un modelo local más lento.
- Pendiente tras esto: PRJ-0004 puede quedar con tareas pendientes/falladas (datos de prueba; `docker compose down -v` limpia).

## 7. Siguientes pasos sugeridos (no iniciados)
1. Ejecutar `docker compose up` en una máquina con Docker y corregir lo que falle.
2. Configurar un modelo real y comprobar la calidad de las salidas de los agentes.
3. Decidir sobre git (commit/repositorio) — aún no hecho.
4. Cubrir lo pendiente de la sección 5 según prioridad del negocio.
