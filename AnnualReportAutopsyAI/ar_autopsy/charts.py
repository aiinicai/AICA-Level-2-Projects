"""One chart engine for the window (Tk), HTML (SVG) and PDF/Word/Excel (PNG via Pillow)."""
import html
import io
import math
from datetime import date

from . import prices

NAVY, BLUE, TEAL, AMBER, RED, GREEN = "#14213d", "#2563eb", "#0d9488", "#d97706", "#dc2626", "#16a34a"
PURPLE, SLATE, GRID, INK, MUTED, CARD = "#7c3aed", "#94a3b8", "#e5e9f0", "#1e293b", "#64748b", "#ffffff"


# ---------------------------------------------------------------- surfaces
class TkSurface:
    def __init__(self, canvas, scale=1.0):
        self.c, self.s = canvas, scale

    def rect(self, x0, y0, x1, y1, fill, outline=None):
        s = self.s
        self.c.create_rectangle(x0 * s, y0 * s, x1 * s, y1 * s, fill=fill,
                                outline=outline or "", width=1 if outline else 0)

    def line(self, pts, color, width=1, dash=False):
        flat = [v * self.s for p in pts for v in p]
        self.c.create_line(*flat, fill=color, width=width * self.s, capstyle="round",
                           joinstyle="round", **({"dash": (4, 4)} if dash else {}))

    def polygon(self, pts, fill):
        self.c.create_polygon(*[v * self.s for p in pts for v in p], fill=fill, outline="")

    def circle(self, x, y, r, fill):
        s = self.s
        self.c.create_oval((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s, fill=fill, outline="")

    def text(self, x, y, value, size=11, color=INK, anchor="middle", bold=False):
        a = {"middle": "center", "start": "w", "end": "e"}[anchor]
        font = ("Segoe UI", -max(1, round(size * self.s)), "bold" if bold else "normal")
        self.c.create_text(x * self.s, y * self.s, text=value, fill=color, anchor=a, font=font)


class SVGSurface:
    def __init__(self):
        self.out = []

    def rect(self, x0, y0, x1, y1, fill, outline=None):
        stroke = f' stroke="{outline}"' if outline else ""
        self.out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" fill="{fill}"{stroke}/>')

    def line(self, pts, color, width=1, dash=False):
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        extra = ' stroke-dasharray="4 4"' if dash else ""
        self.out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
                        f'stroke-linejoin="round" stroke-linecap="round"{extra}/>')

    def polygon(self, pts, fill):
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.out.append(f'<polygon points="{d}" fill="{fill}"/>')

    def circle(self, x, y, r, fill):
        self.out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"/>')

    def text(self, x, y, value, size=11, color=INK, anchor="middle", bold=False):
        weight = ' font-weight="bold"' if bold else ""
        self.out.append(f'<text x="{x:.1f}" y="{y + size * 0.35:.1f}" font-size="{size}" fill="{color}" '
                        f'text-anchor="{anchor}"{weight}>{html.escape(str(value))}</text>')


class PILSurface:
    def __init__(self, width, height, scale=2):
        from PIL import Image, ImageDraw
        self.s = scale
        self.img = Image.new("RGB", (width * scale, height * scale), CARD)
        self.d = ImageDraw.Draw(self.img)
        self.fonts = {}

    def _font(self, size, bold):
        from PIL import ImageFont
        key = (size, bold)
        if key not in self.fonts:
            names = ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else \
                ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]
            for name in names:
                try:
                    self.fonts[key] = ImageFont.truetype(name, size * self.s)
                    break
                except OSError:
                    continue
            else:
                self.fonts[key] = ImageFont.load_default(size * self.s)
        return self.fonts[key]

    def _p(self, pts):
        return [(x * self.s, y * self.s) for x, y in pts]

    def rect(self, x0, y0, x1, y1, fill, outline=None):
        self.d.rectangle(self._p([(x0, y0), (x1, y1)]), fill=fill, outline=outline)

    def line(self, pts, color, width=1, dash=False):
        self.d.line(self._p(pts), fill=color, width=round(width * self.s), joint="curve")

    def polygon(self, pts, fill):
        self.d.polygon(self._p(pts), fill=fill)

    def circle(self, x, y, r, fill):
        self.d.ellipse(self._p([(x - r, y - r), (x + r, y + r)]), fill=fill)

    def text(self, x, y, value, size=11, color=INK, anchor="middle", bold=False):
        a = {"middle": "mm", "start": "lm", "end": "rm"}[anchor]
        self.d.text((x * self.s, y * self.s), str(value), font=self._font(size, bold), fill=color, anchor=a)


