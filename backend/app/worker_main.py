"""Punto de entrada del worker independiente: `python -m app.worker_main`."""
import signal

from .core.config import get_settings
from .core.logging import setup_logging
from .main import init_database
from .orchestration.worker import Worker


def main() -> None:
    setup_logging(get_settings().log_level)
    init_database(seed_data=False)  # solo la API siembra datos
    w = Worker()
    signal.signal(signal.SIGTERM, lambda *_: w.stop())
    signal.signal(signal.SIGINT, lambda *_: w.stop())
    w.run_forever()


if __name__ == "__main__":
    main()
