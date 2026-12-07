"""Reporting: Excel exceptions workbook, CSV/JSON outputs and a one-page dashboard image."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

NAVY, TEXT, MUTED, GRID = "#1F2A44", "#0b0b0b", "#52514e", "#e4e3df"
C_BROKER, C_CUST, C_OTHER = "#2a78d6", "#eb6834", "#1baf7a"
SEV_FILL = {"High": "F8D7DA", "Medium": "FFF3CD", "Low": "E8F1FB"}
RECON_COLOR = {"TRADE_VS_BROKER": C_BROKER, "TRADE_VS_CUSTODIAN": C_CUST, "POSITION": C_OTHER, "CASH": C_OTHER}
SEV_COLOR = {"High": "#0f3a78", "Medium": "#2a78d6", "Low": "#9ec4f0"}


def build_kpis(res):
    tb, tc, br = res["trade_broker"], res["trade_custodian"], res["breaks"]
    n = len(res["data"]["internal"])
    broker_ok = tb["status"].isin(["MATCHED", "MATCHED_WITHIN_TOLERANCE", "MATCHED_SPLIT_FILLS"]).sum()
    due = tc[(tc["due"]) & (~tc["trade_id"].str.startswith("CUST-UNK"))]
    cust_ok = (due["status"] == "SETTLED_MATCHED").sum()
    kp = {
        "as_of_date": str(res["as_of"]),
        "trades_in_books": int(n),
        "broker_confirms_received": int(len(res["data"]["broker"])),
        "custodian_instructions": int(len(res["data"]["custodian"])),
        "broker_match_rate_pct": round(100 * broker_ok / n, 1),
        "broker_exact_match_pct": round(100 * (tb["status"] == "MATCHED").sum() / n, 1),
        "settlement_due_trades": int(len(due)),
        "settlement_clean_rate_pct": round(100 * cust_ok / max(len(due), 1), 1),
        "trades_pending_not_due": int((tc["status"] == "PENDING_NOT_DUE").sum()),
        "total_breaks": int(len(br)),
        "high_severity": int((br["severity"] == "High").sum()),
        "medium_severity": int((br["severity"] == "Medium").sum()),
        "low_severity": int((br["severity"] == "Low").sum()),
        "gross_value_in_break_usd": round(float(br["value_usd"].sum()), 0),
        "breaks_aged_over_3_days": int((br["age_days"] > 3).sum()),
        "average_break_age_days": round(float(br["age_days"].mean()), 1),
        "breaks_by_type": br["break_type"].value_counts().to_dict(),
    }
    return kp


def market_summary(res):
    br, internal = res["breaks"], res["data"]["internal"]
    rows = []
    for mk in res["cfg"]["markets"]:
        n = int((internal["market"] == mk).sum())
        sub = br[br["market"] == mk]
        trade_ids_with_break = sub[sub["trade_id"] != ""]["trade_id"].nunique()
        rows.append({
            "market": mk, "currency": res["cfg"]["markets"][mk]["currency"], "trades": n,
            "broker_breaks": int((sub["recon_type"] == "TRADE_VS_BROKER").sum()),
            "custodian_breaks": int((sub["recon_type"] == "TRADE_VS_CUSTODIAN").sum()),
            "position_cash_breaks": int(sub["recon_type"].isin(["POSITION", "CASH"]).sum()),
            "high_severity": int((sub["severity"] == "High").sum()),
            "trades_with_any_break": int(trade_ids_with_break),
            "break_rate_pct": round(100 * trade_ids_with_break / max(n, 1), 1),
            "value_in_break_usd": round(float(sub["value_usd"].sum()), 0),
        })
    return pd.DataFrame(rows)


def aging_table(br, cfg):
    order = [b[2] for b in cfg["aging_buckets_days"]]
    t = pd.crosstab(br["aging_bucket"], br["severity"]).reindex(order).fillna(0).astype(int)
    for s in ["High", "Medium", "Low"]:
        if s not in t.columns:
            t[s] = 0
    t = t[["High", "Medium", "Low"]]
    t["Total"] = t.sum(axis=1)
    return t.reset_index().rename(columns={"aging_bucket": "age bucket"})


def owner_table(br):
    g = br.groupby("owner").agg(breaks=("break_id", "count"), high=("severity", lambda s: (s == "High").sum()),
                                value_usd=("value_usd", "sum"), oldest_days=("age_days", "max"),
                                sla_hours_high=("sla_hours", "min")).reset_index()
    return g.sort_values("breaks", ascending=False)


# ----------------------------------------------------------------------------------------------------
# Excel (written with XlsxWriter, which produces files Excel opens without repair prompts)
# ----------------------------------------------------------------------------------------------------
def write_excel(res, kp, path):
    br = res["breaks"].copy()
    ms, ag, ow = market_summary(res), aging_table(br, res["cfg"]), owner_table(br)
    by_type = (br.groupby(["recon_type", "break_type"]).agg(count=("break_id", "count"), value_usd=("value_usd", "sum"),
                                                              high=("severity", lambda s: (s == "High").sum()))
               .reset_index().sort_values(["recon_type", "count"], ascending=[True, False]))
    summary_rows = [
        ("Reconciliation date (as of)", kp["as_of_date"]),
        ("Trades in books", kp["trades_in_books"]),
        ("Broker confirmations received", kp["broker_confirms_received"]),
        ("Custodian instructions received", kp["custodian_instructions"]),
        ("Broker match rate (%)", kp["broker_match_rate_pct"]),
        ("  of which exact match, no tolerance needed (%)", kp["broker_exact_match_pct"]),
        ("Trades due for settlement", kp["settlement_due_trades"]),
        ("Settled cleanly vs books (%)", kp["settlement_clean_rate_pct"]),
        ("Trades pending, not yet due (timing, not a break)", kp["trades_pending_not_due"]),
        ("Total breaks", kp["total_breaks"]),
        ("  High severity", kp["high_severity"]),
        ("  Medium severity", kp["medium_severity"]),
        ("  Low severity", kp["low_severity"]),
        ("Gross value of items in break (USD)", kp["gross_value_in_break_usd"]),
        ("Breaks aged over 3 days", kp["breaks_aged_over_3_days"]),
        ("Average break age (days)", kp["average_break_age_days"]),
    ]
    summary = pd.DataFrame(summary_rows, columns=["Metric", "Value"])
    summary["Value"] = summary["Value"].astype(str)
    tol = res["cfg"]["tolerances"]
    cfg_df = pd.DataFrame([("Price tolerance (bps)", tol["price_bps"]), ("Net amount tolerance (USD)", tol["amount_usd"]),
                           ("Fee tolerance (USD)", tol["fee_usd"]), ("FX tolerance default (bps)", tol["fx_bps_default"]),
                           ("Cash tolerance (USD)", tol["cash_usd"]),
                           ("High severity from value (USD)", res["cfg"]["severity"]["value_usd_high"]),
                           ("Medium severity from value (USD)", res["cfg"]["severity"]["value_usd_medium"])],
                          columns=["Parameter", "Value"])
    fx_df = pd.DataFrame([(k, v) for k, v in res["fx"].items()], columns=["Currency", "Units per USD"])

    with pd.ExcelWriter(path, engine="xlsxwriter", date_format="yyyy-mm-dd", datetime_format="yyyy-mm-dd") as xw:
        wb = xw.book
        dash = wb.add_worksheet("Dashboard")  # created first so it is the first tab
        hdr = wb.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#1F2A44", "valign": "vcenter", "text_wrap": True})
        money = wb.add_format({"num_format": "#,##0.00"})
        sev_fmt = {k: wb.add_format({"bg_color": "#" + v}) for k, v in SEV_FILL.items()}

        def put(df, sheet, startrow=0, widths=None, money_cols=(), sev_col=None, filt=True):
            df.to_excel(xw, sheet_name=sheet, index=False, startrow=startrow)
            ws = xw.sheets[sheet]
            for i, col in enumerate(df.columns):
                ws.write(startrow, i, col, hdr)
                sample = [len(str(col))] + [len(str(v)) for v in df[col].head(60)]
                w = min(max(sample) + 2, (widths or {}).get(col, 28))
                ws.set_column(i, i, w, money if col in money_cols else None)
            ws.freeze_panes(startrow + 1, 0)
            if filt and len(df):
                ws.autofilter(startrow, 0, startrow + len(df), len(df.columns) - 1)
            if sev_col and len(df):
                ci = list(df.columns).index(sev_col)
                for k, f in sev_fmt.items():
                    ws.conditional_format(startrow + 1, ci, startrow + len(df), ci,
                                          {"type": "cell", "criteria": "==", "value": f'"{k}"', "format": f})
            return ws

        ws = put(summary, "Summary", widths={"Metric": 52, "Value": 26}, filt=False)
        by_type.to_excel(xw, sheet_name="Summary", index=False, startrow=len(summary) + 3)
        for i, col in enumerate(by_type.columns):
            ws.write(len(summary) + 3, i, col, hdr)
        ws.set_column(2, 3, 14)
        put(br, "Breaks", widths={"detail": 55, "suggested_action": 70, "escalate_to": 40, "internal_value": 24, "external_value": 30},
            sev_col="severity", money_cols=("value_usd", "value_local"))
        put(ms, "By_Market", money_cols=("value_in_break_usd",))
        put(ag, "Aging")
        put(ow, "By_Owner", money_cols=("value_usd",))
        put(res["trade_broker"], "Trade_vs_Broker")
        put(res["trade_custodian"], "Trade_vs_Custodian")
        put(res["positions"], "Positions")
        put(res["cash"], "Cash", money_cols=("books_balance", "custodian_balance", "difference", "explained_by_trade_breaks", "unexplained"))
        put(cfg_df, "Config_Used", widths={"Parameter": 40}, filt=False)
        fx_df.to_excel(xw, sheet_name="Config_Used", index=False, startrow=len(cfg_df) + 3)
        for i, col in enumerate(fx_df.columns):
            xw.sheets["Config_Used"].write(len(cfg_df) + 3, i, col, hdr)
        _excel_dashboard(wb, dash, res, kp, summary, by_type, ms, ag, ow)
    return path


def _excel_dashboard(wb, ws, res, kp, summary, by_type, ms, ag, ow):
    """Native Excel charts and KPI tiles that read from the other sheets, so they stay editable."""
    ws.hide_gridlines(2)
    ws.set_landscape()
    ws.fit_to_pages(1, 1)
    ws.set_column(0, 0, 2)
    ws.set_column(1, 12, 13)
    title = wb.add_format({"bold": True, "font_size": 20, "font_color": "#1F2A44"})
    sub = wb.add_format({"font_size": 10, "font_color": "#52514E"})
    num = wb.add_format({"bold": True, "font_size": 24, "font_color": "#1F2A44", "align": "left", "valign": "vcenter", "bg_color": "#F1F3F7", "indent": 1})
    lab = wb.add_format({"font_size": 10, "font_color": "#52514E", "align": "left", "valign": "top", "bg_color": "#F1F3F7", "indent": 1})
    ws.write(0, 1, "Trade Reconciliation Dashboard", title)
    ws.write(1, 1, f"GCC multi-market asset manager | as of {kp['as_of_date']} | synthetic data. Charts read from the other sheets.", sub)
    tiles = [(f"{kp['trades_in_books']:,}", "Trades in books"), (f"{kp['broker_match_rate_pct']}%", "Broker match rate"),
             (f"{kp['settlement_clean_rate_pct']}%", "Clean settlement rate"), (f"{kp['total_breaks']}", "Open breaks"),
             (f"{kp['high_severity']}", "High severity"), (f"${kp['gross_value_in_break_usd'] / 1e6:.1f}M", "Gross value in break")]
    ws.set_row(3, 40)
    for i, (n, l) in enumerate(tiles):
        c0 = 1 + i * 2
        ws.merge_range(3, c0, 3, c0 + 1, n, num)
        ws.merge_range(4, c0, 4, c0 + 1, l, lab)

    BROKER, CUST, OTHER = "#2A78D6", "#EB6834", "#1BAF7A"
    base = len(summary) + 3  # first data row of the by-type table on Summary is base + 1
    n_t = len(by_type)

    c1 = wb.add_chart({"type": "bar"})
    c1.add_series({"name": "Breaks", "categories": ["Summary", base + 1, 1, base + n_t, 1], "values": ["Summary", base + 1, 2, base + n_t, 2],
                   "fill": {"color": BROKER}, "gap": 40, "data_labels": {"value": True}})
    c1.set_title({"name": "Breaks by type", "name_font": {"size": 12}})
    c1.set_legend({"none": True})
    c1.set_y_axis({"reverse": True, "num_font": {"size": 8}})
    c1.set_x_axis({"visible": False, "major_gridlines": {"visible": False}})
    c1.set_size({"width": 540, "height": 470})
    ws.insert_chart(6, 1, c1)

    n_m = len(ms)
    c2 = wb.add_chart({"type": "column", "subtype": "stacked"})
    for col, name, color in ((3, "Broker", BROKER), (4, "Custodian", CUST), (5, "Position / cash", OTHER)):
        c2.add_series({"name": name, "categories": ["By_Market", 1, 0, n_m, 0], "values": ["By_Market", 1, col, n_m, col],
                       "fill": {"color": color}, "gap": 60})
    c2.set_title({"name": "Breaks by market", "name_font": {"size": 12}})
    c2.set_legend({"position": "bottom"})
    c2.set_y_axis({"major_gridlines": {"visible": True, "line": {"color": "#E4E6EA"}}})
    c2.set_size({"width": 540, "height": 230})
    ws.insert_chart(6, 8, c2)

    n_a = len(ag)
    c3 = wb.add_chart({"type": "column", "subtype": "stacked"})
    for col, name, color in ((1, "High", "#0F3A78"), (2, "Medium", "#2A78D6"), (3, "Low", "#9EC4F0")):
        c3.add_series({"name": name, "categories": ["Aging", 1, 0, n_a, 0], "values": ["Aging", 1, col, n_a, col],
                       "fill": {"color": color}, "gap": 60})
    c3.set_title({"name": "Ageing of open breaks by severity", "name_font": {"size": 12}})
    c3.set_legend({"position": "bottom"})
    c3.set_y_axis({"major_gridlines": {"visible": True, "line": {"color": "#E4E6EA"}}})
    c3.set_size({"width": 540, "height": 230})
    ws.insert_chart(18, 8, c3)

    n_o = len(ow)
    c4 = wb.add_chart({"type": "bar"})
    c4.add_series({"name": "Value in break (USD)", "categories": ["By_Owner", 1, 0, n_o, 0], "values": ["By_Owner", 1, 3, n_o, 3],
                   "fill": {"color": BROKER}, "gap": 50, "data_labels": {"value": True, "num_format": "#,##0"}})
    c4.set_title({"name": "Value in break by owning team (USD)", "name_font": {"size": 12}})
    c4.set_legend({"none": True})
    c4.set_y_axis({"reverse": True})
    c4.set_x_axis({"visible": False, "major_gridlines": {"visible": False}})
    c4.set_size({"width": 1080, "height": 250})
    ws.insert_chart(31, 1, c4)


# ----------------------------------------------------------------------------------------------------
# dashboard image
# ----------------------------------------------------------------------------------------------------
def write_dashboard(res, kp, path):
    br = res["breaks"]
    ms = market_summary(res)
    ag = aging_table(br, res["cfg"])
    ow = owner_table(br)
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "font.size": 9})
    fig = plt.figure(figsize=(16, 9.2), dpi=130, facecolor="white")
    gs = fig.add_gridspec(3, 12, height_ratios=[0.55, 1.5, 1.5], hspace=0.5, wspace=1.6,
                          left=0.15, right=0.985, top=0.92, bottom=0.06)
    fig.text(0.02, 0.965, "Trade Reconciliation Dashboard  |  GCC multi-market  |  synthetic data",
             fontsize=15, fontweight="bold", color=NAVY, va="center")
    fig.text(0.985, 0.965, f"As of {kp['as_of_date']}", fontsize=10, color=MUTED, ha="right", va="center")

    tiles = [("Trades in books", f"{kp['trades_in_books']:,}"), ("Broker match rate", f"{kp['broker_match_rate_pct']}%"),
             ("Clean settlement rate", f"{kp['settlement_clean_rate_pct']}%"), ("Open breaks", f"{kp['total_breaks']}"),
             ("High severity", f"{kp['high_severity']}"), ("Gross value in break", f"${kp['gross_value_in_break_usd'] / 1e6:.1f}M")]
    for i, (lab, val) in enumerate(tiles):
        ax = fig.add_subplot(gs[0, i * 2:(i + 1) * 2])
        ax.axis("off")
        ax.text(0, 0.62, val, fontsize=21, fontweight="bold", color=NAVY, va="center")
        ax.text(0, 0.1, lab, fontsize=9, color=MUTED, va="center")

    # breaks by type
    ax = fig.add_subplot(gs[1, 0:6])
    t = br.groupby(["break_type", "recon_type"]).size().reset_index(name="n").sort_values("n").tail(14)
    colors = [RECON_COLOR[r] for r in t["recon_type"]]
    ax.barh(t["break_type"].str.replace("_", " ").str.title(), t["n"], color=colors, height=0.62)
    for y, v in enumerate(t["n"]):
        ax.text(v + 0.3, y, str(v), va="center", fontsize=8, color=TEXT)
    ax.set_title("Breaks by type", loc="left", fontsize=11, fontweight="bold", color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(left=False)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=C_BROKER, label="Trade vs broker"), Patch(color=C_CUST, label="Trade vs custodian"),
                       Patch(color=C_OTHER, label="Position / cash")], loc="lower right", frameon=False, fontsize=8)

    # breaks by market, stacked
    ax = fig.add_subplot(gs[1, 6:12])
    x = range(len(ms))
    ax.bar(x, ms["broker_breaks"], color=C_BROKER, width=0.6, label="Broker", edgecolor="white", linewidth=1)
    ax.bar(x, ms["custodian_breaks"], bottom=ms["broker_breaks"], color=C_CUST, width=0.6, label="Custodian", edgecolor="white", linewidth=1)
    ax.bar(x, ms["position_cash_breaks"], bottom=ms["broker_breaks"] + ms["custodian_breaks"], color=C_OTHER, width=0.6,
           label="Position / cash", edgecolor="white", linewidth=1)
    tot = ms["broker_breaks"] + ms["custodian_breaks"] + ms["position_cash_breaks"]
    for i, v in enumerate(tot):
        ax.text(i, v + 0.5, f"{v}\n{ms['break_rate_pct'][i]}%", ha="center", fontsize=7.5, color=TEXT)
    ax.set_xticks(list(x))
    ax.set_xticklabels(ms["market"], fontsize=8)
    ax.set_ylim(0, max(tot) * 1.3)
    ax.set_title("Breaks by market (% = trades with a break)", loc="left", fontsize=11, fontweight="bold", color=TEXT)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper right")

    # aging stacked by severity
    ax = fig.add_subplot(gs[2, 0:5])
    bottom = pd.Series(0, index=ag.index)
    for s in ["High", "Medium", "Low"]:
        ax.bar(ag["age bucket"], ag[s], bottom=bottom, color=SEV_COLOR[s], label=s, width=0.6, edgecolor="white", linewidth=1)
        bottom += ag[s]
    for i, v in enumerate(ag["Total"]):
        ax.text(i, v + 0.6, str(v), ha="center", fontsize=8, color=TEXT)
    ax.set_title("Ageing of open breaks by severity", loc="left", fontsize=11, fontweight="bold", color=TEXT)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, ncol=3)
    ax.set_ylim(0, max(ag["Total"]) * 1.25)

    # by owner
    ax = fig.add_subplot(gs[2, 6:12])
    o = ow.sort_values("breaks")
    ax.barh(o["owner"], o["breaks"], color="#2a78d6", height=0.6)
    for y, (v, h, usd) in enumerate(zip(o["breaks"], o["high"], o["value_usd"])):
        ax.text(v + 0.5, y, f"{v}  ({h} high, ${usd / 1e6:.1f}M)", va="center", fontsize=8, color=TEXT)
    ax.set_xlim(0, o["breaks"].max() * 1.45)
    ax.set_title("Workload by owning team", loc="left", fontsize=11, fontweight="bold", color=TEXT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(left=False)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def write_html_dashboard(res, kp, path):
    """Self-contained interactive dashboard: one HTML file, opens in any browser, no internet needed."""
    br = res["breaks"].copy()
    cols = ["break_id", "recon_type", "break_type", "key", "trade_id", "trade_date", "settle_date", "market", "account",
            "isin", "side", "currency", "value_usd", "severity", "age_days", "aging_bucket", "owner", "sla_hours",
            "escalate_to", "internal_value", "external_value", "detail", "suggested_action"]
    df = br[cols].copy()
    for c in ("trade_date", "settle_date"):
        df[c] = df[c].astype(str).replace({"None": "", "nan": "", "NaT": ""})
    df = df.fillna("")
    ms = market_summary(res)
    payload = {
        "breaks": json.loads(df.to_json(orient="records")),
        "kpis": {k: v for k, v in kp.items() if k != "breaks_by_type"},
        "markets": ms[["market", "trades"]].to_dict("records"),
        "buckets": [b[2] for b in res["cfg"]["aging_buckets_days"]],
    }
    tpl = (Path(__file__).resolve().parent / "dashboard_template.html").read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False, default=str).replace("</", "<\\/")
    Path(path).write_text(tpl.replace("__DATA__", data), encoding="utf-8")
    return path


def write_all(res, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    kp = build_kpis(res)
    write_excel(res, kp, out / "reconciliation_report.xlsx")
    write_dashboard(res, kp, out / "dashboard.png")
    write_html_dashboard(res, kp, out / "dashboard.html")
    res["breaks"].to_csv(out / "breaks.csv", index=False)
    res["trade_broker"].to_csv(out / "trade_vs_broker_detail.csv", index=False)
    res["trade_custodian"].to_csv(out / "trade_vs_custodian_detail.csv", index=False)
    with open(out / "summary.json", "w", encoding="utf-8") as f:
        json.dump(kp, f, indent=2, default=str)
    return kp
