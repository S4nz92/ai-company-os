from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .core.config import get_settings
from .core.logging import new_correlation_id, set_correlation_id, setup_logging
from .database import Base
from .database.session import SessionLocal, configure, get_engine

log = logging.getLogger("aicos")


def init_database(seed_data: bool = True) -> None:
    s = get_settings()
    configure()
    if s.auto_create_tables:
        Base.metadata.create_all(get_engine())
    if s.seed_on_start and seed_data:
        from sqlalchemy.exc import IntegrityError

        from .agents.seed import seed

        db = SessionLocal()
        try:
            seed(db)
        except IntegrityError:  # otro proceso sembró a la vez: la semilla es idempotente
            db.rollback()
            seed(db)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level)
    init_database()
    worker = None
    thread = None
    if s.embedded_worker:
        from .orchestration.worker import Worker

        worker = Worker()
        thread = threading.Thread(target=worker.run_forever, name="aicos-worker-loop", daemon=True)
        thread.start()
        log.info("Worker embebido iniciado")
    app.state.worker = worker
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    from .api import routes_admin, routes_business, routes_core

    app = FastAPI(title="AI Company OS", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=False, allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Correlation-ID"])

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        cid = request.headers.get("X-Correlation-ID") or new_correlation_id("req")
        set_correlation_id(cid[:40])
        resp = await call_next(request)
        resp.headers["X-Correlation-ID"] = cid[:40]
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Error no controlado en %s", request.url.path)
        return JSONResponse({"detail": "Error interno del servidor"}, status_code=500)

    app.include_router(routes_core.router)
    app.include_router(routes_business.router)
    app.include_router(routes_admin.router)

    @app.get("/health")
    def health():
        db = SessionLocal()
        try:
            db.execute(select(1))
            return {"status": "ok"}
        except Exception:  # noqa: BLE001
            return JSONResponse({"status": "degraded", "db": "down"}, status_code=503)
        finally:
            db.close()

    return app


app = create_app()
