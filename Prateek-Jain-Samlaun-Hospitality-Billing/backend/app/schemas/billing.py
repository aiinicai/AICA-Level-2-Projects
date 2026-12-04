from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field


class LineIn(BaseModel):
    item_code: str
    item_name: str
    category: str = ""
    qty: Decimal = Field(gt=0)
    rate: Decimal = Field(ge=0)
    tax_type: Literal["GST", "MRP"] = "GST"


class PaymentIn(BaseModel):
    mode: Literal["Cash", "UPI", "Card", "Bank Transfer", "Split"] = "Cash"
    amount: Optional[Decimal] = None
    cash: Decimal = Decimal("0")
    bank: Decimal = Decimal("0")
    bank_mode: Optional[Literal["UPI", "Card", "Bank Transfer"]] = None
    remarks: str = ""


class InvoicePreviewIn(BaseModel):
    lines: list[LineIn]
    discount_pct: Optional[Decimal] = None
    discount_flat: Optional[Decimal] = None
    commission_pct: Decimal = Decimal("0")


class InvoiceCreateIn(BaseModel):
    guest_id: str = ""
    guest_name: str = ""
    mobile: str = ""
    room_no: str = ""
    table_no: str = ""
    date: str = ""  # DD-MM-YYYY; blank = today; cannot be before last invoice date
    lines: list[LineIn]
    discount_pct: Optional[Decimal] = None
    discount_flat: Optional[Decimal] = None
    reference: str = ""
    commission_pct: Decimal = Decimal("0")
    settle: Literal["pay_now", "adjust_advance", "pending"] = "pending"
    payment: Optional[PaymentIn] = None
    bill_type: Literal["Room Service", "Dine-in"] = "Room Service"


class BillTotalsOut(BaseModel):
    food_sub: str
    mrp_sub: str
    discount_pct: str
    discount_amt: str
    taxable: str
    cgst: str
    sgst: str
    net: str
    round_off: str
    grand_total: str
    commission_pct: str
    commission_amt: str
    total_qty: str
    lines: list[dict]


class GuestIn(BaseModel):
    guest_name: str = ""
    room_no: str = ""
    mobile: str = ""
    status: Literal["In-House", "Walk-in", "Checked-out"] = "Walk-in"
    remarks: str = ""


class ReferenceIn(BaseModel):
    name: str
    commission_pct: Decimal = Decimal("0")
    mobile: str = ""


class ReceiptCreateIn(BaseModel):
    guest_id: str = ""
    guest_name: str = ""
    room_no: str = ""
    table_no: str = ""
    type: Literal["Advance", "Ad-hoc", "Bill Payment", "Checkout Payment"] = "Advance"
    payment: PaymentIn
    invoice_nos: list[str] = []
    remarks: str = ""
    adjust_advance_first: bool = False
    date: str = ""  # DD-MM-YYYY; blank = today


class ManualAdjustmentIn(BaseModel):
    pairs: list[dict]  # {receipt_no, invoice_no, amount}
    method: str = "Payment"


class AutoAdjustmentIn(BaseModel):
    guest_id: str


class CancelInvoiceIn(BaseModel):
    reason: str = Field(min_length=3)


class RefundIn(BaseModel):
    guest_id: str
    guest_name: str = ""
    room_no: str = ""
    amount: Decimal = Field(gt=0)
    mode: Literal["Cash", "UPI", "Card", "Bank Transfer"] = "Cash"
    bank_mode: Optional[Literal["UPI", "Card", "Bank Transfer"]] = None
    remarks: str = ""


class MenuItemIn(BaseModel):
    item_code: str
    category: str
    item_name: str
    rate: Optional[str] = ""
    tax_type: Literal["GST", "MRP"] = "GST"
    active: str = "Yes"


class CheckoutIn(BaseModel):
    collect_payment: Optional[PaymentIn] = None
    refund: Optional[RefundIn] = None
    allow_pending: bool = False
    remarks: str = ""
