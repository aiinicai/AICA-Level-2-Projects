"""
Story + reports for Nivesh Sarathi AI.

story(ctx)        -> 11 chapters in chronological order (who you are -> action plan)
make_charts(ctx)  -> PNG charts (matplotlib) used by the slides and every report
to_pptx / to_pdf / to_docx / to_xlsx / to_html -> downloadable report bytes
"""
import base64
import io
import os
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import pandas as pd                      # noqa: E402

NAVY, BLUE, SKY, GOLD, GREEN, RED = "#0B1F4B", "#1E40AF", "#38BDF8", "#F59E0B", "#10B981", "#EF4444"
PALETTE = ["#1E40AF", "#2563EB", "#3B82F6", "#60A5FA", "#93C5FD", "#0EA5E9", "#38BDF8",
           "#7DD3FC", "#6366F1", "#818CF8", "#A5B4FC", "#14B8A6", "#5EEAD4"]
_HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(_HERE, "nivesh_sarathi_logo.png")
BANNER_PATH = os.path.join(_HERE, "nivesh_sarathi_banner.png")      # 1600 x 480
COVER_PATH = os.path.join(_HERE, "nivesh_sarathi_cover.png")        # 1600 x 900
DISCLAIMER = ("Educational tool, not investment advice. Investments are subject to market risk; "
              "past performance does not indicate future results. Consult a SEBI-registered "
              "adviser before investing.")
FORMATS = {"PDF report": "pdf", "PowerPoint slides": "pptx", "Word document": "docx",
           "Excel workbook": "xlsx", "Web page (HTML)": "html"}
MIME = {"pdf": "application/pdf",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "html": "text/html"}


# ------------------------------------------------------------------ formatting
def inr(x):
    """Indian digit grouping: Rs 12,34,567."""
    x = int(round(float(x)))
    s, neg = str(abs(x)), x < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-₹" if neg else "₹") + s


def lakh(x):
    return f"₹{x / 1e5:,.1f} lakh" if abs(x) < 1e7 else f"₹{x / 1e7:,.2f} crore"


def portfolio_table(ctx):
    p = ctx["picks"]
    rows = [{"Company": r["name"], "Sector": r["sector"], "Score": round(r["composite"]),
             "Shares": int(r["shares"]), "Price": r["price"], "Invested": r["invested"]}
            for _, r in p.iterrows()]
    rows.append({"Company": "Nifty 50 index fund (core)", "Sector": "Index fund", "Score": None,
                 "Shares": None, "Price": None, "Invested": ctx["core"]})
    rows.append({"Company": "Cash left (whole-share rounding)", "Sector": "Cash", "Score": None,
                 "Shares": None, "Price": None, "Invested": ctx["cash_left"]})
    df = pd.DataFrame(rows)
    total = df["Invested"].sum()
    df["% of total"] = df["Invested"] / total if total else 0
    df.loc[len(df)] = {"Company": "TOTAL", "Sector": "", "Score": None,
                       "Shares": df["Shares"].sum(), "Price": None, "Invested": total,
                       "% of total": df["% of total"].sum()}
    return df


def _display(df):
    """Format a table as strings for slides and documents."""
    out = df.copy()
    for c in out.columns:
        if c in ("Invested", "Amount", "Lump-sum tranche", "Monthly SIP", "Total to invest"):
            out[c] = out[c].apply(lambda v: inr(v) if pd.notna(v) else "")
        elif c == "% of total":
            out[c] = out[c].apply(lambda v: f"{v:.1%}" if pd.notna(v) else "")
        elif c == "Price":
            out[c] = out[c].apply(lambda v: f"{v:,.1f}" if pd.notna(v) else "")
        elif c in ("Score", "Shares"):
            out[c] = out[c].apply(lambda v: f"{v:,.0f}" if pd.notna(v) else "")
    return out.fillna("").astype(str)


