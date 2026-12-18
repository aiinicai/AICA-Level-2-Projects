"""HTML for the Financials screens and the PDF report (no Qt needed)."""
import html

import fincore as fc

e = html.escape


def num(v, nd=2):
    return "-" if v is None else "{:,.{}f}".format(v, nd)


def kind_fmt(v, kind):
    if v is None:
        return "-"
    if kind == "pct":
        return "%.1f%%" % (v * 100)
    if kind == "x":
        return "%.2f" % v
    if kind == "days":
        return "%.0f" % v
    return num(v)


def table(head, rows, first_w=34, bold_rows=()):
    n = len(head) - 1
    w = (100 - first_w) // max(1, n)
    out = ["<table border='1' cellspacing='0' cellpadding='3' width='100%'><tr>"]
    out.append("<th align='left' width='%d%%'>%s</th>" % (first_w, e(head[0])))
    out += ["<th width='%d%%'>%s</th>" % (w, e(h)) for h in head[1:]]
    out.append("</tr>")
    for i, r in enumerate(rows):
        b = i in bold_rows
        cells = ["<td>%s%s%s</td>" % ("<b>" if b else "", e(r[0]), "</b>" if b else "")]
        cells += ["<td align='right'>%s%s%s</td>" % ("<b>" if b else "", v, "</b>" if b else "") for v in r[1:]]
        out.append("<tr>" + "".join(cells) + "</tr>")
    out.append("</table>")
    return "".join(out)


def past_html(m):
    if not m["has_past"]:
        return "<p>No past figures entered yet. Enter or import three audited years on the Past statements tab.</p>"
    labs = m["labels"]
    pl, bs = m["pl"], m["bs"]
    h = []
    stat = []
    for i in range(fc.N_PAST):
        t = fc.pl_totals(pl, i)
        b = fc.bs_totals(bs, i)
        stat.append((t, b))
    h.append("<h4>Totals worked out from the entries (Rs lakh)</h4>")
    h.append(table(["Item"] + labs, [
        ["EBITDA"] + [num(s[0]["ebitda"]) for s in stat],
        ["Profit before tax"] + [num(s[0]["pbt"]) for s in stat],
        ["Profit after tax"] + [num(s[0]["pat"]) for s in stat],
        ["Total liabilities"] + [num(s[1]["liab"]) for s in stat],
        ["Total assets"] + [num(s[1]["assets"]) for s in stat],
        ["Difference (should be nil)"] + [num(s[1]["diff"]) for s in stat]], bold_rows=(2, 5)))
    a = m["analysis"]
    h.append("<h4>Ratios and trends</h4>")
    h.append(table(["Measure"] + labs, [[l] + [kind_fmt(v, k) for v in vals] for l, vals, k in a["rows"]], first_w=46))
    h.append("<h4>Points for the CA to look at</h4>")
    h.append("<ul>" + "".join("<li>%s</li>" % e(f) for f in a["flags"]) + "</ul>" if a["flags"]
             else "<p>No unusual movement found by the automatic checks. This does not replace the CA's own review.</p>")
    if m["problems"]:
        h.append("<p style='color:#9B2C1F'><b>Entries that are not numbers (taken as zero):</b><br>" + "<br>".join(map(e, m["problems"])) + "</p>")
    return "".join(h)


def proj_html(m):
    p = m["proj"]
    if m["asm"] is None:
        return "<p>Set the assumptions first (Assumptions tab, then 'Fill suggested values').</p>"
    if p is None or p.get("error"):
        return "<p style='color:#9B2C1F'>%s</p>" % e((p or {}).get("error") or "Projection not available.")
    ys = p["years"]
    head = ["Rs lakh"] + ["Year %d" % (i + 1) for i in range(len(ys))]

    def row(label, key, nd=2):
        return [label] + [num(y[key], nd) for y in ys]
    h = ["<h4>Projected profit and loss</h4>", table(head, [
        row("Sales", "sales"), row("Variable costs", "var"), row("Fixed cash costs", "fixed_cash"), row("EBITDA", "ebitda"),
        row("Depreciation", "dep"), row("Interest on TDB loan", "tdb_int"), row("Interest on other term loans", "ex_int"),
        row("Interest on working capital", "wc_int"), row("Profit before tax", "pbt"), row("Tax", "tax"),
        row("Profit after tax", "pat")], bold_rows=(3, 10))]
    h += ["<h4>Projected balance sheet</h4>", table(head, [
        row("Net fixed assets", "net_block"), row("Other non-current assets", "other_nca"), row("Inventories", "inventory"),
        row("Receivables", "receivables"), row("Other current assets", "other_ca"), row("Cash and bank", "cash"),
        row("Total assets", "assets"), row("Net worth", "nw"), row("TDB loan outstanding", "tdb_bal"),
        row("Other term loans", "ex_debt"), row("Working capital borrowings", "wc_debt"), row("Payables", "payables"),
        row("Other current liabilities", "other_cl"), row("Other non-current liabilities", "other_ncl"),
        row("Total liabilities", "liab"), row("Difference (should be nil)", "diff")], bold_rows=(6, 14, 15))]
    h += ["<h4>Projected cash flow</h4>", table(head, [
        row("Cash from operations (after working capital)", "cfo"), row("Capital expenditure", "capex"),
        row("Financing: TDB, promoter funds, less repayments and dividends", "cff")], first_w=40)]
    h += ["<h4>Ratios</h4>", table(head, [
        ["DSCR (term loans)"] + [num(y["dscr"]) for y in ys], ["Current ratio"] + [num(y["cur"]) for y in ys],
        ["Debt-equity"] + [num(y["de"]) for y in ys]])]
    if p["warnings"]:
        h.append("<h4>Warnings</h4><ul>" + "".join("<li>%s</li>" % e(w) for w in p["warnings"]) + "</ul>")
    else:
        h.append("<p>Projected balance sheet balances in every year and cash stays positive.</p>")
    h.append("<p><i>Interest on the TDB loan is shown as it falls due under the indicative schedule, so interest accrued during the "
             "project appears in the repayment years. The whole project cost is treated as capital expenditure. Other income is the "
             "flat figure entered. The IRR on the Projections tab is for the whole business, not only the project.</i></p>")
    return "".join(h)


def report_html(m):
    if not m["has_past"] and m["asm"] is None:
        return ""
    s = ["<h3>3B. Financial statements, analysis and projections (Rs lakh)</h3>"]
    if m["has_past"]:
        s.append("<p>Past figures as entered or imported; the CA is to compare them with the audited accounts.</p>")
        pl, bs, labs = m["pl"], m["bs"], m["labels"]
        s.append(table(["Profit and loss"] + labs, [[lab] + [num(pl[k][i]) for i in range(fc.N_PAST)] for k, lab in fc.PL_LINES],
                       first_w=52))
        s.append("<br>")
        s.append(table(["Balance sheet"] + labs, [[lab] + [num(bs[k][i]) for i in range(fc.N_PAST)] for k, lab in fc.BS_LINES],
                       first_w=52))
        s.append(past_html(m))
    if m["asm"] is not None:
        sc = m["asm"]["scalars"]
        s.append("<h4>Assumptions</h4><p>" + "; ".join("%s: %s" % (lab, num(sc[k])) for k, lab, _ in fc.ASM_SCALARS) + "</p>")
        s.append(table(["Year"] + [lab.split(" (")[0] for _, lab in fc.ASM_COLS],
                       [["Year %d" % (t + 1)] + [num(v) for v in m["asm"]["grid"][t]] for t in range(fc.PROJ_YEARS)], first_w=12))
        s.append(proj_html(m))
    return "".join(s)
