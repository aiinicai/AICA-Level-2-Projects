"""Renders document-model blocks to HTML for the on-screen preview (same model as Word / PDF), in the company's theme.
With editable=True every title, paragraph, table heading, label and number can be clicked: it sends its 'edit' information to
the app (emitEvent 'fsedit'), which opens the right editor."""
import json
from html import escape

from .richtext import is_bullet, strip_bullet, to_html

CSS = """
<style>
.fs-doc{--fs-head:#0B1F3A;--fs-acc:#0F766E;--fs-txt:#111827;--fs-hfill:#fff;--fs-tfill:#E6F4F1;--fs-font:Calibri,Arial,sans-serif;--fs-size:13px}
.fs-wrap{background:#fff;border:1px solid #E2E8F0;border-radius:6px;padding:30px 34px;box-shadow:0 2px 6px rgba(15,23,42,.08);
  font-family:var(--fs-font);font-size:var(--fs-size);color:var(--fs-txt);margin:0 auto 18px;max-width:900px}
.fs-sec{font:600 11px system-ui;color:#64748B;letter-spacing:.06em;text-transform:uppercase;margin:6px auto 6px;max-width:900px;display:flex;gap:8px;align-items:center}
.fs-sec .tag{background:#F1F5F9;border-radius:99px;padding:1px 8px;text-transform:none;letter-spacing:0;font-weight:500}
.fs-co{font-weight:700;font-size:1.12em;color:var(--fs-acc);margin:0}
.fs-ti{font-weight:700;margin:2px 0 0 0;color:var(--fs-head)}
.fs-un{font-style:italic;font-size:.8em;color:#64748B;margin:2px 0 10px}
.fs-h2{color:var(--fs-acc);font-weight:700;margin:16px 0 6px;font-size:1.05em}
.fs-dt{color:var(--fs-head);font-weight:700;text-align:center;font-size:1.15em;margin:6px 0 10px}
.fs-p{text-align:justify;margin:2px 0 6px}
.fs-p.small{font-size:.92em}
.fs-pb{font-weight:700;color:var(--fs-head)}
.fs-li{margin:1px 0 3px 18px;position:relative}.fs-li:before{content:"•";position:absolute;left:-12px}
table.fs{width:100%;border-collapse:collapse;font-size:.95em;margin:4px 0 12px}
table.fs th{background:var(--fs-hfill);color:var(--fs-head);font-weight:700;padding:6px 8px;border-bottom:2px solid var(--fs-acc);text-align:right;vertical-align:bottom}
table.fs th:first-child{text-align:left}
table.fs td{padding:3px 8px}
table.fs td.R{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.fs td.C{text-align:center;color:#64748B}
table.fs tr.heading td{font-weight:700;color:var(--fs-head);padding-top:8px}
table.fs tr.bold td{font-weight:700}
table.fs tr.group td{font-style:italic;color:#475569}
table.fs tr.total td{font-weight:700}
table.fs tr.total td.R{border-top:1px solid #94A3B8}
table.fs tr.grand td{font-weight:700;background:var(--fs-tfill)}
table.fs tr.grand td.R{border-top:1px solid var(--fs-head);border-bottom:3px double var(--fs-head)}
.fs-sign{display:flex;justify-content:space-between;font-size:.9em;margin-top:14px}
.fs-sign div{width:48%}
.fs-cover{padding:90px 10px 120px}.fs-cover h1{font-size:2em;color:var(--fs-head);margin:0 0 8px}
.fs-cover .t{font-size:1.3em;color:var(--fs-acc)}.fs-cover .s{margin:4px 0 18px}.fs-cover .l{color:#64748B;font-size:.85em}
.fs-cover img{max-height:70px;margin-bottom:30px}
.fs-index .e{display:flex;justify-content:space-between;border-bottom:1px solid #E2E8F0;padding:5px 0;font-weight:700}
.fs-index .n{font-weight:400;color:#475569;padding-left:18px}
.fs-index .pg{color:#94A3B8;font-weight:400;font-size:.85em}
.fs-res{border:2px dashed #CBD5E1;border-radius:10px;padding:60px 20px;text-align:center;color:#64748B}
.fs-res b{display:block;color:var(--fs-head);font-size:1.1em;margin-bottom:6px}
.fs-ed{cursor:pointer;border-radius:3px;transition:background .12s, box-shadow .12s}
.fs-ed:hover{background:#ECFDF5 !important;box-shadow:inset 0 0 0 1px #5EEAD4}
.fs-sel{background:#FEF9C3 !important;box-shadow:inset 0 0 0 1px #FACC15}
</style>
"""


