"""Calculator with scientific mode, live preview, history and keyboard support."""
from __future__ import annotations

import math

import flet as ft

from core import calc
from core.calc import fmt
from tools_money import Tool
from ui import Pal, card, copyable

FUNCS = ("sin(", "cos(", "tan(", "ln(", "log(", "√(")
OPS = "+−×÷^"


def _num_str(v: float, indian: bool, group=True) -> str:
    """Result formatting: integers exact, otherwise up to 10 significant digits."""
    if abs(v) >= 1e15 or (v != 0 and abs(v) < 1e-9):
        return f"{v:.8e}"
    if v == int(v):
        return fmt(v, 0, indian) if group else str(int(v))
    digits = max(0, 10 - len(str(int(abs(v)))))
    s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
    if not group:
        return s
    whole, _, frac = s.partition(".")
    neg = whole.startswith("-")
    w = fmt(abs(int(whole)), 0, indian)
    return ("-" if neg else "") + w + ("." + frac if frac else "")


class CalcTool(Tool):
    key, title, icon = "calc", "Calculator", ft.Icons.CALCULATE
    subtitle = "Basic & scientific · history"
    keywords = "calculator calc add multiply divide scientific sin cos log square root percent maths math"

    def build(self):
        self.expr = ""
        self.fresh = False            # True right after "=" (next digit starts a new calculation)
        self.sci = bool(self.app.settings.get("calc_sci"))
        self.deg = self.app.settings.get("calc_deg") is not False
        self.expr_text = ft.Text("0", size=30, weight=ft.FontWeight.W_500, color=Pal.text,
                                 text_align=ft.TextAlign.RIGHT, selectable=True)
        self.preview = ft.Text("", size=17, color=Pal.muted, text_align=ft.TextAlign.RIGHT, selectable=True)
        self.mode_txt = ft.Text("", size=11, color=Pal.gold)
        display = copyable(ft.Container(
            ft.Column([ft.Row([self.mode_txt], alignment=ft.MainAxisAlignment.START),
                       ft.Container(self.expr_text, alignment=ft.Alignment.CENTER_RIGHT),
                       ft.Container(self.preview, alignment=ft.Alignment.CENTER_RIGHT)],
                      spacing=2, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            bgcolor=Pal.surface2, border_radius=14, padding=ft.Padding.symmetric(horizontal=16, vertical=12),
        ), self._copy_value)
        self.sci_sw = ft.Switch(label="Scientific", value=self.sci, on_change=self.toggle_sci,
                                active_color=Pal.accent, label_text_style=ft.TextStyle(color=Pal.text, size=13))
        self.sci_pad = ft.Column(spacing=8, visible=self.sci)
        self.pad = ft.Column(spacing=8)
        self.hist = ft.Column(spacing=0)
        self.build_pads()
        self.render()
        self.render_history(update=False)
        return [
            card(display, ft.Row([self.sci_sw], alignment=ft.MainAxisAlignment.END), self.sci_pad, self.pad,
                 spacing=10, padding=12),
            card(self.hist, ft.Row([ft.TextButton("Clear history", icon=ft.Icons.DELETE_OUTLINE,
                                                  on_click=self.clear_history,
                                                  style=ft.ButtonStyle(color=Pal.muted))],
                                   alignment=ft.MainAxisAlignment.END),
                 title="History · tap to reuse", icon=ft.Icons.HISTORY),
        ]

    def _copy_value(self):
        """Copy the result (preview if a calculation is pending, else the display)."""
        if self.preview.value.startswith("= "):
            return self.preview.value[2:]
        return self.expr_text.value.replace("−", "-")

    # ------------------------------------------------------------ keypad
    def _btn(self, label, token=None, kind="num", height=58, size=22):
        bg, fg = {
            "num": (Pal.surface2, Pal.text),
            "op": (Pal.surface, Pal.accent),
            "fn": (Pal.surface, Pal.text),
            "clr": (Pal.surface, Pal.gold),
            "eq": (Pal.accent, Pal.on_accent),
        }[kind]
        content = (ft.Icon(ft.Icons.BACKSPACE_OUTLINED, color=fg, size=22) if label == "⌫" else
                   ft.Text(label, size=size, weight=ft.FontWeight.W_600 if kind != "num" else ft.FontWeight.W_500,
                           color=fg))
        return ft.Container(
            content,
            bgcolor=bg, border_radius=14, height=height, expand=1, alignment=ft.Alignment.CENTER,
            border=ft.Border.all(1, Pal.border), ink=True,
            on_click=lambda e, t=(token or label): self.press(t),
        )

    def build_pads(self):
        b = self._btn
        rows = [
            [b("C", kind="clr"), b("⌫", kind="clr"), b("%", kind="op"), b("÷", kind="op")],
            [b("7"), b("8"), b("9"), b("×", kind="op")],
            [b("4"), b("5"), b("6"), b("−", kind="op")],
            [b("1"), b("2"), b("3"), b("+", kind="op")],
            [b("±", kind="fn"), b("0"), b("."), b("=", kind="eq")],
        ]
        self.pad.controls = [ft.Row(r, spacing=8) for r in rows]
        h, sz = 46, 16
        self.deg_btn = b("DEG" if self.deg else "RAD", "degrad", kind="clr", height=h, size=14)
        srows = [
            [b("(", kind="fn", height=h, size=sz), b(")", kind="fn", height=h, size=sz),
             b("x²", kind="fn", height=h, size=sz), b("x^y", "^", kind="fn", height=h, size=sz),
             b("√", "√(", kind="fn", height=h, size=sz)],
            [b("sin", "sin(", kind="fn", height=h, size=sz), b("cos", "cos(", kind="fn", height=h, size=sz),
             b("tan", "tan(", kind="fn", height=h, size=sz), b("π", kind="fn", height=h, size=sz),
             b("e", kind="fn", height=h, size=sz)],
            [b("ln", "ln(", kind="fn", height=h, size=sz), b("log", "log(", kind="fn", height=h, size=sz),
             b("n!", "!", kind="fn", height=h, size=sz), b("1/x", kind="fn", height=h, size=sz),
             self.deg_btn],
        ]
        self.sci_pad.controls = [ft.Row(r, spacing=8) for r in srows]

    def toggle_sci(self, e):
        self.sci = bool(self.sci_sw.value)
        self.app.settings.set("calc_sci", self.sci)
        self.sci_pad.visible = self.sci
        self.render()

    # ------------------------------------------------------------ input
    def press(self, t):
        ex = self.expr
        if t == "C":
            ex, self.fresh = "", False
        elif t == "⌫":
            self.fresh = False
            for f in FUNCS:
                if ex.endswith(f):
                    ex = ex[: -len(f)]
                    break
            else:
                ex = ex[:-1]
        elif t == "=":
            self.evaluate()
            return
        elif t == "degrad":
            self.deg = not self.deg
            self.app.settings.set("calc_deg", self.deg)
            self.deg_btn.content.value = "DEG" if self.deg else "RAD"
        elif t == "±":
            if ex:
                ex = ex[1:] if ex.startswith("−") and "(" not in ex else f"−({ex})" if any(c in ex[1:] for c in OPS) else "−" + ex
            self.fresh = False
        elif t == "x²":
            ex = (ex + "^2") if ex else ex
            self.fresh = False
        elif t == "1/x":
            ex = f"1÷({ex})" if ex else ex
            self.fresh = False
        else:
            starts_value = t[0].isdigit() or t in (".", "π", "e", "(") or t in FUNCS
            if self.fresh and starts_value:
                ex = ""
            self.fresh = False
            if t in OPS and ex and ex[-1] in OPS and not (t == "−" and ex[-1] in "×÷^"):
                ex = ex[:-1] + t          # replace the previous operator
            elif t in "×÷^%" and not ex:
                pass
            elif t == "." and ex:
                tail = ex
                for c in OPS + "()":
                    tail = tail.split(c)[-1]
                if "." not in tail:
                    ex += t
            else:
                ex += "0." if (t == "." and (not ex or not ex[-1].isdigit())) else t
        self.expr = ex[:120]
        self.render()

    def evaluate(self):
        if not self.expr:
            return
        ex = self.expr + ")" * max(0, self.expr.count("(") - self.expr.count(")"))
        try:
            v = calc.safe_eval(ex, degrees=self.deg)
        except Exception:
            self.preview.value = "Can't calculate that"
            self.upd()
            return
        res = _num_str(v, self.ind, group=False)
        hist = list(self.app.settings.get("calc_history") or [])
        hist.insert(0, [ex, res])
        self.app.settings.set("calc_history", hist[:30])
        self._share = f"{ex} = {_num_str(v, self.ind)}"
        self.expr = res.replace("-", "−")
        self.fresh = True
        self.render()
        self.render_history()

    def render(self):
        self.expr_text.value = self.expr or "0"
        self.expr_text.size = 30 if len(self.expr) < 14 else 24 if len(self.expr) < 24 else 19
        self.mode_txt.value = ("DEG" if self.deg else "RAD") if self.sci else ""
        self.preview.value = ""
        if self.expr and not self.fresh:
            ex = self.expr + ")" * max(0, self.expr.count("(") - self.expr.count(")"))
            try:
                v = calc.safe_eval(ex, degrees=self.deg)
                if any(c in self.expr for c in OPS + "%!(") or any(f in self.expr for f in FUNCS):
                    self.preview.value = "= " + _num_str(v, self.ind)
            except Exception:
                pass
        elif self.fresh:
            try:
                self.preview.value = "= " + _num_str(float(self.expr.replace("−", "-")), self.ind)
            except ValueError:
                pass
        self.upd()

    # ------------------------------------------------------------ history
    def render_history(self, update=True):
        hist = self.app.settings.get("calc_history") or []
        if not hist:
            self.hist.controls = [ft.Text("Your calculations will appear here.", size=12.5, color=Pal.muted)]
        else:
            rows = []
            for ex, res in hist:
                try:
                    shown = _num_str(float(res), self.ind)
                except ValueError:
                    shown = res
                rows.append(ft.Container(
                    ft.Column([ft.Text(ex, size=12.5, color=Pal.muted, text_align=ft.TextAlign.RIGHT),
                               ft.Text("= " + shown, size=16, color=Pal.text, weight=ft.FontWeight.W_600,
                                       text_align=ft.TextAlign.RIGHT)],
                              spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                    padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    border=ft.Border.only(bottom=ft.BorderSide(0.5, Pal.border)),
                    on_click=lambda e, r=res: self.reuse(r), ink=True,
                ))
            self.hist.controls = rows
        if update:
            self.upd()

    def reuse(self, res):
        r = res.replace("-", "−")
        if self.expr and not self.fresh and self.expr[-1] in OPS + "(":
            self.expr += r
        else:
            self.expr = r
        self.fresh = False
        self.render()

    def clear_history(self, e):
        self.app.settings.set("calc_history", [])
        self.render_history()

    def share_text(self):
        return self._share

    # ------------------------------------------------------------ keyboard (desktop)
    KEYMAP = {
        "Enter": "=", "Numpad Enter": "=", "=": "=", "Equal": "=",
        "Backspace": "⌫", "Delete": "C", "Escape": "C",
        "Numpad Add": "+", "+": "+", "Numpad Subtract": "−", "-": "−", "Minus": "−",
        "Numpad Multiply": "×", "*": "×", "Numpad Divide": "÷", "/": "÷", "Slash": "÷",
        "Numpad Decimal": ".", ".": ".", "Period": ".", "(": "(", ")": ")", "%": "%", "^": "^",
    }
    SHIFTED = {"8": "×", "=": "+", "Equal": "+", "9": "(", "0": ")", "5": "%", "6": "^", "1": "!"}

    def on_key(self, e):
        k = e.key or ""
        if e.ctrl or e.alt or e.meta:
            return
        if e.shift and k in self.SHIFTED:
            self.press(self.SHIFTED[k])
            return
        if k.startswith("Numpad ") and k[-1:].isdigit():
            k = k[-1]
        if len(k) == 1 and k.isdigit():
            self.press(k)
        elif k in self.KEYMAP:
            self.press(self.KEYMAP[k])
