# HR and Payroll Audit Copilot — Expert findings, audit queries and Word reports (anonymized data only)
import html
import math
from datetime import date, datetime, timedelta

import pandas as pd

# ======================= Regulatory & professional references =======================
CITES = {
    "A51": ("Kuwait Law No. 6 of 2010, Art. 51",
            "End-of-service indemnity: 15 days' remuneration for each of the first five years of service and one month's "
            "remuneration for each subsequent year, capped at one and a half years' remuneration in total."),
    "A55": ("Kuwait Law No. 6 of 2010, Art. 55",
            "Wage (remuneration) means basic pay plus all amounts fixed by contract or by-laws, including regular increments, "
            "allowances, grants and benefits – so allowances form part of the indemnity base."),
    "A66": ("Kuwait Law No. 6 of 2010, Art. 66",
            "Overtime requires a written order and is paid at the normal wage plus 25%; it is capped at 2 hours a day and "
            "180 hours a year, and the employer must keep an overtime register."),
    "A67": ("Kuwait Law No. 6 of 2010, Art. 67",
            "After six working days the worker is entitled to a paid weekly rest day of 24 consecutive hours; work on that day "
            "is paid at the wage plus at least 50% and a substitute rest day is granted."),
    "A80": ("Kuwait Law No. 6 of 2010, Art. 80",
            "The employer must keep a file for each worker containing the contract, civil ID copy, leave, overtime, penalties "
            "and end-of-service details – the authoritative record of employment status."),
    "A144": ("Kuwait Law No. 6 of 2010, Art. 144",
             "Labour claims may be brought up to one year after the end of the employment contract – unpaid entitlements "
             "remain a live exposure after the employee leaves."),
    "WAGE": ("Kuwait Law No. 6 of 2010, Arts. 56–57",
             "Wages are paid in Kuwaiti currency at least monthly (Art. 56) and, for employers with five or more workers, into "
             "each worker's own account at a local financial institution (Art. 57)."),
    "IAS19": ("IAS 19 Employee Benefits, paras. 67–68",
              "End-of-service indemnity is accounted for as a post-employment defined benefit obligation measured using the "
              "projected unit credit method and recognised as a liability at each reporting date."),
    "PIFSS": ("Social Security Law (Amiri Decree-Law No. 61 of 1976, as amended)",
              "Contributions for insured Kuwaiti employees are computed on their salary, so pay changes must be reflected "
              "correctly in contributions to the Public Institution for Social Security (PIFSS)."),
    "COSO": ("COSO Internal Control – Integrated Framework (2013)",
             "Principle 8 (assess fraud risk), Principle 10 (select and develop control activities) and Principle 12 "
             "(deploy control activities through policies and procedures)."),
    "GIAS": ("IIA Global Internal Audit Standards (2024)",
             "Standard 14.3 Evaluation of Findings (Principle 14, Conduct Engagement Work) and Standard 15.1 Final Engagement "
             "Communication (Principle 15, Communicate Engagement Results and Monitor Action Plans)."),
    "ISA240": ("ISA 240 (Revised)",
               "The Auditor's Responsibilities Relating to Fraud in an Audit of Financial Statements – payroll is a recognised "
               "fraud-risk area requiring professional scepticism."),
    "ACFE": ("ACFE Occupational Fraud Classification",
             "Payroll disbursement schemes include ghost employees and falsified wages."),
    "DOA": ("Entity Delegation of Authority & HR Policy",
            "Changes to pay, bank details and employee status require documented approval by an authorised signatory "
            "with segregation between initiator (maker) and approver (checker)."),
    "PDP": ("CITRA Data Privacy Protection Regulation (Resolution No. 26 of 2024)",
            "Applied as good practice: personal data are processed lawfully, minimised and protected; this audit processed "
            "only anonymized data outside the HR function."),
}

RATING = {
    "High": ("HIGH", "Significant control failure or financial exposure requiring action before payroll release.", 2, "C00000"),
    "Medium": ("MEDIUM", "Control weakness or non-compliance requiring correction within the next payroll cycle.", 5, "B45309"),
    "Low": ("LOW", "Data-quality or minor matter for verification; no immediate financial exposure identified.", 10, "1D4ED8"),
}

