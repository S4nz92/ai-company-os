"""Herramientas integradas. Los agentes solo pueden usar herramientas registradas y autorizadas."""
from __future__ import annotations

import ipaddress
import re
import socket
import smtplib
from email.headerregistry import Address
from email.message import EmailMessage
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, select

from ..core.config import get_settings
from ..database.models import (
    Agent, Client, Department, Document, FinanceEntry, Interaction, Message, Opportunity, Outbound, Project, Quote, Setting, Task,
)
from ..documents import service as docs
from ..finance import service as fin
from ..memory import service as mem
from ..projects import service as proj
from ..security.guard import wrap_untrusted
from ..tasks import service as ts
from .registry import ToolContext, ToolError, ToolSpec, register
from .sandbox import run_python as sandbox_run

S = lambda **props: {"type": "object", "properties": props, "additionalProperties": False}  # noqa: E731
STR = {"type": "string"}
SECRET_RX = re.compile(r"(sk-[A-Za-z0-9_\-]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC )?PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,})")


def _project(ctx: ToolContext, args: dict) -> Project:
    pid = args.get("project_id") or (ctx.task.project_id if ctx.task else None)
    p = ctx.db.get(Project, pid) if pid else None
    if not p:
        raise ToolError("Proyecto no encontrado: indica project_id")
    return p


def _agent_by_key(ctx: ToolContext, key: str) -> Agent:
    a = ctx.db.scalar(select(Agent).where(Agent.key == key))
    if not a:
        raise ToolError(f"Agente inexistente: {key}")
    return a


def _can_delegate_to(agent: Agent, target: Agent) -> None:
    lim = agent.limits or {}
    allowed = lim.get("delegate_to") or []
    if not lim.get("can_delegate") or not ("*" in allowed or target.key in allowed):
        raise ToolError(f"El agente '{agent.key}' no está autorizado a delegar en '{target.key}'")
    if target.id == agent.id:
        raise ToolError("No se puede delegar en uno mismo")


# ───────── Memoria y documentos ─────────
def memory_search(ctx, a):
    heads = ctx.agent.department.key in ("direction", "operations", "quality", "administration")
    res = mem.search(ctx.db, a["query"], tier=a.get("tier"), limit=a.get("limit", 5),
                     scope_refs=[ctx.task.project_id if ctx.task else None, ctx.agent.department_id, ctx.agent.id],
                     max_class="confidential" if heads else "internal")
    return {"results": res}


def memory_write(ctx, a):
    scope = a.get("scope", "project" if ctx.task else "company")
    ref = {"project": ctx.task.project_id if ctx.task else None, "department": ctx.agent.department_id, "agent": ctx.agent.id}.get(scope)
    if SECRET_RX.search(a["content"]):
        raise ToolError("El contenido parece contener un secreto/credencial; no se guarda en memoria")
    item, created = mem.add_item(ctx.db, a["tier"], a["title"], a["content"], scope=scope, scope_ref=ref, source_type="agent", author_id=ctx.agent.id)
    return {"memory_id": item.id, "created": created}


def read_document(ctx, a):
    d = ctx.db.get(Document, a["document_id"])
    if not d or not docs.can_read(ctx.db, d, ctx.agent):
        raise ToolError("Documento no encontrado o sin permiso de lectura")
    return {"title": d.title, "version": d.current_version, "content": docs.get_content(ctx.db, d)[:8000]}


def search_documents(ctx, a):
    found = [d for d in docs.search(ctx.db, a.get("query"), project_id=a.get("project_id"), doc_type=a.get("doc_type"), limit=15) if docs.can_read(ctx.db, d, ctx.agent)]
    return {"documents": [{"id": d.id, "title": d.title, "type": d.doc_type, "version": d.current_version} for d in found]}