# ------------------------------------------------------------------ story
def story(ctx):
    inv, prof = ctx["investor"], ctx["prof"]
    picks, ranked, rejected, fund = ctx["picks"], ctx["ranked"], ctx["rejected"], ctx["fund"]
    rm, mc, bt = ctx["rm"], ctx["mc"], ctx["bt"]
    n_small = int((rejected["reason"] == "Too small, illiquid or loss-making").sum())
    n_flag = len(rejected) - n_small
    end = mc.iloc[-1]
    top = picks.iloc[0]
    alloc = ctx["alloc"]
    w = {k: v for k, v in ctx["weights_profile"].items() if v}
    lead_models = ", ".join(f"{ctx['gurus'][k].split(' - ')[0]} ({v}%)"
                            for k, v in sorted(w.items(), key=lambda kv: -kv[1])[:3])
    buy_now = int((ctx["entry"]["action"] == "Buy in tranches").sum())
    first = ctx["sched"].iloc[0]
    bad_years = ctx["yearly"]["Portfolio"].lt(0).sum() if "Portfolio" in ctx["yearly"] else 0

    ch = []
    ch.append(dict(
        title="Meet the investor",
        headline=f"A {prof.risk_profile.lower()} investor with a {prof.horizon_years}-year horizon",
        text=(f"You are {inv.age}, investing {inr(inv.lump_sum)} now and {inr(inv.monthly)} every "
              f"month, with the goal of {inv.goal.lower()}. Asked how you would react to a 20% fall, "
              f"you chose \"{inv.fall_reaction.lower()}\". With your experience "
              f"({inv.experience.lower()}) and {'an emergency fund in place' if inv.emergency_fund else 'no emergency fund yet'}, "
              f"you score {prof.risk_points} of 12 risk points: a {prof.risk_profile} investor."),
        bullets=[f"Suitability check: {'PASSED' if prof.suitable else 'NOT SUITABLE for direct stocks yet'}",
                 f"Safety core: {prof.core_index_share:.0%} of your money goes to a Nifty 50 index fund",
                 f"Portfolio size: up to {prof.n_stocks} stocks",
                 f"Residency: {inv.residency}"] + prof.warnings[:2],
        chart="profile", table=None))
    ch.append(dict(
        title="Reading the market",
        headline=f"The market trades at {ctx['ratio']:.2f}x its long-term average P/E",
        text=(f"Using data up to {ctx['as_of']:%d %b %Y} ({ctx['data_label']}), the stocks we track "
              f"trade at a P/E of {ctx['market_pe']:.1f}, against a long-term average of "
              f"{ctx['market_pe_avg']:.1f}. {ctx['view']}"),
        bullets=[f"Universe analysed: {len(fund)} companies",
                 "Valuation sets the pace of investing, not whether to invest",
                 "Expensive market: spread the lump sum; cheap market: invest faster"],
        chart="market", table=None))
    ch.append(dict(
        title="Screening the universe",
        headline=f"{len(fund)} companies in, {len(ranked)} passed every check",
        text=(f"Before any stock is scored, the engine removes the risky ones. {n_small} companies "
              f"were too small, illiquid or loss-making. {n_flag} failed forensic red-flag tests such "
              f"as the Altman Z-Score (bankruptcy risk), Beneish M-Score (earnings manipulation), "
              f"promoter pledging, auditor issues or weak cash conversion."),
        bullets=[f"{r['name']}: {r['reason']}" for _, r in
                 rejected[rejected["reason"] != "Too small, illiquid or loss-making"].head(4).iterrows()]
        or ["No company failed the red-flag tests"],
        chart="funnel", table=None))
    ch.append(dict(
        title="The guru panel votes",
        headline=f"{top['name']} leads with {top['composite']:.0f}/100",
        text=(f"Every surviving company was scored from 0 to 100 by nine legendary approaches: "
              f"Graham, Buffett, Lynch, Greenblatt, Piotroski, O'Neil, Neff, Coffee Can and QGLP. "
              f"For a {prof.risk_profile.lower()} investor the panel gives most weight to {lead_models}. "
              f"The leader passes {int(top['models_passed'])} of the 9 models."),
        bullets=[f"{r['name']}: {r['composite']:.0f}/100, passes {int(r['models_passed'])} of 9 models"
                 for _, r in picks.head(4).iterrows()],
        chart="scores", table=None))
    ch.append(dict(
        title="Building your portfolio",
        headline=f"{len(picks)} stocks plus an index-fund core, reconciled to the rupee",
        text=(f"The best-scoring companies were weighted by score, with no stock above 10% and no "
              f"sector above 25%, then converted into whole shares. Every rupee of the "
              f"{inr(ctx['lump'])} is accounted for."),
        bullets=[f"Stocks {inr(ctx['stock_invested'])} + Index fund {inr(ctx['core'])} + "
                 f"Cash {inr(ctx['cash_left'])} = {inr(ctx['lump'])}",
                 f"Average quality score: {(picks['weight'] * picks['composite']).sum():.0f}/100"],
        chart=None, table=portfolio_table(ctx)))
    ch.append(dict(
        title="Where your money goes",
        headline=f"Largest bucket: {alloc.iloc[0]['Label']} at {alloc.iloc[0]['Share']:.0%}",
        text=(f"Your money is spread across {len(alloc)} buckets so that no single sector or company "
              f"can sink the portfolio. The index fund adds instant exposure to the 50 largest "
              f"Indian companies."),
        bullets=[f"{r['Label']}: {inr(r['Amount'])} ({r['Share']:.0%})" for _, r in alloc.head(6).iterrows()],
        chart="alloc", table=None))
    ch.append(dict(
        title="When and how to invest",
        headline=f"{len(ctx['sched'])} instalments starting {first['month']}",
        text=(f"{ctx['view']} Invest {inr(first['lump_sum_tranche'])} of the lump sum each month, "
              f"plus your SIP of {inr(inv.monthly)}. {buy_now} of {len(picks)} stocks are at or below "
              f"their fair-value zone today; for the rest, buy small and add on dips."),
        bullets=[], chart=None,
        table=ctx["sched"].rename(columns={"month": "Month", "lump_sum_tranche": "Lump-sum tranche",
                                           "monthly_sip": "Monthly SIP",
                                           "total_to_invest": "Total to invest"})))
    ch.append(dict(
        title="What you could earn",
        headline=f"Likely {lakh(end['Likely (median)'])} in {prof.horizon_years} years",
        text=(f"5,000 simulations of your portfolio, based on how these stocks behaved historically "
              f"(expected return capped at 15% a year), show the likely value after "
              f"{prof.horizon_years} years and a realistic range. You will have put in "
              f"{lakh(end['Amount invested'])}."),
        bullets=[f"Pessimistic (1 in 10 worse): {lakh(end['Pessimistic (10th pct)'])}",
                 f"Likely (median): {lakh(end['Likely (median)'])}",
                 f"Optimistic (1 in 10 better): {lakh(end['Optimistic (90th pct)'])}",
                 "A range, not a promise"],
        chart="projection", table=None))
    ch.append(dict(
        title="What you could lose",
        headline=f"In a bad year (1 in 20), about {inr(rm['1-yr VaR 95% (Rs)'])}",
        text=(f"Risk shown in rupees. The portfolio's worst fall in the last five years was "
              f"{rm['Max drawdown']:.0%}, and it moves about {rm['Beta vs index']:.2f}x as much as "
              f"the index. {bad_years} of the last calendar years ended negative. Staying invested "
              f"through such falls is what lets compounding work."),
        bullets=[f"Volatility: {rm['Annual volatility']:.1%} a year",
                 f"Worst historical fall: {rm['Max drawdown']:.1%}",
                 f"Beta vs Nifty: {rm['Beta vs index']:.2f}",
                 f"Sharpe ratio: {rm['Sharpe ratio']:.2f}"],
        chart="yearly", table=None))
    ch.append(dict(
        title="Proof from history",
        headline=(f"{bt.loc['Portfolio', 'CAGR']:.1%} a year vs {bt.loc['Index', 'CAGR']:.1%} "
                  f"for the index"),
        text=("Applying this portfolio to the last five years of prices shows how ₹100 would have "
              "grown compared with the index. Limitation: it uses today's selection on past prices "
              "(look-ahead bias). A walk-forward test is the next step."),
        bullets=[f"Portfolio CAGR {bt.loc['Portfolio', 'CAGR']:.1%}, max fall {bt.loc['Portfolio', 'Max drawdown']:.0%}",
                 f"Index CAGR {bt.loc['Index', 'CAGR']:.1%}, max fall {bt.loc['Index', 'Max drawdown']:.0%}"],
        chart="backtest", table=None))
    ch.append(dict(
        title="Your action plan",
        headline="Six steps from plan to portfolio",
        text="The analysis is done. These are the practical next steps, followed by a regular review.",
        bullets=[("Open a demat account" if inv.residency != "NRI"
                  else "Open a PIS-enabled NRE/NRO demat account"),
                 f"Invest the first instalment of {inr(first['lump_sum_tranche'])} in {first['month']}",
                 f"Set up the monthly SIP of {inr(inv.monthly)} across the portfolio",
                 f"Put {inr(ctx['core'])} into a low-cost Nifty 50 index fund",
                 "Review every quarter after results: re-run Nivesh Sarathi and rebalance",
                 "Exit a stock if it fails a red-flag test or its score collapses",
                 DISCLAIMER],
        chart=None, table=None))
    for i, c in enumerate(ch, 1):
        c["no"] = i
    return ch


