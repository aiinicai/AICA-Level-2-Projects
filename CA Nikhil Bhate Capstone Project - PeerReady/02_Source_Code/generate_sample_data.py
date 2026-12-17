"""
Generates the SYNTHETIC demonstration data set for PeerReady.

Every name, client and figure is fictional and marked SAMPLE. No real
practice-unit or client data is used (ICAI rule for AICA projects).

Gaps are seeded deliberately; every seeded gap is listed in answer_key.xlsx so
the app's output can be tested against a known answer.

Run:  python generate_sample_data.py
"""
from __future__ import annotations

import datetime as dt
import random
from pathlib import Path

import pandas as pd
import yaml
from docx import Document
from docx.shared import Pt

OUT = Path(__file__).parent / "sample_data" / "Demo_Ledgerwise_and_Co"
D = dt.date
random.seed(42)

FIRM = "Ledgerwise & Co. (SAMPLE – fictional practice unit)"
PARTNERS = {
    "P1": "CA Anil Verma (SAMPLE)",
    "P2": "CA Bhavna Iyer (SAMPLE)",
    "P3": "CA Chirag Nair (SAMPLE)",
}

# --------------------------------------------------------------------------
# Staff register
# --------------------------------------------------------------------------
STAFF = [
    # name, role, qualified, cpe {fy: hrs}, declarations {fy: date or None}, last perf review
    ("CA Anil Verma (SAMPLE)", "Partner", "Y", {"2022-23": 42, "2023-24": 40, "2024-25": 38},
     {"2022-23": D(2022, 4, 4), "2023-24": D(2023, 4, 3), "2024-25": D(2024, 4, 2)}, D(2024, 4, 20)),
    ("CA Bhavna Iyer (SAMPLE)", "Partner", "Y", {"2022-23": 36, "2023-24": 44, "2024-25": 30},
     {"2022-23": D(2022, 4, 4), "2023-24": D(2023, 4, 3), "2024-25": D(2024, 4, 2)}, D(2024, 4, 20)),
    ("CA Chirag Nair (SAMPLE)", "Partner", "Y", {"2022-23": 25, "2023-24": 28, "2024-25": 33},
     {"2022-23": D(2022, 4, 5), "2023-24": D(2023, 4, 4), "2024-25": D(2024, 4, 3)}, D(2024, 4, 20)),
    ("CA Sanjay Rao (SAMPLE)", "Manager", "Y", {"2022-23": 24, "2023-24": 15, "2024-25": 22},   # GAP: CPE FY23-24
     {"2022-23": D(2022, 4, 6), "2023-24": D(2023, 4, 6), "2024-25": D(2024, 4, 5)}, D(2024, 5, 2)),
    ("CA Ritu Kapoor (SAMPLE)", "Manager", "Y", {"2022-23": 30, "2023-24": 26, "2024-25": 21},
     {"2022-23": D(2022, 4, 6), "2023-24": D(2023, 4, 7), "2024-25": None}, D(2024, 5, 2)),     # GAP: decl FY24-25
    ("Neel Desai (SAMPLE)", "Semi-qualified", "N", {},
     {"2022-23": D(2022, 4, 8), "2023-24": None, "2024-25": D(2024, 4, 9)}, D(2024, 6, 1)),    # GAP: decl FY23-24
    ("Aman Gupta (SAMPLE)", "Article assistant", "N", {},
     {"2022-23": D(2022, 4, 8), "2023-24": D(2023, 4, 8), "2024-25": D(2024, 4, 8)}, D(2023, 6, 15)),  # GAP: perf review stale
    ("Pooja Menon (SAMPLE)", "Article assistant", "N", {},
     {"2022-23": D(2022, 4, 8), "2023-24": D(2023, 4, 8), "2024-25": D(2024, 4, 8)}, D(2024, 6, 1)),
]

FYS = ["2022-23", "2023-24", "2024-25"]


def staff_df() -> pd.DataFrame:
    rows = []
    for name, role, q, cpe, decl, perf in STAFF:
        r = {"name": name, "role": role, "qualified": q, "last_performance_review": perf}
        for fy in FYS:
            r[f"cpe_hours_{fy}"] = cpe.get(fy) if q == "Y" else None
            r[f"independence_decl_{fy}"] = decl.get(fy)
        rows.append(r)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Engagement register (24 engagements, FY 2022-23 .. 2024-25)
