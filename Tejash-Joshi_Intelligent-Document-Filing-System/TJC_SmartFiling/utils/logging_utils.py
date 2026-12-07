"""Logging with automatic redaction of confidential identifiers."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .paths import logs_dir
from .security_utils import redact


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    log = logging.getLogger("smartfiling")
    if log.handlers:
        return log
    log.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = RotatingFileHandler(logs_dir() / "smartfiling.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.addFilter(RedactFilter())
    log.addHandler(fh)
    return log


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger("smartfiling." + name)
