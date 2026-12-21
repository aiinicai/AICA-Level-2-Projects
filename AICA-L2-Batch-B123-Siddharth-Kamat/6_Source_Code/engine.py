"""
engine.py - every number in the dashboard, the deck and the email is calculated here.

This file never touches the screen, the network or an AI service. It takes a table
of ERP lines plus a settings dictionary and returns numbers, so the calculations
can be tested on their own and every output (dashboard, workbook, deck, email)
shows the same figures.

Vocabulary
  OI   Order Intake - value of orders customers placed with us
  TNS  Billing      - total net sales invoiced
  YTD  Year to date - the first month of the financial year (April, or January for a calendar year) to the last closed month
  PY   Prior year, same months, so comparisons are like for like
"""
from __future__ import annotations

import io
import json
import re

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# Columns. REQUIRED ones must be found (by name or by mapping). OPTIONAL ones
# are used when present.
# --------------------------------------------------------------------------
REQUIRED = ["Posting Date", "Segment", "Category", "Customer Code", "Customer Name",
            "Region", "Sales Person", "Order Intake", "TNS"]
OPTIONAL = ["Group", "Channel", "Country"]

ALIASES = {
    "Posting Date": ["posting date", "date", "document date", "invoice date", "order date", "doc date", "booking date", "transaction date"],
    "Segment": ["segment", "business unit", "bu", "division", "business segment", "product segment", "vertical"],
    "Category": ["category", "product line", "product category", "product group", "line", "family", "product family"],
    "Customer Code": ["customer code", "customer id", "customer no", "customer number", "cust code", "sold to", "sold to code", "party code", "account code", "customer"],
    "Customer Name": ["customer name", "name of customer", "cust name", "sold to name", "party name", "account name", "customer description"],
    "Region": ["region", "zone", "sales region", "area", "territory"],
    "Sales Person": ["sales person", "salesperson", "sales rep", "sales executive", "account manager", "sales owner", "owner", "salesman", "sales employee"],
    "Order Intake": ["order intake", "oi", "orders", "order value", "order booking", "orders booked", "order intake inr", "booking value", "order amount"],
    "TNS": ["tns", "billing", "net sales", "invoiced", "invoice value", "billed", "billing inr", "net revenue", "invoice amount", "sales value", "revenue"],
    "Group": ["group", "customer group", "parent", "parent group", "account group", "key account group"],
    "Channel": ["channel", "sales channel", "distribution channel", "customer type", "customer channel"],
    "Country": ["country", "ship to country", "country name"],
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def suggest_mapping(columns) -> dict:
    """Guess which ERP column is which. Returns {canonical: erp_column or None}."""
    cols = list(columns)
    normed = {c: _norm(c) for c in cols}
    used, out = set(), {}
    for canon in REQUIRED + OPTIONAL:
        found = None
        for alias in [_norm(canon)] + ALIASES.get(canon, []):          # exact matches first
            for c in cols:
                if c not in used and normed[c] == alias:
                    found = c
                    break
            if found:
                break
        if not found:                                                  # then "contains"
            for alias in ALIASES.get(canon, []):
                if len(alias) < 4:
                    continue
                for c in cols:
                    if c not in used and alias in normed[c]:
                        found = c
                        break
                if found:
                    break
        out[canon] = found
        if found:
            used.add(found)
    return out


# ------------------------------------------------------------------ loading
def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_raw(source, filename: str) -> pd.DataFrame:
    """Read an ERP extract (.xlsx/.xlsm/.xls/.csv) from a path or bytes. Returns raw text-ish data."""
    name = filename.lower()
    buf = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        sheets = pd.read_excel(buf, sheet_name=None)
        if not sheets:
            raise ValueError("The workbook has no sheets.")
        df = max(sheets.values(), key=lambda s: len(s))             # use the sheet with most rows
    elif name.endswith((".csv", ".txt")):
        raw = buf.read() if hasattr(buf, "read") else open(buf, "rb").read()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(raw), encoding=enc, sep=None, engine="python")
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("Could not read the file as text.")
    else:
        raise ValueError("Please upload an .xlsx or .csv file.")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all")
    if df.empty:
        raise ValueError("The file has no data rows.")
    return df


