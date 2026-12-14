"""Modelo SIMULADO determinista. Permite operar la plataforma completa sin credenciales ni red.

IMPORTANTE: no razona. Sigue guiones por puesto/tipo de entregable y genera documentos plantillados con los datos del
encargo. Para trabajo real, configure un proveedor (Ollama/Anthropic/OpenAI-compatible) en Ajustes → Modelos."""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any, Callable

from ..tasks.criteria import SECTIONS

DEFAULT_SCOPE = [
    {"name": "Diseño de identidad e interfaz", "hours": 20, "rate": 60},
    {"name": "Desarrollo e integraciones", "hours": 60, "rate": 70},
    {"name": "Marketing y lanzamiento", "hours": 15, "rate": 55},
    {"name": "Atención al cliente y administración", "hours": 8, "rate": 45},
]


def _j(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False)


def _tool(tool: str, args: dict, thought: str = "") -> dict:
    return {"thought": thought, "tool": tool, "args": args}


def _num(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text)
    return float(m.group(1).replace(",", "")) if m else None


# ───────── Plantillas de documentos ─────────
def _ctx(meta: dict) -> dict:
    proj = meta.get("project", {})
    pc = proj.get("context", {}) or {}
    t = meta["task"]
    return {
        "client": pc.get("client_name") or proj.get("name", "el cliente"), "industry": pc.get("industry") or "su sector", "need": pc.get("need") or t.get("description", ""),
        "website": pc.get("website") or "sin web indicada", "project": proj.get("name", ""), "reqs": t.get("requirements") or [], "title": t["title"],
        "deps": meta.get("deps", []), "feedback": t.get("feedback") or [], "pc": pc,
    }


