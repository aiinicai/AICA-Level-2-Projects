"""The 18 journal entry testing criteria (mirrors the IDEA Smart Analyser
condition set) plus out-of-period testing and a composite risk ranking.

Every test returns a Result with a DataFrame. Exception tests also return the
set of journals they flag, which feeds the Exceptions Master."""

import re
from dataclasses import dataclass, field
from datetime import date, time

import numpy as np
import pandas as pd

from .config import WEEKDAY_NAMES

LINE_COLS = ["Journal_No", "Posting_Date", "Entry_Time", "Period", "Account_Code",
             "Account_Name", "Debit", "Credit", "Narration", "Source", "User", "Row_No"]

# Weight used in the composite risk score of a journal (capped at 100)
WEIGHTS = {"C01": 10, "C02": 5, "C03": 15, "C04": 10, "C05": 10, "C07": 10, "C09": 25,
           "C10": 10, "C12": 15, "C13": 10, "X01": 15}


@dataclass
class Result:
    id: str
    name: str
    kind: str                      # "exception" | "summary" | "info"
    description: str
    parameters: str = ""
    df: pd.DataFrame = field(default_factory=pd.DataFrame)
    journals: set = field(default_factory=set)
    note: str = ""

    def stats(self, gl):
        out = {"id": self.id, "name": self.name, "kind": self.kind,
               "description": self.description, "parameters": self.parameters,
               "rows": int(len(self.df)), "note": self.note}
        if self.kind == "exception":
            jl = gl[gl["Journal_No"].isin(self.journals)]
            out["journals"] = len(self.journals)
            out["amount"] = float(round(jl["Debit"].sum(), 2))
            out["pct_journals"] = round(100.0 * len(self.journals) / max(gl["Journal_No"].nunique(), 1), 2)
        return out


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _lines(gl, mask, reason=None):
    d = gl.loc[mask, LINE_COLS].copy()
    if reason is not None:
        d.insert(0, "Reason", reason[mask] if isinstance(reason, pd.Series) else reason)
    return d.sort_values(["Journal_No", "Row_No"])


def _parse_hhmm(s, default):
    try:
        h, m = str(s).strip().split(":")[:2]
        return time(int(h), int(m))
    except Exception:  # noqa: BLE001
        return default


def parse_date(tok):
    """dd-mm-yyyy / dd/mm/yyyy (Indian) or ISO yyyy-mm-dd."""
    tok = str(tok or "").strip()
    if not tok:
        return pd.NaT
    return pd.to_datetime(tok, errors="coerce", dayfirst=not re.match(r"^\d{4}-", tok))


def _parse_dates(text):
    out, bad = [], []
    for tok in re.split(r"[,;\n]+", str(text or "")):
        tok = tok.strip()
        if not tok:
            continue
        d = parse_date(tok)
        (out.append(d.normalize()) if pd.notna(d) else bad.append(tok))
    return out, bad


def _weekend_idx(text):
    names = [t.strip()[:3].title() for t in str(text).split(",") if t.strip()]
    return [WEEKDAY_NAMES.index(n) for n in names if n in WEEKDAY_NAMES]


def _summary(gl, by):
    g = gl.groupby(by, dropna=False).agg(
        Journals=("Journal_No", "nunique"), Lines=("Journal_No", "size"),
        Debit=("Debit", "sum"), Credit=("Credit", "sum")).reset_index()
    g["Net"] = (g["Debit"] - g["Credit"]).round(2)
    return g