# ---------------------------------------------------------------- chart definitions
def specs(result: dict) -> list[dict]:
    """Every chart that has data, in display order."""
    if not result.get("metrics"):
        return []
    years = result["years"]
    labels = [f"FY{str(y)[2:]}" for y in years]
    m = lambda k: [result["metrics"][y].get(k) for y in years]
    out = []

    def add(title, kind, series, fmt="num", ref=None, note=""):
        series = [(n, v, c) for n, v, c in series if any(x is not None for x in v)]
        if series:
            out.append({"title": title, "kind": kind, "labels": labels, "series": series,
                        "fmt": fmt, "ref": ref, "note": note})

    add("Revenue and EBITDA (Rs crore)", "bar", [("Revenue", m("Revenue"), BLUE), ("EBITDA", m("EBITDA"), TEAL)])
    add("Profit vs operating cash flow (Rs crore)", "bar",
        [("Net profit", m("Net profit"), NAVY), ("Operating cash flow", m("Operating cash flow"), GREEN)])
    add("Growth, year on year", "line",
        [("Revenue", m("Revenue growth"), BLUE), ("Net profit", m("Net profit growth"), AMBER)], "pct", 0)
    add("Profit margins", "line",
        [("EBITDA margin", m("EBITDA margin"), TEAL), ("Net margin", m("Net margin"), NAVY)], "pct")
    add("Return ratios", "line",
        [("ROE", m("ROE"), BLUE), ("ROCE", m("ROCE"), TEAL), ("ROA", m("ROA"), AMBER)], "pct")
    add("Debt to equity", "bar", [("Debt / equity", m("Debt / equity"), PURPLE)], "x", None,
        "Lower is safer")
    add("Debt and net debt (Rs crore)", "bar",
        [("Borrowings", m("Debt"), RED), ("Net debt", m("Net debt"), AMBER)], "num", None,
        "Negative net debt = net cash")
    add("Liquidity: current ratio", "bar", [("Current ratio", m("Current ratio"), TEAL)], "x", 1.0,
        "Dashed line = 1.0x")
    add("Interest coverage", "bar", [("EBIT / finance cost", m("Interest coverage"), BLUE)], "x")
    add("Working capital days", "line",
        [("Receivable days", m("Receivable days"), BLUE), ("Inventory days", m("Inventory days"), AMBER)])
    add("Cash conversion (operating cash flow / profit)", "bar",
        [("Cash flow / profit", m("Cash flow / profit"), GREEN)], "x", 1.0, "Dashed line = 1.0x")
    add("Cash flow, capex and free cash flow (Rs crore)", "bar",
        [("Operating", m("Operating cash flow"), GREEN), ("Capex", m("Capex"), SLATE),
         ("Free cash flow", m("Free cash flow"), BLUE)])
    add("Asset turnover", "line", [("Revenue / assets", m("Asset turnover"), PURPLE)], "x")
    add("Quality of earnings", "line",
        [("Other income / PBT", m("Other income / PBT"), AMBER), ("Effective tax rate", m("Effective tax rate"), NAVY),
         ("Accruals / assets", m("Accruals / assets"), RED)], "pct", 0)

    d = result.get("dupont") or {}
    add("DuPont: what drives return on equity", "line",
        [("Net margin", [d.get(y, {}).get("Net margin") for y in years], TEAL),
         ("ROE", [d.get(y, {}).get("ROE") for y in years], BLUE)], "pct")
    val = result.get("valuation")
    if val and val["pe_history"]:
        add("P/E at each year end", "bar", [("P/E", [val["pe_history"].get(y) for y in years], PURPLE)], "x",
            val["pe_median"], "Dashed line = median" if val["pe_median"] else "")
    verdict = result.get("verdict")
    if verdict and verdict["score"] is not None:
        out.insert(0, {"title": "Signal scorecard (out of 100)", "kind": "scores", "note": "",
                       "parts": [(n, p["score"]) for n, p in verdict["pillars"].items()]})

    v = result["data"][years[-1]]
    change = v.get("ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade") or 0
    parts = [
        ("Materials and goods", (v.get("CostOfMaterialsConsumed") or 0) + (v.get("PurchasesOfStockInTrade") or 0) + change, BLUE),
        ("Employees", v.get("EmployeeBenefitExpense"), TEAL),
        ("Finance", v.get("FinanceCosts"), RED),
        ("Depreciation", v.get("DepreciationDepletionAndAmortisationExpense"), PURPLE),
        ("Other", v.get("OtherExpenses"), AMBER)]
    parts = [(n, x, c) for n, x, c in parts if x and x > 0]
    if parts:
        out.append({"title": f"Where the money went, FY{years[-1]}", "kind": "donut", "parts": parts, "note": ""})
    return out


