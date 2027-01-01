"""One function per page. Each receives `x`, the shared page state built in app.py."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from types import SimpleNamespace

import analysis as an
import fundamentals as fa
import indicators as ta
import nse_data as nse
import ui
from indices import GROUPS, group_of

PAGE = 60
NEED = "Open Download data in the sidebar to add more days."
QUADRANTS = {"Leading": "#1f5fbf", "Weakening": "#8f5200", "Lagging": "#7a3fa0", "Improving": "#0b6668"}


def num(v, form="{:.2f}"):
    return form.format(v) if nse.finite(v) else "n/a"


def keep(kind, label, options, key, default=None, where=st, **kw):
    """A select box that remembers its choice when you move between pages."""
    saved = st.session_state.get("_" + key, default)
    index = options.index(saved) if saved in options else 0
    value = getattr(where, kind)(label, options, index=index, key=key, **kw)
    st.session_state["_" + key] = value
    return value


def company_box(x, where=st):
    people = x.people[x.people["symbol"].isin(x.wide["close"].columns)]
    names = dict(zip(people["symbol"], people["company"]))
    if not names:
        st.warning("No prices for this index's companies on this date.")
        st.stop()
    symbol = keep("selectbox", "Company", list(names), "company", where=where,
                  format_func=lambda s: f"{s}: {names[s]}")
    return symbol, names[symbol]


@st.cache_data(show_spinner="Calculating indicators", max_entries=12)
def snapshot(_wide, _people, day, index, v):
    return an.snapshot(_wide, _people["symbol"])


@st.cache_data(show_spinner="Working out fundamentals", max_entries=12)
def company_table(_wide, _people, day, index, v):
    return fa.company_table(_wide, _people, day)


def series(x, name):
    d = x.idx[x.idx["name"] == name].drop_duplicates("date").set_index("date").sort_index()
    return d


def spread(part, whole, did):
    """How widely a move was shared, in words."""
    if not whole:
        return "There are no figures for this date."
    share = part / whole * 100
    return f"{share:.0f}% {did}" + (", so the move was spread widely." if share >= 70 else
                                    ", so the market was mixed." if share > 30 else ". Most did not.")


def rsi_words(v):
    if not nse.finite(v):
        return "RSI needs 15 sessions of history."
    if v >= 70:
        return "The price has risen quickly. This describes speed and does not mean it must fall; it can stay high for weeks."
    if v <= 30:
        return "The price has fallen quickly. This describes speed and does not mean it must rise; it can stay low for weeks."
    return f"Recent {'gains outweigh losses' if v > 50 else 'losses outweigh gains' if v < 50 else 'gains equal losses'}, without being extreme."


def level_card(kind, levels, last, sessions, extreme, when):
    """Support or resistance, or the period's lowest or highest price when there is no turning point."""
    low = kind == "Support"
    side, theme = ("below", "green") if low else ("above", "red")
    if levels:
        return (kind, nse.rupees(levels[0]), f"Nearest earlier turning point {side} the price", theme, "trend",
                f"The price is {abs(last / levels[0] - 1) * 100:.2f}% {'above' if low else 'below'} a level where it changed direction before. "
                "It may or may not do so again.")
    why = (f"{kind} needs 15 sessions of history." if sessions < 15 else
           f"No {kind.lower()} is shown because the price has no earlier turning point {side} it in the stored sessions. "
           f"This is the {'lowest' if low else 'highest'} price in that period instead.")
    return (f"{'Lowest' if low else 'Highest'} in {sessions} sessions", nse.rupees(extreme), f"Reached on {when:%d %b %Y}", "slate", "trend", why)


GUIDE = {
    "10-day average": "The average close of the last 10 sessions. It follows the price closely.",
    "20-day average": "The average close of the last 20 sessions, or about a month.",
    "50-day average": "The average close of the last 50 sessions. It shows the medium-term direction.",
    "200-day average": "The average close of the last 200 sessions. It shows the long-term direction.",
    "Supertrend": "A line that trails the price at a distance set by its usual daily range. It sits below a rising price and above a falling one.",
    "MACD": "The gap between a faster and a slower average. The bars show whether that gap is growing or shrinking.",
    "ADX": "How strong a direction is, whether up or down. 25 or more is commonly read as a clear trend.",
    "Support and resistance": "Earlier turning points. Support, in green, is below the price and resistance, in red, is above it. They are not guarantees.",
    "Pivot points": "Levels worked out from the last session's high, low and close, as reference points for the next session.",
    "Bollinger Bands": "A band around the 20-day average. It widens when prices swing more and narrows when they are calm.",
    "Volume": "Shares traded each session. Tall bars show days with unusual activity.",
    "RSI": "Speed of price changes from 0 to 100. The red area is overbought and the green area is oversold.",
    "Stochastic": "Where the close sits within its recent range. 80 or more is overbought and 20 or less is oversold.",
    "Rate of change": "The percentage change over 12 sessions. Above zero, the price is higher than it was then.",
    "OBV": "A running total that adds volume on up days and subtracts it on down days. Its direction matters, not its size.",
    "ATR": "The usual size of a day's price range. A higher figure means larger daily swings.",
    "Delivery %": "The part of each day's trading that was held beyond the day.",
}


def zone_theme(v, high=70, low=30):
    """Overbought is red, oversold is green."""
    return {"Overbought": "red", "Oversold": "green"}.get(ta.zone(v, high, low), "purple")


# ---------- periods and lists ----------
PERIODS = ["Daily", "Weekly", "Monthly", "Custom dates"]
LAYOUTS = ["Tiles", "Complete list"]


def remembered(label, options, key, where=st, **kw):
    """A row of buttons that keeps its choice when you move between pages."""
    saved = st.session_state.get("_" + key, options[0])
    value = where.segmented_control(label, options, default=saved, key=key, **kw) or saved
    st.session_state["_" + key] = value
    return value


def filters(*widths):
    """One row of choices directly below the page heading."""
    return st.container(key="filters").columns(widths, vertical_alignment="bottom", gap="small")


def period_row(*widths):
    """A row of filters whose third place holds the dates while "Custom dates" is chosen. Returns (columns, dates column)."""
    kind = st.session_state.get("period") or st.session_state.get("_period")
    if kind == "Custom dates":
        cols = filters(1.6, 1.25, 2.1, *widths)
        return [*cols[:2], *cols[3:]], cols[2]
    return filters(1.5, 1.05, *widths), None


