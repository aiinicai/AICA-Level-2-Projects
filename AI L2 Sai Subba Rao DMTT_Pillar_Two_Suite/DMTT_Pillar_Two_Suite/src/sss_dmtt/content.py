"""Builds the report/screen content (sections made of blocks) from engine results.

A Section is {"id","title","blocks"}; blocks are tuples:
  ("p", text)  ("note", text)  ("kpi", [(label, value), ...])
  ("table", headers, rows)     ("chart", kind, title, labels, {series: [values]})
"""
from __future__ import annotations

from dataclasses import replace

from . import engine as E
from . import rules as R


def k(x, d=0):
    if x is None:
        return "n/a"
    return f"{x:,.{d}f}"


def pc(x, d=1):
    return "n/a" if x is None else f"{x*100:.{d}f}%"


def sec(sid, title, *blocks):
    return {"id": sid, "title": title, "blocks": list(blocks)}


SECTION_ORDER = [
    ("exec", "Executive Summary"), ("law", "DMTT Law Overview"), ("scope", "Scope & Entity Profiles"),
    ("ready", "Readiness Check"), ("globe", "GloBE Income & Adjustments"), ("taxes", "Covered Taxes"),
    ("etr", "ETR & Jurisdictional Blending"), ("sbie", "SBIE"), ("sh", "Safe Harbour Analysis"),
    ("topup", "Top-up Tax"), ("screen", "Group-wide Screening"), ("qual", "Qualitative Assessment"),
    ("impact", "Impact Assessment"), ("scen", "Scenarios"), ("zakat", "Zakat & NLST Interaction"),
    ("cal", "Compliance Calendar"), ("recs", "Recommendations & Services"),
]


class Context:
    """Everything a report needs besides the engine results."""

    def __init__(self, results, group=None, company=None, custom=None):
        self.res = results
        self.group = group              # dict from loader.load_group_profile or None
        self.company = company or {}
        self.custom = custom            # optional custom Settings for the scenario section

    @property
    def group_name(self):
        g = (self.group or {}).get("profile", {})
        return self.company.get("group_name") or g.get("Group Name") or "Group (not yet loaded)"

    @property
    def fx(self):
        return self.res.settings.fx

    @property
    def upe_loaded(self):
        return any(e.classification == "Ultimate Parent Entity" for e in self.res.entities)


# ----------------------------------------------------------------------------- sections
def s_exec(c: Context):
    r = c.res
    main = next((g for g in r.groups if g.kind == "MAIN"), None)
    blocks = [("kpi", [("Total DMTT (KWD)", k(r.total_topup)), ("Total DMTT (EUR m)", k(r.total_topup * c.fx / 1e6, 2)),
                       ("GloBE income (KWD)", k(r.total_globe_income)), ("Covered taxes (KWD)", k(r.total_covered_taxes)),
                       ("Readiness", f"{r.readiness_pct:.1f}%")])]
    txt = (f"{c.group_name} is assessed for Kuwait DMTT for fiscal {r.year} across {len(r.entities)} Kuwaiti entities "
           f"in {len(r.groups)} computation group(s). Kuwait has no covered taxes, so the Kuwaiti ETR is {pc(main.etr if main else 0)} "
           f"and top-up tax is {R.MIN_RATE:.0%} of excess profit after SBIE. Total indicative DMTT is KWD {k(r.total_topup)} "
           f"(about EUR {r.total_topup*c.fx/1e6:,.2f}m).")
    blocks.append(("p", txt))
    if not c.upe_loaded:
        blocks.append(("note", "The Ultimate Parent Entity trial balance has not been loaded. The main Kuwait blend excludes it, "
                               "so the main blend and total are incomplete until it is added."))
    rows = [[g.label, k(g.globe_income), k(g.sbie), pc(g.etr), k(g.topup_pre_sh),
             g.safe_harbour_name.split(":")[-1].strip() if g.safe_harbour_met else "None", k(g.topup)] for g in r.groups]
    blocks.append(("table", ["Group", "GloBE income", "SBIE", "ETR", "Top-up before safe harbour", "Safe harbour", "DMTT (KWD)"], rows))
    blocks.append(("chart", "bar", "DMTT by computation group (KWD)", [("Main blend" if g.kind == "MAIN" else g.label.split(" - ")[-1][:24]) for g in r.groups],
                   {"Before safe harbour": [g.topup_pre_sh for g in r.groups], "After safe harbour": [g.topup for g in r.groups]}))
    return sec("exec", "Executive Summary", *blocks)


