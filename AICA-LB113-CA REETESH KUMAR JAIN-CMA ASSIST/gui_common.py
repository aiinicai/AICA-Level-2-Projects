"""Shared GUI helpers."""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk


def open_path(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def safe_name(s):
    return "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in s).strip().replace(" ", "_") or "Client"


class ScrollFrame(ttk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.inner.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.inner.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")


class FieldForm:
    """Builds labelled inputs from a FIELDS spec: [(group, [(key, label, type), ...]), ...]."""

    def __init__(self, parent, spec, defaults, label_width=40):
        self.vars, self.types = {}, {}
        for group, fields in spec:
            lf = ttk.LabelFrame(parent, text=group, padding=(8, 4))
            lf.pack(fill="x", padx=6, pady=4)
            lf.columnconfigure(1, weight=1)
            for i, (key, label, typ) in enumerate(fields):
                ttk.Label(lf, text=label, width=label_width, anchor="w").grid(row=i, column=0, sticky="w", pady=1)
                var = tk.StringVar(value=str(defaults.get(key, "")))
                if typ.startswith("choice:"):
                    w = ttk.Combobox(lf, textvariable=var, values=typ[7:].split(","), state="readonly", width=24)
                else:
                    w = ttk.Entry(lf, textvariable=var, width=28)
                w.grid(row=i, column=1, sticky="ew", pady=1)
                self.vars[key], self.types[key] = var, typ

    def get(self):
        out, errors = {}, []
        for k, var in self.vars.items():
            v, t = var.get().strip(), self.types[k]
            if t in ("num", "int"):
                try:
                    out[k] = (int(float(v)) if t == "int" else float(v)) if v else 0
                except ValueError:
                    errors.append(k)
            else:
                out[k] = v
        if errors:
            raise ValueError("Please enter numbers in: " + ", ".join(errors))
        return out

    def set(self, data):
        for k, v in data.items():
            if k in self.vars:
                self.vars[k].set(str(v))
