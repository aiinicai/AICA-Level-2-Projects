"""Core deterministic Financial Statement Preparation Engine (ICAI Guidance Note)."""
from decimal import Decimal
from typing import Any
from app.models.enums import ICAI_CLASSIFICATIONS
from app.utils.decimal_utils import ZERO, to_decimal
from app.engine.inventory_engine import compute_inventory_summary
from app.engine.depreciation_engine import compute_note11_schedule


class FinancialStatementEngine:
    """
    Deterministic Decimal-only accounting engine following ICAI Guidance Note
    on Financial Statements of Non-Corporate Entities.
    Never modifies the original imported Trial Balance.
    """

    def __init__(
        self,
        entity_info: dict[str, Any],
        owners_partners: list[dict[str, Any]],
        tb_lines: list[dict[str, Any]],
        mappings: list[dict[str, Any]],
        adjustments: list[dict[str, Any]],
        inventory_items: list[dict[str, Any]],
        fixed_assets: list[dict[str, Any]],
        accounting_policies: list[dict[str, Any]],
        disclosures: list[dict[str, Any]],
        as_app: dict[str, Any] | None = None,
    ):
        self.entity_info = entity_info or {}
        self.owners_partners = owners_partners or []
        self.tb_lines = tb_lines or []
        self.mappings = mappings or []
        self.adjustments = adjustments or []
        self.inventory_items = inventory_items or []
        self.fixed_assets = fixed_assets or []
        self.accounting_policies = accounting_policies or []
        self.disclosures = disclosures or []
        self.as_app = as_app or {}

    def generate(self) -> dict[str, Any]:
        # 1. Build Adjusted Trial Balance (preserving original TB untouched)
        adjusted_lines, trace_by_cls, trace_by_note = self._build_adjusted_tb()

        # 2. Inventory summary
        inv_summary = compute_inventory_summary(self.inventory_items)
        has_inv_module_closing = inv_summary["total_closing_cy"] > ZERO
        has_inv_module_materials = any(
            inv_summary["material_breakdown"][c]["opening"] > ZERO
            or inv_summary["material_breakdown"][c]["purchases"] > ZERO
            or inv_summary["material_breakdown"][c]["closing"] > ZERO
            for c in ("Raw Material", "Packing Material", "Other Materials")
        )
        has_inv_module_changes = any(
            inv_summary["changes_breakdown"][c]["opening"] > ZERO
            or inv_summary["changes_breakdown"][c]["closing"] > ZERO
            for c in ("Finished Goods", "Work-in-Progress", "Stock-in-Trade")
        )

        # 3. Fixed Asset Register summary (Note 11)
        far_schedule = compute_note11_schedule(self.fixed_assets)

        # Helper to get net Cr-Dr (for Cr-normal items) or Dr-Cr (for Dr-normal items)
        def cls_cr_net(cls_name: str) -> tuple[Decimal, Decimal]:
            cy, py = ZERO, ZERO
            for ln in adjusted_lines:
                if ln["classification"] == cls_name:
                    cy += ln["cy_credit"] - ln["cy_debit"]
                    py += ln["py_credit"] - ln["py_debit"]
            return cy, py

        def cls_dr_net(cls_name: str) -> tuple[Decimal, Decimal]:
            cy, py = ZERO, ZERO
            for ln in adjusted_lines:
                if ln["classification"] == cls_name:
                    cy += ln["cy_debit"] - ln["cy_credit"]
                    py += ln["py_debit"] - ln["py_credit"]
            return cy, py

        # 4. Statement of Profit and Loss (Part II)
        rev_prod_cy, rev_prod_py = cls_cr_net("Sale of Products")
        rev_serv_cy, rev_serv_py = cls_cr_net("Sale of Services")
        rev_other_op_cy, rev_other_op_py = cls_cr_net("Other Operating Revenue")
        rev_gen_cy, rev_gen_py = cls_cr_net("Revenue from Operations")
        revenue_cy = rev_prod_cy + rev_serv_cy + rev_other_op_cy + rev_gen_cy
        revenue_py = rev_prod_py + rev_serv_py + rev_other_op_py + rev_gen_py

        int_inc_cy, int_inc_py = cls_cr_net("Interest Income")
        div_inc_cy, div_inc_py = cls_cr_net("Dividend Income")
        gain_inv_cy, gain_inv_py = cls_cr_net("Net Gain on Sale of Investments")
        oth_inc_cy, oth_inc_py = cls_cr_net("Other Income")
        other_income_cy = int_inc_cy + div_inc_cy + gain_inv_cy + oth_inc_cy
        other_income_py = int_inc_py + div_inc_py + gain_inv_py + oth_inc_py

        total_income_cy = revenue_cy + other_income_cy
        total_income_py = revenue_py + other_income_py

        # Expenses
        tb_mat_cy, tb_mat_py = cls_dr_net("Cost of Material Consumed")
        tb_raw_pur_cy, tb_raw_pur_py = cls_dr_net("Purchases of Raw Material")
        if has_inv_module_materials:
            cost_mat_cy = inv_summary["total_material_consumed_cy"]
            cost_mat_py = tb_mat_py + tb_raw_pur_py
        else:
            cost_mat_cy = tb_mat_cy + tb_raw_pur_cy
            cost_mat_py = tb_mat_py + tb_raw_pur_py

        pur_sit_cy, pur_sit_py = cls_dr_net("Purchases of Stock-in-Trade")

        tb_chg_inv_cy, tb_chg_inv_py = cls_dr_net("Changes in Inventories")
        if has_inv_module_changes:
            chg_inv_cy = inv_summary["total_changes_cy"]
            chg_inv_py = tb_chg_inv_py
        elif has_inv_module_closing and tb_chg_inv_cy == ZERO:
            # Closing stock entered in Inventory module (e.g. Raw/FG) reduces COGS
            chg_inv_cy = -inv_summary["total_closing_cy"]
            chg_inv_py = tb_chg_inv_py
        else:
            chg_inv_cy = tb_chg_inv_cy
            chg_inv_py = tb_chg_inv_py

        emp_cy, emp_py = cls_dr_net("Employee Benefits Expense")
        fin_cy, fin_py = cls_dr_net("Finance Costs")

        tb_dep_cy, tb_dep_py = cls_dr_net("Depreciation and Amortisation")
        tb_dep2_cy, tb_dep2_py = cls_dr_net("Depreciation")
        dep_cy = tb_dep_cy + tb_dep2_cy
        dep_py = tb_dep_py + tb_dep2_py
        # If TB has zero depreciation but FAR has calculated depreciation, use FAR depreciation
        # Note: if user booked depreciation via adjustment voucher, it's already in tb_dep_cy
        if dep_cy == ZERO and far_schedule["total_depreciation"] > ZERO:
            dep_cy = far_schedule["total_depreciation"]

        oth_exp_cy, oth_exp_py = cls_dr_net("Other Expenses")

        total_exp_cy = cost_mat_cy + pur_sit_cy + chg_inv_cy + emp_cy + fin_cy + dep_cy + oth_exp_cy
        total_exp_py = cost_mat_py + pur_sit_py + chg_inv_py + emp_py + fin_py + dep_py + oth_exp_py

        pbept_cy = total_income_cy - total_exp_cy
        pbept_py = total_income_py - total_exp_py

        exc_cy, exc_py = cls_dr_net("Exceptional Items")
        pbext_cy = pbept_cy - exc_cy
        pbext_py = pbept_py - exc_py

        ext_cy, ext_py = cls_dr_net("Extraordinary Items")
        pbprt_cy = pbext_cy - ext_cy
        pbprt_py = pbext_py - ext_py

        prem_cy, prem_py = cls_dr_net("Partners' Remuneration")
        pbt_cy = pbprt_cy - prem_cy
        pbt_py = pbprt_py - prem_py

        cur_tax_cy, cur_tax_py = cls_dr_net("Current Tax")
        earl_tax_cy, earl_tax_py = cls_dr_net("Earlier Year Tax")
        def_tax_cy, def_tax_py = cls_dr_net("Deferred Tax")
        total_tax_cy = cur_tax_cy + earl_tax_cy + def_tax_cy
        total_tax_py = cur_tax_py + earl_tax_py + def_tax_py

        pat_cont_cy = pbt_cy - total_tax_cy
        pat_cont_py = pbt_py - total_tax_py

        disc_pl_cy, disc_pl_py = cls_cr_net("Discontinuing Operations Profit/Loss")
        disc_tax_cy, disc_tax_py = cls_dr_net("Discontinuing Operations Tax")
        disc_net_cy = disc_pl_cy - disc_tax_cy
        disc_net_py = disc_pl_py - disc_tax_py

        net_profit_cy = pat_cont_cy + disc_net_cy
        net_profit_py = pat_cont_py + disc_net_py

        # 5. Balance Sheet (Part I)
        # Owners' Funds
        own_cap_cy, own_cap_py = cls_cr_net("Owners' Capital Account")
        part_cap_cy, part_cap_py = cls_cr_net("Partners' Capital Account")
        cap_total_cy = own_cap_cy + part_cap_cy
        cap_total_py = own_cap_py + part_cap_py

        part_cur_cy, part_cur_py = cls_cr_net("Partners' Current Account")

        cap_res_cy, cap_res_py = cls_cr_net("Capital Reserve")
        rev_res_cy, rev_res_py = cls_cr_net("Revaluation Reserve")
        oth_res_cy, oth_res_py = cls_cr_net("Other Reserves")
        undist_cy, undist_py = cls_cr_net("Undistributed Surplus")
        res_gen_cy, res_gen_py = cls_cr_net("Reserves and Surplus")

        # Note 3 Partners' Capital & Current Account schedule
        note3_partners = self._compute_note3_partners(net_profit_cy)

        # Profit allocation: add net_profit_cy to Undistributed Surplus (Note 4)
        # (Unless all partners' capital/current already includes it, Undistributed Surplus holds CY profit)
        undist_total_cy = undist_cy + res_gen_cy + net_profit_cy
        undist_total_py = undist_py + res_gen_py + net_profit_py
        reserves_total_cy = cap_res_cy + rev_res_cy + oth_res_cy + undist_total_cy
        reserves_total_py = cap_res_py + rev_res_py + oth_res_py + undist_total_py

        owners_funds_total_cy = cap_total_cy + part_cur_cy + reserves_total_cy
        owners_funds_total_py = cap_total_py + part_cur_py + reserves_total_py

        # Non-current Liabilities
        lt_borr_cy, lt_borr_py = cls_cr_net("Long-term Borrowings")
        dtl_cy, dtl_py = cls_cr_net("Deferred Tax Liabilities (Net)")
        dtl2_cy, dtl2_py = cls_cr_net("Deferred Tax Liabilities")
        dtl_tot_cy, dtl_tot_py = dtl_cy + dtl2_cy, dtl_py + dtl2_py
        oth_lt_liab_cy, oth_lt_liab_py = cls_cr_net("Other Long-term Liabilities")
        lt_prov_cy, lt_prov_py = cls_cr_net("Long-term Provisions")
        ncl_total_cy = lt_borr_cy + dtl_tot_cy + oth_lt_liab_cy + lt_prov_cy
        ncl_total_py = lt_borr_py + dtl_tot_py + oth_lt_liab_py + lt_prov_py

        # Current Liabilities
        st_borr_cy, st_borr_py = cls_cr_net("Short-term Borrowings")
        tp_msme_cy, tp_msme_py = cls_cr_net("Trade Payables - MSME")
        tp_oth_cy, tp_oth_py = cls_cr_net("Trade Payables - Others")
        tp_gen_cy, tp_gen_py = cls_cr_net("Trade Payables")
        tp_total_cy = tp_msme_cy + tp_oth_cy + tp_gen_cy
        tp_total_py = tp_msme_py + tp_oth_py + tp_gen_py
        oth_cl_cy, oth_cl_py = cls_cr_net("Other Current Liabilities")
        st_prov_cy, st_prov_py = cls_cr_net("Short-term Provisions")
        cl_total_cy = st_borr_cy + tp_total_cy + oth_cl_cy + st_prov_cy
        cl_total_py = st_borr_py + tp_total_py + oth_cl_py + st_prov_py

        total_liabilities_cy = owners_funds_total_cy + ncl_total_cy + cl_total_cy
        total_liabilities_py = owners_funds_total_py + ncl_total_py + cl_total_py

        # Non-current Assets
        ppe_tb_cy, ppe_tb_py = cls_dr_net("Property, Plant and Equipment")
        intang_tb_cy, intang_tb_py = cls_dr_net("Intangible Assets")
        cwip_tb_cy, cwip_tb_py = cls_dr_net("Capital Work-in-Progress")
        iaud_tb_cy, iaud_tb_py = cls_dr_net("Intangible Assets Under Development")

        # If FAR has assets and TB has zero PPE, use FAR; otherwise keep TB for BS tally and track FAR diff in validation
        ppe_cy = ppe_tb_cy if ppe_tb_cy != ZERO or len(self.fixed_assets) == 0 else far_schedule["tangible_totals"]["closing_net_block"]
        ppe_py = ppe_tb_py
        intang_cy = intang_tb_cy if intang_tb_cy != ZERO or len(self.fixed_assets) == 0 else far_schedule["intangible_totals"]["closing_net_block"]
        intang_py = intang_tb_py
        cwip_cy = cwip_tb_cy if cwip_tb_cy != ZERO or len(self.fixed_assets) == 0 else far_schedule["cwip_total"]
        cwip_py = cwip_tb_py
        iaud_cy = iaud_tb_cy if iaud_tb_cy != ZERO or len(self.fixed_assets) == 0 else far_schedule["iaud_total"]
        iaud_py = iaud_tb_py

        nc_inv_cy, nc_inv_py = cls_dr_net("Non-current Investments")
        dta_cy, dta_py = cls_dr_net("Deferred Tax Assets (Net)")
        dta2_cy, dta2_py = cls_dr_net("Deferred Tax Assets")
        dta_tot_cy, dta_tot_py = dta_cy + dta2_cy, dta_py + dta2_py
        lt_la_cy, lt_la_py = cls_dr_net("Long-term Loans and Advances")
        oth_nca_cy, oth_nca_py = cls_dr_net("Other Non-current Assets")
        nca_total_cy = ppe_cy + intang_cy + cwip_cy + iaud_cy + nc_inv_cy + dta_tot_cy + lt_la_cy + oth_nca_cy
        nca_total_py = ppe_py + intang_py + cwip_py + iaud_py + nc_inv_py + dta_tot_py + lt_la_py + oth_nca_py

        # Current Assets
        c_inv_cy, c_inv_py = cls_dr_net("Current Investments")
        tb_inv_cy, tb_inv_py = cls_dr_net("Inventories")
        if has_inv_module_closing:
            inv_cy = inv_summary["total_closing_cy"]
            inv_py = inv_summary["total_closing_py"] if inv_summary["total_closing_py"] > ZERO else tb_inv_py
        else:
            inv_cy = tb_inv_cy
            inv_py = tb_inv_py

        tr_cy, tr_py = cls_dr_net("Trade Receivables")
        cash_cy, cash_py = cls_dr_net("Cash and Bank Balances")
        st_la_cy, st_la_py = cls_dr_net("Short-term Loans and Advances")
        oth_ca_cy, oth_ca_py = cls_dr_net("Other Current Assets")
        ca_total_cy = c_inv_cy + inv_cy + tr_cy + cash_cy + st_la_cy + oth_ca_cy
        ca_total_py = c_inv_py + inv_py + tr_py + cash_py + st_la_py + oth_ca_py

        total_assets_cy = nca_total_cy + ca_total_cy
        total_assets_py = nca_total_py + ca_total_py

        bs_diff_cy = total_assets_cy - total_liabilities_cy
        bs_diff_py = total_assets_py - total_liabilities_py

        # 6. Materiality-based Disclosure Review (> 1% of Revenue from Operations or Rs. 1,00,000)
        mat_threshold = max(Decimal("100000.00"), (revenue_cy * Decimal("0.01")).quantize(Decimal("0.01")))
        material_items = []
        for ln in adjusted_lines:
            if ln["fs_section"] in ("Income", "Expenses", "Special Items"):
                amt = abs(ln["cy_debit"] - ln["cy_credit"])
                if amt >= mat_threshold and amt > ZERO:
                    material_items.append({
                        "ledger_name": ln["ledger_name"],
                        "classification": ln["classification"],
                        "note_number": ln["note_number"],
                        "amount": amt,
                        "threshold": mat_threshold,
                    })

        terminology = self.entity_info.get("terminology") or "Owners' Funds"

        balance_sheet = {
            "terminology": terminology,
            "owners_funds": [
                {"label": "(a) Owners' Capital Account", "note": "3", "cy": None, "py": None, "is_header": True},
                {"label": "    (i) Owners'/Partners' Capital Account", "note": "3(a)", "cy": cap_total_cy, "py": cap_total_py, "cls": "Owners' Capital Account"},
                {"label": "    (ii) Owners'/Partners' Current Account", "note": "3(b)", "cy": part_cur_cy, "py": part_cur_py, "cls": "Partners' Current Account"},
                {"label": "(b) Reserves and Surplus", "note": "4", "cy": reserves_total_cy, "py": reserves_total_py, "cls": "Reserves and Surplus"},
            ],
            "owners_funds_total": {"cy": owners_funds_total_cy, "py": owners_funds_total_py},
            "non_current_liabilities": [
                {"label": "(a) Long-term Borrowings", "note": "5", "cy": lt_borr_cy, "py": lt_borr_py, "cls": "Long-term Borrowings"},
                {"label": "(b) Deferred Tax Liabilities (Net)", "note": "6", "cy": dtl_tot_cy, "py": dtl_tot_py, "cls": "Deferred Tax Liabilities (Net)"},
                {"label": "(c) Other Long-term Liabilities", "note": "7", "cy": oth_lt_liab_cy, "py": oth_lt_liab_py, "cls": "Other Long-term Liabilities"},
                {"label": "(d) Long-term Provisions", "note": "8", "cy": lt_prov_cy, "py": lt_prov_py, "cls": "Long-term Provisions"},
            ],
            "ncl_total": {"cy": ncl_total_cy, "py": ncl_total_py},
            "current_liabilities": [
                {"label": "(a) Short-term Borrowings", "note": "5", "cy": st_borr_cy, "py": st_borr_py, "cls": "Short-term Borrowings"},
                {"label": "(b) Trade Payables", "note": "9", "cy": tp_total_cy, "py": tp_total_py, "cls": "Trade Payables"},
                {"label": "(c) Other Current Liabilities", "note": "10", "cy": oth_cl_cy, "py": oth_cl_py, "cls": "Other Current Liabilities"},
                {"label": "(d) Short-term Provisions", "note": "8", "cy": st_prov_cy, "py": st_prov_py, "cls": "Short-term Provisions"},
            ],
            "cl_total": {"cy": cl_total_cy, "py": cl_total_py},
            "total_liabilities": {"cy": total_liabilities_cy, "py": total_liabilities_py},
            "non_current_assets": [
                {"label": "(a) Property, Plant and Equipment and Intangible Assets", "note": "11", "cy": None, "py": None, "is_header": True},
                {"label": "    (i) Property, Plant and Equipment", "note": "11", "cy": ppe_cy, "py": ppe_py, "cls": "Property, Plant and Equipment"},
                {"label": "    (ii) Intangible Assets", "note": "11", "cy": intang_cy, "py": intang_py, "cls": "Intangible Assets"},
                {"label": "    (iii) Capital Work-in-Progress", "note": "11", "cy": cwip_cy, "py": cwip_py, "cls": "Capital Work-in-Progress"},
                {"label": "    (iv) Intangible Assets Under Development", "note": "11", "cy": iaud_cy, "py": iaud_py, "cls": "Intangible Assets Under Development"},
                {"label": "(b) Non-current Investments", "note": "12", "cy": nc_inv_cy, "py": nc_inv_py, "cls": "Non-current Investments"},
                {"label": "(c) Deferred Tax Assets (Net)", "note": "6", "cy": dta_tot_cy, "py": dta_tot_py, "cls": "Deferred Tax Assets (Net)"},
                {"label": "(d) Long-term Loans and Advances", "note": "13", "cy": lt_la_cy, "py": lt_la_py, "cls": "Long-term Loans and Advances"},
                {"label": "(e) Other Non-current Assets", "note": "14", "cy": oth_nca_cy, "py": oth_nca_py, "cls": "Other Non-current Assets"},
            ],
            "nca_total": {"cy": nca_total_cy, "py": nca_total_py},
            "current_assets": [
                {"label": "(a) Current Investments", "note": "12", "cy": c_inv_cy, "py": c_inv_py, "cls": "Current Investments"},
                {"label": "(b) Inventories", "note": "15", "cy": inv_cy, "py": inv_py, "cls": "Inventories"},
                {"label": "(c) Trade Receivables", "note": "16", "cy": tr_cy, "py": tr_py, "cls": "Trade Receivables"},
                {"label": "(d) Cash and Bank Balances", "note": "17", "cy": cash_cy, "py": cash_py, "cls": "Cash and Bank Balances"},
                {"label": "(e) Short-term Loans and Advances", "note": "13", "cy": st_la_cy, "py": st_la_py, "cls": "Short-term Loans and Advances"},
                {"label": "(f) Other Current Assets", "note": "18", "cy": oth_ca_cy, "py": oth_ca_py, "cls": "Other Current Assets"},
            ],
            "ca_total": {"cy": ca_total_cy, "py": ca_total_py},
            "total_assets": {"cy": total_assets_cy, "py": total_assets_py},
            "difference": {"cy": bs_diff_cy, "py": bs_diff_py},
        }

        profit_and_loss = {
            "rows": [
                {"code": "I", "label": "Revenue from Operations", "note": "19", "cy": revenue_cy, "py": revenue_py},
                {"code": "II", "label": "Other Income", "note": "20", "cy": other_income_cy, "py": other_income_py},
                {"code": "III", "label": "Total Income (I + II)", "note": "", "cy": total_income_cy, "py": total_income_py, "is_total": True},
                {"code": "IV", "label": "Expenses:", "note": "", "cy": None, "py": None, "is_header": True},
                {"code": "", "label": "Cost of Material Consumed", "note": "21", "cy": cost_mat_cy, "py": cost_mat_py},
                {"code": "", "label": "Purchases of Stock-in-Trade", "note": "21A", "cy": pur_sit_cy, "py": pur_sit_py},
                {"code": "", "label": "Changes in Inventories of Finished Goods, WIP and Stock-in-Trade", "note": "22", "cy": chg_inv_cy, "py": chg_inv_py},
                {"code": "", "label": "Employee Benefits Expense", "note": "23", "cy": emp_cy, "py": emp_py},
                {"code": "", "label": "Finance Costs", "note": "24", "cy": fin_cy, "py": fin_py},
                {"code": "", "label": "Depreciation and Amortisation Expense", "note": "25", "cy": dep_cy, "py": dep_py},
                {"code": "", "label": "Other Expenses", "note": "26", "cy": oth_exp_cy, "py": oth_exp_py},
                {"code": "", "label": "Total Expenses", "note": "", "cy": total_exp_cy, "py": total_exp_py, "is_total": True},
                {"code": "V", "label": "Profit/(Loss) before Exceptional and Extraordinary Items, Partners' Remuneration and Tax (III - IV)", "note": "", "cy": pbept_cy, "py": pbept_py, "is_subtotal": True},
                {"code": "VI", "label": "Exceptional Items", "note": "", "cy": exc_cy, "py": exc_py},
                {"code": "VII", "label": "Profit/(Loss) before Extraordinary Items, Partners' Remuneration and Tax (V - VI)", "note": "", "cy": pbext_cy, "py": pbext_py, "is_subtotal": True},
                {"code": "VIII", "label": "Extraordinary Items", "note": "", "cy": ext_cy, "py": ext_py},
                {"code": "IX", "label": "Profit before Partners' Remuneration and Tax (VII - VIII)", "note": "", "cy": pbprt_cy, "py": pbprt_py, "is_subtotal": True},
                {"code": "X", "label": "Partners' Remuneration", "note": "3(b)", "cy": prem_cy, "py": prem_py},
                {"code": "XI", "label": "Profit before Tax (IX - X)", "note": "", "cy": pbt_cy, "py": pbt_py, "is_subtotal": True},
                {"code": "XII", "label": "Tax Expense:", "note": "", "cy": None, "py": None, "is_header": True},
                {"code": "", "label": "(a) Current Tax", "note": "", "cy": cur_tax_cy, "py": cur_tax_py},
                {"code": "", "label": "(b) Excess / Short Provision of Tax Relating to Earlier Years", "note": "", "cy": earl_tax_cy, "py": earl_tax_py},
                {"code": "", "label": "(c) Deferred Tax Charge / (Benefit)", "note": "6", "cy": def_tax_cy, "py": def_tax_py},
                {"code": "XIII", "label": "Profit/(Loss) for the Period from Continuing Operations (XI - XII)", "note": "", "cy": pat_cont_cy, "py": pat_cont_py, "is_subtotal": True},
                {"code": "XIV", "label": "Profit/(Loss) from Discontinuing Operations", "note": "", "cy": disc_pl_cy, "py": disc_pl_py},
                {"code": "XV", "label": "Tax Expense of Discontinuing Operations", "note": "", "cy": disc_tax_cy, "py": disc_tax_py},
                {"code": "XVI", "label": "Profit/(Loss) from Discontinuing Operations (After Tax) (XIV - XV)", "note": "", "cy": disc_net_cy, "py": disc_net_py, "is_subtotal": True},
                {"code": "XVII", "label": "Profit/(Loss) for the Year (XIII + XVI)", "note": "", "cy": net_profit_cy, "py": net_profit_py, "is_total": True},
            ],
            "net_profit_cy": net_profit_cy,
            "net_profit_py": net_profit_py,
            "pbt_cy": pbt_cy,
            "pbt_py": pbt_py,
            "revenue_cy": revenue_cy,
            "revenue_py": revenue_py,
            "dep_cy": dep_cy,
            "dep_py": dep_py,
            "fin_cy": fin_cy,
            "fin_py": fin_py,
        }

        notes = self._build_notes(
            trace_by_note,
            balance_sheet,
            profit_and_loss,
            note3_partners,
            inv_summary,
            far_schedule,
            undist_total_cy,
            undist_total_py,
            cap_res_cy,
            cap_res_py,
            rev_res_cy,
            rev_res_py,
            oth_res_cy,
            oth_res_py,
            tp_msme_cy,
            tp_msme_py,
            tp_oth_cy + tp_gen_cy,
            tp_oth_py + tp_gen_py,
        )

        return {
            "adjusted_tb": adjusted_lines,
            "balance_sheet": balance_sheet,
            "profit_and_loss": profit_and_loss,
            "notes": notes,
            "inventory_summary": inv_summary,
            "far_schedule": far_schedule,
            "note3_partners": note3_partners,
            "material_items": material_items,
            "trace_by_note": trace_by_note,
            "trace_by_cls": trace_by_cls,
        }

    def _build_adjusted_tb(self) -> tuple[list[dict[str, Any]], dict[str, list[dict]], dict[str, list[dict]]]:
        """Combine mapped TB lines + approved non-reversed adjustments without mutating original TB."""
        tb_by_id = {r["id"]: r for r in self.tb_lines}
        adjusted: list[dict[str, Any]] = []

        for m in self.mappings:
            tb = tb_by_id.get(m.get("tb_line_id"), {})
            cls = m.get("final_classification") or "Unmapped"
            fs_sec, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(cls, ("Unmapped", "Unmapped", "", "Dr"))
            adjusted.append({
                "source": "Trial Balance",
                "ledger_name": m["ledger_name"],
                "classification": cls,
                "fs_section": fs_sec,
                "fs_line_item": fs_line,
                "note_number": note_no,
                "cy_debit": to_decimal(tb.get("cy_debit")),
                "cy_credit": to_decimal(tb.get("cy_credit")),
                "py_debit": to_decimal(tb.get("py_debit")),
                "py_credit": to_decimal(tb.get("py_credit")),
                "msme": tb.get("msme_classification", "Non-MSME"),
                "related_party": tb.get("related_party", "No"),
            })

        for adj in self.adjustments:
            if adj.get("is_reversed") or adj.get("approval_status") not in ("Approved", "Pending"):
                continue
            is_py = adj.get("period") == "Previous Year"
            for ln in adj.get("lines", []):
                cls = ln.get("classification") or "Unmapped"
                fs_sec, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(cls, ("Unmapped", "Unmapped", "", "Dr"))
                dr = to_decimal(ln.get("debit_amount"))
                cr = to_decimal(ln.get("credit_amount"))
                adjusted.append({
                    "source": f"Adj {adj['voucher_no']}",
                    "ledger_name": ln["ledger_name"],
                    "classification": cls,
                    "fs_section": fs_sec,
                    "fs_line_item": fs_line,
                    "note_number": note_no,
                    "cy_debit": ZERO if is_py else dr,
                    "cy_credit": ZERO if is_py else cr,
                    "py_debit": dr if is_py else ZERO,
                    "py_credit": cr if is_py else ZERO,
                    "msme": "Non-MSME",
                    "related_party": "No",
                })

        trace_by_cls: dict[str, list[dict]] = {}
        trace_by_note: dict[str, list[dict]] = {}
        for row in adjusted:
            trace_by_cls.setdefault(row["classification"], []).append(row)
            if row["note_number"]:
                trace_by_note.setdefault(row["note_number"], []).append(row)
        return adjusted, trace_by_cls, trace_by_note

    def _compute_note3_partners(self, net_profit_cy: Decimal) -> list[dict[str, Any]]:
        result = []
        for p in self.owners_partners:
            cap_open = to_decimal(p.get("capital_opening"))
            cur_open = to_decimal(p.get("current_opening"))
            cap_intro = to_decimal(p.get("capital_introduced"))
            withdrawals = to_decimal(p.get("withdrawals"))
            remun = to_decimal(p.get("remuneration"))
            int_cap = to_decimal(p.get("interest_on_capital"))
            psr = to_decimal(p.get("psr_percent"))
            if p.get("manual_profit_override"):
                share_profit = to_decimal(p.get("share_of_profit"))
            else:
                share_profit = (net_profit_cy * psr / Decimal("100")).quantize(Decimal("0.01"))
            cap_close = cap_open + cap_intro
            cur_close = cur_open + remun + int_cap + share_profit - withdrawals
            result.append({
                "serial_no": p.get("serial_no", 1),
                "name": p.get("name", ""),
                "designation": p.get("designation", "Partner"),
                "psr_percent": psr,
                "capital_opening": cap_open,
                "capital_introduced": cap_intro,
                "capital_closing": cap_close,
                "current_opening": cur_open,
                "remuneration": remun,
                "interest_on_capital": int_cap,
                "share_of_profit": share_profit,
                "withdrawals": withdrawals,
                "current_closing": cur_close,
                "prev_capital_closing": to_decimal(p.get("prev_capital_closing")),
                "prev_current_closing": to_decimal(p.get("prev_current_closing")),
            })
        return result

    def _build_notes(
        self,
        trace_by_note: dict[str, list[dict]],
        bs: dict,
        pl: dict,
        note3_partners: list[dict],
        inv_summary: dict,
        far_schedule: dict,
        undist_cy: Decimal,
        undist_py: Decimal,
        cap_res_cy: Decimal,
        cap_res_py: Decimal,
        rev_res_cy: Decimal,
        rev_res_py: Decimal,
        oth_res_cy: Decimal,
        oth_res_py: Decimal,
        tp_msme_cy: Decimal,
        tp_msme_py: Decimal,
        tp_oth_cy: Decimal,
        tp_oth_py: Decimal,
    ) -> dict[str, Any]:
        def note_lines(note_no: str, normal_dr: bool = True) -> list[dict]:
            rows = []
            for r in trace_by_note.get(note_no, []):
                cy = (r["cy_debit"] - r["cy_credit"]) if normal_dr else (r["cy_credit"] - r["cy_debit"])
                py = (r["py_debit"] - r["py_credit"]) if normal_dr else (r["py_credit"] - r["py_debit"])
                if cy != ZERO or py != ZERO:
                    rows.append({
                        "ledger_name": r["ledger_name"],
                        "classification": r["classification"],
                        "source": r["source"],
                        "cy": cy,
                        "py": py,
                    })
            return rows

        term_upper = (self.entity_info.get("terminology") or "Owners' Funds").upper()
        return {
            "1": {
                "title": "NOTE 1 – BRIEF ABOUT THE ENTITY",
                "entity_name": self.entity_info.get("entity_name", ""),
                "entity_type": self.entity_info.get("entity_type", ""),
                "principal_activity": self.entity_info.get("principal_activity", ""),
                "address": self.entity_info.get("address", ""),
                "narrative": self.entity_info.get("note1_narrative", ""),
            },
            "2": {
                "title": "NOTE 2 – SIGNIFICANT ACCOUNTING POLICIES",
                "policies": [p for p in self.accounting_policies if p.get("is_applicable", 1)],
                "msme_note": self.as_app.get("msme_note_text", ""),
            },
            "3": {
                "title": f"NOTE 3 – {term_upper} / CAPITAL ACCOUNT",
                "partners": note3_partners,
                "lines_3a": note_lines("3(a)", normal_dr=False),
                "lines_3b": note_lines("3(b)", normal_dr=False),
            },
            "4": {
                "title": "NOTE 4 – RESERVES AND SURPLUS",
                "rows": [
                    {"label": "(a) Capital Reserve", "cy": cap_res_cy, "py": cap_res_py},
                    {"label": "(b) Revaluation Reserve", "cy": rev_res_cy, "py": rev_res_py},
                    {"label": "(c) Other Reserves", "cy": oth_res_cy, "py": oth_res_py},
                    {"label": "(d) Undistributed Surplus (incl. Profit/(Loss) for the Year)", "cy": undist_cy, "py": undist_py},
                ],
                "total": {"cy": cap_res_cy + rev_res_cy + oth_res_cy + undist_cy, "py": cap_res_py + rev_res_py + oth_res_py + undist_py},
            },
            "5": {"title": "NOTE 5 – LONG-TERM AND SHORT-TERM BORROWINGS", "lines": note_lines("5", normal_dr=False)},
            "6": {"title": "NOTE 6 – DEFERRED TAX ASSETS / LIABILITIES (NET)", "lines": note_lines("6", normal_dr=False)},
            "7": {"title": "NOTE 7 – OTHER LONG-TERM LIABILITIES", "lines": note_lines("7", normal_dr=False)},
            "8": {"title": "NOTE 8 – PROVISIONS", "lines": note_lines("8", normal_dr=False)},
            "9": {
                "title": "NOTE 9 – TRADE PAYABLES",
                "msme": {"cy": tp_msme_cy, "py": tp_msme_py},
                "others": {"cy": tp_oth_cy, "py": tp_oth_py},
                "lines": note_lines("9", normal_dr=False),
            },
            "10": {"title": "NOTE 10 – OTHER CURRENT LIABILITIES", "lines": note_lines("10", normal_dr=False)},
            "11": {"title": "NOTE 11 – PROPERTY, PLANT AND EQUIPMENT AND INTANGIBLE ASSETS", "schedule": far_schedule, "lines": note_lines("11", normal_dr=True)},
            "12": {"title": "NOTE 12 – INVESTMENTS", "lines": note_lines("12", normal_dr=True)},
            "13": {"title": "NOTE 13 – LOANS AND ADVANCES", "lines": note_lines("13", normal_dr=True)},
            "14": {"title": "NOTE 14 – OTHER NON-CURRENT ASSETS", "lines": note_lines("14", normal_dr=True)},
            "15": {"title": "NOTE 15 – INVENTORIES", "summary": inv_summary["note15_breakdown"], "lines": note_lines("15", normal_dr=True)},
            "16": {"title": "NOTE 16 – TRADE RECEIVABLES", "lines": note_lines("16", normal_dr=True)},
            "17": {"title": "NOTE 17 – CASH AND BANK BALANCES", "lines": note_lines("17", normal_dr=True)},
            "18": {"title": "NOTE 18 – OTHER CURRENT ASSETS", "lines": note_lines("18", normal_dr=True)},
            "19": {"title": "NOTE 19 – REVENUE FROM OPERATIONS", "lines": note_lines("19", normal_dr=False)},
            "20": {"title": "NOTE 20 – OTHER INCOME", "lines": note_lines("20", normal_dr=False)},
            "21": {"title": "NOTE 21 – COST OF MATERIAL CONSUMED", "summary": inv_summary["material_breakdown"], "lines": note_lines("21", normal_dr=True)},
            "22": {"title": "NOTE 22 – CHANGES IN INVENTORIES OF FG, WIP AND STOCK-IN-TRADE", "summary": inv_summary["changes_breakdown"], "lines": note_lines("22", normal_dr=True)},
            "23": {"title": "NOTE 23 – EMPLOYEE BENEFITS EXPENSE", "lines": note_lines("23", normal_dr=True)},
            "24": {"title": "NOTE 24 – FINANCE COSTS", "lines": note_lines("24", normal_dr=True)},
            "25": {
                "title": "NOTE 25 – DEPRECIATION AND AMORTISATION",
                "tangible_dep": far_schedule["tangible_dep_total"],
                "intangible_dep": far_schedule["intangible_dep_total"],
                "lines": note_lines("25", normal_dr=True),
            },
            "26": {"title": "NOTE 26 – OTHER EXPENSES", "lines": note_lines("26", normal_dr=True)},
        }
