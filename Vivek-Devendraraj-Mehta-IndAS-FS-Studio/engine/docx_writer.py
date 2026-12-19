"""Renders the document model to an editable, print-ready Word (.docx) file: the company's theme, one Word section per report
(page numbers none / continue / restart, 1 · i · I), a contents page whose page numbers are Word fields (filled when the file
is opened - Word asks to update fields), reserved pages, attached Word reports merged in place (docxcompose), landscape
pages for wide tables, bold / italic / underline and bullets, version stamp in the footer."""
import io

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .richtext import is_bullet, runs, strip_bullet

AL = {"L": WD_ALIGN_PARAGRAPH.LEFT, "R": WD_ALIGN_PARAGRAPH.RIGHT, "C": WD_ALIGN_PARAGRAPH.CENTER, "J": WD_ALIGN_PARAGRAPH.JUSTIFY}
PAPER = {"A4": (21.0, 29.7), "Letter": (21.59, 27.94), "Legal": (21.59, 35.56)}
FMT = {"1": "decimal", "i": "lowerRoman", "I": "upperRoman"}


def _rgb(hexs):
    h = str(hexs).lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _shade(cell, hexs):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), str(hexs).lstrip("#"))
    tcPr.append(shd)


def _borders(cell, top=None, bottom=None, color="94A3B8"):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side, val in (("top", top), ("bottom", bottom)):
        if val:
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), val)
            e.set(qn("w:sz"), "6" if val == "single" else "4")
            e.set(qn("w:color"), color)
            b.append(e)
    tcPr.append(b)


def _no_table_borders(table):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "nil")
        b.append(e)
    tblPr.append(b)


def _fixed(table):
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(lay)


def _field(par, code, size=None, bold=False):
    """A Word field (PAGE, NUMPAGES, PAGEREF ...) - Word fills in the value."""
    def run_el():
        r = par.add_run()
        if size:
            r.font.size = Pt(size)
        r.bold = bold
        return r
    r = run_el()
    f = OxmlElement("w:fldChar")
    f.set(qn("w:fldCharType"), "begin")
    r._r.append(f)
    r = run_el()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {code} "
    r._r.append(it)
    r = run_el()
    f = OxmlElement("w:fldChar")
    f.set(qn("w:fldCharType"), "separate")
    r._r.append(f)
    r = run_el()
    r.text = "#"
    r = run_el()
    f = OxmlElement("w:fldChar")
    f.set(qn("w:fldCharType"), "end")
    r._r.append(f)


def _bookmark(par, name, bid):
    s = OxmlElement("w:bookmarkStart")
    s.set(qn("w:id"), str(bid))
    s.set(qn("w:name"), name)
    e = OxmlElement("w:bookmarkEnd")
    e.set(qn("w:id"), str(bid))
    par._p.insert(0, s)
    par._p.append(e)


def _pg_num(section, numbering, start, style):
    sectPr = section._sectPr
    old = sectPr.find(qn("w:pgNumType"))
    if old is not None:
        sectPr.remove(old)
    pg = OxmlElement("w:pgNumType")
    pg.set(qn("w:fmt"), FMT.get(style, "decimal"))
    if numbering == "Restart":
        pg.set(qn("w:start"), str(int(start or 1)))
    sectPr.append(pg)


def _update_fields_on_open(doc):
    s = doc.settings.element
    u = OxmlElement("w:updateFields")
    u.set(qn("w:val"), "true")
    s.append(u)