def create_document(ctx, a):
    if SECRET_RX.search(a["content"]):
        raise ToolError("El documento contiene un posible secreto/credencial: no se guarda. Elimínalo y reintenta")
    p = ctx.db.get(Project, a.get("project_id") or (ctx.task.project_id if ctx.task else None)) if (a.get("project_id") or ctx.task) else None
    doc, created = docs.create(ctx.db, a["title"], a["content"], doc_type=a.get("doc_type", "document"), classification=a.get("classification", "internal"),
                               tags=a.get("tags"), project_id=p.id if p else None, client_id=p.client_id if p else None, department_id=ctx.agent.department_id,
                               task_id=ctx.task.id if ctx.task else None, author_type="agent", author_id=ctx.agent.id)
    if ctx.task:
        ts.add_evidence(ctx.db, ctx.task.id, "document", f"Documento '{doc.title}' v{doc.current_version}", "document", doc.id, {"version": doc.current_version})
    return {"document_id": doc.id, "version": doc.current_version, "created": created}


def update_document(ctx, a):
    d = ctx.db.get(Document, a["document_id"])
    if not d or not docs.can_read(ctx.db, d, ctx.agent):
        raise ToolError("Documento no encontrado o sin permiso")
    if SECRET_RX.search(a["content"]):
        raise ToolError("El contenido parece contener un secreto/credencial")
    docs.add_version(ctx.db, d, a["content"], author_type="agent", author_id=ctx.agent.id, change_note=a.get("change_note", ""))
    if ctx.task:
        ts.add_evidence(ctx.db, ctx.task.id, "document", f"Documento '{d.title}' v{d.current_version}", "document", d.id)
    return {"document_id": d.id, "version": d.current_version}


def delete_document(ctx, a):
    d = ctx.db.get(Document, a["document_id"])
    if not d:
        raise ToolError("Documento no encontrado")
    docs.soft_delete(ctx.db, d, "agent", ctx.agent.id)
    return {"deleted": d.id}


# ───────── Tareas y organización ─────────
def _task_spec_to_task(ctx: ToolContext, project: Project, spec: dict, deps: list[str], *, delegated: bool, parent: Task | None) -> Task:
    target = _agent_by_key(ctx, spec["assignee_key"])
    if delegated or target.id != ctx.agent.id:  # planificar trabajo propio no es delegar
        _can_delegate_to(ctx.agent, target)
    if target.department.key == "quality":
        raise ToolError("Calidad es independiente: no se le asignan tareas de ejecución (solo revisa entregables)")
    t = ts.create_task(
        ctx.db, project, spec["title"], description=spec.get("description", ""), assignee=target, depends_on=deps, requirements=spec.get("requirements"),
        acceptance_criteria=spec.get("acceptance_criteria"), deliverable_type=spec.get("deliverable_type"), kind=spec.get("kind", "work"),
        priority=spec.get("priority", "medium"), due_days=spec.get("due_days"), creator_type="agent", creator_id=ctx.agent.id,
        delegated_by=ctx.agent if delegated else None, parent_task_id=parent.id if parent else None, step_key=spec.get("ref"),
        context={"planned_by_task": parent.id if parent else None, "created_by": ctx.agent.key, **(spec.get("context") or {})},
    )
    ctx.db.add(Message(project_id=project.id, task_id=t.id, sender_type="agent", sender_id=ctx.agent.id, recipient_agent_id=target.id, type="new_task",
                       subject=f"Nueva tarea: {t.title}", content=t.description[:1000], priority=t.priority))
    return t


def delegate_task(ctx, a):
    p = _project(ctx, a)
    deps = list(a.get("depends_on", []))
    t = _task_spec_to_task(ctx, p, {**a, "ref": None}, deps, delegated=True, parent=ctx.task)
    return {"task_id": t.id, "assignee": a["assignee_key"], "note": "Delegada: la responsabilidad sigue siendo tuya hasta que se complete y valide"}