KB = {
    "Ghost Employee": dict(
        subject="Salary paid to employee not active in HR records", category="Fraud risk – payroll disbursement",
        to="Head of HR Operations; Payroll Manager", cc="Finance Controller; Chief Internal Auditor",
        criteria=["A80", "DOA", "ACFE", "ISA240", "COSO"],
        causes=["Termination not communicated by HR to Payroll before the payroll cut-off (no HR–Payroll leaver interface).",
                "Leaver checklist / clearance not enforcing payroll deactivation.",
                "No monthly reconciliation of the payroll register to the HR active headcount.",
                "Possible deliberate retention of a leaver on payroll (ghost-employee scheme) – cannot be excluded."],
        effect="Unauthorised salary disbursement and potential misappropriation of company funds. If unrecovered, the payment "
               "is a direct financial loss and may indicate collusion between HR and Payroll functions.",
        recs=["Place the payment on HOLD immediately and do not release it pending HR confirmation.",
              "Confirm the employment status, the last working day and the final settlement position from the personnel file.",
              "If the payment is unsupported, initiate recovery from the receiving bank account and refer to the fraud response plan.",
              "Implement an automated leaver feed from HRMS to Payroll and a mandatory monthly HR-to-payroll headcount reconciliation."],
        evidence=["Termination / resignation letter and HR clearance form with dates and approvals.",
                  "Final settlement calculation and evidence of payment (if any).",
                  "Attendance / access-card records for the payroll month.",
                  "Written explanation of why the employee remained on the active payroll, approved by the HR Manager.",
                  "Bank confirmation of the beneficiary account holder for the payment."]),
    "Duplicate Bank IBAN": dict(
        subject="Salaries of different employees credited to the same bank account", category="Fraud risk – diverted salary",
        to="Payroll Manager; Head of HR Operations", cc="Finance Controller; Treasury",
        criteria=["WAGE", "DOA", "ACFE", "COSO"],
        causes=["Bank-detail changes processed without independent verification of account ownership.",
                "No system control preventing the same IBAN from being linked to more than one employee.",
                "Possible salary diversion to an account controlled by another employee or a third party."],
        effect="Salaries may not be reaching the entitled employees, which contravenes the requirement to pay each worker into "
               "his or her own bank account and exposes the entity to fraud losses, employee claims and regulatory penalties.",
        recs=["Hold the affected payments until account ownership is confirmed by the bank.",
              "Obtain a bank-issued account ownership letter for each employee linked to the account.",
              "Review the audit trail of bank-detail changes for both employees (initiator, approver, date).",
              "Configure a uniqueness check on IBAN in the payroll system with exception approval by Finance."],
        evidence=["Bank account ownership / IBAN certificate for each employee concerned.",
                  "Bank-detail change request forms and system change logs with approver names.",
                  "Explanation for any legitimate joint-account arrangement, with written employee consent."]),
    "Unapproved Salary Spike": dict(
        subject="Salary increase without documented approval", category="Compliance – delegation of authority",
        to="Compensation & Benefits Manager; Payroll Manager", cc="HR Director; Finance Controller",
        criteria=["DOA", "PIFSS", "COSO"],
        causes=["Pay change keyed directly into payroll without an approved personnel action form.",
                "Approval obtained verbally or outside the system and not retained.",
                "Maker-checker control on master-data changes not enforced."],
        effect="Unauthorised increase in payroll cost that recurs every month until corrected; social-security contributions may "
               "be mis-stated, and the control environment over pay changes is weakened.",
        recs=["Obtain and file the approved increment / promotion document, or reverse the change and recover the excess.",
              "Confirm whether the new salary has been notified to PIFSS where the employee is an insured Kuwaiti.",
              "Enforce system workflow approval (maker-checker) for every pay change above the approved threshold."],
        evidence=["Signed salary change approval in line with the Delegation of Authority.",
                  "Revised employment contract or promotion letter.",
                  "Payroll master-data change log showing initiator and approver.",
                  "PIFSS salary update confirmation (Kuwaiti insured employees only)."]),
    "Friday OT Underpayment": dict(
        subject="Weekly rest-day (Friday) work paid below the statutory rate", category="Compliance – Kuwait Labour Law",
        to="Payroll Manager; Time & Attendance Officer", cc="HR Director; Legal Counsel",
        criteria=["A67", "A66", "A144", "COSO"],
        causes=["Rest-day hours processed at the normal-day or ordinary rate instead of the rest-day premium.",
                "Payroll rate table not updated for the statutory 50% rest-day premium.",
                "Timesheet coding does not distinguish rest-day work from ordinary overtime."],
        effect="Statutory underpayment exposes the entity to labour complaints, back-pay claims and penalties, and creates "
               "reputational risk with employees and the Public Authority for Manpower.",
        recs=["Pay the arrears identified in the next payroll and confirm the compensatory rest day was granted.",
              "Correct the rest-day rate (wage + 50%) in the payroll rate table and re-test.",
              "Review all rest-day work in the last 12 months for similar underpayments."],
        evidence=["Approved overtime request and Friday attendance / timesheet records.",
                  "Payroll calculation sheet for the overtime element.",
                  "Evidence that a substitute rest day was granted.",
                  "Arrears calculation and payment confirmation."]),
    "EOSI Accrual Gap": dict(
        subject="End-of-service indemnity provision below statutory liability", category="Financial reporting & compliance",
        to="Finance Controller; Payroll Manager", cc="Chief Financial Officer; External Auditor liaison",
        criteria=["A51", "A55", "IAS19", "COSO"],
        causes=["Provision computed on an outdated salary or incomplete remuneration base.",
                "Service period not updated from the hire date, or the post-five-year rate not applied.",
                "No periodic reconciliation of the EOSI sub-ledger to the general ledger provision."],
        effect="The EOSI liability is understated in the financial statements; on separation the entity would be required to pay "
               "the full statutory amount, creating an unprovided cash outflow and a potential audit adjustment.",
        recs=["Record a top-up journal for the shortfall after Finance review.",
              "Recompute the EOSI provision for all employees on the statutory basis and reconcile it to the general ledger.",
              "Document the remuneration base used for EOSI and obtain legal confirmation where allowances are excluded."],
        evidence=["Employee-level EOSI computation as at the period end.",
                  "General ledger EOSI provision reconciliation.",
                  "Hire date and current remuneration from the personnel file.",
                  "Approved top-up journal entry."]),
    "EOSI Data Gap": dict(
        subject="Hire date missing – EOSI liability cannot be verified", category="Data quality",
        to="HR Records Officer", cc="Payroll Manager",
        criteria=["A51", "A80", "IAS19"],
        causes=["Incomplete migration of personnel data into the payroll system.", "Mandatory field not enforced in HRMS."],
        effect="The EOSI liability for this employee cannot be validated and may be misstated.",
        recs=["Update the hire date from the signed employment contract.", "Make the hire date a mandatory field in HRMS."],
        evidence=["Signed employment contract or work permit showing the start date."]),
}


# ======================= Formatting helpers =======================
def k3(v):
    try:
        return "" if v is None or (isinstance(v, float) and math.isnan(v)) or pd.isna(v) else f"{float(v):,.3f}"
    except (TypeError, ValueError):
        return ""


def dfmt(v):
    try:
        return "" if v is None or pd.isna(v) else pd.Timestamp(v).strftime("%d-%b-%Y")
    except (TypeError, ValueError):
        return ""


def business_days(start, n):
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() not in (4, 5):  # Kuwait weekend: Friday & Saturday
            n -= 1
    return d


def esc(s):
    return html.escape(str(s))