def s_law(c):
    items = [
        ["Law", R.LAW_REF + ". VERIFY against the Decree-Law and Executive Regulations."],
        ["Effective date", "Fiscal years starting on or after 1 January 2025."],
        ["Scope", "Multinational groups with consolidated revenue of at least EUR 750m in 2 of the 4 preceding years."],
        ["Minimum rate", "15%. Top-up % = 15% less the jurisdictional ETR."],
        ["Covered taxes", "Kuwait has no covered taxes. Zakat (1%), NLST (2.5%) and KFAS are not covered taxes and stay deductible in GloBE income. VERIFY."],
        ["SBIE", "Payroll x payroll rate plus average tangible assets x tangible rate (Art. 9.2 transition rates: 2025 = 9.6% / 7.6%)."],
        ["De minimis", "Average revenue below EUR 10m and average GloBE income below EUR 1m (current and up to two prior years)."],
        ["Transitional CbCR safe harbour", "De minimis, simplified ETR (15% for 2023-24, 16% for 2025, 17% for 2026) or routine profits (PBT not above SBIE)."],
        ["Fines and penalties", "Added back only if EUR 50,000 or more."],
        ["Joint ventures", "Computed separately (Art. 6.4). Ownership at least 50%."],
        ["Minority-owned CEs", "Computed separately (Art. 5.6). Ownership at most 30%."],
    ]
    return sec("law", "DMTT Law Overview", ("table", ["Topic", "Position"], items),
               ("note", "Kuwait-specific positions are modelled from the rules file. Verify against the Decree-Law and Executive Regulations."))


def s_scope(c):
    r = c.res
    blocks = []
    if c.group:
        sc = E.scope_test(c.group["profile"])
        rows = [[f"FY{y}", k(v, 0), "Yes" if v * 1e6 >= R.SCOPE_THRESHOLD_EUR else "No"] for y, v in sc["years"]]
        blocks.append(("table", ["Year", "Consolidated revenue (EUR m)", "At least EUR 750m"], rows))
        blocks.append(("p", f"Scope test: {sc['hits']} of {len(sc['years'])} preceding years at or above EUR 750m - "
                            + ("the group is in scope." if sc["in_scope"] else "the group is not in scope on these figures.")))
    else:
        blocks.append(("note", "No group profile loaded, so the EUR 750m scope test cannot be run."))
    rows = []
    for e in r.entities:
        rows.append([e.name, e.classification, f"{e.ownership:g}%", e.profile.get("Jurisdiction", ""), e.profile.get("Principal Activity", ""),
                     e.profile.get("Number of Employees", "")])
    blocks.append(("table", ["Entity", "Classification", "Ownership", "Jurisdiction", "Principal activity", "Employees"], rows))
    return sec("scope", "Scope & Entity Profiles", *blocks)


def s_ready(c):
    r = c.res
    st = {"Pass": 0, "Warn": 0, "Fail": 0}
    for x in r.readiness:
        st[x["status"]] += 1
    rows = [[x["entity"], x["check"], x["status"], x["detail"]] for x in r.readiness]
    return sec("ready", "Readiness Check",
               ("kpi", [("Readiness score", f"{r.readiness_pct:.1f}%"), ("Pass", st["Pass"]), ("Warn", st["Warn"]), ("Fail", st["Fail"])]),
               ("p", "Score: pass = 1, warn = 0.5, fail = 0, over all applicable checks for all entities."),
               ("table", ["Entity", "Check", "Status", "Detail"], rows))


