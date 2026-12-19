"""Formatted text inside notes, policies, Board's Report and other paragraphs.
Stored as plain text: one paragraph per line, '- ' at the start of a line = bullet, and only <b> <i> <u> tags for bold,
italic and underline. Everything else is literal text (so '< 6 months' or 'P&L' print as typed). The on-screen editor's
HTML is cleaned with nh3 (allow-list) before it is converted, so no other markup or script can get in."""
import html
import re

import nh3

TAG = re.compile(r"</?(?:b|i|u)>", re.I)
BULLET = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+")


def runs(line):
    """[(text, bold, italic, underline)] for one line."""
    out, b, i, u, pos = [], False, False, False, 0
    for m in TAG.finditer(line):
        if m.start() > pos:
            out.append((line[pos:m.start()], b, i, u))
        t = m.group(0).lower()
        on = not t.startswith("</")
        if "b" in t:
            b = on
        elif "i" in t:
            i = on
        else:
            u = on
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], b, i, u))
    return [r for r in out if r[0]]


def plain(text):
    return TAG.sub("", str(text or ""))


def to_html(line):
    """Escaped HTML keeping only b/i/u (screen preview)."""
    parts = []
    for t, b, i, u in runs(str(line or "")):
        s = html.escape(t)
        if u:
            s = f"<u>{s}</u>"
        if i:
            s = f"<i>{s}</i>"
        if b:
            s = f"<b>{s}</b>"
        parts.append(s)
    return "".join(parts)


to_reportlab = to_html  # ReportLab paragraphs understand the same <b> <i> <u> after escaping


def is_bullet(line):
    return bool(BULLET.match(str(line or "")))


def strip_bullet(line):
    return BULLET.sub("", str(line or ""), count=1)


FIELD = re.compile(r"\{([a-z0-9_]+)\}")
CHIP = re.compile(r'<span[^>]*\bdata-key="([a-z0-9_]+)"[^>]*>.*?</span>', re.I | re.S)


def chip(key, labels=None, values=None, show_values=False):
    """A field shown as a readable, non-editable chip: 'Company name' (hover: today's value)."""
    labels, values = labels or {}, values or {}
    known = key in labels or key in values
    text = values.get(key, "") if (show_values and key in values) else labels.get(key, key.replace("_", " "))
    tip = f"{labels.get(key, key)}: {values.get(key, '')}" if known else f"Unknown field {{{key}}}"
    return (f'<span class="fld{"" if known else " bad"}" contenteditable="false" data-key="{key}" title="{html.escape(tip, quote=True)}">'
            f'{html.escape(str(text) or labels.get(key, key))}</span>')


def to_editor(text, labels=None, values=None, show_values=False):
    """Stored text -> HTML for the on-screen editor; {fields} become chips when labels / values are given."""
    if labels is not None or values is not None:
        return _chips(_to_editor(text), labels, values, show_values)
    return _to_editor(text)


def _chips(markup, labels, values, show_values):
    return FIELD.sub(lambda m: chip(m.group(1), labels, values, show_values), markup)


def _to_editor(text):
    out, in_list = [], False
    for line in str(text or "").split("\n"):
        if is_bullet(line):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{to_html(strip_bullet(line))}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        out.append(f"<div>{to_html(line) or '<br>'}</div>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def from_editor(markup):
    """On-screen editor HTML -> stored text (cleaned with nh3 first). Field chips go back to {key}."""
    markup = CHIP.sub(lambda m: "{" + m.group(1) + "}", str(markup or ""))
    s = nh3.clean(markup, tags={"b", "strong", "i", "em", "u", "br", "div", "p", "ul", "ol", "li", "span"}, attributes={})
    s = re.sub(r"<(/?)strong>", r"<\1b>", s, flags=re.I)
    s = re.sub(r"<(/?)em>", r"<\1i>", s, flags=re.I)
    s = re.sub(r"</?span>", "", s, flags=re.I)
    s = re.sub(r"<li>", "\n- ", s, flags=re.I)
    s = re.sub(r"<br\s*/?>|</?(?:div|p|ul|ol)>|</li>", "\n", s, flags=re.I)
    keep = []
    for part in re.split(r"(</?[biu]>)", s):
        keep.append(part if TAG.fullmatch(part or "") else html.unescape(part))
    lines = [ln.strip() for ln in "".join(keep).split("\n")]
    text = "\n".join(ln for ln in lines if ln)  # paragraphs are lines; empty lines carry no meaning in print
    return re.sub(r"<([biu])>\s*</\1>", "", text)