def _attr(e, editable, selected=None, tip="Click to edit"):
    if not editable or not e or (e.get("k") == "disc" and e.get("ix") is None):
        return "", ""
    js = escape(json.dumps(e, default=str), quote=True)
    sel = " fs-sel" if selected and all(str(e.get(k)) == str(v) for k, v in selected.items()) else ""
    return f" fs-ed{sel}", f' onclick="event.stopPropagation();emitEvent(\'fsedit\', {js})" title="{escape(tip)}"'


TIPS = {"num": "Click: where this number comes from", "sheet": "Click to edit the data behind this table", "lbl": "Click to change this wording",
        "txt": "Click to change this wording", "layout": "Click: report set and page numbering", "sign": "Click: signatories and wording",
        "company": "Click: company details", "cover": "Click to edit the cover"}


def _ea(e, editable, selected=None):
    return _attr(e, editable, selected, TIPS.get((e or {}).get("k"), "Click to edit"))


def theme_vars(st):
    if not st:
        return ""
    v = {"--fs-head": st.get("heading_color"), "--fs-acc": st.get("accent_color"), "--fs-txt": st.get("text_color"),
         "--fs-hfill": st.get("header_fill"), "--fs-tfill": st.get("total_fill"), "--fs-font": f"'{st.get('font', 'Calibri')}', Arial, sans-serif",
         "--fs-size": f"{float(st.get('base_size', 9.5)) * 1.38:.1f}px"}
    return ";".join(f"{k}:{x}" for k, x in v.items() if x)


def _text(s):
    return to_html(s)