def price_spec(p: dict, years: float | None = None, adjusted: bool = True) -> dict | None:
    series = prices.window(p["series"] if adjusted else p["raw"], years)
    if len(series) < 2:
        return None
    return {"title": "Share price on NSE (Rs)" + ("" if adjusted else " - not adjusted"), "kind": "price",
            "points": series, "note": ""}


# ---------------------------------------------------------------- drawing
def fmt(x, kind):
    if kind == "pct":
        return f"{x:.0%}" if abs(x) >= 0.1 else f"{x:.1%}"
    if kind == "x":
        return f"{x:.1f}x" if abs(x) < 100 else f"{x:.0f}x"
    if abs(x) >= 100000:
        return f"{x / 100000:.1f}L"
    if abs(x) >= 1000:
        return f"{x / 1000:.1f}k"
    return f"{x:.0f}"


def nice_ticks(lo, hi, n=4):
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(k * mag for k in (1, 2, 2.5, 5, 10) if k * mag >= raw)
    first = math.floor(lo / step) * step
    ticks = [first]
    while ticks[-1] < hi - step * 1e-9:
        ticks.append(ticks[-1] + step)
    return ticks


def draw(s, spec: dict, x: float, y: float, w: float, h: float) -> None:
    s.rect(x, y, x + w, y + h, CARD, GRID)
    s.text(x + 16, y + 20, spec["title"], 14, NAVY, "start", True)
    if spec["kind"] == "scores":
        return _scores(s, spec, x, y, w, h)
    if spec["kind"] == "donut":
        return _donut(s, spec, x, y, w, h)
    if spec["kind"] == "price":
        return _price(s, spec, x, y, w, h)

    lx = x + 16
    for name, _v, color in spec["series"]:
        s.rect(lx, y + 38, lx + 10, y + 48, color)
        s.text(lx + 15, y + 43, name, 11, MUTED, "start")
        lx += 30 + len(name) * 6.2
    if spec["note"]:
        s.text(x + w - 14, y + h - 11, spec["note"], 10, MUTED, "end")

    values = [v for _n, vals, _c in spec["series"] for v in vals if v is not None]
    ref = spec["ref"]
    lo, hi = min(values + [0] + ([ref] if ref is not None else [])), max(values + [0] + ([ref] if ref is not None else []))
    ticks = nice_ticks(lo, hi + (hi - lo) * 0.08)
    lo, hi = ticks[0], ticks[-1]
    left, right, top, bottom = x + 54, x + w - 16, y + 62, y + h - 40
    py = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top)
    for t in ticks:
        s.line([(left, py(t)), (right, py(t))], GRID)
        s.text(left - 6, py(t), fmt(t, spec["fmt"]), 10, MUTED, "end")
    n = len(spec["labels"])
    slot = (right - left) / n
    centres = [left + slot * (i + 0.5) for i in range(n)]
    for i, (cx, label) in enumerate(zip(centres, spec["labels"])):
        s.text(cx, bottom + 14, label, 11, MUTED)
        if all(vals[i] is None for _n, vals, _c in spec["series"]):
            s.text(cx, bottom - 12, "n/a", 10, SLATE)
    count = len(spec["series"])
    labels_fit = slot / (count if spec["kind"] == "bar" else 1) >= 34
    if spec["kind"] == "bar":
        bw = min(46, slot * 0.76 / count)
        for i, cx in enumerate(centres):
            for j, (_n, vals, color) in enumerate(spec["series"]):
                v = vals[i]
                if v is None:
                    continue
                bx = cx - bw * count / 2 + j * bw
                y0, y1 = sorted((py(0), py(v)))
                s.rect(bx + 1, y0, bx + bw - 1, max(y1, y0 + 1), color)
                if labels_fit:
                    s.text(bx + bw / 2, y0 - 8 if v >= 0 else y1 + 8, fmt(v, spec["fmt"]), 10, INK)
    else:
        for j, (_n, vals, color) in enumerate(spec["series"]):
            run = []
            for cx, v in zip(centres, vals):
                if v is None:
                    if len(run) > 1:
                        s.line(run, color, 2.5)
                    run = []
                    continue
                run.append((cx, py(v)))
            if len(run) > 1:
                s.line(run, color, 2.5)
            for cx, v in zip(centres, vals):
                if v is not None:
                    s.circle(cx, py(v), 3.5, color)
                    if count == 1 or (count == 2 and labels_fit):
                        s.text(cx, py(v) + (-11 if j == 0 else 12), fmt(v, spec["fmt"]), 10, color)
    if ref is not None and (ref != 0 or lo < 0):
        s.line([(left, py(ref)), (right, py(ref))], MUTED, 1.2, True)


