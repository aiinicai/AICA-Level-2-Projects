"""Redline: a Word document showing what changed between two versions of the financial statements -
deleted words struck through in red, new words underlined in blue, each change under the heading it sits in."""
import difflib
import io
import re

from docx import Document
from docx.shared import Pt, RGBColor

from .richtext import plain

SKIP = {"doc", "pb", "index", "reserved", "attach", "doc_title"}
TOKEN = re.compile(r"\s+|[^\s]+")


def flatten(blocks, where=""):
    """[(where, line)] for every heading, paragraph and table row, in reading order."""
    out = []
    for b in blocks:
        t = b.get("t")
        if t in SKIP:
            continue
        if t == "section":
            where = plain(str(b.get("text") or ""))
            continue
        if t == "group":
            w = plain(str(b.get("title") or where))
            out.append((w, w))
            out += flatten(b.get("blocks", []), w)
            continue
        if t == "table":
            for r in b.get("rows", []):
                cells = [plain(str(c)) for c in r.get("cells", [])]
                if any(c.strip() for c in cells):
                    out.append((where, "  |  ".join(c for c in cells if c.strip())))
            continue
        for k in ("title", "text", "company", "subtitle"):
            v = b.get(k)
            if isinstance(v, str) and v.strip():
                for ln in plain(v).split("\n"):
                    if ln.strip():
                        out.append((where, ln.strip()))
        for v in b.get("lines", []) or []:
            if isinstance(v, str) and v.strip():
                out.append((where, plain(v)))
    return out


def changes(a_blocks, b_blocks):
    """[(where, kind, old, new)] - kind is Changed, Added or Removed."""
    a, b = flatten(a_blocks), flatten(b_blocks)
    sm = difflib.SequenceMatcher(a=[x[1] for x in a], b=[x[1] for x in b], autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        olds, news = a[i1:i2], b[j1:j2]
        for k in range(max(len(olds), len(news))):
            o = olds[k] if k < len(olds) else None
            n = news[k] if k < len(news) else None
            where = (n or o)[0]
            kind = "Changed" if o and n else ("Added" if n else "Removed")
            out.append((where, kind, o[1] if o else "", n[1] if n else ""))
    return out


def _run(p, text, style=None):
    r = p.add_run(text)
    r.font.size = Pt(10)
    if style == "del":
        r.font.strike = True
        r.font.color.rgb = RGBColor(0xB9, 0x1C, 0x1C)
    elif style == "ins":
        r.font.underline = True
        r.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)
    return r


def _words(p, old, new):
    a, b = TOKEN.findall(old), TOKEN.findall(new)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            _run(p, "".join(a[i1:i2]))
        else:
            if i2 > i1:
                _run(p, "".join(a[i1:i2]), "del")
                if j2 > j1:
                    _run(p, " ")
            if j2 > j1:
                _run(p, "".join(b[j1:j2]), "ins")


def redline_docx(a_blocks, b_blocks, company, label_a, label_b, font="Calibri"):
    ch = changes(a_blocks, b_blocks)
    d = Document()
    st = d.styles["Normal"]
    st.font.name, st.font.size = font, Pt(10)
    d.add_heading(f"{company} - changes between versions", 1)
    p = d.add_paragraph()
    _run(p, f"From: {label_a}\nTo: {label_b}\n")
    _run(p, "Removed text", "del")
    _run(p, "   ")
    _run(p, "New text", "ins")
    _run(p, f"   ·   {len(ch)} change(s)")
    if not ch:
        d.add_paragraph("No differences in the document.")
    last = None
    for where, kind, old, new in ch:
        if where != last:
            d.add_heading(where or "Document", 2)
            last = where
        q = d.add_paragraph(style="List Bullet")
        if kind == "Changed":
            _words(q, old, new)
        elif kind == "Added":
            _run(q, new, "ins")
        else:
            _run(q, old, "del")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue(), len(ch)