def choose_period(x, dates, a, b):
    """Stored sessions chosen by the user, or None if there are none. Periods end on the trading date."""
    saved = st.session_state.get("_period", PERIODS[0])
    kind = a.selectbox("Period", PERIODS, index=PERIODS.index(saved), key="period",
                       help="Weekly is the last 7 days and Monthly the last month, both ending on the trading date in the sidebar.")
    st.session_state["_period"] = kind
    first, last = dates[0], dates[-1]
    start = {"Daily": last, "Weekly": last - pd.Timedelta(days=6),
             "Monthly": last - pd.DateOffset(months=1) + pd.Timedelta(days=1)}.get(kind)
    end = last
    if kind == "Custom dates":
        low, high = first.date(), last.date()
        saved = [min(max(d, low), high) for d in st.session_state.get("_dates", (dates[-min(5, len(dates))].date(), high))]
        picked = b.date_input("From and to", value=saved, min_value=low, max_value=high, format="DD/MM/YYYY", key=f"dates_{low}_{high}",
                              help=f"Stored sessions run from {low:%d %b %Y} to {high:%d %b %Y}. For later dates, change the trading date in the sidebar.")
        if len(picked) < 2:
            st.info("Choose the end date as well. For a single day, click the same date twice.")
            return None
        st.session_state["_dates"] = tuple(picked)
        start, end = map(pd.Timestamp, picked)
    rows = dates[(dates >= start) & (dates <= end)]
    if not len(rows):
        st.info("There was no trading between these dates. Choose a longer range.")
        return None
    if start < first and kind != "Custom dates":
        st.caption(f"Only sessions from {first:%d %B %Y} are stored, so this period starts there.")
    return rows


def period_text(rows):
    return (f"{rows[0]:%d %b %Y}" if len(rows) == 1 else
            f"{rows[0]:%d %b %Y} to {rows[-1]:%d %b %Y}, {len(rows)} sessions")


def up_to(x, end):
    """The page state as it was on an earlier stored session."""
    if end == x.wide["close"].index[-1]:
        return x
    idx = x.idx[x.idx["date"] <= end]
    return SimpleNamespace(**{**vars(x), "day": end.date(), "wide": {k: v.loc[:end] for k, v in x.wide.items()}, "idx": idx,
                              "today": an.index_snapshot(idx) if len(idx) else x.today})


GOOD, BAD = "#cdeedb", "#fbd9d5"


def figures(table, forms, key, name):
    """A sortable list. Rises are green and falls red; overbought is red and oversold green."""
    shade = pd.DataFrame("", table.index, table.columns)
    shade[key] = f"color: {ui.INK}; font-weight: 600"
    paint = lambda good, bad: np.select([good, bad], [f"background-color: {GOOD}; color: {ui.INK}", f"background-color: {BAD}; color: {ui.INK}"], "")
    for c in table.columns:
        if c in ("Change", "Change %") or c.startswith("Against "):
            shade[c] = paint(table[c] > 0, table[c] < 0)
        elif c in ("RSI", "Stochastic"):
            top, bottom = (70, 30) if c == "RSI" else (80, 20)
            shade[c] = paint(table[c] <= bottom, table[c] >= top)
        elif c in ("Support", "Resistance"):
            shade[c] = f"color: {ui.UP if c == 'Support' else ui.DOWN}"
    width = {"Company": 310, "Industry": 240, "Index": 300}
    # No fixed column: Streamlit always draws those in pale grey, which is hard to read.
    st.dataframe(table.style.apply(lambda _: shade, axis=None).format(forms, na_rep="n/a"), hide_index=True, width="stretch", placeholder="n/a",
                 height=min(560, 36 * (len(table) + 1) + 3), column_config={
                     c: st.column_config.Column(width=width.get(c, max(100, 8 * len(c) + 28))) for c in table.columns})
    st.download_button("Download this list", table.to_csv(index=False).encode("utf-8-sig"), f"{name}.csv", "text/csv", key=f"get_{name}")


PRICE = {c: nse.rupees for c in ("Open", "Low", "High", "Close", "Last price", "Close before", "Support", "Resistance")}
FORMS = {**PRICE, "Change": "{:+,.2f}", "Change %": "{:+.2f}%", "Volume": nse.indian, "Delivery": nse.indian, "Delivery %": "{:.2f}%",
         "RSI": "{:.1f}", "Stochastic": "{:.1f}", "P/E": "{:.2f}", "P/B": "{:.2f}", "Dividend yield": "{:.2f}%"}


def day_by_day(table, forms, name):
    table = table.dropna(axis=1, how="all")  # Open, high and low are blank for closing-only indices.
    figures(table.iloc[::-1].reset_index(drop=True), {**forms, "Date": "{:%d %b %Y}"}, "Date", name)


# ---------- market ----------
def all_indices(x):
    ui.title("All NSE indices", f"{len(x.today)} indices reported by NSE on this date.",
             "An index tracks a group of companies as one number. Choose tiles or a complete list, for a day, a week, a month or your own dates. "
             "Green means the index rose, red means it fell, and the small line is its closing value over the stored sessions.",
             "blue", "mosaic",
             "It shows at a glance which parts of the market rose or fell, instead of relying on the NIFTY 50 alone.",
             "For some indices NSE publishes only the closing value, and their tiles say so. Many indices share the same large companies, so they often move together. Bond, VIX and inverse indices behave differently from share indices.")
    if x.today.empty:
        st.info(f"No index history yet. {NEED}")
        return
    (a, p, b, c), custom = period_row(1.25, 2.6)
    layout = remembered("View", LAYOUTS, "layout", a)
    order = b.selectbox("% movement", ["Highest first", "Lowest first"])
    show = c.multiselect("Groups", GROUPS, default=GROUPS[:2], placeholder="Choose groups")
    rows = choose_period(x, pd.DatetimeIndex(sorted(x.idx["date"].unique())), p, custom)
    if rows is None:
        return
    x, many = up_to(x, rows[-1]), len(rows) > 1
    today = x.today.copy()
    if many:
        part = an.period_index(x.idx, rows).reindex(today.index)
        today[["open", "high", "low", "change", "pct"]] = part[["open", "high", "low", "change", "pct"]]
    before = "the close before the period" if many else "the previous close"
    move = today["pct"].round(2)
    known = today["pct"].dropna()
    top, low = (known.idxmax(), known.idxmin()) if len(known) else (None, None)
    base = known.get("Nifty 50", np.nan)

    def against(name):
        if name is None or not nse.finite(base):
            return "There is no NIFTY 50 figure to compare with."
        gap = known[name] - base
        return f"It moved {abs(gap):.2f} points {'more' if gap >= 0 else 'less'} than the NIFTY 50, which changed {base:+.2f}%."

    ui.stats([("Indices up", int((move > 0).sum()), f"Closed above {before}", "green", "arrows", spread(int((move > 0).sum()), len(known), "of indices rose")),
              ("Indices down", int((move < 0).sum()), f"Closed below {before}", "red", "arrows", spread(int((move < 0).sum()), len(known), "of indices fell")),
              ("Largest rise" if top and known[top] > 0 else "Highest move", f"{known[top]:+.2f}%" if top else "n/a", top or "", "blue", "trend", against(top)),
              ("Largest fall" if low and known[low] < 0 else "Lowest move", f"{known[low]:+.2f}%" if low else "n/a", low or "", "slate", "trend", against(low))])
    table = today[[group_of(n) in show for n in today.index]]
    table = table.sort_values("pct", ascending=order == "Lowest first", na_position="last", kind="stable")
    ui.section(f"{len(table)} indices", f"{period_text(rows)}. Change is measured from {before}.", "blue")
    if table.empty:
        st.write("Choose at least one group.")
        return
    closes = x.idx.drop_duplicates(["date", "name"]).pivot(index="date", columns="name", values="close")
    if layout == LAYOUTS[0]:
        past = closes.loc[rows] if many else closes.iloc[-22:]
        ui.grid(ui.index_tile(r, past[r.Index], len(rows)) for r in table.itertuples())
        return
    figures(pd.DataFrame({
        "Index": table.index, "Close": table["close"], "Change": table["change"], "Change %": table["pct"],
        "Close before": table["close"] - table["change"], "Open": table["open"], "Low": table["low"], "High": table["high"],
        "P/E": table["pe"], "P/B": table["pb"], "Dividend yield": table["dy"], "RSI": table["rsi"],
        "Group": [group_of(n) for n in table.index]}).reset_index(drop=True),
        FORMS, "Index", f"indices_{rows[0]:%Y%m%d}_{rows[-1]:%Y%m%d}")
    st.caption("n/a means NSE does not publish the figure for that index. P/E, P/B, dividend yield and RSI are as on the last day of the period.")
    if many:
        ui.section("Day by day", "Every session of the period for one index.", "teal")
        name = st.selectbox("Index to show", list(table.index))
        d = series(x, name).loc[rows[0]:rows[-1]]
        day_by_day(pd.DataFrame({"Date": d.index, "Open": d["open"], "Low": d["low"], "High": d["high"], "Close": d["close"], "Change": d["change"],
                                 "Change %": d["pct"], "P/E": d["pe"], "P/B": d["pb"], "Dividend yield": d["dy"]}), FORMS, "index_days")