def s_globe(c):
    r = c.res
    blocks = []
    rows = [[er.entity.name, k(er.revenue), k(er.net_income), k(er.pbt), k(er.adjustments_total), k(er.globe_income_base), k(er.globe_income)]
            for er in r.entity_results]
    blocks.append(("table", ["Entity", "Revenue", "Net income", "PBT", "Adjustments", "GloBE income (base)", "GloBE income (scenario)"], rows))
    for er in r.entity_results:
        t = [[l.code, l.name, l.adj_code, l.article, f"{l.pct:g}%", k(l.adjustment), l.note] for l in er.trail]
        if t:
            blocks.append(("p", f"Audit trail - {er.entity.name}: TB account to adjustment code and OECD article to GloBE income."))
            blocks.append(("table", ["Account", "Name", "Code", "OECD article", "Adj %", "Adjustment (KWD)", "Note"], t))
    e0 = r.entity_results[0] if r.entity_results else None
    if e0:
        blocks.append(("chart", "bar", "GloBE income bridge: net income to GloBE income (KWD)", [er.entity.name.split(" K.")[0][:24] for er in r.entity_results],
                       {"Net income": [er.net_income for er in r.entity_results], "GloBE income": [er.globe_income_base for er in r.entity_results]}))
    return sec("globe", "GloBE Income & Adjustments", *blocks)


def s_taxes(c):
    r = c.res
    rows = []
    for er in r.entity_results:
        for l in er.covered_lines:
            rows.append([er.entity.name, l["code"], l["name"], l["tax"], k(l["amount"]), "Covered" if l["covered"] else "Not covered"])
    sens = "ON" if r.settings.zakat_nlst_covered else "OFF"
    return sec("taxes", "Covered Taxes",
               ("p", f"Kuwait has no covered taxes. Zakat and NLST sensitivity (treat as covered) is {sens}. KFAS is never covered. "
                     "A tax that is not covered gets no NTE add-back, so it stays deductible in GloBE income."),
               ("kpi", [("Covered taxes (KWD)", k(r.total_covered_taxes)), ("Tax expense booked (KWD)", k(sum(er.tax_expense for er in r.entity_results)))]),
               ("table", ["Entity", "Account", "Name", "Tax code", "Amount (KWD)", "Status"], rows))


def s_etr(c):
    r = c.res
    rows = []
    for g in r.groups:
        rows.append([g.label, k(g.globe_income), k(g.covered_taxes + g.extra_tax), pc(g.etr), pc(g.topup_pct), k(g.topup_pre_sh)])
    ub = [[er.entity.name, k(er.globe_income), k(er.sbie), pc(er.standalone_etr), k(er.standalone_topup)] for er in r.entity_results]
    return sec("etr", "ETR & Jurisdictional Blending",
               ("p", "The main Kuwait blend combines the UPE and other CEs. Each joint venture (Art. 6.4) and each minority-owned CE (Art. 5.6) is computed on its own."),
               ("table", ["Group", "GloBE income", "Covered taxes", "ETR", "Top-up %", "Top-up before safe harbour"], rows),
               ("p", "Unblended comparison: each entity on a standalone basis."),
               ("table", ["Entity", "GloBE income", "SBIE", "Standalone ETR", "Standalone top-up"], ub),
               ("kpi", [("Unblended top-up (KWD)", k(r.total_unblended)), ("Blending benefit (KWD)", k(r.total_blending_benefit))]))


def s_sbie(c):
    r = c.res
    pr, ar = R.sbie_rates(r.year)
    rows = [[er.entity.name, k(er.payroll), f"{pr:.1%}", k(er.sbie_payroll), k(er.avg_assets), f"{ar:.1%}", k(er.sbie_assets), k(er.sbie)]
            for er in r.entity_results]
    tr = [[y, f"{a:.1%}", f"{b:.1%}"] for y, (a, b) in sorted(R.SBIE_RATES.items())] + [["After 2032", "5.0%", "5.0%"]]
    return sec("sbie", "SBIE",
               ("p", f"SBIE = payroll x payroll rate + average of opening and closing tangible assets x tangible rate (FY{r.year}: {pr:.1%} / {ar:.1%})."),
               ("table", ["Entity", "Payroll", "Rate", "Payroll carve-out", "Avg tangible assets", "Rate", "Asset carve-out", "SBIE"], rows),
               ("table", ["Fiscal year", "Payroll rate", "Tangible asset rate"], tr))


def s_sh(c):
    r = c.res
    blocks = [("p", "If any transitional CbCR safe harbour test (or the de minimis exclusion) is met, top-up tax for that group is nil.")]
    for g in r.groups:
        blocks.append(("p", f"{g.label}: " + (f"top-up is nil - {g.safe_harbour_name}" if g.safe_harbour_met else "no test met; top-up applies.")))
        blocks.append(("table", ["Test", "Result", "Evidence"], [[t[0], "Met" if t[1] else "Not met", t[2]] for t in g.tests]))
    return sec("sh", "Safe Harbour Analysis", *blocks)


