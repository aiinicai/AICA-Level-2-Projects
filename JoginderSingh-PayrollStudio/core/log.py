"""Logging setup.

Policy: log actions, counts, file names and field names only. Never log cell
values (names, codes, salaries, bank numbers).

Exception messages can quote data (pandas and pydantic include the offending
input), so tracebacks are written as the exception type plus the code
location of each frame - never the message text or local variables.
"""

from __future__ import annotations

import logging
import os
import traceback
from logging.handlers import RotatingFileHandler

from core.paths import LOG_DIR

_CONFIGURED = False


def safe_trace(exc: BaseException) -> str:
    """Exception type and frames (file name, line, function) without the message."""
    lines = [f"{type(exc).__module__}.{type(exc).__qualname__} (message withheld)"]
    for fr in traceback.extract_tb(exc.__traceback__):
        lines.append(f"  at {os.path.basename(fr.filename)}:{fr.lineno} in {fr.name}")
    cause = exc.__cause__ or exc.__context__
    if cause is not None and cause is not exc:
        lines.append("caused by " + safe_trace(cause).replace("\n", "\n  "))
    return "\n".join(lines)


class SafeFormatter(logging.Formatter):
    """Formatter whose tracebacks never contain exception messages."""

    def formatException(self, ei) -> str:  # noqa: N802 - logging API name
        exc = ei[1]
        return safe_trace(exc) if exc is not None else ""

    def formatStack(self, stack_info: str) -> str:  # noqa: N802
        return ""


def get_logger(name: str) -> logging.Logger:
    """Return a module logger, configuring the rotating file handler once."""
    global _CONFIGURED
    if not _CONFIGURED:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        root = logging.getLogger("studio")
        root.setLevel(logging.INFO)
        handler = RotatingFileHandler(
            LOG_DIR / "studio.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
        root.propagate = False
        _CONFIGURED = True
    return logging.getLogger(f"studio.{name}")