def _to_number(series: pd.Series) -> tuple[pd.Series, int, int]:
    """Parse ERP amounts: '1,25,000.50', '(1,200)', '-500', 'INR 2,000'. Returns (numbers, count_unreadable)."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float).fillna(0.0), 0, 0
    s = series.fillna("").astype(str).str.strip()
    n_text = int((~s.isin(["", "nan", "None", "NaN", "-"]) & ~s.str.match(r"^-?\d+(\.\d+)?$")).sum())
    blank = s.isin(["", "nan", "None", "NaN", "-"])
    neg = s.str.startswith("(") & s.str.endswith(")")
    cleaned = s.str.replace(r"[^0-9.\-]", "", regex=True)
    num = pd.to_numeric(cleaned, errors="coerce")
    num = np.where(neg, -num.abs(), num)
    num = pd.Series(num, index=series.index)
    bad = int((num.isna() & ~blank).sum())
    return num.fillna(0.0), bad, n_text


def _to_date(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    s = series.fillna("").astype(str).str.strip()
    iso = pd.to_datetime(s, errors="coerce", format="%Y-%m-%d")
    if iso.notna().mean() > 0.9:
        return iso
    # day-first if any first component exceeds 12 (e.g. 25/03/2026)
    first = pd.to_numeric(s.str.extract(r"^(\d{1,2})[/\-.]")[0], errors="coerce")
    dayfirst = bool((first > 12).any())
    return pd.to_datetime(s, errors="coerce", dayfirst=dayfirst)


def prepare(raw: pd.DataFrame, mapping: dict, divide_by: float = 1.0, fy_start_month: int = 1) -> tuple[pd.DataFrame, list[str]]:
    """Apply the column mapping and clean types. Returns (clean_df, notes). Never drops rows."""
    notes = []
    missing = [c for c in REQUIRED if not mapping.get(c) or mapping[c] not in raw.columns]
    if missing:
        raise ValueError("Please map these columns: " + ", ".join(missing))
    df = pd.DataFrame(index=raw.index)
    for canon in REQUIRED + OPTIONAL:
        src = mapping.get(canon)
        if src and src in raw.columns:
            df[canon] = raw[src]
    df["Posting Date"] = _to_date(df["Posting Date"])
    for col in ("Order Intake", "TNS"):
        df[col], bad, n_text = _to_number(df[col])
        if bad:
            notes.append(f"{bad:,} amounts in '{col}' could not be read as numbers and were treated as 0.")
        if n_text - bad > 0:
            notes.append(f"{n_text - bad:,} amounts in '{col}' were stored as text (for example with commas) and were converted to numbers.")
        df[col] = df[col] / float(divide_by or 1)
    for col in ("Segment", "Category", "Customer Code", "Customer Name", "Region", "Sales Person", "Group", "Channel", "Country"):
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip().replace({"nan": "", "None": "", "NaN": ""})
    if "Group" not in df.columns:
        df["Group"] = df["Customer Name"]
        notes.append("No customer group column found - each customer is treated as its own group.")
    else:
        df.loc[df["Group"] == "", "Group"] = df["Customer Name"]
    st = fy_start({"fy_start_month": fy_start_month})
    cal_m, cal_y = df["Posting Date"].dt.month, df["Posting Date"].dt.year
    # "Year" is the financial year (named by the year it starts in) and "Month" counts from its first month
    df["Year"] = cal_y - (cal_m < st).astype("float") if st > 1 else cal_y
    df["Month"] = (cal_m - st) % 12 + 1
    return df, notes


# -------------------------------------------------------------- resolve cfg
def detect_period(df: pd.DataFrame) -> tuple[int, int]:
    valid = df.dropna(subset=["Year"])
    cy = int(valid["Year"].max())
    lcm = int(valid[valid["Year"] == cy]["Month"].max())
    return cy, lcm


def resolve_config(df: pd.DataFrame, cfg_in: dict, overrides: dict | None = None):
    """Fill every gap in the settings and say, in plain words, what was assumed."""
    cfg = json.loads(json.dumps(cfg_in or {}))
    cfg.update({k: v for k, v in (overrides or {}).items() if v not in (None, "")})
    assumptions = []
    cfg.setdefault("fy_start_month", 1)
    auto_cy, auto_lcm = detect_period(df)
    if not cfg.get("current_year"):
        cfg["current_year"] = auto_cy
        assumptions.append(f"Current year taken from the data: {fy_label({**cfg, 'current_year': auto_cy})}.")
    if not cfg.get("last_closed_month"):
        cfg["last_closed_month"] = auto_lcm
        assumptions.append(f"Last closed month taken as the latest month with data: {month_names(cfg)[auto_lcm-1]}. Change it if that month is still being posted.")
    cfg["current_year"] = int(cfg["current_year"])
    cfg["last_closed_month"] = int(cfg["last_closed_month"])
    cfg.setdefault("company_name", "Your company")
    cfg.setdefault("report_title", "Sales Performance Review")
    cfg.setdefault("display_unit", "INR Mn")
    cfg.setdefault("divide_amounts_by", 1)
    cfg.setdefault("forecast_method", "seasonality")
    cfg.setdefault("growth_if_no_target", 0.10)
    cfg.setdefault("open_order_book", 0.0)
    cfg.setdefault("open_quotations", 0.0)
    cfg.setdefault("at_risk_min_prior_year_orders", 0.0)
    cfg.setdefault("at_risk_drop_threshold", 0.5)
    cfg.setdefault("key_client_match_by", "Group")

    cy, py, g = cfg["current_year"], cfg["current_year"] - 1, float(cfg["growth_if_no_target"])
    pyd = df[df["Year"] == py]

    # drop targets for segments/categories/people that are not in this file (e.g. a settings file from another company)
    present = {(s, c) for s, c in df[["Segment", "Category"]].drop_duplicates().itertuples(index=False)}
    dropped = 0
    for seg in list(cfg.get("targets_by_segment_category", {})):
        for cat in list(cfg["targets_by_segment_category"][seg]):
            if (seg, cat) not in present:
                del cfg["targets_by_segment_category"][seg][cat]
                dropped += 1
        if not cfg["targets_by_segment_category"][seg]:
            del cfg["targets_by_segment_category"][seg]
    people_in_file = set(df["Sales Person"]) - {""}
    for p in list(cfg.get("targets_by_sales_person", {})):
        if p not in people_in_file:
            del cfg["targets_by_sales_person"][p]
            dropped += 1
    if dropped:
        assumptions.append(f"{dropped} targets in the settings refer to segments, categories or people that are not in this file and were ignored.")

    # targets by segment x category: fill any combination that has no target
    t = cfg.setdefault("targets_by_segment_category", {})
    combos = df[df["Year"].isin([cy, py])][["Segment", "Category"]].drop_duplicates().itertuples(index=False)
    auto = 0
    for seg, cat in combos:
        if seg == "" or cat == "":
            continue
        have = t.get(seg, {}).get(cat)
        if not have or not (have.get("order_intake") or have.get("billing")):
            sel = pyd[(pyd.Segment == seg) & (pyd.Category == cat)]
            t.setdefault(seg, {})[cat] = {
                "order_intake": round(float(sel["Order Intake"].sum()) * (1 + g), 2),
                "billing": round(float(sel["TNS"].sum()) * (1 + g), 2),
                "auto": True}
            auto += 1
    if auto:
        assumptions.append(f"{auto} segment/category combinations had no target; each was set to last year's full-year figure plus {g:.0%}.")

    sp = cfg.setdefault("targets_by_sales_person", {})
    auto_sp = 0
    for person in sorted(set(df["Sales Person"]) - {""}):
        if not sp.get(person):
            base = float(pyd[pyd["Sales Person"] == person]["Order Intake"].sum())
            if base > 0:
                sp[person] = round(base * (1 + g), 2)
                auto_sp += 1
    if auto_sp:
        assumptions.append(f"{auto_sp} sales people had no target; each was set to their last-year orders plus {g:.0%}.")

    kcol = "Group" if cfg["key_client_match_by"] == "Group" else "Customer Name"
    if cfg.get("key_client_name") and not (df[kcol] == cfg["key_client_name"]).any():
        assumptions.append(f"Key client '{cfg['key_client_name']}' is not in this file, so the largest customer group is shown instead.")
        cfg["key_client_name"] = ""
        cfg.pop("key_client_short_name", None)
    if not cfg.get("key_client_name"):
        cur = df[(df.Year == cy) & (df.Month <= cfg["last_closed_month"])]
        top = cur.groupby(kcol)["Order Intake"].sum().sort_values(ascending=False)
        if len(top):
            cfg["key_client_name"] = top.index[0]
            cfg["key_client_short_name"] = top.index[0]
            if not any("Key client" in a for a in assumptions):
                assumptions.append(f"No key client chosen; the largest customer group this year ({top.index[0]}) is shown.")
    cfg.setdefault("key_client_short_name", cfg.get("key_client_name", ""))
    return cfg, assumptions


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
MON3 = [m[:3] for m in MONTHS]


def fy_start(cfg) -> int:
    """First month of the financial year: 4 means April to March. 1 means a calendar year."""
    try:
        v = int((cfg or {}).get("fy_start_month") or 1)
    except (TypeError, ValueError):
        v = 1
    return v if 1 <= v <= 12 else 1


def month_names(cfg) -> list:
    """Full month names in financial-year order, so index 0 is the first month of the year."""
    st = fy_start(cfg)
    return [MONTHS[(st - 1 + i) % 12] for i in range(12)]


def mon3(cfg) -> list:
    return [m[:3] for m in month_names(cfg)]


def fy_label(cfg) -> str:
    cy = int(cfg["current_year"])
    return str(cy) if fy_start(cfg) == 1 else f"FY {cy}-{str(cy + 1)[2:]}"


def period_text(cfg) -> str:
    """For example: April to December 2026 (FY 2026-27)."""
    st, lcm, cy = fy_start(cfg), int(cfg["last_closed_month"]), int(cfg["current_year"])
    names = month_names(cfg)
    last_cal = (st - 1 + lcm - 1) % 12 + 1
    last_year = cy if last_cal >= st else cy + 1
    first = names[0]
    if lcm == 1:
        txt = f"{first} {cy}"
    elif last_year == cy:
        txt = f"{first} to {names[lcm - 1]} {cy}"
    else:
        txt = f"{first} {cy} to {names[lcm - 1]} {last_year}"
    return txt if st == 1 else f"{txt} ({fy_label(cfg)})"


def last_month_text(cfg) -> str:
    """For example: December 2026."""
    st, lcm, cy = fy_start(cfg), int(cfg["last_closed_month"]), int(cfg["current_year"])
    cal = (st - 1 + lcm - 1) % 12 + 1
    return f"{MONTHS[cal - 1]} {cy if cal >= st else cy + 1}"


def remaining_text(cfg) -> str:
    """For example: January to March 2027. Empty when the year is complete."""
    st, lcm, cy = fy_start(cfg), int(cfg["last_closed_month"]), int(cfg["current_year"])
    if lcm >= 12:
        return ""
    names = month_names(cfg)
    a_cal = (st - 1 + lcm) % 12 + 1
    a_year = cy if a_cal >= st else cy + 1
    b_year = cy if (st - 1 + 11) % 12 + 1 >= st else cy + 1
    if lcm == 11:
        return f"{names[11]} {b_year}"
    return f"{names[lcm]} to {names[11]} {b_year}" if a_year == b_year else f"{names[lcm]} {a_year} to {names[11]} {b_year}"


# ------------------------------------------------------------------- checks
def run_checks(df: pd.DataFrame, cfg: dict, notes: list[str] | None = None) -> list[dict]:
    """Data quality checks. Everything is reported; nothing is silently corrected or removed."""
    cy, py, lcm = cfg["current_year"], cfg["current_year"] - 1, cfg["last_closed_month"]
    out = []

    def add(name, level, detail):
        out.append({"check": name, "level": level, "ok": level == "ok", "detail": detail})

    for n in (notes or []):
        add("File reading", "warn", n)

    bad = int(df["Posting Date"].isna().sum())
    add("Posting dates are readable", "ok" if bad == 0 else "fail",
        "all dates read correctly" if bad == 0 else f"{bad:,} rows have an unreadable date and are left out of every period figure")

    future = int(((df["Year"] == cy) & (df["Month"] > lcm)).sum())
    add("Nothing posted after the last closed month", "ok" if future == 0 else "warn",
        "nothing is dated after the close" if future == 0
        else f"{future:,} rows dated after {month_names(cfg)[lcm-1]} ({fy_label(cfg)}) are left out of year-to-date")

    n_py = int((df["Year"] == py).sum())
    add("Prior-year data is present", "ok" if n_py else "fail",
        f"{n_py:,} prior-year lines" if n_py else "no prior-year data: growth and the forecast cannot be worked out")

    # last month looks complete?
    cnt = df[df["Year"].notna()].groupby(["Year", "Month"]).size()
    try:
        last_n = int(cnt.get((cy, lcm), 0))
        prev = [int(cnt.get((cy, m), 0)) for m in range(max(1, lcm - 3), lcm)]
        if prev and last_n < 0.6 * (sum(prev) / len(prev)):
            add("Last closed month looks complete", "warn",
                f"{month_names(cfg)[lcm-1]} has {last_n:,} lines against about {sum(prev)//len(prev):,} a month before it; it may be part-posted, which would understate year-to-date")
        else:
            add("Last closed month looks complete", "ok", f"{month_names(cfg)[lcm-1]} has {last_n:,} lines, in line with earlier months")
    except Exception:
        pass

    targets = cfg.get("targets_by_segment_category", {})
    missing_t = sorted({(s, c) for s, c in df[["Segment", "Category"]].drop_duplicates().itertuples(index=False)
                        if s and c and not (targets.get(s, {}).get(c) and not targets[s][c].get("auto"))})
    import difflib
    known_seg = sorted({s for s, cats in targets.items() if any(not v.get("auto") for v in cats.values())})
    hints = []
    for s in sorted({s for s, _ in missing_t}):
        if known_seg and s not in known_seg:
            close = difflib.get_close_matches(s, known_seg, n=1, cutoff=0.75)
            if close:
                hints.append(f"'{s}' looks like a typo of '{close[0]}'")
    add("Every segment/category has a target", "ok" if not missing_t else "warn",
        "all combinations have a target in the settings" if not missing_t
        else f"{len(missing_t)} combinations use an automatic target (last year + growth): " + ", ".join(f"{s}/{c}" for s, c in missing_t[:6])
        + (" ..." if len(missing_t) > 6 else "") + ((". " + "; ".join(hints) + ".") if hints else ""))

    blank = {"Segment": int((df["Segment"] == "").sum()), "Category": int((df["Category"] == "").sum()),
             "Region": int((df["Region"] == "").sum())}
    bl = {k: v for k, v in blank.items() if v}
    add("Segment, category and region are filled in", "ok" if not bl else "warn",
        "no blanks" if not bl else "blank values: " + ", ".join(f"{k} {v:,} rows" for k, v in bl.items()))

    nsp = int((df["Sales Person"] == "").sum())
    add("Every row has a sales person", "ok" if nsp == 0 else "warn",
        "all rows have an owner" if nsp == 0 else f"{nsp:,} rows have no sales person; they count in totals but not on the Sales Team page")

    dup = int(df.duplicated().sum())
    add("No exact duplicate lines", "ok" if dup == 0 else "warn",
        "no duplicates" if dup == 0 else f"{dup:,} lines are exact copies of another line. They are counted, not removed, because a repeat can be genuine. Check them in the ERP")

    neg = df[(df["Order Intake"] < 0) | (df["TNS"] < 0)]
    add("Credit notes and returns", "ok" if neg.empty else "info",
        "no negative lines" if neg.empty else f"{len(neg):,} lines are negative (net {neg['Order Intake'].sum() + neg['TNS'].sum():,.1f}); they are netted into totals")

    names = df[df["Customer Code"] != ""].groupby("Customer Code")["Customer Name"].nunique()
    multi = names[names > 1]
    add("One customer code, one customer name", "ok" if multi.empty else "warn",
        "codes and names agree" if multi.empty else f"{len(multi)} customer codes carry more than one name: " + ", ".join(multi.index[:5]))

    cur = df[(df.Year == cy)]
    owners = cur[(cur["Customer Code"] != "") & (cur["Sales Person"] != "")].groupby("Customer Code")["Sales Person"].nunique()
    mo = owners[owners > 1]
    add("One customer code, one sales person (this year)", "ok" if mo.empty else "info",
        "each customer has a single owner" if mo.empty else f"{len(mo)} customer codes were served by more than one sales person this year: " + ", ".join(mo.index[:5]) + ". Sales Team totals follow the posting, not the customer master")

    kcol = "Group" if cfg["key_client_match_by"] == "Group" else "Customer Name"
    key = cfg.get("key_client_name", "")
    n_key = int((df[kcol] == key).sum()) if key else 0
    add("Key client found in the data", "ok" if n_key else "warn",
        f"{n_key:,} lines for {key}" if n_key else f"'{key}' does not appear in column {kcol}")

    ytd = df[(df.Year == cy) & (df.Month <= lcm)]["Order Intake"].sum()
    if ytd <= 0 or ytd > 1e6:
        add("Amounts look like the display unit", "warn",
            f"year-to-date orders show as {ytd:,.1f} {cfg['display_unit']}; check 'divide amounts by' in the settings")
    else:
        add("Amounts look like the display unit", "ok", f"year-to-date orders are {ytd:,.1f} {cfg['display_unit']}")
    return out


# ------------------------------------------------------------- helpers
def _slice(df, year, upto=None):
    m = df["Year"] == year
    if upto is not None:
        m &= df["Month"] <= upto
    return df[m]


def _growth(now, before):
    if before in (0, None) or pd.isna(before):
        return None
    return now / before - 1.0


def seasonality_shares(df, cfg):
    py = cfg["current_year"] - 1
    prior = _slice(df, py)
    shares = {}
    for metric, col in (("oi", "Order Intake"), ("tns", "TNS")):
        total = prior[col].sum()
        by_month = prior.groupby("Month")[col].sum()
        if total > 0:
            shares[metric] = {m: float(by_month.get(m, 0.0)) / float(total) for m in range(1, 13)}
        else:
            shares[metric] = {m: 1 / 12 for m in range(1, 13)}
    return shares


def _landing(ytd, shares, lcm, method):
    if method == "straight_line" or lcm <= 0:
        return ytd * 12.0 / max(lcm, 1)
    elapsed = sum(shares[m] for m in range(1, lcm + 1))
    return ytd / elapsed if elapsed > 0 else ytd * 12.0 / max(lcm, 1)


def target_totals(cfg):
    oi = tns = 0.0
    for seg, cats in cfg["targets_by_segment_category"].items():
        for cat, v in cats.items():
            oi += float(v.get("order_intake") or 0)
            tns += float(v.get("billing") or 0)
    return oi, tns


def _ytd_py(df, mask, col, cy, lcm):
    now = float(df[mask & (df.Year == cy) & (df.Month <= lcm)][col].sum())
    before = float(df[mask & (df.Year == cy - 1) & (df.Month <= lcm)][col].sum())
    return now, before


# -------------------------------------------------------------- compute

def _status(row, band=0.05):
    """On track: both landings reach target. Needs attention: the weaker of the
    two is within `band` (default 5%) of target. Off track: further away than that."""
    ratios = []
    for m in ("oi", "tns"):
        t = row.get(f"{m}_target", 0) or 0
        if t > 0:
            ratios.append(row[f"{m}_landing"] / t)
    if not ratios:
        return "No target"
    worst = min(ratios)
    if worst >= 1.0:
        return "On track"
    if worst >= 1.0 - band:
        return "Needs attention"
    return "Off track"

def compute(df: pd.DataFrame, cfg: dict) -> dict:
    cy, py, lcm = cfg["current_year"], cfg["current_year"] - 1, cfg["last_closed_month"]
    method = cfg["forecast_method"]
    shares = seasonality_shares(df, cfg)
    cur, prior_ytd, prior_full = _slice(df, cy, lcm), _slice(df, py, lcm), _slice(df, py)
    oi_t, tns_t = target_totals(cfg)
    res = {"config": cfg, "shares": shares}
    other = "straight_line" if method == "seasonality" else "seasonality"

    # ---- headline -----------------------------------------------------
    head = {}
    for metric, col, tgt in (("oi", "Order Intake", oi_t), ("tns", "TNS", tns_t)):
        ytd, ytd_py = float(cur[col].sum()), float(prior_ytd[col].sum())
        landing = _landing(ytd, shares[metric], lcm, method)
        elapsed = sum(shares[metric][m] for m in range(1, lcm + 1))
        months_left = 12 - lcm
        by_month = cur.groupby("Month")[col].sum()
        head[metric] = {
            "ytd": ytd, "ytd_py": ytd_py, "growth": _growth(ytd, ytd_py),
            "avg_month": ytd / lcm if lcm else 0.0,
            "best_month": float(by_month.max()) if len(by_month) else 0.0,
            "best_month_no": int(by_month.idxmax()) if len(by_month) else 0,
            "target": tgt, "landing": landing, "landing_vs_target": landing - tgt,
            "landing_pct_target": (landing / tgt) if tgt else None,
            "landing_alt": _landing(ytd, shares[metric], lcm, other),
            "still_to_go": tgt - ytd,
            "needed_per_month": max((tgt - ytd) / months_left, 0.0) if months_left > 0 else 0.0,
            "phased_target": tgt * elapsed, "vs_pace": ytd - tgt * elapsed,
            "py_full": float(prior_full[col].sum()), "elapsed": elapsed,
        }
    head["book_to_bill"] = (head["oi"]["ytd"] / head["tns"]["ytd"]) if head["tns"]["ytd"] else None
    book = float(cfg.get("open_order_book") or 0)
    stb = head["tns"]["still_to_go"]
    head["open_order_book"] = book
    head["open_quotations"] = float(cfg.get("open_quotations") or 0)
    head["order_book_cover"] = (book / stb) if stb > 0 else None
    head["must_book_and_bill"] = max(stb - book, 0.0)
    head["months_left"] = 12 - lcm
    res["headline"] = head
    res["expected_pace"] = head["oi"]["elapsed"]

    # ---- monthly ------------------------------------------------------
    gm = df.groupby(["Year", "Month"])[["Order Intake", "TNS"]].sum()
    rows = []
    for m in range(1, 13):
        r = {"month": m}
        for metric, col, tgt in (("oi", "Order Intake", oi_t), ("tns", "TNS", tns_t)):
            r[f"{metric}_cy"] = float(gm.loc[(cy, m), col]) if (cy, m) in gm.index and m <= lcm else None
            r[f"{metric}_py"] = float(gm.loc[(py, m), col]) if (py, m) in gm.index else 0.0
            r[f"{metric}_target"] = tgt * shares[metric][m]
            r[f"{metric}_needed"] = head[metric]["needed_per_month"] if m > lcm else None
        rows.append(r)
    res["monthly"] = pd.DataFrame(rows)

    # ---- scorecard: segment x category (only the combinations that exist) ----
    sc = []
    band = float(cfg.get("attention_band", 0.05))
    combos = [(s, c) for s, cats in cfg["targets_by_segment_category"].items() for c in cats]
    for seg, cat in combos:
        sel = (df["Segment"] == seg) & (df["Category"] == cat)
        tg = cfg["targets_by_segment_category"][seg][cat]
        row = {"Segment": seg, "Category": cat, "auto_target": bool(tg.get("auto"))}
        on = True
        for metric, col, key in (("oi", "Order Intake", "order_intake"), ("tns", "TNS", "billing")):
            ytd, pyv = _ytd_py(df, sel, col, cy, lcm)
            t = float(tg.get(key) or 0)
            land = _landing(ytd, shares[metric], lcm, method)
            row.update({f"{metric}_ytd": ytd, f"{metric}_py": pyv, f"{metric}_growth": _growth(ytd, pyv),
                        f"{metric}_target": t, f"{metric}_landing": land, f"{metric}_gap": land - t})
            if t > 0 and land < t:
                on = False
        row["book_to_bill"] = (row["oi_ytd"] / row["tns_ytd"]) if row["tns_ytd"] else None
        row["status"] = _status(row, band)
        sc.append(row)
    scd = pd.DataFrame(sc)
    res["scorecard"] = scd

    seg_rows = []
    for seg, g in scd.groupby("Segment", sort=False):
        r = {"Segment": seg, "categories": len(g)}
        for metric in ("oi", "tns"):
            for k in ("ytd", "py", "target", "landing", "gap"):
                r[f"{metric}_{k}"] = float(g[f"{metric}_{k}"].sum())
            r[f"{metric}_growth"] = _growth(r[f"{metric}_ytd"], r[f"{metric}_py"])
        r["oi_share"] = r["oi_ytd"] / head["oi"]["ytd"] if head["oi"]["ytd"] else 0.0
        r["book_to_bill"] = r["oi_ytd"] / r["tns_ytd"] if r["tns_ytd"] else None
        r["off_track_categories"] = int((g["status"] == "Off track").sum())
        r["status"] = _status(r, band)
        r["needs_attention_categories"] = int((g["status"] == "Needs attention").sum())
        r["on_track_categories"] = int((g["status"] == "On track").sum())
        seg_rows.append(r)
    res["segments"] = pd.DataFrame(seg_rows).sort_values("oi_ytd", ascending=False).reset_index(drop=True)

    # ---- regions -------------------------------------------------------
    reg = []
    for r_ in sorted(set(df["Region"]) - {""}):
        row = {"Region": r_}
        for metric, col in (("oi", "Order Intake"), ("tns", "TNS")):
            now = float(cur[cur.Region == r_][col].sum())
            before = float(prior_ytd[prior_ytd.Region == r_][col].sum())
            tot = head[metric]["ytd"]
            row.update({f"{metric}_ytd": now, f"{metric}_py": before, f"{metric}_growth": _growth(now, before),
                        f"{metric}_change": now - before, f"{metric}_share": (now / tot) if tot else 0.0})
        reg.append(row)
    res["regions"] = pd.DataFrame(reg).sort_values("oi_ytd", ascending=False).reset_index(drop=True)

    # region x category change (where did we win or lose?)
    a = cur.groupby(["Region", "Segment", "Category"])["Order Intake"].sum()
    b = prior_ytd.groupby(["Region", "Segment", "Category"])["Order Intake"].sum()
    mv = pd.concat([a.rename("now"), b.rename("before")], axis=1).fillna(0.0)
    mv["change"] = mv["now"] - mv["before"]
    mv = mv.reset_index()
    mv = mv[mv["Region"] != ""]
    res["movers"] = mv.sort_values("change").reset_index(drop=True)
    res["region_segment"] = (mv.groupby(["Region", "Segment"])["change"].sum().unstack().fillna(0.0))

    # ---- channels (optional) ---------------------------------------------
    ch = []
    if "Channel" in df.columns:
        for c in sorted(set(df["Channel"]) - {""}):
            row = {"Channel": c}
            now = float(cur[cur.Channel == c]["Order Intake"].sum())
            before = float(prior_ytd[prior_ytd.Channel == c]["Order Intake"].sum())
            row.update({"oi_ytd": now, "oi_py": before, "oi_growth": _growth(now, before), "oi_change": now - before,
                        "oi_share": now / head["oi"]["ytd"] if head["oi"]["ytd"] else 0.0,
                        "oi_share_py": before / head["oi"]["ytd_py"] if head["oi"]["ytd_py"] else 0.0})
            ch.append(row)
    res["channels"] = pd.DataFrame(ch).sort_values("oi_ytd", ascending=False).reset_index(drop=True) if ch else pd.DataFrame()

    # ---- sales team ----------------------------------------------------------
    tgt_map = cfg.get("targets_by_sales_person", {})
    people = sorted((set(df["Sales Person"]) | set(tgt_map)) - {""})
    elapsed_oi = head["oi"]["elapsed"]
    months_left = 12 - lcm
    sp_rows = []
    for person in people:
        sel = df["Sales Person"] == person
        row = {"Sales Person": person, "target_total": float(tgt_map.get(person) or 0)}
        for metric, col in (("oi", "Order Intake"), ("tns", "TNS")):
            now, before = _ytd_py(df, sel, col, cy, lcm)
            row.update({f"{metric}_ytd": now, f"{metric}_py": before, f"{metric}_growth": _growth(now, before),
                        f"{metric}_change": now - before})
        t = row["target_total"]
        row["achieved_pct"] = (row["oi_ytd"] / t) if t else None
        row["expected_pct"] = elapsed_oi
        row["landing"] = _landing(row["oi_ytd"], shares["oi"], lcm, method)
        row["landing_pct_target"] = (row["landing"] / t) if t else None
        row["needed_per_month"] = max((t - row["oi_ytd"]) / months_left, 0.0) if (t and months_left) else 0.0
        row["avg_month"] = row["oi_ytd"] / lcm if lcm else 0.0
        row["book_to_bill"] = (row["oi_ytd"] / row["tns_ytd"]) if row["tns_ytd"] else None
        if row["achieved_pct"] is None:
            row["pace"] = "No target"
        elif row["achieved_pct"] >= elapsed_oi:
            row["pace"] = "Ahead of pace"
        elif row["achieved_pct"] >= 0.9 * elapsed_oi:
            row["pace"] = "Near pace"
        else:
            row["pace"] = "Behind pace"
        cur_p = cur[cur["Sales Person"] == person]
        row["customers"] = int(cur_p[cur_p["Order Intake"] > 0]["Customer Code"].nunique())
        mix = cur_p.groupby("Segment")["Order Intake"].sum()
        row["main_segment"] = mix.idxmax() if len(mix) and mix.sum() > 0 else "-"
        sp_rows.append(row)
    sp = pd.DataFrame(sp_rows).sort_values("oi_ytd", ascending=False).reset_index(drop=True) if sp_rows else pd.DataFrame()
    res["sales"] = sp
    res["sales_segment"] = (cur[cur["Sales Person"] != ""].groupby(["Sales Person", "Segment"])["Order Intake"].sum().unstack().fillna(0.0))

    # ---- customer groups -----------------------------------------------------
    gr = []
    for g in sorted(set(df["Group"]) - {""}):
        sel = df["Group"] == g
        sub = df[sel]
        row = {"Group": g, "companies": int(sub["Customer Name"].nunique()),
               "lead_company": sub.groupby("Customer Name")[["Order Intake", "TNS"]].sum().sum(axis=1).idxmax()}
        for metric, col in (("oi", "Order Intake"), ("tns", "TNS")):
            now, before = _ytd_py(df, sel, col, cy, lcm)
            tot = head[metric]["ytd"]
            row.update({f"{metric}_ytd": now, f"{metric}_py": before, f"{metric}_growth": _growth(now, before),
                        f"{metric}_change": now - before, f"{metric}_share": (now / tot) if tot else 0.0})
        row["py_full_oi"] = float(sub[sub.Year == py]["Order Intake"].sum())
        mix = sub[(sub.Year == cy) & (sub.Month <= lcm)].groupby("Category")["Order Intake"].sum()
        row["main_category"] = mix.idxmax() if len(mix) and mix.sum() > 0 else "-"
        own = sub.groupby("Sales Person")["Order Intake"].sum()
        row["owner"] = own.idxmax() if len(own) else "-"
        row["channel"] = (sub["Channel"].mode().iat[0] if "Channel" in sub.columns and len(sub) else "-")
        row["last_order"] = sub[sub["Order Intake"] > 0]["Posting Date"].max()
        gr.append(row)
    groups = pd.DataFrame(gr).sort_values("oi_ytd", ascending=False).reset_index(drop=True)
    groups["rank_now"] = range(1, len(groups) + 1)
    pr = groups.sort_values("oi_py", ascending=False).reset_index(drop=True)
    pr["rank_py"] = range(1, len(pr) + 1)
    groups = groups.merge(pr[["Group", "rank_py"]], on="Group", how="left")
    groups["rank_move"] = groups["rank_py"] - groups["rank_now"]
    groups["cum_share"] = groups["oi_share"].cumsum()
    res["groups"] = groups

    tot_oi = head["oi"]["ytd"]
    res["concentration"] = {
        "top1": float(groups["oi_share"].head(1).sum()), "top5": float(groups["oi_share"].head(5).sum()),
        "top10": float(groups["oi_share"].head(10).sum()),
        "groups_for_80pct": int((groups["cum_share"] < 0.8).sum() + 1) if len(groups) else 0,
        "n_groups": int((groups["oi_ytd"] > 0).sum()),
    }
    newb = groups[(groups["oi_py"] == 0) & (groups["oi_ytd"] > 0)]
    head["new_business_oi"] = float(newb["oi_ytd"].sum())
    head["new_business_groups"] = int(len(newb))

    # ---- at-risk -----------------------------------------------------------
    floor, drop = float(cfg["at_risk_min_prior_year_orders"]), float(cfg["at_risk_drop_threshold"])
    ar = groups[groups["oi_py"] >= floor].copy()
    ar = ar[(ar["oi_ytd"] == 0) | (ar["oi_ytd"] <= ar["oi_py"] * (1 - drop))]
    ar["status"] = ar.apply(lambda r: "No orders this year" if r["oi_ytd"] == 0 else f"Down {abs(r['oi_growth']):.0%}", axis=1)
    ar["orders_lost"] = ar["oi_ytd"] - ar["oi_py"]
    res["at_risk"] = ar.sort_values("orders_lost").reset_index(drop=True)

    # ---- key client ----------------------------------------------------------
    col_k = "Group" if cfg["key_client_match_by"] == "Group" else "Customer Name"
    name = cfg.get("key_client_name", "")
    sel = df[col_k] == name
    kc = {"name": cfg.get("key_client_short_name", name), "full_name": name, "found": bool(sel.any())}
    for metric, col in (("oi", "Order Intake"), ("tns", "TNS")):
        now, before = _ytd_py(df, sel, col, cy, lcm)
        tn, tb = head[metric]["ytd"], head[metric]["ytd_py"]
        kc.update({f"{metric}_ytd": now, f"{metric}_py": before, f"{metric}_growth": _growth(now, before),
                   f"{metric}_share": (now / tn) if tn else 0.0, f"{metric}_share_py": (before / tb) if tb else 0.0,
                   f"{metric}_rest_ytd": tn - now, f"{metric}_rest_py": tb - before,
                   f"{metric}_rest_growth": _growth(tn - now, tb - before)})
    res["key_client"] = kc

    # ---- heatmap and segment trend ---------------------------------------------
    heat = (cur.groupby(["Segment", "Category", "Month"])["Order Intake"].sum().unstack().fillna(0.0))
    res["heatmap_oi"] = heat.reindex(columns=range(1, lcm + 1), fill_value=0.0)
    res["monthly_segment"] = (cur.groupby(["Month", "Segment"])["Order Intake"].sum().unstack().fillna(0.0)
                              .reindex(range(1, lcm + 1), fill_value=0.0))

    # ---- self-check: the parts must add up to the whole ---------------------------
    parts = float(scd["oi_ytd"].sum())
    res["reconciliation"] = {"scorecard_oi": parts, "headline_oi": head["oi"]["ytd"],
                             "difference": parts - head["oi"]["ytd"]}
    return res


def reconcile_check(res) -> dict:
    d = res["reconciliation"]
    tol = max(1e-6, abs(d["headline_oi"]) * 1e-6)
    ok = abs(d["difference"]) <= tol
    return {"check": "Segments and categories add up to the total", "level": "ok" if ok else "warn", "ok": ok,
            "detail": ("scorecard and headline agree" if ok else
                       f"scorecard orders {d['scorecard_oi']:,.1f} differ from the headline {d['headline_oi']:,.1f}: some rows have a blank segment or category")}
