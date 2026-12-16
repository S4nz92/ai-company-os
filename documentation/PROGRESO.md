# Registro de avance â€” AI Company OS (punto de reanudaciÃ³n)

Fecha: 2026-12-14 Â· UbicaciÃ³n: `/home/user/ai-company-os` (sin commit ni push; no es repositorio remoto).
Documento factual: todo lo marcado como verificado se ejecutÃ³ en la sesiÃ³n; lo demÃ¡s se indica como no probado/pendiente.

## 1. QuÃ© existe
- `backend/` FastAPI + SQLAlchemy + LangGraph (app/: api, core, database, security, approvals, agents, gateway, tools, tasks, projects, quality, orchestration, memory, documents, finance, monitoring). MigraciÃ³n Alembic `0001_esquema_inicial`. `app/worker_main.py` = worker independiente.
- `frontend/` React 19 + TS + Vite (features/: office, dashboard, agents, org, projects, tasks, approvals, messages, crm, finance, documents, audit, settings, auth).
- `infrastructure/scripts/` make_env.py, aicos.sh, aicos.ps1 Â· `docker-compose.yml`, Dockerfiles, nginx.conf, `.env.example`, LICENSE (MIT), `.gitignore`.
- `documentation/`: ARQUITECTURA, INSTALACION, ADMINISTRACION, USO, SEGURIDAD, PRUEBAS, ESTADO, y este PROGRESO.
- Entorno local de trabajo: `.venv/` (Python 3.13) y `frontend/node_modules` (no versionar).

## 2. Resultados verificados
- Backend pytest: 66 passed en SQLite y 66 passed en PostgreSQL 16 + Redis 7 reales.
- Frontend vitest: 9 passed; `tsc --noEmit` y `vite build` OK.
- Alembic upgradeâ†’downgrade baseâ†’upgradeâ†’check: OK.
- API y worker separados sobre BD migrada: un objetivo completÃ³ 6 tareas.
- pg_dump/psql backup y restore: OK. `docker compose config`: vÃ¡lido.
- Capturas Playwright contra backend real: sin errores de consola.
- Corregido en la sesiÃ³n: sandbox escribÃ­a en /etc como root (ahora usuario nobody tras `unshare -n`); carrera de siembra API/worker (el worker ya no siembra y la semilla tolera IntegrityError).

## 3. Decisiones de diseÃ±o clave
- Modelo por defecto: proveedor `mock` simulado y determinista (no es IA real). Proveedores reales (Ollama, Anthropic, OpenAI-compatible) implementados pero solo probados con transporte HTTP simulado.
- Cola de tareas en PostgreSQL (claim atÃ³mico + bloqueo por agente); Redis opcional solo para lÃ­mites de ritmo.
- PolÃ­ticas L1/L2/L3 en backend; aprobaciÃ³n = hash exacto de acciÃ³n+payload, un solo uso, caduca, revocable; L3 solo propietario.
- Tarea `completed` solo con validaciÃ³n de Calidad superada y evidencias. Calidad nunca valida su propio trabajo ni recibe tareas de ejecuciÃ³n.
- Contabilidad: ingresos/gastos oficiales los introduce una persona; los agentes solo registran estimaciones.
- Flujos: cliente nuevo (preventa â†’ aprobaciÃ³n de envÃ­o â†’ CRM "Cliente acepta" â†’ proyecto de entrega planificado por el PM) y objetivos (CEO â†’ COO â†’ plan).

## 4. NO probado
`docker compose up` real (no hay demonio Docker en el entorno), Windows 11, proveedores de IA reales, SMTP real, n8n real, carga alta, navegadores distintos de Chromium.

## 5. NO implementado (ver ESTADO.md)
Langfuse Â· pgvector en BD (v1 compara embeddings hash en la app) Â· herramientas Playwright/calendario/formularios/Git Â· integraciÃ³n bancaria y firma Â· sandbox en contenedor Â· HTTPS integrado, 2FA/SSO Â· crear/eliminar agentes desde la UI Â· WebSocket (la UI sondea) Â· pruebas E2E de navegador automatizadas Â· notificaciones push/email al propietario Â· i18n.

## 6. CÃ³mo reanudar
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