# ------------------------------------------------------------------ charts (matplotlib)
def _fig_png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.tick_params(colors="#334155", labelsize=9)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    ax.set_axisbelow(True)


def make_charts(ctx):
    plt.rcParams["font.family"] = "DejaVu Sans"
    charts = {}
    fund, ranked, picks = ctx["fund"], ctx["ranked"], ctx["picks"]

    prof = ctx["prof"]
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    zones = [(0, 4.5, "#93C5FD", "Conservative"), (4.5, 8.5, "#3B82F6", "Moderate"),
             (8.5, 12, BLUE, "Aggressive")]
    for a0, a1, col, lab in zones:
        ax.barh(0, a1 - a0, left=a0, height=0.55, color=col, edgecolor="white")
        ax.text((a0 + a1) / 2, 0, lab, ha="center", va="center", color="white",
                fontweight="bold", fontsize=10)
    ax.annotate(f"You: {prof.risk_points}/12", xy=(prof.risk_points, 0.3),
                xytext=(prof.risk_points, 0.85), ha="center", fontsize=11, fontweight="bold",
                color=NAVY, arrowprops=dict(arrowstyle="-|>", color=GOLD, lw=2.5))
    ax.set_xlim(0, 12)
    ax.set_ylim(-0.5, 1.2)
    ax.set_yticks([])
    ax.set_xticks(range(0, 13, 2))
    ax.set_title("Your risk profile (12-point scale)", loc="left", color=NAVY, fontweight="bold")
    _style(ax)
    ax.grid(False)
    ax.spines["left"].set_visible(False)
    charts["profile"] = _fig_png(fig)

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    vals2 = [ctx["market_pe_avg"], ctx["market_pe"]]
    cols = ["#93C5FD", RED if ctx["ratio"] > 1.15 else GOLD if ctx["ratio"] > 1 else GREEN]
    b2 = ax.bar(["Long-term average P/E", "Market P/E today"], vals2, color=cols, width=0.5)
    for b, v in zip(b2, vals2):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals2) * 0.02, f"{v:.1f}", ha="center",
                fontsize=13, fontweight="bold", color=NAVY)
    ax.set_ylim(0, max(vals2) * 1.25)
    ax.set_title(f"Market valuation: {ctx['ratio']:.2f}x average", loc="left", color=NAVY,
                 fontweight="bold")
    _style(ax)
    charts["market"] = _fig_png(fig)

    n_univ, n_after = len(fund), len(fund) - int((ctx["rejected"]["reason"] ==
                                                  "Too small, illiquid or loss-making").sum())
    stages = ["Universe", "Size & liquidity", "Red-flag gates", "Your portfolio"]
    vals = [n_univ, n_after, len(ranked), len(picks)]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    bars = ax.barh(stages[::-1], vals[::-1], color=[GREEN, SKY, "#3B82F6", BLUE])
    for b, v in zip(bars, vals[::-1]):
        ax.text(b.get_width() + max(vals) * 0.01, b.get_y() + b.get_height() / 2, f"{v}",
                va="center", fontsize=11, fontweight="bold", color=NAVY)
    ax.set_title("From universe to portfolio", loc="left", color=NAVY, fontweight="bold")
    _style(ax)
    ax.grid(False)
    charts["funnel"] = _fig_png(fig)

    t = ranked.head(10).iloc[::-1]
    chosen = set(picks["ticker"])
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    ax.barh([n[:28] for n in t["name"]], t["composite"],
            color=[BLUE if tk in chosen else "#BFDBFE" for tk in t["ticker"]])
    ax.set_xlim(0, 100)
    ax.set_title("Top 10 composite scores (dark = in your portfolio)", loc="left", color=NAVY,
                 fontweight="bold", fontsize=10)
    _style(ax)
    ax.grid(axis="x", color="#E2E8F0")
    charts["scores"] = _fig_png(fig)

    a = ctx["alloc"]
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    wedges, _ = ax.pie(a["Amount"], colors=PALETTE[:len(a)], startangle=90, counterclock=False,
                       wedgeprops=dict(width=0.42, edgecolor="white"))
    ax.text(0, 0, lakh(ctx["lump"]).replace(" lakh", "\nlakh"), ha="center", va="center",
            fontsize=12, fontweight="bold", color=NAVY)
    ax.legend(wedges, [f"{l} {s:.0%}" for l, s in zip(a["Label"], a["Share"])],
              loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False, fontsize=8.5)
    ax.set_title("Where your money goes", loc="left", color=NAVY, fontweight="bold")
    charts["alloc"] = _fig_png(fig)

    mc = ctx["mc"]
    x = range(1, len(mc) + 1)
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.fill_between(x, mc["Pessimistic (10th pct)"] / 1e5, mc["Optimistic (90th pct)"] / 1e5,
                    color="#93C5FD", alpha=0.45, label="Pessimistic to optimistic")
    ax.plot(x, mc["Likely (median)"] / 1e5, color=BLUE, lw=3, marker="o", label="Likely")
    ax.plot(x, mc["Amount invested"] / 1e5, color=GOLD, lw=2, ls="--", label="Money put in")
    ax.set_xlabel("Year")
    ax.set_ylabel("₹ lakh")
    ax.set_xticks(list(x))
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("Wealth projection (5,000 simulations)", loc="left", color=NAVY, fontweight="bold")
    _style(ax)
    charts["projection"] = _fig_png(fig)

    y = ctx["yearly"]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    idx = range(len(y))
    ax.bar([i - 0.2 for i in idx], y["Portfolio"],
           width=0.4, color=[BLUE if v >= 0 else RED for v in y["Portfolio"]], label="Portfolio")
    ax.bar([i + 0.2 for i in idx], y["Index"], width=0.4, color=GOLD, label="Index")
    ax.axhline(0, color="#64748B", lw=1)
    ax.set_xticks(list(idx))
    ax.set_xticklabels([str(i) for i in y.index])
    ax.set_ylabel("Return, %")
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("Calendar-year returns (red = losing year)", loc="left", color=NAVY, fontweight="bold")
    _style(ax)
    charts["yearly"] = _fig_png(fig)

    c = ctx["curve"]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.plot(c.index, c["Portfolio"], color=BLUE, lw=2.2, label="Your portfolio")
    ax.plot(c.index, c["Index"], color=GOLD, lw=2.2, label="Index")
    ax.set_ylabel("Growth of ₹100")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("5-year backtest", loc="left", color=NAVY, fontweight="bold")
    _style(ax)
    charts["backtest"] = _fig_png(fig)
    return charts


