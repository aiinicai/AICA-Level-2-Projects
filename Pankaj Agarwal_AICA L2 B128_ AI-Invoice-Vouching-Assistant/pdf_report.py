"""Saves the dashboard summary and the exceptions, with the auditor's decisions, as a PDF."""
import datetime as dt, html, io, math
import pymupdf
from gst_utils import indian_format as money

INK, GREEN, RED, AMBER, MUTE, LINE = [tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) for h in ("0B3B2E", "12805C", "C4372C", "B97A00", "5A6B64", "DCE5E0")]
A4 = pymupdf.paper_rect("a4")


def _text(p, x, y, s, size=10, bold=False, color=(.09, .15, .12), align="l"):
    f = "hebo" if bold else "helv"; w = pymupdf.get_text_length(s, f, size)
    p.insert_text((x - (w if align == "r" else w / 2 if align == "c" else 0), y), s, fontname=f, fontsize=size, color=color)


def _html(p, rect, s): p.insert_htmlbox(rect, s, css="*{font-family:sans-serif}")


def write(res, path, client):
    df, ex, st = res["register"], res["exceptions"], res["settings"]
    bad = {e["Voucher No"] for e in ex}; sel = df[df["Selected"]]; val = df.set_index("Voucher No")["Total"]; good = int((~sel["Voucher No"].isin(bad)).sum())
    count = lambda d: sum(e["Decision"] == d for e in ex)
    doc = pymupdf.open(); p = doc.new_page(width=A4.width, height=A4.height)
    # ---- page 1: the dashboard
    p.draw_rect((0, 0, A4.width, 92), color=None, fill=INK); _text(p, 40, 42, "Purchase Invoice Vouching Report", 20, True, (1, 1, 1))
    _html(p, (40, 54, 555, 84), f'<p style="color:#CFEBDD;font-size:10px;margin:0">{html.escape(client)} &nbsp;|&nbsp; {st.fy_start:%d-%m-%Y} to {st.fy_end:%d-%m-%Y} &nbsp;|&nbsp; Prepared on {dt.date.today():%d-%m-%Y}</p>')
    share = good / len(sel) if len(sel) else 0; c = pymupdf.Point(112, 190)
    p.draw_circle(c, 56, color=None, fill=(.94, .71, .69) if len(sel) else LINE)
    if share >= .9999: p.draw_circle(c, 56, color=None, fill=GREEN)
    elif share > 0: p.draw_polyline([c] + [c + (56 * math.sin(2 * math.pi * share * k / 180), -56 * math.cos(2 * math.pi * share * k / 180)) for k in range(181)], color=None, fill=GREEN, closePath=True)
    p.draw_circle(c, 40, color=None, fill=(1, 1, 1)); _text(p, 112, 194, f"{share:.0%}", 22, True, INK, "c"); _text(p, 112, 209, "agreed", 9, color=MUTE, align="c")
    at = sum(val.get(v, 0) for v in bad)
    _text(p, 200, 146, f"{len(bad - {'-'})} of {len(df)} entries need attention", 15, True, INK)
    _text(p, 200, 164, f"Value of these entries: Rs. {money(at)}", 10); _text(p, 200, 179, f"Value of the register: Rs. {money(df['Total'].sum())}", 10)
    cards = [("Entries vouched", len(sel), INK), ("High-risk items", sum(e["Risk"] == "High" for e in ex), RED), ("Scans and photos", sum(i.scanned for i in res["invoices"]), GREEN), ("QR codes checked", sum(bool(i.qr) for i in res["invoices"]), GREEN)]
    for k, (t, n, col) in enumerate(cards):
        x = 200 + k * 90; p.draw_rect((x, 194, x + 84, 248), color=LINE, fill=(.97, .985, .975), radius=.1); _text(p, x + 9, 219, str(n), 18, True, col); _text(p, x + 9, 237, t, 8, color=MUTE)
    y = 284; _text(p, 40, y, "Exceptions by type", 13, True, INK); _text(p, 555, y, "Value of entries (Rs.)", 8, color=MUTE, align="r"); y += 12
    rows = {}
    for e in ex: rows.setdefault(e["Exception"], []).append(e)
    rows = sorted(rows.items(), key=lambda r: (r[1][0]["Risk"] != "High", -len(r[1]), -sum(val.get(e["Voucher No"], 0) for e in r[1]))); top = max([len(r[1]) for r in rows] or [1])
    for name, g in rows:
        w = 230 * len(g) / top; _text(p, 40, y + 13, name, 10); p.draw_rect((165, y + 5, 165 + w, y + 15), color=None, fill=RED if g[0]["Risk"] == "High" else AMBER)
        _text(p, 171 + w, y + 14, str(len(g)), 10, True); _text(p, 555, y + 13, money(sum(val.get(e["Voucher No"], 0) for e in g)), 9, color=MUTE, align="r"); y += 21
    if not rows: _text(p, 40, y + 13, "No exceptions were raised.", 10); y += 21
    _text(p, 40, y + 8, "Red is high risk, amber is medium.", 8, color=MUTE); y += 36
    _text(p, 40, y, "Auditor's review", 13, True, INK); y += 12
    for k, (t, d, col) in enumerate((("Confirmed", "Confirmed", RED), ("Cleared", "Cleared", GREEN), ("Pending", "Pending", MUTE))):
        x = 40 + k * 120; p.draw_rect((x, y, x + 110, y + 44), color=LINE, radius=.1); _text(p, x + 10, y + 28, str(count(d)), 18, True, col); _text(p, x + 42, y + 27, t, 10)
    y += 70; sel_text = f"A {st.pct_a}%, B {st.pct_b}%, C {st.pct_c}% sample" if st.sample_mode else "all entries"
    _html(p, (40, y, 555, y + 70), f'<p style="font-size:9px;color:#5A6B64;margin:0"><b>Basis.</b> Selection: {sel_text}. Duplicates are tested on the full register. Tolerance: Rs. {st.tolerance:g}. Fields read with confidence below {st.review_below:.0%} go to manual review. '
          'Exceptions are matters for review, not findings of error or fraud. The GST type test assumes the place of supply is the client\'s state. QR signatures are checked with a test key in this demo.</p>')
    _text(p, 40, 790, "Prepared by: ______________________", 10); _text(p, 320, 790, "Reviewed by: ______________________", 10)
    # ---- next pages: every exception
    if ex:
        esc = lambda s: html.escape(str(s)); parts = ['<h2>Exceptions in detail</h2>']
        for e in ex:
            col = {"High": "#C4372C"}.get(e["Risk"], "#B97A00"); dc = {"Confirmed": "#C4372C", "Cleared": "#12805C"}.get(e["Decision"], "#5A6B64")
            s = f'<div class="x"><p class="t"><span style="color:{col}">{e["No"]}. {esc(e["Exception"])}</span> &nbsp; {esc(e["Voucher No"])} &nbsp; {esc(e["Vendor"])} &nbsp; <span style="color:{dc}">[{e["Decision"]}]</span></p><p>{esc(e["Reason"])}</p>'
            for k in ("Register shows", "Invoice shows"):
                if e[k]: s += f'<p class="m">{k}: {esc(e[k])}</p>'
            s += f'<p class="m">{"What to do" if e["Exception"] == "Manual review" else "Ask the client"}: {esc(e["Suggested query"])}</p>'
            if e["File"]: s += f'<p class="m">Source: {esc(e["File"])}, page {e["Page"]}</p>'
            if e["Auditor remarks"]: s += f'<p><b>Auditor remarks:</b> {esc(e["Auditor remarks"])}</p>'
            parts.append(s + "</div>")
        css = "*{font-family:sans-serif;font-size:9.5px} h2{font-size:15px;color:#0B3B2E;margin:0 0 8px 0} .x{margin:0 0 13px 0} p{margin:0 0 2px 0} .t{font-weight:bold;font-size:11px} .t span{font-size:11px} .m{color:#5A6B64}"
        # keep each exception together: start a new page when the next one does not fit
        buf = io.BytesIO(); w = pymupdf.DocumentWriter(buf); area = pymupdf.Rect(40, 44, 555, 790); dev = None; y = area.y1 + 1
        for part in parts:
            story = pymupdf.Story(part, user_css=css); _, used = story.place(pymupdf.Rect(40, 0, 555, area.height)); h = pymupdf.Rect(used).y1
            if y + h + (60 if part.startswith("<h2") else 0) > area.y1:
                if dev: w.end_page()
                dev = w.begin_page(A4); y = area.y0
            story = pymupdf.Story(part, user_css=css); story.place(pymupdf.Rect(40, y, 555, area.y1 + 2)); story.draw(dev); y += h + 10
        w.end_page(); w.close(); doc.insert_pdf(pymupdf.open("pdf", buf.getvalue()))
    for k, pg in enumerate(doc, 1): _text(pg, 555, 822, f"Page {k} of {len(doc)}", 8, color=MUTE, align="r"); _text(pg, 40, 822, "AI Invoice Vouching Assistant", 8, color=MUTE)
    doc.set_metadata({"title": "Purchase Invoice Vouching Report"}); doc.save(path, deflate=True, garbage=3)
