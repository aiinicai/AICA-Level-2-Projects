"""'Clear all local data': everything MedCompare ever writes outside the user's chosen export folder."""
from __future__ import annotations

import logging
import shutil

from . import paths


def local_data_summary() -> dict[str, int]:
    """Counts shown in the confirmation dialog (no file names, nothing patient-specific)."""
    d = paths.app_data_dir()

    def count(p) -> int:
        return sum(1 for _ in p.rglob("*") if _.is_file()) if p.exists() else 0

    return {"cache": count(d / "cache"), "logs": count(d / "logs"), "temp": count(paths.session_temp_dir())}


def clear_all_local_data(keep_settings: bool = False) -> None:
    """Delete cache, logs, user aliases, (optionally settings) and this session's temp images."""
    d = paths.app_data_dir()
    for h in list(logging.getLogger("medcompare").handlers):         # release the log file so Windows can delete it
        try:
            h.close()
            logging.getLogger("medcompare").removeHandler(h)
        except Exception:
            pass
    try:
        from . import logutil

        logutil._CONFIGURED = False
    except Exception:
        pass
    for sub in ("cache", "logs"):
        shutil.rmtree(d / sub, ignore_errors=True)
    names = ["user_aliases.json"] + ([] if keep_settings else ["settings.json"])
    for n in names:
        try:
            (d / n).unlink()
        except OSError:
            pass
    paths.wipe_session_temp()
    try:
        from .parameters import get_db

        get_db().user_aliases = {}
    except Exception:
        pass