# ======================= Agent: expert finding writer (5C format) =======================
def _condition(r, m, rules):
    a, rule = r["Alias"], r["Rule"]
    pe = f"{rules.period_end:%d-%b-%Y}"
    dept = f" ({m.get('dept')})" if m is not None and str(m.get("dept", "")).strip() else ""
    if rule == "Ghost Employee":
        txt = f"The payroll register for the period ended {pe} includes a net salary payment of KWD {k3(r['Actual (KWD)'])} to {a}{dept}. "
        if m is not None and not m.get("in_hr", True):
            return txt + ("This employee could not be matched to any record in the HR master file, so the existence of an "
                          "employment relationship could not be confirmed.")
        term = dfmt(m.get("term_date")) if m is not None else ""
        status = m.get("status", "") if m is not None else ""
        txt += f"Employee records show the status as '{status}'" + (f" with a termination date of {term}" if term else "")
        days = ""
        if m is not None and pd.notna(m.get("term_date")):
            gap = (pd.Timestamp(rules.period_end).replace(day=1) - pd.Timestamp(m.get("term_date"))).days
            days = f", {gap} days before the start of the payroll period"
        return txt + days + ". No approved re-hire, extension or final-settlement instruction was available to explain the payment."
    if rule == "Duplicate Bank IBAN":
        if "CONFIRMED" in str(r["Finding"]):
            return (f"The salary of {a}{dept} (net KWD {k3(r['Actual (KWD)'])}) is credited to a bank account that is also used for "
                    f"another employee's salary ({r['Finding'].split('shared with ')[-1].split(' (')[0]}). The match was confirmed "
                    f"locally against the full IBAN; only the masked form ({r['Finding'].split(' ')[1]}) is shown in this report.")
        return (f"The last four IBAN digits of {a}{dept} coincide with those of another employee, but the full IBANs differ "
                f"according to the local fingerprint check. The item is recorded for completeness and verification only.")
    if rule == "Unapproved Salary Spike":
        prev, cur = r["Expected (KWD)"], r["Actual (KWD)"]
        pct = (cur - prev) / prev * 100 if prev else 0
        return (f"Gross pay for {a}{dept} increased from KWD {k3(prev)} in the prior month to KWD {k3(cur)} in the period ended {pe}, "
                f"an increase of KWD {k3(cur - prev)} ({pct:.1f}%), which exceeds the audit threshold of {rules.spike_pct:.1f}%. "
                f"No approval for the change was recorded. If not corrected, the annualised cost impact is KWD {k3((cur - prev) * 12)}.")
    if rule == "Friday OT Underpayment":
        hrs = m.get("fri_hours") if m is not None else None
        basic = m.get("basic") if m is not None else None
        hourly = basic / rules.work_days / rules.hours_per_day if basic else None
        calc = (f"{hrs:g} hours × hourly rate KWD {hourly:,.3f} (basic KWD {k3(basic)} ÷ {rules.work_days} days ÷ "
                f"{rules.hours_per_day} hours) × {rules.rest_day_rate:g}" if hrs and hourly else "the statutory formula")
        return (f"{a}{dept} worked on the weekly rest day (Friday) during the period ended {pe}. The statutory amount due is "
                f"KWD {k3(r['Expected (KWD)'])}, calculated as {calc}. The amount paid was KWD {k3(r['Actual (KWD)'])}, "
                f"an underpayment of KWD {k3(r['Variance (KWD)'])}" + _ot_note(r, hrs, hourly, rules) + ".")
    if rule == "EOSI Accrual Gap":
        hire = dfmt(m.get("hire_date")) if m is not None else ""
        rem = (m.get("basic", 0) or 0) + ((m.get("allow", 0) or 0) if rules.eosi_incl_allow else 0) if m is not None else None
        yrs = None
        if m is not None and pd.notna(m.get("hire_date")):
            end = min(pd.Timestamp(rules.period_end), m.get("term_date")) if pd.notna(m.get("term_date")) else pd.Timestamp(rules.period_end)
            yrs = max((end - m.get("hire_date")).days, 0) / 365.25
        basis = "basic salary plus fixed allowances" if rules.eosi_incl_allow else "basic salary"
        extra = ""
        if rem and yrs is not None:
            first = min(yrs, 5) * 15 * rem / rules.work_days
            later = max(yrs - 5, 0) * rem
            extra = (f" The requirement comprises KWD {k3(first)} for the first {min(yrs, 5):.3f} years at 15 days per year "
                     f"(daily rate KWD {k3(rem / rules.work_days)})" + (f" and KWD {k3(later)} for the subsequent {yrs - 5:.3f} "
                     "years at one month per year" if yrs > 5 else "") + f", based on monthly remuneration of KWD {k3(rem)} ({basis}).")
            if first + later > 18 * rem + 0.0005:
                extra += f" The total is capped at 18 months' remuneration (KWD {k3(18 * rem)}) under Art. 51."
        return (f"{a}{dept}" + (f", employed since {hire}" if hire else "") + (f" ({yrs:.2f} years of service)" if yrs is not None else "")
                + f", has a statutory end-of-service indemnity liability of KWD {k3(r['Expected (KWD)'])} as at {pe}. "
                f"The provision booked is KWD {k3(r['Actual (KWD)'])}, leaving a shortfall of KWD {k3(r['Variance (KWD)'])}." + extra)
    if rule == "EOSI Data Gap":
        return f"No hire date is recorded for {a}{dept}; the booked EOSI provision of KWD {k3(r['Actual (KWD)'])} cannot be validated."
    return str(r["Finding"])


def _ot_note(r, hrs, hourly, rules):
    paid = r["Actual (KWD)"]
    if paid is None or pd.isna(paid) or not paid:
        return "; no rest-day payment was made"
    if hrs and hourly and abs(float(paid) - hrs * hourly) <= max(rules.ot_tol, 0.005):
        return ", consistent with payment at the ordinary rate instead of the rest-day premium"
    return ""


