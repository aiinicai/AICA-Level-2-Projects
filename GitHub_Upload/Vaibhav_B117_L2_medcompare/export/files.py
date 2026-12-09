"""Saving and opening exported files (all local, no network)."""
from __future__ import annotations

import os
import subprocess
import sys

from .excel import write_excel
from .model import ExportModel, sanitise_filename
from .pdf import write_pdf


def unique_path(folder: str, base: str, ext: str) -> str:
    """folder/base.ext, or folder/base (2).ext when it already exists (never silently overwrite)."""
    base = sanitise_filename(base)
    p = os.path.join(folder, f"{base}.{ext}")
    i = 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{base} ({i}).{ext}")
        i += 1
    return p


def export_files(model: ExportModel, folder: str, base: str | None = None, excel: bool = True, pdf: bool = True,
                 overwrite: bool = False) -> list[str]:
    """Write the requested files from the single shared model. Returns the paths written."""
    os.makedirs(folder, exist_ok=True)
    base = sanitise_filename(base or model.default_name)
    out: list[str] = []
    for want, ext, fn in ((excel, "xlsx", write_excel), (pdf, "pdf", write_pdf)):
        if not want:
            continue
        p = os.path.join(folder, f"{base}.{ext}") if overwrite else unique_path(folder, base, ext)
        fn(model, p)
        out.append(p)
    return out


def open_file(path: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606  (local file, user-initiated)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def show_in_folder(path: str) -> None:
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])
