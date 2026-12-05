"""Error/exception rows for reports."""
from __future__ import annotations

from pathlib import Path

from core.errors import ERRORS, ST_MOVED


def error_rows(results) -> list[list]:
    out = []
    for r in results:
        if not r.error_code:
            continue
        cat, title, reason, action = ERRORS.get(r.error_code, ("Other", r.error_code, "", ""))
        here = getattr(r, "current_path", "") or r.path
        current = r.dest_path if r.status == ST_MOVED else (here if Path(here).exists() else "(not found)")
        retry = "Retry after correction" if r.error_code not in ("E011",) else "Not retryable"
        out.append([r.original_name, r.path, r.error_code, cat, f"{title}: {r.error_desc}", reason, action, current, retry])
    return out
