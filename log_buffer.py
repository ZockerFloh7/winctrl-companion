"""Central log setup: rotating log file plus an in-memory ring for the UI."""
import logging
import threading
from collections import deque
from logging.handlers import RotatingFileHandler

import storage as store

recent = deque(maxlen=500)
log_lock = threading.Lock()


class MemoryLog(logging.Handler):
    def emit(self, record):
        with log_lock:
            recent.appendleft(self.format(record))


def setup_logging():
    logdir = store.USER_BASE / "logs"
    logdir.mkdir(exist_ok=True)
    for handler in [
        RotatingFileHandler(logdir / "winctrl.log", maxBytes=2_000_000, backupCount=4, encoding="utf-8"),
        MemoryLog(),
    ]:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(store.settings()["log_level"])