def plan_project(ctx, a):
    p = _project(ctx, a)
    specs = a["tasks"]
    refs = [s["ref"] for s in specs]
    if len(set(refs)) != len(refs):
        raise ToolError("Las referencias 'ref' de las tareas deben ser únicas")
    graph = {s["ref"]: list(s.get("depends_on", [])) for s in specs}
    for r, deps in graph.items():
        for d in deps:
            if d not in graph:
                raise ToolError(f"La tarea '{r}' depende de una referencia inexistente: {d}")
    # orden topológico (detección de ciclos)
    order, temp, perm = [], set(), set()

    def visit(n: str) -> None:
        if n in perm:
            return
        if n in temp:
            raise ToolError("El plan contiene dependencias circulares")
        temp.add(n)
        for d in graph[n]:
            visit(d)
        temp.discard(n)
        perm.add(n)
        order.append(n)

    for r in refs:
        visit(r)
    by_ref = {s["ref"]: s for s in specs}
    ids: dict[str, str] = {}
    for r in order:
        t = _task_spec_to_task(ctx, p, by_ref[r], [ids[d] for d in graph[r]], delegated=False, parent=ctx.task)
        ids[r] = t.id
    if p.status == "planning":
        p.status = "active"
    return {"created": len(ids), "tasks": ids}


def send_message(ctx, a):
    rcpt_agent = _agent_by_key(ctx, a["to_agent"]) if a.get("to_agent") else None
    dept = ctx.db.scalar(select(Department).where(Department.key == a["to_department"])) if a.get("to_department") else None
    if not (rcpt_agent or dept or a.get("to_user")):
        raise ToolError("Indica to_agent, to_department o to_user")
    m = Message(project_id=ctx.task.project_id if ctx.task else None, task_id=ctx.task.id if ctx.task else None, sender_type="agent", sender_id=ctx.agent.id,
                recipient_agent_id=rcpt_agent.id if rcpt_agent else None, recipient_department_id=dept.id if dept else None, recipient_user=bool(a.get("to_user")),
                type=a.get("type", "notification"), subject=a["subject"][:300], content=a["content"], priority=a.get("priority", "medium"), refs=a.get("refs", []))
    ctx.db.add(m)
    ctx.db.flush()
    return {"message_id": m.id}


# ───────── CRM y finanzas ─────────
def crm_log_interaction(ctx, a):
    if not ctx.db.get(Client, a["client_id"]):
        raise ToolError("Cliente no encontrado")
    i = Interaction(client_id=a["client_id"], kind=a.get("kind", "note"), summary=a["summary"], by_type="agent", by_id=ctx.agent.id)
    ctx.db.add(i)
    ctx.db.flush()
    return {"interaction_id": i.id}


def _next_quote_no(db) -> str:
    n = (db.scalar(select(func.count()).select_from(Quote)) or 0) + 1
    return f"PRE-{n:04d}"


def crm_create_quote(ctx, a):
    if not ctx.db.get(Client, a["client_id"]):
        raise ToolError("Cliente no encontrado")
    q = Quote(number=_next_quote_no(ctx.db), client_id=a["client_id"], opportunity_id=a.get("opportunity_id"), items=a["items"], cost_total=a["cost_total"],
              price_total=a["price_total"], margin=round(a["price_total"] - a["cost_total"], 2), currency=a.get("currency", "EUR"), document_id=a.get("document_id"))
    ctx.db.add(q)
    ctx.db.flush()
    if a.get("opportunity_id") and (o := ctx.db.get(Opportunity, a["opportunity_id"])):
        o.value = a["price_total"]
    return {"quote_id": q.id, "number": q.number}


def calculate_quote(ctx, a):
    items, cost = [], 0.0
    for it in a["items"]:
        line = round(it["hours"] * it["rate"], 2)
        cost += line
        items.append({"name": it["name"], "hours": it["hours"], "rate": it["rate"], "cost": line})
    margin = a.get("margin", 0.25)
    cost = round(cost, 2)
    return {"items": items, "cost_total": cost, "margin_pct": round(margin * 100, 1), "margin_amount": round(cost * margin, 2), "price_total": round(cost * (1 + margin), 2)}


