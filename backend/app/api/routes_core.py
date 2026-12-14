from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from ..approvals import service as approvals
from ..core import ratelimit
from ..core.config import get_settings
from ..core.security import create_token, hash_password, verify_password
from ..database.base import utcnow
from ..database.models import (
    Agent, Approval, AuditLog, Department, Evidence, LLMCall, Message, Project, Task, TaskDependency, TaskEvent, ToolExecution, User,
)
from ..database.session import get_db
from ..projects import service as proj
from ..security.audit import audit
from ..tasks import service as ts
from ..tools.registry import TOOLS
from .common import client_ip, current_user, require, to_dict

router = APIRouter(prefix="/api")


# ───────────────────────── Auth y usuarios ─────────────────────────
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"login:{client_ip(request)}:{body.email.lower()}"
    if not ratelimit.hit(key, get_settings().login_max_attempts, 60):
        raise HTTPException(429, "Demasiados intentos. Espera un minuto")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        audit(db, "user", user.id if user else None, "auth.login_failed", "user", None, {"email": body.email}, "denied")
        db.commit()
        raise HTTPException(401, "Credenciales incorrectas")
    audit(db, "user", user.id, "auth.login", "user", user.id, {})
    db.commit()
    return {"access_token": create_token(user.id, user.role), "token_type": "bearer", "user": to_dict(user)}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return to_dict(user)


class UserIn(BaseModel):
    email: str
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    role: str = "viewer"
    department_id: str | None = None


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return [to_dict(u) for u in db.scalars(select(User).order_by(User.created_at))]


@router.post("/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), actor: User = Depends(require("admin"))):
    if body.role not in ("owner", "admin", "manager", "viewer"):
        raise HTTPException(400, "Rol inválido")
    if body.role in ("owner", "admin") and actor.role != "owner":
        raise HTTPException(403, "Solo el propietario puede crear administradores")
    if body.role == "owner":
        raise HTTPException(400, "Solo puede existir un propietario")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "El email ya existe")
    u = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password), role=body.role, department_id=body.department_id)
    db.add(u)
    db.flush()
    audit(db, "user", actor.id, "user.created", "user", u.id, {"role": u.role, "email": u.email})
    db.commit()
    return to_dict(u)


class UserPatch(BaseModel):
    role: str | None = None
    active: bool | None = None
    department_id: str | None = None


