"""Worker: planifica, ejecuta tareas en paralelo (límite de concurrencia) y revisa entregables."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor

from sqlalchemy import select

from ..approvals.service import expire_due
from ..core.config import get_settings
from ..core.logging import new_correlation_id, set_correlation_id
from ..database.base import utcnow
from ..database.models import Agent, Setting, Task
from ..database.session import SessionLocal
from ..gateway.gateway import BudgetExceeded
from ..tasks import service as ts
from . import queue as q

log = logging.getLogger("aicos.worker")


def execute_task(task_id: str, worker_id: str) -> None:
    from ..agents.runtime import AgentRuntime

    set_correlation_id(new_correlation_id("run"))
    db = SessionLocal()
    agent_id = None
    try:
        task = db.get(Task, task_id)
        if not task:
            return
        agent = db.get(Agent, task.assignee_agent_id)
        agent_id = agent.id
        if task.status != "in_execution":  # cancelada tras reclamarla: el agente sigue bloqueado por el claim
            q.finish_agent(db, agent.id)
            return
        out = AgentRuntime(db, agent, task).run()
        db.expire_all()
        task = db.get(Task, task_id)
        if task.status == "cancelled":  # el propietario la canceló mientras corría: solo liberar al agente
            q.finish_agent(db, agent.id)
            return
        if out.kind == "waiting_approval":
            ts.transition(db, task, "requires_approval", "agent", agent.id, f"Esperando aprobación humana ({out.detail})")
            db.commit()
            q.finish_agent(db, agent.id, "waiting_approval")
            return
        if out.kind == "failed":
            task.checkpoint = {}  # un fallo de lógica no se reanuda: el estado viejo (pasos gastados, avisos) haría fallar el reintento al instante
            db.commit()  # handle_failure empieza con rollback(): sin commit el reset se perdía
            q.handle_failure(db, task, out.detail)
            q.finish_agent(db, agent.id, "blocked")
            return
        q.finish_agent(db, agent.id)
    except BudgetExceeded as e:
        t = db.get(Task, task_id)
        if t:
            q.handle_failure(db, t, f"Límite de coste: {e}", fatal=True)
        if agent_id:
            q.finish_agent(db, agent_id, "blocked")
    except Exception as e:  # noqa: BLE001
        log.exception("Error ejecutando tarea %s", task_id)
        db.rollback()
        t = db.get(Task, task_id)
        if t and t.status != "cancelled":
            q.handle_failure(db, t, f"{type(e).__name__}: {e}", fatal=False)
        if agent_id:
            q.finish_agent(db, agent_id, "idle")
    finally:
        db.close()


def execute_review(task_id: str, worker_id: str) -> None:
    from ..quality.service import pick_reviewer, review_task

    set_correlation_id(new_correlation_id("qa"))
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        reviewer = pick_reviewer(db, task) if task else None
        if not task or not reviewer or task.status != "in_review":
            return
        reviewer.status, reviewer.current_task_id, reviewer.last_active_at = "working", task.id, utcnow()
        db.commit()
        review_task(db, task, reviewer)
        task.review_locked_by = None
        db.commit()
    except Exception as e:  # noqa: BLE001
        log.exception("Error en revisión %s", task_id)
        db.rollback()
        t = db.get(Task, task_id)
        if t:
            t.review_locked_by = None
            t.last_error = f"Fallo en revisión: {type(e).__name__}: {e}"[:500]
            db.commit()
    finally:
        try:
            rv = db.scalar(select(Agent).where(Agent.current_task_id == task_id))
            if rv:
                rv.status, rv.current_task_id = "idle", None
                db.commit()
        finally:
            db.close()


class Worker:
    def __init__(self, concurrency: int | None = None):
        s = get_settings()
        self.concurrency = concurrency or s.worker_concurrency
        self.id = f"w-{uuid.uuid4().hex[:6]}"
        self.pool = ThreadPoolExecutor(max_workers=self.concurrency + 2, thread_name_prefix="aicos-worker")
        self.futures: set[Future] = set()
        self._last_maint = 0.0
        self.stop_event = threading.Event()

    def _active(self) -> int:
        self.futures = {f for f in self.futures if not f.done()}
        return len(self.futures)

    def tick(self) -> int:
        """Una pasada de planificación. Devuelve el número de trabajos lanzados."""
        db = SessionLocal()
        launched = 0
        try:
            now = time.monotonic()
            if now - self._last_maint > 5:
                self._last_maint = now
                q.recover_stale(db)
                expire_due(db)
                from ..monitoring.alerts import evaluate_alerts

                evaluate_alerts(db)
                db.commit()
            ts.promote_ready(db)
            db.commit()
            while self._active() < self.concurrency:
                t = q.claim_next(db, self.id)
                if t is not None:
                    self.futures.add(self.pool.submit(execute_task, t.id, self.id))
                    launched += 1
                    continue
                r = q.claim_review(db, self.id)
                if r is None:
                    break
                self.futures.add(self.pool.submit(execute_review, r.id, self.id))
                launched += 1
            hb = db.get(Setting, "worker_heartbeat")
            if hb is None:
                db.add(Setting(key="worker_heartbeat", value={"ts": utcnow().isoformat(), "id": self.id}))
            else:
                hb.value = {"ts": utcnow().isoformat(), "id": self.id}
            db.commit()
        finally:
            db.close()
        return launched

    def has_work(self) -> bool:
        db = SessionLocal()
        try:
            n = db.scalars(select(Task.id).where(Task.status.in_(("assigned", "in_execution", "in_review")))).first()
            pend = db.scalars(select(Task.id).where(Task.status == "pending", Task.assignee_agent_id.is_not(None))).first()
            return bool(n or pend or self._active())
        finally:
            db.close()

    def run_until_idle(self, timeout: float = 60.0, poll: float = 0.05) -> bool:
        """Para tests/CLI: procesa hasta que no quede trabajo accionable (las tareas en espera de aprobación no cuentan)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.tick()
            if not self.has_work():
                return True
            time.sleep(poll)
        return False

    def run_forever(self) -> None:
        log.info("Worker %s iniciado (concurrencia %s)", self.id, self.concurrency)
        poll = get_settings().worker_poll_seconds
        while not self.stop_event.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - un fallo del planificador no debe matar al worker
                log.exception("Error en el ciclo del worker")
            self.stop_event.wait(poll)

    def stop(self) -> None:
        self.stop_event.set()
        self.pool.shutdown(wait=False, cancel_futures=False)