## 6b. SesiÃ³n 2026-12-14 (Windows 11, sin Docker ni git)
- Repo bajado como zip a `C:\Users\secur\Desktop\PROYECTOS CLAUDE\ai-company-os` (sin `.git`; el remoto es `S4nz92/ai-company-os`, rama `master`).
- Corregido: `backend/app/tools/sandbox.py` importaba `resource`/`geteuid`/`preexec_fn`/`unshare` (solo Linux) y rompÃ­a la recolecciÃ³n de tests en Windows. Ahora es portable; en Windows el sandbox corre SIN lÃ­mites ni aislamiento de red (solo para desarrollo; el real es Linux/Docker). El test de sandbox salta las comprobaciones de red y de escritura en `/etc` fuera de Linux.
- Verificado en Windows (Python 3.12, SQLite): backend 66 passed; frontend 9 passed y `tsc --noEmit` OK.
- Docker Desktop 4.102 (engine 29.10.1) y WSL 3.0.5 instalados con winget (tras habilitar WSL y Plataforma de mÃ¡quina virtual y reiniciar).
- Verificado en esta mÃ¡quina: `make_env.py` + `docker compose up -d --build` OK; postgres, redis, api sanos, worker iniciado y web sirviendo en :8080; login del propietario y listado de 13 agentes OK tanto por la API (:8000) como por el proxy nginx (:8080/api). Healthcheck de la API: `/health`.
- Objetivo completo en Docker (vÃ­a `POST /api/objectives` por nginx): worker en contenedor completÃ³ las 6 tareas (interpretar, plan operativo, investigaciÃ³n, estrategia, comunicaciÃ³n, informe) con el modelo mock.
- Corregido: el worker heredaba el HEALTHCHECK de la API (:8000) y salÃ­a `unhealthy`; `docker-compose.yml` lo desactiva para ese servicio.
- UI verificada en navegador (stack Docker, http://127.0.0.1:8080): login y las 12 secciones (Oficina, Dashboard, Tareas, Proyectos, Aprobaciones, ComunicaciÃ³n, Agentes, Organigrama, CRM, Finanzas, DocumentaciÃ³n, AuditorÃ­a, ConfiguraciÃ³n) cargan con datos reales y sin errores de consola; "Verificar integridad" â†’ cadena Ã­ntegra, 60 registros. Vista a ancho de panel estrecho (~480 px) correcta.
- Escrituras desde la UI verificadas (Docker, modelo mock, cliente ficticio example.com): "Nuevo cliente" â†’ PRJ-0002 preventa (5 tareas) â†’ aprobaciÃ³n L2 `send_proposal` (8.231,25 â‚¬) en pantalla â†’ aprobar â†’ CRM "Propuesta" â†’ "Cliente acepta" â†’ PRJ-0003 entrega (8/8 tareas completadas). Sin errores de consola. El `confirm()` de "Cliente acepta" hay que responderlo manualmente (el panel del navegador lo cancela por defecto). No hay SMTP configurado: la propuesta no sale de la bandeja interna.
- Datos de prueba creados en la BD de Docker: cliente "Empresa Prueba SL", PRJ-0001/0002/0003 (borrar con `docker compose down -v` si se quiere partir de cero).
- No verificado: registrar ingresos/gastos en Finanzas desde la UI (la rentabilidad sigue en 0 porque la contabilidad oficial la introduce una persona), rechazar/solicitar cambios en aprobaciones, backup/restore en contenedor, IA real.
- Sigue sin probarse (en Docker): PostgreSQL/Redis reales en esta mÃ¡quina, IA real.

## 6c. Prueba de modelo real (2026-12-14): Ollama + qwen2.5:3b en CPU
- Instalado con winget: Ollama 0.40.22; modelo `qwen2.5:3b` (1,9 GB). PC: i5-1335U, 15,6 GB RAM, sin GPU dedicada.
- Config aplicada por API (persistida en la BD Docker, no en el repo): proveedor `ollama` con base_url `http://host.docker.internal:11434` (desde contenedor, `localhost` no es el host); perfil `ollama-llama3` cambiado a `qwen2.5:3b`, timeout 300 s, max_tokens 1500, habilitado. "Probar proveedor": OK (1,3 s). El contenedor api alcanza el host.
- Prueba: objetivo "Estudio de mercadoâ€¦ AragÃ³n" (PRJ-0004) con el agente de InvestigaciÃ³n (`research_lead`) usando qwen2.5:3b y el simulado de respaldo. Las llamadas tardan ~20â€“35 s cada una. El COO planificÃ³ correctamente (tareas interpretar y plan operativo completadas), pero la tarea de InvestigaciÃ³n NO se completÃ³: intento 1 Â«Tiempo mÃ¡ximo de ejecuciÃ³n superadoÂ» (`max_runtime`, runtime.py:174); intento 2 Â«mÃ¡ximo de pasos (12) sin finalizarÂ» (el modelo repite `web_fetch`, llama a una herramienta inexistente y no entrega el informe con las 5 secciones exigidas). 0 errores del proveedor: el transporte funciona; falla el rendimiento/capacidad del modelo pequeÃ±o.
- ConclusiÃ³n: el cableado de Ollama funciona, pero 3B en CPU no sirve para agentes con herramientas. Se devolviÃ³ `research_lead` al modelo simulado. Opciones: probar un modelo mayor/otra mÃ¡quina con GPU, o usar API externa (Anthropic) para los agentes; subir `max_runtime`/`max_steps` solo si se usa un modelo local mÃ¡s lento.
- Pendiente tras esto: PRJ-0004 puede quedar con tareas pendientes/falladas (datos de prueba; `docker compose down -v` limpia).

- Alternativa gratuita preparada: FreeLLMAPI (app local ya instalada, http://127.0.0.1:31415, proveedores sin clave como Kilo Gateway y OVH). En la app: proveedor `openai_compat` renombrado «FreeLLMAPI (gratis, local)» con base_url `http://host.docker.internal:31415/v1` y perfil `freellm-auto` (modelo `auto`, coste 0). FALTA: pegar la clave unificada `freellmapi-…` (página Claves > Clave de API unificada de FreeLLMAPI) en Configuración > Proveedores. Luego asignar el perfil a un agente y repetir la prueba de la sección 6c.

## 6d. Prueba con modelo gratuito (FreeLLMAPI, modelo `auto`) — 2026-12-14
- Clave unificada pegada por el usuario en Configuración; "Probar proveedor" OK (463 ms). Perfil `freellm-auto` asignado a `research_lead` con el simulado de respaldo.
- Resultado 1 (PRJ-0005): el modelo usó bien las herramientas (web_fetch, search_documents, memory_search) y escribió un informe de 322 palabras, pero Calidad lo rechazó: faltaban los títulos de sección en formato Markdown (`## Resumen ejecutivo`) y el propio agente afirmó en su resumen que sí estaban (Calidad detectó la afirmación falsa).
- Corregido (causa raíz): `backend/app/agents/runtime.py` — PROTOCOL ahora indica que cada sección exigida va como título Markdown exacto.
- Resultado 2: el modelo a veces responde con razonamiento en texto en vez de JSON ("El modelo no devolvió JSON válido tras 3 intentos" → tarea bloqueada). Corregido: `parse_action` recorre todos los `{` y usa la última acción válida; test nuevo `backend/tests/test_parse_action.py`. Backend: 68 tests OK.
- PRJ-0006 (prompt solo con la 1.ª corrección) quedó bloqueada por «máximo de pasos (12)». PRJ-0007 (con ambas correcciones) estaba en ejecución al cerrar; resultado NO verificado.
- Limitación: cada paso tarda ~15–40 s con el router gratuito; con 12 pasos y `max_runtime_s` 300 la tarea de Investigación roza el límite. Solo se probó `research_lead`; el resto de agentes siguen con el simulado. Datos de prueba: PRJ-0004…0007.
- RESULTADO FINAL (PRJ-0008, modelo gratuito FreeLLMAPI `auto` en `research_lead`): las 6 tareas completadas a la primera; Investigación en 7 pasos, informe de 601 palabras con las 5 secciones en Markdown, validado por Calidad (4/4 comprobaciones), coste 0. PRJ-0007 (antes del último arreglo) se bloqueó por agotar los 12 pasos investigando sin entregar.
- Arreglo final (`runtime.py` n_act): cuando quedan ≤4 pasos se añade un aviso al prompt para crear el entregable y finalizar (un modelo real no conoce su presupuesto de pasos). Con los tres arreglos (títulos Markdown, parse_action tolerante, aviso de pasos) la prueba pasa. Una sola ejecución exitosa: la fiabilidad con el router gratuito (modelos distintos por llamada) no está medida. ~7-8 min por objetivo.
- Pendiente: probar otros agentes con modelo real (solo research_lead lo usa), repetir para medir fiabilidad.
## 6e. Más agentes con modelo gratuito (2026-12-14)
- Perfil `freellm-auto` asignado (con simulado de respaldo) a `ceo`, `coo`, `strategy_lead`, `marketing_lead`, `pm` y `research_lead`. Calidad (`qa_lead`) sigue con el simulado.
- Hallazgo (PRJ-0009): el CEO falló al delegar (`Proyecto no encontrado: indica project_id` y `Agente inexistente`) porque el prompt no daba al modelo el `project_id` ni las claves de los agentes delegables (el simulado las lleva implícitas). Calidad rechazó la tarea («'delegate_task' no se ha ejecutado»).
- Corregido en `runtime.py` (`_context_text`): se incluye `project_id` y la lista `delegate_to` cuando el agente puede delegar. 68 tests OK.
- PRJ-0010 (con el arreglo): el CEO delegó en el COO correctamente; el COO estaba en ejecución y la tarea del CEO en revisión al cerrar. Resultado completo de la cadena (CEO→COO→Investigación→Estrategia→Comunicación→PM) NO verificado todavía; estimado 20–30 min con el router gratuito.
- Nota: al reconstruir el worker, las tareas en curso se reintentan y compiten por el bloqueo por agente con la prueba nueva (PRJ-0009 y PRJ-0010 se intercalaron).
- Hallazgos posteriores (PRJ-0010/0011): (1) el CEO con modelo real delegaba una tarea genérica al COO, que escribía un plan de 414 palabras en vez de planificar: el proyecto se completaba con solo 2 tareas. Arreglo: `workflows.py` `start_objective` añade a la tarea del CEO requisitos explícitos (delegar kind `planning` con criterio `tasks_created` min 3). (2) El COO terminaba sin llamar a `plan_project` (0 tareas, rechazado por Calidad). Arreglo: `runtime.py` `_context_text` añade, solo en tareas `planning`, instrucciones de usar `plan_project` con lista de agentes (`role_title`) y tipos de entregable. 68 tests OK.
- ESTADO AL PAUSAR: la 8.ª prueba (PRJ-0012, con ambos arreglos) estaba en ejecución (CEO en curso); resultado NO verificado. Perfil gratuito `freellm-auto` asignado a ceo, coo, strategy_lead, marketing_lead, pm, research_lead. FreeLLMAPI (bandeja) y Docker Desktop deben estar abiertos para continuar; al reiniciar el PC: abrir FreeLLMAPI, abrir Docker Desktop y `docker compose up -d` en la carpeta del proyecto. Commits locales sin subir a GitHub (requiere token nuevo).
## 6f. Sesión de reanudación (2026-12-14, tarde)
- Tras reiniciar el PC: abrir Docker Desktop y FreeLLMAPI, `docker compose up -d`. Verificado.
- Hallazgos y arreglos (todos en `backend/app/agents/runtime.py`, 68 tests OK): (1) tras una herramienta denegada se lista al agente las herramientas que sí tiene; (2) `n_verify` avisa (máx. 2 veces) si una tarea con criterio `tasks_created` finaliza sin haber creado tareas. Con ellos, el COO con modelo gratuito planificó con `plan_project` (PRJ-0013: CEO y COO completados, creó tareas pm/admin_lead/marketing_lead/research_lead).
- Carencia de resiliencia (NO corregida): el bloqueo exclusivo por agente (`resource_locks`, `ttl=600` s en `orchestration/queue.py`) queda retenido hasta 10 min si el worker se reinicia o se cancela una tarea en ejecución; las tareas del agente esperan sin motivo aparente. Solución manual: `docker compose exec postgres psql -U aicos -d aicos -c "delete from resource_locks where resource_key like 'agent:%'"`. Mejora pendiente: liberar bloqueos de workers muertos al arrancar o al cancelar.
- Carencia (NO corregida): tras reconstruir solo `api`, nginx conserva la IP antigua y devuelve 502; arreglo manual `docker compose restart web`. Mejora pendiente: `resolver 127.0.0.11` en `frontend/nginx.conf`.
- Se canceló vía API todo el trabajo abierto de pruebas anteriores (PRJ-0004…0012).
- Resultado PRJ-0013 (9.ª prueba, modelo gratuito `auto`): CEO y COO completados; el COO planificó con `plan_project` y creó 4 tareas; Investigación y Administración (esta con el simulado) completadas. Marketing (modelo real) quedó BLOQUEADA: el modelo finaliza sin llamar a `create_document`, afirma cumplir las secciones e inventa un `deliverable_doc_id` inexistente («PRJ-0013-marketing-plan-001»), incluso tras recibir el ejemplo exacto de la llamada. La puerta de evidencias lo detiene (3 intentos → bloqueada). El PM quedó pendiente (depende de Marketing). Es una debilidad del modelo que el router gratuito asigna a ese agente, no un fallo de la plataforma: el control anti-falsa-completitud funciona.
- Cambios: `n_verify` con aviso concreto (llamada de ejemplo + secciones exigidas); evento `final_raw` por cada finalización (texto crudo del modelo, visible en los eventos de la tarea) para depurar. 68 tests OK.
- Para continuar: (a) elegir en FreeLLMAPI un modelo concreto/cadena más fuerte en vez de `auto` (cambiar `model_name` del perfil `freellm-auto`), o (b) usar la API de Anthropic para los agentes de entregables, o (c) mantener el simulado de respaldo reintentando con él cuando el real no entregue (no implementado).
- Datos de prueba abiertos: PRJ-0013 (Marketing bloqueada, PM pendiente).
## 6h. Marketing resuelto y cadena completa con modelo gratuito (2026-12-14)
- Causa raíz real de que las tareas bloqueadas fallaran «al instante» al reintentar: el `checkpoint` de la tarea (pasos gastados, contador de avisos, transcripción) se conservaba entre intentos, así que cada reintento heredaba el error («máximo de pasos», «finalizó sin entregable») sin ejecutar nada. Arreglo: `orchestration/worker.py` limpia el checkpoint cuando una ejecución termina en fallo de lógica, y la acción manual `retry` (`api/routes_core.py`) también. Las caídas del worker siguen reanudando desde el checkpoint (diseño original).
- Respaldo ante mal trabajo (no solo ante errores del proveedor): `gateway.chat(prefer_fallback=...)`; `runtime.py` lo activa desde el 2.º intento de una tarea (`attempts >= 2`), de modo que si el modelo real no entrega, el reintento usa el siguiente perfil (simulado). Test `tests/test_fallback_order.py`. Total: 69 tests OK.
- Resultado PRJ-0013 tras estos arreglos: las 6 tareas `completed` y el proyecto `completed`; entregables validados por Calidad: PM 267 palabras (tras una ronda de corrección: la primera vez entregó 7 palabras afirmando estar completo), Administración 132, Marketing 315, Investigación 407. Modelo `auto` de FreeLLMAPI: 178 llamadas, ~620k tokens, coste 0 US$.
- Límite que persiste: el modelo gratuito miente sobre la completitud con frecuencia; es la validación independiente de Calidad la que lo evita. Una sola cadena completa verificada; la fiabilidad estadística no está medida.
- RESUELTO (6i): bloqueos huérfanos y `resolver` en nginx (ver abajo).

## 6i. Resiliencia corregida (2026-12-14)
- `worker_main.py` borra los bloqueos `agent:%` al arrancar (supone un único worker; con varios habría que usar `holder` por worker). Verificado: bloqueo de prueba insertado, worker reiniciado, 0 bloqueos.
- `frontend/nginx.conf`: `resolver 127.0.0.11` + `proxy_pass` con variable, para re-resolver el api. Verificado: tras reconstruir solo `api`, `/health` por :8080 devuelve 200 sin reiniciar web.
- Tests: 69 pasaban.

## 6j. Cancelar tareas en ejecución (2026-12-14)
- Causa: al cancelar, el worker no se enteraba; el runtime seguía gastando pasos/modelo y el agente conservaba el bloqueo hasta el ttl (600 s). Además, si se cancelaba entre reclamar y empezar, `execute_task` salía sin liberar al agente.
- Corrección: `runtime.n_act` comprueba en cada paso que la tarea sigue `in_execution` y, si no, termina; `worker.execute_task` libera al agente (sin `handle_failure`) cuando la tarea está cancelada, en el camino normal, en el de excepción y en el de salida temprana.
- Verificado: test nuevo `test_cancel_running.py` (70 tests pasan) y prueba en vivo (PRJ-0014, modelo gratuito): al cancelar la tarea en ejecución, 0 bloqueos a los 8 s y tarea `cancelled`. PRJ-0014 queda cancelado (dato de prueba).
- No cubierto: una llamada al modelo ya en curso termina antes de que se detecte la cancelación (hasta ~un paso).

## 6k. Finanzas y aprobaciones verificadas (2026-12-14)
- Finanzas: ingreso 1.200,50 € y gasto 300 € por API, gasto 50 € desde el formulario de la interfaz. Totales correctos (ingresos 1.200,50, gastos 350, resultado 850,50, margen 70,8 %), importe negativo rechazado (422), estimación de agente separada de la contabilidad oficial, auditoría `finance.entry` por cada movimiento.
- Aprobaciones: rechazar y pedir cambios probados en la interfaz (PRJ-0015) y con `test_approval_outcomes.py` (72 tests pasan). Rechazar deja la tarea en `rejected` con el motivo; pedir cambios la devuelve a `assigned` con la nota como `feedback` y no bloquea una nueva solicitud. Ningún pago se ejecutó. Ambos quedan en la auditoría.
- Observación: la tarea devuelta con cambios se reejecutó y Calidad la rechazó por no tener criterios de aceptación (comportamiento esperado: las tareas de prueba creadas a mano no los llevan).
- Datos de prueba creados: 3 movimientos en Finanzas, PRJ-0014 y PRJ-0015 (a limpiar en la tarea 9).

## 6l. Backup y restauración en Docker verificados (2026-12-14)
- `aicos.ps1 backup` (Windows, Docker Desktop) genera `backups/aicos-<fecha>.sql` (2,3 MB; empieza con BOM UTF-8, inocuo para psql). Restaurado con el mismo comando que usa `restore` en una base temporal (`aicos_restore_test`, ya borrada): conteos idénticos (15 proyectos, 79 tareas, 751 registros de auditoría…) y acentos intactos.
- Comparación de contenido: `md5(string_agg(fila::text))` de audit_log (incluye `prev_hash`/`hash`), tasks, documents y finance_entries coincide entre original y restaurada, es decir, la cadena de auditoría sobrevive al backup.
- No probado: el subcomando `restore` sobre la base viva (pide escribir RESTAURAR y sustituye datos; se probó el mismo pipeline en una base aparte para no arriesgar datos), `aicos.sh` en Linux, y restaurar en una máquina limpia (hace falta además copiar `.env`, sin él los secretos cifrados no se descifran).

## 6m. n8n local (2026-12-14)
- Servicio `n8n` opcional en `docker-compose.yml` (perfil `automation`, solo 127.0.0.1:5678, telemetría desactivada, volumen `n8ndata`). Imagen `n8nio/n8n:latest` (v3.5.8, 2,16 GB en disco).
- Flujo "AI Company OS - evento recibido" (Webhook POST `/webhook/ai-company-os` → NoOp) importado y publicado por CLI (`n8n import:workflow` + `n8n publish:workflow`). `AICOS_N8N_WEBHOOK_URL=http://n8n:5678/webhook/ai-company-os` en `.env`.
- Verificado: POST directo → 200 "Workflow was started"; `n8n_trigger` de un agente sin aprobación → `approval_required`; tras aprobar → `ok` con `status_code 200`. Corrección: `n8n_trigger` ahora trata un HTTP ≥400 como fallo (antes lo daba por bueno); `test_n8n_trigger.py` (74 tests pasan).
- Pendiente del usuario: crear la cuenta de propietario de n8n al abrir http://localhost:5678 (solo necesaria para usar su editor; el webhook ya funciona sin ella).
- Correo: `infrastructure/scripts/set_smtp.ps1` guarda en `.env` la contraseña de aplicación de Gmail sin mostrarla. Solo STARTTLS (587).
- Datos de prueba nuevos: proyecto "Prueba n8n".
- Correo verificado con Gmail real (smtp.gmail.com:587, contraseña de aplicación guardada solo en `.env`): `send_email` de `sales_lead` → `approval_required` → aprobado → `sent`; el correo llegó a la bandeja del propietario. Mejora pedida por el propietario: el remitente muestra «Nombre, Cargo · AI Company OS» y el cuerpo lleva firma «Mensaje enviado por un agente de IA» (`test_email_sender.py`; 75 tests pasan). La dirección real de envío sigue siendo la cuenta de Gmail.
- Lección: en Windows hay que lanzar los `.ps1` con `powershell -ExecutionPolicy Bypass -File` (la política por defecto los bloquea).
- Datos de prueba de correo: proyecto "Prueba de correo" y 2 correos reales a la cuenta del propietario.

## 6n. Avisos por Telegram (2026-12-15)
- `core/notify.py`: `notify_owner(texto)` envía por la API de bots de Telegram en un hilo de fondo; sin configuración no hace nada y si falla solo registra el tipo de error (la URL lleva el token). Se dispara al crearse una aprobación (nombre y cargo del agente, nivel y descripción) y cuando una tarea queda bloqueada (`queue.handle_failure`).
- Configuración: `infrastructure/scripts/set_telegram.ps1` pide el token con entrada oculta, detecta el chat (hay que escribir antes al bot), lo guarda en `.env` y reinicia api y worker. Variables `AICOS_TELEGRAM_BOT_TOKEN` / `AICOS_TELEGRAM_CHAT_ID`.
- Verificado: `test_notify.py` (78 tests pasan) y envío real: el aviso de una aprobación de pago de prueba llegó al Telegram del propietario.
- No hace: aprobar o rechazar desde Telegram (solo avisos); WhatsApp (exige cuenta de empresa de Meta o un servicio de pago).
- Lección: al pegar el token se cortó una vez (33 de 46 caracteres); comprobar el número de asteriscos antes de Enter.
- Datos de prueba: una aprobación de pago pendiente (99 €) en el proyecto "Prueba de correo".

## 7. Siguientes pasos sugeridos (no iniciados)
1. Ejecutar `docker compose up` en una mÃ¡quina con Docker y corregir lo que falle.
2. Configurar un modelo real y comprobar la calidad de las salidas de los agentes.
3. Decidir sobre git (commit/repositorio) â€” aÃºn no hecho.
4. Cubrir lo pendiente de la secciÃ³n 5 segÃºn prioridad del negocio.









## 8. Tareas pendientes (lista vigente, 2026-12-15; sustituye a la sección 7)
Orden de ejecución acordado; no se pasa a la siguiente sin resolver la anterior.
1. [en curso] Medir la fiabilidad del modelo gratuito: 5 cadenas completas seguidas (`scratchpad/rel.ps1`, resultados en `rel_results.jsonl`). Registrar el recuento en PROGRESO al terminar.
2. Arreglar los fallos que salgan de la medición.
3. **Aprobar y rechazar desde Telegram** (nuevo, pedido por el propietario): hoy Telegram solo avisa. Hace falta recibir la respuesta (botones «Aprobar/Rechazar» o getUpdates/webhook), aceptar solo el chat del propietario (`AICOS_TELEGRAM_CHAT_ID`), y mantener las reglas: nivel 3 solo propietario, aprobación exacta y de un solo uso, todo auditado. Pensar el riesgo de que el token filtrado permita aprobar pagos: limitar a niveles bajos o pedir confirmación.
4. Limpiar datos de prueba (PRJ-0001..00xx, movimientos de Finanzas de prueba, cliente «Empresa Prueba SL», aprobación de 99 € pendiente), con backup previo.
5. Puesta en producción: HTTPS, claves y contraseñas de producción, copias automáticas, acceso fuera del PC (hay que decidir dónde alojarlo).
6. Subir los commits locales a GitHub (necesita token del propietario; llevan ~8 sin subir).
7. Restaurar los ajustes de energía del PC (suspensión con corriente alterna estaba en 5 min; se puso en 0 para la medición nocturna).
8. Decisiones del propietario pendientes: ¿modelo más fuerte que el gratuito (clave Anthropic) o seguir con FreeLLMAPI?; ¿dónde alojar la producción?
Sin probar: `aicos.sh` en Linux, `restore` sobre la base viva, cancelar una llamada al modelo ya en curso.
## 6o. Medicion de fiabilidad del modelo gratuito (15/12/2026)
5 cadenas completas (objetivo "Lanzar formacion en ciberseguridad para pymes") con FreeLLMAPI:
- 4 de 5 completadas (80 %). Duracion 3,6-8,9 min (media ~7 min). 7-10 intentos por cadena.
- Fallo (PRJ-0020): una tarea de correccion del "Informe de entrega" llego al maximo de 12 pasos sin finalizar y quedo bloqueada.
- Tareas de correccion: 3 en total (PRJ-0018 x2, PRJ-0020 x1); las otras 3 cadenas no necesitaron ninguna.
- Pendiente: decidir si subir el limite de pasos o endurecer la correccion (tarea 9).
Causa del fallo de PRJ-0020: `handle_failure` empieza con `db.rollback()`, que descartaba el reset del checkpoint hecho justo antes en el worker. Los reintentos 2 y 3 heredaban step=12 y fallaban en 2 s sin llamar al modelo. Arreglado con commit antes de handle_failure (test_checkpoint_reset.py). Sin reintentos reales, el 80 % medido es un suelo: no se re-midio tras el arreglo.
## 6p. Aprobar y rechazar desde Telegram (16/12/2026)
- Cada aviso de aprobacion de nivel 1-2 lleva botones Aprobar / Rechazar. Se reciben con getUpdates en un hilo del worker (sin URL publica).
- Seguridad: solo el chat del propietario (el chat y el usuario que pulsa deben coincidir con AICOS_TELEGRAM_CHAT_ID); el nivel 3 (pagos) nunca se resuelve desde Telegram, solo en la app; usa resolve() (auditado, exacta, un solo uso); una segunda pulsacion no repite nada.
- shortcut: sin "pedir cambios" desde Telegram (solo aprobar/rechazar). Tests: test_telegram_approve.py (85 en total).
- Estado: programado y probado con tests; falta desplegar (reconstruir worker y api) y probar con el movil.
## 6q. Re-medicion tras el arreglo del checkpoint (16/12/2026)
2 de 2 cadenas completadas (PRJ-0025: 9,4 min, 1 correccion; PRJ-0026: 11,9 min, 2 correcciones). Sumando la tanda anterior de la sesion (PRJ-0023, completada): 3 de 3 desde el arreglo. Muestra pequena; antes 4 de 5.
## 6r. Limpieza de datos de prueba (16/12/2026)
Copia previa: backups/aicos-20261216-221146.sql (no se sube a git). Borrado: proyectos, tareas, documentos, aprobaciones, finanzas, clientes, mensajes, correos salientes, alertas, bloqueos y memoria de ambito proyecto. Conservado: agentes (13), usuario propietario, proveedores, ajustes, memoria de empresa (7), audit_log (1847, cadena verificada valida) y llm_calls (historial de coste).
## 6s. Puesta en produccion en este PC con Cloudflare Tunnel (16/12/2026)
- URL: https://aicos.webarai.com (tunel "aicos" de Cloudflare hacia http://127.0.0.1:8080). Sin puertos abiertos en el router.
- Endurecido: web solo en 127.0.0.1:8080 (verificado que la LAN no la ve); IP real del visitante (CF-Connecting-IP -> X-Forwarded-For) para el limite de login (verificado: 429 tras 7 fallos); CORS con el dominio; entorno production y secretos aleatorios.
- Arranque: tarea programada "AICOS Tunel Cloudflare" (al iniciar sesion) y contenedores con restart unless-stopped. Copias: tarea "AICOS Backup diario" (03:00, 14 dias, script backup_daily.ps1; probada).
- Suspension: se deja desactivada con el PC enchufado (el servicio debe estar disponible). Con bateria sigue igual que antes.
- Credenciales del tunel en C:\Users\secur\.cloudflared (no se suben a git).
- Pendiente (accion del propietario): Cloudflare Access (Zero Trust) delante de aicos.webarai.com para pedir un codigo por correo antes del login.
- Limites: depende de que el PC este encendido y con sesion iniciada; copias en el mismo disco (sin copia externa); sin probar reinicio completo.
## 6t. Cloudflare Access delante de la app (16/12/2026)
Zero Trust plan gratuito (0 $/mes, hasta 50 usuarios; el propietario acepto los terminos y el cargo por exceso). Aplicacion "aicos" (aicos.webarai.com), politica "Solo propietario" (Allow, solo el correo del propietario), sesion 24 h. Verificado: sin sesion, la web y /health redirigen (302) al login de Cloudflare Access. Limite: cualquier cliente externo que llame a la API (webhooks entrantes) quedaria bloqueado; hoy no hay ninguno.