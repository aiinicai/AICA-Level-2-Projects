"""Transfer Pricing Master File (OECD BEPS Action 13, Annex I to Chapter V), auto-populated."""
from __future__ import annotations

from .content import sec, k


def build_masterfile(res, group, company=None):
    """Returns a list of sections following Annex I headings."""
    company = company or {}
    g = (group or {}).get("profile", {})
    biz = (group or {}).get("business", {})
    name = company.get("group_name") or g.get("Group Name") or "Group"
    out = []

    def B(key):
        return biz.get(key) or "Not provided in the group profile workbook."

    # 1 organisational structure
    org = [[o.get("Entity"), o.get("Jurisdiction"), o.get("Immediate Parent"), f"{o.get('Ownership %')}", o.get("Classification"), o.get("Function")]
           for o in (group or {}).get("org", [])]
    if not org:
        org = [[e.name, e.profile.get("Jurisdiction", ""), e.profile.get("Immediate Parent", ""), f"{e.ownership:g}", e.classification,
                e.profile.get("Principal Activity", "")] for e in res.entities]
    out.append(sec("mf1", "1. Organisational structure",
                   ("p", f"{name}: ultimate parent {g.get('Ultimate Parent Entity', 'n/a')} ({g.get('UPE Jurisdiction', 'n/a')}); "
                         f"{g.get('Number of Entities', 'n/a')} entities in {g.get('Number of Jurisdictions', 'n/a')} jurisdictions."),
                   ("table", ["Entity", "Jurisdiction", "Immediate parent", "Ownership %", "Classification", "Function"], org)))

    # 2 business description
    out.append(sec("mf2", "2. Description of the MNE's business",
                   ("table", ["Annex I item", "Description"],
                    [["Important drivers of business profit", B("Key Value Drivers")],
                     ["Supply chain for the five largest products/services and other products over 5% of revenue", B("Supply Chain — Top Products")],
                     ["Main geographic markets", B("Main Geographic Markets")],
                     ["Important service arrangements between group entities (other than R&D)", B("Intra-group Services")],
                     ["Functional analysis (principal contributions to value creation)", B("Functional Analysis")],
                     ["Business restructurings, acquisitions and divestitures in the year", B("Business Restructurings")]])))

    # 3 intangibles
    out.append(sec("mf3", "3. The MNE's intangibles",
                   ("table", ["Annex I item", "Description"],
                    [["Overall strategy for development, ownership and exploitation of intangibles", B("Intangibles Strategy")],
                     ["Important intangibles", B("Important Intangibles")],
                     ["Important agreements related to intangibles", B("Intangibles Agreements")],
                     ["Transfer pricing policy for R&D and intangibles", B("TP Policy — Intangibles")],
                     ["Transfers of interests in intangibles in the year", B("Intangibles Transfers")]])))

    # 4 intercompany financial activities
    ic = []
    for e in res.entities:
        for t in e.intercompany:
            ic.append([e.name, t["counterparty"], t["jurisdiction"], t["type"], k(t["amount"]), t["method"]])
    out.append(sec("mf4", "4. The MNE's intercompany financial activities",
                   ("table", ["Annex I item", "Description"],
                    [["How the group is financed", B("Group Financing")], ["Central financing function", B("Central Financing Function")],
                     ["General transfer pricing policy for financing", B("TP Policy — Financing")]]),
                   ("p", "Intercompany transactions reported by the Kuwaiti entities (KWD):"),
                   ("table", ["Kuwaiti entity", "Counterparty", "Counterparty jurisdiction", "Transaction", "Amount (KWD)", "TP method"], ic)))

    # 5 financial and tax positions
    fin = [[er.entity.name, k(er.revenue), k(er.pbt), k(er.tax_expense), k(er.globe_income_base)] for er in res.entity_results]
    out.append(sec("mf5", "5. The MNE's financial and tax positions",
                   ("table", ["Annex I item", "Description"],
                    [["Annual consolidated financial statements", B("Consolidated Financial Statements")],
                     ["Unilateral APAs and tax rulings", B("APAs and Tax Rulings")]]),
                   ("p", "Financial and tax position of the Kuwaiti entities (KWD):"),
                   ("table", ["Entity", "Revenue", "Profit before tax", "Tax expense", "GloBE income"], fin)))
    return out
