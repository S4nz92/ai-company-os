"""Flujos empresariales: alta de cliente → preventa → (cliente acepta) → proyecto de entrega; y objetivos del propietario."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database.models import Agent, Client, Contact, Interaction, Opportunity, Project, Quote, Task, User
from ..projects import service as proj
from ..security.audit import audit
from ..tasks import service as ts


def _agent(db: Session, key: str) -> Agent:
    a = db.scalar(select(Agent).where(Agent.key == key))
    if not a:
        raise ValueError(f"Falta el agente {key}")
    return a


def start_client_onboarding(db: Session, user: User, *, company: str, contact_name: str, contact_email: str, need: str, industry: str = "", website: str = "",
                            scope_items: list[dict] | None = None, simulate_defect: bool = False) -> dict:
    pm, sales = _agent(db, "pm"), _agent(db, "sales_lead")
    client = Client(name=company, industry=industry, website=website, status="lead", notes=need)
    db.add(client)
    db.flush()
    db.add(Contact(client_id=client.id, name=contact_name, email=contact_email, role="Contacto principal"))
    opp = Opportunity(client_id=client.id, title=f"Proyecto para {company}", stage="lead", probability=10, owner_agent_id=sales.id)
    db.add(opp)
    db.add(Interaction(client_id=client.id, kind="note", summary=f"Alta del cliente. Necesidad: {need}", by_type="user", by_id=user.id))
    db.flush()
    ctx = {"client_id": client.id, "client_name": company, "industry": industry, "website": website, "need": need, "contact_name": contact_name, "contact_email": contact_email,
           "opportunity_id": opp.id, "scope_items": scope_items, "simulate_defect": simulate_defect, "workflow": "client_onboarding"}
    p = proj.create_project(db, f"Preventa — {company}", description=f"Investigación, análisis, presupuesto y propuesta para {company}.", objectives=["Entender el negocio del cliente", "Calcular costes y margen", "Enviar una propuesta aprobada"],
                            owner=pm, priority="high", target_days=10, kind="presale", client_id=client.id, workflow_key="client_onboarding", context=ctx, created_by=f"user:{user.id}",
                            risks=[{"title": "Información de cliente incompleta", "severity": "medium", "mitigation": "Validar en reunión inicial"}], actor_type="user", actor_id=user.id)
    opp.presale_project_id = p.id

    def mk(key, title, desc, agent, dtype, deps, ref):
        return ts.create_task(db, p, title, description=desc, assignee=_agent(db, agent), depends_on=deps, deliverable_type=dtype, priority="high", due_days=5, creator_type="user",
                              creator_id=user.id, step_key=ref, context={"workflow": "client_onboarding", "step": ref}, requirements=[need])
    t1 = mk(1, f"Investigar el negocio de {company}", "Perfil del negocio, mercado y competencia.", "research_lead", "research_report", [], "research")
    t2 = mk(2, f"Analizar las necesidades de {company}", "Necesidades, requisitos y riesgos a partir de la investigación.", "strategy_lead", "needs_analysis", [t1.id], "needs")
    t3 = mk(3, f"Calcular costes y margen del proyecto de {company}", "Desglose de costes por departamento y margen.", "finance_lead", "cost_estimate", [t2.id], "costs")
    t4 = mk(4, f"Elaborar la propuesta comercial para {company}", "Propuesta con alcance, entregables, calendario e inversión.", "sales_lead", "proposal", [t2.id, t3.id], "proposal")
    t5 = mk(5, f"Enviar la propuesta a {company}", "Envío de la propuesta al cliente (requiere aprobación humana).", "sales_lead", "proposal_sent", [t4.id], "send")
    audit(db, "user", user.id, "workflow.client_onboarding.started", "project", p.id, {"client": company})
    db.commit()
    return {"client_id": client.id, "opportunity_id": opp.id, "project_id": p.id, "tasks": [t.id for t in (t1, t2, t3, t4, t5)]}


def on_opportunity_won(db: Session, user: User, opp: Opportunity) -> dict:
    if opp.delivery_project_id:
        return {"project_id": opp.delivery_project_id, "already": True}
    pm = _agent(db, "pm")
    client = db.get(Client, opp.client_id)
    presale = db.get(Project, opp.presale_project_id) if opp.presale_project_id else None
    q = db.scalar(select(Quote).where(Quote.opportunity_id == opp.id).order_by(Quote.created_at.desc()))
    ctx = dict(presale.context) if presale else {}
    ctx.update({"plan_template": "delivery", "client_id": client.id, "client_name": client.name})
    p = proj.create_project(db, f"Entrega — {client.name}", description=f"Ejecución del proyecto aceptado por {client.name}.", objectives=["Entregar con calidad validada", "Cumplir presupuesto y plazos"], owner=pm,
                            priority="high", target_days=30, budget=q.cost_total if q else 0.0, kind="delivery", client_id=client.id, workflow_key="client_onboarding", context=ctx,
                            created_by=f"user:{user.id}", status="planning", actor_type="user", actor_id=user.id)
    opp.stage, opp.probability, opp.delivery_project_id = "won", 100, p.id
    client.status = "active"
    if q:
        q.status = "accepted"
    ts.create_task(db, p, f"Planificar el proyecto de entrega de {client.name}", description="Descomponer el proyecto en tareas, responsables y dependencias.", assignee=pm, kind="planning",
                   priority="high", creator_type="user", creator_id=user.id, context={"workflow": "client_onboarding", "step": "plan"}, acceptance_criteria=[{"type": "tasks_created", "min": 6}])
    audit(db, "user", user.id, "opportunity.won", "opportunity", opp.id, {"delivery_project_id": p.id})
    db.commit()
    return {"project_id": p.id}


def start_objective(db: Session, user: User, title: str, description: str) -> dict:
    ceo = _agent(db, "ceo")
    p = proj.create_project(db, f"Objetivo: {title}", description=description, objectives=[title], owner=_agent(db, "coo"), priority="high", kind="internal",
                            context={"objective": f"{title}. {description}", "plan_template": "objective", "workflow": "objective"}, created_by=f"user:{user.id}", actor_type="user", actor_id=user.id)
    t = ts.create_task(db, p, f"Interpretar el objetivo del propietario: {title}", description=description, assignee=ceo, priority="high", creator_type="user", creator_id=user.id,
                       acceptance_criteria=[{"type": "tool_executed", "tool": "delegate_task"}], context={"workflow": "objective"},
                       requirements=['Delega la planificación en el COO con delegate_task: assignee_key "coo", kind "planning", title "Elaborar el plan operativo: <objetivo>", '
                                     'acceptance_criteria [{"type": "tasks_created", "min": 3}]. El COO la desglosará en tareas por departamento con plan_project; no redactes tú el plan.'])
    audit(db, "user", user.id, "objective.created", "project", p.id, {"title": title})
    db.commit()
    return {"project_id": p.id, "task_id": t.id}
