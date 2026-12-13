"""Linked monthly statements, vectorised across simulation paths."""
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Opening(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    cash: float
    receivables: float = Field(ge=0)
    inventory: float = Field(ge=0)
    payables: float = Field(ge=0)
    gross_ppe: float = Field(ge=0)
    net_ppe: float = Field(ge=0)
    debt: float = Field(ge=0)
    equity: float

    @model_validator(mode="after")
    def reconciles(self):
        difference = (self.cash + self.receivables + self.inventory + self.net_ppe
                      - self.payables - self.debt - self.equity)
        if abs(difference) > 0.02 or self.net_ppe > self.gross_ppe:
            raise ValueError("Opening balance sheet does not reconcile")
        return self


class Assumptions(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, validate_assignment=True,
                              validate_default=True, extra="forbid")
    revenue: float = Field(ge=0)
    gross_margin: float = Field(le=1)
    opex: float = Field(ge=0)
    payroll: float = Field(ge=0)
    debtor_days: float = Field(ge=0)
    creditor_days: float = Field(ge=0)
    inventory_days: float = Field(ge=0)
    growth: float = Field(default=0, gt=-1)
    price: float = Field(default=0, ge=-1)
    sales_change: float = Field(default=0, ge=-1)
    material_increase: float = Field(default=0, ge=-1)
    salary_increase: float = Field(default=0, ge=-1)
    customer_loss: float = Field(default=0, ge=0, le=1)
    extra_staff: int = Field(default=0, ge=0)
    staff_salary: float = Field(default=0, ge=0)
    additional_sales: float = Field(default=0, ge=0)
    additional_opex: float = Field(default=0, ge=0)
    start_month: int = Field(default=1, ge=1)
    capex_month: int = Field(default=1, ge=1)
    capex: float = Field(default=0, ge=0)
    depreciation_rate: float = Field(default=.10, ge=0, le=1)
    interest_rate: float = Field(default=.12, ge=0)
    new_debt: float = Field(default=0, ge=0)
    repayment: float = Field(default=0, ge=0)
    tax: float = Field(default=.25, ge=0, le=1)
    reserve: float = Field(default=0, ge=0)


def project_arrays(opening, assumptions, months, overrides=None):
    p = assumptions.model_dump()
    p.update(overrides or {})
    opening = opening.model_dump()
    cash, ar, stock, ap, gross, ppe, debt, equity = opening.values()
    principal_due = p["repayment"]
    rows = []
    for month in range(1, months + 1):
        active = month >= p["start_month"]
        volume_sales = (p["revenue"] * (1 + p["growth"]) ** ((month - 1) / 12)
                        * (1 + p["sales_change"]) * (1 - p["customer_loss"]))
        branch_sales = p["additional_sales"] * active
        revenue = volume_sales * (1 + p["price"]) + branch_sales
        materials = (volume_sales + branch_sales) * (1 - p["gross_margin"]) * (1 + p["material_increase"])
        payroll = p["payroll"] * (1 + p["salary_increase"]) + p["extra_staff"] * p["staff_salary"] * active
        opex = p["opex"] + p["additional_opex"] * active
        ebitda = revenue - materials - payroll - opex
        capex = p["capex"] if month == p["capex_month"] else 0
        gross = gross + capex
        depreciation = np.minimum(ppe + capex, gross * p["depreciation_rate"] / 12)
        ebit = ebitda - depreciation
        draw = p["new_debt"] if month == 1 else 0
        interest = (debt + draw) * p["interest_rate"] / 12
        principal = np.minimum(debt + draw, principal_due)
        tax = np.maximum(ebit - interest, 0) * p["tax"]
        profit = ebit - interest - tax
        next_ar = revenue * p["debtor_days"] / 30
        next_stock = materials * p["inventory_days"] / 30
        next_ap = materials * p["creditor_days"] / 30
        wc = next_ar + next_stock - next_ap
        wc_change = wc - (ar + stock - ap)
        cfo = profit + depreciation - wc_change
        cfi = -capex
        cff = draw - principal
        opening_cash = cash
        cash = cash + cfo + cfi + cff
        ar, stock, ap = next_ar, next_stock, next_ap
        ppe = ppe + capex - depreciation
        debt = debt + draw - principal
        equity = equity + profit
        assets = cash + ar + stock + ppe
        liabilities_equity = ap + debt + equity
        service = interest + principal
        dscr = np.full(np.broadcast(ebitda, service).shape, np.nan)
        np.divide(ebitda - tax, service, out=dscr, where=service > 0)
        rows.append(dict(month=month, revenue=revenue, materials=materials, payroll=payroll, opex=opex,
                         ebitda=ebitda, depreciation=depreciation, ebit=ebit, interest=interest, tax=tax,
                         profit=profit, opening_cash=opening_cash, cash=cash, receivables=ar,
                         inventory=stock, payables=ap, gross_ppe=gross, net_ppe=ppe, debt=debt,
                         equity=equity, assets=assets, liabilities_equity=liabilities_equity,
                         draw=draw, principal=principal, capex=capex, wc=wc, wc_change=wc_change,
                         cfo=cfo, cfi=cfi, cff=cff, dscr=dscr))
    return rows


def forecast(opening, assumptions, months=12):
    if months not in (1, 12, 24, 36):
        raise ValueError("Unsupported forecast horizon")
    rows = project_arrays(opening, assumptions, months)
    return pd.DataFrame([{key: value.item() if isinstance(value, np.ndarray) else value
                          for key, value in row.items()} for row in rows])


def summary(frame, reserve):
    breach = frame.cash < reserve
    return {
        "revenue": frame.revenue.sum(), "profit": frame.profit.sum(),
        "ebitda": frame.ebitda.sum(), "operating_cash_flow": frame.cfo.sum(),
        "closing_cash": frame.cash.iloc[-1], "minimum_cash": frame.cash.min(),
        "funding_shortfall": max(0., reserve - frame.cash.min()),
        "first_breach": int(frame.loc[breach, "month"].iloc[0]) if breach.any() else None,
        "working_capital": frame.wc.iloc[-1], "closing_debt": frame.debt.iloc[-1],
        "debt_service": (frame.interest + frame.principal).sum(),
        "minimum_dscr": frame.dscr.min(),
        "cash_runway_months": max(0., frame.opening_cash.iloc[0]) / -frame.cfo.mean() if frame.cfo.mean() < 0 else np.nan,
        "ebitda_margin": frame.ebitda.sum() / frame.revenue.sum() if frame.revenue.sum() > 0 else np.nan,
        "net_margin": frame.profit.sum() / frame.revenue.sum() if frame.revenue.sum() > 0 else np.nan,
    }


def change(assumptions, **updates):
    return Assumptions.model_validate(assumptions.model_dump() | updates)
