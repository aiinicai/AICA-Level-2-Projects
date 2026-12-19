"""Exports: each format runs on its own, so one failure never stops the others."""
from __future__ import annotations

import datetime
import os
import re
import traceback

from . import content as C
from . import rules as R
from .excel_export import build_xlsx
from .masterfile import build_masterfile
from .pdf_report import build_pdf
from .word_report import build_docx

FORMATS = {"pdf": ("PDF", ".pdf", build_pdf), "word": ("Word", ".docx", build_docx), "excel": ("Excel", ".xlsx", build_xlsx)}


def _slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:50]


def export(ctx: C.Context, out_dir: str, formats=("pdf", "word", "excel"), what="full"):
    """what: 'full' | a section id | 'masterfile'.  Returns (saved_paths, errors[list of (format, message)])."""
    os.makedirs(out_dir, exist_ok=True)
    if what == "masterfile":
        sections, title = build_masterfile(ctx.res, ctx.group, ctx.company), "Transfer Pricing Master File"
        formats = [f for f in formats if f in ("pdf", "word")]
    elif what == "full":
        sections, title = C.build_all(ctx), "Kuwait DMTT Pillar Two Report"
    else:
        sections = [C.build_section(what, ctx)]
        title = sections[0]["title"]
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    saved, errors = [], []
    for f in formats:
        label, ext, fn = FORMATS[f]
        path = os.path.join(out_dir, f"{_slug(title)}_{stamp}{ext}")
        try:
            fn(path, sections, title, ctx.group_name, ctx.res, ctx.company)
            if not os.path.exists(path) or os.path.getsize(path) == 0:
                raise RuntimeError("file was not created")
            saved.append(path)
        except Exception as ex:  # noqa: BLE001
            errors.append((label, f"{type(ex).__name__}: {ex}\n{traceback.format_exc(limit=3)}"))
    return saved, errors


def export_pack(ctx: C.Context, out_dir: str):
    """Full deliverable pack: full report in 3 formats, every single analysis, and the Master File."""
    saved, errors = [], []
    pack = os.path.join(out_dir, "Deliverable_Pack_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    s, e = export(ctx, pack, what="full")
    saved += s
    errors += e
    s, e = export(ctx, pack, what="masterfile")
    saved += s
    errors += e
    for sid, _ in C.SECTION_ORDER:
        s, e = export(ctx, os.path.join(pack, "analyses"), what=sid)
        saved += s
        errors += e
    return saved, errors