def finance_estimate(ctx, a):
    p = _project(ctx, a) if (a.get("project_id") or ctx.task) else None
    e = FinanceEntry(kind="estimate", category=a.get("category", "coste_estimado"), amount=a["amount"], project_id=p.id if p else None,
                     client_id=p.client_id if p else None, description=a["description"][:400], source="agent", created_by=ctx.agent.key)
    ctx.db.add(e)
    ctx.db.flush()
    return {"entry_id": e.id, "note": "Estimación interna; no es contabilidad oficial"}


def profitability_report(ctx, a):
    p = _project(ctx, a)
    d = fin.project_profitability(ctx.db, p.id)
    inc_txt = f"{d['income']:.2f} {d['currency']} de ingresos oficiales registrados" if d["has_official_income"] else "No hay ingresos oficiales registrados todavía; la rentabilidad no es concluyente."
    content = (
        f"# Informe de rentabilidad — {p.name} ({p.code})\n\n## Ingresos\n{inc_txt}\n\n## Costes\nGastos oficiales registrados: {d['expenses']:.2f} {d['currency']}. "
        f"Estimaciones internas previas (no contables): {d['estimates']:.2f}.\n\n## Coste de IA\nCoste de modelos de IA imputado al proyecto: {d['ai_cost']:.4f} USD.\n\n"
        f"## Rentabilidad\nResultado = ingresos − gastos − coste de IA = {d['profit']:.2f}. Margen: {d['margin_pct'] if d['margin_pct'] is not None else 'n/d'}%. Presupuesto interno: {d['budget']:.2f}.\n\n"
        "## Conclusiones\nCifras calculadas directamente desde la base de datos (no estimadas por el agente). La contabilidad oficial debe conciliarse con las herramientas contables de la empresa.\n"
    )
    doc, _ = docs.create(ctx.db, f"Informe de rentabilidad — {p.code}", content, doc_type="profitability_report", project_id=p.id, client_id=p.client_id,
                         department_id=ctx.agent.department_id, task_id=ctx.task.id if ctx.task else None, author_type="agent", author_id=ctx.agent.id)
    mem.add_item(ctx.db, "historical", f"Resultado económico {p.code}", f"Ingresos {d['income']}, gastos {d['expenses']}, IA {d['ai_cost']}, beneficio {d['profit']}", scope="project",
                 scope_ref=p.id, source_type="system", source_ref=doc.id, author_id=ctx.agent.id)
    if ctx.task:
        ts.add_evidence(ctx.db, ctx.task.id, "document", f"Informe de rentabilidad v{doc.current_version}", "document", doc.id, d)
    return {"document_id": doc.id, **d}


