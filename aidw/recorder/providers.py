"""Real Windows implementations of the `Providers` the recorder core needs.

STATUS: written against documented Win32 / pynput / mss / pywinauto APIs but
NOT executed in the development environment (which is Linux). Run
`run.bat selftest` on a Windows PC to verify each capability; see README.

This module imports safely on non-Windows systems; the Windows calls only
happen inside functions.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from ctypes import wintypes

from ..privacy import UiInfo
from .core import ClickEvent, Providers, WindowInfo

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.CloseDesktop.restype = wintypes.BOOL
    user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    user32.MessageBoxW.restype = ctypes.c_int
    kernel32.GetTickCount.restype = wintypes.DWORD
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

DESKTOP_SWITCHDESKTOP = 0x0100
ERROR_ALREADY_EXISTS = 183
MB_ICONINFORMATION = 0x40
MB_TOPMOST = 0x40000

_mutex_handle = None  # keep a reference so the mutex lives as long as the process


# ----------------------------------------------------------------------------
def set_dpi_aware() -> None:
    """Make coordinates physical pixels so click positions match screenshots."""
    if IS_WINDOWS:
        try:
            user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            log.debug("SetProcessDPIAware failed", exc_info=True)


def acquire_single_instance(name: str = "Local\\AIDW_Agent") -> bool:
    """One agent per Windows session. Returns False if one is already running."""
    global _mutex_handle
    if not IS_WINDOWS:
        return True
    _mutex_handle = kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def show_notice(title: str, text: str) -> None:
    """Show the monitoring disclosure without blocking the recorder."""
    if not IS_WINDOWS:
        return
    threading.Thread(
        target=lambda: user32.MessageBoxW(None, text, title, MB_ICONINFORMATION | MB_TOPMOST),
        daemon=True, name="aidw-notice").start()


def get_foreground() -> WindowInfo | None:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    name, exe = f"pid-{pid.value}", ""
    try:
        import psutil
        proc = psutil.Process(pid.value)
        name = proc.name()
        try:
            exe = proc.exe()
        except (psutil.AccessDenied, psutil.ZombieProcess):
            pass
    except Exception:  # noqa: BLE001 - process may have exited / access denied
        log.debug("Could not resolve process for pid %s", pid.value, exc_info=True)
    return WindowInfo(pid=pid.value, process_name=name, title=buf.value, exe=exe,
                      hwnd=int(hwnd))


def get_idle_seconds() -> float:
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    elapsed_ms = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    return elapsed_ms / 1000.0


def is_desktop_locked() -> bool:
    """OpenInputDesktop fails while the lock screen / secure desktop (e.g. a UAC
    prompt) is showing. Both are treated as 'not recordable'."""
    handle = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not handle:
        return True
    user32.CloseDesktop(handle)
    return False


def capture_screen():
    """All monitors as one PIL image (uses the `mss` library)."""
    import mss
    from PIL import Image
    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[0])      # monitor 0 = virtual screen, all monitors
        return Image.frombytes("RGB", shot.size, shot.rgb)


def get_focused_ui() -> UiInfo | None:
    """Focused control via Microsoft UI Automation (through pywinauto).

    Best effort: UIA support differs per application (Tally/Excellon may expose
    little or nothing). Returns None on any failure.
    """
    from pywinauto.uia_element_info import UIAElementInfo
    info = UIAElementInfo()               # no argument = currently focused element
    is_pw = False
    try:
        is_pw = bool(info.element.CurrentIsPassword)
    except Exception:  # noqa: BLE001
        pass
    return UiInfo(name=info.name or "", control_type=str(info.control_type or ""),
                  class_name=info.class_name or "", automation_id=info.automation_id or "",
                  is_password=is_pw)


# ----------------------------------------------------------------------------
UIA_VALUE_PROPERTY_ID = 30045      # UIA_ValueValuePropertyId (documented Microsoft constant)


def get_browser_address(win: WindowInfo) -> str | None:
    """Text of the browser's address bar via UI Automation (best effort). Only the
    domain is kept by the caller; the full address never reaches the database."""
    from pywinauto.uia_element_info import UIAElementInfo
    root = UIAElementInfo(win.hwnd)
    # pywinauto 0.6.x names this filter `title` (it is matched against the element Name)
    found = root.descendants(control_type="Edit", title="Address and search bar")
    if not found:
        found = [e for e in root.descendants(control_type="Edit")
                 if "address" in (e.name or "").lower()]
    if not found:
        return None
    element = found[0].element
    try:
        value = element.GetCurrentPropertyValue(UIA_VALUE_PROPERTY_ID)
    except Exception:  # noqa: BLE001 - fall back to the Value pattern interface
        from pywinauto.uia_defines import get_elem_interface
        value = get_elem_interface(element, "Value").CurrentValue
    return str(value) if value else None


LABEL_CONTROL_TYPES = ("TabItem", "Text", "Button")


def get_screen_labels(win: WindowInfo, max_items: int = 150, budget_sec: float = 0.6) -> list[str]:
    """Visible captions of the foreground window (tab names, static text, button names)
    via UI Automation. Values typed into edit boxes are NEVER read. Best effort and
    time-boxed; the caller turns the text into a bag of words and discards it.
    UNVERIFIED on Windows until `run.bat selftest` shows a PASS for it."""
    from pywinauto.uia_element_info import UIAElementInfo
    started = time.monotonic()
    root = UIAElementInfo(win.hwnd)
    out: list[str] = []
    for ctype in LABEL_CONTROL_TYPES:
        if time.monotonic() - started > budget_sec or len(out) >= max_items:
            break
        for el in root.descendants(control_type=ctype):
            name = (el.name or "").strip()
            if 2 <= len(name) <= 40:
                out.append(name)
            if len(out) >= max_items or time.monotonic() - started > budget_sec:
                break
    return out


def get_click_target(x: int, y: int) -> tuple[str, str] | None:
    """(control type, visible NAME) of the control under a screen point, via UI Automation.
    Only the name is read, never a value. UNVERIFIED on Windows until selftest shows a PASS.
    Note: the screen may have changed a moment after the click, so a name can occasionally be wrong;
    the learning step keeps only steps that repeat across many runs."""
    from pywinauto import win32structures
    from pywinauto.uia_defines import IUIA
    from pywinauto.uia_element_info import UIAElementInfo
    el = UIAElementInfo(IUIA().iuia.ElementFromPoint(win32structures.POINT(int(x), int(y))))
    return str(el.control_type or ""), (el.name or "")


class WindowsOcr:
    """Screen-text recognition with the OCR engine built into Windows 10/11
    (Windows.Media.Ocr through the `winrt` packages). Offline, no model download.
    Needs an OCR language pack for the user's language (English is normally present).
    UNVERIFIED until `run.bat selftest` passes on the target PC."""

    def __init__(self) -> None:
        import asyncio
        from winrt.windows.media.ocr import OcrEngine
        self._engine = OcrEngine.try_create_from_user_profile_languages()
        if self._engine is None:
            raise RuntimeError("No Windows OCR language pack is installed for this user")
        self._max = int(OcrEngine.max_image_dimension)
        self._loop = asyncio.new_event_loop()

    def __call__(self, img) -> str:
        return self._loop.run_until_complete(self._recognise(img))

    async def _recognise(self, img) -> str:
        import io
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
        img = img.convert("RGB")
        longest = max(img.size)
        if longest > self._max:                       # the engine has a size limit
            ratio = self._max / longest
            img = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))))
        buf = io.BytesIO()
        img.save(buf, "BMP")
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(buf.getvalue())
        await writer.store_async()
        writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        result = await self._engine.recognize_async(bitmap)
        return result.text


class InputMonitor:
    """Counts mouse clicks and key presses using pynput.

    PRIVACY: the key callback never looks at which key was pressed.
    """

    MAX_QUEUE = 1000

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clicks: list[ClickEvent] = []
        self._keys = 0
        self._listeners: list = []

    def start(self) -> None:
        from pynput import keyboard, mouse
        ml = mouse.Listener(on_click=self._on_click)
        kl = keyboard.Listener(on_press=self._on_press)
        for lst in (ml, kl):
            lst.daemon = True
            lst.start()
            self._listeners.append(lst)

    def stop(self) -> None:
        for lst in self._listeners:
            lst.stop()
        self._listeners.clear()

    def _on_click(self, x, y, button, pressed) -> None:
        if not pressed:
            return
        with self._lock:
            if len(self._clicks) < self.MAX_QUEUE:
                self._clicks.append(ClickEvent(time.time(), int(x), int(y),
                                               getattr(button, "name", str(button))))

    def _on_press(self, _key) -> None:   # key identity intentionally ignored
        with self._lock:
            self._keys += 1

    def drain(self) -> tuple[list[ClickEvent], int]:
        with self._lock:
            clicks, keys = self._clicks, self._keys
            self._clicks, self._keys = [], 0
        return clicks, keys


def build_windows_providers() -> tuple[Providers, InputMonitor]:
    """Create providers and start the input hooks. Caller must call monitor.stop()."""
    if not IS_WINDOWS:
        raise RuntimeError("The recorder agent only runs on Windows.")
    monitor = InputMonitor()
    monitor.start()
    ocr = None
    try:
        ocr = WindowsOcr()
    except Exception:  # noqa: BLE001 - recording continues without the screen-text check
        log.warning("Windows OCR is not available; screenshots are NOT checked for card/PIN "
                    "text. Run `run.bat selftest`.", exc_info=True)
    return Providers(
        foreground=get_foreground,
        idle_seconds=get_idle_seconds,
        is_locked=is_desktop_locked,
        capture=capture_screen,
        focused_ui=get_focused_ui,
        drain_input=monitor.drain,
        ocr=ocr,
        browser_domain=get_browser_address,
        screen_labels=get_screen_labels,
        click_target=get_click_target,
    ), monitor
