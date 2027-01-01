"""NSE market analysis dashboard. Run with: python -m streamlit run app.py"""
from datetime import date
from types import SimpleNamespace

import pandas as pd
import requests
import streamlit as st

import analysis as an
import data_folder
import nse_data as nse
import ui
import update_data
import views

st.set_page_config(page_title="NSE Market Analysis", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
st.html(ui.CSS)
bar = st.empty()

PAGES = {"All indices": views.all_indices, "Sector rotation": views.rotation, "Breadth and strength": views.breadth,
         "Companies": views.companies, "Technical chart": views.chart, "Fundamentals": views.fundamentals,
         "Scorecard": views.scorecard, "Backtest": views.backtest}
ICONS = {"All indices": "grid_view", "Sector rotation": "donut_large", "Breadth and strength": "bar_chart", "Companies": "apartment",
         "Technical chart": "candlestick_chart", "Fundamentals": "account_balance", "Scorecard": "checklist", "Backtest": "history"}


def version() -> tuple:
    """Changes with the data folder and whenever files are added, so stored results refresh."""
    return (str(nse.DATA), *(len(list(f.glob("*.*"))) for f in (nse.EOD, nse.IDX, nse.ACT, nse.MEM, nse.PE)))


# Shared, read-only tables: kept once in memory instead of copied on every click.
@st.cache_resource(show_spinner="Loading price history", max_entries=2)
def prices(day: date, v: tuple):
    wide = nse.price_history(day)
    return wide, nse.unexplained_gaps(wide)


@st.cache_resource(show_spinner="Loading index history", max_entries=2)
def index_prices(day: date, v: tuple):
    hist = nse.index_history(day)
    return hist, an.index_snapshot(hist) if len(hist) else pd.DataFrame()


@st.cache_data(show_spinner="Preparing the file", max_entries=6)
def data_file(what: str, index: str | None, start: date, end: date, v: tuple) -> tuple[bytes, int, int]:
    """The chosen dates as a CSV file, with the number of rows and sessions."""
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    inside = [d for d in nse.stored_days(nse.IDX) if start <= d <= end]
    if not inside:
        return b"", 0, 0
    # Adjust for splits up to the end of the continuous stretch these days belong to, as the pages do.
    last = inside[-1]
    for d in nse.stored_days(nse.IDX):
        if d > last and inside[-1] in nse.unbroken_days(d):
            last = d
    if what == "indices":
        hist = nse.index_history(last, inside)
        t = hist[hist["date"].between(a, b)].drop_duplicates(["date", "name"]).sort_values(["date", "name"])
        t = t[["date", "name", "open", "high", "low", "close", "change", "pct", "volume", "turnover", "pe", "pb", "dy"]]
        t.columns = ["Date", "Index", "Open", "High", "Low", "Close", "Change", "Change %", "Volume", "Turnover (Rs crore)",
                     "P/E", "P/B", "Dividend yield %"]
    else:
        every = [d for d in nse.stored_days(nse.IDX) if start <= d <= last]
        wide = {k: f.loc[a:b] for k, f in nse.price_history(last, every).items()}
        people = nse.members(index).set_index("symbol") if index else None
        if index:
            wide = {k: f[[s for s in people.index if s in f.columns]] for k, f in wide.items()}
        cols = ["open", "high", "low", "close", "prev", "volume", "deliv", "deliv_pct"]
        t = pd.concat({k: wide[k].stack() for k in cols}, axis=1).rename_axis(["Date", "Symbol"]).reset_index()
        t = t.dropna(subset=["close"]).sort_values(["Date", "Symbol"])
        t.insert(7, "pct", (t["close"] / t["prev"] - 1) * 100)
        t.columns = ["Date", "Symbol", "Open", "High", "Low", "Close", "Previous close", "Change %", "Volume", "Delivery", "Delivery %"]
        if index:
            t.insert(2, "Company", t["Symbol"].map(people["company"]))
            t.insert(3, "Industry", t["Symbol"].map(people["industry"]))
    sessions = t["Date"].nunique()
    t["Date"] = t["Date"].dt.strftime("%Y-%m-%d")
    return t.round(4).to_csv(index=False).encode("utf-8-sig"), len(t), sessions


def download_panel(index: str | None) -> None:
    with st.container(key="download"):  # ui.py styles this panel by its key
        download_controls(index)
        if st.button("Change data folder", icon=":material/folder_open:", width="stretch", help=f"Now: {nse.DATA}"):
            st.session_state["choose_folder"] = True
            st.rerun()


def download_controls(index: str | None) -> None:
    run = nse.unbroken_days(days[-1])
    low, high = nse.OLDEST, max(run[-1], nse.today_ist())
    note = st.session_state.pop("fetched", None)
    if note:
        st.info(note)
    a, b = st.columns(2)
    limits = dict(min_value=low, max_value=high, format="DD/MM/YYYY")
    picked = (a.date_input("From", value=run[0], key=f"from_{run[0]}_{high}", **limits),
              b.date_input("To", value=run[-1], key=f"to_{run[-1]}_{high}", **limits))
    if picked[0] > picked[1]:
        st.caption("The From date is after the To date. Change one of them.")
        return
    missing, joined = update_data.missing_days(*picked)
    if missing and (missing[-1] - missing[0]).days >= nse.HISTORY_DAYS:
        st.write(f"{len(missing)} weekdays are not stored yet. Choose 31 days or fewer to get them from NSE.")
    elif missing:
        st.write(f"{len(missing)} weekday{'s' if len(missing) > 1 else ''} not stored yet. This takes about "
                 f"{max(5, len(missing) * 5)} seconds.")
        if not joined:
            st.caption("There is a gap between these dates and your latest data, so the pages treat them separately. "
                       "To view them, set the trading date to one of these days.")
        if st.button("Get missing days from NSE", width="stretch"):
            bar_ = st.progress(0.0, "Starting")
            try:
                got = update_data.get_days(missing, lambda i, d: bar_.progress(i / len(missing), f"Getting {d:%d %b %Y}"))
                text = f"Added {len(got)} session{'s' if len(got) != 1 else ''}." if got else "NSE has no new report for these dates."
                if nse.today_ist() in missing and nse.today_ist() not in got:
                    text += " Today's report normally comes out in the evening."
            except nse.Paused as e:
                text = f"NSE downloads are paused until {e}. Days already fetched are saved."
            except requests.RequestException:
                text = "NSE's server did not respond. Days already fetched are saved. Try again in a few minutes."
            st.session_state["fetched"] = text
            st.rerun()
    kinds = {"All indices": ("indices", None), "All NSE companies": ("companies", None)}
    if index:
        kinds = {f"Companies in {index}": ("companies", index), **kinds}
    what, of = kinds[st.selectbox("Data to save", list(kinds))]
    content, rows, sessions = data_file(what, of, *picked, version())
    if not rows:
        st.caption("Nothing is stored between these dates.")
        return
    st.caption(f"{sessions} session{'s' if sessions > 1 else ''}, {nse.indian(rows)} rows. Opens in Excel.")
    name = nse._slug(of or ("all_indices" if what == "indices" else "all_companies"))
    st.download_button("Save to this computer", content, f"{name}_{picked[0]:%Y%m%d}_{picked[1]:%Y%m%d}.csv", "text/csv",
                       type="primary", width="stretch")


days = nse.stored_days()
if not days or st.session_state.get("choose_folder"):
    bar.html(ui.top_bar(days[-1] if days else nse.today_ist(), pd.DataFrame()))
    data_folder.page(can_cancel=bool(days))
    st.stop()

# A backtest over a few weeks would mean nothing, so the page appears only with enough history.
if len(nse.unbroken_days(days[-1])) < 60:
    PAGES.pop("Backtest")

with st.sidebar:
    page = st.radio("Pages", list(PAGES), index=3, label_visibility="collapsed", key="page",
                    format_func=lambda p: f":material/{ICONS[p]}: {p}")
    # The keys let ui.py turn each group into an icon while the sidebar is hidden.
    day = st.container(key="side_date").date_input("Trading date", value=days[-1], min_value=min(nse.first_day(), days[0]),
                        max_value=max(nse.today_ist(), days[-1]), format="DD/MM/YYYY")
    index_slot = st.container(key="side_index")
    trend_slot = st.container(key="side_trend")
    save_slot = st.container(key="side_save")

bar.html(ui.top_bar(day, pd.DataFrame()))
closed = nse.holidays()
if closed:
    st.html(ui.holiday_marks(closed))
if day in closed:
    with save_slot.popover("Download data", icon=":material/download:", width="stretch"):
        download_panel(None)
    st.warning(f"{day:%A, %d %B %Y} was a trading holiday. NSE has no report for it. Choose another date.")
    st.stop()
if day not in days and day < nse.first_day():
    with save_slot.popover("Download data", icon=":material/download:", width="stretch"):
        download_panel(None)
    st.warning(f"{day:%A, %d %B %Y} is not stored. If it was a trading day, get it with Download data in the sidebar.")
    st.stop()
if day not in days:
    try:
        with st.spinner(f"Getting {day:%d %b %Y} from NSE"):
            nse.load_eod(day)
            nse.load_index_day(day)
    except nse.NoReport:
        st.warning("NSE has not published today's report yet. It normally comes out in the evening."
                   if day == nse.today_ist() else
                   f"NSE has no report for {day:%A, %d %B %Y}. It was probably a weekend or market holiday.")
        st.stop()
    except nse.Paused as e:
        st.warning(f"{day:%d %B %Y} is not stored on this computer, and NSE downloads are paused until {e}. "
                   f"The latest stored date is {days[-1]:%d %B %Y}.")
        st.stop()
    except requests.RequestException:
        st.error("NSE's server did not respond. Try again in a few minutes.")
        st.stop()

v = version()
wide, gaps = prices(day, v)
idx, today = index_prices(day, v)
bar.html(ui.top_bar(day, today))
have = len(wide["close"])
lists = [n for n in (today.index if len(today) else ["Nifty 50"]) if nse.has_members(n)]
if not lists:
    st.warning("The company lists are missing from the data folder.")
    if st.button("Get company lists from NSE"):
        try:
            with st.spinner("Getting company lists"):
                update_data.get_lists(confirmed=True)
        except nse.Paused as e:
            st.warning(f"NSE downloads are paused until {e}.")
        except requests.RequestException:
            st.error("NSE's server did not respond. Try again in a few minutes.")
        else:
            st.rerun()
    st.stop()
with index_slot:
    index = st.selectbox("Index", lists, index=lists.index("Nifty 50") if "Nifty 50" in lists else 0,
                         help="Indices whose company list is available. The others are on the All indices page.")
with trend_slot:
    trend_on = st.toggle("Include trend analysis", value=True)
    ready = [t for t, need in ui.TREND.items() if have >= need]
    chosen = [t for t in ready if st.checkbox(t, value=True, key=f"trend_{t}")] if trend_on else []
with save_slot.popover("Download data", icon=":material/download:", width="stretch"):
    download_panel(index)
if have < 18:
    st.info(f"{have} continuous session{'s' if have != 1 else ''} of history up to this date. RSI and support and resistance "
            f"need 15 and Stochastic 18, so some figures show n/a. {views.NEED}")

PAGES[page](SimpleNamespace(day=day, v=v, wide=wide, gaps=gaps, idx=idx, today=today, index=index,
                            people=nse.members(index), chosen=chosen))

st.divider()
st.caption("For education only. This dashboard shows analysis, not investment advice or recommendations. Source: NSE daily "
           "public files. Company lists are today's members, not the members on past dates. Prices are adjusted for splits "
           "and bonuses, not for dividends, rights issues or demergers. Based on a short price history, so RSI and similar "
           "readings can differ slightly from other charting sites.")
