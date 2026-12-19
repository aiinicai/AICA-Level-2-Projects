"""Starts IndAS FS Studio: a local-only web app shown in its own desktop window (Edge WebView2 via pywebview),
or in the browser when the window component is not available. Nothing is sent over the internet."""
import argparse
import os
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _startup_crash(kind, err, tb):
    """With no console (pythonw), a start-up error would vanish: write it to data/logs/startup_error.txt and show a message box."""
    import traceback
    txt = "".join(traceback.format_exception(kind, err, tb))
    log = ROOT / "data" / "logs"
    log.mkdir(parents=True, exist_ok=True)
    (log / "startup_error.txt").write_text(txt, encoding="utf-8")
    sys.__stderr__ and sys.__stderr__.write(txt)
    if platform.system() == "Windows":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"IndAS FS Studio could not start.\n\n{err}\n\nDetails: data\\logs\\startup_error.txt", "IndAS FS Studio", 0x10)
        except Exception:
            pass


sys.excepthook = _startup_crash

from nicegui import app, ui  # noqa: E402

from ui.localhost import ping, port_free  # noqa: E402
from ui.state import HELP_DIR  # noqa: E402
from ui.pages import adjustments, checklist, coa, company, data, library, mapping, other, pycheck_page, layout, review, start, studio, tbpage, versions  # noqa: E402,F401


def _page_error(e):
    """A screen that cannot be shown: a plain message and the way back - details go to the error report, data is untouched."""
    from ui.shell import _log
    import traceback as tb
    from ui import theme
    _log.error("".join(tb.format_exception(type(e), e, e.__traceback__)))
    theme.apply()
    with ui.column().classes("page w-full items-center gap-3").style("padding-top:12vh"):
        ui.icon("report_problem", color="warning").classes("text-6xl")
        ui.label("This screen could not be shown").classes("text-2xl font-semibold")
        ui.label(f"{type(e).__name__}: {str(e)[:200]}").classes("hint")
        ui.label("Your data is safe - nothing was changed. The details are in Help & self-test → Error report.").classes("text-slate-600")
        with ui.row().classes("gap-2"):
            ui.button("Home", icon="home", on_click=lambda: ui.navigate.to("/home")).props("unelevated color=primary no-caps")
            ui.button("Start screen", on_click=lambda: ui.navigate.to("/")).props("flat no-caps")
            ui.button("Error report", on_click=lambda: ui.navigate.to("/help?tab=errors")).props("flat no-caps")


async def _ping_route(request):  # noqa: ARG001
    from starlette.responses import PlainTextResponse
    return PlainTextResponse(APP_ID)


def native_available():
    """Desktop window needs pywebview and, on Windows, the Edge WebView2 runtime (part of Windows 10/11).
    FSSTUDIO_NATIVE=force (developer testing) opens the window on any system pywebview supports."""
    if os.environ.get("FSSTUDIO_NATIVE") == "force":
        return True
    try:
        import webview  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    if platform.system() == "Windows":
        try:
            import winreg
            keys = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                    (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")]
            for hive, k in keys:
                try:
                    with winreg.OpenKey(hive, k) as h:
                        if winreg.QueryValueEx(h, "pv")[0] not in ("", "0.0.0.0"):
                            return True
                except OSError:
                    continue
            return False
        except Exception:  # noqa: BLE001
            return False
    return platform.system() == "Darwin"


APP_ID = "indas-fs-studio"


def _already_open(port):
    """Tell the user the app is already open (instead of a second copy fighting over the same data)."""
    msg = "IndAS FS Studio is already open on this PC.\n\nSwitch to its window (check the taskbar)."
    if platform.system() == "Windows":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "IndAS FS Studio", 0x40)
    else:
        print(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", action="store_true", help="open in the browser instead of a desktop window")
    ap.add_argument("--port", type=int, default=8600)
    ap.add_argument("--headless", action="store_true", help="do not open any window (testing)")
    a = ap.parse_args()
    import multiprocessing
    if multiprocessing.current_process().name != "MainProcess":
        return  # desktop-window helper process started by the app itself - not a second copy
    lock = ROOT / "data" / "app.lock"
    if lock.exists():
        try:
            old = int(lock.read_text().strip())
        except ValueError:
            old = 0
        if old and ping(old, APP_ID):
            _already_open(old)
            return
    port = a.port
    while not port_free(port) and port < a.port + 50:
        port += 1
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(port))
    app.add_route("/_ping", _ping_route)
    app.on_page_exception(_page_error)
    media = HELP_DIR / "media"
    media.mkdir(parents=True, exist_ok=True)
    app.add_static_files("/help-media", str(media))
    app.on_shutdown(lambda: lock.unlink(missing_ok=True))
    native = not a.browser and not a.headless and native_available()
    app.native.window_args["resizable"] = True
    app.native.settings["ALLOW_DOWNLOADS"] = True
    ui.run(host="127.0.0.1", port=port, title="IndAS FS Studio", favicon="📊", reload=False, show=not a.headless and not native,
           native=native, window_size=(1440, 900) if native else None, language="en-GB", storage_secret=None,
           reconnect_timeout=30, binding_refresh_interval=0.3)


if __name__ in {"__main__", "__mp_main__"}:
    main()
