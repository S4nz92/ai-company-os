"""Orquestación: dependencias, completitud con evidencia, independencia de QA, delegación, concurrencia, recuperación, reintentos."""
import datetime as dt
import threading

import pytest
from sqlalchemy import select

from app.database.base import utcnow
from app.database.models import Alert, Document, LLMCall, Message, ResourceLock, Task
from app.documents import service as docs
from app.orchestration import queue as q
from app.projects import service as proj
from app.quality.service import pick_reviewer, review_task
from app.tasks import service as ts

from .helpers import agent, call, make_task


def test_task_assignment_and_dependency_promotion(db):
    p = proj.create_project(db, "P")
    a = ts.create_task(db, p, "A", assignee=agent(db, "research_lead"), deliverable_type="research_report")
    b = ts.create_task(db, p, "B", assignee=agent(db, "strategy_lead"), depends_on=[a.id], deliverable_type="needs_analysis")
    db.commit()
    assert ts.promote_ready(db) == 1
    db.commit()
    assert (a.status, b.status) == ("assigned", "pending")


def test_task_cannot_complete_without_validation_and_evidence(db):
    t = make_task(db, "research_lead")
    ts.transition(db, t, "assigned")
    ts.transition(db, t, "in_execution")
    ts.transition(db, t, "in_review")
    with pytest.raises(ts.TaskError):
        ts.transition(db, t, "completed")  # el agente "dice" que terminó, pero no hay validación
    t.validation = {"passed": True}
    with pytest.raises(ts.TaskError):
        ts.transition(db, t, "completed")  # validación sin evidencias
    ts.add_evidence(db, t.id, "validation", "ok")
    ts.transition(db, t, "completed")
    assert t.status == "completed"
    with pytest.raises(ts.TaskError):
        ts.transition(db, t, "assigned")  # estado final


def test_invalid_transition_rejected(db):
    t = make_task(db, "research_lead")
    with pytest.raises(ts.TaskError):
        ts.transition(db, t, "in_review")


def test_qa_never_reviews_own_work_and_is_independent(db):
    t = make_task(db, "dev_lead")
    rv = pick_reviewer(db, t)
    assert rv.key == "qa_lead" and rv.department.key == "quality" and rv.id != t.assignee_agent_id
    qa = agent(db, "qa_lead")
    t2 = make_task(db, "dev_lead")
    t2.assignee_agent_id = qa.id  # situación artificial: asignada al propio revisor
    db.commit()
    assert pick_reviewer(db, t2) is None
    with pytest.raises(ts.TaskError):
        review_task(db, t2, qa)


def test_quality_department_cannot_be_assigned_execution_via_api(client):
    p = client.post("/api/projects", json={"name": "P"}).json()
    r = client.post("/api/tasks", json={"project_id": p["id"], "title": "x", "assignee_key": "qa_lead"})
    assert r.status_code == 400


def test_acceptance_criteria_cannot_be_weakened(db):
    p = proj.create_project(db, "P")
    t = ts.create_task(db, p, "T", assignee=agent(db, "strategy_lead"), deliverable_type="proposal", acceptance_criteria=[])
    types = {c["type"] for c in t.acceptance_criteria}
    assert {"document_exists", "sections", "min_words", "no_placeholders"} <= types


def test_delegation_rules(db):
    t = make_task(db, "coo")
    ok = call(db, "coo", "delegate_task", {"title": "Investigar X", "assignee_key": "research_lead", "deliverable_type": "research_report"}, t)
    assert ok.status == "ok"
    child = db.get(Task, ok.output["task_id"])
    assert child.delegated_by_agent_id == agent(db, "coo").id and child.parent_task_id == t.id
    # un responsable de departamento no puede delegar (no está autorizado)
    assert call(db, "research_lead", "delegate_task", {"title": "x", "assignee_key": "dev_lead"}, make_task(db, "research_lead")).status == "denied"
    # el CEO solo puede delegar en el COO
    t_ceo = make_task(db, "ceo")
    assert call(db, "ceo", "delegate_task", {"title": "x", "assignee_key": "dev_lead"}, t_ceo).status == "error"
    assert call(db, "ceo", "delegate_task", {"title": "x", "assignee_key": "coo"}, t_ceo).status == "ok"
    # nadie delega en Calidad (independencia) ni en sí mismo
    assert call(db, "coo", "delegate_task", {"title": "x", "assignee_key": "qa_lead"}, t).status == "error"
    assert call(db, "coo", "delegate_task", {"title": "x", "assignee_key": "coo"}, t).status == "error"


def test_delegator_keeps_responsibility_review_waits_for_children(db):
    t = make_task(db, "coo")
    out = call(db, "coo", "delegate_task", {"title": "Sub", "assignee_key": "research_lead"}, t)
    child = db.get(Task, out.output["task_id"])
    ts.transition(db, t, "assigned")
    ts.transition(db, t, "in_execution")
    ts.transition(db, t, "in_review")
    db.commit()
    assert q.claim_review(db, "w1") is None  # subtarea abierta → no se revisa
    for st in ("assigned", "in_execution", "in_review"):
        ts.transition(db, child, st)
    child.validation = {"passed": True}
    ts.add_evidence(db, child.id, "validation", "ok")
    ts.transition(db, child, "completed")
    db.commit()
    got = q.claim_review(db, "w1")
    assert got is not None and got.id in (t.id, child.id)


