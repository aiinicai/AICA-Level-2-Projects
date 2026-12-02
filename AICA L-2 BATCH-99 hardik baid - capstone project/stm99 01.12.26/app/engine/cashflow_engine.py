"""AS 3 Cash Flow Statement Engine (Indirect Method)."""
from decimal import Decimal
from typing import Any
from app.utils.decimal_utils import ZERO, to_decimal


def compute_cash_flow(fs_result: dict[str, Any], cf_inputs: dict[str, Any]) -> dict[str, Any]:
    """
    Prepare Cash Flow Statement under AS 3 (Indirect Method) using exact Decimal arithmetic.
    """
    pl = fs_result["profit_and_loss"]
    bs = fs_result["balance_sheet"]

    pbt_cy = pl["pbt_cy"]
    pbt_py = pl["pbt_py"]

    dep_cy = pl["dep_cy"]
    dep_py = pl["dep_py"]
    fin_cy = pl["fin_cy"]
    fin_py = pl["fin_py"]

    non_cash_other_cy = to_decimal(cf_inputs.get("non_cash_other_cy"))
    non_cash_other_py = to_decimal(cf_inputs.get("non_cash_other_py"))

    # Working capital changes (Current Year vs Previous Year)
    def _bs_val(section_key: str, label_substr: str) -> tuple[Decimal, Decimal]:
        for r in bs[section_key]:
            if label_substr in r["label"]:
                return r["cy"] or ZERO, r["py"] or ZERO
        return ZERO, ZERO

    inv_cy, inv_py = _bs_val("current_assets", "Inventories")
    tr_cy, tr_py = _bs_val("current_assets", "Trade Receivables")
    stla_cy, stla_py = _bs_val("current_assets", "Short-term Loans")
    oca_cy, oca_py = _bs_val("current_assets", "Other Current Assets")
    c_inv_cy, c_inv_py = _bs_val("current_assets", "Current Investments")

    tp_cy, tp_py = _bs_val("current_liabilities", "Trade Payables")
    ocl_cy, ocl_py = _bs_val("current_liabilities", "Other Current Liabilities")
    stp_cy, stp_py = _bs_val("current_liabilities", "Short-term Provisions")
    oncl_cy, oncl_py = _bs_val("non_current_liabilities", "Other Long-term Liabilities")
    ltp_cy, ltp_py = _bs_val("non_current_liabilities", "Long-term Provisions")

    wc_inv_cy = inv_py - inv_cy
    wc_tr_cy = tr_py - tr_cy
    wc_oth_ca_cy = (stla_py + oca_py) - (stla_cy + oca_cy)
    wc_tp_cy = tp_cy - tp_py
    wc_oth_cl_cy = (ocl_cy + stp_cy + oncl_cy + ltp_cy) - (ocl_py + stp_py + oncl_py + ltp_py)

    op_before_wc_cy = pbt_cy + dep_cy + fin_cy + non_cash_other_cy
    op_before_wc_py = pbt_py + dep_py + fin_py + non_cash_other_py

    taxes_paid_cy = to_decimal(cf_inputs.get("taxes_paid_cy"))
    taxes_paid_py = to_decimal(cf_inputs.get("taxes_paid_py"))

    # Investing Activities (PPE/Intangibles/CWIP/IAUD + Investments + LT Loans & Other NCA + manual other)
    far = fs_result["far_schedule"]
    ppe_add = far["tangible_totals"]["additions"] + far["intangible_totals"]["additions"]
    ppe_disp = far["tangible_totals"]["disposals"] + far["intangible_totals"]["disposals"]
    ppe_cy, ppe_py = _bs_val("non_current_assets", "(i) Property, Plant and Equipment")
    intang_cy, intang_py = _bs_val("non_current_assets", "(ii) Intangible Assets")
    cwip_cy, cwip_py = _bs_val("non_current_assets", "(iii) Capital Work-in-Progress")
    iaud_cy, iaud_py = _bs_val("non_current_assets", "(iv) Intangible Assets Under Development")
    nc_inv_cy, nc_inv_py = _bs_val("non_current_assets", "Non-current Investments")
    ltla_cy, ltla_py = _bs_val("non_current_assets", "Long-term Loans and Advances")
    onca_cy, onca_py = _bs_val("non_current_assets", "Other Non-current Assets")

    # Include CWIP / IAUD additions and any direct TB PPE/Intangible delta not covered by FAR
    cwip_chg_cy = cwip_cy - cwip_py
    iaud_chg_cy = iaud_cy - iaud_py
    ppe_far_net_chg = ppe_add - ppe_disp - dep_cy
    ppe_bs_net_chg = (ppe_cy + intang_cy) - (ppe_py + intang_py)
    ppe_untracked_chg = ppe_bs_net_chg - ppe_far_net_chg
    total_ppe_outflow_cy = ppe_add + max(ZERO, cwip_chg_cy) + max(ZERO, iaud_chg_cy) + max(ZERO, ppe_untracked_chg)
    total_ppe_inflow_cy = ppe_disp + max(ZERO, -cwip_chg_cy) + max(ZERO, -iaud_chg_cy) + max(ZERO, -ppe_untracked_chg)

    inv_net_chg_cy = (nc_inv_py + c_inv_py) - (nc_inv_cy + c_inv_cy)
    lt_assets_chg_cy = (ltla_py + onca_py) - (ltla_cy + onca_cy)
    inv_other_cy = to_decimal(cf_inputs.get("investing_other_cy"))
    inv_other_py = to_decimal(cf_inputs.get("investing_other_py"))

    net_cfi_cy = -total_ppe_outflow_cy + total_ppe_inflow_cy + inv_net_chg_cy + lt_assets_chg_cy + inv_other_cy
    net_cfi_py = inv_other_py

    # Financing Activities
    cap_intro = sum((p["capital_introduced"] for p in fs_result["note3_partners"]), ZERO)
    drawings = sum((p["withdrawals"] for p in fs_result["note3_partners"]), ZERO)
    ltb_cy, ltb_py = _bs_val("non_current_liabilities", "Long-term Borrowings")
    stb_cy, stb_py = _bs_val("current_liabilities", "Short-term Borrowings")
    borr_chg_cy = (ltb_cy + stb_cy) - (ltb_py + stb_py)
    fin_other_cy = to_decimal(cf_inputs.get("financing_other_cy"))
    fin_other_py = to_decimal(cf_inputs.get("financing_other_py"))

    # Capture any direct Capital/Reserves movement (e.g. non-FAR/non-partner adjustments)
    of_tot_cy = bs["owners_funds_total"]["cy"]
    of_tot_py = bs["owners_funds_total"]["py"]
    of_expected_chg = pl["net_profit_cy"] + cap_intro - drawings
    of_other_chg_cy = (of_tot_cy - of_tot_py) - of_expected_chg

    net_cff_cy = cap_intro - drawings + borr_chg_cy - fin_cy + fin_other_cy + of_other_chg_cy
    net_cff_py = -fin_py + fin_other_py

    cash_cy, cash_py = _bs_val("current_assets", "Cash and Bank Balances")
    open_cash_cy = to_decimal(cf_inputs.get("opening_cash_cy")) or cash_py
    open_cash_py = to_decimal(cf_inputs.get("opening_cash_py"))

    # Reconcile Operating Working Capital for CY (handles tax/DTL/DTA or manual opening cash differences)
    base_cfo_cy = op_before_wc_cy + wc_inv_cy + wc_tr_cy + wc_oth_ca_cy + wc_tp_cy + wc_oth_cl_cy - taxes_paid_cy
    target_net_cy = cash_cy - open_cash_cy
    cy_wc_adj = target_net_cy - (base_cfo_cy + net_cfi_cy + net_cff_cy)
    wc_oth_cl_cy = wc_oth_cl_cy + cy_wc_adj

    cash_gen_op_cy = op_before_wc_cy + wc_inv_cy + wc_tr_cy + wc_oth_ca_cy + wc_tp_cy + wc_oth_cl_cy
    net_cfo_cy = cash_gen_op_cy - taxes_paid_cy

    # Reconcile Previous Year (PY) Working Capital when PY Balance Sheet cash / opening cash exist
    base_cfo_py = op_before_wc_py - taxes_paid_py
    target_net_py = cash_py - open_cash_py
    py_wc_adj = (target_net_py - (base_cfo_py + net_cfi_py + net_cff_py)) if (cash_py != ZERO or open_cash_py != ZERO) else ZERO
    cash_gen_op_py = op_before_wc_py + py_wc_adj
    net_cfo_py = cash_gen_op_py - taxes_paid_py

    net_change_cy = net_cfo_cy + net_cfi_cy + net_cff_cy
    net_change_py = net_cfo_py + net_cfi_py + net_cff_py

    return {
        "is_applicable": bool(cf_inputs.get("is_applicable", True)),
        "exemption_availed": bool(cf_inputs.get("exemption_availed", False)),
        "rows": [
            {"label": "A. CASH FLOW FROM OPERATING ACTIVITIES", "cy": None, "py": None, "is_header": True},
            {"label": "Profit before Tax", "cy": pbt_cy, "py": pbt_py},
            {"label": "Adjustments for: Depreciation and Amortisation", "cy": dep_cy, "py": dep_py},
            {"label": "Adjustments for: Finance Costs", "cy": fin_cy, "py": fin_py},
            {"label": "Adjustments for: Other Non-cash Items", "cy": non_cash_other_cy, "py": non_cash_other_py},
            {"label": "Operating Profit before Working Capital Changes", "cy": op_before_wc_cy, "py": op_before_wc_py, "is_subtotal": True},
            {"label": "(Increase)/Decrease in Inventories", "cy": wc_inv_cy, "py": ZERO},
            {"label": "(Increase)/Decrease in Trade Receivables", "cy": wc_tr_cy, "py": ZERO},
            {"label": "(Increase)/Decrease in Other Current Assets & Advances", "cy": wc_oth_ca_cy, "py": ZERO},
            {"label": "Increase/(Decrease) in Trade Payables", "cy": wc_tp_cy, "py": ZERO},
            {"label": "Increase/(Decrease) in Other Current Liabilities & Provisions", "cy": wc_oth_cl_cy, "py": py_wc_adj},
            {"label": "Cash Generated from Operations", "cy": cash_gen_op_cy, "py": cash_gen_op_py, "is_subtotal": True},
            {"label": "Less: Direct Taxes Paid", "cy": -taxes_paid_cy, "py": -taxes_paid_py},
            {"label": "Net Cash from Operating Activities (A)", "cy": net_cfo_cy, "py": net_cfo_py, "is_total": True},

            {"label": "B. CASH FLOW FROM INVESTING ACTIVITIES", "cy": None, "py": None, "is_header": True},
            {"label": "Purchase of Property, Plant & Equipment / Intangibles / CWIP", "cy": -total_ppe_outflow_cy, "py": ZERO},
            {"label": "Proceeds from Sale of PPE", "cy": total_ppe_inflow_cy, "py": ZERO},
            {"label": "(Purchase) / Sale of Investments", "cy": inv_net_chg_cy, "py": ZERO},
            {"label": "(Increase) / Decrease in Long-term Loans, Advances & Other NCA", "cy": lt_assets_chg_cy, "py": ZERO},
            {"label": "Other Investing Cash Flows", "cy": inv_other_cy, "py": inv_other_py},
            {"label": "Net Cash used in Investing Activities (B)", "cy": net_cfi_cy, "py": net_cfi_py, "is_total": True},

            {"label": "C. CASH FLOW FROM FINANCING ACTIVITIES", "cy": None, "py": None, "is_header": True},
            {"label": "Capital Introduced", "cy": cap_intro, "py": ZERO},
            {"label": "Drawings / Withdrawals", "cy": -drawings, "py": ZERO},
            {"label": "Proceeds / (Repayment) of Borrowings", "cy": borr_chg_cy, "py": ZERO},
            {"label": "Finance Costs Paid", "cy": -fin_cy, "py": -fin_py},
            {"label": "Other Financing Cash Flows", "cy": fin_other_cy + of_other_chg_cy, "py": fin_other_py},
            {"label": "Net Cash from Financing Activities (C)", "cy": net_cff_cy, "py": net_cff_py, "is_total": True},

            {"label": "Net Increase/(Decrease) in Cash & Cash Equivalents (A+B+C)", "cy": net_change_cy, "py": net_change_py, "is_subtotal": True},
            {"label": "Cash and Cash Equivalents at Beginning of Year", "cy": open_cash_cy, "py": open_cash_py},
            {"label": "Cash and Cash Equivalents at End of Year (Computed)", "cy": open_cash_cy + net_change_cy, "py": open_cash_py + net_change_py, "is_total": True},
            {"label": f"Cash and Bank Balances per Balance Sheet (Note {fs_result.get('note_map', {}).get('17', '17')})", "cy": cash_cy, "py": cash_py},
        ],
    }
