"""Windows service host for AI Digital Workforce.

Install / manage (as Administrator, from the project folder):
    .venv\\Scripts\\python.exe aidw_service.py --startup auto install
    .venv\\Scripts\\python.exe aidw_service.py start
    .venv\\Scripts\\python.exe aidw_service.py stop
    .venv\\Scripts\\python.exe aidw_service.py remove

WHAT THE SERVICE DOES (and does not do)
  * Runs as LocalSystem in Session 0. It does NOT record anything itself,
    because Session 0 cannot see a user's desktop.
  * Watches the recorder agents. If an agent is missing or its heartbeat is
    stale while a user is logged on, it records an alert and starts the agent
    inside that user's session using the user's own token (so the agent runs
    with the user's privileges, not SYSTEM's).
  * Applies data retention once a day.

STATUS: written against documented pywin32 APIs, NOT executed in the
development environment (Linux). Verify on Windows; see README.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sys
import time

import servicemanager
import win32event
import win32profile
import win32process
import win32service
import win32serviceutil
import win32ts

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from aidw import __version__  # noqa: E402
from aidw.audit import log_action  # noqa: E402
from aidw.config import Config  # noqa: E402
from aidw.db import add_alert, init_db, kv_get, kv_set  # noqa: E402
from aidw.paths import Paths  # noqa: E402
from aidw.retention import purge  # noqa: E402
from aidw.service import watchdog  # noqa: E402

CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
LOOP_SECONDS = 10


def active_user_sessions() -> list[tuple[int, str]]:
    """(session id, user name) for every active interactive session (console + RDP)."""
    result = []
    for s in win32ts.WTSEnumerateSessions(win32ts.WTS_CURRENT_SERVER_HANDLE, 1, 0):
        sid = s["SessionId"]
        if sid == 0 or s["State"] != win32ts.WTSActive:
            continue
        user = win32ts.WTSQuerySessionInformation(
            win32ts.WTS_CURRENT_SERVER_HANDLE, sid, win32ts.WTSUserName)
        if user:
            result.append((sid, user))
    return result


def launch_agent_in_session(session_id: int, install: dict, log: logging.Logger) -> None:
    """Start the agent in the user's session with that user's token."""
    token = win32ts.WTSQueryUserToken(session_id)
    env = win32profile.CreateEnvironmentBlock(token, False)
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = "winsta0\\default"
    cmd = f'"{install["pythonw"]}" -m aidw.recorder.agent'
    h_proc, h_thread, pid, _tid = win32process.CreateProcessAsUser(
        token, None, cmd, None, None, False,
        CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT, env, install["project_dir"], startup)
    import win32api
    win32api.CloseHandle(h_proc)
    win32api.CloseHandle(h_thread)
    win32api.CloseHandle(token)
    log.info("Started agent in session %s (pid %s)", session_id, pid)


class AIDWService(win32serviceutil.ServiceFramework):
    _svc_name_ = "AIDWService"
    _svc_display_name_ = "AI Digital Workforce Service"
    _svc_description_ = ("Supervises the AI Digital Workforce recorder agents, records "
                         "monitoring interruptions and applies data retention.")

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.stop_event)

    def SvcDoRun(self):
        servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                              servicemanager.PYS_SERVICE_STARTED, (self._svc_name_, ""))
        paths = Paths()
        paths.ensure_dirs()
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[logging.handlers.RotatingFileHandler(
                paths.logs_dir / "service.log", maxBytes=2_000_000, backupCount=5,
                encoding="utf-8")])
        log = logging.getLogger("aidw.service")
        try:
            self._run(paths, log)
        except Exception:  # noqa: BLE001
            log.exception("Service loop crashed")
            servicemanager.LogErrorMsg("AIDWService crashed; see service.log")
            raise
        finally:
            servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                                  servicemanager.PYS_SERVICE_STOPPED, (self._svc_name_, ""))

    # ------------------------------------------------------------------
    def _run(self, paths: Paths, log: logging.Logger) -> None:
        conn = init_db(paths.db_file)
        install = json.loads(paths.install_info.read_text(encoding="utf-8"))
        now = time.time()
        log_action(conn, "service", "service_started", {"version": __version__})
        add_alert(conn, "info", "service_started",
                  "Monitoring service started (boot, restart or manual start).", ts=now)

        first_seen: dict[tuple[int, str], float] = {}
        last_launch: dict[int, float] = {}
        while win32event.WaitForSingleObject(self.stop_event, LOOP_SECONDS * 1000) \
                == win32event.WAIT_TIMEOUT:
            try:
                cfg = Config.load(paths.config_file)
            except Exception:  # noqa: BLE001
                log.exception("Bad config; using defaults for this cycle")
                cfg = Config()
            now = time.time()
            try:
                kv_set(conn, "service_heartbeat", str(now), now)
                sessions = active_user_sessions()
                seen = set()
                for sid, user in sessions:
                    key = (sid, user)
                    seen.add(key)
                    first_seen.setdefault(key, now)
                    if now - first_seen[key] < cfg.watchdog_stale_sec:
                        continue   # grace period right after logon
                    health = watchdog.check_agent(conn, user, now, cfg.watchdog_stale_sec)
                    if health.status == watchdog.OK:
                        continue
                    kind = "agent_not_running" if health.status == watchdog.NO_AGENT \
                        else "agent_heartbeat_stale"
                    watchdog.raise_alert_once(
                        conn, "warning", kind,
                        f"Recorder agent for {user} (session {sid}) is not reporting; "
                        f"the service is restarting it.", user, now)
                    if now - last_launch.get(sid, 0) >= cfg.agent_launch_cooldown_sec:
                        last_launch[sid] = now
                        try:
                            launch_agent_in_session(sid, install, log)
                        except Exception:  # noqa: BLE001
                            log.exception("Could not start agent in session %s", sid)
                            watchdog.raise_alert_once(
                                conn, "critical", "agent_launch_failed",
                                f"Could not start the recorder agent for {user}; "
                                f"see service.log.", user, now)
                for key in set(first_seen) - seen:
                    del first_seen[key]
                self._daily_retention(conn, cfg, paths, now, log)
            except Exception:  # noqa: BLE001
                log.exception("Service cycle failed")
        log_action(conn, "service", "service_stopped")
        conn.close()

    @staticmethod
    def _daily_retention(conn, cfg: Config, paths: Paths, now: float, log) -> None:
        last = float(kv_get(conn, "last_purge") or 0)
        if now - last >= 86400:
            result = purge(conn, cfg, paths.screenshots_dir, actor="service", now=now)
            kv_set(conn, "last_purge", str(now), now)
            log.info("Retention purge: %s", result)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(AIDWService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(AIDWService)