# ------------------------------------------------------------------ PowerPoint
def to_pptx(ctx, chapters, charts):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    def rgb(h):
        return RGBColor.from_string(h.lstrip("#"))

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def text(slide, x, y, w, h, s, size=14, bold=False, color=NAVY, align=None):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = s
        p.font.size, p.font.bold, p.font.color.rgb = Pt(size), bold, rgb(color)
        if align:
            p.alignment = align
        return tf

    # Cover
    s = prs.slides.add_slide(blank)
    if os.path.exists(COVER_PATH):
        s.shapes.add_picture(COVER_PATH, 0, 0, prs.slide_width, prs.slide_height)
    else:
        bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
        bg.fill.solid()
        bg.fill.fore_color.rgb = rgb(NAVY)
        bg.line.fill.background()
    band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(6.7), prs.slide_width, Inches(0.8))
    band.fill.solid()
    band.fill.fore_color.rgb = rgb(BLUE)
    band.line.fill.background()
    if os.path.exists(LOGO_PATH):
        s.shapes.add_picture(LOGO_PATH, Inches(0.9), Inches(1.6), Inches(2.6), Inches(2.6))
    text(s, 3.9, 1.7, 8.8, 1.0, "Nivesh Sarathi AI", 48, True, "#FFFFFF")
    text(s, 3.9, 2.7, 8.8, 0.6, "Your charioteer for smarter investing", 24, False, "#FDE68A")
    inv, prof = ctx["investor"], ctx["prof"]
    text(s, 3.9, 3.6, 8.8, 1.2,
         f"{prof.risk_profile} investor · {inr(inv.lump_sum)} now + {inr(inv.monthly)}/month · "
         f"{prof.horizon_years}-year horizon\nPrepared {date.today():%d %b %Y} · {ctx['data_label']}",
         16, False, "#DBEAFE")
    text(s, 0.6, 6.85, 12, 0.5, DISCLAIMER, 10, False, "#FFFFFF")

    for c in chapters:
        s = prs.slides.add_slide(blank)
        bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(1.0))
        bar.fill.solid()
        bar.fill.fore_color.rgb = rgb(BLUE)
        bar.line.fill.background()
        text(s, 0.5, 0.2, 10.5, 0.7, f"{c['no']}. {c['title']}", 28, True, "#FFFFFF")
        text(s, 11.3, 0.3, 1.8, 0.5, f"{c['no']} / {len(chapters)}", 14, False, "#DBEAFE")
        text(s, 0.5, 1.2, 12.3, 0.7, c["headline"], 22, True, NAVY)
        is_table = c["table"] is not None
        has_visual = c["chart"] or is_table
        tw = 12.3 if (is_table or not has_visual) else 5.6
        big = not has_visual
        tf = text(s, 0.5, 2.0, tw, 1.2 if is_table else 4.8, c["text"], 17 if big else 13,
                  False, "#1E293B")
        for b in c["bullets"]:
            p = tf.add_paragraph()
            p.text = "•  " + b
            p.font.size = Pt(16 if big else 12)
            p.font.color.rgb = rgb("#334155")
            p.space_before = Pt(10 if big else 6)
        if c["chart"]:
            s.shapes.add_picture(io.BytesIO(charts[c["chart"]]), Inches(6.5), Inches(2.0),
                                 width=Inches(6.4))
        elif is_table:
            df = _display(c["table"])
            rows, cols = len(df) + 1, len(df.columns)
            top_y = 2.0 + 0.45 + 0.3 * len(c["bullets"]) + 0.3
            row_h = min(0.3, (6.95 - top_y) / rows)
            tbl = s.shapes.add_table(rows, cols, Inches(0.5), Inches(top_y), Inches(12.3),
                                     Inches(row_h * rows)).table
            if "Company" in df.columns:
                tbl.columns[0].width = Inches(3.9)
                rest = (12.3 - 3.9) / (cols - 1)
                for j in range(1, cols):
                    tbl.columns[j].width = Inches(rest)
            for i in range(rows):
                tbl.rows[i].height = Inches(row_h)
            for j, col in enumerate(df.columns):
                cell = tbl.cell(0, j)
                cell.text = col
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(NAVY)
            for i, (_, r) in enumerate(df.iterrows(), 1):
                for j, v in enumerate(r):
                    cell = tbl.cell(i, j)
                    cell.text = str(v)
                    if r.iloc[0] == "TOTAL":
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = rgb(BLUE)
            fsize = Pt(8) if row_h < 0.24 else Pt(10)
            for i in range(rows):
                for j in range(cols):
                    cell = tbl.cell(i, j)
                    cell.margin_top = cell.margin_bottom = Inches(0.01)
                    for p in cell.text_frame.paragraphs:
                        p.font.size = fsize
                        if i == 0 or tbl.cell(i, 0).text == "TOTAL":
                            p.font.color.rgb = rgb("#FFFFFF")
                            p.font.bold = True
        text(s, 0.5, 7.05, 12.3, 0.35, "Nivesh Sarathi AI · " + DISCLAIMER, 8, False, "#64748B")
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ PDF
def _pdf_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    base = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    try:
        pdfmetrics.registerFont(TTFont("DV", os.path.join(base, "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DV-B", os.path.join(base, "DejaVuSans-Bold.ttf")))
        return "DV", "DV-B"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def to_pdf(ctx, chapters, charts):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)
    font, bold = _pdf_font()
    if font == "Helvetica":           # no rupee glyph in Helvetica
        def fix(s):
            return str(s).replace("₹", "Rs ")
    else:
        def fix(s):
            return str(s)
    H1 = ParagraphStyle("h1", fontName=bold, fontSize=20, textColor=colors.HexColor(BLUE),
                        spaceAfter=4, leading=24)
    H2 = ParagraphStyle("h2", fontName=bold, fontSize=13, textColor=colors.HexColor(NAVY),
                        spaceAfter=6, leading=17)
    BODY = ParagraphStyle("b", fontName=font, fontSize=10.5, leading=15, spaceAfter=6)
    BUL = ParagraphStyle("u", parent=BODY, leftIndent=12, bulletIndent=2, spaceAfter=2)
    SMALL = ParagraphStyle("s", fontName=font, fontSize=8, textColor=colors.grey, leading=10)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title="Nivesh Sarathi AI - Portfolio story")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(font, 7.5)
        canvas.setFillColor(colors.grey)
        canvas.drawString(1.8 * cm, 1.0 * cm, "Nivesh Sarathi AI · Educational tool, not investment advice")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {d.page}")
        canvas.restoreState()

    inv, prof = ctx["investor"], ctx["prof"]
    el = []
    if os.path.exists(BANNER_PATH):
        el.append(Image(BANNER_PATH, 17.4 * cm, 5.22 * cm))
        el.append(Spacer(1, 8))
    if os.path.exists(LOGO_PATH):
        el.append(Image(LOGO_PATH, 2.6 * cm, 2.6 * cm, hAlign="LEFT"))
    el += [Spacer(1, 6), Paragraph("Nivesh Sarathi AI — Your portfolio story", H1),
           Paragraph(fix(f"{prof.risk_profile} investor · {inr(inv.lump_sum)} now + "
                         f"{inr(inv.monthly)}/month · {prof.horizon_years}-year horizon · "
                         f"prepared {date.today():%d %b %Y} · {ctx['data_label']}"), BODY),
           Spacer(1, 10)]
    for c in chapters:
        el.append(Paragraph(fix(f"{c['no']}. {c['title']}"), H1))
        el.append(Paragraph(fix(c["headline"]), H2))
        el.append(Paragraph(fix(c["text"]), BODY))
        for b in c["bullets"]:
            el.append(Paragraph(fix(b), BUL, bulletText="•"))
        if c["chart"]:
            el.append(Spacer(1, 6))
            el.append(Image(io.BytesIO(charts[c["chart"]]), 15.5 * cm, 8.7 * cm))
        if c["table"] is not None:
            df = _display(c["table"])
            data = [list(df.columns)] + [[fix(v) for v in r] for r in df.values.tolist()]
            t = Table(data, repeatRows=1)
            style = [("FONT", (0, 0), (-1, -1), font, 8),
                     ("FONT", (0, 0), (-1, 0), bold, 8),
                     ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
                     ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EFF6FF")]),
                     ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                     ("ALIGN", (2, 1), (-1, -1), "RIGHT")]
            if data[-1][0] == "TOTAL":
                style += [("BACKGROUND", (0, -1), (-1, -1), colors.HexColor(BLUE)),
                          ("TEXTCOLOR", (0, -1), (-1, -1), colors.white),
                          ("FONT", (0, -1), (-1, -1), bold, 8)]
            t.setStyle(TableStyle(style))
            el += [Spacer(1, 6), t]
        el.append(PageBreak())
    el.append(Paragraph(fix(DISCLAIMER), SMALL))
    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ------------------------------------------------------------------ Word
