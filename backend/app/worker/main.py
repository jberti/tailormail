"""Worker process: ``python -m app.worker.main``."""

import os
import signal
import threading
import time

from app.logging_setup import configure_logging, get_logger
from app.services.executor import process_once
from app.services.runs import make_worker_id, touch_health_file

POLL_SECONDS = float(os.environ.get("WORKER_POLL_SECONDS", "30"))
log = get_logger("worker")


def run_forever(poll_seconds: float = POLL_SECONDS) -> None:
    configure_logging()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    worker_id = make_worker_id()
    log.info("worker_started", worker_id=worker_id, poll_seconds=poll_seconds)
    while not stop.is_set():
        started = time.monotonic()
        touch_health_file()
        try:
            process_once(worker_id)
        except Exception as exc:  # noqa: BLE001  (keep the worker alive; the next cycle retries)
            log.error("cycle_failed", error=type(exc).__name__)
        stop.wait(max(0.0, poll_seconds - (time.monotonic() - started)))
    log.info("worker_stopped", worker_id=worker_id)


if __name__ == "__main__":
    run_forever()
