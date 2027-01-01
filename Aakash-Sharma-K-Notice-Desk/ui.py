"""Look and feel, after www.ca-asbg.com: white, airy, one accent. No business logic here."""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont, ttk

import customtkinter as ctk

BG, CARD, LINE = "#F8FAFD", "#FFFFFF", "#E8ECF3"
TEXT, MUTED = "#2B303B", "#6B7280"
BLUE, BLUE_DARK, SOFT, SOFT_HOVER = "#3C83F6", "#2563EB", "#EEF4FF", "#E2ECFE"
GREEN, GREEN_DARK, NAVY, NAVY_DARK = "#43A55B", "#37904D", "#1B1F4B", "#11143A"
RED = "#DC2626"
_family = {}


def _fonts(widget=None):
    if not _family:
        names = set(tkfont.families(widget))
        body = next((n for n in ("Inter", "Segoe UI Variable Text", "Segoe UI", "DejaVu Sans") if n in names), "Segoe UI")
        # the site's heading font travels with the app (fonts folder)
        folder = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "fonts"
        loaded = "Poppins" in names
        if not loaded and sys.platform == "win32" and (folder / "Poppins-Bold.ttf").exists():
            loaded = all(ctk.FontManager.load_font(str(folder / f"Poppins-{w}.ttf")) for w in ("Regular", "Bold"))
        _family.update(body=body, head="Poppins" if loaded else body)
    return _family


def family(widget=None):
    return _fonts(widget)["body"]


def font(size=13, weight="normal"):
    """Body text for CustomTkinter widgets."""
    return ctk.CTkFont(family=family(), size=size, weight=weight)


def head(size=13, weight="bold"):
    """Headings, numbers and buttons."""
    return ctk.CTkFont(family=_fonts()["head"], size=size, weight=weight)


def wheel(win):
    """Wheel and touchpad scrolling for whatever is under the pointer.

    A touchpad sends many small steps. The standard widgets round these away, so
    the steps are added up here and passed on once they make a whole unit.
    """
    for name in ("Treeview", "Text", "Listbox"):
        win.unbind_class(name, "<MouseWheel>")
    ctk.CTkScrollableFrame._mouse_wheel_all = lambda self, event: None  # handled below
    left = {}

    def under(event):
        """The widget under the pointer, then its parents."""
        try:
            widget = win.winfo_containing(event.x_root, event.y_root)
        except (KeyError, TypeError, tk.TclError):
            return
        while widget is not None:
            yield widget
            widget = widget.master

    def swipe(event):
        """Touchpads on Tk 9 (Python 3.15). Tables and text boxes handle this themselves; pages do not."""
        low = event.delta & 0xFFFF  # the vertical movement is packed in the lower half
        down = low if low < 0x8000 else low - 0x10000
        for widget in under(event):
            kind = widget.winfo_class()
            if kind in ("Treeview", "Text", "Listbox"):
                return
            if kind == "Canvas" and str(widget.cget("scrollregion")) and tuple(widget.yview()) != (0.0, 1.0):
                widget.configure(yscrollincrement=1)
                if down:
                    widget.yview_scroll(int(-down * 2), "units")
                return

    def scroll(event):
        for widget in under(event):
            kind = widget.winfo_class()
            page = kind == "Canvas" and bool(str(widget.cget("scrollregion")))
            if (page or kind in ("Treeview", "Text", "Listbox")) and tuple(widget.yview()) != (0.0, 1.0):
                size = 2 if page else 40  # wheel delta per pixel of a page, or per line of a list
                if page:
                    widget.configure(yscrollincrement=1)
                total = left.get(str(widget), 0) - event.delta / size
                units = int(total)
                left[str(widget)] = total - units
                if units:
                    widget.yview_scroll(units, "units")
                return

    win.bind_all("<MouseWheel>", scroll)
    if tk.TkVersion >= 9:
        win.bind_all("<TouchpadScroll>", swipe)


