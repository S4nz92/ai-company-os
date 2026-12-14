# Exportación de contexto del chat — AI Company OS

> Pega este fichero (o pide que lo lea) al empezar un chat nuevo. Resume la conversación sin inventar nada: lo no verificado está marcado. Complementa a `PROGRESO.md`, `ESTADO.md` y `ARQUITECTURA.md`.

## 1. Petición original del usuario (resumen fiel)
Crear **AI COMPANY OS**: una oficina empresarial de agentes de IA, con interfaz visual, construida como un equipo de ingeniería senior: funcional, modular, probada y documentada; sin afirmar nada no hecho ni probado. Requisitos principales del "prompt maestro":
- Organización: CEO, COO, Project Manager, 9 departamentos (investigación, estrategia, desarrollo, diseño, marketing, comercial, finanzas, administración, atención al cliente) y Calidad/auditoría independiente; un agente responsable por departamento; no crear agentes innecesarios.
- Tecnología preferida: Python + FastAPI, LangGraph, PostgreSQL (+pgvector), Redis, Docker Compose (Windows 11 + Docker Desktop/WSL2, portable a Linux), Ollama + APIs externas, n8n, Playwright, Git, Langfuse, React + TypeScript.
- Sistema multiagente: registro de agentes, comunicación estructurada, concurrencia con locks y reintentos, delegación autorizada y trazada, memoria en 3 niveles (operativa, conocimiento, histórica; PostgreSQL fuente de verdad).
- Autorizaciones humanas en el **backend**: Nivel 1 autonomía, Nivel 2 revisión, Nivel 3 autorización obligatoria (pagos, contratos, borrado, permisos…); aprobaciones específicas, con caducidad y revocación.
- Calidad independiente, tareas solo completadas con evidencia; gestor de modelos configurable; herramientas/conectores extensibles; secretos cifrados; protección contra prompt injection; observabilidad, alertas, resiliencia, backups.
- Panel con: Dashboard, Organigrama, Centro de agentes, Proyectos, Tareas (Kanban), Aprobaciones, Comunicación, Finanzas, Documentación, Auditoría, Configuración; datos reales, sin estadísticas ficticias.
- Pruebas obligatorias (backend, agentes, aprobaciones, frontend, seguridad) y una prueba integral "cliente nuevo → … → rentabilidad".
- Entregables: código, Docker, documentación (instalación, administración, uso, backup, informe de seguridad y de pruebas) y relación de funcionalidades terminadas/pendientes, distinguiendo terminado, probado, pendiente de configuración y no implementado.
- Reglas del equipo: no inventar resultados de pruebas, no declarar instalado lo que no lo está, no meter credenciales en código, trabajar por fases, informar de bloqueos.

## 2. Qué se hizo (todo en `/home/user/ai-company-os`)
- Commit local `4aeb569` en rama `master` (127 ficheros). Más tarde se añadió este fichero (ver sección 6).
- Backend FastAPI/SQLAlchemy/LangGraph, 31 tablas, migración Alembic `0001_esquema_inicial`, worker independiente `python -m app.worker_main`, 13 agentes sembrados, 22 herramientas, motor de políticas, aprobaciones, auditoría con cadena de hashes, gestor de modelos (mock, Ollama, Anthropic, OpenAI-compatible), memoria, documentos versionados, CRM, finanzas, alertas.
- Frontend React 19 + TypeScript + Vite con plano de **Oficina** en vivo y todas las secciones pedidas.
- Infra: `docker-compose.yml`, Dockerfiles (backend no root), nginx, `.env.example`, `infrastructure/scripts/{make_env.py,aicos.sh,aicos.ps1}`, LICENSE MIT.
- Docs: README y `documentation/` (ARQUITECTURA, INSTALACION, ADMINISTRACION, USO, SEGURIDAD, PRUEBAS, ESTADO, PROGRESO, este EXPORT_CHAT).

## 3. Verificado en la sesión (ejecutado)
Backend 66 tests OK en SQLite y en PostgreSQL 16 + Redis 7 reales · frontend 9 tests, typecheck y build OK · Alembic up/down/up/check OK · API y worker separados sobre BD migrada (objetivo completó 6 tareas) · backup/restore con pg_dump/psql OK · `docker compose config` válido · capturas Playwright sin errores de consola. Defectos hallados y corregidos: sandbox escribía en `/etc` como root; carrera de siembra API/worker.