@router.patch("/users/{uid}")
def patch_user(uid: str, body: UserPatch, db: Session = Depends(get_db), actor: User = Depends(require("admin"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    if u.role == "owner" and actor.id != u.id:
        raise HTTPException(403, "No se puede modificar al propietario")
    if body.role is not None and body.role != u.role:
        if actor.role != "owner":
            raise HTTPException(403, "Solo el propietario cambia permisos administrativos (acción de nivel 3)")
        if body.role not in ("admin", "manager", "viewer"):
            raise HTTPException(400, "Rol inválido")
        audit(db, "user", actor.id, "user.role_changed", "user", u.id, {"from": u.role, "to": body.role})
        u.role = body.role
    if body.active is not None:
        u.active = body.active
        audit(db, "user", actor.id, "user.active_changed", "user", u.id, {"active": body.active})
    if body.department_id is not None:
        u.department_id = body.department_id or None
    db.commit()
    return to_dict(u)


# ───────────────────────── Organización y agentes ─────────────────────────
def _agent_stats(db: Session, agent: Agent) -> dict:
    done = db.scalar(select(func.count()).select_from(Task).where(Task.assignee_agent_id == agent.id, Task.status == "completed")) or 0
    rejected = db.scalar(select(func.count()).select_from(Task).where(Task.assignee_agent_id == agent.id, Task.status == "rejected")) or 0
    active = db.scalar(select(func.count()).select_from(Task).where(Task.assignee_agent_id == agent.id, Task.status.in_(("assigned", "in_execution", "in_review", "requires_approval", "pending")))) or 0
    cost, calls, lat, errs = db.execute(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0), func.count(), func.coalesce(func.avg(LLMCall.latency_ms), 0.0),
                                                 func.coalesce(func.sum(case((LLMCall.status == "error", 1), else_=0)), 0)).where(LLMCall.agent_id == agent.id)).one()
    tokens = db.scalar(select(func.coalesce(func.sum(LLMCall.tokens_in + LLMCall.tokens_out), 0)).where(LLMCall.agent_id == agent.id)) or 0
    cur = db.get(Task, agent.current_task_id) if agent.current_task_id else None
    return {"tasks_completed": done, "tasks_rejected": rejected, "tasks_open": active, "first_pass_rate": round(100 * done / (done + rejected), 0) if (done + rejected) else None,
            "cost_usd": round(float(cost), 4), "llm_calls": calls, "avg_latency_ms": int(lat), "llm_errors": int(errs), "tokens": int(tokens),
            "current_task": {"id": cur.id, "title": cur.title, "status": cur.status} if cur else None}



def _agent_view(db: Session, a: Agent, detail: bool = False) -> dict:
    d = to_dict(a, exclude=() if detail else ("system_prompt",), department_key=a.department.key, department_name=a.department.name, department_color=a.department.color,
                model=(a.model_profile.name if a.model_profile else None), model_locality=(a.model_profile.locality if a.model_profile else None), **_agent_stats(db, a))
    return d


@router.get("/departments")
def departments(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [to_dict(d) for d in db.scalars(select(Department).order_by(Department.sort))]


@router.get("/agents")
def agents(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [_agent_view(db, a) for a in db.scalars(select(Agent).join(Department).order_by(Department.sort, Agent.name))]


@router.get("/agents/{aid}")
def agent_detail(aid: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    a = db.get(Agent, aid)
    if not a:
        raise HTTPException(404, "Agente no encontrado")
    tasks = db.scalars(select(Task).where(Task.assignee_agent_id == a.id).order_by(Task.updated_at.desc()).limit(15)).all()
    calls = db.scalars(select(LLMCall).where(LLMCall.agent_id == a.id).order_by(LLMCall.ts.desc()).limit(15)).all()
    execs = db.scalars(select(ToolExecution).where(ToolExecution.agent_id == a.id).order_by(ToolExecution.ts.desc()).limit(15)).all()
    acts = db.scalars(select(AuditLog).where(AuditLog.actor_id == a.id).order_by(AuditLog.seq.desc()).limit(20)).all()
    view = _agent_view(db, a, True)
    view["tool_catalog"] = [{"key": k, "name": TOOLS[k].name, "action": TOOLS[k].action} for k in (a.tools or []) if k in TOOLS]
    view["parent_name"] = db.get(Agent, a.parent_id).name if a.parent_id else None
    return {**view, "recent_tasks": [to_dict(t, exclude=("checkpoint", "result", "validation", "context")) for t in tasks], "recent_llm_calls": [to_dict(c) for c in calls],
            "recent_tool_executions": [to_dict(e) for e in execs], "activity": [to_dict(x, exclude=("prev_hash", "hash")) for x in acts]}


class AgentPatch(BaseModel):
    model_profile_id: str | None = None
    fallback_profile_ids: list[str] | None = None
    tools: list[str] | None = None
    actions: list[str] | None = None
    limits: dict | None = None
    system_prompt: str | None = None
    enabled: bool | None = None


@router.patch("/agents/{aid}")
def patch_agent(aid: str, body: AgentPatch, db: Session = Depends(get_db), actor: User = Depends(require("admin"))):
    from ..security.policy import ACTIONS

    a = db.get(Agent, aid)
    if not a:
        raise HTTPException(404, "Agente no encontrado")
    changes: dict = {}
    if body.model_profile_id is not None:
        a.model_profile_id = body.model_profile_id or None
        changes["model_profile_id"] = body.model_profile_id
    if body.fallback_profile_ids is not None:
        a.fallback_profile_ids = body.fallback_profile_ids
        changes["fallback"] = body.fallback_profile_ids
    if body.tools is not None:
        bad = [t for t in body.tools if t not in TOOLS]
        if bad:
            raise HTTPException(400, f"Herramientas inexistentes: {bad}")
        a.tools = body.tools
        changes["tools"] = body.tools
    if body.actions is not None:
        if actor.role != "owner":
            raise HTTPException(403, "Solo el propietario puede cambiar permisos de agentes (acción de nivel 3)")
        bad = [x for x in body.actions if x not in ACTIONS]
        if bad:
            raise HTTPException(400, f"Acciones inexistentes: {bad}")
        a.actions = body.actions
        changes["actions"] = body.actions
    if body.limits is not None:
        a.limits = {**(a.limits or {}), **body.limits}
        changes["limits"] = body.limits
    if body.system_prompt is not None:
        a.system_prompt = body.system_prompt
        changes["system_prompt"] = "(modificado)"
    if body.enabled is not None:
        a.enabled = body.enabled
        if not body.enabled:
            a.status = "offline"
        elif a.status == "offline":
            a.status = "idle"
        changes["enabled"] = body.enabled
    audit(db, "user", actor.id, "agent.updated", "agent", a.id, changes)
    db.commit()
    return _agent_view(db, a, True)


@router.get("/org/chart")
def org_chart(db: Session = Depends(get_db), _: User = Depends(current_user)):
    ags = db.scalars(select(Agent)).all()
    nodes = {a.id: {**_agent_view(db, a), "children": []} for a in ags}
    roots = []
    for a in ags:
        (nodes[a.parent_id]["children"] if a.parent_id in nodes else roots).append(nodes[a.id])
    return {"roots": roots}


# ───────────────────────── Proyectos ─────────────────────────
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    objectives: list[str] = []
    owner_agent_key: str | None = "pm"
    priority: str = "medium"
    target_days: int | None = None
    budget: float = 0.0
    client_id: str | None = None


def _project_view(db: Session, p: Project, detail: bool = False) -> dict:
    owner = db.get(Agent, p.owner_agent_id) if p.owner_agent_id else None
    client = None
    if p.client_id:
        from ..database.models import Client

        c = db.get(Client, p.client_id)
        client = c.name if c else None
    d = to_dict(p, owner_name=owner.name if owner else None, client_name=client, progress=proj.progress(db, p.id), spent=proj.spent(db, p.id))
    return d


@router.get("/projects")
def list_projects(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = select(Project).order_by(Project.created_at.desc())
    if status:
        q = q.where(Project.status == status)
    return [_project_view(db, p) for p in db.scalars(q)]


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    owner = db.scalar(select(Agent).where(Agent.key == body.owner_agent_key)) if body.owner_agent_key else None
    p = proj.create_project(db, body.name, description=body.description, objectives=body.objectives, owner=owner, priority=body.priority, target_days=body.target_days,
                            budget=body.budget, client_id=body.client_id, created_by=f"user:{user.id}", actor_type="user", actor_id=user.id)
    db.commit()
    return _project_view(db, p)


@router.get("/projects/{pid}")
def project_detail(pid: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Proyecto no encontrado")
    tasks = db.scalars(select(Task).where(Task.project_id == pid).order_by(Task.created_at)).all()
    deps = db.execute(select(TaskDependency.task_id, TaskDependency.depends_on_id).where(TaskDependency.task_id.in_([t.id for t in tasks]))).all() if tasks else []
    from ..database.models import Document

    docs_ = db.scalars(select(Document).where(Document.project_id == pid, Document.deleted.is_(False)).order_by(Document.created_at)).all()
    return {**_project_view(db, p, True), "tasks": [_task_view(db, t) for t in tasks], "dependencies": [{"task_id": a, "depends_on": b} for a, b in deps],
            "documents": [to_dict(d) for d in docs_], "risks": p.risks}


class ProjectPatch(BaseModel):
    status: str | None = None
    priority: str | None = None
    budget: float | None = None
    risks: list[dict] | None = None


@router.patch("/projects/{pid}")
def patch_project(pid: str, body: ProjectPatch, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Proyecto no encontrado")
    if body.status:
        if body.status not in ("planning", "active", "on_hold", "completed", "cancelled"):
            raise HTTPException(400, "Estado inválido")
        if body.status == "completed":
            raise HTTPException(400, "Un proyecto se completa automáticamente cuando todas sus tareas están validadas")
        p.status = body.status
        if body.status == "cancelled":
            for t in db.scalars(select(Task).where(Task.project_id == pid, Task.status.notin_(("completed", "cancelled")))):
                try:
                    ts.transition(db, t, "cancelled", "user", user.id, "Proyecto cancelado")
                except ts.TaskError:
                    pass
    for f in ("priority", "budget", "risks"):
        if getattr(body, f) is not None:
            setattr(p, f, getattr(body, f))
    audit(db, "user", user.id, "project.updated", "project", p.id, body.model_dump(exclude_none=True))
    db.commit()
    return _project_view(db, p)


# ───────────────────────── Tareas ─────────────────────────
def _task_view(db: Session, t: Task) -> dict:
    a = db.get(Agent, t.assignee_agent_id) if t.assignee_agent_id else None
    deps = db.scalars(select(TaskDependency.depends_on_id).where(TaskDependency.task_id == t.id)).all()
    proj_ = db.get(Project, t.project_id)
    return to_dict(t, exclude=("checkpoint", "feedback"), assignee_name=a.name if a else None, assignee_key=a.key if a else None, assignee_avatar=a.avatar if a else None,
                   department_name=a.department.name if a else None, depends_on=list(deps), project_code=proj_.code if proj_ else None, project_name=proj_.name if proj_ else None,
                   validation_passed=(t.validation or {}).get("passed"))


class TaskIn(BaseModel):
    project_id: str
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    assignee_key: str
    requirements: list[str] = []
    deliverable_type: str | None = None
    priority: str = "medium"
    due_days: int | None = None
    depends_on: list[str] = []


@router.get("/tasks")
def list_tasks(project_id: str | None = None, status: str | None = None, assignee_key: str | None = None, q: str | None = None, limit: int = 300,
               db: Session = Depends(get_db), _: User = Depends(current_user)):
    qs = select(Task).order_by(Task.created_at.desc()).limit(min(limit, 1000))
    if project_id:
        qs = qs.where(Task.project_id == project_id)
    if status:
        qs = qs.where(Task.status.in_(status.split(",")))
    if assignee_key:
        qs = qs.join(Agent, Agent.id == Task.assignee_agent_id).where(Agent.key == assignee_key)
    if q:
        qs = qs.where(Task.title.ilike(f"%{q}%"))
    return [_task_view(db, t) for t in db.scalars(qs)]


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    p = db.get(Project, body.project_id)
    ag = db.scalar(select(Agent).where(Agent.key == body.assignee_key))
    if not p or not ag:
        raise HTTPException(404, "Proyecto o agente no encontrado")
    if ag.department.key == "quality":
        raise HTTPException(400, "Calidad es independiente: no se le asignan tareas de ejecución")
    try:
        t = ts.create_task(db, p, body.title, description=body.description, assignee=ag, depends_on=body.depends_on, requirements=body.requirements, deliverable_type=body.deliverable_type,
                           priority=body.priority, due_days=body.due_days, creator_type="user", creator_id=user.id)
    except ts.TaskError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return _task_view(db, t)


@router.get("/tasks/{tid}")
def task_detail(tid: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    t = db.get(Task, tid)
    if not t:
        raise HTTPException(404, "Tarea no encontrada")
    events = db.scalars(select(TaskEvent).where(TaskEvent.task_id == tid).order_by(TaskEvent.ts)).all()
    ev = db.scalars(select(Evidence).where(Evidence.task_id == tid).order_by(Evidence.ts)).all()
    aps = db.scalars(select(Approval).where(Approval.task_id == tid).order_by(Approval.created_at)).all()
    deps = [to_dict(d, exclude=("checkpoint", "result", "validation", "context", "feedback")) for d in ts.dependencies(db, tid)]
    dependents = db.scalars(select(Task).join(TaskDependency, TaskDependency.task_id == Task.id).where(TaskDependency.depends_on_id == tid)).all()
    msgs = db.scalars(select(Message).where(Message.task_id == tid).order_by(Message.created_at)).all()
    execs = db.scalars(select(ToolExecution).where(ToolExecution.task_id == tid).order_by(ToolExecution.ts)).all()
    calls = db.execute(select(func.count(), func.coalesce(func.sum(LLMCall.cost_usd), 0.0), func.coalesce(func.sum(LLMCall.tokens_in + LLMCall.tokens_out), 0)).where(LLMCall.task_id == tid)).one()
    return {**_task_view(db, t), "feedback": t.feedback, "events": [to_dict(e) for e in events], "evidence": [to_dict(e) for e in ev], "approvals": [to_dict(a) for a in aps],
            "dependencies": deps, "dependents": [{"id": d.id, "title": d.title, "status": d.status} for d in dependents], "messages": [to_dict(m) for m in msgs],
            "tool_executions": [to_dict(e) for e in execs], "llm": {"calls": calls[0], "cost_usd": round(float(calls[1]), 4), "tokens": int(calls[2])}}


class TaskAction(BaseModel):
    action: str  # retry|cancel|comment|reassign
    note: str = ""
    assignee_key: str | None = None


@router.post("/tasks/{tid}/actions")
def task_action(tid: str, body: TaskAction, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    t = db.get(Task, tid)
    if not t:
        raise HTTPException(404, "Tarea no encontrada")
    try:
        if body.action == "cancel":
            ts.transition(db, t, "cancelled", "user", user.id, body.note or "Cancelada por el propietario")
        elif body.action == "retry":
            if t.status not in ("blocked", "rejected"):
                raise HTTPException(409, "Solo se reintentan tareas bloqueadas o rechazadas")
            t.attempts, t.next_attempt_at, t.last_error, t.checkpoint = 0, None, None, {}
            ts.transition(db, t, "assigned", "user", user.id, body.note or "Reintento manual")
        elif body.action == "comment":
            t.feedback = [*(t.feedback or []), {"from": f"user:{user.name}", "text": body.note, "ts": utcnow().isoformat()}]
            ts.record_event(db, t, "comment", "user", user.id, {"text": body.note})
        elif body.action == "reassign":
            ag = db.scalar(select(Agent).where(Agent.key == body.assignee_key))
            if not ag or ag.department.key == "quality":
                raise HTTPException(400, "Agente inválido")
            if t.status in ("completed", "cancelled", "in_execution"):
                raise HTTPException(409, "No se puede reasignar en este estado")
            t.assignee_agent_id, t.department_id = ag.id, ag.department_id
            audit(db, "user", user.id, "task.reassigned", "task", t.id, {"to": ag.key})
        else:
            raise HTTPException(400, "Acción desconocida")
    except ts.TaskError as e:
        raise HTTPException(409, str(e))
    db.commit()
    return _task_view(db, t)


# ───────────────────────── Aprobaciones ─────────────────────────
def _approval_view(db: Session, a: Approval) -> dict:
    ag = db.get(Agent, a.requested_by_id) if a.requested_by_type == "agent" and a.requested_by_id else None
    t = db.get(Task, a.task_id) if a.task_id else None
    p = db.get(Project, a.project_id) if a.project_id else None
    return to_dict(a, requester_name=ag.name if ag else None, requester_role=ag.role_title if ag else None, task_title=t.title if t else None, project_code=p.code if p else None,
                   project_name=p.name if p else None, expired=(a.status == "pending" and a.expires_at <= utcnow()))


@router.get("/approvals")
def list_approvals(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = select(Approval).order_by(Approval.created_at.desc()).limit(200)
    if status:
        q = q.where(Approval.status.in_(status.split(",")))
    return [_approval_view(db, a) for a in db.scalars(q)]


class ResolveIn(BaseModel):
    decision: str  # approve|reject|changes|revoke
    note: str | None = None


@router.post("/approvals/{aid}/resolve")
def resolve_approval(aid: str, body: ResolveIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    try:
        ap = approvals.resolve(db, user, aid, body.decision, body.note)
        db.commit()
    except approvals.ApprovalError as e:
        db.rollback()
        raise HTTPException(e.status, str(e))
    return _approval_view(db, ap)


# ───────────────────────── Comunicación ─────────────────────────
@router.get("/messages")
def list_messages(type: str | None = None, project_id: str | None = None, task_id: str | None = None, agent_key: str | None = None, to_user: bool | None = None,
                  limit: int = 100, db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = select(Message).order_by(Message.created_at.desc()).limit(min(limit, 500))
    if type:
        q = q.where(Message.type.in_(type.split(",")))
    if project_id:
        q = q.where(Message.project_id == project_id)
    if task_id:
        q = q.where(Message.task_id == task_id)
    if to_user:
        q = q.where(Message.recipient_user.is_(True))
    if agent_key:
        a = db.scalar(select(Agent).where(Agent.key == agent_key))
        if a:
            q = q.where(or_(Message.sender_id == a.id, Message.recipient_agent_id == a.id))
    names = {a.id: (a.name, a.avatar, a.key) for a in db.scalars(select(Agent))}
    out = []
    for m in db.scalars(q):
        s = names.get(m.sender_id or "", None) if m.sender_type == "agent" else None
        r = names.get(m.recipient_agent_id or "", None)
        out.append(to_dict(m, sender_name=s[0] if s else ("Sistema" if m.sender_type == "system" else "Propietario"), sender_avatar=s[1] if s else None,
                           recipient_name=r[0] if r else ("Propietario" if m.recipient_user else None)))
    return out


class MessageIn(BaseModel):
    to_agent_key: str | None = None
    subject: str = Field(min_length=1, max_length=300)
    content: str = ""
    type: str = "notification"
    project_id: str | None = None
    task_id: str | None = None
    priority: str = "medium"


@router.post("/messages", status_code=201)
def send_message(body: MessageIn, db: Session = Depends(get_db), user: User = Depends(require("manager"))):
    ag = db.scalar(select(Agent).where(Agent.key == body.to_agent_key)) if body.to_agent_key else None
    m = Message(project_id=body.project_id, task_id=body.task_id, sender_type="user", sender_id=user.id, recipient_agent_id=ag.id if ag else None, type=body.type, subject=body.subject,
                content=body.content, priority=body.priority)
    db.add(m)
    audit(db, "user", user.id, "message.sent", "message", m.id, {"to": body.to_agent_key})
    db.commit()
    return to_dict(m)


@router.post("/messages/{mid}/read")
def mark_read(mid: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    m = db.get(Message, mid)
    if m:
        m.status = "read"
        db.commit()
    return {"ok": True}
