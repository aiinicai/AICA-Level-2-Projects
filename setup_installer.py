"""AI Digital Workforce installer (standard library only).

Run via install.bat (right-click -> Run as administrator). It:
  1. checks Windows, 64-bit Python 3.10-3.15 and Administrator rights
  2. creates an isolated virtual environment (.venv)
  3. installs every library from requirements.txt
  4. runs the pywin32 post-install step
  5. verifies that every library imports
  6. creates folders, default config, database and folder permissions
  7. installs + starts the Windows service (auto-start, auto-restart on failure)
  8. registers the logon task that starts the recorder agent for every user

Every step is logged to logs\\install.log. A failed step stops the install
with a clear message - nothing is silently ignored.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import platform
import subprocess
import sys
import tempfile
import time
import venv
from pathlib import Path
from xml.sax.saxutils import escape

PROJECT = Path(__file__).resolve().parent
VENV = PROJECT / ".venv"
LOG_DIR = PROJECT / "logs"
LOG_FILE = LOG_DIR / "install.log"
TASK_NAME = "AIDW Agent"
SERVICE_NAME = "AIDWService"
MIN_PY, MAX_PY = (3, 10), (3, 15)
WELL_TESTED_MAX = (3, 13)

VERIFY_IMPORTS = ["mss", "PIL", "psutil", "pynput", "pywinauto", "win32serviceutil",
                  "win32ts", "win32process", "win32profile",
                  "PySide6.QtWidgets", "winrt.windows.media.ocr",
                  "winrt.windows.graphics.imaging", "docx", "reportlab"]


class InstallError(RuntimeError):
    pass


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    LOG_DIR.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def run(cmd: list[str], what: str, check: bool = True) -> subprocess.CompletedProcess:
    log(f"RUN: {' '.join(cmd)}")
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=PROJECT)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(res.stdout + res.stderr + "\n")
    if check and res.returncode != 0:
        tail = (res.stderr or res.stdout).strip().splitlines()[-8:]
        raise InstallError(f"{what} failed (exit code {res.returncode}).\n  "
                           + "\n  ".join(tail) + f"\n  Full details: {LOG_FILE}")
    return res


# ---------------------------------------------------------------- checks
def check_python(version: tuple[int, int], bits: int) -> str | None:
    """Return an error message, or None if this Python is acceptable."""
    if bits != 64:
        return "A 64-bit Python is required (this one is 32-bit). Install 64-bit Python."
    if version < MIN_PY or version > MAX_PY:
        return (f"Python {version[0]}.{version[1]} is not supported. Use Python "
                f"{MIN_PY[0]}.{MIN_PY[1]} to {MAX_PY[0]}.{MAX_PY[1]} (3.12 recommended).")
    return None


def check_windows() -> None:
    if sys.platform != "win32":
        raise InstallError("This installer only works on Windows 10 or Windows 11.")
    major = int(platform.version().split(".")[0])
    if major < 10:
        raise InstallError("Windows 10 or Windows 11 is required.")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


# -------------------------------------------------------------- task xml
def build_task_xml(pythonw: str, project_dir: str) -> str:
    """Scheduled-task definition: run the agent at logon of ANY user in the
    Users group, with that user's normal (non-elevated) rights."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Starts the AI Digital Workforce recorder agent in the user's session.</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled></LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <GroupId>S-1-5-32-545</GroupId>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(pythonw)}</Command>
      <Arguments>-m aidw.recorder.agent</Arguments>
      <WorkingDirectory>{escape(project_dir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


# ------------------------------------------------------------------ steps
def step_venv() -> Path:
    py = VENV / "Scripts" / "python.exe"
    if not py.exists():
        log("Creating virtual environment (.venv) ...")
        venv.create(VENV, with_pip=True)
    if not py.exists():
        raise InstallError("Virtual environment was not created.")
    return py


def step_dependencies(py: Path) -> None:
    log("Installing libraries (this can take a few minutes) ...")
    run([str(py), "-m", "pip", "install", "--upgrade", "pip"], "Upgrading pip")
    run([str(py), "-m", "pip", "install", "-r", str(PROJECT / "requirements.txt")],
        "Installing requirements.txt")


def step_pywin32_postinstall(py: Path) -> None:
    script = VENV / "Scripts" / "pywin32_postinstall.py"
    if not script.exists():
        log("WARNING: pywin32_postinstall.py not found; skipping (may be fine for newer pywin32).")
        return
    res = run([str(py), str(script), "-install", "-silent"], "pywin32 post-install", check=False)
    if res.returncode != 0:
        log("WARNING: pywin32 post-install returned an error. The service may fail to "
            "start; see TROUBLESHOOTING.md ('Service will not start').")


def step_verify(py: Path) -> None:
    log("Verifying libraries ...")
    code = "; ".join(f"import {m}" for m in VERIFY_IMPORTS)
    run([str(py), "-c", code], "Library verification")
    log("All libraries import correctly.")


def step_init(py: Path) -> None:
    pythonw = VENV / "Scripts" / "pythonw.exe"
    run([str(py), "-m", "aidw.cli", "init", "--apply-acl",
         "--project-dir", str(PROJECT), "--pythonw", str(pythonw)], "Initialising data folders/database")


def find_runtime_dlls(base: Path) -> list[Path]:
    """Python/VC runtime DLLs that pythonservice.exe needs next to it.

    The service runs as SYSTEM and does not see a per-user Python install's folder
    (it is not on SYSTEM's PATH), so these are copied beside pythonservice.exe.
    """
    found: list[Path] = []
    for pattern in ("python3*.dll", "vcruntime*.dll"):
        found.extend(sorted(Path(base).glob(pattern)))
    return found


def step_service_runtime() -> None:
    copied = []
    for dll in find_runtime_dlls(Path(sys.base_prefix)):
        target = VENV / dll.name
        try:
            if not target.exists():
                target.write_bytes(dll.read_bytes())
            copied.append(dll.name)
        except OSError as exc:
            log(f"WARNING: could not copy {dll.name}: {exc}")
    log("Service runtime files placed next to the service host: "
        + (", ".join(copied) if copied else "NONE FOUND"))


def diagnose_service(py: Path) -> None:
    """Record why the service will not start (runs the service in the foreground briefly)."""
    log("Diagnosing service start failure ...")
    run(["sc", "query", SERVICE_NAME], "sc query", check=False)
    run(["sc", "qc", SERVICE_NAME], "sc qc", check=False)
    try:
        res = subprocess.run([str(py), str(PROJECT / "aidw_service.py"), "debug"],
                             capture_output=True, text=True, cwd=PROJECT, timeout=10)
        out = (res.stdout or "") + (res.stderr or "")
    except subprocess.TimeoutExpired as exc:
        def _t(v):
            return v.decode("utf-8", "replace") if isinstance(v, bytes) else (v or "")
        out = "(still running after 10 s - the service code itself starts fine)\n" + _t(exc.stdout) + _t(exc.stderr)
    log("Foreground service test output:\n" + out)


def service_state() -> str:
    res = subprocess.run(["sc", "query", SERVICE_NAME], capture_output=True, text=True)
    out = res.stdout or ""
    for state in ("RUNNING", "STOPPED", "START_PENDING", "STOP_PENDING"):
        if state in out:
            return state
    return "NOT_INSTALLED" if res.returncode == 1060 else "UNKNOWN"


def stop_existing_service() -> None:
    """Stop a running service first: it keeps pywintypes DLL files open, which blocks
    the pywin32 setup step ('file is being used by another process')."""
    if service_state() in ("NOT_INSTALLED", "UNKNOWN", "STOPPED"):
        return
    log("Stopping the existing service so files can be updated ...")
    run(["sc", "stop", SERVICE_NAME], "Stopping service", check=False)
    for _ in range(30):
        if service_state() == "STOPPED":
            log("Service stopped.")
            return
        time.sleep(1)
    raise InstallError("The existing service would not stop. Restart the PC and run install.bat again.")


def heartbeat_after(db_file: Path, since: float, timeout: float, sleep=time.sleep,
                    clock=time.time) -> bool:
    """True once the service has written a heartbeat newer than `since`."""
    import sqlite3
    deadline = clock() + timeout
    while True:
        try:
            conn = sqlite3.connect(str(db_file), timeout=10)
            row = conn.execute("SELECT value FROM kv WHERE key='service_heartbeat'").fetchone()
            conn.close()
            if row and float(row[0]) > since:
                return True
        except (sqlite3.Error, ValueError):
            pass
        if clock() >= deadline:
            return False
        sleep(2)


def step_service(py: Path) -> bool:
    """Install (or update), restart and VERIFY the service. Returns True if it works."""
    from aidw.paths import Paths
    if service_state() not in ("NOT_INSTALLED", "UNKNOWN"):
        log("Stopping the existing service so it can be updated ...")
        run(["sc", "stop", SERVICE_NAME], "Stopping service", check=False)
        for _ in range(15):
            if service_state() == "STOPPED":
                break
            time.sleep(1)
    log("Installing Windows service ...")
    run([str(py), str(PROJECT / "aidw_service.py"), "--startup", "auto", "install"],
        "Service installation")
    run(["sc", "failure", SERVICE_NAME, "reset=", "86400",
         "actions=", "restart/5000/restart/5000/restart/30000"], "Service recovery settings")
    step_service_runtime()
    began = time.time()
    res = run(["sc", "start", SERVICE_NAME], "Starting service", check=False)
    if res.returncode != 0:
        log(f"WARNING: service did not start (exit code {res.returncode}).")
        diagnose_service(py)
        return False
    log("Service started; waiting for its first heartbeat (up to 45 s) ...")
    if heartbeat_after(Paths().db_file, began, 45):
        log("Service is running and reporting. It starts automatically with Windows.")
        return True
    log("WARNING: the service is registered but is not reporting a heartbeat.")
    diagnose_service(py)
    return False


def step_task() -> None:
    log("Registering logon task for the recorder agent ...")
    pythonw = str(VENV / "Scripts" / "pythonw.exe")
    xml = build_task_xml(pythonw, str(PROJECT))
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "task.xml"
        f.write_text(xml, encoding="utf-16")
        run(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(f), "/F"], "Creating logon task")
    log("Logon task registered.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-service", action="store_true",
                    help="install libraries and data only (no service / logon task)")
    args = ap.parse_args()
    log("=== AI Digital Workforce installation started ===")
    try:
        check_windows()
        err = check_python(sys.version_info[:2], 8 * ctypes.sizeof(ctypes.c_void_p))
        if err:
            raise InstallError(err)
        if sys.version_info[:2] > WELL_TESTED_MAX:
            log(f"NOTE: Python {sys.version_info[0]}.{sys.version_info[1]} is newer than the "
                "versions this project was designed around (3.12 recommended). All libraries "
                "publish wheels for it, but if any step fails, install Python 3.12 side by "
                "side and run install.bat again.")
        if not is_admin():
            raise InstallError("Run this installer as Administrator "
                               "(right-click install.bat -> Run as administrator).")
        stop_existing_service()
        py = step_venv()
        step_dependencies(py)
        step_pywin32_postinstall(py)
        step_verify(py)
        step_init(py)
        service_ok = True
        if not args.skip_service:
            service_ok = step_service(py)
            step_task()      # the recorder agent works even if the service does not
        if not service_ok:
            log("=== INSTALLED WITH A WARNING: the Windows service is NOT running ===")
            print("\nThe recorder is installed and will start at logon, but the watchdog "
                  "service is not running. Send logs\\install.log to your developer.",
                  file=sys.stderr)
            return 2
        log("=== INSTALLATION COMPLETE ===")
        print("\nNext: double-click run.bat selftest to check this PC, then sign out and in.")
        return 0
    except InstallError as exc:
        log(f"ERROR: {exc}")
        print("\nINSTALLATION FAILED. See above and TROUBLESHOOTING.md.", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        log(f"UNEXPECTED ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
