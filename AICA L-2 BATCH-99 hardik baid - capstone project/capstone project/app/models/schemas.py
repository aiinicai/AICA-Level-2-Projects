"""Pydantic data validation models."""
from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class EntityInfoModel(BaseModel):
    entity_name: str = Field(..., min_length=1)
    trade_name: str = ""
    entity_type: str = "Proprietorship"
    terminology: str = "Owners' Funds"
    registration_no: str = ""
    pan: str = ""
    tan: str = ""
    gstin: str = ""
    address: str = ""
    nature_of_business: str = ""
    principal_activity: str = ""
    email: str = ""
    contact_number: str = ""
    financial_year: str = "2025-26"
    date_of_commencement: str = ""
    date_of_fs: str = ""
    currency: str = "INR"
    reporting_unit: str = "Rupees"
    previous_fy: str = "2024-25"
    is_first_fs: bool = False
    comparatives_applicable: bool = True


class OwnerPartnerModel(BaseModel):
    serial_no: int = 1
    name: str
    designation: str = "Partner"
    pan: str = ""
    address: str = ""
    psr_percent: Decimal = Decimal("100.00")
    psr_period: str = "Full Year"
    capital_opening: Decimal = Decimal("0.00")
    current_opening: Decimal = Decimal("0.00")
    capital_introduced: Decimal = Decimal("0.00")
    withdrawals: Decimal = Decimal("0.00")
    remuneration: Decimal = Decimal("0.00")
    interest_on_capital: Decimal = Decimal("0.00")
    share_of_profit: Decimal = Decimal("0.00")
    capital_closing: Decimal = Decimal("0.00")
    current_closing: Decimal = Decimal("0.00")


class AuditorProfileModel(BaseModel):
    ca_name: str = ""
    designation: str = "Chartered Accountant"
    membership_no: str = ""
    firm_name: str = ""
    frn: str = ""
    address: str = ""
    email: str = ""
    contact_number: str = ""
    udin: str = ""
    signing_partner: str = ""
    place_of_signing: str = ""
    date_of_signing: str = ""


class ValidationIssue(BaseModel):
    code: str
    category: str
    title: str
    status: str  # Passed | Warning | Error | Pending Review
    message: str
    overridden: bool = False
    override_reason: str = ""