def _para(dtype: str, section: str, c: dict, extra: dict) -> str:
    cl, ind, need = c["client"], c["industry"], c["need"]
    dep_titles = ", ".join(d["title"] for d in c["deps"]) or "los datos iniciales del encargo"
    lib = {
        "Resumen ejecutivo": f"Este informe resume lo conocido sobre {cl}, que opera en {ind}. Se parte de la necesidad declarada: «{need}». El análisis se ha elaborado en modo simulado a partir de los datos registrados en el CRM.",
        "Perfil del negocio": f"{cl} es una organización del sector {ind}. Sitio web declarado: {c['website']}. No se han contrastado cifras externas; los datos proceden del alta del cliente y deben verificarse en la primera reunión.",
        "Mercado y competencia": f"El sector {ind} presenta competidores locales y plataformas generalistas. Se recomienda comparar propuesta de valor, precios y canales de captación de al menos tres competidores directos antes de cerrar el alcance.",
        "Oportunidades": f"Principales oportunidades para {cl}: mejorar la captación digital, automatizar procesos repetitivos y consolidar la imagen de marca, alineadas con la necesidad «{need}».",
        "Fuentes y limitaciones": "Fuentes: ficha del CRM y memoria interna. Limitación: no se ha consultado información externa en esta ejecución simulada; las conclusiones deben contrastarse con fuentes verificadas antes de comprometer el alcance.",
        "Resumen": f"Documento elaborado para {cl} ({c['project']}). Integra el trabajo previo: {dep_titles}. Objetivo: {need}.",
        "Necesidades detectadas": f"A partir de la información disponible, {cl} necesita: (1) resolver «{need}», (2) una presencia digital coherente y (3) un proceso medible de captación y atención de clientes.",
        "Requisitos": "Requisitos funcionales y no funcionales: " + ("; ".join(c["reqs"]) if c["reqs"] else "contenido editable por el cliente, diseño adaptable a móvil, analítica básica, cumplimiento de protección de datos") + ".",
        "Riesgos": "Riesgos: ambigüedad del alcance, retrasos en la aportación de contenidos por parte del cliente y dependencia de terceros. Mitigación: hitos quincenales, aprobación escrita del alcance y contenidos mínimos acordados.",
        "Recomendación": f"Se recomienda proponer a {cl} un proyecto por fases, con un primer entregable demostrable en cuatro semanas y revisión de Calidad antes de cada entrega.",
        "Supuestos": "Supuestos: tarifas por hora vigentes de cada departamento, margen comercial configurable, sin costes de terceros no listados y alcance según la necesidad declarada.",
        "Desglose de costes": extra.get("breakdown", "Desglose pendiente de cálculo."),
        "Margen": f"Margen aplicado sobre el coste interno: {extra.get('margin_pct', 25)}% (importe {extra.get('margin_amount', 0):.2f}).",
        "Total": extra.get("totals", ""),
        "Alcance": f"Alcance propuesto para {cl}: {need}. Incluye diseño, desarrollo, plan de lanzamiento, procedimiento de atención y documentación administrativa. Quedan fuera costes de terceros y mantenimiento posterior.",
        "Entregables": "Entregables: identidad y prototipo, módulo funcional con pruebas, plan de marketing, procedimiento de atención al cliente (SLA) e informe final de entrega.",
        "Calendario": "Calendario estimado: semana 1 diseño; semanas 2-4 desarrollo; semana 5 marketing y atención; semana 6 revisión de calidad y entrega.",
        "Inversión": extra.get("investment", "Inversión según presupuesto adjunto."),
        "Condiciones": "Condiciones: validez de la oferta 30 días, pago por hitos, cambios de alcance mediante adenda, confidencialidad mutua. Esta propuesta no es vinculante hasta su firma por ambas partes.",
        "Objetivos de diseño": f"Transmitir confianza y claridad para {cl}, facilitar la conversión y mantener coherencia entre web, materiales comerciales y comunicaciones.",
        "Identidad visual": "Paleta sobria con un color de acento, tipografía legible sin serifa, retícula de 12 columnas y biblioteca de componentes reutilizables.",
        "Prototipo de interfaz": "Estructura propuesta: portada con propuesta de valor, servicios, casos, contacto. Prototipo navegable en baja fidelidad listo para validar con el cliente.",
        "Criterios de accesibilidad": "Contraste AA, navegación por teclado, textos alternativos y etiquetas en formularios.",
        "Objetivos": f"Objetivos medibles para {cl}: aumentar el tráfico cualificado, generar contactos comerciales y consolidar la marca durante los primeros tres meses.",
        "Público objetivo": f"Clientes potenciales de {cl} en el sector {ind}, segmentados por necesidad, tamaño y canal de entrada.",
        "Canales": "Canales: SEO on-page, email marketing, redes sociales profesionales y contenidos propios; publicidad de pago solo previa aprobación humana.",
        "Calendario de contenidos": "Cuatro semanas de contenidos: presentación, caso práctico, guía descargable y comunicado de lanzamiento (publicación sujeta a revisión humana).",
        "Métricas": "Métricas: sesiones, tasa de conversión, coste por contacto, tiempo de respuesta y satisfacción del cliente.",
        "Procedimiento de atención": "Recepción, clasificación por severidad, primera respuesta autorizada, seguimiento y cierre. Las respuestas con compromisos requieren revisión humana.",
        "Niveles de servicio (SLA)": "Primera respuesta en 4 horas laborables; resolución crítica en 24 horas; informe mensual de incidencias.",
        "Escalado": "Escalado al responsable de departamento a las 8 horas y a la dirección de operaciones a las 24 horas sin resolución.",
        "Métricas de satisfacción": "Encuesta breve tras cada cierre, objetivo ≥ 4,3/5, revisión mensual con Calidad.",
        "Documentación requerida": "Datos fiscales del cliente, persona de contacto autorizada, accesos acordados y aprobación formal del alcance.",
        "Borrador de contrato": f"Borrador de contrato de servicios entre la empresa y {cl}: objeto, alcance, precio, plazos, propiedad intelectual y confidencialidad. Documento preparatorio sin validez hasta su revisión legal.",
        "Plazos administrativos": "Alta del cliente en 48 horas, emisión de factura por hitos según el contrato, archivo documental al cierre.",
        "Pendiente de firma humana": "La firma de contratos está reservada al propietario (acción de nivel 3). Los agentes solo preparan el borrador.",
        "Resumen de entrega": "Resumen de la entrega al cliente.",
        "Análisis de situación": f"Situación actual de {cl} en {ind}: necesidad «{need}», recursos limitados y oportunidad de mejorar su captación digital.",
        "Líneas de acción": "Líneas de acción: (1) cimientos digitales, (2) captación, (3) fidelización. Cada una con responsable, hito y métrica.",
        "Indicadores": "Indicadores clave: ingresos incrementales, coste de adquisición, retención y plazo de entrega.",
        "Desarrollo": f"Desarrollo del trabajo «{c['title']}» a partir de: {dep_titles}.",
        "Conclusiones": "Conclusiones: el trabajo cumple los requisitos indicados y queda listo para revisión de Calidad.",
    }
    return lib.get(section, f"Sección «{section}» del trabajo «{c['title']}» para {cl}, elaborada a partir de {dep_titles}.")


