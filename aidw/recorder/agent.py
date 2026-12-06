"""User-session recording agent.  Run with:  python -m aidw.recorder.agent

It runs inside the logged-in user's desktop session (a Windows service in
Session 0 cannot see the user's screen). It is started at logon by a Scheduled
Task and re-started by the Windows service if it stops.
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import platform
import signal
import sys
import threading

from ..audit import log_action
from ..config import Config, ConfigError
from ..db import init_db
from ..paths import Paths
from .core import RecorderCore, current_user


def _setup_logging(paths: Paths, username: str, console: bool) -> None:
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.handlers.RotatingFileHandler(
        paths.logs_dir / f"agent-{username}.log", maxBytes=2_000_000, backupCount=5,
        encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI Digital Workforce recording agent")
    ap.add_argument("--console", action="store_true", help="also log to the console")
    ap.add_argument("--max-seconds", type=float, default=None,
                    help="stop after this many seconds (for testing)")
    args = ap.parse_args(argv)

    paths = Paths()
    username = current_user()
    _setup_logging(paths, username, args.console)
    log = logging.getLogger("aidw.agent")

    if sys.platform != "win32":
        log.error("The recorder agent only runs on Windows.")
        print("The recorder agent only runs on Windows.", file=sys.stderr)
        return 2

    from . import providers  # imported late: needs Windows

    if not providers.acquire_single_instance():
        log.info("Another agent is already running in this session; exiting.")
        return 0
    providers.set_dpi_aware()

    try:
        cfg = Config.load(paths.config_file)
    except ConfigError as exc:
        log.error("%s", exc)
        return 3

    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    log_action(conn, f"agent:{username}", "config_loaded", {"config_hash": cfg.hash()})

    if cfg.show_notice_on_start:
        providers.show_notice("AI Digital Workforce - monitoring notice", cfg.notice_text)

    prov, monitor = providers.build_windows_providers()
    core = RecorderCore(cfg, conn, prov, paths.screenshots_dir, username=username,
                        hostname=platform.node(),
                        windows_session_id=_session_id())
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda *_: stop.set())
        except (ValueError, OSError):
            pass

    core.start()
    reason = "shutdown"
    try:
        core.run(stop, max_seconds=args.max_seconds)
    except Exception:  # noqa: BLE001
        log.exception("Agent crashed")
        reason = "crashed"
        return 1
    finally:
        monitor.stop()
        core.stop(reason)
        conn.close()
    return 0


def _session_id() -> int | None:
    try:
        import ctypes
        sid = ctypes.c_ulong(0)
        pid = ctypes.windll.kernel32.GetCurrentProcessId()
        if ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)):
            return int(sid.value)
    except Exception:  # noqa: BLE001
        pass
    return None


if __name__ == "__main__":
    sys.exit(main())