def build_findings(exc, masked=None, rules=None, issued=None):
    issued = issued or date.today()
    idx = {} if masked is None else {row["alias"]: row for _, row in masked.iterrows()}
    out = []
    for _, r in exc.iterrows():
        kb = KB.get(r["Rule"], {})
        m = idx.get(r["Alias"])
        sev = r["Severity"] if r["Severity"] in RATING else "Low"
        if r["Rule"] == "Duplicate Bank IBAN" and sev == "Low":
            kb = {**kb, "recs": ["Confirm with the bank that the two accounts are different; no further action if confirmed."],
                  "effect": "No exposure identified; recorded to evidence that the possible match was considered."}
        out.append(dict(
            ref=r["Ref"], alias=r["Alias"], dept=str(r.get("Department", "") or ""), rule=r["Rule"], severity=sev,
            subject=kb.get("subject", r["Rule"]), category=kb.get("category", ""), to=kb.get("to", "HR & Finance"),
            cc=kb.get("cc", ""), condition=_condition(r, m, rules) if rules else str(r["Finding"]),
            criteria=[CITES[c] for c in kb.get("criteria", [])], causes=kb.get("causes", []), effect=kb.get("effect", ""),
            recs=kb.get("recs", []), evidence=kb.get("evidence", []), due=business_days(issued, RATING[sev][2]),
            expected=r["Expected (KWD)"], actual=r["Actual (KWD)"], variance=r["Variance (KWD)"], basis=r["Reference"],
            net=None if m is None or pd.isna(m.get("net")) else float(m.get("net"))))
    return out


def opinion(findings, signoff=None):
    hi = sum(f["severity"] == "High" for f in findings)
    md = sum(f["severity"] == "Medium" for f in findings)
    if hi:
        return ("Unsatisfactory", f"{hi} high-rated finding(s) indicate significant weaknesses in payroll controls that must be "
                                  "resolved before the payroll is released.")
    if md:
        return ("Needs Improvement", f"{md} medium-rated finding(s) require correction within the next payroll cycle.")
    return ("Satisfactory", "No significant exceptions were identified by the automated tests performed.")


# ======================= Formal audit queries (plain text) =======================
def queries_text(findings, ctx):
    L = [f"FORMAL AUDIT QUERIES – PAYROLL FOR THE PERIOD ENDED {ctx['period_end']:%d %B %Y}".upper(),
         f"Organization: {ctx.get('org') or 'Not specified'}",
         f"Issued by: {ctx.get('prepared_by') or 'Internal Audit'}   |   Date issued: {ctx.get('issued', date.today()):%d %B %Y}",
         "Classification: CONFIDENTIAL – anonymized (aliases only; identities held by authorized HR under an offline key)", ""]
    if not findings:
        return "\n".join(L + ["No exceptions were identified. No audit queries are required for this period."])
    for f in findings:
        L += ["=" * 64,
              f"AUDIT QUERY {f['ref']}   |   RATING: {RATING[f['severity']][0]}   |   RESPONSE DUE: {f['due']:%d %B %Y}",
              f"To: {f['to']}", f"Cc: {f['cc']}", f"Subject: {f['subject']} – {f['alias']}", "",
              "1. Observation (Condition)", f"   {f['condition']}", "", "2. Criteria (Laws, Regulations & Policy)"]
        L += [f"   • {c[0]} – {c[1]}" for c in f["criteria"]]
        L += ["", "3. Risk and Potential Impact (Effect)", f"   {f['effect']}", "", "4. Possible Root Causes (Cause)"]
        L += [f"   • {c}" for c in f["causes"]]
        L += ["", "5. Information and Evidence Requested"]
        L += [f"   ({chr(97 + i)}) {e}" for i, e in enumerate(f["evidence"])]
        L += ["", "6. Recommended Action"]
        L += [f"   • {r}" for r in f["recs"]]
        if f["variance"] is not None and not pd.isna(f["variance"]):
            L += ["", f"   Amount under query: KWD {k3(f['variance'])}"]
        L += ["", f"Please provide a written response with supporting evidence by {f['due']:%d %B %Y}. "
                  "Unresolved high-rated items will be reported to the Audit Committee.", ""]
    hi = sum(f["severity"] == "High" for f in findings)
    tot = sum(float(f["variance"]) for f in findings if f["variance"] is not None and not pd.isna(f["variance"]))
    L += ["=" * 64, "SUMMARY",
          f"{len(findings)} audit queries issued ({hi} high-rated) with KWD {tot:,.3f} under query. Overall assessment: "
          f"{opinion(findings)[0]}. Payroll should not be released until all high-rated queries are resolved and signed off by "
          "an authorized HR officer.", "", "Internal Audit"]
    return "\n".join(L)


# ======================= HTML (on-screen preview) =======================
CSS = ("body{font-family:'Segoe UI';color:#1F2937;font-size:10pt} h1{color:#111936;font-size:17pt;margin:0} "
       "h2{color:#4F46E5;font-size:13pt;margin-top:18px} h3{color:#111936;font-size:11pt;margin:14px 0 4px} "
       "table{border-collapse:collapse} td,th{border:1px solid #E3E8F2;padding:5px 8px;font-size:9pt} "
       "th{background:#4F46E5;color:white;text-align:left} .muted{color:#6B7280} .lab{color:#4F46E5;font-weight:700}")
SEV_HTML = {"High": "#DC2626", "Medium": "#B45309", "Low": "#1D4ED8"}


def finding_html(f):
    lis = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)
    crit = "".join(f"<li><b>{esc(c[0])}</b> – {esc(c[1])}</li>" for c in f["criteria"])
    return (f"<style>{CSS}</style><h3>{esc(f['ref'])} · {esc(f['subject'])} – {esc(f['alias'])}</h3>"
            f"<p><span style='color:white;background:{SEV_HTML[f['severity']]};padding:2px 8px'>&nbsp;{RATING[f['severity']][0]}&nbsp;</span>"
            f" &nbsp;<span class='muted'>{esc(f['category'])} · To: {esc(f['to'])} · Due {f['due']:%d %b %Y}</span></p>"
            f"<p><span class='lab'>Condition.</span> {esc(f['condition'])}</p><p class='lab'>Criteria</p><ul>{crit}</ul>"
            f"<p><span class='lab'>Effect.</span> {esc(f['effect'])}</p><p class='lab'>Cause</p><ul>{lis(f['causes'])}</ul>"
            f"<p class='lab'>Recommendation</p><ul>{lis(f['recs'])}</ul><p class='lab'>Evidence requested</p><ul>{lis(f['evidence'])}</ul>")