def render_document(dtype: str, meta: dict, extra: dict | None = None) -> str:
    c = _ctx(meta)
    t = meta["task"]
    crit = next((x for x in t.get("acceptance_criteria", []) if x.get("type") == "sections"), None)
    sections = list(crit["sections"]) if crit else list(SECTIONS.get(dtype, SECTIONS["generic_report"]))
    if t.get("context", {}).get("simulate_defect") and t.get("correction_round", 0) == 0 and len(sections) > 3:
        sections = sections[:-1]  # defecto simulado: omite una sección obligatoria
    out = [f"# {t['title']}", "", f"*Proyecto:* {c['project']} · *Cliente:* {c['client']} · *Generado:* {dt.date.today().isoformat()} (modo simulado)", ""]
    if c["feedback"]:
        out += ["> Correcciones aplicadas tras la revisión: " + "; ".join(f["text"] for f in c["feedback"][-3:]), ""]
    for s in sections:
        out += [f"## {s}", _para(dtype, s, c, extra or {}), ""]
    return "\n".join(out)


CODE_OK = '''"""Módulo de cálculo de presupuesto (generado por el agente de desarrollo)."""


def calcular_presupuesto(partidas, margen=0.25):
    """partidas: lista de dicts con 'horas' y 'tarifa'. Devuelve (coste, precio)."""
    coste = round(sum(p["horas"] * p["tarifa"] for p in partidas), 2)
    precio = round(coste * (1 + margen), 2)
    return coste, precio


if __name__ == "__main__":
    c, p = calcular_presupuesto([{"horas": 10, "tarifa": 50}, {"horas": 4, "tarifa": 75}], 0.2)
    assert c == 800.0, c
    assert p == 960.0, p
    assert calcular_presupuesto([], 0.3) == (0.0, 0.0)
    print("OK")
'''
CODE_BUG = CODE_OK.replace("coste * (1 + margen)", "coste * (1 - margen)")  # defecto simulado


# ───────── Guiones por tipo de tarea ─────────
Step = Callable[[list[dict], dict], dict]


def _out(results: list[dict], tool: str) -> dict:
    for r in reversed(results):
        if r.get("tool") == tool and r.get("status") == "ok":
            return r.get("output", {})
    return {}


def _dep_text(meta: dict, dtype: str) -> str:
    for d in meta.get("deps", []):
        if d.get("deliverable_type") == dtype:
            return d.get("content", "")
    return ""


def _dep_result_tool(meta: dict, tool: str) -> dict:
    for d in meta.get("deps", []):
        for o in (d.get("result") or {}).get("tool_outputs", []):
            if o.get("tool") == tool:
                return o.get("output", {})
    return {}


def _scope(meta: dict) -> list[dict]:
    return (meta.get("project", {}).get("context") or {}).get("scope_items") or DEFAULT_SCOPE