# --------------------------------------------------------------------------
TYPES = [
    # (engagement_type, listed, bank_audit, eqcr_required)
    ("Statutory audit – company", "N", "N", "N"),
    ("Statutory audit – listed company", "Y", "N", "Y"),
    ("Bank branch statutory audit", "N", "Y", "N"),
    ("Tax audit (s.44AB)", "N", "N", "N"),
    ("Statutory audit – LLP", "N", "N", "N"),
    ("Audit – charitable trust", "N", "N", "N"),
    ("Certification engagement", "N", "N", "N"),
]

ENG_SPEC = [
    # id, type index, partner, fy, fee, client
    ("ENG01", 0, "P1", "2022-23", 350000, "Alpha Textiles Pvt Ltd"),
    ("ENG02", 3, "P2", "2022-23", 90000, "Beta Traders"),
    ("ENG03", 1, "P1", "2024-25", 1800000, "Gamma Pharma Ltd (listed)"),
    ("ENG04", 4, "P3", "2022-23", 120000, "Delta Consulting LLP"),
    ("ENG05", 0, "P2", "2023-24", 420000, "Epsilon Foods Pvt Ltd"),
    ("ENG06", 2, "P3", "2023-24", 260000, "Sample Bank – Kothrud branch"),
    ("ENG07", 0, "P1", "2023-24", 380000, "Zeta Components Pvt Ltd"),
    ("ENG08", 5, "P3", "2022-23", 75000, "Eta Education Trust"),
    ("ENG09", 0, "P2", "2024-25", 450000, "Theta Logistics Pvt Ltd"),
    ("ENG10", 1, "P2", "2023-24", 1500000, "Iota Infra Ltd (listed)"),
    ("ENG11", 0, "P3", "2024-25", 300000, "Kappa Plastics Pvt Ltd"),
    ("ENG12", 4, "P1", "2024-25", 140000, "Lambda Advisors LLP"),
    ("ENG13", 3, "P3", "2023-24", 85000, "Mu Hardware"),
    ("ENG14", 0, "P1", "2024-25", 520000, "Nu Electricals Pvt Ltd"),
    ("ENG15", 2, "P1", "2024-25", 280000, "Sample Bank – Baner branch"),
    ("ENG16", 0, "P3", "2024-25", 330000, "Xi Packaging Pvt Ltd"),
    ("ENG17", 3, "P1", "2022-23", 95000, "Omicron Jewellers"),
    ("ENG18", 3, "P2", "2024-25", 110000, "Pi Auto Parts"),
    ("ENG19", 0, "P2", "2022-23", 310000, "Rho Chemicals Pvt Ltd"),
    ("ENG20", 6, "P3", "2024-25", 25000, "Sigma Exports (net-worth certificate)"),
    ("ENG21", 5, "P2", "2023-24", 70000, "Tau Health Foundation"),
    ("ENG22", 4, "P3", "2023-24", 115000, "Upsilon Designs LLP"),
    ("ENG23", 3, "P2", "2023-24", 100000, "Phi Garments"),
    ("ENG24", 6, "P1", "2022-23", 30000, "Chi Infra (turnover certificate)"),
]

# Team per engagement (partner + 2–3 staff)
STAFF_NAMES = [s[0] for s in STAFF[3:]]


def fy_dates(fy: str):
    """financial_year = FY in which the report was SIGNED (e.g. 2024-25 -> Aug 2024)."""
    y = int(fy[:4])
    return D(y, 6, 10), D(y, 8, 28)   # fieldwork start, report date


# Seeded engagement-level gaps
GAPS_ENG = {
    "ENG03": ("E.08", "EQCR sign-off missing for listed-company audit"),
    "ENG05": ("E.01", "Engagement letter dated after fieldwork start"),
    "ENG06": ("E.04", "Risk assessment not documented"),
    "ENG07": ("E.10", "UDIN generated after the permitted period"),
    "ENG09": ("E.06", "Management representation letter dated after the report date"),
    "ENG11": ("E.05", "Materiality working not on file"),
    "ENG12": ("E.09", "File assembled beyond the assembly period"),
    "ENG14": ("E.07", "Partner review sign-off dated after the report date"),
    "ENG16": ("E.02", "Independence declaration missing for one team member"),
    "ENG18": ("E.01", "No engagement letter on file"),
    "ENG20": ("E.10", "UDIN not generated"),
}

