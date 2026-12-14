import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp(prefix="aicos-test-")
os.environ.update({
    "AICOS_ENV": "test", "AICOS_EMBEDDED_WORKER": "false", "AICOS_OWNER_PASSWORD": "test-owner-password", "AICOS_OWNER_EMAIL": "owner@test.local",
    "AICOS_JWT_SECRET": "test-secret-test-secret-test-secret-0123456789", "AICOS_SECRETS_KEY": "kZ0n0p2m8L8k3m2m1m5t6nq8x3b3v9m4d8g7c1y2w5E=",
    "AICOS_TASK_STALE_SECONDS": "2", "AICOS_RETRY_BASE_SECONDS": "0.05", "AICOS_WORKSPACE_DIR": os.path.join(_tmp, "ws"),
})

from app.core import config, ratelimit  # noqa: E402


@pytest.fixture()
def db_url(tmp_path):
    return os.environ.get("AICOS_TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db"


@pytest.fixture()
def env(db_url):
    """Base de datos limpia + semilla de la organización."""
    os.environ["AICOS_DATABASE_URL"] = db_url
    config.reset_settings_cache()
    ratelimit.reset_for_tests()
    from sqlalchemy import text

    from app.agents.seed import seed
    from app.database import Base
    from app.database.session import SessionLocal, configure, get_engine

    configure(db_url)
    eng = get_engine()
    if eng.dialect.name == "postgresql":
        with eng.begin() as c:  # cierra conexiones huérfanas de tests anteriores para poder recrear el esquema
            c.execute(text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"))
        with eng.begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    Base.metadata.create_all(eng)
    db = SessionLocal()
    seed(db)
    db.close()
    yield
    eng.dispose()


@pytest.fixture()
def client(env):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"email": "owner@test.local", "password": "test-owner-password"})
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c


@pytest.fixture()
def db(env):
    from app.database.session import SessionLocal

    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def worker(env):
    from app.orchestration.worker import Worker

    w = Worker(concurrency=4)
    yield w
    w.pool.shutdown(wait=True)
