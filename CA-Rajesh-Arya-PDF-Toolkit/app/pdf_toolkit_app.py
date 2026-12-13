#!/usr/bin/env python3
"""
PDF Toolkit 2 - modern desktop app (built for macOS; also runs on Windows / Linux).

    Merge  ·  Split  ·  Redact (true, permanent)  ·  Compress  ·  PDF -> Excel

Everything runs locally on this computer; no file is uploaded anywhere.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import sys
import threading
import traceback
import warnings
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
IS_MAC = sys.platform == "darwin"
APP_NAME = "PDF Toolkit"
VERSION = "2.1.1"


def mac_set_app_name(name: str) -> None:
    """Show the app's own name (not 'Python') in the macOS menu bar.
    Must run before the first Tk window is created."""
    if not IS_MAC:
        return
    try:
        import ctypes
        import ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        send = objc.objc_msgSend

        def call(obj, sel, *args, restype=ctypes.c_void_p):
            send.restype = restype
            send.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [
                ctypes.c_char_p if isinstance(a, bytes) else ctypes.c_void_p for a in args]
            return send(obj, objc.sel_registerName(sel), *args)

        ns_string = objc.objc_getClass(b"NSString")
        info = call(call(objc.objc_getClass(b"NSBundle"), b"mainBundle"), b"infoDictionary")
        if info and call(info, b"isKindOfClass:", objc.objc_getClass(b"NSMutableDictionary"),
                         restype=ctypes.c_bool):
            value = call(ns_string, b"stringWithUTF8String:", name.encode())
            for key in (b"CFBundleName", b"CFBundleDisplayName"):
                call(info, b"setObject:forKey:", value, call(ns_string, b"stringWithUTF8String:", key))
    except Exception:
        pass


import customtkinter as ctk  # noqa: E402
import pymupdf  # noqa: E402

sys.path.insert(0, str(HERE))
import pdf_engine as E  # noqa: E402

warnings.filterwarnings("ignore", message=r"(?s).*Given image is not CTkImage")

# --------------------------------------------------------------------------
# Design system  (light, dark)
# --------------------------------------------------------------------------
C = {
    "bg": ("#F3F5FA", "#090D16"),
    "sidebar": ("#FFFFFF", "#0C1220"),
    "card": ("#FFFFFF", "#111A2B"),
    "card2": ("#F1F4F9", "#0D1524"),
    "border": ("#E2E8F0", "#1E2A41"),
    "text": ("#0F172A", "#E7EDF7"),
    "muted": ("#64748B", "#8391AA"),
    "accent": ("#0891B2", "#22D3EE"),
    "accent_hover": ("#0E7490", "#06B6D4"),
    "on_accent": ("#FFFFFF", "#031219"),
    "nav_hover": ("#EEF2F7", "#141E33"),
    "nav_active": ("#E3F6FA", "#0F2438"),
    "input": ("#F8FAFC", "#0A1220"),
    "success": ("#16A34A", "#34D399"),
    "warning": ("#D97706", "#FBBF24"),
    "danger": ("#DC2626", "#F87171"),
}
PAD = 18
PDF_TYPES = [("PDF files", "*.pdf")]
MERGE_TYPES = [("PDFs and images", "*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif"),
               ("PDF files", "*.pdf"), ("Images", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif")]


def short(text: str, limit: int = 58) -> str:
    return text if len(text) <= limit else text[: limit - 22] + "…" + text[-20:]


def open_path(path: str) -> None:
    try:
        if IS_MAC:
            subprocess.Popen(["open", path])
        elif sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror(APP_NAME, f"Could not open:\n{path}\n\n{exc}")


def reveal(path: str) -> None:
    if IS_MAC and os.path.isfile(path):
        subprocess.Popen(["open", "-R", path])
    else:
        open_path(path if os.path.isdir(path) else str(Path(path).parent))


def unique_folder(path: Path) -> Path:
    if not path.exists():
        return path
    k = 2
    while Path(f"{path} ({k})").exists():
        k += 1
    return Path(f"{path} ({k})")


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------
def fonts_of(widget) -> dict:
    top = widget.winfo_toplevel()
    return getattr(top, "fonts", None) or top.app.fonts


class Card(ctk.CTkFrame):
    def __init__(self, master, title: str | None = None, subtitle: str | None = None, wrap: int = 560, **kw):
        super().__init__(master, fg_color=C["card"], corner_radius=16, border_width=1,
                         border_color=C["border"], **kw)
        self.body = self
        if title:
            fonts = fonts_of(master)
            ctk.CTkLabel(self, text=title, font=fonts["h3"], text_color=C["text"],
                         anchor="w").pack(fill="x", padx=PAD, pady=(14, 0 if subtitle else 8))
            if subtitle:
                ctk.CTkLabel(self, text=subtitle, font=fonts["small"], text_color=C["muted"],
                             anchor="w", justify="left", wraplength=wrap).pack(fill="x", padx=PAD, pady=(0, 8))


def primary_button(master, text, command, width=200):
    fonts = fonts_of(master)
    return ctk.CTkButton(master, text=text, command=command, width=width, height=46, corner_radius=12,
                         fg_color=C["accent"], hover_color=C["accent_hover"], text_color=C["on_accent"],
                         font=fonts["button"])


def secondary_button(master, text, command, width=110, height=34):
    fonts = fonts_of(master)
    return ctk.CTkButton(master, text=text, command=command, width=width, height=height, corner_radius=10,
                         fg_color=C["card2"], hover_color=C["nav_hover"], text_color=C["text"],
                         border_width=1, border_color=C["border"], font=fonts["body"])


def switch(master, text, variable):
    return ctk.CTkSwitch(master, text=text, variable=variable, onvalue=True, offvalue=False,
                         progress_color=C["accent"], font=fonts_of(master)["body"], text_color=C["text"],
                         switch_width=40, switch_height=20)


def segmented(master, values, variable, command=None):
    return ctk.CTkSegmentedButton(master, values=values, variable=variable, command=command, height=34,
                                  corner_radius=10, font=fonts_of(master)["body"],
                                  fg_color=C["card2"], unselected_color=C["card2"],
                                  unselected_hover_color=C["nav_hover"], selected_color=C["accent"],
                                  selected_hover_color=C["accent_hover"],
                                  text_color=(C["text"][0], C["text"][1]))


class FilePicker(ctk.CTkFrame):
    """A clickable card that holds one chosen PDF."""

    def __init__(self, master, app: "App", on_change=None):
        super().__init__(master, fg_color=C["card"], corner_radius=16, border_width=1, border_color=C["border"])
        self.app, self.on_change, self.path = app, on_change, ""
        hint = ("Click Browse — or drop a PDF onto the PDF Toolkit icon in the Dock"
                if IS_MAC else "Click Browse to choose a file")
        self.icon = ctk.CTkLabel(self, text="", image=app.images["doc_accent"], width=44)
        self.icon.grid(row=0, column=0, rowspan=2, padx=(PAD, 10), pady=14)
        self.title = ctk.CTkLabel(self, text="Choose a PDF", font=app.fonts["h3"], text_color=C["text"], anchor="w")
        self.title.grid(row=0, column=1, sticky="sw", pady=(14, 0))
        self.detail = ctk.CTkLabel(self, text=hint, font=app.fonts["small"], text_color=C["muted"], anchor="w")
        self.detail.grid(row=1, column=1, sticky="nw", pady=(0, 14))
        secondary_button(self, "Browse…", self.choose, width=100).grid(row=0, column=2, rowspan=2, padx=PAD)
        self.columnconfigure(1, weight=1)
        for w in (self, self.icon, self.title, self.detail):
            w.bind("<Button-1>", lambda e: self.choose())

    def choose(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a PDF", filetypes=PDF_TYPES,
                                          initialdir=self.app.last_dir)
        if path:
            self.set(path)

    def set(self, path: str):
        self.app.last_dir = str(Path(path).parent)
        if not self.app.unlock(path):
            return
        self.path = path
        self.title.configure(text=short(Path(path).name))
        try:
            n = E.page_count(path, self.app.passwords.get(path))
            locked = "  ·  🔒 password-protected" if path in self.app.passwords else ""
            self.detail.configure(text=f"{n} page{'s' if n != 1 else ''}  ·  "
                                       f"{E.human_size(os.path.getsize(path))}  ·  {short(str(Path(path).parent), 48)}{locked}")
        except E.PDFToolError as exc:
            self.detail.configure(text=str(exc))
        if self.on_change:
            self.on_change(path)

    def get(self) -> str | None:
        if not self.path:
            self.app.notify("Choose a PDF file first.", "warning")
            return None
        if not os.path.isfile(self.path):
            messagebox.showerror(APP_NAME, f"File not found:\n{self.path}")
            return None
        return self.path if self.app.unlock(self.path) else None


class FileList(ctk.CTkFrame):
    """A card listing several files, with reordering."""

    def __init__(self, master, app: "App", filetypes, title="Files", reorder=True, height=230, ask_passwords=True):
        super().__init__(master, fg_color=C["card"], corner_radius=16, border_width=1, border_color=C["border"])
        self.app, self.filetypes, self.reorder, self.files = app, filetypes, reorder, []
        self.ask_passwords = ask_passwords
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=PAD, pady=(14, 6))
        ctk.CTkLabel(head, text=title, font=app.fonts["h3"], text_color=C["text"]).pack(side="left")
        self.count = ctk.CTkLabel(head, text="", font=app.fonts["small"], text_color=C["muted"])
        self.count.pack(side="left", padx=10)
        secondary_button(head, "Clear", self.clear, width=70).pack(side="right")
        if reorder:
            secondary_button(head, "Sort A–Z", self.sort, width=90).pack(side="right", padx=6)
        ctk.CTkButton(head, text="＋  Add files", command=self.add, width=120, height=34, corner_radius=10,
                      fg_color=C["nav_active"], hover_color=C["nav_hover"], text_color=C["accent"],
                      font=app.fonts["body_bold"]).pack(side="right", padx=(0, 6))
        self.box = ctk.CTkScrollableFrame(self, fg_color=C["card2"], corner_radius=12, height=height,
                                          scrollbar_button_color=C["border"])
        self.box.pack(fill="both", expand=True, padx=PAD, pady=(4, PAD))
        self.refresh()

    def _meta(self, path: str) -> str:
        try:
            n = E.page_count(path, self.app.passwords.get(path))
            pages = f"{n} page{'s' if n != 1 else ''}"
        except E.PasswordRequired:
            pages = "🔒 locked"
        except Exception:
            pages = "?"
        return f"{pages}  ·  {E.human_size(os.path.getsize(path))}"

    def refresh(self):
        for w in self.box.winfo_children():
            w.destroy()
        f = self.app.fonts
        if not self.files:
            hint = ("No files yet.  Click  ＋ Add files" +
                    ("  — or drop files onto the PDF Toolkit icon in the Dock." if IS_MAC else "."))
            ctk.CTkLabel(self.box, text=hint, font=f["body"], text_color=C["muted"]).pack(pady=40)
        for i, path in enumerate(self.files):
            row = ctk.CTkFrame(self.box, fg_color=C["card"], corner_radius=10, border_width=1,
                               border_color=C["border"])
            row.pack(fill="x", pady=3, padx=2)
            ctk.CTkLabel(row, text=f"{i + 1:02d}", width=34, font=f["mono"], text_color=C["accent"]).pack(
                side="left", padx=(10, 4), pady=8)
            ctk.CTkLabel(row, text=short(Path(path).name, 54), font=f["body_bold"], text_color=C["text"],
                         anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=self._meta(path), font=f["small"], text_color=C["muted"]).pack(side="left", padx=12)
            actions = [("✕", lambda i=i: self.remove(i))]
            if self.reorder:
                actions += [("↓", lambda i=i: self.move(i, 1)), ("↑", lambda i=i: self.move(i, -1))]
            for label, cmd in actions:
                ctk.CTkButton(row, text=label, width=30, height=28, corner_radius=8, fg_color="transparent",
                              hover_color=C["nav_hover"], text_color=C["muted"], font=f["body_bold"],
                              command=cmd).pack(side="right", padx=(0, 4))
        self.count.configure(text=f"{len(self.files)} file{'s' if len(self.files) != 1 else ''}" if self.files else "")

    def add_paths(self, paths):
        for p in paths:
            if p not in self.files and (not self.ask_passwords or self.app.unlock(p)):
                self.files.append(p)
        if paths:
            self.app.last_dir = str(Path(paths[0]).parent)
        self.refresh()

    def add(self):
        self.add_paths(list(filedialog.askopenfilenames(parent=self, title="Add files", filetypes=self.filetypes,
                                                        initialdir=self.app.last_dir)))

    def remove(self, i):
        del self.files[i]
        self.refresh()

    def move(self, i, step):
        j = i + step
        if 0 <= j < len(self.files):
            self.files[i], self.files[j] = self.files[j], self.files[i]
            self.refresh()

    def sort(self):
        self.files.sort(key=lambda p: Path(p).name.lower())
        self.refresh()

    def clear(self):
        self.files.clear()
        self.refresh()


# --------------------------------------------------------------------------
# Dialogs
# --------------------------------------------------------------------------
class Dialog(ctk.CTkToplevel):
    def __init__(self, app: "App", title: str):
        super().__init__(app, fg_color=C["card"])
        self.app, self.result = app, None
        self.title(title)
        self.resizable(False, False)
        self.transient(app)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda e: self.cancel())

    def run(self):
        self.update_idletasks()
        a = self.app
        x = a.winfo_rootx() + max(0, (a.winfo_width() - self.winfo_reqwidth()) // 2)
        y = a.winfo_rooty() + max(0, (a.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.lift()
        self.after(60, self._grab)
        self.wait_window()
        return self.result

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def cancel(self):
        self.result = None
        self.destroy()


class PasswordDialog(Dialog):
    def __init__(self, app, filename: str, retry: bool):
        super().__init__(app, "Password required")
        f = app.fonts
        ctk.CTkLabel(self, text="🔒  Password-protected PDF", font=f["h2"], text_color=C["text"]).pack(
            anchor="w", padx=26, pady=(24, 4))
        msg = f"“{short(filename, 50)}” is locked. Enter its password to open it."
        if retry:
            msg = "That password didn't work. Please try again."
        ctk.CTkLabel(self, text=msg, font=f["body"], text_color=C["danger"] if retry else C["muted"],
                     wraplength=380, justify="left").pack(anchor="w", padx=26)
        self.entry = ctk.CTkEntry(self, show="•", width=380, height=40, corner_radius=10, fg_color=C["input"],
                                  border_color=C["border"], text_color=C["text"], font=f["body"])
        self.entry.pack(padx=26, pady=16)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=26, pady=(0, 22))
        primary_button(row, "Unlock", self.ok, width=120).pack(side="right")
        secondary_button(row, "Cancel", self.cancel, width=100, height=46).pack(side="right", padx=8)
        self.entry.bind("<Return>", lambda e: self.ok())
        self.after(120, self.entry.focus_set)

    def ok(self):
        self.result = self.entry.get()
        self.destroy()


class ResultDialog(Dialog):
    STYLES = {"success": ("✓", "success"), "warning": ("!", "warning"), "error": ("✕", "danger")}

    def __init__(self, app, heading: str, lines, status="success", output: str | None = None):
        super().__init__(app, APP_NAME)
        f = app.fonts
        glyph, colour = self.STYLES[status]
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=26, pady=(24, 10))
        ctk.CTkLabel(top, text=glyph, width=46, height=46, corner_radius=23, fg_color=C[colour],
                     text_color=("#FFFFFF", "#061018"), font=f["h2"]).pack(side="left")
        ctk.CTkLabel(top, text=heading, font=f["h2"], text_color=C["text"], wraplength=440,
                     justify="left").pack(side="left", padx=14)
        if lines:
            text = "\n\n".join(lines)
            box = ctk.CTkTextbox(self, width=520, height=min(260, 60 + 22 * text.count("\n") + 18 * len(lines)),
                                 fg_color=C["card2"], border_width=1, border_color=C["border"], corner_radius=12,
                                 font=f["body"], text_color=C["text"], wrap="word")
            box.insert("1.0", text)
            box.configure(state="disabled")
            box.pack(padx=26, pady=(4, 10))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=26, pady=(6, 22))
        primary_button(row, "Done", self.cancel, width=110).pack(side="right")
        if output and os.path.exists(output):
            secondary_button(row, "Open", lambda: (open_path(output), self.cancel()), width=90,
                             height=46).pack(side="right", padx=8)
            secondary_button(row, "Show in Finder" if IS_MAC else "Show in folder",
                             lambda: (reveal(output), self.cancel()), width=140, height=46).pack(side="right")
        self.bind("<Return>", lambda e: self.cancel())


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
class Page(ctk.CTkFrame):
    key = title = subtitle = ""

    def __init__(self, master, app: "App"):
        super().__init__(master, fg_color="transparent")
        self.app = app

    def accept_files(self, paths):  # files dropped on the Dock icon / "Open With"
        pass


class MergePage(Page):
    key, title = "merge", "Merge"
    subtitle = "Combine PDFs and scanned images (JPG, PNG, TIFF) into one PDF, in the order shown."

    def __init__(self, master, app):
        super().__init__(master, app)
        self.files = FileList(self, app, MERGE_TYPES, title="Files to merge", height=300)
        self.files.pack(fill="both", expand=True)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(14, 0))
        self.bookmarks = tk.BooleanVar(value=True)
        switch(bar, "Add a bookmark for each file", self.bookmarks).pack(side="left")
        btn = primary_button(bar, "Merge PDFs", self.run)
        btn.pack(side="right")
        app.run_buttons.append(btn)

    def accept_files(self, paths):
        self.files.add_paths(paths)

    def run(self):
        files = self.files.files
        if not files:
            return self.app.notify("Add the files to merge first.", "warning")
        if len(files) == 1 and files[0].lower().endswith(".pdf"):
            return self.app.notify("Add at least two files to merge.", "warning")
        out = filedialog.asksaveasfilename(parent=self, title="Save merged PDF as", defaultextension=".pdf",
                                           filetypes=PDF_TYPES, initialdir=str(Path(files[0]).parent),
                                           initialfile="Merged.pdf")
        if not out:
            return
        self.app.run_task(
            f"Merging {len(files)} files", E.merge_pdfs,
            dict(inputs=list(files), output=out, passwords=dict(self.app.passwords), bookmarks=self.bookmarks.get()),
            lambda r: self.app.finished(f"Merged {r['files']} files into one PDF",
                                        [f"{r['pages']} pages  ·  saved as {Path(r['output']).name}"], r["output"]))


class SplitPage(Page):
    key, title = "split", "Split"
    subtitle = "Break a PDF into parts — by page, by range, every N pages, selected pages, or by file size."
    MODES = {
        "Every page": ("each", None, "Each page becomes its own PDF."),
        "Page ranges": ("ranges", "1-3, 4-10, 11-end", "One PDF per range, e.g.  1-3, 4-10, 11-end"),
        "Every N pages": ("every_n", "2", "Number of pages in each part"),
        "Extract pages": ("extract", "1, 3, 5-7", "These pages go into one new PDF, e.g.  1, 3, 5-7"),
        "Max file size": ("size", "4.5", "Largest size of each part in MB — handy for portal upload limits"),
        "By bookmarks": ("bookmarks", None, "One PDF per top-level bookmark, named after it (e.g. each annexure)"),
    }

    def __init__(self, master, app):
        super().__init__(master, app)
        self.file = FilePicker(self, app)
        self.file.pack(fill="x")
        card = Card(self, "Split method")
        card.pack(fill="x", pady=14)
        self.mode = tk.StringVar(value="Page ranges")
        segmented(card, list(self.MODES), self.mode, command=lambda v: self._mode_changed()).pack(
            fill="x", padx=PAD, pady=(0, 14))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(0, PAD))
        self.value = tk.StringVar()
        self.entry = ctk.CTkEntry(row, textvariable=self.value, width=220, height=38, corner_radius=10,
                                  fg_color=C["input"], border_color=C["border"], text_color=C["text"],
                                  font=app.fonts["body"])
        self.entry.pack(side="left")
        self.hint = ctk.CTkLabel(row, text="", font=app.fonts["small"], text_color=C["muted"])
        self.hint.pack(side="left", padx=12)
        self._values = {}
        self._mode_changed()
        ctk.CTkLabel(self, text="Parts are saved in a new folder next to the original. The original is not changed.",
                     font=app.fonts["small"], text_color=C["muted"]).pack(anchor="w")
        btn = primary_button(self, "Split PDF", self.run)
        btn.pack(anchor="e", pady=(10, 0))
        app.run_buttons.append(btn)

    def _mode_changed(self):
        mode, default, hint = self.MODES[self.mode.get()]
        current = getattr(self, "_current", None)
        if current:
            self._values[current] = self.value.get()
        self._current = mode
        self.value.set(self._values.get(mode, default or ""))
        self.entry.configure(state="normal" if default else "disabled")
        if default:
            self.entry.pack(side="left")
        else:
            self.entry.pack_forget()
        self.hint.configure(text=hint)

    def accept_files(self, paths):
        self.file.set(paths[0])

    def run(self):
        path = self.file.get()
        if not path:
            return
        mode = self.MODES[self.mode.get()][0]
        value = self.value.get() if mode not in ("each", "bookmarks") else None
        folder = unique_folder(Path(path).with_name(f"{Path(path).stem} - split"))

        def done(r):
            for w in r.get("warnings", []):
                self.app.log("⚠ " + w)
            self.app.finished(f"Created {len(r['outputs'])} file(s)",
                              [f"Saved in the folder “{Path(r['folder']).name}”"] + r.get("warnings", []),
                              r["folder"], status="warning" if r.get("warnings") else "success")

        self.app.run_task("Splitting " + Path(path).name, E.split_pdf,
                          dict(input_path=path, out_dir=str(folder), mode=mode, value=value,
                               password=self.app.passwords.get(path)), done)


class RedactPage(Page):
    key, title = "redact", "Redact"
    subtitle = ("Permanently remove names, numbers and areas — the content is deleted from the file, "
                "not just covered.")

    def __init__(self, master, app):
        super().__init__(master, app)
        self.areas: dict = {}
        f = app.fonts
        self.columnconfigure(0, weight=3, uniform="r")
        self.columnconfigure(1, weight=2, uniform="r")
        self.rowconfigure(1, weight=1)
        self.file = FilePicker(self, app, on_change=lambda p: self.clear_areas())
        self.file.grid(row=0, column=0, columnspan=2, sticky="ew")

        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 7), pady=(14, 0))
        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=1, column=1, sticky="nsew", padx=(7, 0), pady=(14, 0))

        card = Card(left, "Words & phrases to remove", "One per line · not case-sensitive · also found across line breaks")
        card.pack(fill="both", expand=True)
        self.terms = ctk.CTkTextbox(card, height=86, corner_radius=10, fg_color=C["input"], border_width=1,
                                    border_color=C["border"], text_color=C["text"], font=f["body"])
        self.terms.pack(fill="both", expand=True, padx=PAD, pady=(0, PAD))

        card = Card(left, "Find automatically")
        card.pack(fill="x", pady=(14, 0))
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=PAD, pady=(0, 12))
        self.presets = {}
        for i, name in enumerate(E.PRESET_PATTERNS):
            var = tk.BooleanVar(value=False)
            self.presets[name] = var
            ctk.CTkCheckBox(grid, text=name, variable=var, onvalue=True, offvalue=False, font=f["body"],
                            text_color=C["text"], fg_color=C["accent"], hover_color=C["accent_hover"],
                            border_color=C["muted"], checkbox_width=18, checkbox_height=18, corner_radius=5
                            ).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 10), pady=4)
        for col in range(3):
            grid.columnconfigure(col, weight=1)
        self.custom = ctk.CTkEntry(card, height=36, corner_radius=10, fg_color=C["input"], border_color=C["border"],
                                   text_color=C["text"], font=f["mono"],
                                   placeholder_text="Advanced: custom regular expression (optional)")
        self.custom.pack(fill="x", padx=PAD, pady=(0, PAD))

        card = Card(right, "Areas")
        card.pack(fill="x")
        self.area_info = ctk.CTkLabel(card, text="", font=f["small"], text_color=C["muted"], anchor="w",
                                      justify="left", wraplength=300)
        self.area_info.pack(fill="x", padx=PAD)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(6, 10))
        ctk.CTkButton(row, text="Preview & mark areas", command=self.preview, height=36, corner_radius=10,
                      fg_color=C["nav_active"], hover_color=C["nav_hover"], text_color=C["accent"],
                      font=f["body_bold"]).pack(side="left", fill="x", expand=True)
        secondary_button(row, "Clear", self.clear_areas, width=70, height=36).pack(side="left", padx=(8, 0))
        self.everywhere = tk.BooleanVar(value=True)
        switch(card, "Remove boxed text everywhere it appears", self.everywhere).pack(anchor="w", padx=PAD,
                                                                                      pady=(0, PAD))

        card = Card(right, "Clean-up")
        card.pack(fill="x", pady=(14, 0))
        self.nav = tk.BooleanVar(value=True)
        self.meta = tk.BooleanVar(value=True)
        self.deep = tk.BooleanVar(value=True)
        self.hidden = tk.BooleanVar(value=False)
        self.ocr = tk.BooleanVar(value=False)
        for text, var in (("Bookmarks, page labels & tags", self.nav), ("Properties & XMP metadata", self.meta),
                          ("Comments, attachments, forms, scripts", self.deep),
                          ("Invisible OCR text layer", self.hidden)):
            switch(card, text, var).pack(anchor="w", padx=PAD, pady=3)
        ocr = switch(card, "Read scanned pages with OCR", self.ocr)
        ocr.pack(anchor="w", padx=PAD, pady=3)
        if not E.ocr_available():
            ocr.configure(state="disabled", text="OCR for scans (install Tesseract)")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(8, PAD))
        ctk.CTkLabel(row, text="Box colour", font=f["body"], text_color=C["text"]).pack(side="left")
        self.colour = tk.StringVar(value="Black")
        segmented(row, ["Black", "White"], self.colour).pack(side="right")

        btn = primary_button(self, "Redact & Save", self.run)
        btn.grid(row=2, column=1, sticky="ew", padx=(7, 0), pady=(14, 0))
        app.run_buttons.append(btn)
        self._update_area_info()

    # --------------------------------------------------------------
    def accept_files(self, paths):
        self.file.set(paths[0])

    def _update_area_info(self):
        boxes = sum(len(v) for v in self.areas.values())
        pages = sum(1 for v in self.areas.values() if v)
        self.area_info.configure(text="No boxes yet — open the preview to check matches and draw boxes over "
                                      "signatures, photos or stamps." if not boxes else
                                 f"{boxes} box{'es' if boxes != 1 else ''} on {pages} page{'s' if pages != 1 else ''}",
                                 text_color=C["accent"] if boxes else C["muted"])

    def clear_areas(self):
        self.areas = {}
        self._update_area_info()

    def spec(self, with_areas=True) -> E.RedactionSpec:
        terms = [ln.strip() for ln in self.terms.get("1.0", "end").splitlines() if ln.strip()]
        patterns = [E.PRESET_PATTERNS[n][0] for n, v in self.presets.items() if v.get()]
        if self.custom.get().strip():
            patterns.append(self.custom.get().strip())
        return E.RedactionSpec(terms=terms, patterns=patterns,
                               areas={k: list(v) for k, v in self.areas.items()} if with_areas else {},
                               use_ocr=self.ocr.get(), everywhere=self.everywhere.get())

    def preview(self):
        path = self.file.get()
        if not path:
            return
        try:
            E.compile_patterns(self.spec().patterns)
        except E.PDFToolError as exc:
            return messagebox.showerror(APP_NAME, str(exc))
        PreviewWindow(self.app, self, path, self.app.passwords.get(path))

    def _boxed_texts(self, path: str, spec: E.RedactionSpec) -> list:
        if not any(spec.areas.values()):
            return []
        try:
            doc = pymupdf.open(path)
            if doc.needs_pass:
                doc.authenticate(self.app.passwords.get(path, ""))
            texts = E.boxed_texts(doc, spec.areas)
            doc.close()
            return texts
        except Exception:
            return []

    def run(self):
        path = self.file.get()
        if not path:
            return
        spec = self.spec()
        if spec.is_empty():
            return self.app.notify("Type words to remove, tick an identifier, or mark areas in the preview.",
                                   "warning")
        try:
            E.compile_patterns(spec.patterns)
        except E.PDFToolError as exc:
            return messagebox.showerror(APP_NAME, str(exc))
        sensitive = list(spec.terms) + self._boxed_texts(path, spec)
        initial = ("Redacted document.pdf" if E.name_leaks(Path(path).name, sensitive)
                   else f"{Path(path).stem}_redacted.pdf")
        out = filedialog.asksaveasfilename(parent=self, title="Save redacted PDF as", defaultextension=".pdf",
                                           filetypes=PDF_TYPES, initialdir=str(Path(path).parent), initialfile=initial)
        if not out:
            return
        leaks = E.name_leaks(out, sensitive)
        if leaks and not messagebox.askyesno(
                APP_NAME, f"The file name “{Path(out).name}” contains “{leaks[0]}”, which you are redacting. "
                          "Anyone who receives the file will see its name.\n\nSave with this name anyway?",
                icon="warning"):
            return
        self.app.run_task("Redacting " + Path(path).name, E.redact_pdf,
                          dict(input_path=path, output=out, spec=spec, password=self.app.passwords.get(path),
                               fill=(0, 0, 0) if self.colour.get() == "Black" else (1, 1, 1),
                               remove_metadata=self.meta.get(), deep_clean=self.deep.get(),
                               remove_navigation=self.nav.get(), remove_hidden_text=self.hidden.get()),
                          self.done)

    def done(self, r):
        pages = len(r["pages_redacted"])
        lines = [f"{r['text_hits']} match(es) and {r['area_boxes']} box(es) removed on {pages} page(s)."]
        if r["boxed_texts"] and self.everywhere.get():
            lines.append(f"Text inside your boxes was also removed everywhere else it appeared "
                         f"({len(r['boxed_texts'])} item(s)).")
        if r["bookmarks_removed"]:
            lines.append(f"{r['bookmarks_removed']} bookmark(s), page labels and tags removed.")
        elif r["bookmarks_cleaned"]:
            lines.append(f"Redacted text blanked in {r['bookmarks_cleaned']} bookmark title(s).")
        if r["preexisting_marks"]:
            lines.append(f"{r['preexisting_marks']} redaction mark(s) already in the file were also applied.")
        if r["leftovers"]:
            lines.append("CHECK — the saved file still contains:\n" + "\n".join("• " + x for x in r["leftovers"][:15]))
        else:
            lines.append("Verified: the saved file was re-opened and searched — nothing you redacted can be found "
                         "on the pages, in bookmarks, tags, properties or hidden data.")
        lines += r.get("warnings", [])
        if r["ocr_pages"]:
            lines.append(f"OCR was used on page(s) {self._pages(r['ocr_pages'])}. Text inside images can't be "
                         "machine-verified — please look at those pages.")
        if r["scanned_pages"]:
            lines.append(f"Page(s) {self._pages(r['scanned_pages'])} are scans without text: words there are "
                         "removed only if you boxed them or turned on OCR.")
        status = "warning" if (r["leftovers"] or r.get("warnings")) else "success"
        heading = "Redaction complete" if status == "success" else "Redaction saved — please check"
        self.app.finished(heading, lines, r["output"], status=status)

    @staticmethod
    def _pages(pages) -> str:
        return ", ".join(map(str, pages[:20])) + (" …" if len(pages) > 20 else "")


class CompressPage(Page):
    key, title = "compress", "Compress"
    subtitle = "Make PDFs smaller for e-mail and portal uploads. Several files can be done at once."
    LEVELS = {"Light": ("light", "Lossless clean-up — no quality loss. Best for text PDFs."),
              "Recommended": ("medium", "Images reduced to 150 dpi — still sharp when printed."),
              "Strong": ("strong", "Images reduced to 110 dpi — ideal for e-mail and portals."),
              "Maximum": ("max", "Images reduced to 72 dpi — smallest size, for on-screen viewing.")}

    def __init__(self, master, app):
        super().__init__(master, app)
        self.files = FileList(self, app, PDF_TYPES, title="PDFs to compress", reorder=False, height=170)
        self.files.pack(fill="both", expand=True)
        card = Card(self, "Compression level")
        card.pack(fill="x", pady=14)
        self.level = tk.StringVar(value="Recommended")
        self.desc = ctk.CTkLabel(card, text="", font=app.fonts["small"], text_color=C["muted"], anchor="w")
        segmented(card, list(self.LEVELS), self.level, command=lambda v: self._level_changed()).pack(
            fill="x", padx=PAD)
        self.desc.pack(fill="x", padx=PAD, pady=(8, 10))
        self._level_changed()
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(0, PAD))
        self.gray = tk.BooleanVar(value=False)
        self.meta = tk.BooleanVar(value=False)
        switch(row, "Convert images to grayscale", self.gray).pack(side="left")
        switch(row, "Remove document properties", self.meta).pack(side="left", padx=24)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x")
        ctk.CTkLabel(bar, text="Each result is saved next to its original as  name_compressed.pdf",
                     font=app.fonts["small"], text_color=C["muted"]).pack(side="left")
        btn = primary_button(bar, "Compress", self.run)
        btn.pack(side="right")
        app.run_buttons.append(btn)

    def _level_changed(self):
        self.desc.configure(text=self.LEVELS[self.level.get()][1])

    def accept_files(self, paths):
        self.files.add_paths([p for p in paths if p.lower().endswith(".pdf")])

    def run(self):
        files = list(self.files.files)
        if not files:
            return self.app.notify("Add the PDF files to compress first.", "warning")
        level = self.LEVELS[self.level.get()][0]
        gray, meta, passwords = self.gray.get(), self.meta.get(), dict(self.app.passwords)

        def batch(progress=None):
            results = []
            for i, path in enumerate(files):
                out = E.unique_path(Path(path).with_name(f"{Path(path).stem}_compressed.pdf"))

                def sub(frac, msg, i=i, path=path):
                    if progress:
                        progress((i + frac) / len(files), f"{Path(path).name}: {msg}")
                results.append(E.compress_pdf(path, out, level=level, grayscale=gray, remove_metadata=meta,
                                              password=passwords.get(path), progress=sub))
            return results

        def done(results):
            before = sum(r["original_size"] for r in results)
            after = sum(r["new_size"] for r in results)
            lines = []
            for r in results:
                note = "  (already optimal — kept as is)" if r["kept_original"] else ""
                lines.append(f"{Path(r['output']).name}:  {E.human_size(r['original_size'])} → "
                             f"{E.human_size(r['new_size'])}  ({r['saved_pct']:.0f}% smaller){note}")
            pct = (1 - after / before) * 100 if before else 0
            self.app.finished(f"{E.human_size(before)} → {E.human_size(after)}  ·  {pct:.0f}% smaller", lines,
                              results[-1]["output"])

        self.app.run_task(f"Compressing {len(files)} file(s)", batch, {}, done)


class ExcelPage(Page):
    key, title = "excel", "PDF → Excel"
    subtitle = "Pull tables out of statements and reports into an Excel workbook, with amounts as real numbers."
    DETECT = {"Automatic": "auto", "Ruled tables": "lines", "Borderless": "text"}
    LAYOUT = {"Sheet per table": "per_table", "Sheet per page": "per_page", "Single sheet": "single"}

    def __init__(self, master, app):
        super().__init__(master, app)
        f = app.fonts
        self.file = FilePicker(self, app)
        self.file.pack(fill="x")
        card = Card(self, "Options")
        card.pack(fill="x", pady=14)
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=PAD, pady=(0, PAD))
        grid.columnconfigure(1, weight=1)
        self.pages = tk.StringVar()
        self.detect = tk.StringVar(value="Automatic")
        self.layout = tk.StringVar(value="Sheet per table")
        rows = (("Pages", None), ("Table type", self.detect), ("Workbook layout", self.layout))
        for i, (label, var) in enumerate(rows):
            ctk.CTkLabel(grid, text=label, font=f["body_bold"], text_color=C["text"]).grid(
                row=i, column=0, sticky="w", pady=8, padx=(0, 20))
        pg = ctk.CTkFrame(grid, fg_color="transparent")
        pg.grid(row=0, column=1, sticky="w")
        ctk.CTkEntry(pg, textvariable=self.pages, width=160, height=36, corner_radius=10, fg_color=C["input"],
                     border_color=C["border"], text_color=C["text"], font=f["body"]).pack(side="left")
        ctk.CTkLabel(pg, text="blank = all, or e.g.  2-5, 8", font=f["small"], text_color=C["muted"]).pack(
            side="left", padx=12)
        segmented(grid, list(self.DETECT), self.detect).grid(row=1, column=1, sticky="w")
        segmented(grid, list(self.LAYOUT), self.layout).grid(row=2, column=1, sticky="w")
        self.numbers = tk.BooleanVar(value=True)
        self.ocr = tk.BooleanVar(value=False)
        switch(card, "Convert amounts to numbers  (1,23,456.78 → 123456.78 · (500) → −500 · account nos. stay text)",
               self.numbers).pack(anchor="w", padx=PAD, pady=(0, 8))
        ocr = switch(card, "Read scanned pages with OCR (check OCR figures before relying on them)", self.ocr)
        ocr.pack(anchor="w", padx=PAD, pady=(0, PAD))
        if not E.ocr_available():
            ocr.configure(state="disabled", text="Read scanned pages with OCR (install Tesseract to enable)")
        btn = primary_button(self, "Convert to Excel", self.run)
        btn.pack(anchor="e")
        app.run_buttons.append(btn)

    def accept_files(self, paths):
        self.file.set(paths[0])

    def run(self):
        path = self.file.get()
        if not path:
            return
        out = filedialog.asksaveasfilename(parent=self, title="Save Excel workbook as", defaultextension=".xlsx",
                                           filetypes=[("Excel workbook", "*.xlsx")],
                                           initialdir=str(Path(path).parent), initialfile=f"{Path(path).stem}.xlsx")
        if not out:
            return

        def done(r):
            lines = r["notes"][:20]
            if not r["tables"]:
                lines.append("No tables or text could be read — is this a scanned PDF? Try OCR.")
            self.app.finished(f"Exported {r['tables']} table(s) from {r['pages']} page(s)", lines, r["output"],
                              status="success" if r["tables"] else "warning")

        self.app.run_task("Converting " + Path(path).name + " to Excel", E.pdf_to_excel,
                          dict(input_path=path, output=out, pages=self.pages.get(),
                               detection=self.DETECT[self.detect.get()], layout=self.LAYOUT[self.layout.get()],
                               convert_numbers=self.numbers.get(), use_ocr=self.ocr.get(),
                               password=self.app.passwords.get(path)), done)


def mode_index() -> int:
    return 1 if ctk.get_appearance_mode() == "Dark" else 0


def col(key: str) -> str:
    return C[key][mode_index()]


SETTINGS_FILE = (Path.home() / ("Library/Application Support/PDF Toolkit" if IS_MAC else ".pdf_toolkit")
                 / "settings.json")


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text())
    except Exception:
        return {}


def save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(data, indent=1))
    except Exception:
        pass


def photo_from_png(png: bytes) -> tk.PhotoImage:
    return tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))


def field_label(master, text, width=118):
    return ctk.CTkLabel(master, text=text, font=fonts_of(master)["body"], text_color=C["text"], width=width,
                        anchor="w")


def entry(master, variable, width=120, **kw):
    return ctk.CTkEntry(master, textvariable=variable, width=width, height=34, corner_radius=9,
                        fg_color=C["input"], border_color=C["border"], text_color=C["text"],
                        font=fonts_of(master)["body"], **kw)


class SliderRow(ctk.CTkFrame):
    """label · slider · live value."""

    def __init__(self, master, label, variable, from_, to, fmt="{:.0f}", steps=None):
        super().__init__(master, fg_color="transparent")
        field_label(self, label).pack(side="left")
        self.value = ctk.CTkLabel(self, text="", width=56, font=fonts_of(master)["body_bold"],
                                  text_color=C["accent"], anchor="e")
        self.value.pack(side="right")
        ctk.CTkSlider(self, from_=from_, to=to, variable=variable, number_of_steps=steps, height=16,
                      progress_color=C["accent"], button_color=C["accent"], button_hover_color=C["accent_hover"],
                      fg_color=C["card2"]).pack(side="left", fill="x", expand=True, padx=(0, 8))
        variable.trace_add("write", lambda *a: self._show(variable, fmt))
        self._show(variable, fmt)

    def _show(self, variable, fmt):
        try:
            self.value.configure(text=fmt.format(variable.get()))
        except (tk.TclError, ValueError):
            pass


# --------------------------------------------------------------------------
# Pages: page editor with thumbnails
# --------------------------------------------------------------------------
class PagesPage(Page):
    key, title = "pages", "Pages"
    subtitle = "Rotate, delete, reorder and insert pages, or save them as images. ⌘-click or Shift-click selects several."
    THUMB, COLS = 124, 5

    def __init__(self, master, app):
        super().__init__(master, app)
        f = app.fonts
        self.items: list = []
        self.selected: set = set()
        self.anchor = None
        self._ids = 0
        self.docs: dict = {}
        self.thumbs: dict = {}
        self.source = ""
        self._pending: list = []
        self.file = FilePicker(self, app, on_change=self.load)
        self.file.pack(fill="x")
        bar = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=16, border_width=1, border_color=C["border"])
        bar.pack(fill="x", pady=(14, 10))
        row = ctk.CTkFrame(bar, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=10)
        for text, cmd, w in (("⟲  Rotate left", lambda: self.rotate(-90), 118),
                             ("⟳  Rotate right", lambda: self.rotate(90), 124),
                             ("Delete", self.delete, 74), ("◀  Move", lambda: self.move(-1), 84),
                             ("Move  ▶", lambda: self.move(1), 84), ("＋ Blank page", self.add_blank, 112),
                             ("＋ Insert PDF…", self.insert_pdf, 122)):
            secondary_button(row, text, cmd, width=w).pack(side="left", padx=(0, 6))
        self.sel_label = ctk.CTkLabel(row, text="", font=f["small"], text_color=C["muted"])
        self.sel_label.pack(side="right", padx=6)
        self.grid_box = ctk.CTkScrollableFrame(self, fg_color=C["card2"], corner_radius=16, border_width=1,
                                               border_color=C["border"], scrollbar_button_color=C["border"])
        self.grid_box.pack(fill="both", expand=True)
        self.grid_box.bind("<Configure>", self._resized)
        self.empty = ctk.CTkLabel(self.grid_box, text="Choose a PDF above — its pages appear here.",
                                  font=f["body"], text_color=C["muted"])
        self.empty.grid(row=0, column=0, columnspan=self.COLS, pady=60, padx=40)
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", pady=(12, 0))
        self.img_fmt = tk.StringVar(value="PNG")
        self.img_dpi = tk.StringVar(value="150 dpi")
        segmented(bottom, ["PNG", "JPG"], self.img_fmt).pack(side="left")
        segmented(bottom, ["150 dpi", "300 dpi"], self.img_dpi).pack(side="left", padx=8)
        secondary_button(bottom, "Save pages as images", self.export, width=176, height=46).pack(side="left")
        btn = primary_button(bottom, "Save PDF", self.save, width=170)
        btn.pack(side="right")
        app.run_buttons.append(btn)

    # ---------------------------------------------------------------- data
    def accept_files(self, paths):
        self.file.set(paths[0])

    def _open_source(self, path: str) -> bool:
        if path in self.docs:
            return True
        if not self.app.unlock(path):
            return False
        doc = pymupdf.open(path)
        if doc.needs_pass:
            doc.authenticate(self.app.passwords.get(path, ""))
        self.docs[path] = doc
        return True

    def _new_item(self, ref):
        self._ids += 1
        item = {"id": self._ids, "ref": ref}
        tile = tk.Frame(self.grid_box, bg=col("border"), bd=0, cursor="hand2")
        inner = tk.Frame(tile, bg=col("card"), bd=0)
        inner.pack(padx=2, pady=2)
        img = tk.Label(inner, bg=col("card"), bd=0, width=self.THUMB, height=self.THUMB)
        img.pack(padx=8, pady=(8, 4))
        cap = tk.Label(inner, text="", bg=col("card"), fg=col("muted"), font=self.app.fonts["small"])
        cap.pack(pady=(0, 6))
        for w in (tile, inner, img, cap):
            w.bind("<Button-1>", lambda e, it=item: self.click(it, e))
        item.update(tile=tile, inner=inner, img=img, cap=cap)
        self._pending.append(item)
        return item

    def load(self, path: str):
        for it in self.items:
            it["tile"].destroy()
        for d in self.docs.values():
            d.close()
        self.items, self.docs, self.thumbs, self.selected, self._pending = [], {}, {}, set(), []
        self.source = path
        if not self._open_source(path):
            return
        doc = self.docs[path]
        for i in range(doc.page_count):
            self.items.append(self._new_item(E.PageRef(path, i)))
        self._refresh()
        self.after(10, self._render_pending)

    def _thumb(self, ref) -> tk.PhotoImage:
        key = (ref.source, ref.index, ref.rotate % 360, ref.width, ref.height)
        if key not in self.thumbs:
            if ref.source is None:
                tmp = pymupdf.open()
                tmp.new_page(width=ref.width, height=ref.height)
                png = E.render_thumbnail(tmp, 0, self.THUMB, ref.rotate)
                tmp.close()
            else:
                png = E.render_thumbnail(self.docs[ref.source], ref.index, self.THUMB, ref.rotate)
            self.thumbs[key] = photo_from_png(png)
        return self.thumbs[key]

    def _render_pending(self):
        batch, self._pending = self._pending[:8], self._pending[8:]
        for it in batch:
            if it["tile"].winfo_exists():
                it["img"].configure(image=self._thumb(it["ref"]))
        if self._pending:
            self.after(10, self._render_pending)

    def _refresh(self):
        self.empty.grid_remove() if self.items else self.empty.grid()
        accent, border, card, muted = col("accent"), col("border"), col("card"), col("muted")
        for i, it in enumerate(self.items):
            ref = it["ref"]
            sel = it["id"] in self.selected
            it["tile"].grid(row=i // self.COLS, column=i % self.COLS, padx=6, pady=6, sticky="n")
            it["tile"].configure(bg=accent if sel else border)
            it["inner"].configure(bg=card)
            it["img"].configure(bg=card)
            note = ""
            if ref.source is None:
                note = " · blank"
            elif ref.source != self.source:
                note = f" · {short(Path(ref.source).stem, 14)} p{ref.index + 1}"
            elif ref.index != i:
                note = f" · was {ref.index + 1}"
            if ref.rotate % 360:
                note += f" · ⟳{ref.rotate % 360}°"
            it["cap"].configure(text=f"{i + 1}{note}", bg=card, fg=accent if sel else muted)
        n = len(self.selected)
        self.sel_label.configure(text=(f"{n} selected · " if n else "") + (f"{len(self.items)} pages" if self.items else ""))

    def on_appearance(self):
        self._refresh()

    def _resized(self, event):
        cols = max(2, (event.width - 30) // (self.THUMB + 36))
        if cols != self.COLS:
            self.COLS = cols
            self._refresh()

    def click(self, item, event):
        ids = [it["id"] for it in self.items]
        if event.state & 0x0001 and self.anchor in ids:           # Shift: range
            a, b = sorted((ids.index(self.anchor), ids.index(item["id"])))
            self.selected = set(ids[a:b + 1])
        elif event.state & 0x000C:                                 # Ctrl / Command: toggle
            self.selected ^= {item["id"]}
            self.anchor = item["id"]
        else:
            self.selected = set() if self.selected == {item["id"]} else {item["id"]}
            self.anchor = item["id"]
        self._refresh()

    def _need_selection(self) -> bool:
        if not self.items:
            self.app.notify("Choose a PDF first.")
            return False
        if not self.selected:
            self.app.notify("Select pages first — click a page (⌘/Ctrl-click for several).")
            return False
        return True

    def rotate(self, delta):
        if not self._need_selection():
            return
        for it in self.items:
            if it["id"] in self.selected:
                it["ref"].rotate = (it["ref"].rotate + delta) % 360
                it["img"].configure(image=self._thumb(it["ref"]))
        self._refresh()

    def delete(self):
        if not self._need_selection():
            return
        for it in [it for it in self.items if it["id"] in self.selected]:
            it["tile"].destroy()
        self.items = [it for it in self.items if it["id"] not in self.selected]
        self.selected = set()
        self._refresh()

    def move(self, step):
        if not self._need_selection():
            return
        idx = [i for i, it in enumerate(self.items) if it["id"] in self.selected]
        if (step < 0 and idx[0] == 0) or (step > 0 and idx[-1] == len(self.items) - 1):
            return
        for i in (idx if step < 0 else reversed(idx)):
            self.items[i], self.items[i + step] = self.items[i + step], self.items[i]
        self._refresh()

    def _insert_at(self) -> int:
        idx = [i for i, it in enumerate(self.items) if it["id"] in self.selected]
        return (idx[-1] + 1) if idx else len(self.items)

    def add_blank(self):
        if not self.items and not self.source:
            return self.app.notify("Choose a PDF first.")
        pos = self._insert_at()
        width, height = 595.0, 842.0
        near = self.items[min(pos, len(self.items)) - 1]["ref"] if self.items else None
        if near is not None and near.source:
            r = self.docs[near.source][near.index].rect
            width, height = r.width, r.height
        item = self._new_item(E.PageRef(None, width=width, height=height))
        self.items.insert(pos, item)
        self.selected = {item["id"]}
        self._refresh()
        self._render_pending()

    def insert_pdf(self):
        if not self.source:
            return self.app.notify("Choose a PDF first.")
        paths = filedialog.askopenfilenames(parent=self, title="Insert pages from", filetypes=PDF_TYPES,
                                            initialdir=self.app.last_dir)
        pos, new = self._insert_at(), []
        for p in paths:
            if not self._open_source(p):
                continue
            for i in range(self.docs[p].page_count):
                new.append(self._new_item(E.PageRef(p, i)))
        self.items[pos:pos] = new
        self.selected = {it["id"] for it in new}
        self._refresh()
        self.after(10, self._render_pending)

    def _refs(self):
        return [E.PageRef(it["ref"].source, it["ref"].index, it["ref"].rotate, it["ref"].width, it["ref"].height)
                for it in self.items]

    def save(self):
        if not self.items:
            return self.app.notify("There are no pages to save.")
        stem = Path(self.source).stem
        out = filedialog.asksaveasfilename(parent=self, title="Save PDF as", defaultextension=".pdf",
                                           filetypes=PDF_TYPES, initialdir=str(Path(self.source).parent),
                                           initialfile=f"{stem}_edited.pdf")
        if not out:
            return
        self.app.run_task("Saving pages", E.build_pages,
                          dict(pages=self._refs(), output=out, passwords=dict(self.app.passwords)),
                          lambda r: self.app.finished(f"Saved {r['pages']} pages", [f"Saved as {Path(r['output']).name}"],
                                                      r["output"]))

    def export(self):
        if not self.items:
            return self.app.notify("Choose a PDF first.")
        positions = [i for i, it in enumerate(self.items) if it["id"] in self.selected]
        refs, stem = self._refs(), Path(self.source).stem
        fmt, dpi = self.img_fmt.get().lower(), int(self.img_dpi.get().split()[0])
        folder = unique_folder(Path(self.source).with_name(f"{stem} - images"))
        passwords = dict(self.app.passwords)

        def job(progress=None):
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                temp = os.path.join(tmp, f"{stem}.pdf")
                E.build_pages(refs, temp, passwords)
                spec = ", ".join(str(i + 1) for i in positions)
                return E.export_images(temp, str(folder), pages=spec, fmt=fmt, dpi=dpi, progress=progress)

        self.app.run_task("Saving pages as images", job, {},
                          lambda r: self.app.finished(f"Saved {len(r['outputs'])} image(s)",
                                                      [f"In the folder “{Path(r['folder']).name}”"], r["folder"]))


# --------------------------------------------------------------------------
# Protect: password-protect · unlock · pre-send check
# --------------------------------------------------------------------------
class ProtectPage(Page):
    key, title = "protect", "Protect"
    subtitle = "Lock PDFs with a password, unlock files you have the password for, and check a file before you send it."
    TABS = ("Password-protect", "Unlock", "Pre-send check")

    def __init__(self, master, app):
        super().__init__(master, app)
        self.tab = tk.StringVar(value=self.TABS[0])
        segmented(self, list(self.TABS), self.tab, command=lambda v: self._switch()).pack(anchor="w")
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, pady=(14, 0))
        self.frames = {self.TABS[0]: self._build_protect(), self.TABS[1]: self._build_unlock(),
                       self.TABS[2]: self._build_check()}
        self._switch()

    def _switch(self):
        for name, frame in self.frames.items():
            if name == self.tab.get():
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()

    def accept_files(self, paths):
        tab = self.tab.get()
        if tab == self.TABS[0]:
            self.protect_files.add_paths(paths)
        elif tab == self.TABS[1]:
            self.unlock_files.add_paths(paths)
        else:
            self.check_file.set(paths[0])

    # ------------------------------------------------------------ protect
    def _build_protect(self):
        f = self.app.fonts
        frame = ctk.CTkFrame(self.body, fg_color="transparent")
        bar = ctk.CTkFrame(frame, fg_color="transparent")
        bar.pack(side="bottom", fill="x")
        card = Card(frame, "Password & permissions")
        card.pack(side="bottom", fill="x", pady=14)
        self.protect_files = FileList(frame, self.app, PDF_TYPES, title="PDFs to protect", reorder=False, height=80)
        self.protect_files.pack(fill="both", expand=True)
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=PAD, pady=(0, 6))
        self.pw1, self.pw2, self.owner = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.show_pw = tk.BooleanVar(value=False)
        field_label(grid, "Password to open").grid(row=0, column=0, sticky="w", pady=4)
        self.e1 = entry(grid, self.pw1, width=200, show="•")
        self.e1.grid(row=0, column=1, sticky="w", padx=(0, 12))
        field_label(grid, "Confirm", width=64).grid(row=0, column=2, sticky="w")
        self.e2 = entry(grid, self.pw2, width=200, show="•")
        self.e2.grid(row=0, column=3, sticky="w", padx=(0, 12))
        ctk.CTkCheckBox(grid, text="Show", variable=self.show_pw, font=f["body"], text_color=C["text"],
                        fg_color=C["accent"], hover_color=C["accent_hover"], checkbox_width=18, checkbox_height=18,
                        command=self._toggle_show).grid(row=0, column=4, sticky="w")
        sw = ctk.CTkFrame(card, fg_color="transparent")
        sw.pack(fill="x", padx=PAD, pady=(4, 4))
        self.allow = {k: tk.BooleanVar(value=True) for k in ("print", "copy", "edit", "annotate")}
        for i, (k, text) in enumerate((("print", "Allow printing"), ("copy", "Allow copying text"),
                                       ("edit", "Allow editing / page changes"),
                                       ("annotate", "Allow comments & form filling"))):
            switch(sw, text, self.allow[k]).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 40), pady=4)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(6, PAD))
        field_label(row, "Permissions password").pack(side="left")
        self.e3 = entry(row, self.owner, width=200, show="•")
        self.e3.pack(side="left", padx=(12, 12))
        ctk.CTkLabel(row, text="optional — protects the permissions; one is created if left blank",
                     font=f["small"], text_color=C["muted"]).pack(side="left")
        ctk.CTkLabel(bar, text="AES-256 encryption · saved next to each original as  name_protected.pdf",
                     font=f["small"], text_color=C["muted"]).pack(side="left")
        btn = primary_button(bar, "Protect PDFs", self.run_protect)
        btn.pack(side="right")
        self.app.run_buttons.append(btn)
        return frame

    def _toggle_show(self):
        for e in (self.e1, self.e2, self.e3):
            e.configure(show="" if self.show_pw.get() else "•")

    def run_protect(self):
        files = list(self.protect_files.files)
        if not files:
            return self.app.notify("Add the PDFs to protect first.")
        if self.pw1.get() != self.pw2.get():
            return self.app.notify("The two passwords don't match.", "error")
        opts = dict(open_password=self.pw1.get(), permissions_password=self.owner.get(),
                    allow_print=self.allow["print"].get(), allow_copy=self.allow["copy"].get(),
                    allow_edit=self.allow["edit"].get(), allow_annotate=self.allow["annotate"].get())
        if not opts["open_password"] and all(self.allow[k].get() for k in self.allow):
            return self.app.notify("Enter a password, or switch off a permission.", "warning")
        passwords = dict(self.app.passwords)

        def job(progress=None):
            results = []
            for i, path in enumerate(files):
                if progress:
                    progress(i / len(files), Path(path).name)
                out = E.unique_path(Path(path).with_name(f"{Path(path).stem}_protected.pdf"))
                try:
                    r = E.protect_pdf(path, out, password=passwords.get(path), **opts)
                    r["ok"] = True
                except E.PDFToolError as exc:
                    r = {"ok": False, "error": str(exc), "output": None}
                r["source"] = path
                results.append(r)
            return results

        def done(results):
            ok = [r for r in results if r["ok"]]
            lines = [f"✓ {Path(r['output']).name}" if r["ok"] else f"✕ {Path(r['source']).name}: {r['error']}"
                     for r in results]
            gen = next((r["generated_permissions_password"] for r in ok if r.get("generated_permissions_password")), "")
            if gen:
                lines.append(f"Permissions password (keep it safe — needed to change the restrictions):  {gen}")
            if opts["open_password"]:
                lines.append("Anyone opening these files now needs the password.")
            self.app.finished(f"Protected {len(ok)} of {len(results)} file(s)", lines,
                              ok[-1]["output"] if ok else None, status="success" if len(ok) == len(results) else "warning")

        self.app.run_task(f"Protecting {len(files)} file(s)", job, {}, done)

    # ------------------------------------------------------------ unlock
    def _build_unlock(self):
        f = self.app.fonts
        frame = ctk.CTkFrame(self.body, fg_color="transparent")
        bar = ctk.CTkFrame(frame, fg_color="transparent")
        bar.pack(side="bottom", fill="x")
        card = Card(frame, "Passwords to try", "One per line — e.g. the bank's statement password. Files that only "
                                                "block printing or copying are unlocked without one.")
        card.pack(side="bottom", fill="x", pady=14)
        self.unlock_files = FileList(frame, self.app, PDF_TYPES, title="Locked PDFs", reorder=False, height=100,
                                     ask_passwords=False)
        self.unlock_files.pack(fill="both", expand=True)
        self.unlock_pw = ctk.CTkTextbox(card, height=70, corner_radius=10, fg_color=C["input"], border_width=1,
                                        border_color=C["border"], text_color=C["text"], font=f["mono"])
        self.unlock_pw.pack(fill="x", padx=PAD, pady=(0, PAD))
        ctk.CTkLabel(bar, text="For files you're entitled to open · saved as  name_unlocked.pdf",
                     font=f["small"], text_color=C["muted"]).pack(side="left")
        btn = primary_button(bar, "Unlock PDFs", self.run_unlock)
        btn.pack(side="right")
        self.app.run_buttons.append(btn)
        return frame

    def run_unlock(self):
        files = list(self.unlock_files.files)
        if not files:
            return self.app.notify("Add the locked PDFs first.")
        tries = [ln.strip() for ln in self.unlock_pw.get("1.0", "end").splitlines() if ln.strip()]
        known = dict(self.app.passwords)

        def job(progress=None):
            results = []
            for i, path in enumerate(files):
                if progress:
                    progress(i / len(files), Path(path).name)
                out = E.unique_path(Path(path).with_name(f"{Path(path).stem}_unlocked.pdf"))
                try:
                    r = E.unlock_pdf(path, out, passwords=tries + ([known[path]] if path in known else []))
                    r["ok"] = True
                except E.PDFToolError as exc:
                    r = {"ok": False, "error": str(exc)}
                r["source"] = path
                results.append(r)
            return results

        def done(results):
            ok = [r for r in results if r["ok"]]
            lines = []
            for r in results:
                if r["ok"]:
                    what = ("password removed" if r["had_password"] else
                            "restrictions removed" if r["was_encrypted"] else "was not locked — copied")
                    lines.append(f"✓ {Path(r['output']).name}  ({what})")
                else:
                    lines.append(f"✕ {Path(r['source']).name}: {r['error']}")
            self.app.finished(f"Unlocked {len(ok)} of {len(results)} file(s)", lines,
                              ok[-1]["output"] if ok else None, status="success" if len(ok) == len(results) else "warning")

        self.app.run_task(f"Unlocking {len(files)} file(s)", job, {}, done)

    # ------------------------------------------------------------ pre-send check
    def _build_check(self):
        f = self.app.fonts
        frame = ctk.CTkFrame(self.body, fg_color="transparent")
        frame.columnconfigure(0, weight=3, uniform="c")
        frame.columnconfigure(1, weight=2, uniform="c")
        frame.rowconfigure(1, weight=1)
        self.check_file = FilePicker(frame, self.app, on_change=lambda p: self.run_check())
        self.check_file.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.findings = ctk.CTkScrollableFrame(frame, fg_color=C["card"], corner_radius=16, border_width=1,
                                               border_color=C["border"], scrollbar_button_color=C["border"])
        self.findings.grid(row=1, column=0, sticky="nsew", padx=(0, 7), pady=(14, 0))
        ctk.CTkLabel(self.findings, text="Choose a PDF — it is checked straight away.", font=f["body"],
                     text_color=C["muted"]).pack(pady=50)
        card = Card(frame, "Clean & save a copy", "Removes what's ticked, plus any earlier versions kept inside the file.",
                    wrap=300)
        card.grid(row=1, column=1, sticky="new", padx=(7, 0), pady=(14, 0))
        self.clean = {}
        for k, text, on in (("meta", "Properties & XMP metadata", True), ("nav", "Bookmarks, page labels & tags", True),
                            ("comments", "Comments & annotations", True), ("attach", "Attachments & scripts", True),
                            ("forms", "Form field values", True), ("links", "Links", False),
                            ("hidden", "Invisible OCR text layer", False)):
            self.clean[k] = tk.BooleanVar(value=on)
            switch(card, text, self.clean[k]).pack(anchor="w", padx=PAD, pady=3)
        btn = primary_button(card, "Clean & Save Copy", self.run_clean)
        btn.pack(fill="x", padx=PAD, pady=(12, PAD))
        self.app.run_buttons.append(btn)
        return frame

    def run_check(self):
        path = self.check_file.get()
        if not path:
            return
        self.app.run_task("Checking " + Path(path).name, E.inspect_pdf,
                          dict(path=path, password=self.app.passwords.get(path)),
                          lambda r: self.show_findings(path, r))

    def show_findings(self, path, findings, heading=None):
        f = self.app.fonts
        for w in self.findings.winfo_children():
            w.destroy()
        warns = sum(1 for x in findings if x["level"] == "warn")
        title = heading or (f"{warns} thing(s) to review before sending" if warns else "Looks clean")
        ctk.CTkLabel(self.findings, text=title, font=f["h3"], text_color=C["warning"] if warns else C["success"],
                     anchor="w").pack(fill="x", padx=8, pady=(6, 8))
        style = {"warn": ("!", "warning"), "info": ("i", "accent"), "ok": ("✓", "success")}
        for x in sorted(findings, key=lambda x: {"warn": 0, "info": 1, "ok": 2}[x["level"]]):
            glyph, colour = style[x["level"]]
            row = ctk.CTkFrame(self.findings, fg_color=C["card2"], corner_radius=12)
            row.pack(fill="x", padx=6, pady=4)
            ctk.CTkLabel(row, text=glyph, width=26, height=26, corner_radius=13, fg_color=C[colour],
                         text_color=("#FFFFFF", "#061018"), font=f["body_bold"]).pack(side="left", anchor="n",
                                                                                     padx=10, pady=10)
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side="left", fill="x", expand=True, pady=8)
            ctk.CTkLabel(texts, text=x["title"], font=f["body_bold"], text_color=C["text"], anchor="w",
                         justify="left").pack(fill="x")
            if x["detail"]:
                ctk.CTkLabel(texts, text=x["detail"], font=f["small"], text_color=C["muted"], anchor="w",
                             justify="left", wraplength=390).pack(fill="x")
        self.app.set_state(f"{Path(path).name}: {title}", "warning" if warns else "success")

    def run_clean(self):
        path = self.check_file.get()
        if not path:
            return
        out = filedialog.asksaveasfilename(parent=self, title="Save clean copy as", defaultextension=".pdf",
                                           filetypes=PDF_TYPES, initialdir=str(Path(path).parent),
                                           initialfile=f"{Path(path).stem}_clean.pdf")
        if not out:
            return
        c = {k: v.get() for k, v in self.clean.items()}
        pw = self.app.passwords.get(path)

        def job(progress=None):
            r = E.sanitize_pdf(path, out, remove_metadata=c["meta"], remove_navigation=c["nav"],
                               remove_comments=c["comments"], remove_attachments=c["attach"],
                               remove_form_data=c["forms"], remove_links=c["links"],
                               remove_hidden_text=c["hidden"], password=pw, progress=progress)
            r["findings"] = E.inspect_pdf(out, pw)
            return r

        def done(r):
            self.show_findings(r["output"], r["findings"], heading=f"After cleaning — {Path(r['output']).name}")
            self.app.last_output = r["output"]
            for b in (self.app.open_btn, self.app.reveal_btn):
                b.configure(state="normal")
            self.app.log(f"✔ Clean copy saved → {r['output']}")

        self.app.run_task("Cleaning " + Path(path).name, job, {}, done)


# --------------------------------------------------------------------------
# Stamp: page numbers · text · watermark · Bates · image, with a live preview
# --------------------------------------------------------------------------
class StampPage(Page):
    key, title = "stamp", "Stamp"
    subtitle = "Page numbers, headers & footers, watermarks, annexure / Bates numbers, signatures and seals."
    KINDS = ("Page numbers", "Text", "Watermark", "Bates / Annexure", "Image")
    NUMBER_FORMATS = {"Page 1 of 9": "Page {n} of {total}", "Page 1": "Page {n}", "1": "{n}", "1 / 9": "{n} / {total}",
                      "- 1 -": "- {n} -", "File · Page 1 of 9": "{file}  ·  Page {n} of {total}"}
    DIRECTIONS = {"Horizontal": 0, "↗ 45°": 45, "↘ −45°": -45, "↑ 90°": 90, "↓ −90°": -90}
    POSITION_GLYPHS = ["↖", "↑", "↗", "←", "•", "→", "↙", "↓", "↘"]
    DESIGNS = {"Plain": "plain", "Outline": "outline", "Label": "filled", "Rubber stamp": "stamp"}
    SWATCHES = ["#111111", "#555555", "#C81E1E", "#B45309", "#0B4F9C", "#0E7490", "#15803D", "#FFFFFF"]
    DEFAULTS = {
        "Page numbers": dict(text="Page {n} of {total}", font="Helvetica", size=10, color="#333333", opacity=100,
                             angle=0, position="bottom-center", mx=12, my=10, design="Plain", box="#0E7490",
                             radius=4, padding=5, border=1.2, align="Centre", layer="On top", pages="All",
                             custom="", skip=False, start="1"),
        "Text": dict(text="Confidential — {file}", font="Helvetica", size=9, color="#555555", opacity=100, angle=0,
                     position="top-right", mx=12, my=10, design="Plain", box="#0E7490", radius=4, padding=5,
                     border=1.2, align="Centre", layer="On top", pages="All", custom="", skip=False, start="1"),
        "Watermark": dict(text="CONFIDENTIAL", font="Helvetica Bold", size=72, color="#C81E1E", opacity=15, angle=45,
                          position="center", mx=0, my=0, design="Plain", box="#C81E1E", radius=6, padding=10,
                          border=2, align="Centre", layer="On top", pages="All", custom="", skip=False, start="1"),
        "Bates / Annexure": dict(text="{bates}", font="Helvetica Bold", size=9, color="#0E4C6B", opacity=100, angle=0,
                                 position="bottom-right", mx=12, my=10, design="Outline", box="#0E4C6B", radius=3,
                                 padding=4, border=1, align="Centre", layer="On top", pages="All", custom="",
                                 skip=False, start="1", prefix="DOC-", digits="5", suffix=""),
        "Image": dict(font="Helvetica", size=10, color="#111111", opacity=100, angle=0, position="bottom-right",
                      mx=18, my=18, design="Plain", box="#0E7490", radius=4, padding=5, border=1.2, align="Centre",
                      layer="On top", pages="Custom", custom="last", skip=False, start="1", width=40, white=True,
                      image=""),
    }

    def __init__(self, master, app):
        super().__init__(master, app)
        f = app.fonts
        self.fonts_map = E.font_choices()
        self.settings = load_settings().get("stamp", {})
        self.doc = None
        self.path = ""
        self.pno = 0
        self._after = None
        self._loading = False
        self.columnconfigure(0, weight=11, uniform="s")
        self.columnconfigure(1, weight=9, uniform="s")
        self.rowconfigure(1, weight=1)
        self.file = FilePicker(self, app, on_change=self.load)
        self.file.grid(row=0, column=0, columnspan=2, sticky="ew")

        # ---------- variables
        V = tk
        self.kind = V.StringVar(value=self.KINDS[0])
        self.number_format = V.StringVar(value="Page 1 of 9")
        self.start = V.StringVar(value="1")
        self.prefix, self.digits, self.suffix = V.StringVar(), V.StringVar(value="5"), V.StringVar()
        self.image_path = ""
        self.width = V.DoubleVar(value=40)
        self.white = V.BooleanVar(value=True)
        self.font_name = V.StringVar(value="Helvetica")
        self.size = V.DoubleVar(value=10)
        self.color = "#333333"
        self.opacity = V.DoubleVar(value=100)
        self.align = V.StringVar(value="Centre")
        self.angle = V.DoubleVar(value=0)
        self.direction = V.StringVar(value="Horizontal")
        self.position = "bottom-center"
        self.mx, self.my = V.DoubleVar(value=12), V.DoubleVar(value=10)
        self.layer = V.StringVar(value="On top")
        self.design = V.StringVar(value="Plain")
        self.box_color = "#0E7490"
        self.radius, self.padding, self.border = V.DoubleVar(value=4), V.DoubleVar(value=5), V.DoubleVar(value=1.2)
        self.pages_mode = V.StringVar(value="All")
        self.pages_custom = V.StringVar()
        self.skip = V.BooleanVar(value=False)

        # ---------- left: options
        left = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=C["border"])
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 7), pady=(14, 0))
        card = Card(left, "What to add")
        card.pack(fill="x", padx=(0, 6))
        segmented(card, list(self.KINDS), self.kind, command=lambda v: self._kind_changed()).pack(
            fill="x", padx=PAD, pady=(0, 10))
        self.kind_box = ctk.CTkFrame(card, fg_color="transparent")
        self.kind_box.pack(fill="x", padx=PAD)
        self.text_label = ctk.CTkLabel(card, text="Text  ·  use {n} {total} {page} {pages} {bates} {file} {date}",
                                       font=f["small"], text_color=C["muted"], anchor="w")
        self.text_label.pack(fill="x", padx=PAD, pady=(8, 2))
        self.text = ctk.CTkTextbox(card, height=58, corner_radius=10, fg_color=C["input"], border_width=1,
                                   border_color=C["border"], text_color=C["text"], font=f["body"])
        self.text.pack(fill="x", padx=PAD, pady=(0, PAD))
        self.text.bind("<KeyRelease>", lambda e: self.schedule())

        self.font_card = Card(left, "Font & colour")
        self.font_card.pack(fill="x", padx=(0, 6), pady=(12, 0))
        row = ctk.CTkFrame(self.font_card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(0, 6))
        field_label(row, "Font").pack(side="left")
        self.font_menu = ctk.CTkOptionMenu(row, variable=self.font_name, values=list(self.fonts_map) + ["Other font file…"],
                                           command=self._font_chosen, width=220, height=32, corner_radius=9,
                                           fg_color=C["card2"], button_color=C["border"], button_hover_color=C["nav_hover"],
                                           text_color=C["text"], font=f["body"], dropdown_font=f["body"])
        self.font_menu.pack(side="left")
        SliderRow(self.font_card, "Size (pt)", self.size, 5, 160, steps=155).pack(fill="x", padx=PAD, pady=4)
        crow = ctk.CTkFrame(self.font_card, fg_color="transparent")
        crow.pack(fill="x", padx=PAD, pady=4)
        field_label(crow, "Colour").pack(side="left")
        self.color_btn = ctk.CTkButton(crow, text="", width=34, height=26, corner_radius=8, border_width=1,
                                       border_color=C["border"], command=lambda: self._pick("color"))
        self.color_btn.pack(side="left", padx=(0, 10))
        for hexc in self.SWATCHES:
            ctk.CTkButton(crow, text="", width=20, height=20, corner_radius=10, fg_color=hexc, hover_color=hexc,
                          border_width=1, border_color=C["border"],
                          command=lambda h=hexc: self._set_color("color", h)).pack(side="left", padx=2)
        SliderRow(self.font_card, "Opacity (%)", self.opacity, 5, 100, steps=95).pack(fill="x", padx=PAD, pady=4)
        arow = ctk.CTkFrame(self.font_card, fg_color="transparent")
        arow.pack(fill="x", padx=PAD, pady=(4, PAD))
        field_label(arow, "Line alignment").pack(side="left")
        segmented(arow, ["Left", "Centre", "Right"], self.align).pack(side="left")

        card = Card(left, "Direction")
        card.pack(fill="x", padx=(0, 6), pady=(12, 0))
        segmented(card, list(self.DIRECTIONS), self.direction,
                  command=lambda v: self.angle.set(self.DIRECTIONS[v])).pack(fill="x", padx=PAD)
        SliderRow(card, "Angle (°)", self.angle, -180, 180, steps=360).pack(fill="x", padx=PAD, pady=(8, PAD))

        card = Card(left, "Position")
        card.pack(fill="x", padx=(0, 6), pady=(12, 0))
        prow = ctk.CTkFrame(card, fg_color="transparent")
        prow.pack(fill="x", padx=PAD, pady=(0, PAD))
        grid = ctk.CTkFrame(prow, fg_color=C["card2"], corner_radius=12)
        grid.pack(side="left", padx=(0, 18))
        self.pos_buttons = {}
        for i, (pos, glyph) in enumerate(zip(E.STAMP_POSITIONS, self.POSITION_GLYPHS)):
            b = ctk.CTkButton(grid, text=glyph, width=40, height=30, corner_radius=8, font=f["body_bold"],
                              command=lambda p=pos: self._set_position(p))
            b.grid(row=i // 3, column=i % 3, padx=3, pady=3)
            self.pos_buttons[pos] = b
        sliders = ctk.CTkFrame(prow, fg_color="transparent")
        sliders.pack(side="left", fill="x", expand=True)
        SliderRow(sliders, "Side margin (mm)", self.mx, 0, 60, steps=60).pack(fill="x", pady=3)
        SliderRow(sliders, "Top/bottom (mm)", self.my, 0, 60, steps=60).pack(fill="x", pady=3)
        lrow = ctk.CTkFrame(sliders, fg_color="transparent")
        lrow.pack(fill="x", pady=3)
        field_label(lrow, "Layer").pack(side="left")
        segmented(lrow, ["On top", "Behind content"], self.layer).pack(side="left")

        self.design_card = Card(left, "Design")
        self.design_card.pack(fill="x", padx=(0, 6), pady=(12, 0))
        segmented(self.design_card, list(self.DESIGNS), self.design).pack(fill="x", padx=PAD)
        brow = ctk.CTkFrame(self.design_card, fg_color="transparent")
        brow.pack(fill="x", padx=PAD, pady=(8, 4))
        field_label(brow, "Box colour").pack(side="left")
        self.box_btn = ctk.CTkButton(brow, text="", width=34, height=26, corner_radius=8, border_width=1,
                                     border_color=C["border"], command=lambda: self._pick("box"))
        self.box_btn.pack(side="left", padx=(0, 10))
        for hexc in self.SWATCHES[:-1]:
            ctk.CTkButton(brow, text="", width=20, height=20, corner_radius=10, fg_color=hexc, hover_color=hexc,
                          border_width=1, border_color=C["border"],
                          command=lambda h=hexc: self._set_color("box", h)).pack(side="left", padx=2)
        SliderRow(self.design_card, "Corner radius", self.radius, 0, 20, steps=20).pack(fill="x", padx=PAD, pady=3)
        SliderRow(self.design_card, "Padding", self.padding, 0, 24, steps=24).pack(fill="x", padx=PAD, pady=3)
        SliderRow(self.design_card, "Border (pt)", self.border, 0.5, 5, fmt="{:.1f}", steps=9).pack(
            fill="x", padx=PAD, pady=(3, PAD))

        card = Card(left, "Pages")
        card.pack(fill="x", padx=(0, 6), pady=(12, 0))
        prow = ctk.CTkFrame(card, fg_color="transparent")
        prow.pack(fill="x", padx=PAD, pady=(0, 6))
        segmented(prow, ["All", "Odd", "Even", "Custom"], self.pages_mode).pack(side="left")
        self.custom_entry = entry(prow, self.pages_custom, width=150)
        self.custom_entry.pack(side="left", padx=10)
        ctk.CTkLabel(prow, text="Custom: e.g. 1-3, 8, last", font=f["small"], text_color=C["muted"]).pack(side="left")
        switch(card, "Skip the first page (cover)", self.skip).pack(anchor="w", padx=PAD, pady=(4, PAD))

        # ---------- right: live preview
        right = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=16, border_width=1, border_color=C["border"])
        right.grid(row=1, column=1, sticky="nsew", padx=(7, 0), pady=(14, 0))
        top = ctk.CTkFrame(right, fg_color="transparent")
        top.pack(fill="x", padx=PAD, pady=(12, 6))
        ctk.CTkLabel(top, text="Live preview", font=f["h3"], text_color=C["text"]).pack(side="left")
        secondary_button(top, "›", lambda: self.go(1), width=34).pack(side="right")
        self.page_label = ctk.CTkLabel(top, text="", font=f["small"], text_color=C["muted"], width=90)
        self.page_label.pack(side="right")
        secondary_button(top, "‹", lambda: self.go(-1), width=34).pack(side="right")
        self.preview = tk.Label(right, bd=0, bg=col("card"), highlightthickness=1, highlightbackground=col("border"))
        self.preview.pack(expand=True, pady=6)
        self.note = ctk.CTkLabel(right, text="", font=f["small"], text_color=C["warning"], wraplength=360,
                                 justify="left")
        self.note.pack(fill="x", padx=PAD)
        btn = primary_button(right, "Apply & Save", self.run)
        btn.pack(fill="x", padx=PAD, pady=(6, PAD))
        app.run_buttons.append(btn)

        for var in (self.number_format, self.start, self.prefix, self.digits, self.suffix, self.width, self.white,
                    self.font_name, self.size, self.opacity, self.align, self.angle, self.mx, self.my, self.layer,
                    self.design, self.radius, self.padding, self.border, self.pages_mode, self.pages_custom, self.skip):
            var.trace_add("write", lambda *a: self.schedule())
        self.number_format.trace_add("write", lambda *a: self._apply_number_format())
        self._load_kind(self.KINDS[0])

    # ---------------------------------------------------------------- kind-specific controls
    def _build_kind_box(self):
        f = self.app.fonts
        for w in self.kind_box.winfo_children():
            w.destroy()
        kind = self.kind.get()
        row = ctk.CTkFrame(self.kind_box, fg_color="transparent")
        row.pack(fill="x")
        if kind == "Page numbers":
            field_label(row, "Format").pack(side="left")
            ctk.CTkOptionMenu(row, variable=self.number_format, values=list(self.NUMBER_FORMATS), width=190, height=32,
                              corner_radius=9, fg_color=C["card2"], button_color=C["border"],
                              button_hover_color=C["nav_hover"], text_color=C["text"], font=f["body"],
                              dropdown_font=f["body"]).pack(side="left")
            ctk.CTkLabel(row, text="Start at", font=f["body"], text_color=C["text"]).pack(side="left", padx=(16, 6))
            entry(row, self.start, width=60).pack(side="left")
        elif kind == "Watermark":
            field_label(row, "Quick text").pack(side="left")
            for word in ("CONFIDENTIAL", "DRAFT", "COPY", "VERIFIED"):
                secondary_button(row, word, lambda w=word: self._set_text(w), width=18 + 7 * len(word),
                                 height=30).pack(side="left", padx=(0, 4))
        elif kind == "Bates / Annexure":
            for label, var, w in (("Prefix", self.prefix, 150), ("Suffix", self.suffix, 80)):
                ctk.CTkLabel(row, text=label, font=f["body"], text_color=C["text"]).pack(side="left", padx=(0, 6))
                entry(row, var, width=w).pack(side="left", padx=(0, 14))
            row2 = ctk.CTkFrame(self.kind_box, fg_color="transparent")
            row2.pack(fill="x", pady=(6, 0))
            for label, var, w in (("Digits", self.digits, 50), ("Start at", self.start, 64)):
                ctk.CTkLabel(row2, text=label, font=f["body"], text_color=C["text"]).pack(side="left", padx=(0, 6))
                entry(row2, var, width=w).pack(side="left", padx=(0, 14))
            ctk.CTkLabel(self.kind_box, text="“Annexure B – ”, digits 0  →  Annexure B – 1, 2, 3\n"
                                             "“ANX/PNB/”, digits 5  →  ANX/PNB/00001, 00002",
                         font=f["small"], text_color=C["muted"], anchor="w", justify="left").pack(fill="x", pady=(6, 0))
        elif kind == "Image":
            secondary_button(row, "Choose image…", self._choose_image, width=130).pack(side="left")
            self.image_label = ctk.CTkLabel(row, text=Path(self.image_path).name if self.image_path else
                                            "PNG or JPG — signature, seal or logo", font=f["small"],
                                            text_color=C["muted"])
            self.image_label.pack(side="left", padx=10)
            SliderRow(self.kind_box, "Width (mm)", self.width, 10, 160, steps=150).pack(fill="x", pady=(8, 2))
            switch(self.kind_box, "Remove white background (scanned signature or seal)", self.white).pack(
                anchor="w", pady=(4, 0))
        else:
            ctk.CTkLabel(row, text="Headers, footers, notes — choose the position below "
                                   "(e.g. top-right for a header, bottom-left for a footer).",
                         font=f["small"], text_color=C["muted"]).pack(side="left")
        is_image = kind == "Image"
        for w in (self.text_label, self.text):
            if is_image:
                w.pack_forget()
            else:
                w.pack(fill="x", padx=PAD, pady=(8, 2) if w is self.text_label else (0, PAD))
        if is_image:
            self.font_card.pack_forget()
            self.design_card.pack_forget()
        else:
            self.font_card.pack(fill="x", padx=(0, 6), pady=(12, 0), after=self.kind_box.master)
            self.design_card.pack(fill="x", padx=(0, 6), pady=(12, 0), before=self._pages_card())

    def _pages_card(self):
        return self.custom_entry.master.master

    def _set_text(self, text):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.schedule()

    def _apply_number_format(self):
        if self.kind.get() == "Page numbers" and not self._loading:
            self._set_text(self.NUMBER_FORMATS.get(self.number_format.get(), "Page {n} of {total}"))

    def _choose_image(self):
        path = filedialog.askopenfilename(parent=self, title="Choose an image",
                                          filetypes=[("Images", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp")],
                                          initialdir=self.app.last_dir)
        if path:
            self.image_path = path
            self.image_label.configure(text=Path(path).name, text_color=C["text"])
            self.schedule()

    def _font_chosen(self, name):
        if name == "Other font file…":
            path = filedialog.askopenfilename(parent=self, title="Choose a font file",
                                              filetypes=[("Fonts", "*.ttf *.otf *.ttc")],
                                              initialdir="/System/Library/Fonts/Supplemental" if IS_MAC else "/")
            if not path:
                self.font_name.set("Helvetica")
                return
            name = Path(path).stem
            self.fonts_map[name] = path
            self.font_menu.configure(values=list(self.fonts_map) + ["Other font file…"])
            self.font_name.set(name)
        self.schedule()

    def _set_position(self, pos):
        self.position = pos
        for p, b in self.pos_buttons.items():
            active = p == pos
            b.configure(fg_color=C["accent"] if active else "transparent",
                        hover_color=C["accent_hover"] if active else C["nav_hover"],
                        text_color=C["on_accent"] if active else C["muted"])
        self.schedule()

    def _set_color(self, which, hexc):
        if which == "color":
            self.color = hexc
            self.color_btn.configure(fg_color=hexc, hover_color=hexc)
        else:
            self.box_color = hexc
            self.box_btn.configure(fg_color=hexc, hover_color=hexc)
        self.schedule()

    def _pick(self, which):
        from tkinter import colorchooser
        current = self.color if which == "color" else self.box_color
        result = colorchooser.askcolor(color=current, parent=self, title="Choose a colour")
        if result and result[1]:
            self._set_color(which, result[1])

    # ---------------------------------------------------------------- settings per kind
    def _collect(self) -> dict:
        d = dict(text=self.text.get("1.0", "end").rstrip("\n"), font=self.font_name.get(), size=self.size.get(),
                 color=self.color, opacity=self.opacity.get(), angle=self.angle.get(), position=self.position,
                 mx=self.mx.get(), my=self.my.get(), design=self.design.get(), box=self.box_color,
                 radius=self.radius.get(), padding=self.padding.get(), border=self.border.get(),
                 align=self.align.get(), layer=self.layer.get(), pages=self.pages_mode.get(),
                 custom=self.pages_custom.get(), skip=self.skip.get(), start=self.start.get(),
                 prefix=self.prefix.get(), digits=self.digits.get(), suffix=self.suffix.get(),
                 width=self.width.get(), white=self.white.get(), image=self.image_path,
                 number_format=self.number_format.get())
        return d

    def _load_kind(self, kind):
        self._loading = True
        d = dict(self.DEFAULTS[kind])
        d.update(self.settings.get(kind, {}))
        self.kind.set(kind)
        self._set_text(d.get("text", ""))
        font = d.get("font", "Helvetica")
        self.font_name.set(font if font in self.fonts_map else "Helvetica")
        self.size.set(d["size"])
        self._set_color("color", d["color"])
        self.opacity.set(d["opacity"])
        self.angle.set(d["angle"])
        self.direction.set(next((k for k, v in self.DIRECTIONS.items() if v == d["angle"]), ""))
        self._set_position(d["position"])
        self.mx.set(d["mx"])
        self.my.set(d["my"])
        self.design.set(d["design"])
        self._set_color("box", d["box"])
        self.radius.set(d["radius"])
        self.padding.set(d["padding"])
        self.border.set(d["border"])
        self.align.set(d["align"])
        self.layer.set(d["layer"])
        self.pages_mode.set(d["pages"])
        self.pages_custom.set(d["custom"])
        self.skip.set(d["skip"])
        self.start.set(str(d.get("start", "1")))
        self.prefix.set(d.get("prefix", ""))
        self.digits.set(str(d.get("digits", "5")))
        self.suffix.set(d.get("suffix", ""))
        self.width.set(d.get("width", 40))
        self.white.set(d.get("white", True))
        self.image_path = d.get("image", "") if os.path.isfile(d.get("image", "") or "") else ""
        self.number_format.set(d.get("number_format", "Page 1 of 9"))
        self._loading = False
        self._build_kind_box()
        self.schedule()

    def _kind_changed(self):
        previous = getattr(self, "_current_kind", self.KINDS[0])
        self.settings[previous] = self._collect()
        self._current_kind = self.kind.get()
        self._load_kind(self.kind.get())

    def _remember(self):
        self.settings[self.kind.get()] = self._collect()
        data = load_settings()
        data["stamp"] = self.settings
        save_settings(data)

    # ---------------------------------------------------------------- spec + preview
    @staticmethod
    def _rgb(hexc):
        hexc = hexc.lstrip("#")
        return tuple(int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))

    def spec(self) -> E.StampSpec:
        kind = self.kind.get()
        pages = {"All": "all", "Odd": "odd", "Even": "even"}.get(self.pages_mode.get(), self.pages_custom.get() or "all")

        def num(var, default):
            try:
                return int(float(var.get()))
            except (ValueError, tk.TclError):
                return default

        style = E.StampStyle(font=self.fonts_map.get(self.font_name.get(), "helv"), size=self.size.get(),
                             color=self._rgb(self.color), opacity=self.opacity.get() / 100, angle=self.angle.get(),
                             position=self.position, margin_x=self.mx.get(), margin_y=self.my.get(),
                             design=self.DESIGNS.get(self.design.get(), "plain"), box_color=self._rgb(self.box_color),
                             padding=self.padding.get(), border_width=self.border.get(), radius=self.radius.get(),
                             align={"Left": "left", "Right": "right"}.get(self.align.get(), "center"),
                             behind=self.layer.get() == "Behind content")
        return E.StampSpec(kind="image" if kind == "Image" else "text", text=self.text.get("1.0", "end").rstrip("\n"),
                           style=style, pages=pages, skip_first=self.skip.get(), start=num(self.start, 1),
                           bates_prefix=self.prefix.get(), bates_digits=num(self.digits, 0),
                           bates_suffix=self.suffix.get(), image=self.image_path, image_width_mm=self.width.get(),
                           remove_white=self.white.get())

    def load(self, path):
        if self.doc is not None:
            self.doc.close()
        self.doc = pymupdf.open(path)
        if self.doc.needs_pass:
            self.doc.authenticate(self.app.passwords.get(path, ""))
        self.path, self.pno = path, 0
        self.schedule()

    def accept_files(self, paths):
        self.file.set(paths[0])

    def go(self, step):
        if self.doc is not None:
            self.pno = min(max(self.pno + step, 0), self.doc.page_count - 1)
            self.schedule(0)

    def schedule(self, delay=220):
        if self._loading:
            return
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(delay, self.render_preview)

    def render_preview(self):
        self._after = None
        self.preview.configure(bg=col("card"))
        if self.doc is None:
            self.preview.configure(image="", text="Choose a PDF to see a live preview", fg=col("muted"),
                                   font=self.app.fonts["body"], width=40, height=12)
            self.page_label.configure(text="")
            return
        spec = self.spec()
        notes = []
        try:
            E._stamp_targets(self.doc.page_count, spec)
        except E.PDFToolError as exc:
            notes.append(str(exc))
        if spec.kind == "text":
            try:
                sample = E._stamp_text(spec, spec.start, spec.start, self.pno, self.doc.page_count, Path(self.path).stem)
                miss = E.missing_glyphs(spec.style.font, sample)
                if miss:
                    notes.append(f"⚠ This font has no {' '.join(miss)} — choose another (e.g. Arial).")
            except E.PDFToolError as exc:
                notes.append(str(exc))
        elif not spec.image:
            notes.append("Choose an image to stamp.")
        if spec.style.behind:
            notes.append("“Behind content” is hidden on scanned pages — use On top for scans.")
        try:
            height = max(300, min(520, self.winfo_height() - 190))
            png = E.stamp_preview(self.doc, self.pno, spec, height=height, stem=Path(self.path).stem)
            self.photo = photo_from_png(png)
            self.preview.configure(image=self.photo, text="", width=0, height=0)
        except Exception as exc:
            notes.append(f"Preview unavailable: {exc}")
        self.page_label.configure(text=f"Page {self.pno + 1} of {self.doc.page_count}")
        self.note.configure(text="\n".join(notes))

    def on_appearance(self):
        self.preview.configure(bg=col("card"), highlightbackground=col("border"))

    def run(self):
        path = self.file.get()
        if not path:
            return
        spec = self.spec()
        out = filedialog.asksaveasfilename(parent=self, title="Save stamped PDF as", defaultextension=".pdf",
                                           filetypes=PDF_TYPES, initialdir=str(Path(path).parent),
                                           initialfile=f"{Path(path).stem}_stamped.pdf")
        if not out:
            return
        self._remember()

        def done(r):
            lines = [f"{r['pages']} page(s) stamped  ·  saved as {Path(r['output']).name}"] + r["warnings"]
            lines.append("The stamped file is now loaded here, so you can add another stamp on top "
                         "(e.g. a watermark after page numbers).")
            self.file.set(r["output"])
            self.app.finished(f"{self.kind.get()} added", lines, r["output"],
                              status="warning" if r["warnings"] else "success")

        self.app.run_task(f"Stamping {Path(path).name}", E.stamp_pdf,
                          dict(input_path=path, output=out, spec=spec, password=self.app.passwords.get(path)), done)


# --------------------------------------------------------------------------
# Redaction preview: see what will be removed, draw / delete boxes
# --------------------------------------------------------------------------
class PreviewWindow(ctk.CTkToplevel):
    MATCH = "#FF4D6D"
    AREA = "#22D3EE"

    def __init__(self, app: "App", page: RedactPage, path: str, password: str | None):
        super().__init__(app, fg_color=C["bg"])
        self.app, self.page = app, page
        f = app.fonts
        self.title(f"Redaction preview — {Path(path).name}")
        self.doc = pymupdf.open(path)
        if self.doc.needs_pass:
            self.doc.authenticate(password or "")
        self.spec = page.spec(with_areas=False)
        self.compiled = E.compile_patterns(self.spec.patterns)
        self.tessdata = E.find_tessdata() if self.spec.use_ocr else None
        self.areas = {k: list(v) for k, v in page.areas.items()}
        self.everywhere = page.everywhere.get()
        self.box_terms: list = []
        self.hits: dict = {}
        self.pno = 0
        screen_h = self.winfo_screenheight()
        first = self.doc[0].rect
        self.zoom = max(0.5, min(1.8, (screen_h - 280) / max(first.height, 1)))
        self._drag = None

        bar = ctk.CTkFrame(self, fg_color=C["sidebar"], corner_radius=0)
        bar.pack(fill="x")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)
        secondary_button(inner, "‹  Prev", lambda: self.go(-1), width=80).pack(side="left")
        self.page_label = ctk.CTkLabel(inner, text="", font=f["body_bold"], text_color=C["text"], width=250)
        self.page_label.pack(side="left", padx=6)
        secondary_button(inner, "Next  ›", lambda: self.go(1), width=80).pack(side="left")
        secondary_button(inner, "−", lambda: self.set_zoom(1 / 1.2), width=36).pack(side="left", padx=(18, 2))
        secondary_button(inner, "+", lambda: self.set_zoom(1.2), width=36).pack(side="left")
        primary_button(inner, "Done", self.close, width=90).pack(side="right")
        secondary_button(inner, "Clear page", self.clear_page, width=100).pack(side="right", padx=6)
        secondary_button(inner, "Undo box", self.undo, width=90).pack(side="right")

        legend = ctk.CTkFrame(self, fg_color="transparent")
        legend.pack(fill="x", padx=16, pady=(8, 6))
        ctk.CTkLabel(legend, text="■", text_color=self.MATCH, font=f["body"]).pack(side="left")
        ctk.CTkLabel(legend, text="will be removed", font=f["small"], text_color=C["text"]).pack(side="left", padx=(4, 16))
        ctk.CTkLabel(legend, text="■", text_color=self.AREA, font=f["body"]).pack(side="left")
        ctk.CTkLabel(legend, text="your boxes", font=f["small"], text_color=C["text"]).pack(side="left", padx=(4, 16))
        ctk.CTkLabel(legend, text="Drag to draw a box  ·  right-click (or Ctrl-click) a box to delete  ·  ← → change page",
                     font=f["small"], text_color=C["muted"]).pack(side="left")

        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frame, background="#05080F", highlightthickness=0, cursor="crosshair")
        vs = ctk.CTkScrollbar(frame, orientation="vertical", command=self.canvas.yview)
        hs = ctk.CTkScrollbar(frame, orientation="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        c = self.canvas
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        for seq in ("<Button-2>", "<Button-3>", "<Control-Button-1>"):
            c.bind(seq, self.on_delete)
        c.bind("<MouseWheel>", self.on_wheel)
        c.bind("<Shift-MouseWheel>", lambda e: self.on_wheel(e, horizontal=True))
        c.bind("<Button-4>", lambda e: c.yview_scroll(-3, "units"))
        c.bind("<Button-5>", lambda e: c.yview_scroll(3, "units"))
        self.bind("<Left>", lambda e: self.go(-1))
        self.bind("<Right>", lambda e: self.go(1))
        self.bind("<Command-z>" if IS_MAC else "<Control-z>", lambda e: self.undo())
        self.protocol("WM_DELETE_WINDOW", self.close)

        width = max(int(first.width * self.zoom) + 60, 860)
        self.geometry(f"{min(width, self.winfo_screenwidth() - 80)}x{int(screen_h - 120)}+60+30")
        self.minsize(760, 520)
        if self.everywhere and any(self.areas.values()):
            self.box_terms = E.boxed_texts(self.doc, self.areas, self.spec.use_ocr, self.tessdata)
        self.render()
        self.transient(app)
        self.after(80, self.lift)
        self.after(100, self.focus_force)

    def _areas_changed(self):
        if self.everywhere:
            self.box_terms = E.boxed_texts(self.doc, self.areas, self.spec.use_ocr, self.tessdata)
            self.hits.clear()
        self.render()

    def page_hits(self, pno: int) -> list:
        if pno not in self.hits:
            spec = E.RedactionSpec(terms=self.spec.terms + self.box_terms, patterns=self.spec.patterns,
                                   use_ocr=self.spec.use_ocr)
            self.hits[pno] = []
            if spec.has_search():
                self.configure(cursor="watch")
                self.update_idletasks()
                try:
                    self.hits[pno] = E.preview_hits(self.doc[pno], spec, self.compiled, self.tessdata)
                finally:
                    self.configure(cursor="")
        return self.hits[pno]

    def render(self):
        import base64
        z, c = self.zoom, self.canvas
        png = E.render_page_png(self.doc, self.pno, z)
        self.photo = tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
        c.delete("all")
        m = 20
        c.create_rectangle(m + 4, m + 6, m + self.photo.width() + 4, m + self.photo.height() + 6,
                           fill="#000000", outline="")
        c.create_image(m, m, anchor="nw", image=self.photo)
        c.configure(scrollregion=(0, 0, self.photo.width() + 2 * m, self.photo.height() + 2 * m))
        self._m = m
        hits = self.page_hits(self.pno)
        for r in hits:
            c.create_rectangle(m + r.x0 * z, m + r.y0 * z, m + r.x1 * z, m + r.y1 * z, outline=self.MATCH, width=2)
        for (x0, y0, x1, y1) in self.areas.get(self.pno, []):
            c.create_rectangle(m + x0 * z, m + y0 * z, m + x1 * z, m + y1 * z, outline=self.AREA, width=2)
        boxes = len(self.areas.get(self.pno, []))
        self.page_label.configure(text=f"Page {self.pno + 1} of {self.doc.page_count}   ·   {len(hits)} found   ·   "
                                       f"{boxes} box{'es' if boxes != 1 else ''}")

    def go(self, step: int):
        new = min(max(self.pno + step, 0), self.doc.page_count - 1)
        if new != self.pno:
            self.pno = new
            self.render()
            self.canvas.yview_moveto(0)

    def set_zoom(self, factor: float):
        self.zoom = max(0.3, min(4.0, self.zoom * factor))
        self.render()

    def _point(self, event):
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def on_press(self, event):
        x, y = self._point(event)
        self._drag = (x, y, self.canvas.create_rectangle(x, y, x, y, outline=self.AREA, width=2, dash=(5, 3)))

    def on_drag(self, event):
        if self._drag:
            x0, y0, item = self._drag
            x, y = self._point(event)
            self.canvas.coords(item, x0, y0, x, y)

    def on_release(self, event):
        if not self._drag:
            return
        x0, y0, item = self._drag
        self._drag = None
        x1, y1 = self._point(event)
        self.canvas.delete(item)
        if abs(x1 - x0) < 4 or abs(y1 - y0) < 4:
            return
        rect, z, m = self.doc[self.pno].rect, self.zoom, self._m
        box = (max((min(x0, x1) - m) / z, rect.x0), max((min(y0, y1) - m) / z, rect.y0),
               min((max(x0, x1) - m) / z, rect.x1), min((max(y0, y1) - m) / z, rect.y1))
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            return
        self.areas.setdefault(self.pno, []).append(box)
        self._areas_changed()

    def on_delete(self, event):
        x, y = self._point(event)
        px, py = (x - self._m) / self.zoom, (y - self._m) / self.zoom
        boxes = self.areas.get(self.pno, [])
        for i in range(len(boxes) - 1, -1, -1):
            x0, y0, x1, y1 = boxes[i]
            if x0 <= px <= x1 and y0 <= py <= y1:
                del boxes[i]
                self._areas_changed()
                break
        return "break"

    def on_wheel(self, event, horizontal=False):
        delta = event.delta if IS_MAC else event.delta // 120
        (self.canvas.xview_scroll if horizontal else self.canvas.yview_scroll)(-delta, "units")

    def undo(self):
        boxes = self.areas.get(self.pno, [])
        if boxes:
            boxes.pop()
            self._areas_changed()

    def clear_page(self):
        self.areas[self.pno] = []
        self._areas_changed()

    def close(self):
        self.page.areas = {k: v for k, v in self.areas.items() if v}
        self.page._update_area_info()
        self.doc.close()
        self.destroy()


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------
PAGES = (MergePage, SplitPage, PagesPage, RedactPage, ProtectPage, StampPage, CompressPage, ExcelPage)


class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=C["bg"])
        self.title(APP_NAME)
        self.geometry("1220x800")
        self.minsize(1100, 740)
        family = ".AppleSystemUIFont" if IS_MAC else None      # San Francisco, the macOS system font
        mono = "Menlo" if IS_MAC else "DejaVu Sans Mono"

        def font(size, weight="normal", fam=family):
            return ctk.CTkFont(family=fam, size=size, weight=weight) if fam else ctk.CTkFont(size=size, weight=weight)

        self.fonts = {"title": font(28, "bold"), "h2": font(18, "bold"), "h3": font(15, "bold"),
                      "body": font(13), "body_bold": font(13, "bold"), "small": font(12),
                      "tiny": font(10, "bold"), "button": font(14, "bold"), "nav": font(14),
                      "brand": font(18, "bold"), "mono": font(12, fam=mono)}
        self.images = {p.stem: tk.PhotoImage(file=str(p)) for p in ASSETS.glob("*.png")}
        self.passwords: dict = {}
        docs = Path.home() / "Documents"
        self.last_dir = str(docs if docs.is_dir() else Path.home())
        self.queue: queue.Queue = queue.Queue()
        self.busy = False
        self.last_output: str | None = None
        self.run_buttons: list = []
        self.pages: dict = {}
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self.show("merge")
        try:
            self.iconphoto(True, self.images["logo_256"])      # Dock / taskbar icon
        except tk.TclError:
            pass
        if IS_MAC:
            self.createcommand("::tk::mac::OpenDocument", self.open_documents)
            self.createcommand("tkAboutDialog", self.show_about)
            self.createcommand("::tk::mac::Quit", self.destroy)
        self.after(80, self._poll)
        self.after(300, self._startup_checks)

    # ------------------------------------------------------------------ layout
    def _build_sidebar(self):
        f = self.fonts
        side = ctk.CTkFrame(self, fg_color=C["sidebar"], corner_radius=0, width=250, border_width=0)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(24, 20))
        ctk.CTkLabel(brand, text="", image=self.images["logo_44"]).pack(side="left")
        words = ctk.CTkFrame(brand, fg_color="transparent")
        words.pack(side="left", padx=12)
        ctk.CTkLabel(words, text=APP_NAME, font=f["brand"], text_color=C["text"]).pack(anchor="w")
        ctk.CTkLabel(words, text="SECURE · ON-DEVICE", font=f["tiny"], text_color=C["accent"]).pack(anchor="w")
        ctk.CTkLabel(side, text="TOOLS", font=f["tiny"], text_color=C["muted"]).pack(anchor="w", padx=26, pady=(0, 8))
        self.nav = {}
        for cls in PAGES:
            btn = ctk.CTkButton(side, text="   " + cls.title, image=self.images[f"{cls.key}_muted"], anchor="w",
                                height=42, corner_radius=12, fg_color="transparent", hover_color=C["nav_hover"],
                                text_color=C["text"], font=f["nav"], command=lambda k=cls.key: self.show(k))
            btn.pack(fill="x", padx=14, pady=2)
            self.nav[cls.key] = btn

        bottom = ctk.CTkFrame(side, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=14, pady=18)
        status = ctk.CTkFrame(bottom, fg_color=C["card2"], corner_radius=14, border_width=1, border_color=C["border"])
        status.pack(fill="x")
        self.status_rows = {}
        for key, text in (("engine", f"Engine  ·  PyMuPDF {pymupdf.__version__}"),
                          ("ocr", "OCR  ·  checking…"),
                          ("offline", "Offline  ·  files stay on this Mac" if IS_MAC else "Offline  ·  files stay local")):
            row = ctk.CTkFrame(status, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=(8 if key == "engine" else 2, 8 if key == "offline" else 2))
            dot = ctk.CTkLabel(row, text="●", font=f["small"], text_color=C["success"], width=14)
            dot.pack(side="left")
            label = ctk.CTkLabel(row, text=text, font=f["small"], text_color=C["muted"], anchor="w")
            label.pack(side="left", padx=6)
            self.status_rows[key] = (dot, label)
        self.appearance = tk.StringVar(value="Dark")
        segmented(bottom, ["Dark", "Light", "Auto"], self.appearance, command=self.set_appearance).pack(
            fill="x", pady=(12, 0))

    def _build_main(self):
        f = self.fonts
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=30, pady=(24, 20))
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        head = ctk.CTkFrame(main, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        self.h_title = ctk.CTkLabel(head, text="", font=f["title"], text_color=C["text"], anchor="w")
        self.h_title.pack(anchor="w")
        self.h_sub = ctk.CTkLabel(head, text="", font=f["body"], text_color=C["muted"], anchor="w")
        self.h_sub.pack(anchor="w", pady=(2, 0))

        content = ctk.CTkFrame(main, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        for cls in PAGES:
            page = cls(content, self)
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_remove()
            self.pages[cls.key] = page

        act = ctk.CTkFrame(main, fg_color=C["card"], corner_radius=16, border_width=1, border_color=C["border"])
        act.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        row = ctk.CTkFrame(act, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=12)
        self.state_dot = ctk.CTkLabel(row, text="●", font=f["body"], text_color=C["muted"], width=16)
        self.state_dot.pack(side="left")
        self.status = ctk.CTkLabel(row, text="Ready", font=f["body"], text_color=C["text"], anchor="w", width=280)
        self.status.pack(side="left", padx=(6, 12))
        self.progress = ctk.CTkProgressBar(row, height=8, corner_radius=4, progress_color=C["card2"],
                                           fg_color=C["card2"])
        self.progress.set(0)
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 14))
        self.log_btn = secondary_button(row, "Activity  ▾", self.toggle_log, width=110)
        self.log_btn.pack(side="right")
        self.reveal_btn = secondary_button(row, "Show in Finder" if IS_MAC else "Show in folder",
                                           lambda: self.last_output and reveal(self.last_output), width=130)
        self.reveal_btn.pack(side="right", padx=6)
        self.open_btn = secondary_button(row, "Open result", lambda: self.last_output and open_path(self.last_output),
                                         width=124)
        self.open_btn.pack(side="right")
        for b in (self.open_btn, self.reveal_btn):
            b.configure(state="disabled")
        self.logbox = ctk.CTkTextbox(act, height=120, corner_radius=10, fg_color=C["card2"], border_width=0,
                                     font=f["mono"], text_color=C["muted"], wrap="word")
        self.logbox.configure(state="disabled")
        self.log_visible = False

    def set_appearance(self, value: str):
        ctk.set_appearance_mode({"Auto": "system"}.get(value, value.lower()))
        self.after(50, lambda: [p.on_appearance() for p in self.pages.values() if hasattr(p, "on_appearance")])

    def show(self, key: str):
        for k, page in self.pages.items():
            (page.grid if k == key else page.grid_remove)()
            btn = self.nav[k]
            active = k == key
            btn.configure(fg_color=C["nav_active"] if active else "transparent",
                          text_color=C["accent"] if active else C["text"],
                          image=self.images[f"{k}_{'accent' if active else 'muted'}"])
        page = self.pages[key]
        self.current = key
        self.h_title.configure(text=page.title)
        self.h_sub.configure(text=page.subtitle)

    def toggle_log(self):
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.logbox.pack(fill="x", padx=16, pady=(0, 14))
            self.log_btn.configure(text="Activity  ▴")
        else:
            self.logbox.pack_forget()
            self.log_btn.configure(text="Activity  ▾")

    # ------------------------------------------------------------------ helpers
    def log(self, message: str):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", message + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def set_state(self, text: str, kind: str = "idle"):
        colour = {"idle": C["muted"], "busy": C["accent"], "success": C["success"],
                  "warning": C["warning"], "error": C["danger"]}[kind]
        self.state_dot.configure(text_color=colour)
        self.status.configure(text=short(text, 52))

    def notify(self, text: str, kind: str = "warning"):
        self.set_state(text, kind)
        self.bell()

    def _startup_checks(self):
        ocr = E.ocr_available()
        dot, label = self.status_rows["ocr"]
        dot.configure(text_color=C["success"] if ocr else C["muted"])
        label.configure(text="OCR  ·  ready" if ocr else "OCR  ·  not installed")
        self.log(f"Ready · PyMuPDF {pymupdf.__version__} · OCR {'available' if ocr else 'not installed'}")
        warning = E.redaction_self_test()
        if warning:
            self.status_rows["engine"][0].configure(text_color=C["warning"])
            self.log("⚠ " + warning)

    def unlock(self, path: str) -> bool:
        if not path.lower().endswith(".pdf") or not E.needs_password(path):
            return True
        if path in self.passwords and E.check_password(path, self.passwords[path]):
            return True
        retry = False
        while True:
            pw = PasswordDialog(self, Path(path).name, retry).run()
            if pw is None:
                return False
            if E.check_password(path, pw):
                self.passwords[path] = pw
                return True
            retry = True

    def open_documents(self, *paths):
        """Files dropped onto the Dock icon or opened with 'Open With'."""
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            return
        page = self.pages[self.current]
        if self.current in ("split", "redact", "excel") and len(paths) > 1:
            self.show("merge")
            page = self.pages["merge"]
        page.accept_files(paths)
        self.deiconify()
        self.lift()

    def show_about(self):
        ResultDialog(self, f"{APP_NAME} {VERSION}",
                     ["Merge, split, redact, compress and convert PDFs to Excel.",
                      "Everything runs on this computer — no file is ever uploaded.",
                      f"PDF engine: PyMuPDF {pymupdf.__version__}  ·  OCR: "
                      f"{'available' if E.ocr_available() else 'not installed'}"]).run()

    # ------------------------------------------------------------------ background jobs
    def run_task(self, label: str, func, kwargs: dict, on_done):
        if self.busy:
            return self.notify("Please wait — another job is still running.")
        self.busy = True
        for b in self.run_buttons:
            b.configure(state="disabled")
        self.progress.set(0)
        self.progress.configure(progress_color=C["accent"])
        self.set_state(label + "…", "busy")
        self.log(f"▶ {label}…")
        q = self.queue

        def progress(fraction: float, message: str = ""):
            q.put(("progress", fraction, message))

        def work():
            try:
                q.put(("done", on_done, func(progress=progress, **kwargs)))
            except E.PDFToolError as exc:
                q.put(("error", str(exc), None))
            except Exception as exc:
                q.put(("error", f"Something went wrong: {exc}", traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()

    def _idle(self):
        self.busy = False
        for b in self.run_buttons:
            b.configure(state="normal")

    def _poll(self):
        try:
            while True:
                item = self.queue.get_nowait()
                if item[0] == "progress":
                    self.progress.set(item[1])
                    if item[2]:
                        self.set_state(item[2], "busy")
                elif item[0] == "done":
                    self._idle()
                    self.progress.set(1)
                    try:
                        item[1](item[2])
                    except Exception:
                        self.log(traceback.format_exc())
                elif item[0] == "error":
                    self._idle()
                    self.progress.set(0)
                    self.progress.configure(progress_color=C["card2"])
                    self.set_state("Stopped — " + item[1], "error")
                    self.log("✖ " + item[1])
                    if item[2]:
                        self.log(item[2])
                    ResultDialog(self, "That didn't work", [item[1]], status="error").run()
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def finished(self, heading: str, lines, output: str | None, status: str = "success"):
        self.set_state(heading, status)
        self.log(("✔ " if status == "success" else "⚠ ") + heading)
        for ln in lines:
            self.log("   " + ln.replace("\n", "\n   "))
        self.last_output = output
        for b in (self.open_btn, self.reveal_btn):
            b.configure(state="normal" if output else "disabled")
        ResultDialog(self, heading, lines, status=status, output=output).run()


def main():
    mac_set_app_name(APP_NAME)
    app = App()
    files = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if files:
        app.after(400, lambda: app.open_documents(*files))
    app.mainloop()


if __name__ == "__main__":
    main()