def test_plan_project_validates_cycles_and_refs(db):
    t = make_task(db, "pm")
    bad_ref = call(db, "pm", "plan_project", {"tasks": [{"ref": "a", "title": "A", "assignee_key": "dev_lead", "depends_on": ["zzz"]}]}, t)
    assert bad_ref.status == "error"
    cyc = call(db, "pm", "plan_project", {"tasks": [{"ref": "a", "title": "A", "assignee_key": "dev_lead", "depends_on": ["b"]}, {"ref": "b", "title": "B", "assignee_key": "dev_lead", "depends_on": ["a"]}]}, t)
    assert cyc.status == "error" and "circular" in cyc.error
    assert db.scalar(select(Task.id).where(Task.title == "A")) is None
    ok = call(db, "pm", "plan_project", {"tasks": [{"ref": "a", "title": "A", "assignee_key": "dev_lead"}, {"ref": "b", "title": "B", "assignee_key": "design_lead", "depends_on": ["a"]}]}, t)
    assert ok.status == "ok" and ok.output["created"] == 2


def test_structured_messages_between_agents(db):
    t = make_task(db, "pm")
    out = call(db, "pm", "send_message", {"to_agent": "dev_lead", "type": "info_request", "subject": "¿Estimación?", "content": "Necesito horas", "priority": "high"}, t)
    assert out.status == "ok"
    m = db.get(Message, out.output["message_id"])
    assert m.sender_id == agent(db, "pm").id and m.recipient_agent_id == agent(db, "dev_lead").id and m.type == "info_request" and m.task_id == t.id and m.project_id == t.project_id


def test_tool_input_schema_validation_and_rate_limit(db):
    t = make_task(db, "research_lead")
    assert call(db, "research_lead", "memory_search", {"query": 5}, t).status == "error"
    assert call(db, "research_lead", "memory_search", {}, t).status == "error"
    assert call(db, "research_lead", "memory_search", {"query": "x", "inyectado": 1}, t).status == "error"
    for _ in range(30):
        call(db, "research_lead", "memory_search", {"query": "x"}, t)
    assert call(db, "research_lead", "memory_search", {"query": "x"}, t).status == "denied"


def test_claim_is_atomic_no_duplicate_execution(env):
    from app.database.session import SessionLocal

    db = SessionLocal()
    t = make_task(db, "dev_lead")
    ts.transition(db, t, "assigned")
    db.commit()
    results, barrier = [], threading.Barrier(6)

    def go(i):
        s = SessionLocal()
        barrier.wait()
        got = q.claim_next(s, f"w{i}")
        results.append(got.id if got else None)
        s.close()

    th = [threading.Thread(target=go, args=(i,)) for i in range(6)]
    [x.start() for x in th]
    [x.join() for x in th]
    assert results.count(t.id) == 1 and results.count(None) == 5
    db.refresh(t)
    assert t.attempts == 1 and t.status == "in_execution"
    db.close()


def test_one_task_per_agent_at_a_time(db):
    p = proj.create_project(db, "P")
    a = ts.create_task(db, p, "A", assignee=agent(db, "dev_lead"))
    b = ts.create_task(db, p, "B", assignee=agent(db, "dev_lead"))
    for t in (a, b):
        ts.transition(db, t, "assigned")
    db.commit()
    first = q.claim_next(db, "w1")
    assert first and q.claim_next(db, "w2") is None  # el mismo agente no ejecuta dos tareas a la vez


def test_resource_lock_prevents_concurrent_modification(db, env):
    from app.database.session import SessionLocal

    d, _ = docs.create(db, "Doc", "v1", author_type="user")
    db.commit()
    other = SessionLocal()
    with docs.resource_lock(db, f"document:{d.id}", "agente-1"):
        with pytest.raises(docs.ResourceBusy):
            with docs.resource_lock(other, f"document:{d.id}", "agente-2", wait_s=0.3):
                pass
    with docs.resource_lock(other, f"document:{d.id}", "agente-2", wait_s=0.3):
        pass
    other.close()


def test_document_versioning_and_dedup(db):
    d1, created = docs.create(db, "Informe", "contenido A", project_id=None, author_type="user")
    d2, created2 = docs.create(db, "Informe", "contenido A", project_id=None, author_type="user")
    assert d1.id == d2.id and d2.current_version == 1  # idéntico: sin versión duplicada
    docs.create(db, "Informe", "contenido B", project_id=None, author_type="user")
    db.refresh(d1)
    assert d1.current_version == 2 and docs.get_content(db, d1, 1) == "contenido A" and docs.get_content(db, d1) == "contenido B"


