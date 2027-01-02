"""Whether this computer is the server or a client, and starting the server program."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from payroll.service import Problem

from . import RELEASE
from .connection import Connection, NoServer
from .server import connection_code

NAME = "Shardul House Demo Server"


def read_setup(folder):
    try:
        return json.loads((folder / "setup.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_setup(folder, **values):
    (folder / "setup.json").write_text(json.dumps(values), encoding="utf-8")


def server_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--server"]
    main = Path(__file__).resolve().parents[1] / "main.py"
    return [sys.executable.replace("python.exe", "pythonw.exe"), str(main), "--server"]


def start_with_windows():
    """The server program starts whenever this person signs in to Windows here."""
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(server_command()))


def use_own_icon():
    """Tells Windows this is not 'Python', so that the taskbar shows our logo."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShardulHouse.Demo")


def shortcut_command(target, arguments, folder, icon):
    """PowerShell text that puts a 'Shardul House Demo' shortcut on the desktop."""
    q = lambda text: "'" + str(text).replace("'", "''") + "'"
    return ("$d=[Environment]::GetFolderPath('Desktop');"
            "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Shardul House Demo.lnk'));"
            f"$s.TargetPath={q(target)};$s.Arguments={q(arguments)};$s.WorkingDirectory={q(folder)};"
            f"$s.IconLocation={q(icon)};$s.Description='Payroll Simplified and Employee Services';$s.Save()")


def desktop_shortcut(data):
    """Made once, and again only if the software has moved. A shortcut you delete stays deleted."""
    if sys.platform != "win32":
        return
    command = server_command()[:-1]
    here = Path(command[-1]).parent
    icon = command[0] if len(command) == 1 else here / "assets" / "logo.ico"
    made, now = data / "shortcut.txt", "|".join(command)
    if made.exists() and made.read_text(encoding="utf-8") == now:
        return
    text = shortcut_command(command[0], subprocess.list2cmdline(command[1:]), here, icon)
    done = subprocess.run(["powershell", "-NoProfile", "-Command", text], creationflags=0x08000000,   # no window
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    if done.returncode == 0:
        made.write_text(now, encoding="utf-8")


def own_server(folder):
    return Connection("127.0.0.1", connection_code(folder), timeout=3)


def is_running(folder):
    try:
        return own_server(folder).ask("hello").get("release", "old")
    except Problem:
        return None


def ensure_server(folder, store):
    """Starts the server program if needed; replaces one left running by an older version."""
    # the demo does not add itself to Windows start-up
    running = is_running(folder)
    if running == RELEASE:
        return True
    if running:
        try:
            own_server(folder).ask("stop", control=store.get("control"))
        except NoServer:
            pass
        time.sleep(1.5)
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0      # on its own, without a window
    subprocess.Popen(server_command(), cwd=str(folder), creationflags=flags, close_fds=True,
                     env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        time.sleep(0.5)
        if is_running(folder) == RELEASE:
            return True
    return False