def render_docx(blocks, cfg, company_name="", meta=None, attachments=None):
    """attachments: {file id: (kind 'docx'|'pdf', bytes)} for reports attached in the report set."""
    from .pdf_writer import doc_style
    meta = meta or {}
    attachments = attachments or {}
    S = cfg["settings"]
    st = doc_style(blocks, cfg)
    base = float(st.get("base_size", S["fonts"]["base_size"]))
    HEAD, ACC, TXT = st.get("heading_color", "#0B1F3A"), st.get("accent_color", "#0F766E"), st.get("text_color", "#111827")
    doc = Document()
    sty = doc.styles["Normal"]
    sty.font.name = st.get("font", S["fonts"]["docx"])
    sty.element.rPr.rFonts.set(qn("w:eastAsia"), sty.font.name)
    sty.font.size = Pt(base)
    sty.font.color.rgb = _rgb(TXT)
    sty.paragraph_format.space_after = Pt(3)
    for name in ("Header", "Footer"):
        try:
            doc.styles[name].paragraph_format.tab_stops.clear_all()  # Word's default centre/right tabs would misplace ours
        except KeyError:
            pass
    pw, ph = PAPER.get(st.get("page_size", "A4"), PAPER["A4"])
    mar = float(st.get("margin_cm", 1.9))
    wide_from = int(st.get("wide_table_columns", 9) or 9)
    use_land = bool(st.get("landscape_wide_tables", True))
    lines_style = st.get("total_lines", "Single above, double below")
    state = {"usable": pw - 2 * mar, "first": True, "bid": 1, "inserts": []}

    def setup(section, landscape=False):
        section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = (Cm(ph), Cm(pw)) if landscape else (Cm(pw), Cm(ph))
        section.left_margin = section.right_margin = Cm(mar)
        section.top_margin, section.bottom_margin = Cm(mar * 0.85), Cm(mar * 0.8)
        state["usable"] = (ph if landscape else pw) - 2 * mar

    def head_foot(section, sec):
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        hp = section.header.paragraphs[0]
        hp.text = ""
        hs = st.get("header_style", "Company and section")
        if sec.get("text") and hs != "None" and sec.get("key") not in ("cover", "index"):
            hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            hp.paragraph_format.tab_stops.add_tab_stop(Cm(state["usable"]), WD_TAB_ALIGNMENT.RIGHT)
            r = hp.add_run(company_name)
            r.font.size, r.bold, r.font.color.rgb = Pt(7.5), True, _rgb(ACC)
            if hs == "Company and section":
                r = hp.add_run("\t" + sec.get("text", ""))
                r.font.size, r.font.color.rgb = Pt(7.5), _rgb("#64748B")
        if meta.get("draft") and st.get("draft_watermark", True):
            r = hp.add_run(("   " if hp.text else "") + (cfg["doc_texts"].get("draft.watermark") or "DRAFT"))
            r.font.size, r.bold, r.font.color.rgb = Pt(9), True, _rgb("#DC2626")
        fp = section.footer.paragraphs[0]
        fp.text = ""
        if sec.get("key") == "cover":
            return
        fp.paragraph_format.tab_stops.add_tab_stop(Cm(state["usable"] / 2), WD_TAB_ALIGNMENT.CENTER)
        fp.paragraph_format.tab_stops.add_tab_stop(Cm(state["usable"]), WD_TAB_ALIGNMENT.RIGHT)
        left = " · ".join(x for x in (st.get("footer_text", ""), meta.get("stamp", "")) if x)
        r = fp.add_run(left)
        r.font.size, r.font.color.rgb = Pt(7), _rgb("#64748B")
        pos = st.get("number_position", "Bottom right")
        if sec.get("numbering", "None") == "None" or pos == "None":
            return
        tabs = {"Bottom left": "", "Bottom centre": "\t", "Bottom right": "\t\t"}[pos]
        if pos == "Bottom left" and left:
            tabs = "   "
        r = fp.add_run(tabs)
        fmt_ = st.get("number_format", "{n}")
        pre, _, post = fmt_.partition("{n}")
        r = fp.add_run(pre)
        r.font.size = Pt(8)
        _field(fp, "PAGE", 8)
        if "{total}" in post:
            a, _, b = post.partition("{total}")
            fp.add_run(a).font.size = Pt(8)
            _field(fp, "NUMPAGES", 8)
            fp.add_run(b).font.size = Pt(8)
        else:
            fp.add_run(post).font.size = Pt(8)

    def new_section(sec, landscape=False):
        if state["first"]:
            section = doc.sections[0]
            state["first"] = False
        else:
            section = doc.add_section(WD_SECTION.NEW_PAGE)
        setup(section, landscape)
        head_foot(section, sec)
        _pg_num(section, sec.get("numbering", "Continue"), sec.get("start", 1), sec.get("style", "1"))
        state["sec"] = sec
        return section

    def add_runs(p, text, size, bold=False, italic=False, color=None):
        for t, b, i, u in runs(str(text)):
            r = p.add_run(t)
            r.bold, r.italic, r.underline = bold or b, italic or i, u
            r.font.size = Pt(size)
            if color:
                r.font.color.rgb = _rgb(color)

    def para(text, bold=False, italic=False, size=None, align="L", color=None, indent=0, after=3):
        p = doc.add_paragraph()
        p.alignment = AL.get(align, WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.space_after = Pt(after)
        if indent:
            p.paragraph_format.left_indent = Cm(0.6 * indent)
        add_runs(p, text, size or base, bold, italic, color)
        return p

    def paras(text, **kw):
        last = None
        for line in str(text).split("\n"):
            if not line.strip():
                continue
            if is_bullet(line):
                last = para("•  " + strip_bullet(line), **dict(kw, indent=kw.get("indent", 0) + 0.6))
            else:
                last = para(line, **kw)
        return last

    def keep_together(start):
        body = doc.element.body
        new = list(body)[start:]
        ps_ = [p for el in new for p in el.iter(qn("w:p"))]
        for p in ps_[:-1]:
            pPr = p.get_or_add_pPr()
            if pPr.find(qn("w:keepNext")) is None:
                pPr.append(OxmlElement("w:keepNext"))
        for tr in [tr for el in new for tr in el.iter(qn("w:tr"))]:
            trPr = tr.get_or_add_trPr()
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))

    def is_wide(b):
        if b.get("t") == "table":
            return len(b["cols"]) >= wide_from or _min_total(b, m_reg, m_bold, tsize) > (pw - 2 * mar) * 28.3465
        return b.get("t") == "group" and any(is_wide(x) for x in b["blocks"])

    from .pdf_writer import _fonts
    from .tablefit import _min_total, fit
    m_reg, m_bold, _ = _fonts(cfg, st.get("font", "Calibri"))  # the same font metrics as the PDF, so both lay out alike
    tsize, tmin = float(st.get("table_size", base - 0.5)), float(st.get("min_table_size", base - 2))

    def table(b):
        cols = b["cols"]
        usable = state["usable"]
        wpt, fs = fit(b, usable * 28.3465 - 4, m_reg, m_bold, tsize, tmin)
        cols = [dict(c, w=w / 28.3465 / usable) for c, w in zip(cols, wpt)]
        tbl = doc.add_table(rows=0, cols=len(cols))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        _fixed(tbl)
        for i, c in enumerate(cols):
            tbl.columns[i].width = Cm(usable * c["w"])
        _no_table_borders(tbl)
        for hrow in b["header"]:
            cells = tbl.add_row().cells
            for i, txt in enumerate(hrow):
                c = cells[i]
                c.width = Cm(usable * cols[i]["w"])
                _borders(c, bottom="single", color=str(ACC).lstrip("#"))
                if str(st.get("header_fill", "#FFFFFF")).upper() != "#FFFFFF":
                    _shade(c, st["header_fill"])
                p = c.paragraphs[0]
                p.alignment = AL["L"] if i == 0 or cols[i]["align"] == "L" else AL["R"]
                add_runs(p, txt, fs, True, color=HEAD)
            tr = tbl.rows[-1]._tr.get_or_add_trPr()
            h = OxmlElement("w:tblHeader")
            h.set(qn("w:val"), "true")
            tr.append(h)
        for row in b["rows"]:
            style = row.get("style")
            cells = tbl.add_row().cells
            for i, txt in enumerate(row["cells"]):
                c = cells[i]
                c.width = Cm(usable * cols[i]["w"])
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(0 if b.get("compact") else 1)
                p.paragraph_format.space_before = Pt(0 if b.get("compact") else 1)
                p.alignment = AL[cols[i]["align"]]
                if i == 0 and row.get("indent"):
                    p.paragraph_format.left_indent = Cm(0.35 * row["indent"])
                add_runs(p, txt, fs, style in ("total", "grand", "heading", "bold"), style == "group", HEAD if style == "heading" else None)
                if cols[i]["align"] != "L":
                    nw = OxmlElement("w:noWrap")  # numbers never wrap
                    c._tc.get_or_add_tcPr().append(nw)
                if style == "total" and i > 0:
                    _borders(c, top="single", color="94A3B8")
                if style == "grand":
                    if str(st.get("total_fill", "#FFFFFF")).upper() != "#FFFFFF":
                        _shade(c, st["total_fill"])
                    if i > 0 and lines_style != "None":
                        bottom = {"Single above, double below": "double", "Single above and below": "single"}.get(lines_style)
                        _borders(c, top="single", bottom=bottom, color=str(HEAD).lstrip("#"))
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def draw(b):
        t = b["t"]
        if t in ("doc",):
            return
        if t == "section":
            new_section(b)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(0)
            _bookmark(p, f"sec_{b['key']}", state["bid"])
            state["bid"] += 1
            return
        if t == "group":
            wide = use_land and is_wide(b)
            if wide:
                new_section(dict(state["sec"], numbering="Continue"), landscape=True)
            start = len(doc.element.body)
            first_par = None
            for x in b["blocks"]:
                draw(x)
                if first_par is None and doc.paragraphs:
                    first_par = doc.paragraphs[-1]
            if b.get("note") is not None:
                hp = next((p for p in doc.paragraphs[::-1] if p.text.startswith(f"{b['note']}.")), None)
                if hp is not None:
                    _bookmark(hp, f"note_{b['note']}", state["bid"])
                    state["bid"] += 1
            if not wide and sum(1 for x in b["blocks"] for _ in x.get("rows", [None])) < 45:
                keep_together(start)
            if wide:
                new_section(dict(state["sec"], numbering="Continue"))
            return
        if t == "pb":
            return  # each report is its own Word section, which starts on a new page
        if t == "cover":
            al = "C" if st.get("cover_style") == "Centred" else "L"
            if b.get("logo"):
                try:
                    import base64
                    raw = base64.b64decode(b["logo"].split(",", 1)[-1])
                    p = doc.add_paragraph()
                    p.alignment = AL[al]
                    p.add_run().add_picture(io.BytesIO(raw), height=Cm(2.0))
                except Exception:  # noqa: BLE001
                    pass
            for _ in range(6):
                doc.add_paragraph()
            para(b["company"], True, size=24, color=HEAD, after=10, align=al)
            para(b["title"], size=15, color=ACC, after=4, align=al)
            para(b["subtitle"], size=11.5, after=20, align=al)
            for line in b["lines"]:
                para(line, size=9, color="#64748B", after=1, align=al)
        elif t == "index":
            para(b["title"], True, size=15, color=HEAD, after=12)
            for e in b["entries"]:
                p = doc.add_paragraph()
                p.paragraph_format.tab_stops.add_tab_stop(Cm(state["usable"]), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
                add_runs(p, e["title"] + "\t", base + 0.5, True)
                _field(p, f"PAGEREF sec_{e['key']} \\h", base + 0.5, True)
                if e["key"] == "notes" and b.get("notes"):
                    for no, ttl in _note_titles(blocks):
                        q = doc.add_paragraph()
                        q.paragraph_format.left_indent = Cm(0.6)
                        q.paragraph_format.space_after = Pt(0)
                        q.paragraph_format.tab_stops.add_tab_stop(Cm(state["usable"] - 0.6), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
                        add_runs(q, f"{no}. {ttl}\t", base - 0.5, color="#475569")
                        _field(q, f"PAGEREF note_{no} \\h", base - 0.5)
        elif t == "reserved":
            att = attachments.get(b.get("attachment"))
            if b.get("kind") == "attach" and att and att[0] == "docx":
                tag = f"[[ATTACH-{len(state['inserts'])}]]"
                doc.add_paragraph(tag)
                state["inserts"].append((tag, att[1]))
                return
            n = b["pages"]
            if b.get("kind") == "attach" and att and att[0] == "pdf":
                from .pdf_writer import _page_count
                n = _page_count(att[1]) or n
            for i in range(n):
                if i:
                    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
                for _ in range(10):
                    doc.add_paragraph()
                para(b["title"], True, size=14, color=HEAD, align="C", after=8)
                para(b["text"] if b.get("kind") != "attach" else f"[ {b['report']} - attached separately (PDF), page {i + 1} of {n} ]",
                     size=base, color="#64748B", align="C")
        elif t == "doc_title":
            para(b["text"], True, size=14, color=HEAD, after=10)
        elif t == "stmt_head":
            para(b["company"], True, size=12.5, color=ACC, after=1)
            para(b["title"], True, size=10.5, color=HEAD, after=1)
            para(b["unit_note"], italic=True, size=8, color="#64748B", after=6)
        elif t == "h2":
            p = para(b["text"], True, size=base + 1, color=ACC, after=3)
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.keep_with_next = True
        elif t == "p":
            p = paras(b["text"], bold=b.get("bold", False), italic=b.get("italic", False), size=base - 1 if b.get("small") else base,
                      align="J", indent=b.get("indent", 0), color=HEAD if b.get("bold") else None)
            if p is not None and b.get("bold"):
                p.paragraph_format.keep_with_next = True
                p.paragraph_format.space_before = Pt(4)
        elif t == "table":
            table(b)
        elif t == "sign":
            doc.add_paragraph()
            usable = state["usable"]
            tbl = doc.add_table(rows=1, cols=2)
            tbl.autofit = False
            _fixed(tbl)
            for i in range(2):
                tbl.columns[i].width = Cm(usable / 2)
            cs = OxmlElement("w:cantSplit")
            tbl.rows[0]._tr.get_or_add_trPr().append(cs)
            _no_table_borders(tbl)
            for i, lines in enumerate((b["left"], b["right"])):
                cell = tbl.rows[0].cells[i]
                cell.width = Cm(usable / 2)
                cell.paragraphs[0].text = ""
                for j, line in enumerate(lines):
                    p = cell.paragraphs[0] if j == 0 else cell.add_paragraph()
                    p.paragraph_format.space_after = Pt(0)
                    add_runs(p, line, base - 0.5, j in (1,) or (i == 1 and j in (0,)))
            for line in b["foot"]:
                para(line, size=base - 0.5, after=0)

    for b in blocks:
        draw(b)
    _update_fields_on_open(doc)
    buf = io.BytesIO()
    doc.save(buf)
    data = buf.getvalue()
    return _insert_docx(data, state["inserts"]) if state["inserts"] else data


def _note_titles(blocks):
    out = []
    for b in blocks:
        if b.get("t") == "group" and b.get("note") is not None:
            out.append((b["note"], b.get("title", "")))
    return out


def _insert_docx(data, inserts):
    """Attached Word reports go where their marker paragraph is (docxcompose keeps their formatting)."""
    from docxcompose.composer import Composer
    master = Document(io.BytesIO(data))
    comp = Composer(master)
    body = master.element.body
    for tag, att in inserts:
        el = next((e for e in body if e.tag == qn("w:p") and "".join(t.text or "" for t in e.iter(qn("w:t"))) == tag), None)
        if el is None:
            continue
        idx = list(body).index(el)
        comp.insert(idx, Document(io.BytesIO(att)))
        body.remove(el)
    out = io.BytesIO()
    comp.save(out)
    return out.getvalue()