def report_html(findings, ctx, signoff=None):
    op, why = opinion(findings)
    tot = sum(float(f["variance"]) for f in findings if f["variance"] is not None and not pd.isna(f["variance"]))
    kind = "FINAL REPORT – after human sign-off" if signoff is not None else "DRAFT REPORT – for management response"
    rows = "".join(f"<tr><td>{esc(f['ref'])}</td><td>{esc(f['subject'])}</td><td>{esc(f['alias'])}</td>"
                   f"<td style='color:{SEV_HTML[f['severity']]};font-weight:700'>{f['severity']}</td><td align='right'>{k3(f['variance'])}</td>"
                   + (f"<td>{esc(signoff.get(f['ref'], ('', ''))[0])}</td>" if signoff is not None else f"<td>{f['due']:%d-%b-%Y}</td>")
                   + "</tr>" for f in findings)
    last = "Decision" if signoff is not None else "Due"
    h = (f"<style>{CSS}</style><p class='muted'>{esc(kind)}</p><h1>Payroll Audit Report</h1>"
         f"<p class='muted'>{esc(ctx.get('org') or 'Organization')} · Period ended {ctx['period_end']:%d %B %Y} · "
         f"{ctx.get('population', 0)} employees audited</p>"
         f"<h2>Executive summary</h2><p><b>Overall assessment: {esc(op)}.</b> {esc(why)} "
         f"{len(findings)} exception(s) were raised with KWD {tot:,.3f} under query.</p>")
    if signoff is not None:
        h += f"<p><b>Payroll release:</b> {esc(ctx.get('released') or 'Not approved')}</p>"
    h += (f"<h2>Summary of findings</h2><table width='100%'><tr><th>Ref</th><th>Finding</th><th>Alias</th><th>Rating</th>"
          f"<th>KWD</th><th>{last}</th></tr>{rows}</table><h2>Detailed findings</h2>")
    for f in findings:
        h += finding_html(f)
        if signoff is not None and f["ref"] in signoff:
            d, c = signoff[f["ref"]]
            h += f"<p><span class='lab'>HR decision:</span> {esc(d)}" + (f" – {esc(c)}" if c else "") + "</p>"
    return h