def project_report(ctx, a):
    from ..database.models import Evidence  # noqa: F401

    p = _project(ctx, a)
    pr = proj.progress(ctx.db, p.id)
    tasks = ctx.db.scalars(select(Task).where(Task.project_id == p.id, Task.id != (ctx.task.id if ctx.task else ""))).all()
    deliverables = ctx.db.scalars(select(Document).where(Document.project_id == p.id, Document.deleted.is_(False), Document.doc_type != "delivery_report")).all()
    corrections = [t for t in tasks if t.kind == "correction"]
    rejected = [t for t in tasks if t.validation and t.validation.get("passed") is False]
    lines = "\n".join(f"- {d.title} (v{d.current_version}, {d.doc_type})" for d in deliverables) or "- (sin entregables registrados)"
    content = (
        f"# Informe de entrega — {p.name} ({p.code})\n\n## Resumen de entrega\nEstado del proyecto: {p.status}. Progreso: {pr['percent']}% ({pr['done']} de {pr['total']} tareas). "
        f"Presupuesto interno: {p.budget:.2f} {p.currency}.\n\n## Entregables\n{lines}\n\n## Resultados de calidad\nTareas validadas por Calidad: {sum(1 for t in tasks if t.status == 'completed')}. "
        f"Validaciones fallidas detectadas: {len(rejected)}.\n\n## Incidencias y correcciones\nTareas de corrección generadas: {len(corrections)}. "
        + ("\n".join(f"- {t.title}" for t in corrections) or "Sin correcciones necesarias.") + "\n\n## Siguientes pasos\nRevisión final del propietario, emisión de factura por contabilidad y seguimiento postventa por Atención al cliente.\n"
    )
    doc, _ = docs.create(ctx.db, f"Informe de entrega — {p.code}", content, doc_type="delivery_report", project_id=p.id, client_id=p.client_id,
                         department_id=ctx.agent.department_id, task_id=ctx.task.id if ctx.task else None, author_type="agent", author_id=ctx.agent.id)
    if ctx.task:
        ts.add_evidence(ctx.db, ctx.task.id, "document", f"Informe de entrega v{doc.current_version}", "document", doc.id)
    return {"document_id": doc.id, "progress": pr, "corrections": len(corrections)}


# ───────── Mundo exterior ─────────
def _assert_public_url(url: str) -> str:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ToolError("Solo se permiten URLs http(s)")
    allowed = [h.strip() for h in get_settings().web_fetch_allowed_hosts.split(",") if h.strip()]
    if allowed and u.hostname not in allowed:
        raise ToolError("Host no incluido en la lista blanca de web_fetch")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except socket.gaierror as e:
        raise ToolError("No se pudo resolver el host") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ToolError("Bloqueado (SSRF): la URL apunta a una red interna")
    return url


def web_fetch(ctx, a):
    url = _assert_public_url(a["url"])
    try:
        with httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "AICompanyOS/0.1"}) as c:
            r = c.get(url)
    except httpx.HTTPError as e:
        raise ToolError(f"Error de red: {type(e).__name__}") from e
    if 300 <= r.status_code < 400:
        raise ToolError("Redirección no seguida (por seguridad); indica la URL final")
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", r.text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    wrapped, flags = wrap_untrusted(text, url)
    if flags:
        from ..security.audit import audit

        audit(ctx.db, "agent", ctx.agent.id, "security.prompt_injection_flagged", "url", None, {"url": url, "patterns": flags}, "denied")
    return {"status_code": r.status_code, "content": wrapped, "injection_flags": len(flags)}


def run_python(ctx, a):
    r = sandbox_run(a["code"], a.get("timeout"))
    return {"exit_code": r.exit_code, "stdout": r.stdout, "stderr": r.stderr, "timed_out": r.timed_out, "network_isolated": r.network_isolated}


def _smtp_send(to: str, subject: str, body: str, sender: str = "") -> tuple[str, str | None]:
    s = get_settings()
    if not s.smtp_host:
        return "not_configured", "SMTP no configurado: el mensaje queda en la bandeja de salida sin enviarse"
    try:
        msg = EmailMessage()
        msg["From"] = Address(display_name=f"{sender} · AI Company OS" if sender else "AI Company OS", addr_spec=s.smtp_from)
        msg["To"], msg["Subject"] = to, subject
        msg.set_content(body + (f"\n\n--\n{sender}. Mensaje enviado por un agente de IA de AI Company OS." if sender else ""))
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as srv:
            srv.starttls()  # shortcut: solo STARTTLS (587); el puerto 465 (SSL directo) no está soportado, usar SMTP_SSL si hace falta
            if s.smtp_user and s.smtp_password:
                srv.login(s.smtp_user, s.smtp_password)
            srv.send_message(msg)
        return "sent", None
    except Exception as e:  # noqa: BLE001
        return "failed", f"{type(e).__name__}: {e}"[:300]


