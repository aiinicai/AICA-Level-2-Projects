"""Privacy-preserving logging.

Log lines go to %APPDATA%\\MedCompare\\logs. A filter strips anything that could be
patient data: file names, long digit runs (IDs, phone numbers), dates, decimals with
units, text after "name:" style labels, and exception *messages* (only the exception
type and code locations are kept).
"""
from __future__ import annotations

import logging
import logging.handlers
import re
import traceback
from typing import Optional

from . import paths

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[A-Za-z]:\\[^\s'\"]+|(?:/[\w.\- ]+){2,}"), "<path>"),
    (re.compile(r"\b[\w\-. ]+\.(?:pdf|xlsx|json|png|jpg)\b", re.I), "<file>"),
    (re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b"), "<date>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), "<date>"),
    (re.compile(r"\b\d{5,}\b"), "<num>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s?(?:mg/dL|g/dL|ng/mL|pg/mL|U/L|IU/L|mmol/L|%|fL|pg|µ\w+/\w+)", re.I), "<value>"),
    (re.compile(r"(?i)\b(name|patient|uhid|pid|age|mr|mrs|ms|master)\b\s*[:.\-]?\s*\S+(?:\s+\S+){0,2}"), r"\1 <redacted>"),
]


def redact(text: str) -> str:
    out = text
    for pat, repl in _PATTERNS:
        out = pat.sub(repl, out)
    return out


class PrivacyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover - malformed log call
            msg = str(record.msg)
        record.msg = redact(msg)
        record.args = None
        if record.exc_info:
            et, _ev, tb = record.exc_info
            frames = traceback.extract_tb(tb) if tb else []
            where = " <- ".join(f"{f.name}:{f.lineno}" for f in frames[-4:])
            record.msg = f"{record.msg} [{getattr(et, '__name__', 'Error')} at {where}]"
            record.exc_info = None
            record.exc_text = None
        return True


_CONFIGURED = False


def setup_logging(level: int = logging.INFO, to_file: bool = True) -> logging.Logger:
    global _CONFIGURED
    logger = logging.getLogger("medcompare")
    if _CONFIGURED:
        return logger
    logger.setLevel(level)
    logger.propagate = False
    flt = PrivacyFilter()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers: list[logging.Handler] = []
    if to_file:
        try:
            h: logging.Handler = logging.handlers.RotatingFileHandler(
                paths.logs_dir() / "medcompare.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
            )
            handlers.append(h)
        except OSError:
            pass
    if not handlers:
        handlers.append(logging.NullHandler())
    for h in handlers:
        h.addFilter(flt)
        h.setFormatter(fmt)
        logger.addHandler(h)
    _CONFIGURED = True
    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    return logging.getLogger("medcompare" + (f".{name}" if name else ""))
