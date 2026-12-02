"""Core deterministic Financial Statement Preparation Engine (ICAI Guidance Note)."""
from decimal import Decimal
from typing import Any
from app.models.enums import ICAI_CLASSIFICATIONS
from app.utils.decimal_utils import ZERO, to_decimal
from app.engine.inventory_engine import compute_inventory_summary
from app.engine.depreciation_engine import compute_note11_schedule
from app.engine.icai_note_mapper import map_note_to_icai_particulars, strip_note_prefix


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
        cwip_schedule: dict[str, Any] | None = None,
        as_disclosures: list[dict[str, Any]] | None = None,
        note3_py: dict[str, Any] | None = None,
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
        self.cwip_schedule = cwip_schedule or {}
        self.as_disclosures = as_disclosures or []
        self.note3_py = note3_py or {}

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

        # Profit allocation: for Proprietorship, Partnership Firms & HUF, automatically credit
        # Net Profit/(Loss) to Owners'/Partners' Capital Account (Note 3a) unless disabled.
        etype = self.entity_info.get("entity_type", "Proprietorship")
        credit_to_cap = etype in (
            "Proprietorship",
            "Partnership Firm – Registered",
            "Partnership Firm – Unregistered",
            "Hindu Undivided Family",
        )
        if credit_to_cap:
            cap_total_cy += net_profit_cy
            cap_total_py += net_profit_py
            undist_total_cy = undist_cy + res_gen_cy
            undist_total_py = undist_py + res_gen_py
        else:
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

        active_notes, note_map = self._renumber_non_blank_notes(
            notes, balance_sheet, profit_and_loss, inv_summary, far_schedule
        )

        annexures = self._build_annexures(active_notes)

        active_as_disclosures: list[dict[str, Any]] = []
        for ad in self.as_disclosures:
            if not ad.get("is_selected"):
                continue
            has_txt = bool(str(ad.get("disclosure_text_cy", "")).strip() or str(ad.get("disclosure_text_py", "")).strip())
            has_amt = to_decimal(ad.get("cy_amount", "0.00")) != ZERO or to_decimal(ad.get("py_amount", "0.00")) != ZERO
            if has_txt or has_amt:
                active_as_disclosures.append(ad)

        return {
            "adjusted_tb": adjusted_lines,
            "balance_sheet": balance_sheet,
            "profit_and_loss": profit_and_loss,
            "notes": notes,
            "active_notes": active_notes,
            "note_map": note_map,
            "as_disclosures": active_as_disclosures,
            "annexures": annexures,
            "inventory_summary": inv_summary,
            "far_schedule": far_schedule,
            "note3_partners": note3_partners,
            "material_items": material_items,
            "trace_by_note": trace_by_note,
            "trace_by_cls": trace_by_cls,
        }

    def _build_annexures(self, active_notes: list[tuple[str, str, dict[str, Any]]]) -> list[dict[str, Any]]:
        """Build separate ledger-wise Annexures at the end for every active Note with ledger lines."""
        annexures: list[dict[str, Any]] = []
        seq = 1
        for new_k, orig_k, nobj in active_notes:
            if orig_k in ("1", "2", "4", "11"):
                continue
            lines = nobj.get("lines", [])
            if orig_k == "3":
                lines = nobj.get("lines_3a", []) + nobj.get("lines_3b", [])
            if not lines:
                continue
            tot_cy = sum((to_decimal(ln.get("cy")) for ln in lines), ZERO)
            tot_py = sum((to_decimal(ln.get("py")) for ln in lines), ZERO)
            # Strip "NOTE X – " prefix for clean Annexure title
            base_title = nobj.get("title", f"Note {new_k}")
            if "–" in base_title:
                base_title = base_title.split("–", 1)[1].strip()
            # Build Note header-wise groups with sub-totals
            groups: list[dict[str, Any]] = []
            if orig_k == "3":
                if nobj.get("lines_3a"):
                    l3a = nobj["lines_3a"]
                    groups.append({
                        "header": "Owners'/Partners' Capital Account",
                        "lines": l3a,
                        "subtotal_cy": sum((to_decimal(x.get("cy")) for x in l3a), ZERO),
                        "subtotal_py": sum((to_decimal(x.get("py")) for x in l3a), ZERO),
                    })
                if nobj.get("lines_3b"):
                    l3b = nobj["lines_3b"]
                    groups.append({
                        "header": "Owners'/Partners' Current Account",
                        "lines": l3b,
                        "subtotal_cy": sum((to_decimal(x.get("cy")) for x in l3b), ZERO),
                        "subtotal_py": sum((to_decimal(x.get("py")) for x in l3b), ZERO),
                    })
            elif orig_k == "9":
                msme_l = [x for x in lines if x.get("classification") == "Trade Payables - MSME"]
                oth_l = [x for x in lines if x.get("classification") != "Trade Payables - MSME"]
                if msme_l:
                    groups.append({
                        "header": "Total outstanding dues of micro, small and medium enterprises",
                        "lines": msme_l,
                        "subtotal_cy": sum((to_decimal(x.get("cy")) for x in msme_l), ZERO),
                        "subtotal_py": sum((to_decimal(x.get("py")) for x in msme_l), ZERO),
                    })
                if oth_l:
                    groups.append({
                        "header": "Total outstanding dues of creditors other than micro, small and medium enterprises",
                        "lines": oth_l,
                        "subtotal_cy": sum((to_decimal(x.get("cy")) for x in oth_l), ZERO),
                        "subtotal_py": sum((to_decimal(x.get("py")) for x in oth_l), ZERO),
                    })
            else:
                for nr in nobj.get("rows", []):
                    if nr.get("ledgers"):
                        groups.append({
                            "header": nr["label"],
                            "lines": nr["ledgers"],
                            "subtotal_cy": nr["cy"],
                            "subtotal_py": nr["py"],
                        })
            if not groups:
                groups.append({
                    "header": base_title,
                    "lines": lines,
                    "subtotal_cy": tot_cy,
                    "subtotal_py": tot_py,
                })

            annexures.append({
                "annexure_no": f"Annexure {seq}",
                "note_ref": new_k,
                "orig_note": orig_k,
                "title": f"ANNEXURE {seq} (Ref: Note {new_k}) – LEDGER-WISE DETAILS OF {base_title}",
                "lines": lines,
                "groups": groups,
                "total_cy": tot_cy,
                "total_py": tot_py,
            })
            seq += 1
        return annexures

    def _is_note_non_blank(self, nkey: str, nobj: dict[str, Any], inv_summary: dict, far_schedule: dict) -> bool:
        if nkey in ("1", "2"):
            return True
        if nkey == "3":
            return bool(nobj.get("partners") or nobj.get("lines_3a") or nobj.get("lines_3b"))
        if nkey == "4":
            return any(r["cy"] != ZERO or r["py"] != ZERO for r in nobj.get("rows", []))
        if nkey == "11":
            sched = nobj.get("schedule", far_schedule)
            cw = nobj.get("cwip_schedule", {})
            has_cwip = any(
                to_decimal(cw.get(k)) != ZERO
                for k in ("opening_cy", "additions_cy", "capitalized_cy", "closing_cy", "opening_py", "additions_py", "capitalized_py", "closing_py")
            )
            return bool(
                sched.get("tangible_by_class")
                or sched.get("intangible_by_class")
                or sched.get("cwip_total", ZERO) != ZERO
                or sched.get("iaud_total", ZERO) != ZERO
                or nobj.get("lines")
                or has_cwip
            )
        if nkey == "15":
            return bool(nobj.get("lines") or inv_summary.get("total_closing_cy", ZERO) != ZERO or inv_summary.get("total_closing_py", ZERO) != ZERO)
        if nkey == "21":
            return bool(nobj.get("lines") or inv_summary.get("total_material_consumed_cy", ZERO) != ZERO)
        if nkey == "22":
            return bool(nobj.get("lines") or inv_summary.get("total_changes_cy", ZERO) != ZERO)
        if nkey == "25":
            return bool(nobj.get("lines") or nobj.get("tangible_dep", ZERO) != ZERO or nobj.get("intangible_dep", ZERO) != ZERO)
        return bool(nobj.get("lines"))

    def _renumber_non_blank_notes(
        self,
        notes: dict[str, Any],
        balance_sheet: dict[str, Any],
        profit_and_loss: dict[str, Any],
        inv_summary: dict[str, Any],
        far_schedule: dict[str, Any],
    ) -> tuple[list[tuple[str, str, dict[str, Any]]], dict[str, str]]:
        """Filter out blank notes and renumber succeeding notes sequentially (1..N) in FS appearance order."""
        ordered_orig: list[str] = ["1", "2"]
        seen: set[str] = {"1", "2"}

        for sec in ("owners_funds", "non_current_liabilities", "current_liabilities", "non_current_assets", "current_assets"):
            for item in balance_sheet.get(sec, []):
                if item.get("is_header"):
                    continue
                if to_decimal(item.get("cy")) == ZERO and to_decimal(item.get("py")) == ZERO:
                    continue
                base = str(item.get("note", "")).split("(")[0].strip()
                if base.isdigit() and base not in seen:
                    seen.add(base)
                    ordered_orig.append(base)

        for row in profit_and_loss.get("rows", []):
            if to_decimal(row.get("cy")) == ZERO and to_decimal(row.get("py")) == ZERO:
                continue
            base = str(row.get("note", "")).split("(")[0].strip()
            if base.isdigit() and base not in seen:
                seen.add(base)
                ordered_orig.append(base)

        for i in range(1, 27):
            k = str(i)
            if k not in seen:
                seen.add(k)
                ordered_orig.append(k)

        note_map: dict[str, str] = {}
        active_notes: list[tuple[str, str, dict[str, Any]]] = []
        seq = 1
        for old_k in ordered_orig:
            nobj = notes.get(old_k)
            if not nobj:
                continue
            if not self._is_note_non_blank(old_k, nobj, inv_summary, far_schedule):
                nobj["is_blank"] = True
                continue
            new_k = str(seq)
            seq += 1
            nobj["is_blank"] = False
            nobj["orig_number"] = old_k
            nobj["display_number"] = new_k
            # Update title prefix "NOTE X – ..." -> "NOTE Y – ..."
            old_prefix = f"NOTE {old_k} –"
            if nobj.get("title", "").startswith(old_prefix):
                nobj["title"] = f"NOTE {new_k} –" + nobj["title"][len(old_prefix):]
            note_map[old_k] = new_k
            if old_k == "3":
                note_map["3(a)"] = f"{new_k}(a)"
                note_map["3(b)"] = f"{new_k}(b)"
            active_notes.append((new_k, old_k, nobj))

        # Remap note references in Balance Sheet and Statement of P&L
        for sec in ("owners_funds", "non_current_liabilities", "current_liabilities", "non_current_assets", "current_assets"):
            for item in balance_sheet.get(sec, []):
                old_n = item.get("note", "")
                if old_n:
                    item["orig_note"] = old_n
                    item["note"] = note_map.get(old_n, "")

        for row in profit_and_loss.get("rows", []):
            old_n = row.get("note", "")
            if old_n and old_n != "P&L":
                row["orig_note"] = old_n
                row["note"] = note_map.get(old_n, "")

        return active_notes, note_map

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
                "note_grouping": m.get("eff_note_grouping_cy") or tb.get("note_grouping_cy", ""),
                "sub_note_grouping": m.get("eff_sub_note_grouping_cy") or tb.get("sub_note_grouping_cy", ""),
                "annexure_grouping": m.get("eff_annexure_grouping_cy") or tb.get("annexure_grouping_cy", ""),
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
            prev_cap_close = to_decimal(p.get("prev_capital_closing"))
            if prev_cap_close == ZERO and cap_open != ZERO:
                prev_cap_close = cap_open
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
                "prev_capital_closing": prev_cap_close,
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
                        "note_grouping": r.get("note_grouping", ""),
                        "sub_note_grouping": r.get("sub_note_grouping", ""),
                        "annexure_grouping": r.get("annexure_grouping", ""),
                        "cy": cy,
                        "py": py,
                    })
            return rows

        term_upper = (self.entity_info.get("terminology") or "Owners' Funds").upper()

        def _std_note(orig_no: str, title: str, normal_dr: bool) -> dict[str, Any]:
            raw = note_lines(orig_no, normal_dr=normal_dr)
            return {
                "title": title,
                "rows": map_note_to_icai_particulars(orig_no, raw),
                "lines": raw,
            }

        # Note 9 Trade Payables (ICAI prescribed MSMED split)
        n9_lines = note_lines("9", normal_dr=False)
        n9_rows = []
        if tp_msme_cy != ZERO or tp_msme_py != ZERO:
            n9_rows.append({"label": "Total outstanding dues of micro, small and medium enterprises", "cy": tp_msme_cy, "py": tp_msme_py})
        if tp_oth_cy != ZERO or tp_oth_py != ZERO:
            n9_rows.append({"label": "Total outstanding dues of creditors other than micro, small and medium enterprises", "cy": tp_oth_cy, "py": tp_oth_py})

        # Note 15 Inventories (ICAI prescribed particulars)
        n15_lines = note_lines("15", normal_dr=True)
        n15_rows = []
        inv_n15_labels = [
            ("Raw Material", "Raw materials"),
            ("Work-in-Progress", "Work-in-progress"),
            ("Finished Goods", "Finished goods"),
            ("Stock-in-Trade", "Stock-in-trade"),
            ("Stores and Spares", "Stores and spares"),
            ("Loose Tools", "Loose Tools"),
            ("Other Inventories", "Others (Specify nature)"),
        ]
        for cat_k, lbl in inv_n15_labels:
            d = inv_summary["note15_breakdown"].get(cat_k, {})
            cy_v, py_v = d.get("closing", ZERO), d.get("prev_closing", ZERO)
            if cy_v != ZERO or py_v != ZERO:
                n15_rows.append({"label": lbl, "cy": cy_v, "py": py_v})
        if not n15_rows and n15_lines:
            n15_rows = [{"label": "Finished goods / Inventories", "cy": sum((l["cy"] for l in n15_lines), ZERO), "py": sum((l["py"] for l in n15_lines), ZERO)}]

        # Note 21 Cost of Material Consumed
        n21_lines = note_lines("21", normal_dr=True) + note_lines("21A", normal_dr=True)
        n21_rows = []
        for mc, lbl in [("Raw Material", "Cost of raw material consumed"), ("Packing Material", "Packing material consumed"), ("Other Materials", "Other materials consumed")]:
            d = inv_summary["material_breakdown"].get(mc, {})
            if d.get("consumed", ZERO) != ZERO:
                n21_rows.append({"label": lbl, "cy": d["consumed"], "py": ZERO})
        if not n21_rows and n21_lines:
            n21_rows = [{"label": "Cost of material consumed / Purchases of stock-in-trade", "cy": sum((l["cy"] for l in n21_lines), ZERO), "py": sum((l["py"] for l in n21_lines), ZERO)}]

        # Note 22 Changes in Inventories
        n22_lines = note_lines("22", normal_dr=True)
        n22_rows = []
        for cc, lbl in [("Stock-in-Trade", "Stock-in-trade"), ("Work-in-Progress", "Work in progress"), ("Finished Goods", "Finished goods")]:
            d = inv_summary["changes_breakdown"].get(cc, {})
            if d.get("change", ZERO) != ZERO:
                n22_rows.append({"label": lbl, "cy": d["change"], "py": ZERO})
        if not n22_rows and n22_lines:
            n22_rows = [{"label": "(Increase)/decrease in inventories of finished goods, WIP and stock-in-trade", "cy": sum((l["cy"] for l in n22_lines), ZERO), "py": sum((l["py"] for l in n22_lines), ZERO)}]

        # Note 25 Depreciation
        n25_lines = note_lines("25", normal_dr=True)
        n25_rows = []
        if far_schedule["tangible_dep_total"] != ZERO:
            n25_rows.append({"label": "Depreciation on tangible assets (Refer note 11)", "cy": far_schedule["tangible_dep_total"], "py": ZERO})
        if far_schedule["intangible_dep_total"] != ZERO:
            n25_rows.append({"label": "Depreciation on intangible assets (Refer note 11)", "cy": far_schedule["intangible_dep_total"], "py": ZERO})
        if not n25_rows and n25_lines:
            n25_rows = [{"label": "Depreciation on tangible assets (Refer note 11)", "cy": sum((l["cy"] for l in n25_lines), ZERO), "py": sum((l["py"] for l in n25_lines), ZERO)}]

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
                "py_summary": {
                    "opening": to_decimal(self.note3_py.get("opening")),
                    "capital_introduced": to_decimal(self.note3_py.get("capital_introduced")),
                    "remuneration": to_decimal(self.note3_py.get("remuneration")),
                    "interest": to_decimal(self.note3_py.get("interest")),
                    "withdrawals": to_decimal(self.note3_py.get("withdrawals")),
                    "share_of_profit": to_decimal(self.note3_py.get("share_of_profit")),
                    "closing": (
                        to_decimal(self.note3_py.get("closing"))
                        if to_decimal(self.note3_py.get("closing")) != ZERO
                        else (
                            (
                                to_decimal(self.note3_py.get("opening"))
                                + to_decimal(self.note3_py.get("capital_introduced"))
                                + to_decimal(self.note3_py.get("remuneration"))
                                + to_decimal(self.note3_py.get("interest"))
                                - to_decimal(self.note3_py.get("withdrawals"))
                                + to_decimal(self.note3_py.get("share_of_profit"))
                            )
                            if any(
                                to_decimal(self.note3_py.get(k)) != ZERO
                                for k in ("opening", "capital_introduced", "remuneration", "interest", "withdrawals", "share_of_profit")
                            )
                            else sum((p["prev_capital_closing"] for p in note3_partners), ZERO)
                        )
                    ),
                },
                "lines_3a": note_lines("3(a)", normal_dr=False) + (
                    [{"ledger_name": "Net Profit/(Loss) for the Year credited to Capital Account", "classification": "Owners' Capital Account", "source": "Statement of P&L", "cy": pl["net_profit_cy"], "py": pl["net_profit_py"]}]
                    if self.entity_info.get("entity_type", "Proprietorship") in (
                        "Proprietorship", "Partnership Firm – Registered", "Partnership Firm – Unregistered", "Hindu Undivided Family"
                    ) and (pl["net_profit_cy"] != ZERO or pl["net_profit_py"] != ZERO)
                    else []
                ),
                "lines_3b": note_lines("3(b)", normal_dr=False),
            },
            "4": {
                "title": "NOTE 4 – RESERVES AND SURPLUS",
                "rows": [
                    {"label": "Capital Reserve", "cy": cap_res_cy, "py": cap_res_py},
                    {"label": "Revaluation Reserve", "cy": rev_res_cy, "py": rev_res_py},
                    {"label": "Other Reserve (Please specify)", "cy": oth_res_cy, "py": oth_res_py},
                    {"label": "Undistributed Surplus (Balance from statement of profit and loss)", "cy": undist_cy, "py": undist_py},
                ],
                "total": {"cy": cap_res_cy + rev_res_cy + oth_res_cy + undist_cy, "py": cap_res_py + rev_res_py + oth_res_py + undist_py},
            },
            "5": _std_note("5", "NOTE 5 – BORROWINGS", normal_dr=False),
            "6": _std_note("6", "NOTE 6 – DEFERRED TAX LIABILITIES/(ASSET) (NET)", normal_dr=False),
            "7": _std_note("7", "NOTE 7 – OTHER LONG-TERM LIABILITIES", normal_dr=False),
            "8": _std_note("8", "NOTE 8 – PROVISIONS", normal_dr=False),
            "9": {
                "title": "NOTE 9 – TRADE PAYABLES",
                "msme": {"cy": tp_msme_cy, "py": tp_msme_py},
                "others": {"cy": tp_oth_cy, "py": tp_oth_py},
                "rows": n9_rows,
                "lines": n9_lines,
            },
            "10": _std_note("10", "NOTE 10 – OTHER CURRENT LIABILITIES", normal_dr=False),
            "11": {
                "title": "NOTE 11 – PROPERTY, PLANT AND EQUIPMENT AND INTANGIBLE ASSETS",
                "schedule": far_schedule,
                "cwip_schedule": {
                    "opening_cy": to_decimal(self.cwip_schedule.get("opening_cy")),
                    "additions_cy": to_decimal(self.cwip_schedule.get("additions_cy")),
                    "capitalized_cy": to_decimal(self.cwip_schedule.get("capitalized_cy")),
                    "closing_cy": to_decimal(self.cwip_schedule.get("closing_cy")),
                    "opening_py": to_decimal(self.cwip_schedule.get("opening_py")),
                    "additions_py": to_decimal(self.cwip_schedule.get("additions_py")),
                    "capitalized_py": to_decimal(self.cwip_schedule.get("capitalized_py")),
                    "closing_py": to_decimal(self.cwip_schedule.get("closing_py")),
                },
                "lines": note_lines("11", normal_dr=True),
            },
            "12": _std_note("12", "NOTE 12 – INVESTMENTS - NON CURRENT AND CURRENT", normal_dr=True),
            "13": _std_note("13", "NOTE 13 – LOANS AND ADVANCES", normal_dr=True),
            "14": _std_note("14", "NOTE 14 – OTHER NON-CURRENT ASSETS", normal_dr=True),
            "15": {"title": "NOTE 15 – INVENTORIES", "summary": inv_summary["note15_breakdown"], "rows": n15_rows, "lines": n15_lines},
            "16": _std_note("16", "NOTE 16 – TRADE RECEIVABLES", normal_dr=True),
            "17": _std_note("17", "NOTE 17 – CASH AND BANK BALANCES", normal_dr=True),
            "18": _std_note("18", "NOTE 18 – OTHER CURRENT ASSETS", normal_dr=True),
            "19": _std_note("19", "NOTE 19 – REVENUE FROM OPERATIONS", normal_dr=False),
            "20": _std_note("20", "NOTE 20 – OTHER INCOME", normal_dr=False),
            "21": {"title": "NOTE 21 – COST OF MATERIAL CONSUMED", "summary": inv_summary["material_breakdown"], "rows": n21_rows, "lines": n21_lines},
            "22": {"title": "NOTE 22 – CHANGES IN INVENTORIES OF FINISHED GOODS, WORK IN PROGRESS AND STOCK-IN TRADE", "summary": inv_summary["changes_breakdown"], "rows": n22_rows, "lines": n22_lines},
            "23": _std_note("23", "NOTE 23 – EMPLOYEE BENEFITS EXPENSE", normal_dr=True),
            "24": _std_note("24", "NOTE 24 – FINANCE COST", normal_dr=True),
            "25": {
                "title": "NOTE 25 – DEPRECIATION AND AMORTIZATION EXPENSE",
                "tangible_dep": far_schedule["tangible_dep_total"],
                "intangible_dep": far_schedule["intangible_dep_total"],
                "rows": n25_rows,
                "lines": n25_lines,
            },
            "26": _std_note("26", "NOTE 26 – OTHER EXPENSES", normal_dr=True),
        }
