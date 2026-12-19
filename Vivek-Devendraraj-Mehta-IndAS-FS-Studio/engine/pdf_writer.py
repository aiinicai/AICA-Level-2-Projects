"""Direct PDF renderer (ReportLab + pypdf). Print-ready: the company's theme (fonts, colours, lines), page numbering per report
(none / continue / restart, 1 · i · I), a contents page with real page numbers, reserved pages for reports inserted later,
attached PDFs merged in place (and numbered), landscape pages for wide tables, DRAFT watermark and version stamp.
No Word or LibreOffice needed."""
import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, LEGAL, LETTER, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image, KeepTogether, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

from .docstyle import page_label
from .tablefit import _min_total, fit
from .richtext import is_bullet, strip_bullet, to_reportlab

AL = {"L": TA_LEFT, "R": TA_RIGHT, "C": TA_CENTER, "J": TA_JUSTIFY}
SIZES = {"A4": A4, "Letter": LETTER, "Legal": LEGAL}


def _fonts(cfg, family):
    """Registers the theme's font (regular, bold, italic, bold-italic) from the PC's font folder; falls back to the next that exists."""
    files = cfg["doc_themes"]["font_files"]
    for name in [family] + [k for k in files if k != family]:
        for cand in files.get(name, []):
            if all(Path(f).exists() for f in cand[:2]):
                tag = "FS" + "".join(ch for ch in name if ch.isalnum())
                try:
                    reg, bold = cand[0], cand[1]
                    ital = cand[2] if len(cand) > 2 and Path(cand[2]).exists() else reg
                    bi = cand[3] if len(cand) > 3 and Path(cand[3]).exists() else bold
                    for suf, f in (("", reg), ("B", bold), ("I", ital), ("BI", bi)):
                        if tag + suf not in pdfmetrics.getRegisteredFontNames():
                            pdfmetrics.registerFont(TTFont(tag + suf, f))
                    pdfmetrics.registerFontFamily(tag, normal=tag, bold=tag + "B", italic=tag + "I", boldItalic=tag + "BI")
                    return tag, tag + "B", ord("₹") in pdfmetrics.getFont(tag).face.charToGlyph
                except Exception:  # noqa: BLE001 - try the next candidate
                    continue
    return "Helvetica", "Helvetica-Bold", False


class _Mark(Flowable):
    """Zero-size marker: records where a report (section) or a note starts, for numbering and the contents page."""

    def __init__(self, state, kind, info):
        super().__init__()
        self.state, self.kind, self.info = state, kind, info
        self.width = self.height = 0

    def draw(self):
        pg = self.canv.getPageNumber()
        if self.kind == "section":
            self.state["section"] = self.info
            self.state["sec_first"].setdefault(self.info["key"], pg)
        else:
            self.state["notes"].setdefault(self.info, pg)


def page_map(blocks, cfg, company_name="", meta=None, attachments=None):
    """{report key: (first page label, last page label, number of pages)} - what the page numbers will be."""
    info = _render(blocks, cfg, company_name, meta or {}, attachments or {}, None)
    info = _render(blocks, cfg, company_name, meta or {}, attachments or {}, info)
    firsts = sorted(info["sec_first"].items(), key=lambda kv: kv[1])
    total = len(info["labels"])
    out = {}
    for i, (k, pg) in enumerate(firsts):
        last = (firsts[i + 1][1] - 1) if i + 1 < len(firsts) else total
        out[k] = (info["labels"].get(pg, ""), info["labels"].get(last, ""), last - pg + 1)
    out["_total"] = total
    return out


def render_pdf(blocks, cfg, company_name="", meta=None, attachments=None):
    """meta: {stamp, draft}; attachments: {file id: bytes of a PDF} for reports attached in the report set."""
    meta = meta or {}
    attachments = attachments or {}
    first = _render(blocks, cfg, company_name, meta, attachments, None)
    final = _render(blocks, cfg, company_name, meta, attachments, first)
    return _merge_attachments(final, cfg, attachments)


