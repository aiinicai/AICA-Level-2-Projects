#!/usr/bin/env python3
"""
CAR Super Breakout Scanner - MCP server (connects Claude to the app's data)
===========================================================================

Gives Claude READ-ONLY access to your scanner: market overview, scan table, Educational Signals,
stock details, news, corporate events and the Target Tracker. It reads the same database as the app
(your OneDrive "CAR Scanner Data" folder). It never changes data, and it never exposes users, payments
or passwords.

Keep this file in the same folder as car_scanner.py.

CONNECT IT
----------
Claude Desktop - add this to claude_desktop_config.json (Settings > Developer > Edit Config):
    python car_scanner_mcp.py --print-config      # prints the exact snippet for your PC

Claude Code:
    claude mcp add car-scanner -- python "<full path>\\car_scanner_mcp.py"

Then ask Claude things like: "What are today's short-term signals?", "Show RELIANCE details",
"Which breakouts are in the IT sector?", "How is the Target Tracker doing?".

Educational screener signals only. Not investment advice.
"""
from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

NOTE = ("Educational screener signals only - not investment advice. CA Ajay Aggarwal is not a SEBI-registered "
        "Research Analyst. Markets carry risk; past performance does not guarantee future returns.")


def _print_config() -> None:
    cfg = {"mcpServers": {"car-scanner": {"command": sys.executable, "args": [str(Path(__file__).resolve())]}}}
    print("Add this inside claude_desktop_config.json (merge it with any existing \"mcpServers\"):\n")
    print(json.dumps(cfg, indent=2))
    print("\nThen fully quit and restart Claude Desktop.")
    print('Claude Code instead:  claude mcp add car-scanner -- "%s" "%s"' % (sys.executable, Path(__file__).resolve()))


if "--print-config" in sys.argv:
    _print_config()
    sys.exit(0)


def _ensure(module: str, pip_name: str) -> None:
    if importlib.util.find_spec(module) is None:
        # stdout carries the MCP protocol, so pip's output goes to stderr
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", pip_name],
                              stdout=sys.stderr, stderr=sys.stderr)


_ensure("mcp", "mcp>=1.2")
_ensure("streamlit", "streamlit>=1.45.0")
for _mod, _pip in (("sqlalchemy", "SQLAlchemy>=2.0.30"), ("pandas", "pandas>=2.1"), ("yfinance", "yfinance>=0.2.54"),
                   ("feedparser", "feedparser>=6.0.11"), ("bs4", "beautifulsoup4>=4.12"), ("plotly", "plotly>=5.22"),
                   ("openpyxl", "openpyxl>=3.1.2"), ("qrcode", "qrcode[pil]>=7.4"), ("bcrypt", "bcrypt>=4.1"),
                   ("dotenv", "python-dotenv>=1.0"), ("vaderSentiment", "vaderSentiment>=3.3.2")):
    _ensure(_mod, _pip)

import pandas as pd  # noqa: E402
from sqlalchemy import select  # noqa: E402

try:  # mcp 2.x renamed FastMCP to MCPServer; support both
    from mcp.server.mcpserver import MCPServer as FastMCP  # noqa: E402
except ImportError:
    from mcp.server.fastmcp import FastMCP  # noqa: E402

import car_scanner as app  # noqa: E402  (the scanner itself; importing it does not start the web app)

mcp = FastMCP("car-scanner")
app.init_db()


# ------------------------------------------------------------------ helpers
def _clean(v):
    if v is None:
        return None
    if isinstance(v, (datetime, date, pd.Timestamp)):
        return None if pd.isna(v) else str(v)[:19 if isinstance(v, (datetime, pd.Timestamp)) else 10]
    if isinstance(v, float):
        return round(v, 4) if math.isfinite(v) else None
    if hasattr(v, "item"):
        try:
            return _clean(v.item())
        except Exception:
            return str(v)
    return v


