"""Computation engine: GloBE income, covered taxes, SBIE, blending, safe harbours, top-up tax."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from typing import Optional

from . import rules as R


# ----------------------------------------------------------------------------- inputs
@dataclass
class Entity:
    profile: dict = field(default_factory=dict)
    tb: list = field(default_factory=list)          # list of dict rows (see TB_KEYS)
    substance: dict = field(default_factory=lambda: {"payroll": 0.0, "assets_open": 0.0, "assets_close": 0.0})
    intercompany: list = field(default_factory=list)
    prior_years: list = field(default_factory=list)  # [{"year":2024,"revenue":..,"globe_income":..}]
    source: str = ""

    @property
    def name(self):
        return str(self.profile.get("Entity Name") or "Unnamed entity")

    @property
    def classification(self):
        raw = str(self.profile.get("Entity Classification") or "").strip().lower()
        return R.CLASS_ALIASES.get(raw, "Constituent Entity")

    @property
    def ownership(self):
        try:
            return float(self.profile.get("UPE Ownership %") or 0)
        except (TypeError, ValueError):
            return 0.0

    @property
    def year(self):
        for k in ("Fiscal Year End", "Fiscal Year Start"):
            v = str(self.profile.get(k) or "")
            if len(v) >= 4 and v[:4].isdigit():
                return int(v[:4])
        return 2025


TB_KEYS = ["code", "name", "cat", "ifrs", "debit", "credit", "adj_code", "adj_pct", "covered_tax",
           "counterparty", "notes"]


@dataclass
class Settings:
    fx: float = R.DEFAULT_FX_EUR_PER_KWD
    zakat_nlst_covered: bool = False
    apply_sbie: bool = True
    income_pct: float = 100.0
    payroll_pct: float = 100.0
    assets_pct: float = 100.0
    extra_tax: float = 0.0          # additional covered tax (KWD), added to the main Kuwait blend
    year: Optional[int] = None


# ----------------------------------------------------------------------------- results
@dataclass
class TrailLine:
    code: str
    name: str
    cat: str
    debit: float
    credit: float
    adj_code: str
    article: str
    pct: float
    adjustment: float
    note: str = ""


@dataclass
class EntityResult:
    entity: Entity
    revenue: float = 0.0
    net_income: float = 0.0
    tax_expense: float = 0.0
    pbt: float = 0.0
    trail: list = field(default_factory=list)
    adjustments_total: float = 0.0
    globe_income: float = 0.0           # after scenario scaling
    globe_income_base: float = 0.0      # before scenario scaling
    covered_taxes: float = 0.0
    payroll: float = 0.0
    avg_assets: float = 0.0
    sbie_payroll: float = 0.0
    sbie_assets: float = 0.0
    sbie: float = 0.0
    tb_debit: float = 0.0
    tb_credit: float = 0.0
    covered_lines: list = field(default_factory=list)
    standalone_etr: Optional[float] = None
    standalone_excess: float = 0.0
    standalone_topup: float = 0.0
    topup_allocated: float = 0.0


@dataclass
class GroupResult:
    key: str
    label: str
    kind: str                  # MAIN, JV, MOCE
    article: str
    members: list              # EntityResult list
    revenue: float = 0.0
    pbt: float = 0.0
    globe_income: float = 0.0
    covered_taxes: float = 0.0
    extra_tax: float = 0.0
    sbie: float = 0.0
    etr: Optional[float] = None
    topup_pct: float = 0.0
    excess: float = 0.0
    topup_pre_sh: float = 0.0
    tests: list = field(default_factory=list)       # safe harbour tests
    safe_harbour_met: bool = False
    safe_harbour_name: str = ""
    topup: float = 0.0
    unblended: float = 0.0
    blending_benefit: float = 0.0
    allocation: dict = field(default_factory=dict)


@dataclass
class Results:
    settings: Settings
    entities: list
    entity_results: list
    groups: list
    total_topup: float = 0.0
    total_unblended: float = 0.0
    total_blending_benefit: float = 0.0
    total_globe_income: float = 0.0
    total_covered_taxes: float = 0.0
    total_sbie: float = 0.0
    total_pbt: float = 0.0
    total_revenue: float = 0.0
    readiness_pct: float = 0.0
    readiness: list = field(default_factory=list)   # per-entity list of checks
    year: int = 2025


# ----------------------------------------------------------------------------- helpers
def num(v, default=0.0):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def tax_is_covered(code: str, s: Settings) -> bool:
    code = (code or "").strip().upper()
    if not code:
        return True            # an explicitly tagged NTE line with no code is treated as covered
    if code in R.SENSITIVITY_CODES:
        return bool(s.zakat_nlst_covered)
    return R.COVERED_TAX_CODES.get(code, False)


# ----------------------------------------------------------------------------- entity
def compute_entity(e: Entity, s: Settings) -> EntityResult:
    r = EntityResult(entity=e)
    year = s.year or e.year
    pay_rate, asset_rate = R.sbie_rates(year)
    rev = ni = tax = 0.0
    for row in e.tb:
        d, c = num(row.get("debit")), num(row.get("credit"))
        r.tb_debit += d
        r.tb_credit += c
        cat = row.get("cat")
        if cat in R.PL_CATEGORIES:
            ni += c - d
            if cat in R.REVENUE_CATEGORIES:
                rev += c - d
            if cat == "Tax Expense":
                tax += d - c
    r.revenue, r.net_income, r.tax_expense = rev, ni, tax
    r.pbt = ni + tax

    total_adj = 0.0
    for row in e.tb:
        code = (row.get("adj_code") or "").strip().upper()
        if not code:
            continue
        d, c = num(row.get("debit")), num(row.get("credit"))
        pct = row.get("adj_pct")
        pct = 100.0 if pct in (None, "") else num(pct, 100.0)
        art = R.ADJ_CODES.get(code, ("", "n/a"))[1]
        adj, note = -(c - d) * pct / 100.0, ""
        if code not in R.ADJ_CODES:
            adj, note = 0.0, "Unknown adjustment code - ignored"
        elif code == "NTE" and not tax_is_covered(row.get("covered_tax"), s):
            adj, note = 0.0, "Tax is not a covered tax - stays deductible, no add-back"
        elif code == "PDE" and abs(d - c) * s.fx < R.PENALTY_THRESHOLD_EUR:
            adj, note = 0.0, f"Below EUR {R.PENALTY_THRESHOLD_EUR:,.0f} - not added back"
        elif pct == 0:
            note = "Adj % is 0 - no adjustment"
        r.trail.append(TrailLine(str(row.get("code")), str(row.get("name")), str(cat), d, c, code, art, pct, adj, note))
        total_adj += adj
    r.adjustments_total = total_adj
    r.globe_income_base = ni + total_adj
    r.globe_income = r.globe_income_base * s.income_pct / 100.0

    for row in e.tb:
        if row.get("cat") == "Tax Expense":
            code = (row.get("covered_tax") or "").strip().upper()
            amt = num(row.get("debit")) - num(row.get("credit"))
            covered = bool(code) and tax_is_covered(code, s)
            r.covered_lines.append({"code": str(row.get("code")), "name": str(row.get("name")), "tax": code or "-",
                                    "amount": amt, "covered": covered})
            if covered:
                r.covered_taxes += amt

    sub = e.substance
    r.payroll = num(sub.get("payroll")) * s.payroll_pct / 100.0
    r.avg_assets = (num(sub.get("assets_open")) + num(sub.get("assets_close"))) / 2.0 * s.assets_pct / 100.0
    r.sbie_payroll = r.payroll * pay_rate
    r.sbie_assets = r.avg_assets * asset_rate
    r.sbie = r.sbie_payroll + r.sbie_assets

    sbie_used = r.sbie if s.apply_sbie else 0.0
    if r.globe_income > 0:
        r.standalone_etr = r.covered_taxes / r.globe_income
        r.standalone_excess = max(0.0, r.globe_income - sbie_used)
        r.standalone_topup = max(0.0, R.MIN_RATE - r.standalone_etr) * r.standalone_excess
    return r


# ----------------------------------------------------------------------------- groups
def _group_key(e: Entity):
    c = e.classification
    if c == "Joint Venture":
        return f"JV|{e.name}", f"Joint Venture - {e.name}", "JV", "Art. 6.4"
    if c == "Minority-Owned Constituent Entity":
        return f"MOCE|{e.name}", f"Minority-Owned CE - {e.name}", "MOCE", "Art. 5.6"
    return "MAIN", "Kuwait main blend (UPE and other CEs)", "MAIN", "Art. 5.1"


def _prior_by_year(members):
    out = {}
    for m in members:
        for p in m.entity.prior_years:
            y = int(num(p.get("year")))
            a = out.setdefault(y, [0.0, 0.0])
            a[0] += num(p.get("revenue"))
            a[1] += num(p.get("globe_income"))
    return out


def safe_harbour_tests(g: GroupResult, s: Settings, year: int):
    fx = s.fx
    tests = []
    rev_eur, pbt_eur = g.revenue * fx / 1e6, g.pbt * fx / 1e6
    ok1 = rev_eur < R.DE_MINIMIS_REVENUE_EUR / 1e6 and pbt_eur < R.DE_MINIMIS_INCOME_EUR / 1e6
    tests.append(("Transitional CbCR: de minimis (revenue < EUR 10m and PBT < EUR 1m)", ok1,
                  f"Revenue EUR {rev_eur:,.1f}m; PBT EUR {pbt_eur:,.2f}m"))
    thr = R.safe_harbour_etr(year)
    sim = (g.covered_taxes + g.extra_tax) / g.pbt if g.pbt > 0 else None
    ok2 = sim is not None and sim >= thr
    tests.append((f"Transitional CbCR: simplified ETR >= {thr:.0%}", ok2,
                  "Simplified ETR n/a (no profit)" if sim is None else f"Simplified ETR {sim:.1%}"))
    ok3 = g.pbt <= g.sbie
    tests.append(("Transitional CbCR: routine profits (PBT <= SBIE)", ok3,
                  f"PBT KWD {g.pbt:,.0f} vs SBIE KWD {g.sbie:,.0f}"))
    prior = _prior_by_year(g.members)
    yrs = sorted([y for y in prior if y < year], reverse=True)[:2]
    revs = [g.revenue] + [prior[y][0] for y in yrs]
    incs = [g.globe_income] + [prior[y][1] for y in yrs]
    avg_r, avg_i = sum(revs) / len(revs) * fx, sum(incs) / len(incs) * fx
    ok4 = avg_r < R.DE_MINIMIS_REVENUE_EUR and avg_i < R.DE_MINIMIS_INCOME_EUR
    tests.append((f"De minimis exclusion (average of {len(revs)} year(s): revenue < EUR 10m and GloBE income < EUR 1m)", ok4,
                  f"Avg revenue EUR {avg_r/1e6:,.1f}m; avg GloBE income EUR {avg_i/1e6:,.2f}m"))
    return tests


def compute_all(entities: list, s: Settings | None = None) -> Results:
    s = s or Settings()
    year = s.year or (max((e.year for e in entities), default=2025))
    ers = [compute_entity(e, s) for e in entities]
    order, groups = [], {}
    for er in ers:
        key, label, kind, art = _group_key(er.entity)
        if key not in groups:
            groups[key] = GroupResult(key=key, label=label, kind=kind, article=art, members=[])
            order.append(key)
        groups[key].members.append(er)
    glist = sorted((groups[k] for k in order), key=lambda g: {"MAIN": 0, "JV": 1, "MOCE": 2}[g.kind])
    for g in glist:
        g.revenue = sum(m.revenue for m in g.members)
        g.pbt = sum(m.pbt for m in g.members)
        g.globe_income = sum(m.globe_income for m in g.members)
        g.covered_taxes = sum(m.covered_taxes for m in g.members)
        g.extra_tax = s.extra_tax if g.kind == "MAIN" else 0.0
        g.sbie = sum(m.sbie for m in g.members)
        taxes = g.covered_taxes + g.extra_tax
        used = g.sbie if s.apply_sbie else 0.0
        if g.globe_income > 0:
            g.etr = taxes / g.globe_income
            g.topup_pct = max(0.0, R.MIN_RATE - g.etr)
            g.excess = max(0.0, g.globe_income - used)
            g.topup_pre_sh = g.topup_pct * g.excess
        g.tests = safe_harbour_tests(g, s, year)
        met = [t for t in g.tests if t[1]]
        g.safe_harbour_met = bool(met)
        g.safe_harbour_name = met[0][0] if met else ""
        g.topup = 0.0 if g.safe_harbour_met else g.topup_pre_sh
        g.unblended = sum(m.standalone_topup for m in g.members)
        g.blending_benefit = g.unblended - g.topup_pre_sh
        pos = sum(max(0.0, m.globe_income) for m in g.members)
        for m in g.members:
            share = (max(0.0, m.globe_income) / pos) if pos > 0 else 0.0
            m.topup_allocated = g.topup * share
            g.allocation[m.entity.name] = m.topup_allocated
    res = Results(settings=s, entities=entities, entity_results=ers, groups=glist, year=year)
    res.total_topup = sum(g.topup for g in glist)
    res.total_unblended = sum(g.unblended for g in glist)
    res.total_blending_benefit = sum(g.blending_benefit for g in glist)
    res.total_globe_income = sum(g.globe_income for g in glist)
    res.total_covered_taxes = sum(g.covered_taxes + g.extra_tax for g in glist)
    res.total_sbie = sum(g.sbie for g in glist)
    res.total_pbt = sum(g.pbt for g in glist)
    res.total_revenue = sum(g.revenue for g in glist)
    res.readiness, res.readiness_pct = readiness_all(ers, s)
    return res


# ----------------------------------------------------------------------------- readiness
PASS, WARN, FAIL = "Pass", "Warn", "Fail"
_POINTS = {PASS: 1.0, WARN: 0.5, FAIL: 0.0}


def readiness_entity(er: EntityResult, s: Settings):
    e = er.entity
    checks = []

    def add(name, status, detail):
        checks.append({"entity": e.name, "check": name, "status": status, "detail": detail})

    diff = er.tb_debit - er.tb_credit
    add("Trial balance balances", PASS if abs(diff) < 1 else FAIL,
        f"Debits {er.tb_debit:,.0f} vs credits {er.tb_credit:,.0f}" + ("" if abs(diff) < 1 else f" (difference {diff:,.0f})"))
    missing = [f for f in R.MANDATORY_FIELDS if str(e.profile.get(f) or "").strip() == ""]
    add("Mandatory entity details", PASS if not missing else (WARN if len(missing) <= 2 else FAIL),
        "All mandatory fields complete" if not missing else "Missing: " + ", ".join(missing))
    bad = [r for r in e.tb if r.get("cat") not in R.FS_CATEGORIES]
    add("FS category mapping", PASS if not bad else FAIL,
        "All accounts mapped" if not bad else f"{len(bad)} account(s) with invalid FS category")
    noref = [r for r in e.tb if not str(r.get("ifrs") or "").strip()]
    add("IFRS reference on every account", PASS if not noref else WARN,
        "All accounts referenced" if not noref else f"{len(noref)} account(s) without IFRS reference")
    badc = [r for r in e.tb if (r.get("adj_code") or "").strip() and (r.get("adj_code") or "").strip().upper() not in R.ADJ_CODES]
    add("Valid adjustment codes", PASS if not badc else FAIL,
        "All codes valid" if not badc else f"{len(badc)} invalid code(s)")
    taxl = [r for r in e.tb if r.get("cat") == "Tax Expense" and (r.get("covered_tax") or "").strip().upper() in ("CURRENT", "DEFERRED", "WHT", "ZAKAT", "NLST")]
    untagged = [r for r in taxl if (r.get("adj_code") or "").strip().upper() != "NTE"]
    add("Tax expense tagged NTE", PASS if not untagged else WARN,
        "Tax expense lines tagged NTE" if not untagged else f"{len(untagged)} tax line(s) not tagged NTE")
    ok_sub = er.payroll > 0 and er.avg_assets > 0
    add("Payroll and asset data", PASS if ok_sub else WARN,
        "Payroll and tangible assets provided" if ok_sub else "Payroll or tangible asset data missing")
    n_py = len([p for p in e.prior_years if num(p.get("revenue")) or num(p.get("globe_income"))])
    add("Two prior years", PASS if n_py >= 2 else (WARN if n_py == 1 else FAIL), f"{n_py} prior year(s) provided")
    add("Intercompany schedule", PASS if e.intercompany else WARN,
        f"{len(e.intercompany)} transaction(s)" if e.intercompany else "No intercompany schedule")
    if e.classification == "Joint Venture":
        add("JV ownership at least 50%", PASS if e.ownership >= R.JV_MIN_OWNERSHIP else FAIL, f"Ownership {e.ownership:g}%")
    if e.classification == "Minority-Owned Constituent Entity":
        add("Minority-owned at most 30%", PASS if e.ownership <= R.MOCE_MAX_OWNERSHIP else FAIL, f"Ownership {e.ownership:g}%")
    etr = er.standalone_etr
    add("Standalone ETR below 15%", WARN if (etr is None or etr < R.MIN_RATE) else PASS,
        "No positive GloBE income" if etr is None else f"Standalone ETR {etr:.1%} - top-up tax exposure" if etr < R.MIN_RATE else f"Standalone ETR {etr:.1%}")
    return checks


def readiness_all(ers, s):
    all_checks = []
    for er in ers:
        all_checks.extend(readiness_entity(er, s))
    if not all_checks:
        return [], 0.0
    pts = sum(_POINTS[c["status"]] for c in all_checks)
    return all_checks, pts / len(all_checks) * 100.0


# ----------------------------------------------------------------------------- scope and zakat
def scope_test(group: dict, fx_unused=None):
    """Consolidated revenue >= EUR 750m in at least 2 of the 4 preceding fiscal years."""
    years = []
    fy = int(num(group.get("Fiscal Year"), 2025))
    for y in range(fy - 4, fy):
        v = group.get(f"Consolidated Revenue FY{y} (EUR m)")
        if v not in (None, ""):
            years.append((y, num(v)))
    hits = [y for y, v in years if v * 1e6 >= R.SCOPE_THRESHOLD_EUR]
    return {"years": years, "hits": len(hits), "in_scope": len(hits) >= 2 and len(years) > 0}


def zakat_comparison(entities, s: Settings):
    base = compute_all(entities, replace(s, zakat_nlst_covered=False))
    sens = compute_all(entities, replace(s, zakat_nlst_covered=True))
    return base, sens


# ----------------------------------------------------------------------------- group screening
def group_screening(jurisdictions: list, fx: float, year: int = 2025):
    """Indicative screening of every jurisdiction from the group profile (not a computation)."""
    pr, ar = R.sbie_rates(year)
    thr = R.safe_harbour_etr(year)
    out = []
    for j in jurisdictions:
        rev, pbt, tax = num(j.get("Revenue (KWD m)")), num(j.get("Profit Before Tax (KWD m)")), num(j.get("Income Tax Accrued (KWD m)"))
        pay, ta = num(j.get("Payroll (KWD m)")), num(j.get("Tangible Assets (KWD m)"))
        sbie = pay * pr + ta * ar
        etr = tax / pbt if pbt > 0 else None
        name = str(j.get("Jurisdiction"))
        qd = str(j.get("QDMTT in Force FY2025") or "").strip().lower() == "yes"
        if name == "Kuwait":
            note, topup, status = "Computed in detail from the Kuwaiti trial balances", None, "DMTT"
        elif rev * fx < R.DE_MINIMIS_REVENUE_EUR / 1e6 and pbt * fx < R.DE_MINIMIS_INCOME_EUR / 1e6:
            note, topup, status = "De minimis - outside top-up", 0.0, "Safe harbour"
        elif etr is not None and etr >= thr:
            note, topup, status = f"Simplified ETR >= {thr:.0%} - safe harbour", 0.0, "Safe harbour"
        elif pbt <= sbie:
            note, topup, status = "Routine profits - safe harbour", 0.0, "Safe harbour"
        else:
            topup = max(0.0, R.MIN_RATE - (etr or 0.0)) * max(0.0, pbt - sbie)
            status = "Exposure"
            note = "Top-up collected under local QDMTT" if qd else "No QDMTT - IIR/UTPR exposure for the group"
        out.append({"jurisdiction": name, "region": j.get("Region"), "entities": j.get("Entities"),
                    "revenue": rev, "pbt": pbt, "tax": tax, "etr": etr, "sbie": sbie, "topup": topup,
                    "qdmtt": "Yes" if qd else "No", "status": status, "note": note})
    return out
