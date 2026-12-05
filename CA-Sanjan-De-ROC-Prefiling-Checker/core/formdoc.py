"""
Reads MCA V3 e-form PDFs (CHG-1, CHG-4, PAS-6, MSME-1, DPT-3 ...).

MCA web-form PDFs carry a text layer, but the data the user typed sits inside
drawn value boxes, and checkbox / radio selections are drawn as small vector
shapes rather than text. This module rebuilds that structure:

  * value boxes  -> text inside each drawn box, with its position
  * marks        -> ticked checkboxes and selected radio buttons, with the
                    label printed next to each
  * anchors      -> printed field labels, located by regex

Form-specific parsers then ask questions like
"what is in the box next to 'Maximum Amount secured by the charge'?".
No AI is used here: this is deterministic and fully offline.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pdfplumber

# Geometry signatures measured on MCA V3 form PDFs (points).
CHECK_TICK_WIDTH = (4.5, 6.5)     # filled tick glyph inside a ticked checkbox
RADIO_DOT_WIDTH = (2.8, 4.4)      # filled dot inside a selected radio button
EDGE_THICKNESS = 1.5              # box edges are hairlines drawn as thin shapes


@dataclass
class Box:
    page: int
    x0: float
    top: float
    x1: float
    bottom: float
    text: str

    @property
    def mid(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass
class Mark:
    page: int
    kind: str          # "check" or "radio"
    x: float
    top: float
    label: str


@dataclass
class Line:
    page: int
    x0: float
    top: float
    x1: float
    bottom: float
    text: str


@dataclass
class FormDoc:
    pages_text: list[str] = field(default_factory=list)
    boxes: list[Box] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(self.pages_text)

    # ---------------------------------------------------------------- anchors
    def find(self, pattern: str, occurrence: int = 0, after: Line | None = None) -> Line | None:
        """Locate the printed label line matching `pattern` (case-insensitive)."""
        rx = re.compile(pattern, re.I)
        hits = []
        for ln in self.lines:
            if after and (ln.page, ln.top) <= (after.page, after.top):
                continue
            if rx.search(ln.text):
                hits.append(ln)
        return hits[occurrence] if len(hits) > occurrence else None

    def value(self, pattern: str, mode: str = "right", occurrence: int = 0,
              after: Line | None = None, tol: float = 14.0) -> str:
        """Text of the value box belonging to the label matching `pattern`.

        mode="right": box to the right of the label, vertically overlapping.
        mode="below": first box starting below the label.
        """
        anchor = self.find(pattern, occurrence, after)
        if not anchor:
            return ""
        box = self._box_for(anchor, mode, tol)
        return clean(box.text) if box else ""

    def _box_for(self, a: Line, mode: str, tol: float) -> Box | None:
        cands = [b for b in self.boxes if b.page == a.page and b.text is not None]
        if mode == "right":
            cands = [b for b in cands
                     if b.x0 > a.x0 + 30
                     and b.top <= a.bottom + tol and b.bottom >= a.top - tol
                     and (b.x1 - b.x0) < 400]
            cands.sort(key=lambda b: abs(b.top - a.top))
        else:
            cands = [b for b in cands if b.top >= a.top - 2 and b.top - a.bottom < 60
                     and (b.x1 - b.x0) < 560]
            cands.sort(key=lambda b: b.top)
        return cands[0] if cands else None

    def row(self, pattern: str, occurrence: int = 0, after: "Line | None" = None) -> list[str]:
        """Cells to the right of the table-row label matching `pattern` (MCA tables draw one box per cell)."""
        rx = re.compile(pattern, re.I)
        labels = [b for b in self.boxes if b.text and rx.search(clean(b.text)) and (b.x1 - b.x0) < 300]
        if after:
            labels = [b for b in labels if (b.page, b.top) > (after.page, after.top)]
        # a header box can contain several row labels; keep the tightest cell for each position
        cells_only = []
        for b in labels:
            if any(o is not b and o.page == b.page and o.x0 >= b.x0 - 2 and o.x1 <= b.x1 + 2
                   and o.top >= b.top - 2 and o.bottom <= b.bottom + 2 and len(o.text) < len(b.text)
                   for o in labels):
                continue
            cells_only.append(b)
        labels = sorted(cells_only, key=lambda b: (b.page, b.top))
        if len(labels) <= occurrence:
            return []
        lab = labels[occurrence]
        cells = [b for b in self.boxes if b.page == lab.page and abs(b.top - lab.top) < 3
                 and b.x0 >= lab.x1 - 3 and (b.x1 - b.x0) < 300]
        cells.sort(key=lambda b: b.x0)
        return [clean(b.text) for b in cells]

    def choices(self, pattern: str, span: float = 18.0, occurrence: int = 0,
                until: str | None = None) -> list[str]:
        """Labels of ticked/selected options belonging to the question at `pattern`.

        By default looks at marks on the same band as the label (Yes/No radios).
        With `until`, collects every mark between the label and the next label
        matching `until` (multi-option checkbox grids such as CHG-1 item 7(a)).
        """
        a = self.find(pattern, occurrence)
        if not a:
            return []
        if until:
            end = self.find(until, 0, after=a)
            out = []
            for m in self.marks:
                after_start = (m.page, m.top) > (a.page, a.top - 2)
                before_end = end is None or (m.page, m.top) < (end.page, end.top - 2)
                if after_start and before_end:
                    out.append(m.label)
            return out
        return [m.label for m in self.marks
                if m.page == a.page and a.top - span <= m.top <= a.bottom + span]

    def yes_no(self, pattern: str, **kw) -> str | None:
        for lab in self.choices(pattern, **kw):
            if lab.lower().startswith("yes"):
                return "Yes"
            if lab.lower().startswith("no"):
                return "No"
        return None


def clean(s: str | None) -> str:
    if not s:
        return ""
    return re.sub(r"[ \t]+", " ", s.replace("\n", " ")).strip()


# --------------------------------------------------------------------- loader
def load_form(src) -> FormDoc:
    """src: file path, bytes, or file-like object."""
    if isinstance(src, (bytes, bytearray)):
        src = io.BytesIO(src)
    doc = FormDoc()
    with pdfplumber.open(src) as pdf:
        for pno, pg in enumerate(pdf.pages):
            doc.pages_text.append(pg.extract_text() or "")
            for ln in pg.extract_text_lines(keep_blank_chars=False):
                doc.lines.append(Line(pno, ln["x0"], ln["top"], ln["x1"], ln["bottom"], ln["text"]))
            W, Hh = float(pg.width), float(pg.height)
            for b in _find_boxes(pg):
                x0, top, x1, bot = max(b[0], 0), max(b[1], 0), min(b[2], W), min(b[3] + 1, Hh)
                if x1 - x0 < 2 or bot - top < 2:          # shapes drawn outside the page (signature widgets)
                    continue
                try:
                    txt = pg.within_bbox((x0, top, x1, bot)).extract_text()
                except ValueError:
                    continue
                doc.boxes.append(Box(pno, *b, text=txt or ""))
            doc.marks.extend(_find_marks(pg, pno))
    return doc


def _find_boxes(pg):
    objs = pg.curves + pg.rects + pg.lines
    H = [o for o in objs if o["height"] < EDGE_THICKNESS and o["width"] > 15]
    V = [o for o in objs if o["width"] < EDGE_THICKNESS and o["height"] > 6]
    out = []
    # whole stroked rectangles (value boxes drawn in one operation)
    for o in pg.rects:
        if o.get("stroke") and o["width"] > 14 and o["height"] > 12 and not (o["width"] > 540 and o["height"] > 600):
            out.append((o["x0"], o["top"], o["x1"], o["bottom"]))
    for h in H:
        for v in V:
            if abs(v["x0"] - h["x0"]) < 2.5 and abs(v["top"] - h["top"]) < 2.5:
                b = (h["x0"], h["top"], h["x1"], v["bottom"])
                # skip the page frame and duplicates (each edge is drawn twice)
                if b[2] - b[0] > 540 and b[3] - b[1] > 600:
                    continue
                if not any(abs(b[0] - o[0]) < 3 and abs(b[1] - o[1]) < 3 and abs(b[2] - o[2]) < 4 for o in out):
                    out.append(b)
    return sorted(out, key=lambda b: (round(b[1]), b[0]))


def _is_black(color) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return color == 0
    return all(c < 0.15 for c in color)


def _find_marks(pg, pno):
    marks = []
    words = pg.extract_words(keep_blank_chars=False)
    # empty option widgets (radio circles / checkbox squares) act as separators
    widgets = [c for c in pg.curves + pg.rects if 7.5 <= c["width"] <= 11.5 and 7.5 <= c["height"] <= 11.5]
    for c in pg.curves:
        if not c.get("fill") or not _is_black(c.get("non_stroking_color")):
            continue
        w = c["width"]
        kind = None
        if CHECK_TICK_WIDTH[0] <= w <= CHECK_TICK_WIDTH[1] and c["height"] < 8:
            kind = "check"
        elif RADIO_DOT_WIDTH[0] <= w <= RADIO_DOT_WIDTH[1] and abs(c["height"] - w) < 1.2:
            kind = "radio"
        if not kind:
            continue
        marks.append(Mark(pno, kind, c["x0"], c["top"], _label_right_of(words, c, widgets)))
    return marks


def _label_right_of(words, c, widgets=()) -> str:
    cy = (c["top"] + c["bottom"]) / 2
    stop = min([w["x0"] for w in widgets
                if w["x0"] > c["x1"] + 4 and abs((w["top"] + w["bottom"]) / 2 - cy) < 7],
               default=1e9)
    row = [w for w in words
           if w["x0"] > c["x1"] and w["x0"] - c["x1"] < 260
           and abs((w["top"] + w["bottom"]) / 2 - cy) < 6]
    row.sort(key=lambda w: w["x0"])
    out, last = [], c["x1"]
    for w in row:
        if w["x0"] - last > 22 or w["x0"] >= stop:   # gap or next option widget
            break
        out.append(w["text"])
        last = w["x1"]
    return " ".join(out)
