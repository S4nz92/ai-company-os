"""Cálculos financieros a partir de datos reales de BD. Las ESTIMACIONES de agentes (source=agent, kind=estimate) nunca se
mezclan con la contabilidad oficial (kind=income/expense registrados por personas)."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database.models import Agent, FinanceEntry, LLMCall, Project, Task


def ai_cost_by_project(db: Session) -> dict[str, float]:
    rows = db.execute(select(Task.project_id, func.sum(LLMCall.cost_usd)).join(LLMCall, LLMCall.task_id == Task.id).group_by(Task.project_id)).all()
    return {p: float(c or 0) for p, c in rows}


def project_profitability(db: Session, project_id: str) -> dict:
    inc = float(db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.project_id == project_id, FinanceEntry.kind == "income")) or 0)
    exp = float(db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.project_id == project_id, FinanceEntry.kind == "expense")) or 0)
    est = float(db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.project_id == project_id, FinanceEntry.kind == "estimate")) or 0)
    ai = ai_cost_by_project(db).get(project_id, 0.0)
    ai_cost = ai  # USD; se contabiliza 1:1 (sin conversión de divisa en v1)
    profit = inc - exp - ai_cost
    p = db.get(Project, project_id)
    return {
        "project_id": project_id, "project": p.name if p else None, "income": round(inc, 2), "expenses": round(exp, 2), "ai_cost": round(ai_cost, 4),
        "estimates": round(est, 2), "profit": round(profit, 2), "margin_pct": round(100 * profit / inc, 1) if inc else None,
        "budget": p.budget if p else 0.0, "currency": p.currency if p else "EUR", "has_official_income": inc > 0,
    }


def summary(db: Session) -> dict:
    inc = float(db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.kind == "income")) or 0)
    exp = float(db.scalar(select(func.coalesce(func.sum(FinanceEntry.amount), 0.0)).where(FinanceEntry.kind == "expense")) or 0)
    ai = float(db.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0))) or 0)
    projects = db.scalars(select(Project)).all()
    per = [project_profitability(db, p.id) for p in projects]
    per = [x for x in per if x["income"] or x["expenses"] or x["ai_cost"] or x["estimates"]]
    by_agent = db.execute(select(LLMCall.agent_id, func.sum(LLMCall.cost_usd), func.count()).group_by(LLMCall.agent_id)).all()
    names = {a.id: a.name for a in db.scalars(select(Agent))}
    return {
        "income": round(inc, 2), "expenses": round(exp, 2), "ai_cost": round(ai, 4), "profit": round(inc - exp - ai, 2),
        "margin_pct": round(100 * (inc - exp - ai) / inc, 1) if inc else None, "projects": per,
        "ai_by_agent": [{"agent": names.get(a, "—"), "cost": round(float(c or 0), 4), "calls": n} for a, c, n in by_agent],
    }