# ======================= Word report (python-docx) =======================
def export_docx(path, findings, ctx, signoff=None, queries=""):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, Cm, RGBColor

    final = signoff is not None
    NAVY, INDIGO, GREY = RGBColor(0x11, 0x19, 0x36), RGBColor(0x4F, 0x46, 0xE5), RGBColor(0x6B, 0x72, 0x80)
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)

    def set_font(style, name, size, color=None, bold=None):
        style.font.name, style.font.size = name, Pt(size)
        style.element.rPr.rFonts.set(qn("w:eastAsia"), name)
        if color is not None:
            style.font.color.rgb = color
        if bold is not None:
            style.font.bold = bold

    st = doc.styles
    set_font(st["Normal"], "Calibri", 10.5)
    st["Normal"].paragraph_format.space_after = Pt(6)
    st["Normal"].paragraph_format.line_spacing = 1.12
    for name, size, col in (("Title", 26, NAVY), ("Heading 1", 15, INDIGO), ("Heading 2", 12, NAVY), ("Heading 3", 11, INDIGO)):
        set_font(st[name], "Calibri", size, col, True)
        st[name].paragraph_format.space_before = Pt(14 if name != "Heading 3" else 8)
        st[name].paragraph_format.space_after = Pt(6 if name != "Title" else 4)
        st[name].paragraph_format.keep_with_next = True
    set_font(st["List Bullet"], "Calibri", 10.5)

    def shade(cell, hexcol):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"), shd.set(qn("w:color"), "auto"), shd.set(qn("w:fill"), hexcol)
        tcPr.append(shd)

    def borders(table, color="D9DEEA"):
        tblPr = table._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{edge}")
            e.set(qn("w:val"), "single"), e.set(qn("w:sz"), "4"), e.set(qn("w:space"), "0"), e.set(qn("w:color"), color)
            b.append(e)
        tblPr.insert_element_before(b, "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption", "w:tblDescription")

    def para(text="", bold=False, color=None, size=None, italic=False, align=None, style=None, after=None):
        p = doc.add_paragraph(style=style)
        if text:
            r = p.add_run(text)
            r.bold, r.italic = bold, italic
            if color is not None:
                r.font.color.rgb = color
            if size:
                r.font.size = Pt(size)
        if align is not None:
            p.alignment = align
        if after is not None:
            p.paragraph_format.space_after = Pt(after)
        return p

    def labelled(label, text):
        p = doc.add_paragraph()
        r = p.add_run(label + " ")
        r.bold, r.font.color.rgb = True, INDIGO
        p.add_run(text)
        return p

    def bullets(items):
        for it in items:
            doc.add_paragraph(str(it), style="List Bullet")

    def table(header, rows, widths, head_fill="4F46E5", zebra=True, bold_first=False, font=9.5):
        t = doc.add_table(rows=1, cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        borders(t)
        for i, h in enumerate(header):
            c = t.rows[0].cells[i]
            c.text = ""
            run = c.paragraphs[0].add_run(str(h))
            run.bold, run.font.size, run.font.color.rgb = True, Pt(font), RGBColor(0xFF, 0xFF, 0xFF)
            shade(c, head_fill)
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run("" if v is None else str(v))
                run.font.size = Pt(font)
                run.bold = bold_first and i == 0
                if zebra and ri % 2:
                    shade(cells[i], "F5F7FC")
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
            trPr = row._tr.get_or_add_trPr()
            cant = OxmlElement("w:cantSplit")
            trPr.append(cant)
        hdr = t.rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")
        hdr.append(th)
        doc.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def field(p, instr):
        r = p.add_run()
        for kind, txt in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
            if kind:
                fc = OxmlElement("w:fldChar")
                fc.set(qn("w:fldCharType"), kind)
                r._r.append(fc)
            elif txt == instr:
                it = OxmlElement("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = f" {instr} "
                r._r.append(it)
            else:
                t = OxmlElement("w:t")
                t.text = txt
                r._r.append(t)
        return r

    org = ctx.get("org") or "Organization"
    pe = ctx["period_end"]
    op, why = opinion(findings)
    tot = sum(float(f["variance"]) for f in findings if f["variance"] is not None and not pd.isna(f["variance"]))
    hi = sum(f["severity"] == "High" for f in findings)
    md = sum(f["severity"] == "Medium" for f in findings)
    lo = sum(f["severity"] == "Low" for f in findings)
    ref = f"IA-PAY-{pe:%Y%m}-{'F' if final else 'D'}"
    kind = "Final Audit Report" if final else "Draft Audit Report – for Management Response"

    # ---------- header / footer ----------
    hp = sec.header.paragraphs[0]
    hr = hp.add_run(f"{org}  |  Payroll Audit – {pe:%B %Y}  |  CONFIDENTIAL – Anonymized")
    hr.font.size, hr.font.color.rgb = Pt(8.5), GREY
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for t in ("Report ref " + ref + "   ·   Page ", None, " of ", None):
        if t is None:
            field(fp, "PAGE" if fp.text.endswith("Page ") else "NUMPAGES").font.size = Pt(8.5)
        else:
            rr = fp.add_run(t)
            rr.font.size, rr.font.color.rgb = Pt(8.5), GREY

    # ---------- cover ----------
    para("INTERNAL AUDIT", bold=True, color=INDIGO, size=11, after=2)
    doc.add_paragraph(f"Payroll Audit Report", style="Title")
    para(kind, color=GREY, size=13, after=18)
    para(f"Payroll for the period ended {pe:%d %B %Y}", bold=True, color=NAVY, size=12, after=18)
    table(["Item", "Detail"], [
        ["Organization", org], ["Report reference", ref], ["Report status", "FINAL" if final else "DRAFT"],
        ["Period audited", f"{pe.replace(day=1):%d %B %Y} – {pe:%d %B %Y}"], ["Employees audited", ctx.get("population", "")],
        ["Prepared by", ctx.get("prepared_by") or "Internal Audit"],
        ["HR sign-off officer", ctx.get("officer") or ("Pending" if not final else "")],
        ["Date of report", f"{ctx.get('issued', date.today()):%d %B %Y}"],
        ["Classification", "Confidential – contains anonymized data only (aliases, hashed Civil IDs, masked IBANs)"],
        ["Distribution", "HR Director; Finance Controller; Payroll Manager; Chief Internal Auditor; Audit Committee (summary)"],
    ], [4.5, 12.1], bold_first=True)
    para("This report was produced with the HR and Payroll Audit Copilot. All employee data were anonymized on the audit "
         "workstation before analysis. Identities can be restored only by authorized HR officers using the offline "
         "encrypted key.", italic=True, color=GREY, size=9)

    # ---------- contents ----------
    doc.add_paragraph("Contents", style="Heading 1").paragraph_format.page_break_before = True
    sections = ["1. Executive Summary", "2. Background, Objectives and Scope", "3. Methodology and Privacy-by-Design Approach",
                "4. Regulatory and Control Framework", "5. Summary of Findings", "6. Detailed Findings and Audit Queries"]
    sections += (["7. Human-in-the-Loop Sign-Off and Payroll Release", "8. Overall Conclusion", "9. Limitations and Data Privacy"]
                 if final else ["7. Next Steps and Management Response", "8. Limitations and Data Privacy"])
    sections += ["Appendix A – Calculation Methodology", "Appendix B – Rating Definitions"] + (["Appendix C – Audit Queries as Issued"] if queries else [])
    for s in sections:
        para(s, after=2)

    # ---------- 1 executive summary ----------
    doc.add_paragraph("1. Executive Summary", style="Heading 1").paragraph_format.page_break_before = True
    t = doc.add_table(rows=1, cols=1)
    borders(t, "C7D2FE")
    c = t.rows[0].cells[0]
    shade(c, "EEF2FF")
    c.text = ""
    r = c.paragraphs[0].add_run(f"Overall assessment: {op}")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), NAVY
    c.add_paragraph(why)
    doc.add_paragraph()
    para(f"Internal Audit performed an automated, rules-based review of the payroll for the period ended {pe:%d %B %Y} covering "
         f"{ctx.get('population', 0)} employees. The review tested five risk areas: ghost employees, duplicate bank accounts, "
         f"unapproved salary changes, rest-day (Friday) overtime under Kuwait Labour Law, and end-of-service indemnity (EOSI) "
         f"accruals. {len(findings)} exception(s) were identified – {hi} high, {md} medium and {lo} low – with a total of "
         f"KWD {tot:,.3f} under query.")
    if final:
        para(f"Following review by the authorized HR officer, the payroll release status is: {ctx.get('released') or 'NOT APPROVED'}.", bold=True)
    doc.add_paragraph("Key figures", style="Heading 3")
    by_rule = {}
    for f in findings:
        n, k = by_rule.get(f["rule"], (0, 0.0))
        v = 0.0 if f["variance"] is None or pd.isna(f["variance"]) else float(f["variance"])
        by_rule[f["rule"]] = (n + 1, k + v)
    table(["Test area", "Exceptions", "KWD under query"],
          [[k, n, f"{v:,.3f}"] for k, (n, v) in by_rule.items()] + [["Total", len(findings), f"{tot:,.3f}"]],
          [9.0, 3.2, 4.4])
    if findings:
        doc.add_paragraph("Most significant matters", style="Heading 3")
        bullets([f"{f['ref']} ({f['severity']}): {f['subject']} – {f['alias']}" + (f", KWD {k3(f['variance'])}" if k3(f['variance']) else "")
                 for f in findings if f["severity"] == "High"] or ["No high-rated matters were identified."])

    # ---------- 2 background ----------
    doc.add_paragraph("2. Background, Objectives and Scope", style="Heading 1")
    para("Each month the payroll register is verified against HR records before salaries are released. Payroll data contain "
         "highly sensitive personal information (names, Civil IDs, salaries and bank IBANs). To enable automated and "
         "AI-assisted review without exposing personal data, the audit applied a privacy-by-design workflow.")
    doc.add_paragraph("Objectives", style="Heading 3")
    bullets(["Confirm that salaries are paid only to genuine, active employees.",
             "Confirm that each employee is paid into his or her own bank account.",
             "Confirm that salary changes are supported by documented, authorised approval.",
             "Confirm compliance of rest-day overtime with Kuwait Labour Law No. 6 of 2010.",
             "Confirm that end-of-service indemnity is accrued in line with Article 51 and IAS 19."])
    doc.add_paragraph("Scope", style="Heading 3")
    para(f"Population: {ctx.get('population', 0)} employees in the payroll register for {pe:%B %Y}"
         + (", reconciled to the HR master file." if ctx.get("hr_loaded") else ".")
         + " All amounts are in Kuwaiti Dinars (KWD) to three decimal places. Out of scope: payroll tax and expatriate "
           "levies, leave balances, and the IT general controls of the payroll system.")

    # ---------- 3 methodology ----------
    doc.add_paragraph("3. Methodology and Privacy-by-Design Approach", style="Heading 1")
    table(["Step", "Procedure", "Control over personal data"], [
        ["1. Data intake", "Payroll register and HR master loaded on the audit workstation.", "Raw files never leave the workstation."],
        ["2. Anonymization", "Names replaced by aliases; Civil IDs hashed with salted SHA-256; IBANs masked to the last four digits.",
         "Re-identification key encrypted (PBKDF2-SHA256 / Fernet) and held offline by authorized HR."],
        ["3. Deterministic testing", "Five rule-based tests executed in Python on anonymized data.", "Repeatable, explainable results."],
        ["4. Query drafting", "Formal audit queries drafted from the anonymized exceptions" + (" with AI assistance." if ctx.get("ai_used") else "."),
         "Automated PII guard blocks any text containing names, Civil IDs or IBANs."],
        ["5. Human sign-off", "Authorized HR officer reviews each exception and decides before release.", "Identities revealed on screen only."],
    ], [3.0, 7.4, 6.2])
    doc.add_paragraph("Audit parameters", style="Heading 3")
    table(["Parameter", "Value"], [[k, v] for k, v in ctx.get("params", {}).items()], [7.0, 9.6], bold_first=True)

    # ---------- 4 framework ----------
    doc.add_paragraph("4. Regulatory and Control Framework", style="Heading 1")
    para("Findings are evaluated against the following laws, regulations, standards and internal policies. Legal references "
         "summarise the relevant requirement and should be confirmed with Legal Counsel before any disciplinary or legal action.",
         italic=True, color=GREY, size=9.5)
    used = []
    for f in findings:
        for c in f["criteria"]:
            if c not in used:
                used.append(c)
    for key in ("GIAS", "PDP"):
        if CITES[key] not in used:
            used.append(CITES[key])
    table(["Reference", "Requirement"], [[c[0], c[1]] for c in used], [5.4, 11.2], bold_first=True)

    # ---------- 5 summary ----------
    doc.add_paragraph("5. Summary of Findings", style="Heading 1")
    if findings:
        hdr = ["Ref", "Finding", "Alias", "Rating", "KWD", "Owner", "Decision" if final else "Due"]
        rows = [[f["ref"], f["subject"], f["alias"], f["severity"], k3(f["variance"]) or "–", f["to"].split(";")[0],
                 (signoff.get(f["ref"], ("Pending", ""))[0] if final else f"{f['due']:%d-%b-%Y}")] for f in findings]
        t = table(hdr, rows, [1.6, 4.6, 2.0, 1.6, 2.0, 2.8, 2.0], font=8.5)
        for i, f in enumerate(findings, start=1):
            run = t.rows[i].cells[3].paragraphs[0].runs[0]
            run.bold, run.font.color.rgb = True, RGBColor.from_string(RATING[f["severity"]][3])
    else:
        para("No exceptions were identified.")

    # ---------- 6 detailed findings ----------
    doc.add_paragraph("6. Detailed Findings and Audit Queries", style="Heading 1")
    if not findings:
        para("Not applicable – no exceptions.")
    for f in findings:
        doc.add_paragraph(f"{f['ref']} – {f['subject']} ({f['alias']})", style="Heading 2")
        t = table(["Rating", "Category", "Addressed to", "Response due"],
                  [[RATING[f["severity"]][0], f["category"], f["to"], f"{f['due']:%d %B %Y}"]], [2.4, 4.6, 6.0, 3.6], zebra=False, font=9)
        run = t.rows[1].cells[0].paragraphs[0].runs[0]
        run.bold, run.font.color.rgb = True, RGBColor.from_string(RATING[f["severity"]][3])
        labelled("Condition.", f["condition"])
        doc.add_paragraph("Criteria", style="Heading 3")
        for c in f["criteria"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(c[0] + " – ").bold = True
            p.add_run(c[1])
        doc.add_paragraph("Cause", style="Heading 3")
        bullets(f["causes"])
        doc.add_paragraph("Effect", style="Heading 3")
        para(f["effect"])
        if k3(f["variance"]):
            labelled("Amount under query:", f"KWD {k3(f['variance'])}"
                     + (f" (expected KWD {k3(f['expected'])}; actual KWD {k3(f['actual'])})" if k3(f["expected"]) else ""))
        doc.add_paragraph("Recommendation", style="Heading 3")
        bullets(f["recs"])
        doc.add_paragraph("Information and evidence requested", style="Heading 3")
        for i, e in enumerate(f["evidence"]):
            para(f"({chr(97 + i)}) {e}", after=2)
        doc.add_paragraph("Management response", style="Heading 3")
        if final:
            d, cmt = signoff.get(f["ref"], ("Pending", ""))
            table(["HR decision", "Reviewer comment", "Status"],
                  [[d, cmt or "–", "Closed" if d.startswith("Cleared") else "Open – action required"]], [4.2, 8.4, 4.0], zebra=False, font=9)
        else:
            table(["Agreed action", "Owner", "Target date"], [["", "", ""], ["", "", ""]], [9.0, 4.0, 3.6], zebra=False, font=9)

    # ---------- 7 sign-off / next steps ----------
    n = 7
    if final:
        doc.add_paragraph(f"{n}. Human-in-the-Loop Sign-Off and Payroll Release", style="Heading 1")
        para(f"The authorized HR officer ({ctx.get('officer') or 'not recorded'}) reviewed every exception using the offline "
             "re-identification key and recorded the decisions below. Identities were displayed on screen only and are not "
             "included in this report.")
        counts = {}
        held = {}
        for f in findings:
            d = signoff.get(f["ref"], ("Pending", ""))[0]
            counts[d] = counts.get(d, 0) + 1
            if d == "Hold payment":
                held[f["alias"]] = f.get("net") or 0.0
        held_kwd = sum(held.values())
        table(["Decision", "Number of exceptions"], [[k, v] for k, v in counts.items()] or [["–", 0]], [10.0, 6.6], bold_first=True)
        labelled("Release status:", ctx.get("released") or "NOT APPROVED – pending human sign-off")
        if held_kwd:
            labelled("Salaries on hold:", f"KWD {held_kwd:,.3f} net pay for {len(held)} employee(s) ({', '.join(sorted(held))}) "
                     "withheld pending resolution of the related audit queries.")
        elif held:
            labelled("Salaries on hold:", f"{len(held)} employee(s) ({', '.join(sorted(held))}) pending resolution of the related audit queries.")
        open_items = [f for f in findings if not signoff.get(f["ref"], ("Pending", ""))[0].startswith("Cleared")]
        doc.add_paragraph("Outstanding actions", style="Heading 3")
        bullets([f"{f['ref']} – {f['subject']} ({f['alias']}): {signoff.get(f['ref'], ('Pending', ''))[0]}; owner {f['to'].split(';')[0]}; "
                 f"due {f['due']:%d %b %Y}" for f in open_items] or ["None – all exceptions cleared."])
        n += 1
        doc.add_paragraph(f"{n}. Overall Conclusion", style="Heading 1")
        cleared = sum(signoff.get(f["ref"], ("", ""))[0].startswith("Cleared") for f in findings)
        para(f"Based on the procedures performed, the payroll control environment for {pe:%B %Y} is assessed as {op}. "
             f"{cleared} of {len(findings)} exceptions were cleared as valid by HR, and {len(open_items)} remain open with "
             "agreed actions. Internal Audit will follow up open items in the next payroll cycle and report unresolved "
             "high-rated matters to the Audit Committee in line with the IIA Global Internal Audit Standards (Principle 15).")
    else:
        doc.add_paragraph(f"{n}. Next Steps and Management Response", style="Heading 1")
        bullets(["Management to provide written responses and evidence for each audit query by the due date shown.",
                 "High-rated items must be resolved, or the related payments held, before the payroll is released.",
                 "The authorized HR officer will record a decision for each exception in the sign-off step.",
                 "Internal Audit will issue the final report after sign-off, including the release decision."])
    n += 1
    doc.add_paragraph(f"{n}. Limitations and Data Privacy", style="Heading 1")
    bullets(["The review is based on the data files provided; Internal Audit did not test the completeness of the source systems.",
             "Automated tests identify exceptions for investigation; they do not by themselves prove error or fraud.",
             "Legal references are summaries for audit purposes and do not constitute legal advice.",
             "No personal data (names, Civil IDs, full IBANs) are contained in this report; aliases can be mapped back only with "
             "the offline encrypted key held by authorized HR officers."])

    # ---------- sign-off block ----------
    doc.add_paragraph("Report approval", style="Heading 2")
    table(["Role", "Name", "Signature", "Date"], [
        ["Prepared by (Internal Audit)", ctx.get("prepared_by") or "", "", f"{ctx.get('issued', date.today()):%d-%b-%Y}"],
        ["Reviewed by (Chief Internal Auditor)", "", "", ""],
        ["HR sign-off officer", ctx.get("officer") or "", "", ctx.get("signed_on", "") if final else ""],
    ], [5.2, 4.6, 3.8, 3.0], zebra=False, bold_first=True)

    # ---------- appendices ----------
    doc.add_paragraph("Appendix A – Calculation Methodology", style="Heading 1").paragraph_format.page_break_before = True
    p = ctx.get("rules")
    wd = getattr(p, "work_days", 26)
    hd = getattr(p, "hours_per_day", 8)
    table(["Test", "Rule applied"], [
        ["Ghost employee", "Net pay > 0 where the employee is absent from the HR master, or has a terminated/resigned status, "
                           "or a termination date before the first day of the payroll period."],
        ["Duplicate bank IBAN", "Employees grouped by the last four IBAN digits; a match is CONFIRMED only when a locally computed "
                                "keyed fingerprint of the full IBAN also matches. Unconfirmed matches are rated Low."],
        ["Unapproved salary spike", f"(Current gross − prior gross) ÷ prior gross > {getattr(p, 'spike_pct', 10):.1f}% with no "
                                    "approval flag. Rated High above 25%."],
        ["Rest-day (Friday) work", f"Hourly rate = basic pay ÷ {wd} working days ÷ {hd} hours (basic-pay basis: a conservative audit simplification – Art. 67 refers to the full wage, so the statutory amount may be higher); amount due = rest-day hours × hourly rate × "
                            f"{getattr(p, 'rest_day_rate', 1.5):g} (Art. 67)."],
        ["EOSI accrual", f"Daily rate = monthly remuneration ÷ {wd}; first five years × 15 days; each later year × one month's "
                         "remuneration; total capped at 18 months (Art. 51). Shortfall above tolerance is reported."],
    ], [4.2, 12.4], bold_first=True)
    doc.add_paragraph("Appendix B – Rating Definitions", style="Heading 1")
    table(["Rating", "Definition", "Response time"],
          [[v[0], v[1], f"{v[2]} business days (Sunday–Thursday)"] for v in RATING.values()], [2.6, 10.0, 4.0], bold_first=True)
    if queries:
        doc.add_paragraph("Appendix C – Audit Queries as Issued", style="Heading 1")
        para("Text of the audit queries as issued from the application" + (" (drafted with AI assistance on anonymized data and "
             "reviewed by Internal Audit)." if ctx.get("ai_used") else "."), italic=True, color=GREY, size=9.5)
        for line in queries.splitlines():
            if set(line.strip()) == {"="}:
                continue
            pp = para(line, size=9.5, after=1)
            if line.startswith("AUDIT QUERY") or line.isupper():
                pp.runs[0].bold = True if pp.runs else None
    doc.core_properties.title = f"Payroll Audit Report – {pe:%B %Y}"
    doc.core_properties.subject = kind
    doc.core_properties.author = ctx.get("prepared_by") or "Internal Audit"
    doc.save(path)
    return path
