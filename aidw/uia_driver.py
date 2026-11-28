"""Windows screen driver for the automation engine (UI Automation via pywinauto).

STATUS: UNVERIFIED on a real Windows machine - written against the documented pywinauto API
and tested only through the fake driver on Linux. Before trusting a workflow, always do a
dry run and then a live run with ONE data row while you watch the screen.
It finds controls by their visible NAME (label) inside the foreground window - never by
screen coordinates - and never reads values out of edit boxes.
"""
from __future__ import annotations

import re
import time

from .recorder import providers as prov

_ALIASES = {"enter": "{ENTER}", "tab": "{TAB}", "shift+tab": "+{TAB}", "esc": "{ESC}", "down": "{DOWN}",
            "up": "{UP}", "left": "{LEFT}", "right": "{RIGHT}", "ctrl+s": "^s"}
_ESCAPE = str.maketrans({c: "{" + c + "}" for c in "{}+^%~()[]"})


class UiaDriver:
    def __init__(self) -> None:
        self._hwnd = 0
        self._app = ""

    def _fg(self):
        return prov.get_foreground()

    def foreground(self) -> tuple[str, str]:
        w = self._fg()
        if w is None:
            return "", ""
        return w.process_name, w.title

    def bind(self, app: str | None = None) -> None:
        """Remember the program's window: the one in front now, or (for scheduled runs) the open
        window of the named program. Raises LookupError if the program is not open."""
        if app is None:
            w = self._fg()
            if w is None:
                raise LookupError("no window in front")
            self._hwnd, self._app = w.hwnd, w.process_name
            return
        import psutil
        from pywinauto import Desktop
        for win in Desktop(backend="uia").windows():
            try:
                name = psutil.Process(win.element_info.process_id).name()
            except Exception:  # noqa: BLE001
                continue
            if name.lower() == app.lower() and win.is_visible() and (win.window_text() or "").strip():
                self._hwnd, self._app = win.handle, name
                return
        raise LookupError(f"{app} is not open")

    def refocus(self) -> None:
        if self._hwnd:
            try:
                import ctypes
                ctypes.windll.user32.SetForegroundWindow(self._hwnd)
                time.sleep(0.3)
            except Exception:  # noqa: BLE001
                pass

    def screen_words(self) -> set[str]:
        w = self._fg()
        if w is None:
            return set()
        try:
            labels = prov.get_screen_labels(w, max_items=250, budget_sec=1.0)
        except Exception:  # noqa: BLE001
            return set()
        return {x.lower() for t in labels for x in re.findall(r"[A-Za-z]{3,}", t)}

    def _find(self, label: str, types: tuple[str, ...]):
        from pywinauto.uia_element_info import UIAElementInfo
        w = self._fg()
        if w is None:
            raise LookupError(label)
        root = UIAElementInfo(w.hwnd)
        want = label.strip().lower()
        for t in types:
            for el in root.descendants(control_type=t):
                if (el.name or "").strip().lower() == want:
                    return el
        raise LookupError(label)

    def click(self, label: str) -> None:
        from pywinauto.controls.uiawrapper import UIAWrapper
        el = self._find(label, ("Button", "MenuItem", "TabItem", "Hyperlink", "CheckBox", "ListItem"))
        UIAWrapper(el).click_input()

    def fill(self, label: str, text: str) -> None:
        from pywinauto.controls.uiawrapper import UIAWrapper
        el = self._find(label, ("Edit", "ComboBox", "Document"))
        ctl = UIAWrapper(el)
        ctl.set_focus()
        ctl.type_keys("^a{BACKSPACE}" + text.translate(_ESCAPE), with_spaces=True, set_foreground=False)

    def is_password_field(self, label: str) -> bool:
        try:
            el = self._find(label, ("Edit", "ComboBox", "Document"))
            return bool(el.element.CurrentIsPassword)
        except LookupError:
            return False
        except Exception:  # noqa: BLE001 - cannot tell: treat as unsafe
            return True

    def press(self, key: str) -> None:
        from pywinauto.keyboard import send_keys
        send_keys(_ALIASES[key])