def _rows(df: pd.DataFrame, cols: list[str] | None = None, limit: int | None = None) -> list[dict]:
    if df is None or df.empty:
        return []
    if cols:
        df = df[[c for c in cols if c in df.columns]]
    if limit:
        df = df.head(limit)
    return [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def _out(**data) -> str:
    data["note"] = NOTE
    return json.dumps(data, ensure_ascii=False, indent=1, default=str)


def _snapshot() -> pd.DataFrame:
    df = app.read_df(select(app.Snapshot))
    if df.empty:
        return df
    f = app.fundamentals_df()
    if not f.empty:
        keep = ["symbol", "market_cap", "pe", "pb", "eps", "roe", "de", "revenue_growth", "earnings_growth",
                "dividend_yield", "book_value", "industry"]
        df = df.merge(f[keep], on="symbol", how="left")
        df["mcap_cr"] = pd.to_numeric(df["market_cap"], errors="coerce") / 1e7
    return df


SNAP_COLS = ["symbol", "name", "sector", "as_of", "close", "change_pct", "sma30", "sma50", "sma200", "pct_from_sma200",
             "rsi14", "vol_ratio", "car_rising_days", "breakout", "total_score"]
SIGNAL_COLS = ["signal_date", "symbol", "name", "sector", "signal_type", "entry", "sl", "sl_method", "risk_pct", "target1",
               "target2", "score", "status", "current_change_pct", "reason", "ai_summary"]


def _deep(v):
    if isinstance(v, dict):
        return {k: _deep(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_deep(x) for x in v]
    return _clean(v)


# ------------------------------------------------------------------ tools
@mcp.tool()
def app_status() -> str:
    """Status of the scanner: market phase, last engine run, data date and the data folder in use."""
    run = app.last_finished()
    snap = app.read_df(select(app.Snapshot.symbol, app.Snapshot.as_of, app.Snapshot.breakout))
    return _out(
        market_phase=app.market_phase(), today=str(app.today_ist()), stocks_scanned=int(len(snap)),
        breakouts=int(snap["breakout"].sum()) if not snap.empty else 0,
        data_as_of=_clean(snap["as_of"].max()) if not snap.empty else None,
        last_run=None if run is None else {"id": run.id, "job": run.job, "status": run.status,
                                           "finished": _clean(run.finished_at), "summary": (run.message or "")[:300]},
        engine_running=app.get_running() is not None, data_folder=str(app.DATA_DIR))


@mcp.tool()
def market_overview() -> str:
    """Breadth of the scanned universe: breakouts, % above SMA 50/200, top sectors, and the index levels."""
    snap = _snapshot()
    if snap.empty:
        return _out(message="No scan data yet. Run the engine in the app (Admin > Jobs & logs).")
    uni = snap[snap["bucket"] == "universe"]
    n = max(len(uni), 1)
    brk = uni[uni["breakout"]]
    sectors = brk["sector"].replace("", "Other").value_counts().head(8).to_dict()
    idx = []
    for sym, name in app.INDEX_SYMBOLS.items():
        px = app.load_prices(sym)
        if len(px) >= 2:
            last, prev = float(px["close"].iloc[-1]), float(px["close"].iloc[-2])
            idx.append({"index": name, "close": round(last, 2), "change_pct": round((last / prev - 1) * 100, 2),
                        "date": str(px.index[-1].date())})
    return _out(stocks=int(len(uni)), positive_breakouts=int(len(brk)),
                pct_above_sma50=round(float(uni["above50"].sum()) / n * 100, 1),
                pct_above_sma200=round(float(uni["above200"].sum()) / n * 100, 1), breakouts_by_sector=sectors,
                indices=idx, market_phase=app.market_phase())


@mcp.tool()
def list_signals(signal_type: str = "", signal_date: str = "", limit: int = 20) -> str:
    """Educational Signals, ONE record per stock per day (its short-term / long-term / penny levels together), each with
    a plain-English educational note (why it qualified, fundamentals, news tone, main risk).

    signal_type: SHORT, LONG, PENNY or empty for all. signal_date: YYYY-MM-DD, or empty for the latest date.
    Also lists stocks that qualified again but were not repeated (already active / cooling off).
    """
    df = app.signals_df()
    if df.empty:
        return _out(signals=[], message="No signals yet.")
    if signal_type:
        df = df[df["signal_type"] == signal_type.upper()]
    d = signal_date.strip() or (str(df["signal_date"].max()) if not df.empty else "")
    df = df[df["signal_date"].astype(str) == d]
    snap = _snapshot()
    if not snap.empty:
        df = df.merge(snap[["symbol", "pe", "roe", "de", "mcap_cr"]], on="symbol", how="left")
    else:
        df = df.assign(pe=None, roe=None, de=None, mcap_cr=None)
    recs = app.combine_signals(df)[:max(1, min(int(limit), 100))]
    out = []
    for r in recs:
        pick = lambda row: None if not row else {k: row.get(k) for k in (
            "entry", "sl", "sl_method", "risk_pct", "target1", "target2", "status", "current_change_pct", "reason")}
        out.append({"symbol": r["symbol"], "name": r["name"], "sector": r["sector"], "signal_date": r["signal_date"],
                    "buy_price": r["entry"], "score": r["score"], "views": r["types"], "short_term": pick(r["short"]),
                    "long_term": pick(r["long"]), "penny": pick(r["penny"]), "educational_note": r["ai_summary"] or None})
    sup = app.suppressed_df(pd.Timestamp(d).date()) if d else pd.DataFrame()
    return _out(signal_date=d, stocks=len(out), signals=_deep(out), not_repeated=_rows(sup, ["symbol", "signal_type", "reason", "active_since", "until"]))


@mcp.tool()
def scan_stocks(query: str = "", sector: str = "", breakouts_only: bool = False, within_pct_of_sma200: float = 0,
                limit: int = 25) -> str:
    """Search the scan table (closest to SMA 200 first). query matches symbol or company name.

    within_pct_of_sma200: e.g. 10 keeps stocks within 10% of their 200-day average; 0 = no filter.
    """
    df = _snapshot()
    if df.empty:
        return _out(stocks=[], message="No scan data yet.")
    df = df[df["bucket"] == "universe"]
    if query:
        df = df[df["symbol"].str.contains(query, case=False, regex=False)
                | df["name"].fillna("").str.contains(query, case=False, regex=False)]
    if sector:
        df = df[df["sector"].fillna("").str.contains(sector, case=False, regex=False)]
    if breakouts_only:
        df = df[df["breakout"]]
    if within_pct_of_sma200 and within_pct_of_sma200 > 0:
        df = df[pd.to_numeric(df["pct_from_sma200"], errors="coerce").abs() <= float(within_pct_of_sma200)]
    df = df.assign(_d=pd.to_numeric(df["pct_from_sma200"], errors="coerce").abs()).sort_values("_d", na_position="last")
    return _out(matches=int(len(df)), stocks=_rows(df, SNAP_COLS, max(1, min(int(limit), 100))))


@mcp.tool()
def stock_detail(symbol: str) -> str:
    """Everything about one stock: indicators, fundamentals, recent news with sentiment, corporate events, signals."""
    sym = app.clean_symbol(symbol)
    if not sym:
        return _out(error="Give an NSE symbol such as RELIANCE or TCS.")
    snap = _snapshot()
    row = snap[snap["symbol"] == sym] if not snap.empty else snap
    if row.empty:
        return _out(error=f"{sym} is not in the scan universe (or the engine has not run yet).")
    r = {k: _clean(v) for k, v in row.iloc[0].to_dict().items()}
    sigs = app.signals_df()
    mine = sigs[sigs["symbol"] == sym] if not sigs.empty else sigs
    return _out(
        symbol=sym, name=r.get("name"), sector=r.get("sector"),
        indicators={k: r.get(k) for k in ["as_of", "close", "change_pct", "sma30", "sma50", "sma200", "pct_from_sma200",
                                          "high_52w", "low_52w", "pct_from_high", "rsi14", "vol_ratio", "car",
                                          "car_rising_days", "car_positive", "breakout"]},
        scores={k: r.get(k) for k in ["tech_score", "fund_score", "news_score", "total_score"]},
        fundamentals={k: r.get(k) for k in ["mcap_cr", "pe", "pb", "eps", "roe", "de", "revenue_growth",
                                            "earnings_growth", "dividend_yield", "book_value", "industry"]},
        data_warning=("Suspected price-data glitch (unadjusted split / demerger): indicators are unreliable and new signals "
                      "are withheld." if (r.get("max_move_pct") or 0) > float(app.cfg_get("glitch_move_pct", 35)) else None),
        news=_rows(app.news_for_symbol(sym, 8), ["published_at", "source", "headline", "score", "summary", "link"]),
        events=_rows(app.events_for_symbol(sym, 8), ["event_date", "event_type", "title", "source"]),
        signals=_rows(mine, SIGNAL_COLS, 10))


@mcp.tool()
def tracker_summary(signal_type: str = "") -> str:
    """Target Tracker results: total signals, win rate, average return, best and worst (losers included)."""
    df = app.tracker_df()
    if signal_type and not df.empty:
        df = df[df["signal_type"] == signal_type.upper()]
    s = app.summary_stats(df)
    best = _rows(df.loc[[s["best"]]], SIGNAL_COLS + ["realized_pct"]) if s["best"] is not None else None
    worst = _rows(df.loc[[s["worst"]]], SIGNAL_COLS + ["realized_pct"]) if s["worst"] is not None else None
    need = int(app.cfg_get("min_closed_for_win_rate", 30))
    wr_ok = s["closed"] >= need
    return _out(total=s["total"], open=s["open"], target_achieved=s["wins"], sl_hit=s["losses"], expired=s["expired"],
                closed_for_win_rate=s["closed"],
                win_rate_pct=_clean(s["win_rate"]) if wr_ok else None,
                win_rate_note=None if wr_ok else f"Building track record: only {s['closed']} of {need} signals have closed, "
                                                 "so no win-rate % is given (too few to be meaningful).",
                average_return_pct=_clean(s["avg_return"]), best=best, worst=worst)


@mcp.tool()
def backtest_summary(run_id: int = 0) -> str:
    """Results of the historical backtest (a SIMULATION of the same rules on past data, not live results): signals,
    win rate, average return after costs, portfolio return, max drawdown per strategy, versus the Nifty 50.
    run_id 0 = the latest run. LONG and PENNY are technical-only (fundamentals / news cannot be replayed)."""
    bt = app.get_backtest(run_id or None)
    if not bt:
        return _out(message="No backtest has been run yet (Admin > Jobs & logs > Backtest).")
    sm = bt["summary"]
    strategies = {k: {kk: v.get(kk) for kk in ("label", "signals", "closed", "open_at_end", "target", "sl", "expired",
                                               "win_rate_target_pct", "profitable_pct", "avg_net_pct", "median_net_pct",
                                               "avg_holding_days", "total_return_pct", "cagr_pct", "max_drawdown_pct",
                                               "best", "worst")} for k, v in sm.get("strategies", {}).items()}
    return _out(run_id=bt["id"], period=f"{bt['start_date']} to {bt['end_date']}", years=bt["years"], stocks_tested=bt["n_symbols"],
                cost_pct_per_trade=bt["params"].get("bt_cost_pct"), nifty50=_deep({k: v for k, v in (sm.get("nifty") or {}).items() if k != "curve"}),
                strategies=_deep(strategies), limitations=sm.get("notes", []))


@mcp.tool()
def data_health() -> str:
    """Freshness and reliability of the data: data date and lag in trading days, last run counts, failed / skipped symbols
    with reasons, and stocks with suspected price-data glitches (unadjusted splits / demergers)."""
    h = app.data_health()
    run = h["run"]
    return _out(data_as_of=_clean(h["fresh"]["as_of"]), lag_trading_days=h["fresh"]["lag"], stale=h["fresh"]["stale"],
                last_run=None if run is None else {"id": run.id, "status": run.status, "finished": _clean(run.finished_at)},
                prices_ok=h["counts"].get("prices_ok"), failed_prices=_deep(h["failed_prices"][:30]), skipped=_deep(h["skipped"][:30]),
                other_failures=_deep(h["failed_other"][:20]),
                suspected_glitches=_rows(h["glitch"], ["symbol", "max_move_pct", "glitch_date"]))


@mcp.tool()
def tracker_signals(status: str = "", signal_type: str = "", limit: int = 25) -> str:
    """Past Educational Signals with returns. status: Open, Target Achieved, SL Hit, Expired (or empty for all)."""
    df = app.tracker_df()
    if df.empty:
        return _out(signals=[])
    if status:
        df = df[df["status"].str.lower() == status.strip().lower()]
    if signal_type:
        df = df[df["signal_type"] == signal_type.upper()]
    cols = SIGNAL_COLS + ["current_price", "ret_5", "ret_10", "ret_20", "ret_30", "max_gain_pct", "target_hit",
                          "target_hit_days", "days_tracked"]
    return _out(count=int(len(df)), signals=_rows(df, cols, max(1, min(int(limit), 100))))


@mcp.tool()
def latest_news(symbol: str = "", limit: int = 15) -> str:
    """Latest stock news with sentiment scores (-5 very negative .. +5 very positive). Optional symbol filter."""
    limit = max(1, min(int(limit), 50))
    sym = app.clean_symbol(symbol) if symbol else ""
    df = (app.news_for_symbol(sym, limit) if sym else app.latest_news_df(limit, only_matched=True))
    return _out(news=_rows(df, ["published_at", "source", "symbols", "headline", "score", "summary", "link"]))


@mcp.tool()
def upcoming_events(days: int = 14) -> str:
    """Upcoming corporate events (results, dividends, bonus, split, AGM, ...) for tracked stocks."""
    return _out(events=_rows(app.upcoming_events(max(1, min(int(days), 90)))))


@mcp.tool()
def explain_method() -> str:
    """How the scanner works: CAR line, Positive Breakout, signal rules, score weights (current settings)."""
    c = app.cfg_all()
    return _out(
        car=("CAR = running average of closing prices starting from the stock's 1-year high. It is Positive when it "
             f"rose on each of the last {c['car_rising_days']} trading days."),
        positive_breakout=f"Close above SMA {c['sma_short']}, {c['sma_mid']} and {c['sma_long']} AND CAR Positive.",
        short_term=(f"Buy = close. SL = higher of SMA {c['sma_mid']} and {c['st_sl_pct']}% below close. "
                    f"Target = Buy + {c['st_rr']} x risk."),
        long_term=(f"Above SMA {c['sma_long']}, ROE > {c['lt_roe_min']}%, D/E < {c['lt_de_max']}, revenue growth > "
                   f"{c['lt_rev_growth_min']}%, P/E below sector median. T1 +{c['lt_t1_pct']}%, T2 +{c['lt_t2_pct']}%."),
        penny=(f"Price < Rs {c['penny_price_max']} or market cap < Rs {c['penny_mcap_max_cr']} cr, news score >= "
               f"+{c['penny_news_min']} AND volume > {c['penny_vol_mult']}x the 20-day average."),
        score_weights={"technical": c["weight_tech"], "fundamental": c["weight_fund"], "news": c["weight_news"]},
        tracker=("Signals are tracked at 5/10/20/30/60/90/180 trading days. Status: Open, Target Achieved, SL Hit, "
                 "Expired. If target and SL are hit the same day, SL is assumed first."))


if __name__ == "__main__":
    mcp.run()  # stdio transport
