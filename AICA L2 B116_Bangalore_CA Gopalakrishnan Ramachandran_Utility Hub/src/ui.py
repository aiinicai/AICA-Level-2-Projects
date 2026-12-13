"""Brand palette and reusable widgets."""
from __future__ import annotations

import flet as ft

# Brand colours sampled from the GR logo (orange & green intentionally excluded)
NAVY_DEEP = "#0B1D36"
NAVY = "#15305A"
NAVY_MID = "#1C3A66"
NAVY_LIGHT = "#2B4A78"
CREAM = "#E3D6B4"
CREAM_SOFT = "#F4EEDD"
GOLD_GREY = "#9A937A"


class Pal:
    """Active palette; switched by App.set_theme()."""
    dark = True
    bg = NAVY_DEEP
    surface = "#12294B"
    surface2 = NAVY_MID
    border = NAVY_LIGHT
    text = CREAM_SOFT
    muted = "#A9B4C6"
    accent = CREAM
    on_accent = NAVY_DEEP
    gold = GOLD_GREY
    good = "#CFE3D0"   # used only as subtle text tint, not a brand colour
    bad = "#F2B8B5"

    @classmethod
    def use(cls, dark: bool):
        cls.dark = dark
        if dark:
            cls.bg, cls.surface, cls.surface2, cls.border = NAVY_DEEP, "#12294B", NAVY_MID, NAVY_LIGHT
            cls.text, cls.muted, cls.accent, cls.on_accent = CREAM_SOFT, "#A9B4C6", CREAM, NAVY_DEEP
            cls.gold, cls.bad = GOLD_GREY, "#F2B8B5"
        else:
            cls.bg, cls.surface, cls.surface2, cls.border = "#F6F2E7", "#FFFFFF", "#EEE6D2", "#DDD3BA"
            cls.text, cls.muted, cls.accent, cls.on_accent = NAVY_DEEP, "#5B6B82", NAVY, CREAM_SOFT
            cls.gold, cls.bad = "#7D7560", "#B3261E"


def theme(dark: bool) -> ft.Theme:
    Pal.use(dark)
    cs = ft.ColorScheme(
        primary=Pal.accent, on_primary=Pal.on_accent,
        primary_container=Pal.surface2, on_primary_container=Pal.text,
        secondary=Pal.gold, on_secondary=Pal.on_accent,
        secondary_container=Pal.surface2, on_secondary_container=Pal.text,
        surface=Pal.surface, on_surface=Pal.text, on_surface_variant=Pal.muted,
        surface_container=Pal.surface, surface_container_low=Pal.surface,
        surface_container_high=Pal.surface2, surface_container_highest=Pal.surface2,
        outline=Pal.border, outline_variant=Pal.border,
        error=Pal.bad,
    )
    return ft.Theme(color_scheme=cs, use_material3=True, scaffold_bgcolor=Pal.bg)

# ---------------------------------------------------------------- tap-to-copy

COPY_HANDLER = None   # set by the App: function(text) that copies and shows a toast


def copy_text(text):
    """Copy a result to the clipboard (ignored for empty placeholders)."""
    text = (text or "").strip()
    if COPY_HANDLER and text and text not in ("—", "0") and not text.startswith("Enter "):
        COPY_HANDLER(text)


def copyable(control, getter, col=None):
    """Wrap any control so tapping it copies getter()."""
    c = ft.Container(control, on_click=lambda e: copy_text(getter()), tooltip="Tap to copy", ink=True,
                     border_radius=8)
    if col is not None:
        c.col = col
    return c

# ---------------------------------------------------------------- widgets


def _border():
    """Rounded outline: brand border normally, cream/navy accent when focused."""
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(1, Pal.border)),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(2, Pal.accent)),
    }


def label(text, size=12, color=None, weight=None):
    return ft.Text(text, size=size, color=color or Pal.muted, weight=weight)