def apply(win):
    """Style the standard widgets used in tables and pop-ups."""
    ctk.set_appearance_mode("light")
    wheel(win)
    # Windows display scaling: CustomTkinter enlarges its own widgets, but menus, tables and
    # pop-ups are standard Tk and would stay small unless Tk is given the same factor.
    scale = ctk.ScalingTracker.get_window_scaling(win)
    win.tk.call("tk", "scaling", scale * 96 / 72)
    name = family(win)
    style = ttk.Style(win)
    style.theme_use("clam")
    style.configure("Treeview", rowheight=int(44 * scale), font=(name, 10), borderwidth=0, relief="flat",
                    background=CARD, fieldbackground=CARD, foreground=TEXT)
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Treeview.Heading", background=CARD, foreground=MUTED, font=(name, 9, "bold"),
                    relief="flat", borderwidth=0, padding=(int(6 * scale), int(10 * scale)))
    style.map("Treeview.Heading", background=[("active", BG)])
    style.map("Treeview", background=[("selected", SOFT_HOVER)], foreground=[("selected", TEXT)])
    style.configure("TEntry", padding=int(8 * scale), fieldbackground=CARD, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE)
    style.map("TEntry", bordercolor=[("focus", BLUE)], lightcolor=[("focus", BLUE)])
    style.configure("TButton", padding=(int(16 * scale), int(7 * scale)), font=(name, 10), background=SOFT,
                    bordercolor=SOFT, lightcolor=SOFT, darkcolor=SOFT, foreground=BLUE_DARK, focuscolor=SOFT)
    style.map("TButton", background=[("active", SOFT_HOVER)])
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT, font=(name, 10))


def button(parent, text, command, kind="primary", **extra):
    fill, hover, ink, edge = {
        "primary": (BLUE, BLUE_DARK, "white", BLUE), "success": (GREEN, GREEN_DARK, "white", GREEN),
        "navy": (NAVY, NAVY_DARK, "white", NAVY), "soft": (CARD, SOFT, TEXT, LINE),
        "link": (CARD, SOFT, TEXT, CARD)}[kind]
    options = dict(fg_color=fill, hover_color=hover, text_color=ink, border_color=edge, border_width=1,
                   corner_radius=10, height=40, width=40, font=head(13))
    options.update(extra)
    return ctk.CTkButton(parent, text=text, command=command, **options)


def card(parent, **extra):
    options = dict(fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
    options.update(extra)
    return ctk.CTkFrame(parent, **options)


def heading(parent, plain, accent, subtitle=""):
    """Large page title, second word in blue. Returns the block and the subtitle label."""
    block = ctk.CTkFrame(parent, fg_color="transparent")
    line = ctk.CTkFrame(block, fg_color="transparent")
    line.pack(anchor="w")
    for words, colour in ((plain + " ", TEXT), (accent, BLUE)):
        ctk.CTkLabel(line, text=words, font=head(30), text_color=colour, height=40).pack(side="left")
    note = ctk.CTkLabel(block, text=subtitle, font=font(13), text_color=MUTED, height=20)
    note.pack(anchor="w")
    return block, note


def table(parent, columns, height=6):
    """columns: (key, heading, width, anchor). Returns (card, tree)."""
    holder = card(parent)
    scale = max(1.0, holder.winfo_fpixels("1i") / 96)
    tree = ttk.Treeview(holder, columns=[c[0] for c in columns], show="headings", height=height)
    for key, title, width, anchor in columns:
        tree.heading(key, text=title, anchor=anchor)
        tree.column(key, width=int(width * scale), minwidth=int(60 * scale), anchor=anchor)
    bar = ctk.CTkScrollbar(holder, command=tree.yview, width=12, button_color=LINE, button_hover_color="#D3DAE6")
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y", padx=(0, 6), pady=14)
    tree.pack(side="left", fill="both", expand=True, padx=(18, 4), pady=10)
    return holder, tree


def stats(parent, items, selected, pick):
    """Clickable number cards. items: (name, count, colour); only an overdue count is coloured."""
    for child in parent.winfo_children():
        child.destroy()
    for i, (name, count, colour) in enumerate(items):
        chosen = name == selected
        fill = SOFT if chosen else CARD
        box = card(parent, fg_color=fill, border_color=BLUE if chosen else LINE, cursor="hand2")
        box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0 if i == len(items) - 1 else 8))
        parent.grid_columnconfigure(i, weight=1, uniform="stat")
        ink = RED if colour == RED and count else BLUE
        number = ctk.CTkLabel(box, text=str(count), font=head(28), text_color=ink, anchor="w", height=38)
        number.pack(fill="x", padx=20, pady=(14, 0))
        label = ctk.CTkLabel(box, text=name, font=font(12), text_color=MUTED, anchor="w", height=18)
        label.pack(fill="x", padx=20, pady=(0, 14))
        for part in (box, number, label):
            part.bind("<Button-1>", lambda e, n=name: pick(n))


def menu(anchor, entries):
    """Drop-down under a button. entries: (label, command) or None for a divider."""
    popup = tk.Menu(anchor, tearoff=0, bg=CARD, fg=TEXT, activebackground=SOFT, activeforeground=TEXT,
                    bd=1, relief="solid", font=(family(), 11))
    for entry in entries:
        if entry is None:
            popup.add_separator()
        else:
            popup.add_command(label="   " + entry[0] + "        ", command=entry[1])
    return popup