def to_docx(ctx, chapters, charts):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    def shade(cell, hexcolor):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hexcolor.lstrip("#"))
        tcPr.append(shd)

    d = Document()
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    for lvl, size, col in ((1, 20, BLUE), (2, 13, NAVY)):
        hs = d.styles[f"Heading {lvl}"]
        hs.font.size, hs.font.color.rgb = Pt(size), RGBColor.from_string(col.lstrip("#"))
    if os.path.exists(BANNER_PATH):
        d.add_picture(BANNER_PATH, width=Inches(6.5))
    if os.path.exists(LOGO_PATH):
        d.add_picture(LOGO_PATH, width=Inches(1.1))
    d.add_heading("Nivesh Sarathi AI — Your portfolio story", 0)
    inv, prof = ctx["investor"], ctx["prof"]
    d.add_paragraph(f"{prof.risk_profile} investor · {inr(inv.lump_sum)} now + {inr(inv.monthly)}"
                    f"/month · {prof.horizon_years}-year horizon · prepared "
                    f"{date.today():%d %b %Y} · {ctx['data_label']}")
    for c in chapters:
        d.add_heading(f"{c['no']}. {c['title']}", 1)
        d.add_heading(c["headline"], 2)
        d.add_paragraph(c["text"])
        for b in c["bullets"]:
            d.add_paragraph(b, style="List Bullet")
        if c["chart"]:
            d.add_picture(io.BytesIO(charts[c["chart"]]), width=Inches(6.0))
            d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if c["table"] is not None:
            df = _display(c["table"])
            t = d.add_table(rows=1, cols=len(df.columns))
            t.style = "Table Grid"
            for j, col in enumerate(df.columns):
                cell = t.rows[0].cells[j]
                cell.text = col
                shade(cell, NAVY)
                cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
                cell.paragraphs[0].runs[0].font.bold = True
            for _, r in df.iterrows():
                cells = t.add_row().cells
                for j, v in enumerate(r):
                    cells[j].text = str(v)
                    if r.iloc[0] == "TOTAL":
                        shade(cells[j], BLUE)
                        cells[j].paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
                        cells[j].paragraphs[0].runs[0].font.bold = True
            for row in t.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        for run in p.runs:
                            run.font.size = Pt(8.5)
        d.add_page_break()
    p = d.add_paragraph(DISCLAIMER)
    p.runs[0].font.size = Pt(8)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ Excel