def label_places(points, rx, ry):
    """Side of each marker for its name, chosen so that names do not cover each other. points: [(name, x, y)]."""
    wide, tall = 2 * rx / 500, 2 * ry / 320  # size of one pixel on the map at its usual size
    dots = [(px - 8 * wide, px + 8 * wide, py - 8 * tall, py + 8 * tall) for _, px, py in points]
    taken, places = [], []
    for i, (name, px, py) in enumerate(points):
        w, best = 6.6 * len(name) * wide, None
        for side, x0, y0 in (("top center", px - w / 2, py + 8 * tall), ("bottom center", px - w / 2, py - 24 * tall),
                             ("middle right", px + 9 * wide, py - 8 * tall), ("middle left", px - 9 * wide - w, py - 8 * tall)):
            box = (x0, x0 + w, y0, y0 + 16 * tall)
            hits = sum(box[0] < o[1] and o[0] < box[1] and box[2] < o[3] and o[2] < box[3] for o in taken + dots[:i] + dots[i + 1:])
            hits += 2 * (box[0] < 100 - rx or box[1] > 100 + rx)
            if best is None or hits < best[0]:
                best = (hits, side, box)
        taken.append(best[2])
        places.append(best[1])
    return places


def rotation(x):
    ui.title("Sector rotation map", "How each index is moving relative to the NIFTY 50.",
             "Further right means stronger against the NIFTY 50 than its own recent average. Further up means that strength "
             "has been growing. Together they place every index in one of four areas.", "teal", "compass",
             "Money often moves from one part of the market to another. The map shows where strength has been building and where it has been fading.",
             "It compares each index with the NIFTY 50, so an index can be leading while its own price falls. Positions can change within days.")
    a, b, c = filters(1, 1, 1.6)
    group = a.selectbox("Group", ["Sector", "Theme", "Strategy", "Broad market"])
    names = [n for n in x.today.index if group_of(n) == group and n not in ("India VIX", "Nifty 50")]
    long = x.idx["date"].nunique() >= 80 if len(x.idx) else False
    span, step = (50, 10) if long else (10, 5)
    strength, momentum = an.rotation(x.idx, names, span=span, step=step) if names else (pd.DataFrame(), pd.DataFrame())
    if strength.empty:
        st.info(f"The map needs 15 continuous sessions of index history. {NEED}")
        return
    ready = [n for n in strength.columns if nse.finite(strength[n].iloc[-1]) and nse.finite(momentum[n].iloc[-1])]
    lead = strength[ready].iloc[-1].sub(100).abs().sort_values(ascending=False).index
    picked = b.popover("Choose indices", width="stretch").multiselect("Indices", ready, default=list(lead[:12]), key=f"rotation_{group}")
    trail = c.toggle(f"Show the path over the last {'4 weeks' if long else '5 sessions'}", value=long)
    if not picked:
        st.write("Choose at least one index.")
        return
    fig = go.Figure()
    rows, points = [], ([-21, -16, -11, -6, -1] if long else [-5, -4, -3, -2, -1]) if trail else [-1]
    xs, ys = strength[picked].iloc[points], momentum[picked].iloc[points]
    rx = max(1.0, (xs - 100).abs().max().max()) * 1.18
    ry = max(1.0, (ys - 100).abs().max().max()) * 1.18
    for name, x0, x1, y0, y1 in (("Leading", 100, 100 + rx, 100, 100 + ry), ("Weakening", 100, 100 + rx, 100 - ry, 100),
                                 ("Lagging", 100 - rx, 100, 100 - ry, 100), ("Improving", 100 - rx, 100, 100, 100 + ry)):
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1, fillcolor=QUADRANTS[name], opacity=.07, line_width=0,
                      layer="below")
        right, top = x0 == 100, y0 == 100
        fig.add_annotation(x=x1 if right else x0, y=y1 if top else y0, text=f"<b>{name}</b>", showarrow=False,
                           xanchor="right" if right else "left", yanchor="top" if top else "bottom",
                           font=dict(color=QUADRANTS[name], size=15))
    sides = label_places([(n.replace("Nifty ", "").replace("NIFTY ", ""), xs[n].iloc[-1], ys[n].iloc[-1]) for n in picked], rx, ry)
    for n, side in zip(picked, sides):
        q = an.quadrant(xs[n].iloc[-1], ys[n].iloc[-1])
        short = n.replace("Nifty ", "").replace("NIFTY ", "")
        if trail:
            fig.add_scatter(x=xs[n], y=ys[n], mode="lines", line=dict(color=QUADRANTS[q], width=1.5), opacity=.5,
                            hoverinfo="skip", showlegend=False)
        fig.add_scatter(x=[xs[n].iloc[-1]], y=[ys[n].iloc[-1]], mode="markers+text", text=[short],
                        textposition=side, marker=dict(color=QUADRANTS[q], size=13, line=dict(color="#fff", width=2)),
                        name=n, showlegend=False,
                        hovertemplate=f"{n}<br>Strength %{{x:.2f}}<br>Momentum %{{y:.2f}}<extra></extra>")
        rows.append({"Index": n, "Position": q, "Strength": xs[n].iloc[-1], "Momentum": ys[n].iloc[-1],
                     "Day %": x.today.loc[n, "pct"]})
    fig.update_xaxes(range=[100 - rx, 100 + rx], title=f"Relative strength (100 = its own {span}-session average)")
    fig.update_yaxes(range=[100 - ry, 100 + ry], title="Momentum of that strength")
    place = {q: [v["Index"].replace("Nifty ", "").replace("NIFTY ", "") for v in rows if v["Position"] == q] for q in QUADRANTS}
    about = {"Leading": "Stronger against the NIFTY 50 than their recent average, and that strength has been growing.", "Weakening": "Still stronger than their recent average, but the strength has been fading.",
             "Lagging": "Weaker against the NIFTY 50 than their recent average, and still losing ground.", "Improving": "Still weaker than their recent average, but the gap has been closing."}
    themes = {"Leading": "blue", "Weakening": "amber", "Lagging": "purple", "Improving": "teal"}
    left, right = st.columns([1.7, 1], gap="small")
    with right:
        ui.stats([(q, len(v), f"{', '.join(v[:4])}{f' and {len(v) - 4} more' if len(v) > 4 else ''}" or "None of the chosen indices", themes[q], "compass", about[q])
                  for q, v in place.items()], stack=True)
    with left:
        ui.plain_figure(fig, 425)
    ui.section("Position of each index", "The figures behind the map. Click a heading to sort.", "teal",
               "The numbers show how far an index is from the centre. Figures close to 100 mean it has moved much like the NIFTY 50.",
               "An index close to 100 can change area on a very small move, so its label says little.")
    two = st.column_config.NumberColumn(format="%.2f")
    st.dataframe(pd.DataFrame(rows).sort_values("Strength", ascending=False), hide_index=True, width="stretch",
                 column_config={"Strength": two, "Momentum": two, "Day %": st.column_config.NumberColumn(format="%+.2f%%")})
    st.caption("Position describes past movement relative to the NIFTY 50. It does not predict what comes next. "
               f"Strength is the index/NIFTY 50 ratio against its {span}-session average; momentum is its change over {step} sessions.")