def num_field(lbl, value="", on_change=None, suffix=None, prefix=None, expand=True, hint=None, col=None):
    tf = ft.TextField(
        label=lbl, value=str(value), on_change=on_change,
        keyboard_type=ft.KeyboardType.NUMBER, expand=expand,
        suffix=suffix, prefix=prefix, hint_text=hint,
        border=_border(),
        filled=True, fill_color=Pal.surface2, text_size=16, dense=True,
        color=Pal.text, label_style=ft.TextStyle(color=Pal.muted),
        cursor_color=Pal.accent,
    )
    if col is not None:
        tf.col = col
    return tf


def text_field(lbl, value="", on_change=None, expand=True, hint=None):
    return ft.TextField(
        label=lbl, value=value, on_change=on_change, expand=expand, hint_text=hint,
        border=_border(),
        filled=True, fill_color=Pal.surface2, dense=True, color=Pal.text,
        label_style=ft.TextStyle(color=Pal.muted), cursor_color=Pal.accent,
    )


def dropdown(lbl, options, value, on_select=None, expand=True, searchable=False, col=None, width=None):
    """options: list of (key, text)."""
    dd = ft.Dropdown(
        label=lbl, value=value, on_select=on_select, expand=expand if width is None else None,
        width=width,
        options=[ft.DropdownOption(key=k, text=t) for k, t in options],
        editable=searchable, enable_filter=searchable, menu_height=380,
        border=_border(),
        filled=True, fill_color=Pal.surface2, text_size=15, color=Pal.text,
        label_style=ft.TextStyle(color=Pal.muted), bgcolor=Pal.surface,
    )
    if col is not None:
        dd.col = col
    return dd


def segmented(options, selected, on_change):
    """options: list of (key, label). Single-select."""
    return ft.SegmentedButton(
        segments=[ft.Segment(value=k, label=ft.Text(t, size=13)) for k, t in options],
        selected=[selected], on_change=on_change, show_selected_icon=False,
        allow_empty_selection=False, allow_multiple_selection=False,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.SELECTED: Pal.accent, ft.ControlState.DEFAULT: Pal.surface2},
            color={ft.ControlState.SELECTED: Pal.on_accent, ft.ControlState.DEFAULT: Pal.text},
            side=ft.BorderSide(1, Pal.border),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        ),
    )


def seg_value(e):
    sel = e.control.selected
    return list(sel)[0] if sel else None


def card(*controls, title=None, icon=None, spacing=12, padding=16):
    items = []
    if title:
        head = [ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=Pal.text)]
        if icon:
            head.insert(0, ft.Icon(icon, size=18, color=Pal.accent))
        items.append(ft.Row(head, spacing=8))
    items.extend(controls)
    return ft.Container(
        content=ft.Column(items, spacing=spacing, tight=True),
        bgcolor=Pal.surface, border=ft.Border.all(1, Pal.border),
        border_radius=16, padding=padding,
    )


class Stat:
    """A label + value tile whose value can be updated."""

    def __init__(self, lbl, big=False, col=None):
        self.value = ft.Text("—", size=26 if big else 18, weight=ft.FontWeight.BOLD,
                             color=Pal.accent if big else Pal.text, selectable=True)
        self.sub = ft.Text("", size=12, color=Pal.muted, visible=False)
        self.lbl = ft.Text(lbl, size=12, color=Pal.muted)
        self.control = ft.Container(
            content=ft.Column([self.lbl, self.value, self.sub], spacing=2, tight=True),
            bgcolor=Pal.surface2, border_radius=12, padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            col=col if col is not None else {"xs": 12, "sm": 6},
            on_click=lambda e: copy_text(self.value.value), tooltip="Tap to copy", ink=True,
        )

    def set(self, v, sub=None, label_text=None):
        self.value.value = v
        if label_text is not None:
            self.lbl.value = label_text
        self.sub.value = sub or ""
        self.sub.visible = bool(sub)