def to_xlsx(ctx, chapters, charts):
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Font, PatternFill

    inv, prof, rm, mc, bt = ctx["investor"], ctx["prof"], ctx["rm"], ctx["mc"], ctx["bt"]
    end = mc.iloc[-1]
    summary = pd.DataFrame([
        ("Risk profile", prof.risk_profile), ("Horizon (years)", prof.horizon_years),
        ("Amount invested now (Rs)", inv.lump_sum), ("Monthly SIP (Rs)", inv.monthly),
        ("Stocks invested (Rs)", ctx["stock_invested"]), ("Index fund core (Rs)", ctx["core"]),
        ("Cash left (Rs)", ctx["cash_left"]),
        (f"Likely value after {prof.horizon_years} yrs (Rs)", end["Likely (median)"]),
        ("Pessimistic value (Rs)", end["Pessimistic (10th pct)"]),
        ("Optimistic value (Rs)", end["Optimistic (90th pct)"]),
        ("Bad-year loss, 1 in 20 (Rs)", rm["1-yr VaR 95% (Rs)"]),
        ("Max drawdown", rm["Max drawdown"]), ("Volatility", rm["Annual volatility"]),
        ("Backtest CAGR - portfolio", bt.loc["Portfolio", "CAGR"]),
        ("Backtest CAGR - index", bt.loc["Index", "CAGR"]),
        ("Market P/E vs average", ctx["ratio"]), ("Data", ctx["data_label"]),
        ("Data as of", f"{ctx['as_of']:%d %b %Y}"), ("Disclaimer", DISCLAIMER),
    ], columns=["Item", "Value"])
    story_df = pd.DataFrame([{"No": c["no"], "Chapter": c["title"], "Headline": c["headline"],
                              "Story": c["text"], "Key points": "\n".join(c["bullets"])}
                             for c in chapters])
    sheets = {
        "Summary": summary,
        "Story": story_df,
        "Portfolio": portfolio_table(ctx),
        "Deployment plan": ctx["sched"],
        "Entry zones": ctx["entry"].drop(columns="weight"),
        "Projection": mc.reset_index().rename(columns={"index": "Year"}),
        "Backtest yearly %": ctx["yearly"].reset_index().rename(columns={"index": "Year", "date": "Year"}),
        "Screener scores": ctx["ranked"][["name", "sector", "composite", "models_passed"]
                                         + list(ctx["gurus"])],
        "Rejected": ctx["rejected"],
    }
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
        head_fill = PatternFill("solid", fgColor=NAVY.lstrip("#"))
        tot_fill = PatternFill("solid", fgColor=BLUE.lstrip("#"))
        for name in xw.book.sheetnames:
            ws = xw.book[name]
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = head_fill
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
            ws.freeze_panes = "A2"
            for row in ws.iter_rows(min_row=2):
                for c in row:
                    if isinstance(c.value, float):
                        c.number_format = "#,##0.##"
                if row[0].value == "TOTAL":
                    for c in row:
                        c.fill, c.font = tot_fill, Font(bold=True, color="FFFFFF")
        ws = xw.book["Story"]
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions["D"].width, ws.column_dimensions["E"].width = 80, 60
        pt = xw.book["Portfolio"]
        for row in pt.iter_rows(min_row=2):
            row[-1].number_format = "0.0%"
            row[-2].number_format = "#,##0"
        sm = xw.book["Summary"]
        for r in (12, 13, 14, 15):                 # drawdown, volatility, CAGRs (1-based + header)
            sm.cell(row=r + 1, column=2).number_format = "0.0%"
        img_row = 2
        for key in ("alloc", "projection", "backtest"):
            img = XLImage(io.BytesIO(charts[key]))
            img.width, img.height = 520, 300
            sm.add_image(img, f"D{img_row}")
            img_row += 16
    return out.getvalue()