def _planning_tasks(meta: dict) -> list[dict]:
    pc = meta.get("project", {}).get("context", {}) or {}
    tpl = pc.get("plan_template", "delivery")
    cl = pc.get("client_name") or meta["project"]["name"]
    if tpl == "delivery":
        defect = bool(pc.get("simulate_defect"))
        return [
            {"ref": "design", "title": f"Diseñar identidad y prototipo para {cl}", "description": "Crear el brief de diseño con identidad visual y prototipo de interfaz.", "assignee_key": "design_lead", "deliverable_type": "design_brief", "priority": "high", "due_days": 7},
            {"ref": "dev", "title": f"Desarrollar el módulo de presupuestos de {cl} con pruebas", "description": "Implementar el módulo en Python con pruebas autoverificables.", "assignee_key": "dev_lead", "deliverable_type": "code", "depends_on": ["design"], "priority": "high", "due_days": 14, "context": {"simulate_defect": defect}},
            {"ref": "mkt", "title": f"Plan de lanzamiento y contenidos para {cl}", "description": "Plan de marketing con calendario de contenidos y métricas.", "assignee_key": "marketing_lead", "deliverable_type": "marketing_plan", "depends_on": ["design"], "due_days": 14},
            {"ref": "sup", "title": f"Procedimiento de atención al cliente y SLA para {cl}", "description": "Definir el procedimiento de atención, escalado y satisfacción.", "assignee_key": "support_lead", "deliverable_type": "support_plan", "due_days": 10},
            {"ref": "adm", "title": f"Preparar contrato y checklist documental de {cl}", "description": "Checklist documental y borrador de contrato (la firma es humana).", "assignee_key": "admin_lead", "deliverable_type": "admin_checklist", "due_days": 7},
            {"ref": "rep", "title": "Informe de entrega y resultados", "description": "Compilar el informe de entrega con datos reales del proyecto.", "assignee_key": "pm", "deliverable_type": "delivery_report", "depends_on": ["dev", "mkt", "sup", "adm"], "due_days": 21},
            {"ref": "fin", "title": "Informe de rentabilidad del proyecto", "description": "Calcular la rentabilidad con ingresos oficiales, gastos y coste de IA.", "assignee_key": "finance_lead", "deliverable_type": "profitability_report", "depends_on": ["rep"], "due_days": 24},
        ]
    return [  # plantilla genérica para objetivos del propietario
        {"ref": "res", "title": "Investigación de contexto del objetivo", "description": pc.get("objective", ""), "assignee_key": "research_lead", "deliverable_type": "research_report", "due_days": 5},
        {"ref": "str", "title": "Plan estratégico del objetivo", "description": pc.get("objective", ""), "assignee_key": "strategy_lead", "deliverable_type": "strategy_plan", "depends_on": ["res"], "due_days": 8},
        {"ref": "mkt", "title": "Plan de comunicación del objetivo", "description": pc.get("objective", ""), "assignee_key": "marketing_lead", "deliverable_type": "marketing_plan", "depends_on": ["str"], "due_days": 12},
        {"ref": "rep", "title": "Informe de entrega y resultados", "description": "Informe final con datos reales del proyecto.", "assignee_key": "pm", "deliverable_type": "delivery_report", "depends_on": ["mkt"], "due_days": 14},
    ]


