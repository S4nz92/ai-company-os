"""Un fallo de lógica (pasos agotados) reinicia el checkpoint: el reintento no hereda los pasos gastados."""
from unittest.mock import patch

from app.agents.runtime import RunOutcome
from app.orchestration import queue as q
from app.orchestration.worker import execute_task
from app.tasks import service as ts

from .helpers import make_task


def test_failed_run_resets_checkpoint(db):
    t = make_task(db, "research_lead")
    t.checkpoint = {"step": 12, "results": [{}] * 12}
    ts.transition(db, t, "assigned")
    db.commit()
    q.claim_next(db, "w1")
    with patch("app.agents.runtime.AgentRuntime.run", return_value=RunOutcome("failed", "Se alcanzó el máximo de pasos (12) sin finalizar")):
        execute_task(t.id, "w1")
    db.expire_all()
    assert db.get(type(t), t.id).checkpoint == {}