# ------------------------------------------------------------------ HTML
def to_html(ctx, chapters, charts):
    def img(b):
        return f'<img src="data:image/png;base64,{base64.b64encode(b).decode()}" style="max-width:100%">'

    logo = ""
    if os.path.exists(LOGO_PATH):
        with open(LOGO_PATH, "rb") as f:
            logo = f'<img src="data:image/png;base64,{base64.b64encode(f.read()).decode()}" width="84" style="border-radius:18px">'
    hero_bg = f"linear-gradient(120deg,{NAVY},{BLUE} 55%,{SKY})"
    if os.path.exists(BANNER_PATH):
        with open(BANNER_PATH, "rb") as f:
            hero_bg = f"url(data:image/png;base64,{base64.b64encode(f.read()).decode()}) center right/cover"
    inv, prof = ctx["investor"], ctx["prof"]
    parts = [f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Nivesh Sarathi AI report</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;background:#F1F5F9;margin:0;color:#1E293B}}
.hero{{background:{hero_bg};color:#fff;padding:40px 40px;min-height:150px;display:flex;gap:22px;align-items:center}}
.hero h1{{margin:0;font-size:32px}} .wrap{{max-width:1050px;margin:24px auto;padding:0 20px}}
.ch{{background:#fff;border-radius:16px;padding:24px 28px;margin-bottom:22px;box-shadow:0 2px 12px rgba(15,23,42,.08);border-top:6px solid {BLUE}}}
.no{{color:{BLUE};font-weight:700;letter-spacing:1px;font-size:13px}} h2{{margin:4px 0;color:{NAVY}}}
.hl{{font-size:19px;font-weight:700;color:{BLUE};margin:6px 0 10px}} .grid{{display:grid;grid-template-columns:1fr 1fr;gap:22px;align-items:start}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th{{background:{NAVY};color:#fff;padding:6px;text-align:left}}
td{{padding:5px 6px;border-bottom:1px solid #E2E8F0}} tr.total td{{background:{BLUE};color:#fff;font-weight:700}}
.disc{{font-size:12px;color:#64748B;text-align:center;margin:20px}}</style></head><body>
<div class="hero">{logo}<div><h1>Nivesh Sarathi AI</h1><div>Your portfolio story · {prof.risk_profile} investor ·
{inr(inv.lump_sum)} now + {inr(inv.monthly)}/month · {prof.horizon_years}-year horizon · prepared {date.today():%d %b %Y}</div></div></div><div class="wrap">"""]
    for c in chapters:
        right = ""
        if c["chart"]:
            right = img(charts[c["chart"]])
        elif c["table"] is not None:
            df = _display(c["table"])
            rows = "".join(
                f'<tr class="{"total" if r.iloc[0] == "TOTAL" else ""}">' +
                "".join(f"<td>{v}</td>" for v in r) + "</tr>" for _, r in df.iterrows())
            right = "<table><tr>" + "".join(f"<th>{h}</th>" for h in df.columns) + "</tr>" + rows + "</table>"
        bullets = "".join(f"<li>{b}</li>" for b in c["bullets"])
        parts.append(f"""<div class="ch"><div class="no">CHAPTER {c['no']} OF {len(chapters)}</div>
<h2>{c['title']}</h2><div class="hl">{c['headline']}</div>
<div class="grid"><div><p>{c['text']}</p><ul>{bullets}</ul></div><div>{right}</div></div></div>""")
    parts.append(f'</div><div class="disc">{DISCLAIMER}</div></body></html>')
    return "".join(parts).encode("utf-8")


def build_context(investor, prof, fund, prices, ranked, rejected, picks, core, rm, mc, bt,
                  curve, yearly, view, ratio, sched, entry, market_pe, market_pe_avg,
                  data_label, weights_profile, gurus):
    """Bundle every result the story and reports need."""
    stock_invested = float(picks["invested"].sum())
    equity = investor.lump_sum - core
    alloc = picks.groupby("sector")["invested"].sum()
    alloc["Nifty index fund"] = core
    alloc = alloc.sort_values(ascending=False).reset_index()
    alloc.columns = ["Label", "Amount"]
    alloc["Share"] = alloc["Amount"] / alloc["Amount"].sum()
    return dict(investor=investor, prof=prof, fund=fund, ranked=ranked, rejected=rejected,
                picks=picks, core=core, lump=investor.lump_sum, stock_invested=stock_invested,
                cash_left=equity - stock_invested, rm=rm, mc=mc, bt=bt, curve=curve,
                yearly=yearly, view=view, ratio=ratio, sched=sched, entry=entry,
                market_pe=market_pe, market_pe_avg=market_pe_avg, data_label=data_label,
                as_of=prices.index[-1], alloc=alloc, weights_profile=weights_profile, gurus=gurus)


def build_report(fmt, ctx, chapters, charts):
    return {"pdf": to_pdf, "pptx": to_pptx, "docx": to_docx, "xlsx": to_xlsx,
            "html": to_html}[fmt](ctx, chapters, charts)