# Messy, realistic document names -> the AI / keyword classifier must map them
NAMES = {
    "engagement_letter": ["EL_{fy}_countersigned.pdf", "Letter of Engagement - signed.pdf", "Engagement ltr accepted by client.pdf"],
    "independence_decl": ["Indep_decl_{init}.pdf", "Independence confirmation - {init}.pdf"],
    "planning_memo": ["Planning Memo.docx", "Audit strategy & plan.docx", "Overall audit plan.xlsx"],
    "risk_assessment": ["RA_matrix.xlsx", "Risk assessment & ROMM.xlsx", "Understanding entity & risks.docx"],
    "materiality": ["Materiality calc.xlsx", "PM & OM working.xlsx", "Materiality determination.xlsx"],
    "representation_letter": ["MRL signed.pdf", "Mgmt Rep Letter.pdf", "Written representations - management.pdf"],
    "partner_review": ["Partner review notes - cleared.pdf", "EP review sign-off.pdf", "Review points closed by partner.xlsx"],
    "eqcr": ["EQCR clearance.pdf", "Quality reviewer sign-off.pdf"],
    "file_assembly": ["Archive confirmation.pdf", "File assembly & lock note.pdf"],
    "signed_report": ["Signed Audit Report.pdf", "Independent Auditor's Report - signed.pdf", "Signed certificate.pdf"],
    "udin": ["UDIN generation.pdf", "UDIN acknowledgement.pdf"],
    "noise": ["Trial balance.xlsx", "Bank confirmations.pdf", "Fixed asset vouching.xlsx", "Ledger scrutiny.xlsx",
              "Stock observation note.docx", "Debtors circularisation.xlsx"],
}


def pick(kind, **kw):
    return random.choice(NAMES[kind]).format(**kw)


def initials(name):
    return "".join(w[0] for w in name.replace("CA ", "").replace("(SAMPLE)", "").split())


def build_engagements():
    reg, indexes = [], {}
    for eid, ti, partner, fy, fee, client in ENG_SPEC:
        etype, listed, bank, eqcr = TYPES[ti]
        fw, rpt = fy_dates(fy)
        rpt = rpt + dt.timedelta(days=random.randint(-10, 10))
        team = random.sample(STAFF_NAMES, 3)
        udin_date = rpt + dt.timedelta(days=random.randint(0, 5))
        gap = GAPS_ENG.get(eid, (None,))[0]
        if eid == "ENG07":
            udin_date = rpt + dt.timedelta(days=75)
        udin = f"25{random.randint(100000,999999)}SAMPLE{random.randint(1000,9999)}"
        if eid == "ENG20":
            udin, udin_date = "", None
        reg.append(dict(eng_id=eid, client=f"{client} (SAMPLE)", engagement_type=etype, partner=partner,
                        partner_name=PARTNERS[partner], financial_year=fy, fee_inr=fee, listed=listed,
                        bank_audit=bank, eqcr_required=eqcr, fieldwork_start=fw, report_date=rpt,
                        udin=udin, udin_date=udin_date, team="; ".join(team)))

        # ---- file index ----
        cert = ti == 6
        tax = ti == 3
        rows = []

        def add(kind, date, prep="", rev="", rev_date=None, **kw):
            rows.append(dict(document=pick(kind, **kw), date=date, prepared_by=prep, reviewed_by=rev,
                             review_date=rev_date))

        el_date = fw - dt.timedelta(days=random.randint(10, 40))
        if gap == "E.01" and eid == "ENG05":
            el_date = fw + dt.timedelta(days=12)
        if not (gap == "E.01" and eid == "ENG18"):
            add("engagement_letter", el_date, PARTNERS[partner], fy=fy.replace("-", ""))
        for m in team:
            if eid == "ENG16" and m == team[-1]:
                continue
            add("independence_decl", fw - dt.timedelta(days=random.randint(1, 8)), m, init=initials(m))
        if not cert:
            add("planning_memo", fw + dt.timedelta(days=2), team[0], PARTNERS[partner], fw + dt.timedelta(days=4))
            if gap != "E.04":
                add("risk_assessment", fw + dt.timedelta(days=3), team[0], PARTNERS[partner], fw + dt.timedelta(days=5))
            if gap != "E.05":
                add("materiality", fw + dt.timedelta(days=3), team[0], PARTNERS[partner], fw + dt.timedelta(days=5))
            for _ in range(3):
                add("noise", fw + dt.timedelta(days=random.randint(5, 40)), random.choice(team))
        mrl = rpt - dt.timedelta(days=random.randint(0, 3))
        if eid == "ENG09":
            mrl = rpt + dt.timedelta(days=6)
        if not cert:
            add("representation_letter", mrl, "Client management")
        prv = rpt - dt.timedelta(days=random.randint(1, 4))
        if eid == "ENG14":
            prv = rpt + dt.timedelta(days=9)
        add("partner_review", prv, team[0], PARTNERS[partner], prv)
        if eqcr == "Y" and eid != "ENG03":
            add("eqcr", rpt - dt.timedelta(days=2), "", PARTNERS["P3" if partner != "P3" else "P1"], rpt - dt.timedelta(days=2))
        add("signed_report", rpt, PARTNERS[partner])
        if udin:
            add("udin", udin_date, PARTNERS[partner])
        if not cert:
            asm = rpt + dt.timedelta(days=random.randint(20, 50))
            if eid == "ENG12":
                asm = rpt + dt.timedelta(days=95)
            add("file_assembly", asm, team[0])
        random.shuffle(rows)
        indexes[eid] = pd.DataFrame(rows)
    return pd.DataFrame(reg), indexes


