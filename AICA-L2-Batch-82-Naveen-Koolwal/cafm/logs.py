import logging, logging.handlers
from .config import app_home

_done = False

def setup_logging(level=logging.INFO) -> logging.Logger:
    global _done
    log = logging.getLogger("cafm")
    if _done:
        return log
    d = app_home() / "logs"
    d.mkdir(exist_ok=True)
    h = logging.handlers.RotatingFileHandler(d / "cafm.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s"))
    log.addHandler(h)
    log.setLevel(level)
    _done = True
    return log
