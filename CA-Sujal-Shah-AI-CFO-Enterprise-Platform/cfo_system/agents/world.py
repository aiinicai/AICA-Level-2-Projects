"""The shared, read-only 'world' every agent looks at (model outputs + documents).  Built once per analysis."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..aging import inventory_aging, open_item_aging
from ..bu import BUModel
from ..engine import FinancialModel
from ..ocr import available_engines
from ..predict import CashInputs, DelayModel, build_cash_inputs, train_delay_model, load_history
from ..rag import KnowledgeBase


@dataclass
class World:
    fm: FinancialModel
    bum: BUModel | None
    kb: KnowledgeBase
    period: pd.Timestamp
    currency: str = "OMR"
    ar: pd.DataFrame | None = None            # BU, Customer, Due Date, Amount
    ap: pd.DataFrame | None = None            # Vendor, Due Date, Amount
    inv: pd.DataFrame | None = None
    cust_master: pd.DataFrame | None = None
    vendor_master: pd.DataFrame | None = None
    history: pd.DataFrame | None = None
    docs: dict = field(default_factory=dict)  # name -> bytes
    min_cash: float = 300_000
    facility_limit: float | None = None
    ar_aging: dict | None = None
    ap_aging: dict | None = None
    inv_aging: dict | None = None
    delay_model: DelayModel | None = None
    cash_inputs: CashInputs | None = None

    def build(self):
        p = self.period
        if self.ar is not None and len(self.ar):
            self.ar_aging = open_item_aging(self.ar.rename(columns={"Customer": "Party"}), p)
        if self.ap is not None and len(self.ap):
            self.ap_aging = open_item_aging(self.ap.rename(columns={"Vendor": "Party"}), p)
        if self.inv is not None and len(self.inv):
            self.inv_aging = inventory_aging(self.inv, p)
        if self.history is not None and len(self.history) > 150:
            self.delay_model = train_delay_model(self.history)
        if self.bum is not None and self.ar is not None and self.ap is not None:
            self.cash_inputs = build_cash_inputs(self.bum, self.fm, self.ar, self.ap, self.delay_model, self.cust_master,
                                                 min_cash=self.min_cash, facility_limit=self.facility_limit)
        return self

    def fmt(self, x, d=0):
        return f"{self.currency} {x:,.{d}f}"