def _render(blocks, cfg, company_name, meta, attachments, prev):
    S = cfg["settings"]
    st = doc_style(blocks, cfg)
    reg, bold, has_rupee = _fonts(cfg, st.get("font", "Calibri"))
    fb = S["fonts"]["currency_fallback"]
    base = float(st.get("base_size", S["fonts"]["base_size"]))
    HEAD, ACC, TXT = (colors.HexColor(st.get("heading_color", "#0B1F3A")), colors.HexColor(st.get("accent_color", "#0F766E")),
                      colors.HexColor(st.get("text_color", "#111827")))
    GREY, RULE = colors.HexColor("#64748B"), colors.HexColor("#CBD5E1")
    PS = SIZES.get(st.get("page_size", "A4"), A4)
    m = float(st.get("margin_cm", 1.9)) * cm
    state = {"section": {}, "sec_first": {}, "notes": {}, "labels": {}, "counter": None, "last_key": None, "numbered": 0}

    def tx(s):
        s = str(s if s is not None else "")
        return to_reportlab(s if has_rupee else s.replace("₹", fb))

    def ps(size=base, b=False, align="L", color=None, lead=None, before=0, after=2, indent=0, italic=False):
        return ParagraphStyle("x", fontName=bold if b else reg, fontSize=size, leading=lead or size * 1.3, alignment=AL[align],
                              textColor=color or TXT, spaceBefore=before, spaceAfter=after, leftIndent=indent)

    def label_for_page(pg):
        """Page number label for physical page pg (also used for the contents page and attached pages)."""
        sec = state["section"]
        if not sec or sec.get("numbering", "None") == "None":
            state["last_key"] = sec.get("key") if sec else None
            return ""
        if sec.get("key") != state["last_key"]:
            state["counter"] = int(sec.get("start") or 1) if (sec.get("numbering") == "Restart" or state["counter"] is None) else state["counter"] + 1
            state["last_key"] = sec.get("key")
        else:
            state["counter"] += 1
        state["numbered"] += 1
        return page_label(state["counter"], sec.get("style", "1"))

    def decorate(canv, doc):
        pg = canv.getPageNumber()
        W, H = canv._pagesize
        lab = label_for_page(pg)
        state["labels"][pg] = lab
        sec = state["section"] or {}
        canv.saveState()
        if meta.get("draft") and st.get("draft_watermark", True):
            canv.setFont(bold, 70)
            canv.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.08))
            canv.translate(W / 2, H / 2)
            canv.rotate(45)
            canv.drawCentredString(0, 0, (cfg["doc_texts"].get("draft.watermark") or "DRAFT"))
            canv.rotate(-45)
            canv.translate(-W / 2, -H / 2)
        hs = st.get("header_style", "Company and section")
        if sec.get("text") and hs != "None" and sec.get("key") not in ("cover", "index"):
            y = H - m * 0.62
            canv.setStrokeColor(ACC)
            canv.setLineWidth(1.0)
            canv.line(m, y, W - m, y)
            canv.setFont(bold, 7.5)
            canv.setFillColor(ACC)
            canv.drawString(m, y + 4, company_name)
            if hs == "Company and section":
                canv.setFont(reg, 7.5)
                canv.setFillColor(GREY)
                canv.drawRightString(W - m, y + 4, sec.get("text", ""))
        foot_y = m * 0.42
        if sec.get("key") not in ("cover",):
            canv.setStrokeColor(RULE)
            canv.setLineWidth(0.4)
            canv.line(m, foot_y + 10, W - m, foot_y + 10)
            canv.setFont(reg, 7)
            canv.setFillColor(GREY)
            left = " · ".join(x for x in (st.get("footer_text", ""), meta.get("stamp", "")) if x)
            if left:
                canv.drawString(m, foot_y, left[:160])
        pos = st.get("number_position", "Bottom right")
        if lab and pos != "None":
            total = (prev or {}).get("numbered") or state["numbered"]
            txt = st.get("number_format", "{n}").replace("{n}", lab).replace("{total}", str(total))
            canv.setFont(reg, 8)
            canv.setFillColor(TXT)
            if pos == "Bottom centre":
                canv.drawCentredString(W / 2, foot_y, txt)
            elif pos == "Bottom left":
                canv.drawString(m, foot_y, txt)
            else:
                canv.drawRightString(W - m, foot_y, txt)
        canv.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=PS, leftMargin=m, rightMargin=m, topMargin=m * 1.05, bottomMargin=m * 0.9,
                          title=company_name, author=company_name, creator=S["app_name"])
    PW, PH = PS
    LW, LH = landscape(PS)
    port = Frame(m, m * 0.9, PW - 2 * m, PH - m * 1.95, id="fp", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    land = Frame(m, m * 0.9, LW - 2 * m, LH - m * 1.95, id="fl", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="port", frames=[port], onPageEnd=decorate, pagesize=PS),
                          PageTemplate(id="land", frames=[land], onPageEnd=decorate, pagesize=landscape(PS))])
    wide_from = int(st.get("wide_table_columns", 9) or 9)
    use_land = bool(st.get("landscape_wide_tables", True))
    lines_style = st.get("total_lines", "Single above, double below")

    tsize, tmin = float(st.get("table_size", base - 0.5)), float(st.get("min_table_size", base - 2))

    def table(b, avail):
        widths, fs = fit(b, avail, reg, bold, tsize, tmin)
        cols = b["cols"]
        pad = (0.45 if len(b["rows"]) > 52 else 0.75) if b.get("compact") else 2.0
        cmds = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
                ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        data = []
        nh = len(b["header"])
        for hrow in b["header"]:
            data.append([Paragraph(tx(c), ps(fs, True, "L" if i == 0 or cols[i]["align"] == "L" else "R", HEAD, after=0)) for i, c in enumerate(hrow)])
        cmds += [("LINEBELOW", (0, nh - 1), (-1, nh - 1), 0.9, ACC), ("VALIGN", (0, 0), (-1, nh - 1), "BOTTOM")]
        if st.get("header_fill", "#FFFFFF").upper() != "#FFFFFF":
            cmds.append(("BACKGROUND", (0, 0), (-1, nh - 1), colors.HexColor(st["header_fill"])))
        for ri, row in enumerate(b["rows"], nh):
            style = row.get("style")
            isb = style in ("total", "grand", "heading", "bold")
            cells = []
            for i, c in enumerate(row["cells"]):
                p = ps(fs, isb, cols[i]["align"], HEAD if style in ("heading", "grand") else None, after=0,
                       indent=0.32 * cm * row.get("indent", 0) if i == 0 else 0)
                t = tx(c)
                cells.append(Paragraph(f"<i>{t}</i>" if style == "group" else t, p))
            data.append(cells)
            if style == "total":
                cmds.append(("LINEABOVE", (1, ri), (-1, ri), 0.5, GREY))
            elif style == "grand":
                if lines_style != "None":
                    cmds.append(("LINEABOVE", (1, ri), (-1, ri), 0.6, HEAD))
                if lines_style == "Single above, double below":
                    cmds += [("LINEBELOW", (1, ri), (-1, ri), 0.5, HEAD), ("LINEBELOW", (1, ri), (-1, ri), 2.2, HEAD)]
                elif lines_style == "Single above and below":
                    cmds.append(("LINEBELOW", (1, ri), (-1, ri), 0.6, HEAD))
                if st.get("total_fill", "#FFFFFF").upper() != "#FFFFFF":
                    cmds.append(("BACKGROUND", (0, ri), (-1, ri), colors.HexColor(st["total_fill"])))
            elif style == "heading" and ri > nh:
                cmds.append(("TOPPADDING", (0, ri), (-1, ri), pad + 3))
        t = Table(data, colWidths=widths, repeatRows=nh, hAlign="LEFT")
        t.setStyle(TableStyle(cmds))
        return [t, Spacer(1, 6)]

    def para_lines(text, size, b_, align, color, before, after, indent):
        out = []
        for line in str(text).split("\n"):
            if not line.strip():
                continue
            if is_bullet(line):
                out.append(Paragraph(tx(strip_bullet(line)), ps(size, b_, align, color, before=0, after=after, indent=indent + 0.45 * cm),
                                     bulletText="•"))
            else:
                out.append(Paragraph(tx(line), ps(size, b_, align, color, before=before, after=after, indent=indent)))
        return out

    def is_wide(b):
        """Landscape when a table cannot fit the portrait width at the normal table size (or has very many columns)."""
        if b.get("t") == "table":
            return len(b["cols"]) >= wide_from or _min_total(b, reg, bold, tsize) > PW - 2 * m
        return b.get("t") == "group" and any(is_wide(x) for x in b["blocks"])

    def render(bl, avail):
        out = []
        for b in bl:
            t = b["t"]
            if t == "section":
                out.append(_Mark(state, "section", b))
            elif t == "pb":
                out.append(PageBreak())
            elif t == "group":
                wide = use_land and is_wide(b)
                inner = render(b["blocks"], (LW - 2 * m) if wide else avail)
                mark = [_Mark(state, "note", str(b.get("note")))] if b.get("note") is not None else []
                if wide:
                    out += [NextPageTemplate("land"), PageBreak()] + mark + inner + [NextPageTemplate("port"), PageBreak()]
                else:
                    out += [CondPageBreak(4 * cm), KeepTogether(mark + inner), Spacer(1, 4)]
            elif t == "cover":
                cs = st.get("cover_style", "Left aligned")
                al = "C" if cs == "Centred" else "L"
                logo = b.get("logo") or ""
                if logo:
                    try:
                        import base64
                        raw = base64.b64decode(logo.split(",", 1)[-1])
                        img = Image(io.BytesIO(raw))
                        r_ = min(4.5 * cm / img.imageWidth, 2.2 * cm / img.imageHeight)
                        img.drawWidth, img.drawHeight = img.imageWidth * r_, img.imageHeight * r_
                        img.hAlign = "CENTER" if al == "C" else "LEFT"
                        out += [Spacer(1, 2 * cm), img]
                    except Exception:  # noqa: BLE001 - a damaged logo must not stop the PDF
                        pass
                out += [Spacer(1, (3.5 if logo else 5.5) * cm), Paragraph(tx(b["company"]), ps(24 if cs != "Minimal" else 18, True, al, HEAD, after=10)),
                        Paragraph(tx(b["title"]), ps(15, False, al, ACC, after=4)), Paragraph(tx(b["subtitle"]), ps(11.5, False, al, after=18))]
                out += [Paragraph(tx(x), ps(9, False, al, GREY, after=1)) for x in b["lines"]]
            elif t == "index":
                out += [Spacer(1, 1.2 * cm), Paragraph(tx(b["title"]), ps(15, True, "L", HEAD, after=14))]
                rows = []
                for e in b["entries"]:
                    pg = (prev or {}).get("sec_first", {}).get(e["key"])
                    rows.append([Paragraph(tx(e["title"]), ps(base + 0.5, True, "L", after=0)),
                                 Paragraph(tx((prev or {}).get("labels", {}).get(pg, "") if pg else ""), ps(base + 0.5, True, "R", after=0))])
                    if e["key"] == "notes" and b.get("notes"):
                        for no, ttl in (prev or {}).get("note_titles", []):
                            np_ = (prev or {}).get("notes", {}).get(str(no))
                            rows.append([Paragraph(tx(f"{no}. {ttl}"), ps(base - 0.5, False, "L", GREY, after=0, indent=0.5 * cm)),
                                         Paragraph(tx((prev or {}).get("labels", {}).get(np_, "") if np_ else ""), ps(base - 0.5, False, "R", GREY, after=0))])
                tbl = Table(rows, colWidths=[avail * 0.85, avail * 0.15], hAlign="LEFT")
                tbl.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                         ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
                out.append(tbl)
            elif t == "reserved":
                n = b["pages"]
                if b.get("kind") == "attach" and b.get("attachment") in attachments:
                    n = _page_count(attachments[b["attachment"]]) or n
                    state.setdefault("attach_pages", {})[b["key"]] = {"file": b["attachment"], "count": n}
                for i in range(n):
                    if i:
                        out.append(PageBreak())
                    out.append(_AttachMark(state, b["key"], i))
                    if b.get("kind") != "attach":
                        out += [Spacer(1, 6 * cm), Paragraph(tx(b["title"]), ps(14, True, "C", HEAD, after=10)),
                                Paragraph(tx(b["text"]), ps(base, False, "C", GREY))]
            elif t == "doc_title":
                out.append(Paragraph(tx(b["text"]), ps(14, True, "L", HEAD, after=10)))
            elif t == "stmt_head":
                out += [Paragraph(tx(b["company"]), ps(12.5, True, "L", ACC, after=1)), Paragraph(tx(b["title"]), ps(10.5, True, "L", HEAD, after=1)),
                        Paragraph(f"<i>{tx(b['unit_note'])}</i>", ps(8, False, "L", GREY, after=8))]
            elif t == "h2":
                out.append(Paragraph(tx(b["text"]), ps(base + 1.2, True, "L", ACC, before=6, after=4)))
            elif t == "p":
                out += para_lines(b["text"], base - 0.8 if b.get("small") else base, b.get("bold", False), "J",
                                  HEAD if b.get("bold") else None, 3 if b.get("bold") else 0, 3, 0.6 * cm * b.get("indent", 0))
            elif t == "table":
                out += table(b, avail)
            elif t == "sign":
                def col(lines, right=False):
                    return [Paragraph(tx(x) if x else "&nbsp;", ps(base - 0.6, j == 1 or (right and j == 0), after=0)) for j, x in enumerate(lines)]
                tb = Table([[col(b["left"]), col(b["right"], True)]], colWidths=[avail / 2] * 2, hAlign="LEFT")
                tb.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
                out.append(KeepTogether([Spacer(1, 12), tb, Spacer(1, 6)] + [Paragraph(tx(x), ps(base - 0.6, after=0)) for x in b["foot"]]))
        return out

    doc.build(render(blocks, PW - 2 * m))
    info = {k: state[k] for k in ("sec_first", "notes", "labels", "numbered")}
    info["attach_pages"] = state.get("attach_pages", {})
    info["attach_at"] = state.get("attach_at", {})
    info["note_titles"] = _note_titles(blocks)
    info["pdf"] = buf.getvalue()
    info["page_size"] = PS
    info["font"] = reg
    info["number_position"] = st.get("number_position", "Bottom right")
    info["number_format"] = st.get("number_format", "{n}")
    info["margin"] = m
    return info


