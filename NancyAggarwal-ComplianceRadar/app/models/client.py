"""Client business profile Pydantic models covering all 5 input tabs."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.config import (
    COMPANY_CONSTITUTIONS,
    CORPORATE_OR_LLP,
    DEFAULT_FY,
    SPECIAL_CATEGORY_STATES,
)

PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


class EntityProfile(BaseModel):
    """Tab 1: Entity profile and classification."""

    client_name: str = Field(..., min_length=1, description="Legal or trade name of the client.")
    pan: str = Field("", description="10-character Permanent Account Number (e.g., ABCDE1234F).")
    constitution: str = Field("Private Ltd", description="Legal constitution of the entity.")
    date_of_incorporation: Optional[date] = Field(
        None, description="Date of incorporation or commencement of business."
    )
    states_of_operation: List[str] = Field(
        default_factory=lambda: ["Maharashtra"],
        description="Indian states/UTs where the business operates.",
    )
    special_category_state: bool = Field(
        False,
        description="True if operating in a GST Special Category State (e.g., NE states, HP, UK, J&K).",
    )
    nature_of_business: List[str] = Field(
        default_factory=lambda: ["Services"],
        description="Primary business activities.",
    )
    is_listed: bool = Field(False, description="Whether equity/debt securities are listed on a recognised exchange.")
    has_fdi: bool = Field(False, description="Whether entity has Foreign Direct Investment / foreign shareholding.")
    financial_year: str = Field(DEFAULT_FY, description="Financial Year being assessed (e.g., 2025-26).")

    @field_validator("pan")
    @classmethod
    def validate_pan(cls, v: str) -> str:
        v = v.strip().upper()
        if v and not PAN_REGEX.match(v):
            raise ValueError("PAN must be 10 characters: 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F).")
        return v

    @field_validator("client_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Client name is required.")
        return v


class Financials(BaseModel):
    """Tab 2: Financial figures (in INR unless specified)."""

    turnover_current_fy: Optional[float] = Field(None, ge=0, description="Turnover in current FY (INR).")
    turnover_previous_fy: Optional[float] = Field(None, ge=0, description="Turnover in immediately preceding FY (INR).")
    aggregate_turnover_gst: Optional[float] = Field(None, ge=0, description="Aggregate turnover on PAN-India GST basis (INR).")
    export_turnover: float = Field(0.0, ge=0, description="Export turnover (goods/services) in INR.")
    net_profit: Optional[float] = Field(None, description="Net profit after/before tax as per financials (INR).")
    net_worth: Optional[float] = Field(None, description="Net worth (paid-up capital + free reserves) (INR).")
    paid_up_capital: float = Field(0.0, ge=0, description="Paid-up share capital / partner capital (INR).")
    reserves: float = Field(0.0, description="Reserves and surplus (INR).")
    borrowings: float = Field(0.0, ge=0, description="Outstanding borrowings from banks/FIs/public deposits (INR).")
    public_deposits: float = Field(0.0, ge=0, description="Outstanding public deposits / unsecured loans under DPT-3 (INR).")
    investment_plant_machinery: Optional[float] = Field(
        None, ge=0, description="Investment in plant & machinery or equipment (WDV/original cost per MSME rules, INR)."
    )
    cash_receipts_pct: float = Field(0.0, ge=0, le=100, description="Cash receipts as % of total receipts.")
    cash_payments_pct: float = Field(0.0, ge=0, le=100, description="Cash payments as % of total payments.")
    book_profit: Optional[float] = Field(None, description="Book profit u/s 115JB / MAT / AMT (INR).")
    total_assets: Optional[float] = Field(None, ge=0, description="Total assets as per balance sheet (INR).")
    international_domestic_txn_value: float = Field(
        0.0, ge=0, description="Aggregate value of international / specified domestic transactions (INR)."
    )
    msme_overdue_amount: float = Field(
        0.0, ge=0, description="Outstanding dues to Micro/Small suppliers beyond 45 days (INR)."
    )


class People(BaseModel):
    """Tab 3: Workforce, governance & establishment counts."""

    total_employees: Optional[int] = Field(None, ge=0, description="Total regular employees on payroll.")
    employees_upto_15000: int = Field(0, ge=0, description="Employees drawing basic+DA <= INR 15,000/month (EPF ceiling).")
    employees_15001_to_21000: int = Field(0, ge=0, description="Employees drawing gross wages <= INR 21,000/month (ESIC ceiling).")
    employees_above_21000: int = Field(0, ge=0, description="Employees drawing wages > INR 21,000/month.")
    contract_labour_count: int = Field(0, ge=0, description="Maximum contract labour employed on any day.")
    female_employees: int = Field(0, ge=0, description="Number of female employees.")
    directors_partners_count: int = Field(0, ge=0, description="Total directors (Company) or partners (LLP/Firm).")
    women_directors_count: int = Field(0, ge=0, description="Number of women directors on the Board.")
    independent_directors_count: int = Field(0, ge=0, description="Number of independent directors.")
    has_kmp_cs_cfo: bool = Field(False, description="Whether full-time CS / CFO / MD-KMP is appointed.")
    establishments_count: int = Field(1, ge=0, description="Total number of offices/branches/establishments.")
    establishments_by_state: Dict[str, int] = Field(
        default_factory=dict, description="Optional state-wise establishment counts."
    )


class PaymentsTransactions(BaseModel):
    """Tab 4: Annual payment categories (TDS/TCS) and transaction flags."""

    salary_annual: float = Field(0.0, ge=0, description="Total annual salary paid (s.192).")
    contractor_annual: float = Field(0.0, ge=0, description="Annual payments to contractors/sub-contractors (s.194C).")
    professional_fees_annual: float = Field(0.0, ge=0, description="Annual professional/technical fees (s.194J).")
    rent_annual: float = Field(0.0, ge=0, description="Annual rent for land/building/machinery (s.194I / 194IB).")
    commission_annual: float = Field(0.0, ge=0, description="Annual commission/brokerage paid (s.194H).")
    interest_annual: float = Field(0.0, ge=0, description="Annual interest paid other than bank/securities (s.194A).")
    purchase_of_goods_annual: float = Field(0.0, ge=0, description="Annual purchase of goods from a single seller max/aggregate (s.194Q).")
    property_purchase_value: float = Field(0.0, ge=0, description="Immovable property purchase value per transaction (s.194IA).")
    non_resident_payments_annual: float = Field(0.0, ge=0, description="Annual payments to non-residents (s.195).")
    interstate_supplies: bool = Field(False, description="Makes inter-state taxable supplies of goods/services.")
    rcm_supplies: bool = Field(False, description="Liable to pay GST under Reverse Charge Mechanism (RCM).")
    imports_exports: bool = Field(False, description="Engaged in import or export of goods/services.")


class ExistingRegistrations(BaseModel):
    """Tab 5: Existing registrations held by the client (used for gap analysis)."""

    PAN: bool = False
    TAN: bool = False
    GSTIN: bool = False
    UDYAM: bool = False
    EPF: bool = False
    ESIC: bool = False
    PT: bool = False
    SHOPS_EST: bool = False
    IEC: bool = False
    MCA_ROC: bool = False
    LLP: bool = False

    def has_registration(self, ref: str) -> bool:
        if not ref:
            return True
        return bool(getattr(self, ref, False))


class ClientAssessmentInput(BaseModel):
    """Complete client input bundle across all 5 tabs."""

    entity: EntityProfile
    financials: Financials = Field(default_factory=Financials)
    people: People = Field(default_factory=People)
    payments: PaymentsTransactions = Field(default_factory=PaymentsTransactions)
    registrations: ExistingRegistrations = Field(default_factory=ExistingRegistrations)
    include_optional_labour: bool = Field(True, description="Include toggleable Other Labour & State Laws module.")

    def to_eval_context(self) -> Dict[str, Any]:
        """Flatten all input fields and derived booleans into a safe dict for rule evaluation."""
        e = self.entity
        f = self.financials
        p = self.people
        pay = self.payments

        fy_start_year = 2025
        try:
            fy_start_year = int(e.financial_year.split("-")[0])
        except (ValueError, IndexError):
            pass

        special_state = e.special_category_state or any(
            st in SPECIAL_CATEGORY_STATES for st in e.states_of_operation
        )
        natures = set(e.nature_of_business)
        is_company = e.constitution in COMPANY_CONSTITUTIONS
        is_public_company = e.constitution in {"Public Ltd (Unlisted)", "Listed"}
        is_listed = e.is_listed or e.constitution == "Listed"
        is_llp = e.constitution == "LLP"
        is_corp_or_llp = e.constitution in CORPORATE_OR_LLP

        employees_le_21k = p.employees_upto_15000 + p.employees_15001_to_21000
        total_emp = p.total_employees
        if total_emp is None:
            # Keep None so missing-input borderline check can detect it if needed
            computed_emp = employees_le_21k + p.employees_above_21000
            total_emp_or_zero = computed_emp if computed_emp > 0 else None
        else:
            total_emp_or_zero = total_emp

        any_tds_payment = any(
            val > 0
            for val in (
                pay.salary_annual,
                pay.contractor_annual,
                pay.professional_fees_annual,
                pay.rent_annual,
                pay.commission_annual,
                pay.interest_annual,
                pay.purchase_of_goods_annual,
                pay.property_purchase_value,
                pay.non_resident_payments_annual,
            )
        )

        # Effective turnover helper (prefer current, fallback to previous/GST aggregate)
        turnover_curr = f.turnover_current_fy
        turnover_prev = f.turnover_previous_fy
        agg_gst = f.aggregate_turnover_gst if f.aggregate_turnover_gst is not None else turnover_curr

        return {
            # Entity
            "client_name": e.client_name,
            "pan": e.pan,
            "has_pan": bool(e.pan),
            "constitution": e.constitution,
            "is_company": is_company,
            "is_private_ltd": e.constitution == "Private Ltd",
            "is_opc": e.constitution == "OPC",
            "is_section_8": e.constitution == "Section 8",
            "is_public_company": is_public_company,
            "is_listed": is_listed,
            "is_llp": is_llp,
            "is_corporate_or_llp": is_corp_or_llp,
            "is_partnership": e.constitution == "Partnership",
            "is_proprietorship": e.constitution == "Proprietorship",
            "is_trust_society": e.constitution == "Trust/Society",
            "has_fdi": e.has_fdi,
            "financial_year": e.financial_year,
            "fy_start_year": fy_start_year,
            "is_it_act_2025": fy_start_year >= 2026,
            "special_category_state": special_state,
            "states_of_operation": e.states_of_operation,
            "states_count": len(e.states_of_operation),
            "is_manufacturing": "Manufacturing" in natures,
            "is_trading": "Trading" in natures,
            "is_services": "Services" in natures,
            "is_ecom_operator": "E-Commerce Operator" in natures,
            "is_ecom_seller": "E-Commerce Seller" in natures,
            "is_import_export": ("Import/Export" in natures) or pay.imports_exports or (f.export_turnover > 0),
            # Financials
            "turnover_current_fy": turnover_curr,
            "turnover_previous_fy": turnover_prev,
            "aggregate_turnover_gst": agg_gst,
            "export_turnover": f.export_turnover,
            "net_profit": f.net_profit,
            "net_worth": f.net_worth,
            "paid_up_capital": f.paid_up_capital,
            "reserves": f.reserves,
            "borrowings": f.borrowings,
            "public_deposits": f.public_deposits,
            "investment_plant_machinery": f.investment_plant_machinery,
            "cash_receipts_pct": f.cash_receipts_pct,
            "cash_payments_pct": f.cash_payments_pct,
            "cash_pct_under_5": (f.cash_receipts_pct <= 5.0 and f.cash_payments_pct <= 5.0),
            "book_profit": f.book_profit,
            "total_assets": f.total_assets,
            "international_domestic_txn_value": f.international_domestic_txn_value,
            "msme_overdue_amount": f.msme_overdue_amount,
            # People
            "total_employees": total_emp_or_zero,
            "employees_upto_15000": p.employees_upto_15000,
            "employees_15001_to_21000": p.employees_15001_to_21000,
            "employees_le_21000": employees_le_21k,
            "employees_above_21000": p.employees_above_21000,
            "contract_labour_count": p.contract_labour_count,
            "female_employees": p.female_employees,
            "directors_partners_count": p.directors_partners_count,
            "women_directors_count": p.women_directors_count,
            "independent_directors_count": p.independent_directors_count,
            "has_kmp_cs_cfo": p.has_kmp_cs_cfo,
            "establishments_count": p.establishments_count,
            # Payments & Transactions
            "salary_annual": pay.salary_annual,
            "contractor_annual": pay.contractor_annual,
            "professional_fees_annual": pay.professional_fees_annual,
            "rent_annual": pay.rent_annual,
            "commission_annual": pay.commission_annual,
            "interest_annual": pay.interest_annual,
            "purchase_of_goods_annual": pay.purchase_of_goods_annual,
            "property_purchase_value": pay.property_purchase_value,
            "non_resident_payments_annual": pay.non_resident_payments_annual,
            "any_tds_payment": any_tds_payment,
            "interstate_supplies": pay.interstate_supplies,
            "rcm_supplies": pay.rcm_supplies,
            "imports_exports": pay.imports_exports or ("Import/Export" in natures),
        }