def s_topup(c):
    r = c.res
    rows = []
    for g in r.groups:
        for er in g.members:
            rows.append([g.label, er.entity.name, k(max(0, er.globe_income)), k(er.topup_allocated)])
    grp = [[g.label, k(g.globe_income), k(g.sbie), k(g.excess), pc(g.topup_pct), k(g.topup_pre_sh), "Yes" if g.safe_harbour_met else "No", k(g.topup)]
           for g in r.groups]
    return sec("topup", "Top-up Tax",
               ("kpi", [("Total DMTT (KWD)", k(r.total_topup)), ("Unblended (KWD)", k(r.total_unblended)), ("Blending benefit (KWD)", k(r.total_blending_benefit))]),
               ("table", ["Group", "GloBE income", "SBIE", "Excess profit", "Top-up %", "Top-up before SH", "Safe harbour", "DMTT (KWD)"], grp),
               ("p", "Allocation of each group's top-up to its CEs in proportion to positive GloBE income."),
               ("table", ["Group", "Entity", "Positive GloBE income", "Allocated top-up"], rows),
               ("chart", "bar", "DMTT allocated by entity (KWD)", [er.entity.name.split(" K.")[0][:24] for er in r.entity_results],
                {"Allocated top-up": [er.topup_allocated for er in r.entity_results]}))


def s_screen(c):
    if not c.group:
        return sec("screen", "Group-wide Screening", ("note", "Load the group profile workbook to screen all jurisdictions."))
    rows = E.group_screening(c.group["jurisdictions"], c.fx, c.res.year)
    t = [[x["jurisdiction"], x["region"], k(x["revenue"], 2), k(x["pbt"], 2), pc(x["etr"]), k(x["sbie"], 2),
          x["qdmtt"], x["status"], k(x["topup"], 2) if x["topup"] is not None else "see Kuwait", x["note"]] for x in rows]
    expo = [x for x in rows if x["status"] == "Exposure"]
    nq = [x for x in expo if x["qdmtt"] == "No"]
    return sec("screen", "Group-wide Screening",
               ("p", "Indicative screening of every jurisdiction from the group profile (KWD m). It is not a full computation and uses accrued income tax as covered taxes."),
               ("kpi", [("Jurisdictions", len(rows)), ("Exposure", len(expo)), ("Exposure with no QDMTT", len(nq)),
                        ("Indicative top-up outside Kuwait (KWD m)", k(sum(x["topup"] or 0 for x in expo), 2))]),
               ("table", ["Jurisdiction", "Region", "Revenue", "PBT", "ETR", "SBIE", "QDMTT", "Status", "Indicative top-up", "Note"], t),
               ("chart", "bar", "Indicative top-up by jurisdiction, KWD m (exposure only)",
                [x["jurisdiction"][:14] for x in sorted(expo, key=lambda x: -(x["topup"] or 0))[:12]],
                {"Indicative top-up": [x["topup"] for x in sorted(expo, key=lambda x: -(x["topup"] or 0))[:12]]}))


def s_qual(c):
    r = c.res
    fails = [x for x in r.readiness if x["status"] == "Fail"]
    warns = [x for x in r.readiness if x["status"] == "Warn" and "ETR" not in x["check"]]
    has_ifa = any(l.adj_code == "IFA" for er in r.entity_results for l in er.trail)
    has_jv = any(g.kind == "JV" for g in r.groups)
    has_moce = any(g.kind == "MOCE" for g in r.groups)
    rows = [
        ["Data and systems", "Red" if fails else ("Amber" if warns else "Green"), f"{len(fails)} fail and {len(warns)} warn data checks across entities."],
        ["Group structure", "Amber" if (has_jv or has_moce) else "Green", "Joint venture and minority-owned CE are computed separately; confirm ownership and control evidence." if (has_jv or has_moce) else "Single blend."],
        ["Kuwait covered-tax position", "Amber", "No covered taxes assumed; Zakat/NLST sensitivity must be monitored. VERIFY against the Executive Regulations."],
        ["Intragroup financing (Art. 3.2.7)", "Amber" if has_ifa else "Green", "IFA adjustment applied to financing from a high-tax counterparty." if has_ifa else "No IFA adjustments."],
        ["IAS 12 and accounting", "Amber", "Provision for DMTT and IAS 12 disclosure at year end."],
        ["Safe harbour elections", "Amber" if any(g.safe_harbour_met for g in r.groups) else "Green", "Document the election for groups relying on a safe harbour."],
        ["Registration and filing", "Amber", "Dates for registration and return are indicative - confirm."],
        ["Transfer pricing alignment", "Amber", "DMTT is computed on IFRS profit; align intercompany pricing documentation."],
    ]
    return sec("qual", "Qualitative Assessment", ("table", ["Area", "Rating", "Comment"], rows))