def build_steps(meta: dict) -> list[Step]:
    t, ak = meta["task"], meta["agent_key"]
    kind, dtype = t["kind"], t.get("deliverable_type")
    pc = meta.get("project", {}).get("context", {}) or {}
    steps: list[Step] = [lambda r, m: _tool("memory_search", {"query": t["title"], "limit": 3}, "Consulto la memoria antes de empezar")]

    if kind == "planning":
        steps.append(lambda r, m: _tool("plan_project", {"tasks": _planning_tasks(m)}, "Descompongo el objetivo en tareas con responsables y dependencias"))
        return steps
    if t.get("context", {}).get("workflow") == "objective" and ak == "ceo":
        steps.append(lambda r, m: _tool("delegate_task", {
            "title": f"Elaborar el plan operativo: {pc.get('objective', t['title'])[:120]}", "description": pc.get("objective", t["description"]), "assignee_key": "coo",
            "kind": "planning", "acceptance_criteria": [{"type": "tasks_created", "min": 3}], "priority": "high"}, "Delego la planificación operativa en el COO"))
        return steps
    if dtype == "cost_estimate":
        steps += [
            lambda r, m: _tool("calculate_quote", {"items": _scope(m), "margin": 0.25}, "Calculo costes desde horas y tarifas"),
            lambda r, m: _tool("finance_estimate", {"amount": _out(r, "calculate_quote").get("cost_total", 0), "description": f"Coste interno estimado de {m['project']['name']}", "category": "coste_estimado"}),
        ]

        def doc(r, m):
            q = _out(r, "calculate_quote")
            br = "\n".join(f"- {i['name']}: {i['hours']} h × {i['rate']} = {i['cost']:.2f}" for i in q.get("items", []))
            totals = f"Total coste: {q.get('cost_total', 0):.2f}\nTotal precio: {q.get('price_total', 0):.2f}"
            return _tool("create_document", {"title": t["title"], "doc_type": "cost_estimate", "content": render_document("cost_estimate", m, {
                "breakdown": br, "margin_pct": q.get("margin_pct"), "margin_amount": q.get("margin_amount", 0), "totals": totals})})
        steps.append(doc)
    elif dtype == "proposal":
        def quote(r, m):
            ct = _dep_text(m, "cost_estimate")
            cost, price = _num(r"Total coste:\s*([\d.,]+)", ct), _num(r"Total precio:\s*([\d.,]+)", ct)
            if cost is None or price is None:
                q = {"cost_total": 0.0, "price_total": 0.0}
                items = _scope(m)
                cost = sum(i["hours"] * i["rate"] for i in items)
                price = round(cost * 1.25, 2)
            return _tool("crm_create_quote", {"client_id": m["project"]["client_id"], "opportunity_id": pc.get("opportunity_id"), "items": _scope(m), "cost_total": cost, "price_total": price, "currency": "EUR"})
        steps.append(quote)

        def doc(r, m):
            q = _out(r, "crm_create_quote")
            price = _num(r"Total precio:\s*([\d.,]+)", _dep_text(m, "cost_estimate"))
            inv = f"Inversión total propuesta: {price:.2f} EUR (presupuesto {q.get('number', '')}), IVA no incluido." if price else "Inversión según presupuesto adjunto."
            return _tool("create_document", {"title": t["title"], "doc_type": "proposal", "content": render_document("proposal", m, {"investment": inv})})
        steps.append(doc)
    elif dtype == "proposal_sent":
        def send(r, m):
            qo = _dep_result_tool(m, "crm_create_quote")
            body = (f"Estimado/a {pc.get('contact_name', 'cliente')},\n\nAdjuntamos nuestra propuesta {qo.get('number', '')} para {pc.get('client_name', '')}. "
                    "Quedamos a su disposición para resolver cualquier duda.\n\nUn saludo,\nEquipo comercial")
            return _tool("send_proposal", {"quote_id": qo.get("quote_id", ""), "to": pc.get("contact_email", ""), "subject": f"Propuesta {qo.get('number', '')} — {pc.get('client_name', '')}", "body": body},
                         "La propuesta es una comunicación externa: requiere aprobación humana")
        steps.append(send)
    elif dtype == "code":
        bug = bool(t.get("context", {}).get("simulate_defect")) and t.get("correction_round", 0) == 0
        code = CODE_BUG if bug else CODE_OK
        steps.append(lambda r, m: _tool("create_document", {"title": t["title"], "doc_type": "code", "content": code}))
        if not bug:
            steps.append(lambda r, m: _tool("run_python", {"code": code}, "Ejecuto las pruebas autoverificables en el sandbox"))
    elif dtype == "delivery_report":
        steps.append(lambda r, m: _tool("project_report", {}, "Compilo el informe con los datos reales del proyecto"))
    elif dtype == "profitability_report":
        steps.append(lambda r, m: _tool("profitability_report", {}, "Calculo la rentabilidad con cifras de la BD"))
    elif dtype:
        steps.append(lambda r, m: _tool("create_document", {"title": t["title"], "doc_type": dtype, "content": render_document(dtype, m)}))
    else:
        steps.append(lambda r, m: _tool("create_document", {"title": t["title"], "doc_type": "generic_report", "content": render_document("generic_report", m)}))
    return steps


def respond(meta: dict, messages: list[dict]) -> str:
    if meta.get("purpose") == "plan":
        t = meta["task"]
        return f"Plan: 1) consultar memoria y contexto; 2) producir el trabajo «{t['title']}»; 3) verificar con los criterios de aceptación; 4) entregar a revisión de Calidad."
    results = meta.get("results", [])
    steps = build_steps(meta)
    i = len(results)
    if i < len(steps):
        return _j(steps[i](results, meta))
    doc_id = None
    for r in reversed(results):
        o = r.get("output", {})
        if r.get("status") == "ok" and o.get("document_id"):
            doc_id = o["document_id"]
            break
    failed = [r for r in results if r.get("status") not in ("ok",)]
    summary = f"Trabajo «{meta['task']['title']}» completado en modo simulado."
    if failed:
        summary += f" Atención: {len(failed)} herramienta(s) fallaron: " + "; ".join(f"{f.get('tool')}: {f.get('error', f.get('status'))}" for f in failed)
    return _j({"final": {"summary": summary, "deliverable_doc_id": doc_id}})