def _scores(s, spec, x, y, w, h):
    step = (h - 60) / len(spec["parts"])
    left, right = x + 150, x + w - 50
    for i, (name, score) in enumerate(spec["parts"]):
        cy = y + 46 + step * i + step / 2
        s.text(left - 10, cy, name, 12, INK, "end")
        s.rect(left, cy - 9, right, cy + 9, GRID)
        if score is not None:
            color = GREEN if score >= 68 else AMBER if score >= 48 else RED
            s.rect(left, cy - 9, left + max(3, (right - left) * score / 100), cy + 9, color)
        s.text(right + 10, cy, "n/a" if score is None else str(score), 12, NAVY, "start", True)


def _donut(s, spec, x, y, w, h):
    total = sum(v for _n, v, _c in spec["parts"])
    r = min(h * 0.33, w * 0.2)
    cx, cy = x + 28 + r, y + h / 2 + 12
    angle = -math.pi / 2
    for _name, value, color in spec["parts"]:
        sweep = value / total * 2 * math.pi
        steps = max(2, int(sweep * 30))
        arc = [angle + sweep * i / steps for i in range(steps + 1)]
        s.polygon([(cx + r * math.cos(a), cy + r * math.sin(a)) for a in arc] +
                  [(cx + r * 0.58 * math.cos(a), cy + r * 0.58 * math.sin(a)) for a in reversed(arc)], color)
        angle += sweep
    s.text(cx, cy - 6, fmt(total, "num"), 15, NAVY, "middle", True)
    s.text(cx, cy + 11, "Rs crore", 10, MUTED)
    ly = cy - len(spec["parts"]) * 12
    for name, value, color in spec["parts"]:
        lx = cx + r + 24
        s.rect(lx, ly + 4, lx + 11, ly + 15, color)
        s.text(lx + 18, ly + 10, f"{name}  {value / total:.0%}", 12, INK, "start")
        ly += 24