def _outbound(ctx, a, approval_note: str = "") -> Outbound:
    status, err = _smtp_send(a["to"], a["subject"], a["body"], f"{ctx.agent.name}, {ctx.agent.role_title}")
    ob = Outbound(channel="email", to_addr=a["to"], subject=a["subject"], body=a["body"], status=status, error=err, agent_id=ctx.agent.id, task_id=ctx.task.id if ctx.task else None)
    ctx.db.add(ob)
    ctx.db.flush()
    return ob


def send_email(ctx, a):
    ob = _outbound(ctx, a)
    return {"outbound_id": ob.id, "delivery": ob.status, "detail": ob.error}


def send_proposal(ctx, a):
    q = ctx.db.get(Quote, a["quote_id"])
    if not q:
        raise ToolError("Presupuesto no encontrado")
    ob = _outbound(ctx, {"to": a["to"], "subject": a["subject"], "body": a["body"]})
    q.status = "sent"
    if q.opportunity_id and (o := ctx.db.get(Opportunity, q.opportunity_id)):
        o.stage = "proposal"
        o.probability = 40
    ctx.db.add(Interaction(client_id=q.client_id, kind="email", summary=f"Propuesta {q.number} enviada a {a['to']} ({ob.status})", by_type="agent", by_id=ctx.agent.id))
    return {"outbound_id": ob.id, "quote": q.number, "delivery": ob.status, "detail": ob.error}


def n8n_trigger(ctx, a):
    st = ctx.db.get(Setting, "n8n_webhook_url")
    url = (st.value if st and st.value else None) or get_settings().n8n_webhook_url
    if not url:
        raise ToolError("n8n no está configurado (AICOS_N8N_WEBHOOK_URL o Ajustes)")
    try:
        with httpx.Client(timeout=20) as c:
            r = c.post(url, json={"event": a["event"], "data": a.get("data", {}), "source": "ai-company-os", "agent": ctx.agent.key})
    except httpx.HTTPError as e:
        raise ToolError(f"Error llamando a n8n: {type(e).__name__}") from e
    if r.status_code >= 400:  # antes un 404/500 de n8n se daba por buena la llamada
        raise ToolError(f"n8n respondió {r.status_code}")
    return {"status_code": r.status_code}


def make_payment(ctx, a):
    ob = Outbound(channel="payment_order", to_addr=a["payee"], subject=f"{a['amount']} {a.get('currency', 'EUR')} — {a['concept']}", body=a["concept"], status="queued",
                  error="Sin integración bancaria: orden registrada para ejecución manual por una persona", agent_id=ctx.agent.id, task_id=ctx.task.id if ctx.task else None)
    ctx.db.add(ob)
    ctx.db.flush()
    return {"payment_order_id": ob.id, "status": "queued_for_human_execution"}


# ───────── Descripciones para aprobaciones (lo que ve la persona que aprueba) ─────────
def _d_proposal(ctx, a):
    q = ctx.db.get(Quote, a["quote_id"])
    return (f"Enviar la propuesta {q.number if q else '?'} a {a['to']} — importe {q.price_total if q else '?'} {q.currency if q else ''}", 0.0, [f"cliente:{q.client_id if q else '?'}", f"email:{a['to']}"])


def _d_email(ctx, a):
    return (f"Enviar email a {a['to']}: «{a['subject']}»", 0.0, [f"email:{a['to']}"])


def _d_payment(ctx, a):
    return (f"PAGO de {a['amount']} {a.get('currency', 'EUR')} a {a['payee']}: {a['concept']}", float(a["amount"]), [f"beneficiario:{a['payee']}"])


def _d_delete(ctx, a):
    d = ctx.db.get(Document, a["document_id"])
    return (f"Borrar el documento «{d.title if d else a['document_id']}»", 0.0, [f"documento:{a['document_id']}"])


def _d_n8n(ctx, a):
    return (f"Lanzar la automatización externa «{a['event']}»", 0.0, ["sistema externo: n8n"])