# ---------------------------------------------------------------------------
# main entry
# ---------------------------------------------------------------------------
def run_all(gl: pd.DataFrame, p: dict, time_available: bool):
    gl = gl.copy()
    tol = float(p.get("tolerance", 1.0))
    jdebit = gl.groupby("Journal_No")["Debit"].transform("sum")
    results = []

    # ---------------- C01 specific times ----------------
    t0 = _parse_hhmm(p["business_hours_start"], time(9, 0))
    t1 = _parse_hhmm(p["business_hours_end"], time(19, 0))
    r = Result("C01", "Journal Entries posted at specific times", "exception",
               "Entries recorded outside normal business hours (late night / early morning).",
               f"Outside {t0:%H:%M}-{t1:%H:%M}")
    if time_available:
        tt = gl["Entry_Time"].dt.time
        m = gl["Entry_Time"].notna() & ((tt < t0) | (tt > t1))
        r.df = _lines(gl, m, "Entry time " + gl["Entry_Time"].dt.strftime("%H:%M"))
        r.journals = set(gl.loc[m, "Journal_No"])
    else:
        r.note = "Not performed: GL dump has no time stamp (add Entry_Time or a date-time in Posting_Date)."
        r.kind = "info"
    results.append(r)

    # ---------------- C02 rounded amounts ----------------
    mult = float(p.get("round_multiple") or 1000)
    rmin = float(p.get("round_min_amount") or 0)
    m = (gl["Abs_Amount"] >= max(rmin, mult)) & (np.isclose(np.mod(gl["Abs_Amount"], mult), 0) |
                                                 np.isclose(np.mod(gl["Abs_Amount"], mult), mult))
    r = Result("C02", "Journal Entries with Rounded Amounts", "exception",
               "Lines with round amounts - typical of estimates, provisions and manual adjustments.",
               f"Multiple of {mult:,.0f} and >= {max(rmin, mult):,.0f}")
    r.df, r.journals = _lines(gl, m), set(gl.loc[m, "Journal_No"])
    results.append(r)

    # ---------------- C03 large amounts ----------------
    thr = float(p.get("large_amount_threshold") or 0)
    auto = thr <= 0
    if auto:
        thr = float(gl.loc[gl["Abs_Amount"] > 0, "Abs_Amount"].quantile(0.99)) if len(gl) else 0
    m = gl["Abs_Amount"] >= thr
    r = Result("C03", "Journal Entries with Large Amounts", "exception",
               "Lines at or above the large-amount threshold (materiality / performance materiality).",
               f"Line amount >= {thr:,.2f}" + (" (auto: 99th percentile)" if auto else ""))
    r.df = _lines(gl, m).sort_values("Debit", ascending=False)
    r.journals = set(gl.loc[m, "Journal_No"])
    results.append(r)
    p["_large_threshold_used"] = thr

    # ---------------- C04 weekends ----------------
    wk = _weekend_idx(p.get("weekend_days", "Sat,Sun"))
    m = gl["Posting_Date"].dt.dayofweek.isin(wk)
    r = Result("C04", "Journal Entries Posted on Weekends", "exception",
               "Entries posted on non-working days.", "Days: " + ", ".join(WEEKDAY_NAMES[i] for i in wk))
    r.df = _lines(gl, m, gl["Posting_Date"].dt.day_name())
    r.journals = set(gl.loc[m, "Journal_No"])
    results.append(r)

    # ---------------- C05 specific dates ----------------
    dates, bad = _parse_dates(p.get("specific_dates"))
    labels = {d: "User specified date" for d in dates}
    years = sorted(set(gl["Posting_Date"].dropna().dt.year))
    if p.get("include_national_holidays", True):
        for y in years:
            for mo, dd, nm in ((1, 26, "Republic Day"), (8, 15, "Independence Day"), (10, 2, "Gandhi Jayanti")):
                labels.setdefault(pd.Timestamp(y, mo, dd), nm)
    if p.get("include_fy_end", True):
        try:
            fm, fd = [int(x) for x in str(p.get("fy_end", "03-31")).split("-")]
            for y in years:
                labels.setdefault(pd.Timestamp(y, fm, fd), "Financial year end")
        except Exception:  # noqa: BLE001
            pass
    m = gl["Posting_Date"].isin(list(labels))
    r = Result("C05", "Journal Entries Posted on Specific Dates", "exception",
               "Entries posted on holidays, year-end or other dates of interest.",
               f"{len(labels)} date(s) tested" + (f"; ignored unreadable: {bad}" if bad else ""))
    r.df = _lines(gl, m, gl["Posting_Date"].map(labels))
    r.journals = set(gl.loc[m, "Journal_No"])
    results.append(r)

    # ---------------- C06 missing journal entries (sequence gaps) ----------------
    min_n = int(p.get("missing_seq_min_journals") or 10)
    jn = pd.Series(gl["Journal_No"].unique())
    parts = jn.str.extract(r"^(.*?)(\d+)$")
    parts.columns = ["Prefix", "Num"]
    parts = parts.dropna()
    gaps = []
    for prefix, grp in parts.groupby("Prefix"):
        nums = np.sort(grp["Num"].astype(np.int64).unique())
        if len(nums) < min_n:
            continue
        width = grp["Num"].str.len().max()
        d = np.diff(nums)
        for i in np.where(d > 1)[0]:
            a, b = nums[i] + 1, nums[i + 1] - 1
            gaps.append({"Prefix": prefix, "Missing_From": f"{prefix}{str(a).zfill(width)}",
                         "Missing_To": f"{prefix}{str(b).zfill(width)}", "Missing_Count": int(b - a + 1),
                         "Previous_Journal": f"{prefix}{str(nums[i]).zfill(width)}",
                         "Next_Journal": f"{prefix}{str(nums[i + 1]).zfill(width)}",
                         "Series_First": f"{prefix}{str(nums[0]).zfill(width)}",
                         "Series_Last": f"{prefix}{str(nums[-1]).zfill(width)}"})
    r = Result("C06", "Missing Journal Entries", "summary",
               "Gaps in journal number sequences (per prefix / series).",
               f"Series with >= {min_n} journals; trailing digits treated as the sequence")
    r.df = pd.DataFrame(gaps, columns=["Prefix", "Missing_From", "Missing_To", "Missing_Count",
                                       "Previous_Journal", "Next_Journal", "Series_First", "Series_Last"])
    if len(r.df):
        r.df = r.df.sort_values("Missing_Count", ascending=False)
        r.note = f"{int(r.df['Missing_Count'].sum()):,} journal number(s) missing across {len(r.df):,} gap(s)."
    results.append(r)

    # ---------------- C07 specific comments ----------------
    kws = [k.strip().lower() for k in str(p.get("comment_keywords", "")).split(",") if k.strip()]
    narr = gl["Narration"].astype(str).str.lower()
    reason = pd.Series("", index=gl.index)
    if kws:
        pat = r"\b(" + "|".join(re.escape(k) for k in kws) + ")"
        found = narr.str.extract(pat, expand=False)
        reason = "Keyword: " + found.fillna("")
        m = found.notna()
    else:
        m = pd.Series(False, index=gl.index)
    if p.get("flag_blank_narration", True):
        blank = narr.str.strip().isin(["", "nan", "none", "-", "."])
        reason = reason.where(~blank | m, "Blank narration")
        m = m | blank
    r = Result("C07", "Journal Entries with Specific Comments", "exception",
               "Narrations containing sensitive keywords, or missing narration.",
               f"{len(kws)} keyword(s)" + ("; blank narration flagged" if p.get("flag_blank_narration", True) else ""))
    r.df, r.journals = _lines(gl, m, reason), set(gl.loc[m, "Journal_No"])
    results.append(r)

    # ---------------- C08 by period ----------------
    r = Result("C08", "Journal Entries by Period", "summary",
               "Journals, lines and value posted in each period - look for spikes.")
    r.df = _summary(gl, "Period").sort_values("Period")
    results.append(r)

    # ---------------- C09 out of balance ----------------
    jb = gl.groupby("Journal_No").agg(Posting_Date=("Posting_Date", "min"), Lines=("Row_No", "size"),
                                      Debit=("Debit", "sum"), Credit=("Credit", "sum"),
                                      Source=("Source", "first"), User=("User", "first"),
                                      Narration=("Narration", "first")).reset_index()
    jb["Difference"] = (jb["Debit"] - jb["Credit"]).round(2)
    oob = jb[jb["Difference"].abs() > tol].copy()
    oob = oob.reindex(oob["Difference"].abs().sort_values(ascending=False).index)
    r = Result("C09", "Out of Balance Journal Entries", "exception",
               "Journals whose total debits do not equal total credits.", f"Tolerance {tol:,.2f}")
    r.df, r.journals = oob, set(oob["Journal_No"])
    results.append(r)

    # ---------------- C10 amounts ending in 999 ----------------
    ending = re.sub(r"\D", "", str(p.get("ending_digits") or "999")) or "999"
    ints = np.floor(gl["Abs_Amount"] + 1e-6).astype(np.int64).astype(str)
    m = ints.str.endswith(ending) & (gl["Abs_Amount"] >= 10 ** len(ending))
    r = Result("C10", f"Journal Entries with Amounts that End in {ending}", "exception",
               "Amounts just below a round figure - possible attempt to stay under an approval limit.",
               f"Integer part ends with {ending}")
    r.df, r.journals = _lines(gl, m), set(gl.loc[m, "Journal_No"])
    results.append(r)

    # ---------------- C11 by period & source ----------------
    r = Result("C11", "Journal Entries by Period & Journal Source", "summary",
               "Activity by period for each journal source (e.g. manual vs system).")
    r.df = _summary(gl, ["Period", "Source"]).sort_values(["Period", "Source"])
    results.append(r)

    # ---------------- C12 duplicates ----------------
    # (a) same account + amount + date in different journals
    key = ["Account_Code", "Amount", "Posting_Date"]
    nz = gl["Amount"] != 0
    sub = gl[nz]
    cnt = sub.groupby(key)["Journal_No"].transform("nunique")
    dmask = pd.Series(False, index=gl.index)
    dmask.loc[sub.index] = cnt > 1
    grp_id = gl.loc[dmask].groupby(key).ngroup() + 1
    d1 = _lines(gl, dmask, "Same account, amount & date in another journal")
    d1.insert(1, "Duplicate_Group", grp_id.reindex(d1.index))
    # (b) whole-journal duplicates: identical set of lines (account+amount)
    # Order-independent journal signature built from 64-bit hashes of "account:amount"
    # (vectorised: fast on millions of lines).
    line_key = gl["Account_Code"].astype(str) + ":" + gl["Amount"].round(2).astype(str)
    h1 = pd.util.hash_array(line_key.to_numpy(dtype=object))
    h2 = pd.util.hash_array(line_key.to_numpy(dtype=object), hash_key="je-analysis-key2")
    sig = pd.DataFrame({"Journal_No": gl["Journal_No"].to_numpy(), "h1": h1, "h2": h2})
    sig = sig.groupby("Journal_No").agg(n=("h1", "size"), h1=("h1", "sum"), h2=("h2", "sum"))
    dup_sig = sig[sig.duplicated(keep=False)]
    jdup = set(dup_sig.index)
    m2 = gl["Journal_No"].isin(jdup) & ~dmask
    d2 = _lines(gl, m2, "Identical journal (same accounts & amounts, different date)")
    start = int(grp_id.max() if len(grp_id) else 0) + 1
    sig_grp = (dup_sig.groupby(["n", "h1", "h2"]).ngroup() + start) if len(dup_sig) else pd.Series(dtype=int)
    d2.insert(1, "Duplicate_Group", d2["Journal_No"].map(sig_grp))
    r = Result("C12", "Duplicate Journal Entries", "exception",
               "Same account, amount and date posted in more than one journal, or journals that are "
               "exact copies of another.", "Key: Account + Amount + Date; and full-journal signature")
    r.df = pd.concat([d1, d2]).sort_values(["Duplicate_Group", "Journal_No", "Row_No"])
    r.journals = set(gl.loc[dmask, "Journal_No"]) | jdup
    results.append(r)

    # ---------------- C13 account combinations ----------------
    def _acct_list(side):
        x = gl.loc[gl[side] > 0, ["Journal_No", "Account_Code"]].drop_duplicates()
        x = x.sort_values(["Journal_No", "Account_Code"])
        g = x.groupby("Journal_No", sort=False)["Account_Code"]
        out = g.first()                                  # fast path: one account on this side
        n = g.size()
        multi = n.index[n > 1]
        if len(multi):                                   # only journals with several accounts are joined
            out.loc[multi] = x[x["Journal_No"].isin(multi)].groupby("Journal_No", sort=False)["Account_Code"].agg(", ".join)
        return out
    dr, cr = _acct_list("Debit"), _acct_list("Credit")
    combo = pd.DataFrame({"Debit_Accounts": dr, "Credit_Accounts": cr}).fillna("(none)")
    combo["Value"] = gl.groupby("Journal_No")["Debit"].sum()
    cs = combo.groupby(["Debit_Accounts", "Credit_Accounts"]).agg(
        Journals=("Value", "size"), Value=("Value", "sum")).reset_index()
    rare_n = int(p.get("rare_combination_max") or 0)
    cs["Rare"] = np.where(cs["Journals"] <= rare_n, "Yes", "")
    cs = cs.sort_values(["Journals", "Value"], ascending=[True, False])
    rare_j = set(combo.reset_index().merge(cs[cs["Rare"] == "Yes"], on=["Debit_Accounts", "Credit_Accounts"])
                 ["Journal_No"]) if rare_n > 0 else set()
    r = Result("C13", "Summary by Account Combinations", "exception",
               "Debit/credit account pairings used in each journal. Rarely used combinations are flagged.",
               f"Rare = used in <= {rare_n} journal(s)")
    r.df, r.journals = cs, rare_j
    r.note = f"{len(cs):,} distinct combinations; {int((cs['Rare'] == 'Yes').sum()):,} rare."
    results.append(r)

    # ---------------- C14 by account ----------------
    r = Result("C14", "Summary by Account Number", "summary", "Movement per GL account.")
    acc = _summary(gl, "Account_Code")
    acc.insert(1, "Account_Name", acc["Account_Code"].map(gl.groupby("Account_Code")["Account_Name"].first()))
    r.df = acc.sort_values("Account_Code")
    results.append(r)

    # ---------------- C15 balances by source ----------------
    pv = gl.pivot_table(index="Account_Code", columns="Source", values="Amount", aggfunc="sum", fill_value=0)
    pv["Total_Net"] = pv.sum(axis=1)
    pv = pv.round(2).reset_index()
    pv.insert(1, "Account_Name", pv["Account_Code"].map(gl.groupby("Account_Code")["Account_Name"].first()))
    pv.columns = [str(c) for c in pv.columns]
    results.append(Result("C15", "Account Balances by Journal Source", "summary",
                          "Net movement (Dr +, Cr -) of every account split by journal source.", df=pv))

    # ---------------- C16 balances by period ----------------
    pv = gl.pivot_table(index="Account_Code", columns="Period", values="Amount", aggfunc="sum", fill_value=0)
    pv = pv.reindex(sorted(pv.columns), axis=1)
    pv["Total_Net"] = pv.sum(axis=1)
    pv = pv.round(2).reset_index()
    pv.insert(1, "Account_Name", pv["Account_Code"].map(gl.groupby("Account_Code")["Account_Name"].first()))
    pv.columns = [str(c) for c in pv.columns]
    results.append(Result("C16", "Account Balances by Period", "summary",
                          "Net movement (Dr +, Cr -) of every account by period.", df=pv))

    # ---------------- C17 by user ----------------
    u = _summary(gl, "User")
    wkend = gl["Posting_Date"].dt.dayofweek.isin(wk)
    u["Weekend_Journals"] = u["User"].map(gl[wkend].groupby("User")["Journal_No"].nunique()).fillna(0).astype(int)
    if time_available:
        tt = gl["Entry_Time"].dt.time
        off = gl["Entry_Time"].notna() & ((tt < t0) | (tt > t1))
        u["Off_Hours_Journals"] = u["User"].map(gl[off].groupby("User")["Journal_No"].nunique()).fillna(0).astype(int)
    u["Share_of_Journals_%"] = (100 * u["Journals"] / max(gl["Journal_No"].nunique(), 1)).round(2)
    results.append(Result("C17", "Journal Entries by User", "summary",
                          "Who posted what - look for unusual or unauthorised users.",
                          df=u.sort_values("Journals", ascending=False)))

    # ---------------- C18 by source ----------------
    s = _summary(gl, "Source")
    s["Share_of_Value_%"] = (100 * s["Debit"] / max(gl["Debit"].sum(), 1)).round(2)
    results.append(Result("C18", "Journal Entries by Journal Source", "summary",
                          "Volume and value by journal source.", df=s.sort_values("Debit", ascending=False)))

    # ---------------- X01 outside audit period ----------------
    ps, pe = parse_date(p.get("period_start")), parse_date(p.get("period_end"))
    m = pd.Series(False, index=gl.index)
    if pd.notna(ps):
        m |= gl["Posting_Date"] < ps
    if pd.notna(pe):
        m |= gl["Posting_Date"] > pe
    r = Result("X01", "Journal Entries outside the Audit Period", "exception",
               "Entries dated before the period start or after the period end (cut-off risk; also "
               "causes TB reconciliation differences).",
               f"{'' if pd.isna(ps) else ps.date()} to {'' if pd.isna(pe) else pe.date()}"
               if (pd.notna(ps) or pd.notna(pe)) else "Period not specified")
    r.df, r.journals = _lines(gl, m), set(gl.loc[m, "Journal_No"])
    results.append(r)

    master = build_master(gl, results, jb)
    return results, master