def s_impact(c):
    r = c.res
    main_pbt = r.total_pbt
    gp = 0.0
    if c.group:
        gp = sum(E.num(j.get("Profit Before Tax (KWD m)")) for j in c.group["jurisdictions"]) * 1e6
    etr_after = (r.total_covered_taxes + r.total_topup) / r.total_globe_income if r.total_globe_income > 0 else None
    blocks = [("kpi", [("DMTT (KWD)", k(r.total_topup)), ("DMTT (EUR m)", k(r.total_topup * c.fx / 1e6, 2)),
                       ("Kuwait ETR before", pc((r.total_covered_taxes / r.total_globe_income) if r.total_globe_income > 0 else 0)),
                       ("Kuwait ETR after DMTT", pc(etr_after)),
                       ("DMTT as % of Kuwaiti PBT", pc(r.total_topup / main_pbt if main_pbt else None))])]
    if gp:
        blocks.append(("p", f"Against consolidated profit before tax of KWD {gp/1e6:,.1f}m (group profile), the Kuwait DMTT is {r.total_topup/gp*100:.2f}% of group PBT."))
    rows = [[g.label, k(g.topup), k(g.topup * c.fx), pc(g.topup / g.pbt if g.pbt else None)] for g in r.groups]
    blocks.append(("table", ["Group", "DMTT (KWD)", "DMTT (EUR)", "% of PBT"], rows))
    blocks.append(("p", "Cash tax: DMTT is a new cash cost payable in Kuwait. Reporting: recognise a current tax expense under IAS 12 and disclose. "
                        "Pricing and dividend planning: consider the effect on Kuwaiti entity returns."))
    return sec("impact", "Impact Assessment", *blocks)


def scenario_rows(entities, base: E.Settings, custom=None):
    out = []
    items = [(n, dict(v)) for n, v in R.PRESET_SCENARIOS.items()]
    if custom is not None:
        items.append(("Custom scenario", dict(income_pct=custom.income_pct, payroll_pct=custom.payroll_pct, assets_pct=custom.assets_pct,
                                              extra_tax=custom.extra_tax, zakat_nlst_covered=custom.zakat_nlst_covered, apply_sbie=custom.apply_sbie)))
    base_total = None
    for name, p in items:
        res = E.compute_all(entities, replace(base, **p))
        if base_total is None:
            base_total = res.total_topup
        out.append((name, p, res, res.total_topup - base_total))
    return out


def s_scen(c):
    rows_ = scenario_rows(c.res.entities, replace(c.res.settings, income_pct=100, payroll_pct=100, assets_pct=100, extra_tax=0, zakat_nlst_covered=False, apply_sbie=True), c.custom)
    rows = [[n, f"{p['income_pct']:g}%", f"{p['payroll_pct']:g}% / {p['assets_pct']:g}%", k(p["extra_tax"]), "Yes" if p["zakat_nlst_covered"] else "No",
             "Yes" if p["apply_sbie"] else "No", k(r.total_globe_income), k(r.total_sbie), k(r.total_topup), k(d)] for n, p, r, d in rows_]
    return sec("scen", "Scenarios",
               ("p", "Levers: GloBE income %, payroll %, tangible assets %, additional covered tax, Zakat and NLST as covered, apply SBIE."),
               ("table", ["Scenario", "Income", "Payroll / assets", "Extra tax", "Zakat+NLST covered", "SBIE", "GloBE income", "SBIE (KWD)", "DMTT (KWD)", "Change vs base"], rows),
               ("chart", "bar", "DMTT by scenario (KWD)", [n for n, *_ in rows_], {"DMTT": [r.total_topup for _, _, r, _ in rows_]}))