def price_geometry(spec, x, y, w, h):
    """Map index/value to pixels; shared with the window's hover crosshair."""
    values = [v for _d, v in spec["points"]]
    ticks = nice_ticks(min(values) * 0.95, max(values) * 1.03, 5)
    lo, hi = ticks[0], ticks[-1]
    left, right, top, bottom = x + 62, x + w - 20, y + 44, y + h - 34
    days = [date.fromisoformat(d).toordinal() for d, _v in spec["points"]]
    px = lambda i: left + (days[i] - days[0]) / max(1, days[-1] - days[0]) * (right - left)
    py = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top)
    return px, py, ticks, (left, right, top, bottom)


def _price(s, spec, x, y, w, h):
    pts = spec["points"]
    px, py, ticks, (left, right, _top, bottom) = price_geometry(spec, x, y, w, h)
    for t in ticks:
        s.line([(left, py(t)), (right, py(t))], GRID)
        s.text(left - 8, py(t), f"{t:,.0f}", 10, MUTED, "end")
    up = pts[-1][1] >= pts[0][1]
    color, shade = (GREEN, "#dcfce7") if up else (RED, "#fee2e2")
    path = [(px(i), py(v)) for i, (_d, v) in enumerate(pts)]
    s.polygon([(path[0][0], bottom)] + path + [(path[-1][0], bottom)], shade)
    s.line(path, color, 2)
    s.circle(*path[-1], 4, color)
    last_x = -100
    for i in [round(k * (len(pts) - 1) / 6) for k in range(7)]:
        if px(i) - last_x > 60:
            last_x = px(i)
            s.text(px(i), bottom + 15, date.fromisoformat(pts[i][0]).strftime("%b %y"), 10, MUTED)


CALL_COLOURS = {"BUY": GREEN, "HOLD": AMBER, "SELL": RED, "NO SIGNAL": SLATE}


def badge(s, verdict, x, y, w, h):
    """Big coloured signal tile."""
    call = verdict["call"] if verdict else "NO SIGNAL"
    s.rect(x, y, x + w, y + h, CALL_COLOURS[call])
    s.text(x + w / 2, y + h * 0.18, "RULE-BASED SIGNAL", 10, "#ffffff", "middle", True)
    s.text(x + w / 2, y + h * 0.52, call, round(min(h * 0.34, w / max(4, len(call)) * 1.3)), "#ffffff", "middle", True)
    if verdict and verdict.get("pending"):
        s.text(x + w / 2, y + h * 0.84, "PROVISIONAL", 11, "#ffffff", "middle", True)
    elif verdict and verdict["score"] is not None:
        tail = f" - {verdict['confidence'].lower()} confidence" if w >= 200 else f", {verdict['confidence'].lower()} conf."
        s.text(x + w / 2, y + h * 0.84, f"{verdict['score']}/100{tail}", 11, "#ffffff")
    else:
        s.text(x + w / 2, y + h * 0.84, "not enough data", 11, "#ffffff")


def gauge(s, score, grade, cx, cy, r):
    """Semicircular score dial."""
    def arc(a0, a1, color):
        angles = [a0 + (a1 - a0) * i / 30 for i in range(31)]
        s.polygon([(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angles] +
                  [(cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a)) for a in reversed(angles)], color)

    arc(math.pi, 2 * math.pi, GRID)
    if score is not None:
        color = GREEN if score >= 70 else AMBER if score >= 55 else RED
        arc(math.pi, math.pi * (1 + max(score, 2) / 100), color)
    s.text(cx, cy - r * 0.2, "-" if score is None else str(score), round(r * 0.42), NAVY, "middle", True)
    s.text(cx, cy + 9, "not scored" if score is None else f"Grade {grade}", 11, MUTED)


# ---------------------------------------------------------------- exports
def svg(spec, w=520, h=300) -> str:
    s = SVGSurface()
    draw(s, spec, 0, 0, w, h)
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Segoe UI,Arial">{"".join(s.out)}</svg>')


def png(spec, w=640, h=340) -> io.BytesIO:
    s = PILSurface(w, h)
    draw(s, spec, 0, 0, w - 1, h - 1)
    buf = io.BytesIO()
    s.img.save(buf, "PNG")
    buf.seek(0)
    return buf
