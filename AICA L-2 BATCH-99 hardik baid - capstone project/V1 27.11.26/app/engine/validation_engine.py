"""Comprehensive Validation and Review Engine (Section 16)."""
from decimal import Decimal
from typing import Any
from app.utils.decimal_utils import ZERO, to_decimal


class ValidationEngine:
    """Runs all Trial Balance, Balance Sheet, P&L, Notes, and Classification checks."""

    def __init__(
        self,
        entity_info: dict[str, Any],
        owners_partners: list[dict[str, Any]],
        tb_lines: list[dict[str, Any]],
        mappings: list[dict[str, Any]],
        adjustments: list[dict[str, Any]],
        fixed_assets: list[dict[str, Any]],
        fs_result: dict[str, Any],
    ):
        self.entity_info = entity_info or {}
        self.owners_partners = owners_partners or []
        self.tb_lines = tb_lines or []
        self.mappings = mappings or []
        self.adjustments = adjustments or []
        self.fixed_assets = fixed_assets or []
        self.fs = fs_result

    def run_all_checks(self) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []

        # A. Trial Balance Checks
        cy_dr = sum((to_decimal(r.get("cy_debit")) for r in self.tb_lines), ZERO)
        cy_cr = sum((to_decimal(r.get("cy_credit")) for r in self.tb_lines), ZERO)
        tb_diff = cy_dr - cy_cr
        issues.append({
            "code": "TB_TALLY_CY",
            "category": "Trial Balance",
            "title": "Current Year Trial Balance Tally",
            "status": "Passed" if tb_diff == ZERO and len(self.tb_lines) > 0 else "Error",
            "message": "Trial Balance tallies." if tb_diff == ZERO and self.tb_lines else (
                "No Trial Balance imported." if not self.tb_lines else f"Current Year TB out of balance by Rs. {tb_diff:,.2f}"
            ),
        })

        py_dr = sum((to_decimal(r.get("py_debit")) for r in self.tb_lines), ZERO)
        py_cr = sum((to_decimal(r.get("py_credit")) for r in self.tb_lines), ZERO)
        py_diff = py_dr - py_cr
        if py_dr > ZERO or py_cr > ZERO:
            issues.append({
                "code": "TB_TALLY_PY",
                "category": "Trial Balance",
                "title": "Previous Year Trial Balance Tally",
                "status": "Passed" if py_diff == ZERO else "Warning",
                "message": "Previous year TB tallies." if py_diff == ZERO else f"Previous Year TB difference: Rs. {py_diff:,.2f}",
            })

        unmapped = [m for m in self.mappings if m.get("mapping_status") == "Unmapped"]
        issues.append({
            "code": "TB_UNMAPPED",
            "category": "Trial Balance",
            "title": "Unmapped Ledgers Check",
            "status": "Passed" if not unmapped else "Error",
            "message": "All ledgers mapped." if not unmapped else f"{len(unmapped)} unmapped ledger(s) require classification.",
        })

        # Unbalanced Adjustment Vouchers
        unbal_adj = []
        for a in self.adjustments:
            if a.get("is_reversed"):
                continue
            adr = sum((to_decimal(l.get("debit_amount")) for l in a.get("lines", [])), ZERO)
            acr = sum((to_decimal(l.get("credit_amount")) for l in a.get("lines", [])), ZERO)
            if adr != acr:
                unbal_adj.append(a["voucher_no"])
        issues.append({
            "code": "ADJ_TALLY",
            "category": "Adjustments",
            "title": "Adjustment Vouchers Balance",
            "status": "Passed" if not unbal_adj else "Error",
            "message": "All adjustment vouchers balance." if not unbal_adj else f"Unbalanced vouchers: {', '.join(unbal_adj)}",
        })

        # B. Balance Sheet Checks
        bs = self.fs["balance_sheet"]
        bs_diff = bs["difference"]["cy"]
        issues.append({
            "code": "BS_TALLY",
            "category": "Balance Sheet",
            "title": "Balance Sheet Equation (Assets = Owners' Funds & Liabilities)",
            "status": "Passed" if bs_diff == ZERO else "Error",
            "message": "Balance Sheet tallies." if bs_diff == ZERO else f"Balance Sheet difference of Rs. {bs_diff:,.2f}",
        })

        # Partners' Profit Sharing Ratio Check
        if "Partnership" in self.entity_info.get("entity_type", "") and self.owners_partners:
            total_psr = sum((to_decimal(p.get("psr_percent")) for p in self.owners_partners), ZERO)
            issues.append({
                "code": "PARTNER_PSR",
                "category": "Balance Sheet",
                "title": "Partners' Profit Sharing Ratio Total = 100%",
                "status": "Passed" if total_psr == Decimal("100.00") else "Error",
                "message": "Profit sharing ratio totals 100%." if total_psr == Decimal("100.00") else f"PSR totals {total_psr}% instead of 100%.",
            })

        # Fixed Asset & Depreciation Reconciliation
        far = self.fs["far_schedule"]
        if self.fixed_assets:
            dep_pl = self.fs["profit_and_loss"]["dep_cy"]
            dep_far = far["total_depreciation"]
            diff_dep = dep_pl - dep_far
            issues.append({
                "code": "DEP_RECON",
                "category": "Profit & Loss",
                "title": "Depreciation Reconciliation (P&L vs Fixed Asset Register)",
                "status": "Passed" if diff_dep == ZERO else "Warning",
                "message": "Depreciation matches FAR." if diff_dep == ZERO else f"P&L Depreciation ({dep_pl:,.2f}) differs from FAR ({dep_far:,.2f}) by {diff_dep:,.2f}.",
            })

        # Entity Type LLP Check
        if "LLP" in self.entity_info.get("entity_type", ""):
            issues.append({
                "code": "ENTITY_LLP",
                "category": "Classification",
                "title": "LLP Framework Warning",
                "status": "Warning",
                "message": "ICAI Guidance Note for Non-Corporate Entities excludes LLPs. Separate LLP framework is required.",
            })

        # Materiality Check
        mat_items = self.fs.get("material_items", [])
        issues.append({
            "code": "MAT_DISCLOSURE",
            "category": "Notes to Accounts",
            "title": "Materiality Threshold Review (>1% Revenue or Rs. 1,00,000)",
            "status": "Passed" if not mat_items else "Pending Review",
            "message": f"{len(mat_items)} material income/expense item(s) identified for disclosure review.",
        })

        return issues