class _AttachMark(Flowable):
    def __init__(self, state, key, i):
        super().__init__()
        self.state, self.key, self.i = state, key, i
        self.width = self.height = 0

    def draw(self):
        self.state.setdefault("attach_at", {}).setdefault(self.key, []).append(self.canv.getPageNumber())


def doc_style(blocks, cfg):
    """The company's look travels with the document (first block); previews of single notes use the default theme."""
    st = next((b["style"] for b in blocks if b.get("t") == "doc"), None)
    if st is None:
        th = cfg["doc_themes"]
        st = dict(th["themes"][th["default"]])
    return st


def _note_titles(blocks):
    out = []

    def walk(bl):
        for b in bl:
            if b.get("t") == "group" and b.get("note") is not None:
                out.append((b["note"], b.get("title", "")))
    walk(blocks)
    return out


def _page_count(data):
    try:
        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(data)).pages)
    except Exception:  # noqa: BLE001
        return 0


def _merge_attachments(info, cfg, attachments):
    """Replaces the placeholder pages of each attached report with the attachment's pages and stamps their page numbers."""
    if not info.get("attach_pages"):
        return info["pdf"]
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    base = PdfReader(io.BytesIO(info["pdf"]))
    w = PdfWriter()
    repl = {}
    for key, a in info["attach_pages"].items():
        pages = info["attach_at"].get(key, [])
        src = PdfReader(io.BytesIO(attachments[a["file"]]))
        for i, pg in enumerate(pages):
            if i < len(src.pages):
                repl[pg] = src.pages[i]
    for i, page in enumerate(base.pages, start=1):
        if i in repl:
            p = w.add_page(repl[i])  # attach to the writer first, then stamp the page number on it
            lab = info["labels"].get(i, "")
            if lab and info["number_position"] != "None":
                W, H = float(p.mediabox.width), float(p.mediabox.height)
                ov = io.BytesIO()
                c = canvas.Canvas(ov, pagesize=(W, H))
                c.setFont(info["font"], 8)
                txt = info["number_format"].replace("{n}", lab).replace("{total}", str(info["numbered"]))
                y = info["margin"] * 0.42
                if info["number_position"] == "Bottom centre":
                    c.drawCentredString(W / 2, y, txt)
                elif info["number_position"] == "Bottom left":
                    c.drawString(info["margin"], y, txt)
                else:
                    c.drawRightString(W - info["margin"], y, txt)
                c.save()
                p.merge_page(PdfReader(io.BytesIO(ov.getvalue())).pages[0])
        else:
            w.add_page(page)
    w.add_metadata({k: v for k, v in (base.metadata or {}).items() if isinstance(v, str)})
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()