# ------------------------------------------------------------------ inspection (Stage 8)
from dataclasses import dataclass, field  # noqa: E402

from . import privacy  # noqa: E402

_BTN = {"button", "menuitem", "tabitem", "hyperlink", "checkbox", "radiobutton"}
_FLD = {"edit", "combobox", "document"}


@dataclass
class InspectReport:
    app: str
    controls: int = 0
    fields_named: int = 0
    fields_unnamed: int = 0
    buttons_named: int = 0
    buttons_unnamed: int = 0
    password_fields: int = 0
    rejected_names: int = 0
    sample_fields: list[str] = field(default_factory=list)
    sample_buttons: list[str] = field(default_factory=list)
    verdict: str = ""
    advice: str = ""


def analyse_controls(app: str, controls: list[tuple[str, str, bool]]) -> InspectReport:
    """controls: (control type, name, is_password). Names that look like data are counted, never shown."""
    r = InspectReport(app, controls=len(controls))
    for ctype, name, is_pw in controls:
        t = (ctype or "").lower()
        if is_pw:
            r.password_fields += 1
            continue
        label = privacy.action_label(name) if name else None
        if name and label is None:
            r.rejected_names += 1
        if t in _FLD:
            if label:
                r.fields_named += 1
                if label not in r.sample_fields and len(r.sample_fields) < 8:
                    r.sample_fields.append(label)
            else:
                r.fields_unnamed += 1
        elif t in _BTN:
            if label:
                r.buttons_named += 1
                if label not in r.sample_buttons and len(r.sample_buttons) < 8:
                    r.sample_buttons.append(label)
            else:
                r.buttons_unnamed += 1
    fields = r.fields_named + r.fields_unnamed
    if r.fields_named >= 1 and r.buttons_named >= 1 and r.fields_named >= 0.7 * max(fields, 1):
        r.verdict = "GOOD"
        r.advice = "Fields and buttons have readable names, so steps can be learned and automated by name."
    elif r.fields_named + r.buttons_named >= 1:
        r.verdict = "PARTIAL"
        r.advice = ("Some controls have names, many do not. Learning will find only part of the steps; try a dry run "
                    "and ONE live row, and expect some steps to need a person.")
    else:
        r.verdict = "NOT SUITABLE"
        r.advice = ("Windows cannot see names for this program's boxes and buttons. Automating it by name will not "
                    "work. Options: a different way in (import file, database, export/import feature) - to be "
                    "examined program by program in Stage 8 follow-up.")
    return r


def inspect_text(r: InspectReport) -> str:
    return (f"Program: {r.app}\nControls seen: {r.controls}\n"
            f"Fields: {r.fields_named} with names, {r.fields_unnamed} without\n"
            f"Buttons/tabs: {r.buttons_named} with names, {r.buttons_unnamed} without\n"
            f"Password boxes: {r.password_fields} (never touched)\n"
            f"Names hidden because they look like data: {r.rejected_names}\n"
            f"Example fields: {', '.join(r.sample_fields) or '-'}\nExample buttons: {', '.join(r.sample_buttons) or '-'}\n"
            f"\nVERDICT: {r.verdict}\n{r.advice}\n"
            "(Only names were read - never values typed in boxes.)")


def read_controls(app: str, limit: int = 600) -> list[tuple[str, str, bool]]:
    """Controls of the program's open window: (type, name, is_password). Windows only; UNVERIFIED."""
    from pywinauto.uia_element_info import UIAElementInfo
    d = UiaDriver()
    d.bind(app)
    root = UIAElementInfo(d._hwnd)
    out: list[tuple[str, str, bool]] = []
    for el in root.descendants():
        t = str(el.control_type or "")
        if t.lower() not in _BTN | _FLD:
            continue
        pw = False
        try:
            pw = bool(el.element.CurrentIsPassword)
        except Exception:  # noqa: BLE001
            pass
        out.append((t, el.name or "", pw))
        if len(out) >= limit:
            break
    return out