# --------------------------------------------------------------------------
# QC manual (Word). Three policy areas are deliberately left out:
# compensation-quality link (B1.05), consultation (B5.03), monitoring (B6.01).
# --------------------------------------------------------------------------
MANUAL = [
    ("1. Introduction",
     "This Quality Control Manual sets out the system of quality control of Ledgerwise & Co. (SAMPLE). "
     "The manual has been approved by the partners at the partners' meeting. Last revised: 15 June 2023."),
    ("2. Leadership responsibilities",
     "CA Anil Verma is designated as the quality control partner and has operational responsibility for the "
     "system of quality control. Commercial considerations, including fee pressure and reporting deadlines, "
     "shall not override quality of work. The policies in this manual are communicated to all personnel at "
     "induction and through a refresher session held every year."),
    ("3. Ethical requirements and independence",
     "CA Bhavna Iyer is the designated partner for independence and ethics matters. The firm identifies threats "
     "to independence – self-interest, self-review, advocacy, familiarity and intimidation – and applies "
     "safeguards, including rotation of staff and second-partner review. A restricted entity list is kept and "
     "every partner and staff member signs an annual independence declaration."),
    ("4. Acceptance and continuance of client relationships",
     "Before acceptance and continuance of any client, the engagement partner evaluates the integrity of the "
     "client, the firm's competence and independence, and completes communication with the previous auditor "
     "where applicable. An engagement letter signed by the client is obtained before commencement of work."),
    ("5. Human resources",
     "Recruitment is based on qualifications and competence. Assignment of engagement teams considers "
     "experience, competence and availability. Qualified staff must meet continuing professional education "
     "requirements, and performance appraisals are done annually."),
    ("6. Engagement performance",
     "Each engagement follows the firm's audit programme and checklist. A planning memorandum and risk "
     "assessment are prepared for every audit. Review of working papers is performed by the manager and the "
     "engagement partner, evidenced by sign-off, and supervision is exercised throughout. Differences of "
     "opinion within the team are escalated to the quality control partner and resolved before the report is "
     "signed. An engagement quality control review (EQCR) by a quality reviewer not involved in the "
     "engagement is mandatory for all listed entities."),
    ("7. Documentation",
     "Assembly of the final engagement file is completed after the report date. Working papers are kept in "
     "safe custody with access controls, and retention is for not less than seven years."),
]


def write_manual(path: Path):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    doc.add_heading("Quality Control Manual – Ledgerwise & Co. (SAMPLE)", 0)
    doc.add_paragraph("SAMPLE DOCUMENT for AICA Level 2 demonstration – fictional practice unit.").italic = True
    for h, body in MANUAL:
        doc.add_heading(h, 1)
        doc.add_paragraph(body)
    doc.save(path)


