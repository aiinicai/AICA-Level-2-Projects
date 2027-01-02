"""Turns a report workbook into plain rows for the screen, working out its formulas."""
import io
import re

from openpyxl.utils import range_boundaries

from . import engine, slips
from .engine import D

ALLOWED = re.compile(r"[\d.+\-*/(), ]*")


class Values:
    """Works out the few kinds of formula our reports use: + - * /, SUM and ROUND."""

    def __init__(self, ws):
        self.ws, self.known = ws, {}

    def at(self, ref):
        if ref not in self.known:
            value = self.ws[ref].value
            self.known[ref] = self.work_out(value[1:]) if isinstance(value, str) and value.startswith("=") else value
        return self.known[ref]

    def number(self, ref):
        value = self.at(ref)
        return D(value) if isinstance(value, (int, float)) or hasattr(value, "quantize") else D(0)

    def work_out(self, formula):
        whole = re.fullmatch(r"ROUND\((.*),0\)", formula)
        if whole:
            return D(engine.rupee(self.work_out(whole.group(1))))

        def total(match):
            left, top, right, bottom = range_boundaries(match.group(1))
            return str(sum((self.number(c.coordinate) for line in self.ws.iter_rows(top, bottom, left, right)
                            for c in line), D(0)))

        text = re.sub(r"SUM\(([A-Z]+\d+:[A-Z]+\d+)\)", total, formula)
        text = re.sub(r"[A-Z]+\d+", lambda m: f"({self.number(m.group(0))})", text)
        if not ALLOWED.fullmatch(text):
            raise ValueError(f"Formula not understood: {formula}")
        return eval(re.sub(r"(\d+(?:\.\d+)?)", r"D('\1')", text), {"__builtins__": {}, "D": D})


def show(value, style):
    """A value as Excel would show it, with Indian commas for money."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    if "h" in style:
        minutes = round(float(value) * 1440)
        return engine.show_minutes(minutes) if minutes else "-"
    if not value:
        return "-"
    if style.startswith("0"):
        places = len(style.split(";")[0].partition(".")[2])
        return f"{float(value):.{places}f}"
    return slips.rupees(engine.rupee(value))


def sheets(book):
    """[{name, title, note, heads, rows}]; each row is ([(text, right)], bold, colour)."""
    found = []
    for ws in book.worksheets:
        values, rows = Values(ws), []
        width = max(c.column for c in ws[5] if c.value is not None)
        for line in ws.iter_rows(6, ws.max_row, 1, width):
            cells = [(show(values.at(c.coordinate), c.number_format),
                      not isinstance(c.value, str) or c.value.startswith("=") or c.alignment.horizontal == "right")
                     for c in line]
            first = line[0]
            marked = next((c for c in line if c.fill.fill_type == "solid"), None)
            rows.append((cells, bool(first.font.b or line[min(1, width - 1)].font.b),
                         "#" + marked.fill.fgColor.rgb[-6:] if marked else None))
        found.append(dict(name=ws.title, title=ws["A2"].value, note=ws["A3"].value,
                          heads=[ws.cell(5, c).value or "" for c in range(1, width + 1)], rows=rows))
    return found


def slip_pages(payroll, year, month, logo):
    """The salary slips as pictures (PNG), exactly as the PDF will print."""
    import pypdfium2
    data = io.BytesIO()
    slips.make_slips(payroll, year, month, data, logo)
    pdf = pypdfium2.PdfDocument(data.getvalue())
    try:
        pages = []
        for page in pdf:
            out = io.BytesIO()
            page.render(scale=1.6).to_pil().save(out, "PNG")
            pages.append(out.getvalue())
        return pages
    finally:
        pdf.close()
