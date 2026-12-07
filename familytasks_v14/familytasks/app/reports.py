"""Past / current / future plan reports per member, with PDF and Excel export."""
import io
from calendar import monthrange
from datetime import date, timedelta

from .recurrence import FREQUENCIES, is_due

SESS_ORDER = {"morning": 0, "afternoon": 1, "evening": 2}
STATUS_LABEL = {"yes": "Done", "no": "Not done", "none": "Not marked", "open": "Open today", "plan": "Planned"}
MAX_DAYS = 366


def resolve_period(kind: str, today: date, start=None, end=None):
    """Return (start, end) for past / current / future / custom."""
    if kind == "past":            # last 30 days up to yesterday
        return today - timedelta(days=30), today - timedelta(days=1)
    if kind == "current":         # this calendar month
        return date(today.year, today.month, 1), date(today.year, today.month, monthrange(today.year, today.month)[1])
    if kind == "future":          # today .. next 30 days
        return today, today + timedelta(days=30)
    if kind == "custom":
        if not start or not end:
            raise ValueError("Please choose both From and To dates")
        return start, end
    raise ValueError("Report type must be past, current, future or custom")


def build(conn, member_ids, start: date, end: date, today: date) -> dict:
    if end < start:
        raise ValueError("'To' date must not be before 'From' date")
    if (end - start).days + 1 > MAX_DAYS:
        raise ValueError(f"Please choose at most {MAX_DAYS} days")
    members = [dict(r) for r in conn.execute("SELECT * FROM members ORDER BY id") if r["id"] in member_ids]
    rows, summary = [], []
    for m in members:
        tasks = [dict(r) for r in conn.execute(
            "SELECT * FROM tasks WHERE member_id=? AND start_date<=? AND (active=1 OR end_date>=?)",
            (m["id"], end.isoformat(), start.isoformat()))]
        comp = {(r["task_id"], r["day"]): r for r in conn.execute(
            "SELECT c.* FROM completions c JOIN tasks t ON t.id=c.task_id "
            "WHERE t.member_id=? AND c.day>=? AND c.day<=?", (m["id"], start.isoformat(), end.isoformat()))}
        s = dict(member=m["name"], role=m["role"] or "", due=0, done=0, no=0, none=0, planned=0, open_today=0,
                 must_due=0, must_done=0)
        d = start
        while d <= end:
            for t in tasks:
                if not is_due(t, d):
                    continue
                c = comp.get((t["id"], d.isoformat()))
                st = c["status"] if c and c["status"] in ("yes", "no") else None
                if d > today:
                    key = "plan"
                elif d == today and not st:
                    key = "open"                  # today is not over: not counted as missed yet
                    s["open_today"] += 1
                else:
                    key = st or "none"
                    s["due"] += 1
                    s["must_due"] += bool(t["must_do"])
                    if key == "yes":
                        s["done"] += 1
                        s["must_done"] += bool(t["must_do"])
                    elif key == "no":
                        s["no"] += 1
                    else:
                        s["none"] += 1
                if key == "plan":
                    s["planned"] += 1
                rows.append(dict(
                    day=d.isoformat(), weekday=d.strftime("%a"), member=m["name"], session=t["session"],
                    time=t["time"] or "", task=t["title"], must=bool(t["must_do"]),
                    repeat=FREQUENCIES.get(t["freq_type"], t["freq_type"]).split(" (")[0],
                    status=key, status_label=STATUS_LABEL[key],
                    updated_by=(c["updated_by"] if c else "") or "", note=(c["note"] if c else "") or ""))
            d += timedelta(days=1)
        s["pct"] = round(100 * s["done"] / s["due"]) if s["due"] else None
        s["must_pct"] = round(100 * s["must_done"] / s["must_due"]) if s["must_due"] else None
        summary.append(s)
    rows.sort(key=lambda r: (r["day"], r["member"], SESS_ORDER[r["session"]], r["time"] or "99:99", r["task"].lower()))
    kind = "plan" if start > today else "history" if end < today else "mixed"
    return dict(start=start.isoformat(), end=end.isoformat(), today=today.isoformat(), kind=kind,
                summary=summary, rows=rows)


def title_for(rep: dict, who: str) -> str:
    return f"{who} – Task report {rep['start']} to {rep['end']}"