def breadth(x):
    ui.title("Breadth and strength", f"How widely the move is shared across {x.index}.",
             "An index can rise because of a few large companies. Breadth counts how many companies took part, and relative "
             "strength shows which ones moved more or less than the index.", "purple", "arrows",
             "A rise shared by most companies reflects the whole group. A rise carried by a few can hide weakness in the rest.",
             "Every company counts equally here, while the index gives more weight to larger ones. The two can disagree on the same day.")
    have = len(x.wide["close"])
    spans = {"1 week": 5, "2 weeks": 10, "4 weeks": 20, "3 months": 63, "6 months": 125, "1 year": 250}
    fits = [s for s, n in spans.items() if n < have] or ["1 week"]
    span = filters(1, 3)[0].selectbox("Compare relative strength over", fits, index=min(len(fits) - 1, 3))
    sessions = spans[span]
    fast, slow = (50, 200) if have >= 200 else (10, 20)
    br = an.breadth(x.wide, x.people["symbol"])
    now, share = br.iloc[-1], lambda v: num(v, "{:.0f}%")
    traded = int((x.wide["close"].reindex(columns=x.people["symbol"]).iloc[-1]).notna().sum())
    half = lambda v: ("There is not enough history yet." if not nse.finite(v) else
                      f"{'Most' if v > 50 else 'Half' if v == 50 else 'Fewer than half'} of the companies are priced above their own average for this period.")
    ui.stats([("Advances", int(now["Advances"]), "Companies that closed higher", "green", "arrows", spread(int(now["Advances"]), traded, "of companies rose")),
              ("Declines", int(now["Declines"]), "Companies that closed lower", "red", "arrows", spread(int(now["Declines"]), traded, "of companies fell")),
              (f"Above {fast}-day average", share(now[f"above{fast}"]), "Share of companies above their short average", "blue", "trend", half(now[f"above{fast}"])),
              (f"Above {slow}-day average", share(now[f"above{slow}"]), "Share of companies above their longer average", "purple", "trend", half(now[f"above{slow}"]))])
    recent = br.iloc[-125:]
    left, right = st.columns(2, gap="small")
    if recent[f"above{fast}"].notna().sum() > 1:
      with left:
        ui.section("Companies above their averages", "", "blue",
                   "It shows whether strength is spreading to more companies or narrowing to fewer.",
                   "Averages react late, so this line turns after prices have already moved.")
        fig = go.Figure()
        for col, label, colour in ((f"above{fast}", f"Above {fast}-day average", ui.BLUE),
                                   (f"above{slow}", f"Above {slow}-day average", ui.PURPLE)):
            line = recent[col].dropna()
            fig.add_scatter(x=line.index, y=line, name=label, mode="lines+markers", line=dict(color=colour, width=2))
        fig.update_yaxes(range=[0, 100], ticksuffix="%")
        ui.plain_figure(fig, 330, hovermode="x unified")
    with right:
        ui.section(f"Relative strength over {span}", "", "purple",
               "It separates a company's own movement from the general market. A share can rise and still lag its index.",
               "The result depends on the period chosen. One results day or news item can explain most of the gap.")
    own, base = series(x, x.index)["close"], series(x, "Nifty 50")["close"]
    if min(len(x.wide["close"]), len(own), len(base)) <= sessions:
        right.info(f"This needs {sessions + 1} continuous sessions of history. {NEED}")
        return
    rs = an.relative_strength(x.wide, x.people, own, base, sessions)
    if x.index == "Nifty 50":
        rs = rs.drop(columns="vs_index")
    rs = rs.reset_index().rename(columns={
        "symbol": "Symbol", "company": "Company", "industry": "Industry", "ret": "Return",
        "vs_index": f"Against {x.index}", "vs_nifty": "Against Nifty 50", "vs_industry": "Against industry median"})
    rs = rs[["Symbol", *[c for c in rs.columns if c not in ("Symbol", "Company", "Industry")], "Company", "Industry"]]
    right.dataframe(rs, hide_index=True, width="stretch", height=330, column_config={
        c: st.column_config.NumberColumn(format="%+.2f%%") for c in rs.columns if c not in ("Symbol", "Company", "Industry")})
    st.caption("Relative strength is each company's return, and how far it is ahead of or behind the index and its industry. Differences are in percentage points. The industry median uses companies in this index only.")


