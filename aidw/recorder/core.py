"""Platform-independent recording logic.

All Windows-specific access (foreground window, idle time, screen capture,
input hooks, UI Automation) comes in through the `Providers` object, so this
file can be tested on any OS with fake providers. The real Windows providers
are in providers.py.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .. import __version__, privacy
from ..config import Config
from ..db import insert_event
from ..privacy import UiInfo

log = logging.getLogger(__name__)


@dataclass
class WindowInfo:
    pid: int | None
    process_name: str
    title: str
    exe: str = ""
    hwnd: int = 0


@dataclass
class ClickEvent:
    ts: float
    x: int
    y: int
    button: str


@dataclass
class Providers:
    """Everything the core needs from the operating system."""
    foreground: Callable[[], WindowInfo | None]
    idle_seconds: Callable[[], float]
    is_locked: Callable[[], bool]
    capture: Callable[[], Any]                    # returns a PIL.Image or None
    focused_ui: Callable[[], UiInfo | None]
    drain_input: Callable[[], tuple[list[ClickEvent], int]]  # (clicks, key_count)
    ocr: Callable[[Any], str | None] | None = None            # PIL image -> screen text
    browser_domain: Callable[[WindowInfo], str | None] | None = None  # address-bar text
    screen_labels: Callable[[WindowInfo], list[str]] | None = None    # visible captions (UI Automation)
    click_target: Callable[[int, int], tuple[str, str] | None] | None = None   # (control type, NAME) under a click


class RecorderCore:
    def __init__(self, cfg: Config, conn: sqlite3.Connection, providers: Providers,
                 screenshots_root: Path, *, username: str, hostname: str,
                 windows_session_id: int | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        self.cfg = cfg
        self.conn = conn
        self.p = providers
        self.shots_root = Path(screenshots_root)
        self.username = username
        self.hostname = hostname
        self.windows_session_id = windows_session_id
        self.clock = clock

        self.session_id: int = 0
        self._last_tick: float | None = None
        self._last_flush = 0.0
        self._locked = False
        self._idle = False
        self._idle_since = 0.0

        self._seg_id: int | None = None
        self._seg_key: tuple[str, str, str | None] | None = None
        self._seg_start = 0.0
        self._seg_excluded = False
        self._seg_clicks = 0
        self._seg_keys = 0
        self._seg_app = ""
        self._seg_title = ""
        self._skip_logged: set[str] = set()
        self._seg_domain: str | None = None
        self._dom_cache: tuple[int, str, float, str | None] | None = None
        self._url_warned = False

        self._pending_shot: str | None = None
        self._last_shot = 0.0
        self._last_sample = 0.0
        self._last_sample_terms = ""
        self._last_sample_write = 0.0
        self._key_pending = 0
        self._last_key_flush = 0.0

    # ------------------------------------------------------------------ session
    def start(self) -> int:
        now = self.clock()
        c = self.conn
        stale = c.execute(
            "SELECT id, last_heartbeat FROM sessions WHERE ended_at IS NULL "
            "AND username = ? COLLATE NOCASE AND hostname = ? COLLATE NOCASE",
            (self.username, self.hostname)).fetchall()
        for row in stale:
            c.execute("UPDATE sessions SET ended_at=?, end_reason='interrupted' WHERE id=?",
                      (row["last_heartbeat"], row["id"]))
        cur = c.execute(
            "INSERT INTO sessions(username, hostname, windows_session_id, started_at,"
            " last_heartbeat, agent_version, config_hash) VALUES (?,?,?,?,?,?,?)",
            (self.username, self.hostname, self.windows_session_id, now, now,
             __version__, self.cfg.hash()))
        self.session_id = int(cur.lastrowid)
        for row in stale:
            insert_event(c, self.session_id, now, "interruption", detail={
                "previous_session": row["id"],
                "gap_sec": round(now - row["last_heartbeat"], 1),
                "note": "previous recorder session ended without a clean shutdown "
                        "(crash, kill, power loss or logoff)"})
        insert_event(c, self.session_id, now, "agent_start",
                     detail={"version": __version__, "config_hash": self.cfg.hash(),
                             "ocr_available": self.p.ocr is not None,
                             "browser_url_available": self.p.browser_domain is not None})
        c.commit()
        self._last_flush = now
        self._last_key_flush = now
        # first interval screenshot is one full interval away; an app-switch
        # screenshot may be taken as soon as the delay has passed
        self._last_shot = now - self.cfg.event_screenshot_min_gap_sec
        log.info("Recording session %s started for %s", self.session_id, self.username)
        return self.session_id

    def stop(self, reason: str = "shutdown") -> None:
        now = self.clock()
        self._flush_keys(now)
        self._close_segment(now)
        insert_event(self.conn, self.session_id, now, "agent_stop", detail={"reason": reason})
        self.conn.execute("UPDATE sessions SET ended_at=?, last_heartbeat=?, end_reason=? WHERE id=?",
                          (now, now, reason, self.session_id))
        self.conn.commit()
        log.info("Recording session %s stopped (%s)", self.session_id, reason)

    # --------------------------------------------------------------- main loop
    def run(self, stop: threading.Event, tick_sec: float = 1.0,
            max_seconds: float | None = None) -> None:
        began = time.monotonic()
        errors_in_row = 0
        while not stop.is_set():
            t0 = time.monotonic()
            try:
                self.tick()
                errors_in_row = 0
            except Exception:  # noqa: BLE001 - the recorder must keep running
                errors_in_row += 1
                log.exception("Error in recording tick (%d in a row)", errors_in_row)
                try:
                    self.conn.rollback()
                except sqlite3.Error:
                    pass
            if max_seconds is not None and time.monotonic() - began >= max_seconds:
                break
            delay = tick_sec if errors_in_row < 5 else min(30.0, tick_sec * errors_in_row)
            stop.wait(max(0.0, delay - (time.monotonic() - t0)))

    # -------------------------------------------------------------------- tick
    def tick(self) -> None:
        cfg = self.cfg
        now = self.clock()

        # System sleep / process stall: a big jump since the previous tick.
        if self._last_tick is not None and now - self._last_tick > cfg.time_gap_threshold_sec:
            gap = now - self._last_tick
            self._flush_keys(self._last_tick)
            self._close_segment(self._last_tick)
            self._seg_key = None
            self._idle = False
            insert_event(self.conn, self.session_id, now, "time_gap", detail={
                "gap_sec": round(gap, 1), "from_ts": self._last_tick,
                "note": "no recording for this period (sleep, hibernate or stall)"})
        self._last_tick = now

        if now - self._last_flush >= cfg.heartbeat_sec:
            self._flush(now)

        # --- lock screen / secure desktop -----------------------------------
        locked = bool(self.p.is_locked())
        if locked != self._locked:
            if locked:
                self._flush_keys(now)
                self._close_segment(now)
                self._seg_key = None
            insert_event(self.conn, self.session_id, now, "locked" if locked else "unlocked")
            self._locked = locked
        if locked:
            self.p.drain_input()           # discard anything typed while locked
            self.conn.commit()
            return

        # --- idle ------------------------------------------------------------
        idle = float(self.p.idle_seconds())
        is_idle = idle >= cfg.idle_threshold_sec
        if is_idle and not self._idle:
            self._idle = True
            self._idle_since = now - idle
            self._flush_keys(now)
            self._close_segment(self._idle_since)
            self._seg_key = None
            insert_event(self.conn, self.session_id, self._idle_since, "idle_start",
                         detail={"idle_sec": round(idle, 1)})
        elif not is_idle and self._idle:
            self._idle = False
            insert_event(self.conn, self.session_id, now, "idle_end",
                         detail={"idle_duration_sec": round(now - self._idle_since, 1)})

        clicks, keys = self.p.drain_input()
        if self._idle:
            self.conn.commit()
            return

        # --- foreground window ---------------------------------------------
        win = self.p.foreground()
        if win is not None:
            domain = self._browser_domain(win, now)
            excluded = (privacy.is_excluded(win.process_name, win.title, cfg)
                        or privacy.domain_is_sensitive(domain, cfg))
            if excluded:
                title, domain = privacy.EXCLUDED_TITLE_PLACEHOLDER, None
            elif cfg.mask_titles:
                title = privacy.mask_text(win.title)
            else:
                title = win.title
            key = (win.process_name, title, domain)
            if key != self._seg_key:
                self._switch_segment(now, win.process_name, title, excluded, domain)
            self._record_input(now, clicks, keys)
            self._maybe_actions(now, clicks)
            self._maybe_screenshot(now)
            self._maybe_sample(now, win)
        self.conn.commit()

    # --------------------------------------------------------------- segments
    def _browser_domain(self, win: WindowInfo, now: float, force: bool = False) -> str | None:
        """Domain of the active browser tab (None for non-browsers or on failure).
        Throttled: the address bar is read at most every domain_check_sec."""
        if self.p.browser_domain is None or win.process_name.lower() not in privacy.BROWSER_PROCESSES:
            return None
        c = self._dom_cache
        if (not force and c and c[0] == win.hwnd and c[1] == win.title
                and now - c[2] < self.cfg.domain_check_sec):
            return c[3]
        try:
            domain = privacy.extract_domain(self.p.browser_domain(win))
        except Exception:  # noqa: BLE001
            log.debug("Browser address lookup failed", exc_info=True)
            domain = None
        if domain is None and not self._url_warned:
            self._url_warned = True
            insert_event(self.conn, self.session_id, now, "agent_note",
                         win.process_name, None, {"note": "browser address bar could not be read; "
                                                 "banking-site protection relies on title and OCR"})
        self._dom_cache = (win.hwnd, win.title, now, domain)
        return domain

    def _switch_segment(self, now: float, app: str, title: str, excluded: bool,
                        domain: str | None = None) -> None:
        previous = (self._seg_app, self._seg_title)
        had_segment = self._seg_id is not None
        self._flush_keys(now)
        self._close_segment(now)
        cur = self.conn.execute(
            "INSERT INTO app_segments(session_id, app_name, window_title, excluded,"
            " start_ts, end_ts, url_domain) VALUES (?,?,?,?,?,?,?)",
            (self.session_id, app, title, int(excluded), now, now, domain))
        self._seg_id = int(cur.lastrowid)
        self._seg_key = (app, title, domain)
        self._seg_domain = domain
        self._seg_app, self._seg_title = app, title
        self._seg_start = now
        self._seg_excluded = excluded
        self._seg_clicks = 0
        self._seg_keys = 0
        self._skip_logged = set()
        self._last_field = None
        detail: dict[str, Any] = {"excluded": excluded}
        if had_segment:
            detail["from_app"], detail["from_title"] = previous
        insert_event(self.conn, self.session_id, now, "app_switch", app, title,
                     detail, self._seg_id)
        if not excluded and self.cfg.screenshot_on_app_switch:
            self._pending_shot = "app_switch"

    def _close_segment(self, end_ts: float) -> None:
        if self._seg_id is None:
            return
        end_ts = max(end_ts, self._seg_start)
        self.conn.execute(
            "UPDATE app_segments SET end_ts=?, click_count=?, key_count=? WHERE id=?",
            (end_ts, self._seg_clicks, self._seg_keys, self._seg_id))
        self._seg_id = None

    def _flush(self, now: float) -> None:
        self.conn.execute("UPDATE sessions SET last_heartbeat=? WHERE id=?",
                          (now, self.session_id))
        if self._seg_id is not None:
            self.conn.execute(
                "UPDATE app_segments SET end_ts=?, click_count=?, key_count=? WHERE id=?",
                (now, self._seg_clicks, self._seg_keys, self._seg_id))
        self.conn.commit()
        self._last_flush = now

    # ------------------------------------------------------------------ input
    def _record_input(self, now: float, clicks: list[ClickEvent], keys: int) -> None:
        if clicks:
            self._seg_clicks += len(clicks)
            if not self._seg_excluded:
                for c in clicks:
                    insert_event(self.conn, self.session_id, c.ts, "click",
                                 self._seg_app, self._seg_title,
                                 {"x": c.x, "y": c.y, "button": c.button}, self._seg_id)
                if self.cfg.screenshot_on_click and self._pending_shot is None:
                    self._pending_shot = "click"
        if keys:
            self._seg_keys += keys
            self._key_pending += keys   # counts only - never key identities
        if now - self._last_key_flush >= self.cfg.key_summary_sec:
            self._flush_keys(now)

    def _flush_keys(self, now: float) -> None:
        if self._key_pending and not self._seg_excluded and self._seg_id is not None:
            insert_event(self.conn, self.session_id, now, "key_summary",
                         self._seg_app, self._seg_title, {"count": self._key_pending},
                         self._seg_id)
        self._key_pending = 0
        self._last_key_flush = now

    # ------------------------------------------------------------- screenshots
    def _maybe_screenshot(self, now: float) -> None:
        if self._seg_excluded or self._seg_id is None:
            return
        cfg = self.cfg
        trigger: str | None = None
        if self._pending_shot is not None:
            ready = (now - self._seg_start >= cfg.event_screenshot_delay_sec
                     and now - self._last_shot >= cfg.event_screenshot_min_gap_sec)
            if ready:
                trigger = self._pending_shot
        if trigger is None and now - self._last_shot >= cfg.screenshot_interval_sec:
            trigger = "interval"
        if trigger is None:
            return
        self._pending_shot = None
        self._last_shot = now
        self._take_screenshot(now, trigger)

    CLICK_TYPES = ("button", "menuitem", "tabitem", "hyperlink", "checkbox", "radiobutton")
    FIELD_TYPES = ("edit", "combobox", "document")

    def _maybe_actions(self, now: float, clicks: list[ClickEvent]) -> None:
        """Remember WHICH button was clicked and WHICH field was entered - by caption only.
        Typed values are never read. Lets the system learn the usual order of steps of a process."""
        cfg = self.cfg
        if not cfg.actions_enabled or self._seg_excluded or self._seg_id is None:
            return
        try:
            ui = self.p.focused_ui() if cfg.capture_ui_elements else None
            if privacy.ui_is_sensitive(ui, cfg):
                self._last_field = None
                return
            if ui is not None and str(ui.control_type).lower() in self.FIELD_TYPES:
                label = privacy.action_label(ui.name)
                if label and label != getattr(self, "_last_field", None):
                    self._last_field = label
                    self._add_action(now, "field", str(ui.control_type), label)
            if self.p.click_target is not None:
                for c in clicks[:5]:
                    hit = self.p.click_target(c.x, c.y)
                    if not hit:
                        continue
                    ctype, label = str(hit[0]).lower(), privacy.action_label(hit[1])
                    if label and ctype in self.CLICK_TYPES:
                        self._add_action(c.ts, "click", ctype, label)
        except Exception:  # noqa: BLE001 - never let this stop recording
            log.debug("Action capture failed", exc_info=True)

    def _add_action(self, ts: float, kind: str, ctype: str, label: str) -> None:
        self.conn.execute("INSERT INTO ui_actions(session_id, segment_id, ts, kind, control_type, label) "
                          "VALUES (?,?,?,?,?,?)", (self.session_id, self._seg_id, ts, kind, ctype, label))

    def _maybe_sample(self, now: float, win: WindowInfo) -> None:
        """Every few seconds record WHICH SCREEN of the program is showing, as a bag of
        caption words (no order, no digits, no typed values). Lets the analysis tell
        'Receipt' from 'Payment' inside one program."""
        cfg = self.cfg
        if (not cfg.screen_labels_enabled or self.p.screen_labels is None or self._seg_excluded
                or self._seg_id is None or now - self._last_sample < cfg.screen_sample_sec):
            return
        self._last_sample = now
        try:
            if privacy.ui_is_sensitive(self.p.focused_ui() if cfg.capture_ui_elements else None, cfg):
                return
            labels = self.p.screen_labels(win)
        except Exception:  # noqa: BLE001 - never let this stop recording
            log.debug("Screen label read failed", exc_info=True)
            return
        text = " ".join(labels or [])
        if not text or privacy.ocr_is_sensitive(text):
            return
        terms = " ".join(privacy.ocr_terms(text, limit=60))
        if not terms:
            return
        # identical to the previous sample: write only now and then (keeps the table small)
        if terms == self._last_sample_terms and now - self._last_sample_write < 30:
            return
        self._last_sample_terms, self._last_sample_write = terms, now
        self.conn.execute("INSERT INTO screen_samples(session_id, segment_id, ts, terms) VALUES (?,?,?,?)",
                          (self.session_id, self._seg_id, now, terms))

    def _skip(self, now: float, reason: str) -> None:
        """Record (once per window) that a screenshot was deliberately not taken."""
        if reason not in self._skip_logged:
            self._skip_logged.add(reason)
            insert_event(self.conn, self.session_id, now, "screenshot_skipped",
                         self._seg_app, self._seg_title, {"reason": reason}, self._seg_id)

    def _take_screenshot(self, now: float, trigger: str) -> None:
        ui: UiInfo | None = None
        if self.cfg.capture_ui_elements:
            try:
                ui = self.p.focused_ui()
            except Exception:  # noqa: BLE001
                log.debug("UI Automation lookup failed", exc_info=True)
        if privacy.ui_is_sensitive(ui, self.cfg):
            self._skip(now, "sensitive_field")
            return
        # fresh address-bar check right before capturing (the page may have changed)
        win = self.p.foreground()
        if win is not None and privacy.domain_is_sensitive(
                self._browser_domain(win, now, force=True), self.cfg):
            self._skip(now, "sensitive_domain")
            return
        img = self.p.capture()
        if img is None:
            log.warning("Screen capture returned nothing")
            return
        terms: str | None = None
        if self.cfg.ocr_enabled and self.p.ocr is not None:
            try:
                text = self.p.ocr(img)
            except Exception:  # noqa: BLE001 - OCR trouble must not stop recording
                log.exception("OCR failed; screenshot kept without screen-text check")
                text = None
            if text is not None:
                if privacy.ocr_is_sensitive(text):
                    self._skip(now, "ocr_sensitive")     # image is discarded, never saved
                    return
                if self.cfg.store_ocr_terms:
                    terms = " ".join(privacy.ocr_terms(text)) or None
        if img.width > self.cfg.max_screenshot_width:
            ratio = self.cfg.max_screenshot_width / img.width
            img = img.resize((self.cfg.max_screenshot_width, max(1, int(img.height * ratio))))
        local = time.localtime(now)
        rel = Path(time.strftime("%Y-%m-%d", local)) / _safe_name(self.username) / \
            f"{int(now * 1000)}.jpg"
        full = self.shots_root / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        try:
            img.convert("RGB").save(full, "JPEG", quality=self.cfg.jpeg_quality, optimize=True)
        except Exception:
            full.unlink(missing_ok=True)
            raise
        size = full.stat().st_size
        rel_posix = rel.as_posix()
        eid = insert_event(self.conn, self.session_id, now, "screenshot",
                           self._seg_app, self._seg_title,
                           {"file": rel_posix, "trigger": trigger,
                            "ui": privacy.safe_ui_detail(ui)}, self._seg_id)
        self.conn.execute(
            "INSERT INTO screenshots(session_id, event_id, ts, file_path, width, height,"
            " size_bytes, trigger, ocr_terms) VALUES (?,?,?,?,?,?,?,?,?)",
            (self.session_id, eid, now, rel_posix, img.width, img.height, size, trigger, terms))


def _safe_name(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)
    return cleaned.strip(".") or "user"


def current_user() -> str:
    import getpass
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return os.environ.get("USERNAME", "unknown")