def render_html(blocks, editable=False, selected=None, style=None, pages=False):
    """pages=True: each report in its own 'sheet' with a small label above it (full-document view)."""
    st = style or next((b.get("style") for b in blocks if b.get("t") == "doc"), None)
    out = [CSS, f'<div class="fs-doc" style="{theme_vars(st)}">']
    open_wrap = False
    if not pages:
        out.append('<div class="fs-wrap">')
        open_wrap = True
    flat = []

    def walk(bl):
        for x in bl:
            if x["t"] == "group":
                walk(x["blocks"])
            else:
                flat.append(x)
    walk(blocks)
    for b in flat:
        t = b["t"]
        if t == "section" and pages:
            if open_wrap:
                out.append("</div>")
            num = "no page numbers" if b.get("numbering") == "None" else (f"numbering restarts at {b.get('start', 1)}" if b.get("numbering") == "Restart"
                                                                          else "numbering continues")
            k, a = _ea({"k": "layout"}, editable)
            out.append(f'<div class="fs-sec" id="sec-{escape(str(b.get("key", "")))}">{escape(b.get("report") or "")}<span class="tag{k}"{a}>{escape(num)} · style {escape(str(b.get("style", "1")))}</span></div>')
            out.append('<div class="fs-wrap">')
            open_wrap = True
        elif t == "cover":
            k, a = _ea(b.get("edit"), editable, selected)
            logo = f'<img src="{escape(b["logo"])}">' if str(b.get("logo", "")).startswith("data:image") else ""
            lines = "".join(f'<div class="l">{escape(x)}</div>' for x in b["lines"])
            al = "text-align:center" if (st or {}).get("cover_style") == "Centred" else ""
            out.append(f'<div class="fs-cover{k}" style="{al}"{a}>{logo}<h1>{escape(b["company"])}</h1><div class="t">{escape(b["title"])}</div>'
                       f'<div class="s">{escape(b["subtitle"])}</div>{lines}</div>')
        elif t == "index":
            k, a = _ea(b.get("edit"), editable, selected)
            rows = "".join(f'<div class="e"><span>{escape(e["title"])}</span><span class="pg">page no.</span></div>' for e in b["entries"])
            out.append(f'<div class="fs-index{k}"{a}><p class="fs-dt" style="text-align:left">{escape(b["title"])}</p>{rows}'
                       f'<p class="fs-un">Page numbers are filled in the exported PDF and Word files.</p></div>')
        elif t == "reserved":
            k, a = _ea(b.get("edit"), editable, selected)
            what = "attached file" if b.get("kind") == "attach" else f"{b['pages']} page(s) reserved"
            out.append(f'<div class="fs-res{k}"{a}><b>{escape(b["title"])}</b>{escape(b["text"]) if b.get("kind") != "attach" else ""}'
                       f'<div class="fs-un" style="margin-top:8px">{escape(what)}</div></div>')
        elif t == "stmt_head":
            k1, a1 = _ea({"k": "company"}, editable)
            k2, a2 = _ea(b.get("edit") if (b.get("edit") or {}).get("k") == "txt" else {"k": "lbl", "key": b["title"]}, editable)
            k3, a3 = _ea(b.get("unit_edit"), editable)
            out += [f'<p class="fs-co{k1}"{a1}>{escape(b["company"])}</p>', f'<p class="fs-ti{k2}"{a2}>{escape(b["title"])}</p>',
                    f'<p class="fs-un{k3}"{a3}>{escape(b["unit_note"])}</p>']
        elif t == "doc_title":
            k, a = _ea(b.get("edit"), editable, selected)
            out.append(f'<p class="fs-dt{k}"{a}>{_text(b["text"])}</p>')
        elif t == "h2":
            k, a = _ea(b.get("edit"), editable, selected)
            out.append(f'<p class="fs-h2{k}"{a}>{_text(b["text"])}</p>')
        elif t == "p":
            k, a = _ea(b.get("edit"), editable, selected)
            pad = f' style="padding-left:{18 * b.get("indent", 0)}px"' if b.get("indent") else ""
            for line in str(b["text"]).split("\n"):
                if not line.strip():
                    continue
                if is_bullet(line):
                    out.append(f'<p class="fs-p fs-li{" small" if b.get("small") else ""}{k}"{pad}{a}>{_text(strip_bullet(line))}</p>')
                else:
                    cls = "fs-p" + (" fs-pb" if b.get("bold") else "") + (" small" if b.get("small") else "") + k
                    out.append(f'<p class="{cls}"{pad}{a}>{_text(line)}</p>')
        elif t == "table":
            cols = b["cols"]
            he = (b.get("head_edit") or [[None] * len(b["header"][0])])[0]
            ths = []
            for x, c, e in zip(b["header"][0], cols, he):
                k, a = _ea(e, editable)
                ths.append(f"<th class='{k.strip()}' style='width:{c['w'] * 100:.0f}%'{a}>{_text(str(x))}</th>")
            rows = []
            for r in b["rows"]:
                ce = r.get("cell_edit") or [r.get("edit") or b.get("edit")] * len(r["cells"])
                tds = []
                for i, (x, c) in enumerate(zip(r["cells"], cols)):
                    pad = f" style='padding-left:{8 + 14 * r.get('indent', 0)}px'" if i == 0 and r.get("indent") else ""
                    k, a = _ea(ce[i] if i < len(ce) else None, editable, selected)
                    tds.append(f"<td class='{c['align']}{k}'{pad}{a}>{_text(str(x))}</td>")
                rows.append(f"<tr class='{r.get('style') or ''}'>{''.join(tds)}</tr>")
            out.append(f"<table class='fs'><thead><tr>{''.join(ths)}</tr></thead><tbody>{''.join(rows)}</tbody></table>")
        elif t == "sign":
            k, a = _ea(b.get("edit"), editable)
            left = "<br>".join(escape(x) for x in b["left"])
            right = "<br>".join(escape(x) for x in b["right"])
            foot = "<br>".join(escape(x) for x in b["foot"])
            out.append(f"<div class='fs-sign{k}'{a}><div>{left}<br><br>{foot}</div><div>{right}</div></div>")
    if open_wrap:
        out.append("</div>")
    out.append("</div>")
    return "".join(out)