_ITEM = {"type": "object", "properties": {"name": STR, "hours": {"type": "number", "minimum": 0}, "rate": {"type": "number", "minimum": 0}}, "required": ["name", "hours", "rate"]}
_TASK = {"type": "object", "properties": {
    "ref": STR, "title": STR, "description": STR, "assignee_key": STR, "depends_on": {"type": "array", "items": STR}, "requirements": {"type": "array", "items": STR},
    "deliverable_type": STR, "priority": {"enum": ["low", "medium", "high", "critical"]}, "due_days": {"type": "integer", "minimum": 1, "maximum": 365},
    "acceptance_criteria": {"type": "array", "items": {"type": "object"}}, "kind": {"enum": ["work", "planning"]}, "context": {"type": "object"}},
    "required": ["ref", "title", "assignee_key"], "additionalProperties": False}

_DEFS = [
    ("memory_search", "Buscar en memoria", "Busca en la memoria empresarial (operativa, conocimiento, histórica) por similitud.", "memory_read", S(query=STR, tier={"enum": ["operational", "knowledge", "historical"]}, limit={"type": "integer", "minimum": 1, "maximum": 10}), ["query"], memory_search, {}),
    ("memory_write", "Escribir en memoria", "Guarda conocimiento o lecciones. Nunca modifica registros históricos existentes.", "memory_write", S(title=STR, content=STR, tier={"enum": ["operational", "knowledge", "historical"]}, scope={"enum": ["company", "department", "project", "agent"]}), ["title", "content", "tier"], memory_write, {}),
    ("read_document", "Leer documento", "Lee un documento del repositorio (con control de acceso).", "read_document", S(document_id=STR), ["document_id"], read_document, {}),
    ("search_documents", "Buscar documentos", "Busca documentos por texto, proyecto o tipo.", "read_document", S(query=STR, project_id=STR, doc_type=STR), [], search_documents, {}),
    ("create_document", "Crear documento", "Crea un documento versionado en el repositorio (o una nueva versión si el título ya existe en el proyecto).", "create_document", S(title=STR, doc_type=STR, content=STR, tags={"type": "array", "items": STR}, classification={"enum": ["public", "internal", "confidential"]}, project_id=STR), ["title", "content"], create_document, {}),
    ("update_document", "Actualizar documento", "Añade una nueva versión a un documento existente.", "update_document", S(document_id=STR, content=STR, change_note=STR), ["document_id", "content"], update_document, {}),
    ("delete_document", "Borrar documento", "Borra (soft-delete) un documento. NIVEL 3: requiere autorización humana.", "delete_data", S(document_id=STR), ["document_id"], delete_document, {"describe": _d_delete}),
    ("delegate_task", "Delegar tarea", "Delega una subtarea en otro agente (solo si estás autorizado). La responsabilidad sigue siendo tuya.", "delegate_task", S(kind={"enum": ["work", "planning"]}, title=STR, description=STR, assignee_key=STR, requirements={"type": "array", "items": STR}, deliverable_type=STR, acceptance_criteria={"type": "array", "items": {"type": "object"}}, depends_on={"type": "array", "items": STR}, due_days={"type": "integer", "minimum": 1}, priority={"enum": ["low", "medium", "high", "critical"]}, project_id=STR), ["title", "assignee_key"], delegate_task, {}),
    ("plan_project", "Planificar proyecto", "Crea un conjunto de tareas con dependencias y responsables (DAG).", "plan_project", S(project_id=STR, tasks={"type": "array", "items": _TASK, "minItems": 1, "maxItems": 40}), ["tasks"], plan_project, {}),
    ("send_message", "Enviar mensaje interno", "Mensaje estructurado a un agente, departamento o al propietario.", "send_internal_message", S(to_agent=STR, to_department=STR, to_user={"type": "boolean"}, type={"enum": ["new_task", "info_request", "delivery", "review_request", "incident", "blocker", "approval_request", "resolution", "notification"]}, subject=STR, content=STR, priority={"enum": ["low", "medium", "high", "critical"]}, refs={"type": "array", "items": STR}), ["subject", "content"], send_message, {}),
    ("crm_log_interaction", "Registrar interacción CRM", "Registra una comunicación/nota en la ficha del cliente.", "crm_write", S(client_id=STR, kind={"enum": ["email", "call", "meeting", "note"]}, summary=STR), ["client_id", "summary"], crm_log_interaction, {}),
    ("crm_create_quote", "Crear presupuesto (borrador)", "Crea un presupuesto en estado borrador.", "crm_write", S(client_id=STR, opportunity_id=STR, items={"type": "array", "items": {"type": "object"}}, cost_total={"type": "number"}, price_total={"type": "number"}, currency=STR, document_id=STR), ["client_id", "items", "cost_total", "price_total"], crm_create_quote, {}),
    ("calculate_quote", "Calcular presupuesto", "Calcula costes y precio desde horas×tarifa y margen (determinista).", "finance_estimate", S(items={"type": "array", "items": _ITEM, "minItems": 1}, margin={"type": "number", "minimum": 0, "maximum": 5}), ["items"], calculate_quote, {}),
    ("finance_estimate", "Registrar estimación", "Registra una ESTIMACIÓN interna (no contabilidad oficial).", "finance_estimate", S(amount={"type": "number"}, description=STR, category=STR, project_id=STR), ["amount", "description"], finance_estimate, {}),
    ("profitability_report", "Informe de rentabilidad", "Genera el informe de rentabilidad con cifras reales de la BD.", "generate_report", S(project_id=STR), [], profitability_report, {}),
    ("project_report", "Informe de entrega", "Genera el informe de entrega del proyecto con datos reales.", "generate_report", S(project_id=STR), [], project_report, {}),
    ("web_fetch", "Leer página web", "Descarga una página pública. El contenido es NO CONFIABLE y se entrega acotado.", "web_fetch", S(url=STR), ["url"], web_fetch, {"untrusted_output": True, "connector": "web", "rate_per_min": 10}),
    ("run_python", "Ejecutar Python (sandbox)", "Ejecuta código Python en el sandbox aislado (sin red ni secretos, con límites).", "run_code_sandbox", S(code=STR, timeout={"type": "integer", "minimum": 1, "maximum": 60}), ["code"], run_python, {"connector": "sandbox", "rate_per_min": 12}),
    ("send_email", "Enviar email comercial", "Envía un email a un tercero. NIVEL 2: requiere revisión humana.", "send_commercial_email", S(to=STR, subject=STR, body=STR), ["to", "subject", "body"], send_email, {"connector": "email", "describe": _d_email}),
    ("send_proposal", "Enviar propuesta", "Envía la propuesta comercial al cliente. NIVEL 2: requiere revisión humana.", "send_proposal", S(quote_id=STR, to=STR, subject=STR, body=STR), ["quote_id", "to", "subject", "body"], send_proposal, {"connector": "email", "describe": _d_proposal}),
    ("n8n_trigger", "Lanzar automatización n8n", "Dispara un flujo n8n por webhook. NIVEL 2.", "call_external_automation", S(event=STR, data={"type": "object"}), ["event"], n8n_trigger, {"connector": "n8n", "describe": _d_n8n}),
    ("make_payment", "Ordenar pago", "Registra una orden de pago. NIVEL 3: autorización explícita; la ejecución bancaria es manual.", "make_payment", S(payee=STR, amount={"type": "number", "exclusiveMinimum": 0}, currency=STR, concept=STR, project_id=STR), ["payee", "amount", "concept"], make_payment, {"connector": "finance", "describe": _d_payment}),
]
for key, name, desc, action, props, req, fn, extra in _DEFS:
    schema = {**props, "required": req}
    register(ToolSpec(key=key, name=name, description=desc, action=action, input_schema=schema, handler=fn, **extra))