def note(text, icon=ft.Icons.INFO_OUTLINE):
    return ft.Row([ft.Icon(icon, size=14, color=Pal.muted),
                   ft.Text(text, size=11.5, color=Pal.muted, expand=True)],
                  spacing=6, vertical_alignment=ft.CrossAxisAlignment.START)


def table(headers, rows, numeric_from=1):
    """Simple striped table built from Rows (works well on narrow phones)."""
    def row(cells, head=False, stripe=False):
        return ft.Container(
            content=ft.Row([
                ft.Text(c, size=12.5, expand=1 if i else 1,
                        weight=ft.FontWeight.W_600 if head else None,
                        color=Pal.muted if head else Pal.text,
                        text_align=ft.TextAlign.RIGHT if i >= numeric_from else ft.TextAlign.LEFT)
                for i, c in enumerate(cells)]),
            bgcolor=Pal.surface2 if stripe else None,
            padding=ft.Padding.symmetric(horizontal=8, vertical=6), border_radius=6,
        )
    return ft.Column([row(headers, head=True)] +
                     [row(r, stripe=i % 2 == 0) for i, r in enumerate(rows)], spacing=0)


def split_bar(a, b, a_label, b_label):
    """Horizontal two-part bar (e.g. principal vs interest)."""
    total = a + b
    if total <= 0:
        return ft.Container()
    pa = max(1, int(round(a / total * 1000)))
    pb = max(1, 1000 - pa)
    return ft.Column([
        ft.Container(
            content=ft.Row([
                ft.Container(bgcolor=Pal.accent, expand=pa, height=14),
                ft.Container(bgcolor=Pal.gold, expand=pb, height=14),
            ], spacing=0),
            border_radius=7, clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ),
        ft.Row([
            ft.Row([ft.Container(width=10, height=10, bgcolor=Pal.accent, border_radius=5),
                    ft.Text(f"{a_label} {a / total * 100:.1f}%", size=12, color=Pal.muted)], spacing=6),
            ft.Row([ft.Container(width=10, height=10, bgcolor=Pal.gold, border_radius=5),
                    ft.Text(f"{b_label} {b / total * 100:.1f}%", size=12, color=Pal.muted)], spacing=6),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    ], spacing=6)


def resp(*controls, spacing=10):
    return ft.ResponsiveRow(list(controls), spacing=spacing, run_spacing=spacing)


# ---------------------------------------------------------------- sliders & charts

class SliderField:
    """A number box with a slider underneath; both stay in sync.

    Behaves like a TextField for the tools: `.value`, `.visible`, `.control`.
    The box accepts any value; the slider simply clamps to its range.
    """

    def __init__(self, lbl, value, vmin, vmax, step, on_change, prefix=None, suffix=None,
                 col=None, decimals=0):
        self._cb = on_change
        self.vmin, self.vmax, self.step, self.decimals = vmin, vmax, step, decimals
        self.tf = num_field(lbl, value, self._typed, prefix=prefix, suffix=suffix)
        self.sl = ft.Slider(min=vmin, max=vmax,
                            value=self._clamp(value), on_change=self._slid,
                            active_color=Pal.accent, inactive_color=Pal.border,
                            thumb_color=Pal.accent, padding=ft.Padding.symmetric(horizontal=4, vertical=0))
        self.control = ft.Column([self.tf, self.sl], spacing=0, tight=True,
                                 col=col if col is not None else {"xs": 12, "sm": 6})

    def _clamp(self, v):
        try:
            v = float(str(v).replace(",", ""))
        except ValueError:
            return self.vmin
        return min(self.vmax, max(self.vmin, v))

    def _typed(self, e):
        self.sl.value = self._clamp(self.tf.value)
        self._cb(e)

    def _slid(self, e):
        v = round(round(float(self.sl.value) / self.step) * self.step, 6)
        self.tf.value = (f"{v:.{self.decimals}f}" if self.decimals else str(int(round(v))))
        self._cb(e)

    @property
    def value(self):
        return self.tf.value

    @value.setter
    def value(self, v):
        self.tf.value = str(v)
        self.sl.value = self._clamp(v)

    @property
    def visible(self):
        return self.control.visible

    @visible.setter
    def visible(self, v):
        self.control.visible = v


def bar_chart(bars, a_label, b_label, height=150, fmt_value=None):
    """Stacked bar chart drawn with containers (no extra packages needed).

    bars: list of (label, a, b) - a drawn at the bottom (accent), b on top (gold).
    """
    if not bars:
        return ft.Container()
    peak = max(a + b for _, a, b in bars) or 1
    n = len(bars)
    every = max(1, n // 8)
    cols = []
    for i, (lab, a, b) in enumerate(bars):
        ha = max(0.0, a / peak * height)
        hb = max(0.0, b / peak * height)
        tip = f"{lab}: {fmt_value(a + b) if fmt_value else round(a + b)}"
        cols.append(ft.Column([
            ft.Container(expand=True),
            ft.Container(bgcolor=Pal.gold, height=hb, border_radius=ft.BorderRadius.only(top_left=3, top_right=3)
                         if hb > 1 else None, tooltip=tip),
            ft.Container(bgcolor=Pal.accent, height=ha, tooltip=tip,
                         border_radius=ft.BorderRadius.only(top_left=3, top_right=3) if hb <= 1 else None),
            ft.Text(lab if (i % every == 0 or i == n - 1) else "", size=9.5, color=Pal.muted,
                    text_align=ft.TextAlign.CENTER, no_wrap=True),
        ], spacing=1, expand=True, height=height + 16,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
    legend = ft.Row([
        ft.Row([ft.Container(width=10, height=10, bgcolor=Pal.accent, border_radius=5),
                ft.Text(a_label, size=12, color=Pal.muted)], spacing=6),
        ft.Row([ft.Container(width=10, height=10, bgcolor=Pal.gold, border_radius=5),
                ft.Text(b_label, size=12, color=Pal.muted)], spacing=6),
    ], spacing=18)
    return ft.Column([ft.Row(cols, spacing=3 if n < 25 else 1, height=height + 16,
                             vertical_alignment=ft.CrossAxisAlignment.END), legend], spacing=8)


def donut(a, b, a_label, b_label, center_top="", center_bottom="", size=150):
    """Two-part donut (a = accent share, b = gold share)."""
    total = a + b
    if total <= 0:
        return ft.Container()
    share = a / total
    ring = ft.Stack([
        ft.ProgressRing(value=share, stroke_width=18, color=Pal.accent, bgcolor=Pal.gold,
                        width=size, height=size, stroke_cap=ft.StrokeCap.BUTT),
        ft.Container(ft.Column([ft.Text(center_top, size=12, color=Pal.muted, text_align=ft.TextAlign.CENTER),
                                ft.Text(center_bottom, size=15, weight=ft.FontWeight.BOLD, color=Pal.text,
                                        text_align=ft.TextAlign.CENTER)],
                               spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                     width=size, height=size, alignment=ft.Alignment.CENTER),
    ], width=size, height=size)
    legend = ft.Column([
        ft.Row([ft.Container(width=12, height=12, bgcolor=Pal.accent, border_radius=6),
                ft.Column([ft.Text(a_label, size=12, color=Pal.muted),
                           ft.Text(f"{share * 100:.1f}%", size=15, weight=ft.FontWeight.W_600, color=Pal.text)],
                          spacing=0)], spacing=8),
        ft.Row([ft.Container(width=12, height=12, bgcolor=Pal.gold, border_radius=6),
                ft.Column([ft.Text(b_label, size=12, color=Pal.muted),
                           ft.Text(f"{(1 - share) * 100:.1f}%", size=15, weight=ft.FontWeight.W_600,
                                   color=Pal.text)], spacing=0)], spacing=8),
    ], spacing=14)
    return ft.Row([ring, legend], spacing=24, alignment=ft.MainAxisAlignment.CENTER,
                  vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
