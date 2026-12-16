"""Punto de entrada del worker independiente: `python -m app.worker_main`."""
import signal

from .core.config import get_settings
from .core.logging import setup_logging
from .database.models import ResourceLock
from .database.session import SessionLocal
from .main import init_database
from .orchestration.worker import Worker


def main() -> None:
    setup_logging(get_settings().log_level)
    init_database(seed_data=False)  # solo la API siembra datos
    # shortcut: un único worker; con varios, esto soltaría bloqueos vivos de otro worker; entonces usar holder por worker
    with SessionLocal() as db:
        db.execute(ResourceLock.__table__.delete().where(ResourceLock.resource_key.like("agent:%")))
        db.commit()
    from .core.telegram_bot import start_polling
    import threading

    stop_tg = threading.Event()
    start_polling(stop_tg)
    w = Worker()
    signal.signal(signal.SIGTERM, lambda *_: w.stop())
    signal.signal(signal.SIGINT, lambda *_: w.stop())
    w.run_forever()


if __name__ == "__main__":
    main()