## 4. No verificado / no implementado
No probado: `docker compose up` (no hay daemon Docker en el contenedor), Windows 11, IA real (proveedores solo con transporte simulado), SMTP real, n8n real, carga alta.
No implementado: Langfuse, pgvector como columna/índice (v1 usa similitud en la app), herramientas Playwright/calendario/formularios/Git, integración bancaria y firma, sandbox en contenedor, HTTPS integrado, 2FA/SSO, crear/eliminar agentes desde la UI, WebSocket (la UI sondea), E2E de navegador automatizadas, notificaciones al propietario, i18n.
**Importante:** el modelo por defecto es un **simulador determinista** (plantillas), no IA real.

## 5. Decisiones clave
Cola de tareas en PostgreSQL (claim atómico + bloqueo por agente); Redis opcional solo para rate limit · políticas default-deny en backend; aprobación = hash exacto de acción+payload, un solo uso, caduca, revocable; L3 solo propietario · tarea `completed` solo con validación de Calidad + evidencias; Calidad nunca valida su trabajo ni recibe tareas de ejecución · contabilidad oficial solo la introduce una persona (agentes solo estimaciones) · pagos: aun aprobados, solo registran una orden para ejecución humana.

## 6. Estado de GitHub (pendiente)
El usuario pidió subir el proyecto a GitHub. **No se ha subido.** La sesión no tiene credenciales válidas: el token de `gh` es inválido, la API devolvió 403 al crear repos ("sessions are bound to their configured repositories") y `add_repo` no encontró `S4nz92/ai-company-os` (no existe o sin acceso). El usuario preguntó si podía hacerlo por navegador: no hay navegador con su sesión conectado y no se deben usar sus credenciales.
Siguiente paso: el usuario crea un repo vacío en GitHub y da `usuario/repo`; entonces `add_repo` (access=push) y `git push -u origin master`; o lo hace él con:
```bash
git remote add origin https://github.com/<usuario>/ai-company-os.git && git push -u origin master
```

## 7. Cómo reanudar
```bash
cd /home/user/ai-company-os && . .venv/bin/activate
cd backend && python -m pytest tests -q          # 66 tests (SQLite)
uvicorn app.main:app --port 8000                  # login dev: owner@example.com / owner-dev-password
cd ../frontend && npm install && npm run dev      # http://localhost:5173
```
Si el contenedor se reciclara, `.venv` y `node_modules` hay que recrearlos (`pip install -r backend/requirements-dev.txt`, `npm install`); el código solo persiste si se ha subido a un remoto.

## 8. Siguientes pasos acordados/sugeridos
1. Resolver el push a GitHub (sección 6). 2. Probar `docker compose up` en una máquina con Docker. 3. Configurar un modelo real y evaluar la calidad de los agentes. 4. Priorizar lo no implementado (sección 4).

## 10. Sesión 2 (2026-12-14, Windows 11) — estado actual
- El repo existe: https://github.com/S4nz92/ai-company-os (rama `master`, público). Trabajo local en `C:\Users\secur\Desktop\PROYECTOS CLAUDE\ai-company-os` (se bajó como zip; sin credenciales de GitHub en esta sesión, ver sección 6 de PROGRESO.md para el estado del push).
- Cambios de código: `backend/app/tools/sandbox.py` portable a Windows (sin límites/aislamiento fuera de Linux); test de sandbox salta comprobaciones solo-Linux; `docker-compose.yml` desactiva el healthcheck del worker (heredaba el de la API y salía `unhealthy`).
- Instalado en el PC: Docker Desktop 4.102 (engine 29.10.1), WSL 3.0.5 (winget). Stack levantado con `python infrastructure/scripts/make_env.py` + `docker compose up -d --build`; web http://127.0.0.1:8080, API :8000. Contraseña del propietario en `.env` (`AICOS_OWNER_PASSWORD`, no se versiona).
- Verificado: backend 66 tests y frontend 9 tests en Windows; Docker compose OK; objetivo completo (6 tareas); UI en navegador (13 secciones, auditoría íntegra); escrituras UI: Nuevo cliente → aprobación L2 → Cliente acepta → proyecto de entrega 8/8.
- Pendiente: modelo real (Ollama o API externa; los proveedores solo se probaron con transporte simulado), ingresos/gastos en Finanzas desde la UI, rechazar aprobaciones, backup/restore en contenedor.
- Datos de prueba en la BD Docker: cliente ficticio "Empresa Prueba SL", PRJ-0001/2/3 (`docker compose down -v` para borrar).
- Nota de uso del navegador integrado: bloquea `confirm()`; para "Cliente acepta" hay que sobrescribir `window.confirm = () => true`.

## 9. Preferencias del usuario observadas
Habla español; quiere trabajo real y verificable, sin afirmaciones no probadas; pide guardar el avance para no perder contexto.