# --------------------------------------------------------------------------
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "engagement_files").mkdir(exist_ok=True)

    reg, idx = build_engagements()
    reg.to_excel(OUT / "engagement_register.xlsx", index=False)
    for eid, df in idx.items():
        df.to_excel(OUT / "engagement_files" / f"{eid}_file_index.xlsx", index=False)

    staff_df().to_excel(OUT / "staff_register.xlsx", index=False)

    acc = reg[["eng_id", "client"]].copy()
    acc["acceptance_form_date"] = reg["fieldwork_start"] - pd.Timedelta(days=45)
    acc["approved_by"] = reg["partner_name"]
    acc.loc[acc.eng_id.isin(["ENG19", "ENG22"]), ["acceptance_form_date", "approved_by"]] = [None, None]
    acc.to_excel(OUT / "acceptance_log.xlsx", index=False)

    pd.DataFrame([
        {"entity": "Gamma Pharma Ltd (SAMPLE)", "reason": "Audit client (listed)", "added_on": D(2023, 11, 10)},
        {"entity": "Iota Infra Ltd (SAMPLE)", "reason": "Audit client (listed)", "added_on": D(2023, 11, 10)},
        {"entity": "Sample Bank (SAMPLE)", "reason": "Bank audit", "added_on": D(2023, 11, 10)},
    ]).to_excel(OUT / "restricted_entities.xlsx", index=False)

    profile = {
        "firm_name": FIRM,
        "frn": "000000S-SAMPLE",
        "partners": PARTNERS,
        "partner_emails": {"P1": "anil.verma@ledgerwise.example", "P2": "bhavna.iyer@ledgerwise.example",
                           "P3": "chirag.nair@ledgerwise.example"},
        "qc_partner": "P1",            # QC manual s.2
        "independence_partner": "P2",  # QC manual s.3
        "restricted_list_last_updated": D(2023, 11, 10),
        "qc_manual_last_revised": D(2023, 6, 15),
        "audit_counts": {   # assignments signed per partner per FY (incl. those outside the sample register)
            "P1": {"2022-23": {"tax_audits": 48, "company_audits": 12}, "2023-24": {"tax_audits": 52, "company_audits": 14}, "2024-25": {"tax_audits": 55, "company_audits": 15}},
            "P2": {"2022-23": {"tax_audits": 57, "company_audits": 9},  "2023-24": {"tax_audits": 59, "company_audits": 11}, "2024-25": {"tax_audits": 63, "company_audits": 12}},
            "P3": {"2022-23": {"tax_audits": 31, "company_audits": 8},  "2023-24": {"tax_audits": 35, "company_audits": 10}, "2024-25": {"tax_audits": 38, "company_audits": 11}},
        },
        "declarations": {
            "B2.06": {"answer": "Yes", "note": "Non-audit services screened through checklist NAS-01 (SAMPLE)"},
            "B2.07": {"answer": "Yes", "note": "No regulator review in the period (SAMPLE)"},
            "B6.02": {"answer": "No", "note": "Internal inspection planned but not carried out (SAMPLE)"},
        },
    }
    with open(OUT / "firm_profile.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(profile, f, sort_keys=False, allow_unicode=True)

    write_manual(OUT / "QC_Manual_Ledgerwise_SAMPLE.docx")

    # ---- answer key ----
    key = [
        ("FIRM", "B1.05", "QC manual silent on linking evaluation/compensation to quality"),
        ("FIRM", "B5.03", "QC manual has no consultation policy"),
        ("FIRM", "B6.01", "QC manual has no monitoring / inspection policy"),
        ("FIRM", "B2.02", "Restricted entity list not updated for more than 365 days"),
        ("FIRM", "B2.03", "Annual independence declaration missing: Ritu Kapoor FY 2024-25; Neel Desai FY 2023-24"),
        ("FIRM", "B2.05", "Partner P2 signed 63 tax audits in FY 2024-25 (ceiling 60)"),
        ("FIRM", "B3.02", "Acceptance/continuance form missing: ENG19, ENG22"),
        ("FIRM", "B4.02", "CPE shortfall: Sanjay Rao FY 2023-24 (15 hrs)"),
        ("FIRM", "B4.03", "Performance review older than policy: Aman Gupta"),
        ("FIRM", "B6.02", "No internal inspection carried out in the review period"),
        ("FIRM", "B6.03", "QC manual not revised within 12 months"),
    ] + [(eid, cid, desc) for eid, (cid, desc) in GAPS_ENG.items()]
    pd.DataFrame(key, columns=["scope", "check_id", "seeded_gap"]).to_excel(OUT / "answer_key.xlsx", index=False)

    (OUT / "README_SAMPLE.txt").write_text(
        "SAMPLE DATA – fictional practice unit 'Ledgerwise & Co.' for the PeerReady demonstration.\n"
        "All names, clients, fees, dates and UDINs are invented. Gaps are seeded deliberately;\n"
        "see answer_key.xlsx. Do not replace with real client data on shared machines.\n", encoding="utf-8")
    print("Sample data written to", OUT)


if __name__ == "__main__":
    main()
