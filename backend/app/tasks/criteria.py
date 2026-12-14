"""Biblioteca de criterios de aceptación. Los criterios por tipo de entregable son OBLIGATORIOS:
quien crea la tarea puede añadir más, pero no quitarlos."""
from __future__ import annotations

import json

SECTIONS: dict[str, list[str]] = {
    "research_report": ["Resumen ejecutivo", "Perfil del negocio", "Mercado y competencia", "Oportunidades", "Fuentes y limitaciones"],
    "needs_analysis": ["Resumen", "Necesidades detectadas", "Requisitos", "Riesgos", "Recomendación"],
    "cost_estimate": ["Supuestos", "Desglose de costes", "Margen", "Total"],
    "proposal": ["Resumen", "Alcance", "Entregables", "Calendario", "Inversión", "Condiciones"],
    "proposal_sent": [],
    "design_brief": ["Objetivos de diseño", "Identidad visual", "Prototipo de interfaz", "Criterios de accesibilidad"],
    "marketing_plan": ["Objetivos", "Público objetivo", "Canales", "Calendario de contenidos", "Métricas"],
    "support_plan": ["Procedimiento de atención", "Niveles de servicio (SLA)", "Escalado", "Métricas de satisfacción"],
    "admin_checklist": ["Documentación requerida", "Borrador de contrato", "Plazos administrativos", "Pendiente de firma humana"],
    "delivery_report": ["Resumen de entrega", "Entregables", "Resultados de calidad", "Incidencias y correcciones", "Siguientes pasos"],
    "profitability_report": ["Ingresos", "Costes", "Coste de IA", "Rentabilidad", "Conclusiones"],
    "strategy_plan": ["Objetivos", "Análisis de situación", "Líneas de acción", "Riesgos", "Indicadores"],
    "generic_report": ["Resumen", "Desarrollo", "Conclusiones"],
    "code": [],
}
MIN_WORDS = {"code": 0, "proposal_sent": 0}


def default_criteria(deliverable_type: str | None, kind: str = "work") -> list[dict]:
    if kind == "planning":
        return [{"type": "tasks_created", "min": 1}]
    if not deliverable_type:
        return []
    out: list[dict] = []
    if deliverable_type == "proposal_sent":
        return [{"type": "tool_executed", "tool": "send_proposal"}]
    out.append({"type": "document_exists", "doc_type": "code" if deliverable_type == "code" else None})
    if deliverable_type == "code":
        out.append({"type": "python_selftest"})
    else:
        secs = SECTIONS.get(deliverable_type, SECTIONS["generic_report"])
        out.append({"type": "sections", "sections": secs})
        out.append({"type": "min_words", "value": MIN_WORDS.get(deliverable_type, 80)})
    out.append({"type": "no_placeholders"})
    return out


def merge_criteria(deliverable_type: str | None, kind: str, extra: list[dict] | None) -> list[dict]:
    base = default_criteria(deliverable_type, kind)
    seen = {json.dumps(c, sort_keys=True) for c in base}
    for c in extra or []:
        key = json.dumps(c, sort_keys=True)
        if key not in seen and isinstance(c, dict) and c.get("type"):
            base.append(c)
            seen.add(key)
    return base
