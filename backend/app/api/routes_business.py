from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..database.models import (
    Agent, Client, Contact, Document, DocumentVersion, FinanceEntry, Incident, Interaction, MemoryItem, Opportunity, Outbound, Project, Quote, User,
)
from ..database.session import get_db
from ..documents import service as docs
from ..finance import service as fin
from ..memory import service as mem
from ..orchestration import workflows
from ..security.audit import audit
from .common import current_user, require, to_dict

router = APIRouter(prefix="/api")


# ───────────────────────── CRM ─────────────────────────
class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    industry: str = ""
    website: str = ""
    notes: str = ""


@router.get("/crm/clients")
def clients(db: Session = Depends(get_db), _: User = Depends(current_user)):
    out = []
    for c in db.scalars(select(Client).order_by(Client.created_at.desc())):
        opps = db.scalars(select(Opportunity).where(Opportunity.client_id == c.id)).all()
        out.append(to_dict(c, opportunities=len(opps), pipeline_value=sum(o.value for o in opps if o.stage not in ("lost",))))
    return out


@router.post("/crm/clients", status_code=201)
def create_client(body: ClientIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    c = Client(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, "user", user.id, "client.created", "client", c.id, {"name": c.name})
    db.commit()
    return to_dict(c)


@router.get("/crm/clients/{cid}")
def client_detail(cid: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    c = db.get(Client, cid)
    if not c:
        raise HTTPException(404, "Cliente no encontrado")
    return {**to_dict(c), "contacts": [to_dict(x) for x in db.scalars(select(Contact).where(Contact.client_id == cid))],
            "opportunities": [to_dict(x) for x in db.scalars(select(Opportunity).where(Opportunity.client_id == cid))],
            "interactions": [to_dict(x) for x in db.scalars(select(Interaction).where(Interaction.client_id == cid).order_by(Interaction.ts.desc()))],
            "quotes": [to_dict(x) for x in db.scalars(select(Quote).where(Quote.client_id == cid).order_by(Quote.created_at.desc()))],
            "projects": [to_dict(x, exclude=("context",)) for x in db.scalars(select(Project).where(Project.client_id == cid))],
            "incidents": [to_dict(x) for x in db.scalars(select(Incident).where(Incident.client_id == cid))]}


class ContactIn(BaseModel):
    client_id: str
    name: str
    email: str = ""
    phone: str = ""
    role: str = ""


@router.post("/crm/contacts", status_code=201)
def add_contact(body: ContactIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    if not db.get(Client, body.client_id):
        raise HTTPException(404, "Cliente no encontrado")
    c = Contact(**body.model_dump())
    db.add(c)
    db.commit()
    return to_dict(c)


class InteractionIn(BaseModel):
    client_id: str
    kind: str = "note"
    summary: str = Field(min_length=1)


@router.post("/crm/interactions", status_code=201)
def add_interaction(body: InteractionIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    if not db.get(Client, body.client_id):
        raise HTTPException(404, "Cliente no encontrado")
    i = Interaction(client_id=body.client_id, kind=body.kind, summary=body.summary, by_type="user", by_id=user.id)
    db.add(i)
    db.commit()
    return to_dict(i)


@router.get("/crm/opportunities")
def opportunities(db: Session = Depends(get_db), _: User = Depends(current_user)):
    names = {c.id: c.name for c in db.scalars(select(Client))}
    return [to_dict(o, client_name=names.get(o.client_id)) for o in db.scalars(select(Opportunity).order_by(Opportunity.updated_at.desc()))]


class OppPatch(BaseModel):
    stage: str | None = None
    value: float | None = None


@router.patch("/crm/opportunities/{oid}")
def patch_opportunity(oid: str, body: OppPatch, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    o = db.get(Opportunity, oid)
    if not o:
        raise HTTPException(404, "Oportunidad no encontrada")
    result: dict = {}
    if body.value is not None:
        o.value = body.value
    if body.stage:
        if body.stage not in ("lead", "qualified", "proposal", "negotiation", "won", "lost"):
            raise HTTPException(400, "Etapa inválida")
        if body.stage == "won":
            result = workflows.on_opportunity_won(db, user, o)
        else:
            o.stage = body.stage
            audit(db, "user", user.id, "opportunity.stage", "opportunity", o.id, {"stage": body.stage})
    db.commit()
    return {**to_dict(o), "workflow": result}


@router.get("/crm/quotes")
def quotes(db: Session = Depends(get_db), _: User = Depends(current_user)):
    names = {c.id: c.name for c in db.scalars(select(Client))}
    return [to_dict(q, client_name=names.get(q.client_id)) for q in db.scalars(select(Quote).order_by(Quote.created_at.desc()))]


class IncidentIn(BaseModel):
    client_id: str | None = None
    project_id: str | None = None
    title: str
    description: str = ""
    severity: str = "medium"


@router.get("/crm/incidents")
def incidents(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [to_dict(i) for i in db.scalars(select(Incident).order_by(Incident.created_at.desc()))]


@router.post("/crm/incidents", status_code=201)
def create_incident(body: IncidentIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    i = Incident(**body.model_dump())
    db.add(i)
    audit(db, "user", user.id, "incident.created", "incident", i.id, {"title": i.title})
    db.commit()
    return to_dict(i)


@router.get("/outbox")
def outbox(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [to_dict(o) for o in db.scalars(select(Outbound).order_by(Outbound.created_at.desc()).limit(100))]


# ───────────────────────── Finanzas ─────────────────────────
class EntryIn(BaseModel):
    kind: str
    amount: float = Field(gt=0)
    category: str = "general"
    description: str = ""
    project_id: str | None = None
    client_id: str | None = None
    currency: str = "EUR"


@router.get("/finance/summary")
def finance_summary(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return fin.summary(db)


@router.get("/finance/entries")
def finance_entries(kind: str | None = None, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    q = select(FinanceEntry).order_by(FinanceEntry.created_at.desc()).limit(300)
    if kind:
        q = q.where(FinanceEntry.kind == kind)
    return [to_dict(e) for e in db.scalars(q)]


@router.post("/finance/entries", status_code=201)
def add_entry(body: EntryIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if body.kind not in ("income", "expense"):
        raise HTTPException(400, "Solo se registran ingresos o gastos oficiales (las estimaciones las crean los agentes)")
    e = FinanceEntry(**body.model_dump(), source="manual", created_by=f"user:{user.email}")
    db.add(e)
    db.flush()
    audit(db, "user", user.id, "finance.entry", "finance_entry", e.id, {"kind": e.kind, "amount": e.amount, "project_id": e.project_id})
    db.commit()
    return to_dict(e)


@router.get("/finance/projects/{pid}")
def finance_project(pid: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return fin.project_profitability(db, pid)


# ───────────────────────── Documentos ─────────────────────────
@router.get("/documents")
def list_documents(q: str | None = None, project_id: str | None = None, doc_type: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for d in docs.search(db, q, project_id=project_id, doc_type=doc_type, limit=200):
        if docs.can_read(db, d, user):
            out.append(to_dict(d))
    return out


@router.get("/documents/{did}")
def get_document(did: str, version: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, did)
    if not d or not docs.can_read(db, d, user):
        raise HTTPException(404, "Documento no encontrado")
    vs = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == did).order_by(DocumentVersion.version.desc())).all()
    try:
        content = docs.get_content(db, d, version)
    except docs.DocumentError as e:
        raise HTTPException(e.status, str(e))
    return {**to_dict(d), "content": content, "shown_version": version or d.current_version,
            "versions": [to_dict(v, exclude=("content",)) for v in vs]}


class DocIn(BaseModel):
    title: str
    content: str
    doc_type: str = "document"
    classification: str = "internal"
    project_id: str | None = None
    tags: list[str] = []


@router.post("/documents", status_code=201)
def create_document(body: DocIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    try:
        d, _ = docs.create(db, body.title, body.content, doc_type=body.doc_type, classification=body.classification, tags=body.tags, project_id=body.project_id,
                           department_id=user.department_id, author_type="user", author_id=user.id)
    except docs.DocumentError as e:
        raise HTTPException(e.status, str(e))
    db.commit()
    return to_dict(d)


class VersionIn(BaseModel):
    content: str
    change_note: str = ""


@router.post("/documents/{did}/versions", status_code=201)
def new_version(did: str, body: VersionIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    d = db.get(Document, did)
    if not d or not docs.can_read(db, d, user):
        raise HTTPException(404, "Documento no encontrado")
    docs.add_version(db, d, body.content, author_type="user", author_id=user.id, change_note=body.change_note)
    db.commit()
    return to_dict(d)


@router.delete("/documents/{did}")
def delete_document(did: str, db: Session = Depends(get_db), user: User = Depends(require("owner"))):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404, "Documento no encontrado")
    docs.soft_delete(db, d, "user", user.id)
    db.commit()
    return {"deleted": did}


# ───────────────────────── Memoria ─────────────────────────
@router.get("/memory")
def memory_list(q: str | None = None, tier: str | None = None, status: str = "active", limit: int = 50, db: Session = Depends(get_db), _: User = Depends(current_user)):
    if q:
        return mem.search(db, q, tier=tier, limit=limit, max_class="confidential")
    qs = select(MemoryItem).where(MemoryItem.status == status).order_by(MemoryItem.updated_at.desc()).limit(limit)
    if tier:
        qs = qs.where(MemoryItem.tier == tier)
    now = utcnow()
    return [to_dict(m, stale=bool(m.review_after and m.review_after < now), snippet=m.content[:300]) for m in db.scalars(qs)]


@router.get("/memory/stats")
def memory_stats(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.execute(select(MemoryItem.tier, func.count()).where(MemoryItem.status == "active").group_by(MemoryItem.tier)).all()
    return {"by_tier": {t: c for t, c in rows}, "stale": len(mem.stale_items(db))}


class MemIn(BaseModel):
    tier: str
    title: str
    content: str
    scope: str = "company"
    locked: bool = False


@router.post("/memory", status_code=201)
def memory_add(body: MemIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    try:
        item, created = mem.add_item(db, body.tier, body.title, body.content, scope=body.scope, source_type="user", author_id=user.id, locked=body.locked, actor_type="user")
    except mem.MemoryError_ as e:
        raise HTTPException(400, str(e))
    db.commit()
    return {**to_dict(item), "created": created}


class SupersedeIn(BaseModel):
    content: str
    title: str | None = None


@router.post("/memory/{mid}/supersede")
def memory_supersede(mid: str, body: SupersedeIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    try:
        item = mem.supersede(db, mid, body.content, new_title=body.title, actor_type="user", actor_id=user.id)
    except mem.MemoryError_ as e:
        raise HTTPException(404, str(e))
    db.commit()
    return to_dict(item)


@router.post("/memory/{mid}/review")
def memory_review(mid: str, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    m = db.get(MemoryItem, mid)
    if not m:
        raise HTTPException(404, "No encontrado")
    mem.mark_reviewed(db, m, user.id)
    db.commit()
    return to_dict(m)