def build_master(gl, results, jb):
    """One row per flagged journal with all tests hit and a composite risk score."""
    hits = {}
    names = {}
    for r in results:
        if r.kind != "exception":
            continue
        names[r.id] = r.name
        for j in r.journals:
            hits.setdefault(j, []).append(r.id)
    if not hits:
        return pd.DataFrame(columns=["Risk_Score", "Journal_No"])
    m = jb[jb["Journal_No"].isin(hits)].copy()
    m["Tests_Hit"] = m["Journal_No"].map(lambda j: len(hits[j]))
    m["Criteria"] = m["Journal_No"].map(lambda j: ", ".join(sorted(hits[j])))
    m["Risk_Score"] = m["Journal_No"].map(lambda j: min(100, sum(WEIGHTS.get(c, 5) for c in hits[j])))
    m["Risk_Band"] = pd.cut(m["Risk_Score"], [-1, 19, 39, 100], labels=["Low", "Medium", "High"]).astype(str)
    cols = ["Risk_Score", "Risk_Band", "Tests_Hit", "Criteria", "Journal_No", "Posting_Date", "Lines",
            "Debit", "Credit", "Difference", "Source", "User", "Narration"]
    return m[cols].sort_values(["Risk_Score", "Debit"], ascending=[False, False]).reset_index(drop=True)