# ---------------- Excel ----------------
def to_xlsx(rep: dict, who: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    head = PatternFill("solid", fgColor="4F46E5")
    hfont = Font(bold=True, color="FFFFFF")

    def header(ws, row, cols):
        for i, c in enumerate(cols, 1):
            cell = ws.cell(row=row, column=i, value=c)
            cell.fill, cell.font = head, hfont
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def widths(ws, ws_widths):
        for i, w in enumerate(ws_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    fills = {"yes": "DCFCE7", "no": "FEE2E2", "none": "FEF3C7", "open": "F1F5F9", "plan": "E0E7FF"}

    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = title_for(rep, who)
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Done % counts tasks due up to yesterday plus today's answered ones. Open (today) and Planned (future) are listed separately."
    cols = ["Member", "Role", "Due", "Done", "Not done", "Not marked", "Done %", "Must-do due", "Must-do done", "Must-do %", "Open today", "Planned (future)"]
    header(ws, 4, cols)
    for r, s in enumerate(rep["summary"], 5):
        vals = [s["member"], s["role"], s["due"], s["done"], s["no"], s["none"], s["pct"], s["must_due"], s["must_done"], s["must_pct"], s["open_today"], s["planned"]]
        for i, v in enumerate(vals, 1):
            ws.cell(row=r, column=i, value=v)
    widths(ws, [16, 12, 8, 8, 10, 12, 9, 12, 13, 10, 11, 15])
    ws.freeze_panes = "A5"

    def detail_sheet(ws, rows, with_member):
        cols = ["Date", "Day"] + (["Member"] if with_member else []) + ["Session", "Time", "Task", "Type", "Repeat", "Status", "Updated by", "Note"]
        header(ws, 1, cols)
        for r, x in enumerate(rows, 2):
            vals = [x["day"], x["weekday"]] + ([x["member"]] if with_member else []) + [
                x["session"].title(), x["time"], x["task"], "Must do" if x["must"] else "Optional",
                x["repeat"], x["status_label"], x["updated_by"], x["note"]]
            for i, v in enumerate(vals, 1):
                ws.cell(row=r, column=i, value=v)
            sc = ws.cell(row=r, column=len(cols) - 2)
            sc.fill = PatternFill("solid", fgColor=fills[x["status"]])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(rows), 1) + 1}"
        widths(ws, [12, 6] + ([14] if with_member else []) + [11, 7, 30, 10, 14, 12, 12, 30])

    detail_sheet(wb.create_sheet("All tasks"), rep["rows"], True)
    used = {"Summary", "All tasks"}
    for s in rep["summary"]:
        name = "".join(ch for ch in s["member"] if ch not in '[]:*?/\\')[:28] or "Member"
        base, n = name, 2
        while name in used:
            name = f"{base[:25]}_{n}"
            n += 1
        used.add(name)
        detail_sheet(wb.create_sheet(name), [x for x in rep["rows"] if x["member"] == s["member"]], False)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------- PDF ----------------
def _font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    base = "/usr/share/fonts/truetype/dejavu/"
    try:
        pdfmetrics.getFont("FTSans")
    except KeyError:
        try:
            pdfmetrics.registerFont(TTFont("FTSans", base + "DejaVuSans.ttf"))
            pdfmetrics.registerFont(TTFont("FTSans-Bold", base + "DejaVuSans-Bold.ttf"))
            pdfmetrics.registerFontFamily("FTSans", normal="FTSans", bold="FTSans-Bold")
        except Exception:
            return "Helvetica", "Helvetica-Bold"
    return "FTSans", "FTSans-Bold"


def to_pdf(rep: dict, who: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    f, fb = _font()
    sty = ParagraphStyle("c", fontName=f, fontSize=8, leading=10)
    h1 = ParagraphStyle("h1", fontName=fb, fontSize=15, leading=19, textColor=colors.HexColor("#3730a3"))
    h2 = ParagraphStyle("h2", fontName=fb, fontSize=11, leading=14, spaceBefore=6, spaceAfter=4)
    small = ParagraphStyle("s", fontName=f, fontSize=8, leading=10, textColor=colors.grey)
    esc = lambda t: (str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    P = lambda t: Paragraph(esc(t), sty)
    fills = {"yes": "#dcfce7", "no": "#fee2e2", "none": "#fef3c7", "open": "#f1f5f9", "plan": "#e0e7ff"}

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=26, bottomMargin=26,
                            title=title_for(rep, who))
    el = [Paragraph(esc(title_for(rep, who)), h1),
          Paragraph(esc(f"Generated for {rep['today']}. Done % counts tasks due up to yesterday plus today's answered ones; today's open tasks and later dates are not counted as missed."), small),
          Spacer(1, 8), Paragraph("Summary", h2)]
    cols = ["Member", "Due", "Done", "Not done", "Not marked", "Done %", "Must-do %", "Today open", "Planned"]
    data = [cols] + [[s["member"], s["due"], s["done"], s["no"], s["none"],
                      "-" if s["pct"] is None else f"{s['pct']}%", "-" if s["must_pct"] is None else f"{s['must_pct']}%",
                      s["open_today"], s["planned"]] for s in rep["summary"]]
    base_style = [("FONTNAME", (0, 0), (-1, -1), f), ("FONTNAME", (0, 0), (-1, 0), fb), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                  ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                  ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c7c7d9")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    el.append(Table(data, style=base_style, hAlign="LEFT", colWidths=[110] + [66] * 8))

    dcols = ["Date", "Session", "Time", "Task", "Type", "Repeat", "Status", "By", "Note"]
    cw = [84, 52, 34, 186, 46, 70, 56, 48, 190]
    for s in rep["summary"]:
        rows = [x for x in rep["rows"] if x["member"] == s["member"]]
        el += [PageBreak(), Paragraph(esc(f"{s['member']}  {s['role']}".strip()), h2)]
        if not rows:
            el.append(Paragraph("No tasks in this period.", sty))
            continue
        tdata = [dcols] + [[f"{x['day']} {x['weekday']}", x["session"].title(), x["time"], P(x["task"]),
                            "Must" if x["must"] else "Opt", x["repeat"], x["status_label"], P(x["updated_by"]), P(x["note"])]
                           for x in rows]
        st = list(base_style) + [("FONTSIZE", (0, 0), (-1, -1), 7.5), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i, x in enumerate(rows, 1):
            st.append(("BACKGROUND", (6, i), (6, i), colors.HexColor(fills[x["status"]])))
        el.append(Table(tdata, colWidths=cw, repeatRows=1, style=st))

    def footer(canvas, d):
        canvas.setFont(f, 7)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(landscape(A4)[0] - 24, 14, f"Family Tasks · page {d.page}")

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