# ---------- companies ----------
def companies(x):
    ui.title("Companies", f"Prices, volume, delivery and technical readings for {x.index}.",
             "Choose tiles or a complete list, for a day, a week, a month or your own dates. Green means the price rose and red means it fell. The small line is the closing price "
             "over the stored sessions, and the slider shows where the open and close sat between the low and the high.",
             "indigo", "city",
             "It puts price, trading activity and momentum side by side, so a large move can be seen together with the trading behind it.",
             "One day's movement says little on its own. Results, dividends and news can move a single share sharply.")
    (a, p, c, e, b), custom = period_row(1.25, 1.25, 1.25)
    layout = remembered("View", LAYOUTS, "layout", a)
    order = c.selectbox("% movement", ["Highest first", "Lowest first"])
    only = e.selectbox("Show", ["All companies", "Overbought (RSI)", "Oversold (RSI)"])
    basis = b.selectbox("Movement up to", ["Closing price", "Last traded price"])
    rows = choose_period(x, x.wide["close"].index, p, custom)
    if rows is None:
        return
    x, many = up_to(x, rows[-1]), len(rows) > 1
    before = "the close before the period" if many else "the previous close"
    snap = snapshot(x.wide, x.people, x.day, x.index, x.v).join(x.people.set_index("symbol"))
    absent = [s for s in x.people["symbol"] if s not in snap.index]
    if many:
        part = an.period_prices(x.wide, snap.index, rows).reindex(snap.index)
        snap[part.columns] = part
    snap["shown"] = snap["close" if basis == "Closing price" else "last"]
    snap["pct"] = (snap["shown"] / snap["prev"] - 1) * 100
    snap = snap.sort_values("pct", ascending=order == "Lowest first", kind="stable")
    moves, known = snap["pct"].round(2), snap["rsi"].notna().any()
    day, usual = snap["deliv_pct"].median(), snap["deliv_avg"].median()
    held = ("There is no usual level to compare with yet." if not (nse.finite(day) and nse.finite(usual)) else
            f"{'More' if day > usual else 'Less'} of the trading than usual was held beyond the day. The usual level is {usual:.2f}%.")
    if many and nse.finite(day):
        held = f"For the middle company, {day:.0f} of every 100 shares traded in the period were held beyond the day."
    ui.stats([("Companies up", int((moves > 0).sum()), f"Above {before}", "green", "arrows", spread(int((moves > 0).sum()), int(moves.notna().sum()), "of companies rose")),
              ("Companies down", int((moves < 0).sum()), f"Below {before}", "red", "arrows", spread(int((moves < 0).sum()), int(moves.notna().sum()), "of companies fell")),
              ("Overbought (RSI)", int((snap["rsi"] >= 70).sum()) if known else "n/a", "RSI of 70 or more", "red", "gauge",
               "Prices that have risen quickly. It describes speed and does not mean they must fall."),
              ("Oversold (RSI)", int((snap["rsi"] <= 30).sum()) if known else "n/a", "RSI of 30 or less", "green", "gauge",
               "Prices that have fallen quickly. It describes speed and does not mean they must rise."),
              ("Median delivery", num(snap["deliv_pct"].median(), "{:.2f}%"), "Middle value of traded shares delivered", "teal", "volume", held)])
    if absent:
        st.info(f"No data on this date for {len(absent)}: {', '.join(absent[:15])}{' and more' if len(absent) > 15 else ''}. "
                "They may not have been listed, or used a different symbol.")
    if only != "All companies":
        snap = snap[snap["rsi"] >= 70] if "Overbought" in only else snap[snap["rsi"] <= 30]
    if snap.empty:
        st.write("No companies match on this date.")
        return
    pages = max(1, -(-len(snap) // PAGE)) if layout == LAYOUTS[0] else 1
    head, turn = st.columns([5, 1], gap="small", vertical_alignment="center") if pages > 1 else (st.container(), None)
    page = turn.number_input(f"Page (of {pages})", 1, pages, 1, label_visibility="collapsed") if pages > 1 else 1
    with head:
        ui.section(f"{len(snap)} companies in {x.index}", f"{f'Page {page} of {pages}. ' if pages > 1 else ''}{period_text(rows)}. Change is measured from {before}.", "indigo")
    if layout == LAYOUTS[1]:
        company_list(x, snap, rows, basis)
        return
    past = x.wide["close"].loc[rows] if many else x.wide["close"].iloc[-22:]
    ui.grid(ui.company_tile(r, x.chosen, x.gaps.get(r.Index), past[r.Index], len(rows))
            for r in snap.iloc[(page - 1) * PAGE:page * PAGE].itertuples())


def company_list(x, snap, rows, basis):
    table = {"Symbol": snap.index, "Company": snap["company"], "Close": snap["close"]}
    if basis != "Closing price":
        table["Last price"] = snap["last"]
    table |= {"Change": snap["shown"] - snap["prev"], "Change %": snap["pct"], "Close before": snap["prev"], "Open": snap["open"],
              "Low": snap["low"], "High": snap["high"], "Volume": snap["volume"],
              "Delivery": snap["deliv"], "Delivery %": snap["deliv_pct"], "RSI": snap["rsi"], "Stochastic": snap["stoch"],
              "Support": snap["support"], "Resistance": snap["resistance"]}
    forms = dict(FORMS)
    for label, (_, col, _) in ui.AVERAGES.items():
        if label in x.chosen:
            table[f"Against {label}"] = (snap["close"] / snap[col] - 1) * 100
            forms[f"Against {label}"] = "{:+.2f}%"
    if "Supertrend" in x.chosen:
        table["Supertrend"] = snap["super"].map({1: "Rising", -1: "Falling"}).fillna("n/a")
    if len(rows) > 1:
        table["Sessions traded"] = snap["sessions"]
    table["Industry"] = snap["industry"]
    figures(pd.DataFrame(table).reset_index(drop=True), forms, "Symbol", f"companies_{rows[0]:%Y%m%d}_{rows[-1]:%Y%m%d}")
    st.caption("RSI, Stochastic, support, resistance and trend are as on the last day of the period. n/a under support or resistance means there is "
               "no earlier turning point on that side. Prices and volumes are adjusted for splits and bonuses.")
    if len(rows) > 1:
        ui.section("Day by day", "Every session of the period for one company.", "teal")
        names = dict(snap["company"])
        symbol = st.selectbox("Company to show", list(names), format_func=lambda s: f"{s}: {names[s]}")
        d = pd.DataFrame({f: x.wide[f].loc[rows, symbol] for f in ("open", "low", "high", "close", "prev", "volume", "deliv", "deliv_pct")}).dropna(subset=["close"])
        day_by_day(pd.DataFrame({"Date": d.index, "Open": d["open"], "Low": d["low"], "High": d["high"], "Close": d["close"],
                                 "Change": d["close"] - d["prev"], "Change %": (d["close"] / d["prev"] - 1) * 100, "Volume": d["volume"],
                                 "Delivery": d["deliv"], "Delivery %": d["deliv_pct"]}), FORMS, "company_days")


def frame(x, symbol):
    return pd.DataFrame({f: x.wide[f][symbol] for f in ("open", "high", "low", "close", "volume", "deliv_pct")}
                        ).dropna(subset=["close"])


def gap_note(x, symbol):
    gap = x.gaps.get(symbol)
    if gap is not None:
        st.warning(f"Unusual price jump on {gap:%d %B %Y}. Check for a split, demerger or new listing; "
                   "figures that use older prices may be unreliable.")


def chart(x):
    ui.title("Technical chart", "Price with trend, momentum, volume and price levels.",
             "Each candle is one session: the thick part runs from open to close and the thin line from low to high. "
             "Green candles closed above their open and red ones below. Add or remove them with the Lines and panels button.",
             "slate", "candles",
             "It shows the path behind today's price: how it got here, how much trading took place and where it turned before.",
             "Charts describe the past. With about a month stored, longer patterns cannot be seen yet.")
    a, b, e, f = filters(1, 2.4, 1.2, 1.2)
    kind = a.selectbox("Chart of", ["Company", "Index"])
    if kind == "Index":
        if x.today.empty:
            st.info(f"No index history yet. {NEED}")
            return
        names = list(x.today.index)
        name = keep("selectbox", "Index to chart", names, "chart_index", x.index, b)
        d, options = series(x, name), ["RSI", "Stochastic", "Rate of change", "Volume", "OBV", "ATR"]
    else:
        name, _ = company_box(x, b)
        d = frame(x, name)
        options = ["RSI", "Stochastic", "Rate of change", "Volume", "Delivery %", "OBV", "ATR"]
        gap_note(x, name)
    periods = {"3 months": 63, "6 months": 125, "1 year": 250}
    fits = [p for p, n in periods.items() if n < len(d)]
    period = e.selectbox("Period", ["All stored days", *fits])
    pop = f.popover("Lines and panels", width="stretch")
    extras = pop.multiselect("On the price chart", ["Support and resistance", "Pivot points", "Bollinger Bands"],
                            default=["Support and resistance"])
    panels = pop.multiselect("Panels below", options, default=["Volume", "RSI"])
    panels += [t for t in ("MACD", "ADX") if t in x.chosen]
    d = d.dropna(subset=["close"])
    if len(d) < 2:
        st.info(f"A chart needs at least two continuous sessions. {NEED}")
        return
    if d["open"].isna().all():
        st.info("NSE publishes only the closing value of this index. The chart is therefore a line, and Stochastic, support, "
                "resistance, lowest and highest are worked out from closing values.")
    c = d["close"]
    high, low = d["high"].fillna(c), d["low"].fillna(c)
    k, rsi = ta.stochastic(high, low, c)[0].iloc[-1], ta.rsi(c).iloc[-1]
    sup, res = ta.support_resistance(high, low, c)
    usual = ta.sma(d["volume"], 20).iloc[-1]
    ratio = d["volume"].iloc[-1] / usual if usual else np.nan
    avg = ta.sma(c, 20).iloc[-1]
    least, least_on, most, most_on, count = ta.period_range(high, low)
    move = (c.iloc[-1] / c.iloc[-2] - 1) * 100
    ui.stats([("Close", nse.rupees(c.iloc[-1]), f"{move:+.2f}% from the previous session",
               "green" if round(move, 2) > 0 else "red" if round(move, 2) < 0 else "slate", "candles",
               f"The price is {abs(c.iloc[-1] / avg - 1) * 100:.2f}% {'above' if c.iloc[-1] >= avg else 'below'} its 20-day average of {nse.rupees(avg)}."
               if nse.finite(avg) else "A 20-day average needs 20 sessions of history."),
              ("RSI (14)", num(rsi, "{:.0f}"), f"{ta.zone(rsi, 70, 30)} (70 and 30 are the limits)", zone_theme(rsi), "gauge", rsi_words(rsi)),
              ("Stochastic", num(k, "{:.0f}"), f"{ta.zone(k, 80, 20)} (80 and 20 are the limits)", zone_theme(k, 80, 20), "gauge",
               f"The close is {'near the top' if k >= 80 else 'near the bottom' if k <= 20 else 'in the upper half' if k >= 50 else 'in the lower half'} of its recent range."
               if nse.finite(k) else "Stochastic needs 18 sessions of history."),
              ("Volume", num(ratio, "{:.2f}x"), "Against its 20-day average", "teal", "volume",
               "There is no usual level to compare with." if not nse.finite(ratio) else
               "More trading than usual, so the day's move reflects wider activity." if ratio >= 1.2 else
               "Less trading than usual, so the day's move carries less weight." if ratio <= .8 else "Trading was close to its usual level."),
              level_card("Support", sup, c.iloc[-1], count, least, least_on),
              level_card("Resistance", res, c.iloc[-1], count, most, most_on)])
    ui.draw_chart(d, x.chosen, panels, extras, periods.get(period, len(d)), name)
    shown = list(dict.fromkeys([*x.chosen, *extras, *panels]))
    ui.section("How to read this chart", "Only the lines and panels switched on now are listed.", "slate")
    ui.guide([(t, GUIDE[t]) for t in shown])
    st.caption("Pivot points are for the next session. Support and resistance are recent turning points in price, not guarantees.")


def company_figures(table):
    table = table.assign(market_cap=table["market_cap"].round())
    show = table.reset_index()[["symbol", "company", "industry", "close", "market_cap", "pe", "industry_pe", "pe_gap",
                                "pe_median", "eps", "eps_change", "dividend", "yield"]].sort_values("market_cap", ascending=False)
    show = show.dropna(axis=1, how="all")  # columns that need a longer history
    n = lambda label, form, note=None: st.column_config.NumberColumn(
        label, format=form, help=note, width=max(90, 8 * len(label) + 28))  # wide enough for the heading
    st.dataframe(show, hide_index=True, width="stretch", height=430, column_config={
        "symbol": "Symbol", "company": "Company", "industry": "Industry", "close": n("Close", "₹%.2f"),
        "market_cap": n("Market value (₹ crore)", "localized"), "pe": n("P/E", "%.2f"),
        "industry_pe": n("Industry median P/E", "%.2f", "Median of this index's companies in the same industry"),
        "pe_gap": n("P/E against industry", "%+.1f%%"), "pe_median": n("Own 1-year median P/E", "%.2f"),
        "eps": n("Implied EPS", "₹%.2f", "Closing price divided by P/E"),
        "eps_change": n("Implied EPS, 1-year change", "%+.1f%%"),
        "dividend": n("Dividend, 12 months", "₹%.2f", "Per share, by ex-date"), "yield": n("Dividend yield", "%.2f%%")})


def fundamentals(x):
    ui.title("Fundamental analysis", "Built only from figures NSE publishes free of charge.",
             "Fundamentals compare the price with what a company earns, owns and pays out. Figures are most useful when set "
             "against similar companies or the same company's past.", "amber", "report",
             "Over years, a share price tends to follow the profit of the business. These figures show how much is being paid for that profit today.",
             "Valuation alone does not show quality or growth. Debt, margins and cash flow are not in NSE's free files.")
    val = fa.index_valuation(x.idx, x.index) if len(x.idx) else pd.DataFrame()
    if val.empty or val.iloc[-1].isna().all():
        st.info(f"NSE valuation figures for this index are not available for this date. {NEED}")
    else:
        now, cards = val.iloc[-1], []
        for col, label, form, note, theme, art in (
                ("pe", "P/E", "{:.2f}", "Price for each rupee of yearly profit.", "amber", "report"),
                ("pb", "P/B", "{:.2f}", "Price for each rupee of net assets.", "blue", "city"),
                ("dy", "Dividend yield", "{:.2f}%", "Yearly dividends as a share of price.", "teal", "volume"),
                ("roe", "Implied return on equity", "{:.2f}%", "P/B divided by P/E.", "purple", "gauge")):
            below = fa.share_below(val[col])
            past = (f"Higher than {below:.0f}% of the last {val[col].notna().sum() - 1} sessions." if nse.finite(below)
                    else "Not enough history to compare.")
            value = now[col]
            means = {"pe": f"About ₹{value:.2f} is paid for every ₹1 of yearly profit.",
                     "pb": f"About ₹{value:.2f} is paid for every ₹1 of net assets.",
                     "dy": f"Every ₹100 of index value paid about ₹{value:.2f} in dividends over a year.",
                     "roe": f"The companies together earn about ₹{value:.2f} a year on every ₹100 of net assets."}[col]
            cards.append((label, num(value, form), f"{note} {past}", theme, art,
                          means if nse.finite(value) else "NSE gives no figure for this index."))
        ui.stats(cards)
    compare, history, detail = st.tabs(["Company comparison", f"{x.index} history", "Company detail"])
    with history:
        ui.section(f"{x.index} valuation", "How the market has priced the index as a whole.", "amber",
                   "It gives a yardstick for the companies inside the index, and shows whether the whole group has become dearer or cheaper.",
                   "A short history says little. A level that looks high or low here may be ordinary over several years.")
        if len(val) < 10 or val.iloc[-1].isna().all():
            st.info(f"This chart needs 10 sessions of valuation figures. {NEED}")
        else:
            pick = st.segmented_control("Show history of", ["P/E", "P/B", "Dividend yield"], default="P/E") or "P/E"
            s = val[{"P/E": "pe", "P/B": "pb", "Dividend yield": "dy"}[pick]]
            fig = go.Figure(go.Scatter(x=s.index, y=s, name=pick, line=dict(color=ui.BLUE, width=2)))
            fig.add_hline(y=s.median(), line=dict(color=ui.AMBER, dash="dash"), annotation_text=f"Median {s.median():.2f}")
            ui.plain_figure(fig, 280, hovermode="x unified")
    with compare:
        ui.section("Company comparison", "Every company in the index side by side. Click a heading to sort.", "blue",
                   "P/E is most useful between similar companies, so each one is set against the middle value of its industry.",
                   "Some industries have only a few companies in this index, so their middle value can rest on two or three figures.")
        table = company_table(x.wide, x.people, x.day, x.index, x.v)
        if table["pe"].isna().all() and table["market_cap"].isna().all():
            st.info(f"Company P/E and market value are not downloaded for this date. {NEED}")
        else:
            company_figures(table)
    with detail:
        ui.section("Company detail", "P/E over time, with dividends, splits, bonuses and board meetings from NSE notices.", "purple",
                   "Notices explain many sudden changes: a split or bonus changes the price without changing what the company is worth.",
                   "P/E moves when the price or the profit changes. A rising P/E can simply mean that profit fell.")
        symbol, name = company_box(x)
        gap_note(x, symbol)
        pe = fa.pe_history(x.day)
        if symbol in pe.columns and pe[symbol].notna().sum() > 2:
            s = pe[symbol].dropna()
            fig = go.Figure(go.Scatter(x=s.index, y=s, name="P/E", line=dict(color=ui.PURPLE, width=2)))
            ui.plain_figure(fig, 260, hovermode="x unified")
            st.caption(f"{name}: weekly P/E")
        acts, meet = fa.events(symbol, x.day)
        a, b = st.columns(2)
        dates = lambda label: st.column_config.DateColumn(label, format="DD MMM YYYY")
        a.markdown("**Dividends, splits and bonuses**")
        if acts.empty:
            a.write("None in the downloaded notices.")
        else:
            a.dataframe(acts[["ex", "purpose"]], hide_index=True, width="stretch",
                        column_config={"ex": dates("Ex-date"), "purpose": "Notice"})
        b.markdown("**Board meetings**")
        if meet.empty:
            b.write("None in the downloaded notices.")
        else:
            b.dataframe(meet[["date", "topic"]], hide_index=True, width="stretch",
                        column_config={"date": dates("Date"), "topic": "Agenda"})
    st.caption("NSE's free files do not include full financial statements, so ROCE, margins, debt and cash flow are not shown. "
               "P/E is blank where a company has no positive earnings. Notices cover the last month and may not be complete.")


@st.cache_data(show_spinner="Checking every company", max_entries=12)
def all_checks(_x, day, index, v, chosen):
    """Conditions for every company that traded: symbol -> list of analysis.Check."""
    x = _x
    snap = snapshot(x.wide, x.people, x.day, x.index, x.v)
    table = company_table(x.wide, x.people, x.day, x.index, x.v)
    own = series(x, x.index)["close"] if len(x.idx) else pd.Series(dtype=float)
    room = min(len(own), len(x.wide["close"])) - 1
    n, label = next(((k, w) for k, w in ((63, "3-month"), (20, "4-week"), (10, "2-week")) if room >= k), (0, "2-week"))
    ahead = an.returns(x.wide["close"][snap.index].ffill(limit=5), n) - an.returns(own, n) if n else pd.Series(np.nan, snap.index)
    out = {}
    for s in snap.index:
        r = {**table.loc[s].to_dict(), **snap.loc[s].to_dict(), "rs_label": label, "rs": ahead[s]}
        out[s] = an.checks(r, chosen, index)
    # Leave out conditions that no company has enough history for.
    usable = [i for i in range(len(next(iter(out.values()), []))) if any(q[i].met is not None for q in out.values())]
    return {s: [q[i] for i in usable] for s, q in out.items()}


def scorecard(x):
    ui.title("Company scorecard", "Which factual conditions are met on this date, with the reading behind each.",
             "Each condition is a plain yes-or-no fact about price, trading or valuation. View one company in detail, "
             "or every company in the index in one table.", "plum", "checklist",
             "It brings price, trading and valuation together, so no single figure is read on its own.",
             "More conditions met does not mean a better company. Each condition counts the same, whatever its importance.")
    views = ["Individual company", "Complete list"]
    a, b, c = filters(1.5, 1.5, 2)
    view = a.segmented_control("View", views, default=st.session_state.get("_score_view", views[0]), key="score_view") or views[0]
    st.session_state["_score_view"] = view
    every = all_checks(x, x.day, x.index, x.v, tuple(x.chosen))
    if not any(every.values()):
        st.info(f"Not enough history for any condition yet. {NEED}")
        return
    if view == views[1]:
        score_list(x, every, b, c)
    else:
        score_one(x, every, c)
    st.caption("The count is a summary of facts, not a rating or recommendation. Conditions that need more history are left out. "
               "Trend conditions follow the switches in the sidebar.")


def score_one(x, every, where):
    symbol, name = company_box(x, where)
    gap_note(x, symbol)
    if symbol not in every:
        st.info("This company did not trade on this date.")
        return
    rows = every[symbol]
    known = [q for q in rows if q.met is not None]
    ui.section(f"{symbol}: {sum(q.met for q in known)} of {len(known)} conditions met", name, "plum")
    groups = {g: [(q.text, q.reading, q.met) for q in rows if q.group == g] for g in dict.fromkeys(q.group for q in rows)}
    ui.facts([(q.short, q.reading, q.met) for q in rows])
    ui.section("What each condition means", "The same conditions in groups, with what a met or unmet condition tells you.", "slate")
    st.html(ui.scorecard(groups))


def score_list(x, every, a, b):
    people = x.people.drop_duplicates("symbol").set_index("symbol")
    heads = next(iter(every.values()))
    ui.section(f"{len(every)} companies in {x.index}", "Green means the condition is met and orange means it is not. Click a heading to sort.", "plum")
    words = a.segmented_control("Cells show", ["Readings", "Met or not met"], default="Readings", key="score_cells") == "Met or not met"
    fields = sorted(people.loc[list(every), "industry"].dropna().unique())
    only = b.multiselect("Industries", fields, placeholder="All industries")
    pick = sorted(s for s in every if not only or people.loc[s, "industry"] in only)
    say = {True: "Met", False: "Not met", None: "n/a"}
    base = pd.DataFrame({"Symbol": pick,
                         "Met": [sum(q.met is True for q in every[s]) for s in pick],
                         "Checked": [sum(q.met is not None for q in every[s]) for s in pick]})
    cells = pd.DataFrame({q.short: [say[every[s][i].met] if words else every[s][i].value for s in pick] for i, q in enumerate(heads)})
    about = pd.DataFrame({"Company": [people.loc[s, "company"] for s in pick], "Industry": [people.loc[s, "industry"] for s in pick]})
    table = pd.concat([base, cells, about], axis=1)
    shade = pd.DataFrame("", table.index, table.columns)
    shade["Symbol"] = f"color: {ui.INK}; font-weight: 600"
    for i, q in enumerate(heads):
        shade[q.short] = [f"background-color: {ui.STATE[every[s][i].met][2]}; color: {ui.INK}" for s in pick]
    styled = table.style.apply(lambda _: shade, axis=None)
    if not words:
        styled = styled.format({q.short: q.form for q in heads}, na_rep="n/a")
    wide = lambda label, note=None: st.column_config.Column(label, help=note, width=max(90, 8 * len(label) + 28))
    st.dataframe(styled, hide_index=True, width="stretch", height=min(560, 36 * (len(table) + 1) + 3), column_config={
        "Symbol": st.column_config.Column(width=120), "Company": st.column_config.Column(width=310),
        "Industry": st.column_config.Column(width=240), "Met": wide("Met", "Conditions met"),
        "Checked": wide("Checked", "Conditions with a reading"), **{q.short: wide(q.short, q.text) for q in heads}})
    st.html(ui.legend())
    ui.section("How many companies meet each condition", "Counted across the companies shown in the table.", "slate")
    totals = {}
    for i, q in enumerate(heads):
        seen = [every[s][i].met for s in pick if every[s][i].met is not None]
        totals.setdefault(q.group, []).append((q.text, sum(seen), len(seen)))
    st.html(ui.scorecard_totals(totals))


def backtest(x):
    ui.title("Backtest", "What would have happened if a fixed rule had been followed in the past.",
             "The rule is applied to stored prices day by day and compared with simply holding the share throughout. "
             "It describes the past only.", "indigo", "clock",
             "It tests an idea against what actually happened, including the cost of trading.",
             "One company over a short period proves little. A rule that worked in the past may not work again.")
    a, b, c, e = filters(1.5, 1.5, 1, 1)
    symbol, name = company_box(x, a)
    rule = b.selectbox("Rule: invested while", an.RULES)
    d = frame(x, symbol)
    lengths = [v for v in (10, 20, 50, 100, 200) if len(d) - v >= an.BACKTEST_DAYS]  # only lengths with enough history
    lengths = lengths if len(lengths) > 1 else [10, 20]
    n = c.select_slider("Moving average length", lengths, value=max(v for v in lengths if v <= 50), disabled=rule != an.RULES[0])
    cost = e.slider("Cost of each trade (%)", 0.0, 1.0, 0.2, 0.05, help="Brokerage, taxes and price slippage, charged on every entry and exit")
    gap_note(x, symbol)
    curve, s = an.backtest(d, rule, n, cost)
    if curve is None:
        ready = an.rule_state(d, rule, n).shift(1).notna().sum()
        needs = f"This rule needs {len(d) + an.BACKTEST_DAYS - ready} continuous sessions and" if ready else "This rule needs a longer history:"
        st.info(f"{needs} {symbol} has {len(d)}. Choose another rule above, or open Download data in the sidebar to add more days.")
        return
    r, h = s["Rule"], s["Held throughout"]
    entries = f"{s['entries']} {'entry' if s['entries'] == 1 else 'entries'}"
    ui.stats([("Following the rule", f"{r['ret']:+.1f}%", "Change in value after costs", "blue", "trend",
               f"The rule ended {abs(r['ret'] - h['ret']):.1f} points {'ahead of' if r['ret'] >= h['ret'] else 'behind'} holding throughout."),
              ("Held throughout", f"{h['ret']:+.1f}%", "Change in value over the same period", "amber", "trend", f"₹100 held from the start became about ₹{100 + h['ret']:.0f}."),
              ("Largest fall, rule", f"{r['fall']:.1f}%", "From a high point to the next low", "purple", "arrows",
               f"At worst, ₹100 at a high point fell to about ₹{100 - abs(r['fall']):.0f}."),
              ("Largest fall, held", f"{h['fall']:.1f}%", "From a high point to the next low", "slate", "arrows",
               f"At worst, ₹100 at a high point fell to about ₹{100 - abs(h['fall']):.0f}."),
              ("Time invested", f"{s['invested']:.0f}%", f"{entries}", "teal", "clock",
               f"For the other {100 - s['invested']:.0f}% of the time the rule was in cash.")])
    fig = go.Figure()
    for col, colour in (("Rule", ui.BLUE), ("Held throughout", ui.AMBER)):
        fig.add_scatter(x=curve.index, y=curve[col], name=col, line=dict(color=colour, width=2))
    fig.update_yaxes(title="Value of ₹100")
    ui.plain_figure(fig, 330, hovermode="x unified")
    st.caption(f"{curve.index[0]:%d %b %Y} to {curve.index[-1]:%d %b %Y}, {entries}. The rule is checked at each close and acted on "
               "at the next open. Dividends and interest on cash are not included. A short period and one company prove little, "
               "and past results do not predict future ones.")
