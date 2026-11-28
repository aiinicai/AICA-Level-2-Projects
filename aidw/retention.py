"""Retention: delete old screenshots and events according to config."""
from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

from .audit import log_action
from .config import Config

log = logging.getLogger(__name__)

DAY = 86400.0


def purge(conn: sqlite3.Connection, cfg: Config, screenshots_root: Path,
          actor: str = "system", now: float | None = None) -> dict[str, int]:
    """Remove data older than the configured retention. Returns counts."""
    now = now if now is not None else time.time()
    shot_cutoff = now - cfg.screenshot_retention_days * DAY
    event_cutoff = now - cfg.event_retention_days * DAY
    root = Path(screenshots_root).resolve()

    deleted_files = 0
    missing_files = 0
    rows = conn.execute(
        "SELECT id, file_path FROM screenshots WHERE ts < ?", (shot_cutoff,)).fetchall()
    for row in rows:
        target = (root / row["file_path"]).resolve()
        # never delete outside the screenshot folder, whatever the DB says
        if root not in target.parents:
            log.error("Refusing to delete path outside screenshots: %s", target)
            continue
        try:
            target.unlink()
            deleted_files += 1
        except FileNotFoundError:
            missing_files += 1
        except OSError as exc:
            log.error("Could not delete %s: %s", target, exc)
            continue
        conn.execute("DELETE FROM screenshots WHERE id=?", (row["id"],))

    conn.execute("DELETE FROM screen_samples WHERE ts < ?", (shot_cutoff,))   # caption words follow screenshot retention
    conn.execute("DELETE FROM ui_actions WHERE ts < ?", (shot_cutoff,))
    ev = conn.execute("DELETE FROM events WHERE ts < ?", (event_cutoff,)).rowcount
    seg = conn.execute("DELETE FROM app_segments WHERE end_ts < ?", (event_cutoff,)).rowcount
    conn.execute(
        "DELETE FROM sessions WHERE COALESCE(ended_at, last_heartbeat) < ? "
        "AND id NOT IN (SELECT session_id FROM events)"
        " AND id NOT IN (SELECT session_id FROM app_segments)", (event_cutoff,))
    conn.commit()

    result = {"screenshots_deleted": deleted_files, "screenshots_already_missing": missing_files,
              "events_deleted": ev, "segments_deleted": seg}
    log_action(conn, actor, "retention_purge", result)

    # remove empty date folders
    for day_dir in sorted(root.glob("*/*"), reverse=True):
        try:
            if day_dir.is_dir() and not any(day_dir.iterdir()):
                day_dir.rmdir()
        except OSError:
            pass
    for day_dir in sorted(root.glob("*")):
        try:
            if day_dir.is_dir() and not any(day_dir.iterdir()):
                day_dir.rmdir()
        except OSError:
            pass
    return result