def s_zakat(c):
    s = c.res.settings
    base, sens = E.zakat_comparison(c.res.entities, replace(s, zakat_nlst_covered=False))
    rows = []
    for gb, gs in zip(base.groups, sens.groups):
        rows.append([gb.label, k(gb.globe_income), pc(gb.etr), k(gb.topup), k(gs.globe_income), pc(gs.etr), k(gs.topup), k(gs.topup - gb.topup)])
    return sec("zakat", "Zakat & NLST Interaction",
               ("p", "Base case: Zakat (1%), NLST (2.5%) and KFAS are not covered taxes and stay deductible. Sensitivity: Zakat and NLST treated as covered taxes "
                     "(NTE add-back and covered-tax credit). KFAS remains not covered. The sensitivity is off by default. VERIFY the Kuwait position."),
               ("kpi", [("Base DMTT (KWD)", k(base.total_topup)), ("Sensitivity DMTT (KWD)", k(sens.total_topup)), ("Difference (KWD)", k(sens.total_topup - base.total_topup))]),
               ("table", ["Group", "Base GloBE income", "Base ETR", "Base DMTT", "Sens. GloBE income", "Sens. ETR", "Sens. DMTT", "Change"], rows),
               ("chart", "bar", "Base case vs Zakat/NLST covered (KWD)", [("Main blend" if g.kind == "MAIN" else g.label.split(" - ")[-1][:24]) for g in base.groups],
                {"Base": [g.topup for g in base.groups], "Zakat/NLST covered": [g.topup for g in sens.groups]}))


def s_cal(c):
    rows = [[d, ev, desc, st] for d, ev, desc, st in R.COMPLIANCE_CALENDAR]
    return sec("cal", "Compliance Calendar", ("table", ["Date", "Event", "Action", "Status"], rows),
               ("note", "Dates marked indicative must be confirmed against the Executive Regulations."))


def s_recs(c):
    r = c.res
    recs = []
    if not c.upe_loaded:
        recs.append(["High", "Load the UPE trial balance so the main Kuwait blend is complete."])
    if any(x["status"] == "Fail" for x in r.readiness):
        recs.append(["High", "Fix failed readiness checks before finalising the computation."])
    if any(l.adj_code == "IFA" for er in r.entity_results for l in er.trail):
        recs.append(["High", "Review intragroup financing arrangements and counterparty tax rates (Art. 3.2.7)."])
    for g in r.groups:
        if g.safe_harbour_met:
            recs.append(["Medium", f"Document the safe harbour election for {g.label} ({g.safe_harbour_name.split(':')[-1].strip()})."])
        elif g.topup > 0:
            recs.append(["High", f"Plan the cash and provision for DMTT of KWD {k(g.topup)} in {g.label}."])
    recs += [["Medium", "Monitor Executive Regulations on the Zakat/NLST covered-tax question and re-run the sensitivity."],
             ["Medium", "Book the IAS 12 provision at year end and prepare disclosures."],
             ["Medium", "Agree registration, filing and payment dates and the designated filing entity."],
             ["Low", "Consider transfer pricing alignment for management fees and intragroup loans."]]
    svc = [["DMTT impact assessment", "Scope, SBIE and top-up quantification"], ["Readiness and data remediation", "Trial balance mapping and GloBE adjustments"],
           ["Computation and returns", "Annual computation, return and GloBE Information Return support"], ["IAS 12 and provisioning", "Provision, disclosures and audit support"],
           ["Transfer pricing", "Master File and intragroup financing review"], ["Structuring", "Safe harbour and group structure planning"]]
    return sec("recs", "Recommendations & Services", ("table", ["Priority", "Recommendation"], recs),
               ("p", f"Services available from {R.FIRM_NAME}:"), ("table", ["Service", "Scope"], svc))


BUILDERS = {"exec": s_exec, "law": s_law, "scope": s_scope, "ready": s_ready, "globe": s_globe, "taxes": s_taxes, "etr": s_etr,
            "sbie": s_sbie, "sh": s_sh, "topup": s_topup, "screen": s_screen, "qual": s_qual, "impact": s_impact, "scen": s_scen,
            "zakat": s_zakat, "cal": s_cal, "recs": s_recs}


def build_section(sid, c: Context):
    return BUILDERS[sid](c)


def build_all(c: Context):
    return [build_section(sid, c) for sid, _ in SECTION_ORDER]
