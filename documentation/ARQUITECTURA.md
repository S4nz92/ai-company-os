# Arquitectura (Fase 1)

## Decisiones y contradicciones resueltas de la especificación
| Tema | Decisión |
|---|---|
| "Autónomo" vs. "humano manda" | Autonomía nivel 1; niveles 2/3 se detienen en el **backend** (motor de políticas) hasta aprobación humana específica. |
| Calidad independiente | El revisor es un agente del dpto. Calidad; el backend impide revisar el propio trabajo y asignar tareas de ejecución a Calidad. |
| "No estimaciones de agentes" en contabilidad | Los agentes solo registran `estimate`; ingresos/gastos oficiales los introduce una persona. La rentabilidad se calcula desde BD. |
| LangGraph | Se usa para el ciclo de cada agente (load_context→plan→act↺→verify→submit), con checkpoint propio en BD. |
| Redis | Opcional: límites de ritmo compartidos. La cola de tareas es **PostgreSQL** (reclamación atómica); no se usa Redis como cola en v1. |
| pgvector | La imagen de BD lo incluye y la extensión se crea, pero v1 hace la similitud en la aplicación (embeddings hash de 256 dim, JSON). Migrar a columna `vector` es trabajo pendiente. |
| Langfuse | No integrado (pendiente). Hay trazas propias: `llm_calls`, `tool_executions`, auditoría con `correlation_id`. |
| Firma/pagos | Ninguna integración bancaria ni de firma: aun aprobado, un pago solo registra una orden para ejecución humana. |

## Capas y módulos (`backend/app`)
`api` (routers FastAPI) · `core` (config, logging JSON, cifrado, JWT, rate limit) · `database` (modelos SQLAlchemy, 31 tablas) · `security` (política, auditoría encadenada, guard de inyección) · `approvals` · `agents` (semilla de organización, runtime LangGraph, modelo simulado) · `gateway` (gestor de modelos + proveedores) · `tools` (registro, 22 herramientas, sandbox) · `tasks` / `projects` / `quality` · `orchestration` (cola, worker, flujos, hooks) · `memory` · `documents` · `finance` · `monitoring` (alertas).

## Flujo de una tarea
`pending → assigned` (dependencias satisfechas) `→ in_execution` (claim atómico + bloqueo por agente) `→ in_review` (Calidad) `→ completed` (solo con validación superada **y** evidencias) | `rejected` + tarea de corrección (máx. 3 rondas, luego escalado) | `requires_approval` (a la espera del humano) | `blocked` (reintentos con backoff agotados, alerta).

## Motor de políticas
Acción → nivel (1/2/3). `evaluate()`: acción desconocida=denegada; el agente debe tener la acción en `agent.actions`; nivel 2/3 exige una `Approval` con **hash exacto** de (acción+payload), del mismo agente, vigente y `approved`; se consume atómicamente (un solo uso). Rechazo/revocación/caducidad la invalidan. L3 solo la resuelve el propietario.

## Modelo de datos (resumen)
Organización: users, departments, agents, providers, model_profiles. Trabajo: projects, tasks, task_dependencies, task_events, evidence, messages. Gobierno: approvals, audit_log(+audit_head), tool_defs, tool_executions, resource_locks, alerts, settings, outbound_messages. Conocimiento: documents, document_versions, memory_items. Negocio: clients, contacts, opportunities, interactions, quotes, incidents, finance_entries. Costes: llm_calls. Migración inicial: `backend/migrations/versions/0001_esquema_inicial.py`.

## Contrato de mensajes entre agentes
Tabla `messages`: emisor, destinatario (agente/departamento/usuario), proyecto, tarea, tipo (`new_task, info_request, delivery, review_request, incident, blocker, approval_request, resolution, notification`), asunto, contenido, prioridad, estado, referencias, hilo, correlación, fecha.

## API principal (prefijo /api)
auth, users · departments, agents, org/chart · projects, tasks (+actions) · approvals (+resolve) · messages · crm/* · finance/* · documents · memory · models/* · tools, connectors, policy · audit, alerts, monitoring/overview, office/live · workflows/client-onboarding, objectives. Documentación interactiva en `/docs` (FastAPI).

## Versiones verificadas (instaladas y probadas)
Python 3.13 · FastAPI 0.168 · SQLAlchemy 2.1 · Alembic 1.20 · psycopg 3.3 · Pydantic 2.14 · LangGraph 1.3 · PostgreSQL 16 · Redis 7 · React 19 · Vite 8 · TypeScript 7 · Vitest 5 · Node 22.
