"""Cancelar una tarea en ejecución libera al agente y no la convierte en fallo."""
from sqlalchemy import select

from app.database.models import ResourceLock
from app.orchestration import queue as q
from app.orchestration.worker import execute_task
from app.tasks import service as ts

from .helpers import agent, make_task


def test_cancel_while_running_releases_agent(db):
    t = make_task(db, "research_lead")
    ts.transition(db, t, "assigned")
    db.commit()
    claimed = q.claim_next(db, "w1")
    assert claimed and claimed.id == t.id and claimed.status == "in_execution"
    ts.transition(db, claimed, "cancelled", "user", None, "cancelada")
    db.commit()
    execute_task(t.id, "w1")
    db.expire_all()
    assert db.get(type(t), t.id).status == "cancelled"
    assert agent(db, "research_lead").status == "idle"
    assert db.scalar(select(ResourceLock).where(ResourceLock.resource_key.like("agent:%"))) is None
