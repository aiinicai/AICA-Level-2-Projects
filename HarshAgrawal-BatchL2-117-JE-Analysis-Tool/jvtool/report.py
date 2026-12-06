"""Excel workpaper generation (xlsxwriter - fast for large GL dumps)."""

import io

import pandas as pd

MAX_ROWS = 1_048_000
SHEET_NAMES = {}


def _sheet_name(r):
    short = {
        "C01": "Specific times", "C02": "Rounded amounts", "C03": "Large amounts",
        "C04": "Weekends", "C05": "Specific dates", "C06": "Missing JEs",
        "C07": "Specific comments", "C08": "By period", "C09": "Out of balance",
        "C10": "Ending digits", "C11": "Period x Source", "C12": "Duplicates",
        "C13": "Account combinations", "C14": "By account", "C15": "Balances by source",
        "C16": "Balances by period", "C17": "By user", "C18": "By source", "X01": "Outside period",
    }
    return f"{r.id} {short.get(r.id, r.name)}"[:31]


def build_workbook(res) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter",
                        engine_kwargs={"options": {"nan_inf_to_errors": True,
                                                   # Security: never turn cell text into live formulas or links
                                                   # (blocks formula / CSV injection from narrations etc.)
                                                   "strings_to_formulas": False,
                                                   "strings_to_urls": False}}) as xw:
        wb = xw.book
        F = {
            "title": wb.add_format({"bold": True, "font_size": 16, "font_color": "#1F3864"}),
            "h2": wb.add_format({"bold": True, "font_size": 12, "font_color": "#1F3864", "bottom": 1}),
            "hdr": wb.add_format({"bold": True, "bg_color": "#1F3864", "font_color": "white",
                                  "text_wrap": True, "valign": "top", "border": 1}),
            "num": wb.add_format({"num_format": "#,##0.00"}),
            "int": wb.add_format({"num_format": "#,##0"}),
            "date": wb.add_format({"num_format": "dd-mmm-yyyy"}),
            "dt": wb.add_format({"num_format": "dd-mmm-yyyy hh:mm"}),
            "bold": wb.add_format({"bold": True}),
            "wrap": wb.add_format({"text_wrap": True, "valign": "top"}),
            "ok": wb.add_format({"bold": True, "font_color": "#006100", "bg_color": "#C6EFCE"}),
            "bad": wb.add_format({"bold": True, "font_color": "#9C0006", "bg_color": "#FFC7CE"}),
            "link": wb.add_format({"font_color": "blue", "underline": 1}),
            "boldnum": wb.add_format({"bold": True, "num_format": "#,##0.00", "top": 1}),
        }

        def write_table(df, sheet, title=None, note=None):
            df = df.copy()
            start = 0
            truncated = len(df) > MAX_ROWS
            if truncated:
                df = df.head(MAX_ROWS)
            if title:
                start = 3
            ws = _fast_write(wb, xw, sheet, df, start)
            if title:
                ws.write(0, 0, title, F["h2"])
                ws.write(1, 0, (note or "") + ("  [TRUNCATED to Excel row limit]" if truncated else ""))
                ws.write_url(0, 8, "internal:'Summary'!A1", F["link"], "<< Back to Summary")
            for i, col in enumerate(df.columns):
                ws.write(start, i, col, F["hdr"])
                s = df[col]
                if pd.api.types.is_datetime64_any_dtype(s):
                    has_t = s.notna().any() and ((s.dt.hour + s.dt.minute) > 0).any()
                    fmt, w = (F["dt"], 17) if has_t else (F["date"], 12)
                elif pd.api.types.is_integer_dtype(s):
                    fmt, w = F["int"], max(10, len(col) + 2)
                elif pd.api.types.is_float_dtype(s):
                    fmt, w = F["num"], max(14, len(col) + 2)
                else:
                    sample = s.astype(str).head(200).str.len()
                    fmt, w = None, min(60, max(len(col) + 2, int(sample.max() if len(sample) else 10) + 2))
                ws.set_column(i, i, w, fmt)
            ws.freeze_panes(start + 1, 0)
            if len(df):
                ws.autofilter(start, 0, start + len(df), max(len(df.columns) - 1, 0))
            return ws

        # ---------------------------------------------------------- Summary
        ws = wb.add_worksheet("Summary")
        xw.sheets["Summary"] = ws
        ws.set_column(0, 0, 48)
        ws.set_column(1, 6, 18)
        ws.write(0, 0, "JE Analysis & TB Reconciliation - Summary", F["title"])
        ws.write(1, 0, f"Run at {res['run_at']}  |  Tool v{res['version']}  |  {res['seconds']} s")
        row = 3
        ws.write(row, 0, "1. Inputs", F["h2"]); row += 1
        for k, v in res["inputs"].items():
            ws.write(row, 0, k); ws.write(row, 1, v.get("file", "")); ws.write(row, 2, f"{v.get('rows', 0):,} rows")
            ws.write(row, 3, "SHA-256: " + v.get("sha256", "")[:16] + "..."); row += 1
        gi = res["gl_info"]
        ws.write(row, 0, "GL journals / accounts"); ws.write(row, 1, f"{gi['journals']:,} / {gi['accounts']:,}"); row += 1
        ws.write(row, 0, "GL date range"); ws.write(row, 1, f"{gi['date_min']} to {gi['date_max']}"); row += 1
        ws.write(row, 0, "Time stamp available"); ws.write(row, 1, "Yes" if gi["time_available"] else "No"); row += 2

        rs = res["recon_summary"]
        ws.write(row, 0, "2. TB Reconciliation", F["h2"]); row += 1
        ws.write(row, 0, "Overall status"); ws.write(row, 1, rs["status"], F["ok"] if rs["status"] == "RECONCILED" else F["bad"])
        ws.write_url(row, 2, "internal:'TB Reconciliation'!A1", F["link"], "Open TB Reconciliation >>"); row += 1
        for lbl, key in (("Accounts reconciled", "accounts_total"), ("Accounts matched", "accounts_matched"),
                         ("Accounts with difference", "accounts_with_difference"),
                         ("Accounts in GL but not in TB", "accounts_gl_not_in_tb"),
                         ("Accounts moved in TB without GL entries", "accounts_tb_moved_no_gl")):
            ws.write(row, 0, lbl); ws.write_number(row, 1, rs[key], F["int"]); row += 1
        ws.write(row, 0, "Net difference"); ws.write_number(row, 1, rs["net_difference"], F["num"]); row += 1
        ws.write(row, 0, "Absolute difference"); ws.write_number(row, 1, rs["absolute_difference"], F["num"]); row += 1
        row += 1
        for i, h in enumerate(["Control check", "Left", "Right", "Difference", "Result"]):
            ws.write(row, i, h, F["hdr"])
        row += 1
        for c in rs["checks"]:
            ws.write(row, 0, c["check"]); ws.write_number(row, 1, c["left"], F["num"])
            ws.write_number(row, 2, c["right"], F["num"]); ws.write_number(row, 3, c["difference"], F["num"])
            ws.write(row, 4, "OK" if c["ok"] else "FAIL", F["ok"] if c["ok"] else F["bad"]); row += 1
        row += 1

        ws.write(row, 0, "3. Journal Entry Criteria", F["h2"]); row += 1
        for i, h in enumerate(["Criterion", "Type", "Journals flagged", "% of journals", "Value (Dr)", "Rows", "Parameters / note"]):
            ws.write(row, i, h, F["hdr"])
        row += 1
        gl = res["gl"]
        for r in res["results"]:
            st = r.stats(gl)
            name = _sheet_name(r)
            ws.write_url(row, 0, f"internal:'{name}'!A1", F["link"], f"{r.id} - {r.name}")
            ws.write(row, 1, r.kind.title())
            if r.kind == "exception":
                ws.write_number(row, 2, st["journals"], F["int"])
                ws.write_number(row, 3, st["pct_journals"], F["num"])
                ws.write_number(row, 4, st["amount"], F["num"])
            ws.write_number(row, 5, st["rows"], F["int"])
            ws.write(row, 6, "; ".join(x for x in (r.parameters, r.note) if x)); row += 1
        bf = res["benford"]
        for t in ("1D", "F2D"):
            if t in bf["tests"]:
                ws.write_url(row, 0, "internal:'Benford'!A1", F["link"], f"Benford's Law {t} test")
                ws.write(row, 1, "Analytic"); ws.write(row, 6,
                    f"MAD {bf['tests'][t]['mad']} - {bf['tests'][t]['conformity']} (n={bf['n']:,})"); row += 1
        ws.write_url(row, 0, "internal:'Exceptions Master'!A1", F["link"],
                     f"Exceptions Master - {len(res['master']):,} journals ranked by risk score")
        row += 2
        ws.write(row, 0, "4. Parameters used", F["h2"]); row += 1
        for k, v in res["params"].items():
            if not k.startswith("_"):
                ws.write(row, 0, k); ws.write(row, 1, str(v)); row += 1
        ws.write(row, 0, "large amount threshold applied")
        ws.write_number(row, 1, res["params"].get("_large_threshold_used", 0), F["num"])

        # ---------------------------------------------------------- Detail sheets
        rc = res["recon"]
        ws2 = write_table(rc, "TB Reconciliation", "TB Reconciliation - Opening TB + GL movement = Closing TB",
                          "Difference = (Opening Dr - Opening Cr) + (GL Dr - GL Cr) - (Closing Dr - Closing Cr). Expected: zero.")
        n = len(rc)
        ws2.write(4 + n, 1, "TOTAL", F["bold"])
        for i, col in enumerate(rc.columns):
            if pd.api.types.is_float_dtype(rc[col]):
                ws2.write_formula(4 + n, i, f"=SUBTOTAL(9,{_col(i)}5:{_col(i)}{4 + n})", F["boldnum"])
        ws2.conditional_format(4, 12, 3 + n, 12, {"type": "cell", "criteria": "not between",
                                                  "minimum": -res["params"]["tolerance"],
                                                  "maximum": res["params"]["tolerance"], "format": F["bad"]})

        write_table(res["master"], "Exceptions Master",
                    "Exceptions Master - flagged journals ranked by composite risk score",
                    "Score = weighted sum of criteria hit (capped at 100). High >= 40, Medium 20-39, Low < 20.")
        for r in res["results"]:
            write_table(r.df, _sheet_name(r), f"{r.id} - {r.name}",
                        " | ".join(x for x in (r.description, r.parameters, r.note) if x))

        # Benford
        wsb = wb.add_worksheet("Benford"); xw.sheets["Benford"] = wsb
        wsb.write(0, 0, "Benford's Law analysis of absolute line amounts", F["h2"])
        wsb.write(1, 0, f"Population: {bf['n']:,} lines with amount >= {bf['min_amount']}")
        top = 3
        for t, title in (("1D", "First digit"), ("F2D", "First two digits")):
            if t not in bf["tests"]:
                continue
            info = bf["tests"][t]
            tbl = info["table"]
            wsb.write(top, 0, f"{title}: MAD {info['mad']} - {info['conformity']}", F["bold"])
            tbl.to_excel(xw, sheet_name="Benford", startrow=top + 1, startcol=0, index=False)
            for i, h in enumerate(tbl.columns):
                wsb.write(top + 1, i, h, F["hdr"])
            first, last = top + 2, top + 1 + len(tbl)
            ch = wb.add_chart({"type": "column"})
            ch.add_series({"name": "Actual %", "categories": ["Benford", first, 0, last, 0],
                           "values": ["Benford", first, 2, last, 2],
                           "fill": {"color": "#257de0"}, "gap": 40})
            ln = wb.add_chart({"type": "line"})
            ln.add_series({"name": "Expected % (Benford)", "categories": ["Benford", first, 0, last, 0],
                           "values": ["Benford", first, 3, last, 3],
                           "line": {"color": "#333333", "width": 2}})
            ch.combine(ln)
            ch.set_title({"name": f"{title} test"})
            ch.set_size({"width": 720 if t == "F2D" else 560, "height": 300})
            ch.set_legend({"position": "bottom"})
            wsb.insert_chart(top, 7, ch)
            top = last + 4
        wsb.set_column(0, 5, 14)

        write_table(res["validation"], "Data Validation", "GL data validation issues",
                    "Row_No refers to the row in the uploaded GL file (header = row 1). First 5,000 per issue type.")
    return buf.getvalue()


_EXCEL_EPOCH = pd.Timestamp("1899-12-30")


def _fast_write(wb, xw, sheet, df, start):
    """Write a DataFrame row by row (much faster than DataFrame.to_excel for large sheets).
    Dates are written as Excel serial numbers; the column format set later displays them."""
    ws = wb.add_worksheet(sheet)
    xw.sheets[sheet] = ws
    ws.write_row(start, 0, [str(c) for c in df.columns])
    cols = []
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            v = ((s - _EXCEL_EPOCH) / pd.Timedelta(days=1)).astype(object)
            v = v.where(s.notna(), None)
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            v = s.astype(object).where(s.notna(), None)
        else:
            v = s.astype(object).where(s.notna(), None).map(lambda x: x if x is None else str(x))
        cols.append(v.tolist())
    write_row = ws.write_row
    for i, row in enumerate(zip(*cols), start=start + 1):
        write_row(i, 0, row)
    return ws


def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s