def test_stale_task_is_recovered_and_resumes_from_checkpoint(db):
    t = make_task(db, "dev_lead", title="Entregable", deliverable_type="design_brief")
    ts.transition(db, t, "assigned")
    got = q.claim_next(db, "worker-muerto")
    got.heartbeat_at = utcnow() - dt.timedelta(seconds=600)
    got.checkpoint = {"results": [{"tool": "memory_search", "status": "ok", "output": {}}], "transcript": [], "step": 1}
    db.commit()
    assert q.recover_stale(db) == 1
    db.refresh(t)
    assert t.status == "assigned" and t.checkpoint["step"] == 1 and t.locked_by is None
    assert db.scalar(select(ResourceLock.resource_key).where(ResourceLock.resource_key.like("agent:%"))) is None
    # un nuevo worker continúa y termina sin repetir el paso 0
    from app.orchestration.worker import Worker

    w = Worker()
    assert w.run_until_idle(30)
    db.expire_all()
    assert db.get(Task, t.id).status == "completed"
    w.pool.shutdown(wait=True)


def test_retry_with_exponential_backoff_then_block(db, monkeypatch):
    from app.gateway import gateway

    def boom(*a, **k):
        raise RuntimeError("fallo simulado del modelo")

    monkeypatch.setattr("app.agents.runtime.gateway.chat", boom)
    t = make_task(db, "dev_lead")
    t.max_attempts = 2
    ts.transition(db, t, "assigned")
    db.commit()
    from app.orchestration.worker import execute_task

    first = q.claim_next(db, "w")
    execute_task(first.id, "w")
    db.expire_all()
    t = db.get(Task, t.id)
    assert t.status == "assigned" and t.attempts == 1 and t.next_attempt_at > utcnow() - dt.timedelta(seconds=1)
    assert "fallo simulado" in t.last_error
    t.next_attempt_at = None
    db.commit()
    execute_task(q.claim_next(db, "w").id, "w")
    db.expire_all()
    t = db.get(Task, t.id)
    assert t.status == "blocked" and db.scalar(select(Alert).where(Alert.kind == "task_blocked")) is not None
    assert agent(db, "dev_lead").status in ("blocked", "idle") and agent(db, "dev_lead").current_task_id is None


def test_backoff_delays_claim(db):
    t = make_task(db, "dev_lead")
    ts.transition(db, t, "assigned")
    t.next_attempt_at = utcnow() + dt.timedelta(minutes=5)
    db.commit()
    assert q.claim_next(db, "w") is None


def test_budget_limit_blocks_task(db, client):
    assert client.put("/api/settings/budget", json={"monthly_budget_usd": 0}).status_code == 200
    from app.orchestration.worker import Worker

    t = make_task(db, "dev_lead", deliverable_type="design_brief")
    ts.transition(db, t, "assigned")
    db.commit()
    w = Worker()
    w.run_until_idle(20)
    db.expire_all()
    assert db.get(Task, t.id).status == "blocked" and "Presupuesto" in db.get(Task, t.id).last_error
    w.pool.shutdown(wait=True)


def test_failure_in_one_agent_does_not_stop_the_others(db, monkeypatch):
    from app.agents import runtime
    from app.gateway import gateway as gw
    from app.orchestration.worker import Worker

    real = gw.chat

    def selective(db_, agent_, *a, **k):
        if agent_.key == "dev_lead":
            raise RuntimeError("dev caído")
        return real(db_, agent_, *a, **k)

    monkeypatch.setattr(runtime.gateway, "chat", selective)
    p = proj.create_project(db, "P")
    bad = ts.create_task(db, p, "Roto", assignee=agent(db, "dev_lead"), deliverable_type="code", max_attempts=1)
    good = ts.create_task(db, p, "Sano", assignee=agent(db, "design_lead"), deliverable_type="design_brief")
    db.commit()
    w = Worker()
    assert w.run_until_idle(40)
    db.expire_all()
    assert db.get(Task, bad.id).status == "blocked" and db.get(Task, good.id).status == "completed"
    w.pool.shutdown(wait=True)


def test_objective_flow_ceo_delegates_coo_plans(client, worker, db):
    r = client.post("/api/objectives", json={"title": "Lanzar línea de catering", "description": "Abrir una línea de negocio de catering para empresas"})
    assert r.status_code == 201
    assert worker.run_until_idle(90)
    pid = r.json()["project_id"]
    tasks = client.get("/api/tasks", params={"project_id": pid}).json()
    by_status = {t["title"]: t["status"] for t in tasks}
    assert all(s == "completed" for s in by_status.values()), by_status
    titles = " ".join(by_status)
    assert "Interpretar el objetivo" in titles and "Investigación de contexto" in titles and "Informe de entrega" in titles
    ceo_task = next(t for t in tasks if "Interpretar" in t["title"])
    detail = client.get(f"/api/tasks/{ceo_task['id']}").json()
    assert any(e["tool_key"] == "delegate_task" for e in detail["tool_executions"])
    coo_task = next(t for t in tasks if t["assignee_key"] == "coo")
    assert coo_task["delegated_by_agent_id"] == agent(db, "ceo").id
