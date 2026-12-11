"""Data model."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# Report statuses
DRAFT = "Draft"
PENDING_MANAGER = "Pending Manager"
DECLINED_MANAGER = "Declined by Manager"
PENDING_AP = "Pending AP"
DECLINED_AP = "Declined by AP"
APPROVED = "Approved"
EXPORTED = "Exported"
ALL_STATUSES = [DRAFT, PENDING_MANAGER, DECLINED_MANAGER, PENDING_AP, DECLINED_AP, APPROVED, EXPORTED]
EDITABLE_STATUSES = {DRAFT, DECLINED_MANAGER, DECLINED_AP}
DECLINED_STATUSES = {DECLINED_MANAGER, DECLINED_AP}
# Reports whose lines count for caps, frequency and duplicate checks (submitted and not declined)
ACTIVE_STATUSES = {PENDING_MANAGER, PENDING_AP, APPROVED, EXPORTED}

ROLES = ["employee", "ap", "admin"]

Money = Numeric(14, 2, asdecimal=True)


class Branch(Base):
    __tablename__ = "branches"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    tally_company: Mapped[str] = mapped_column(String(200), default="")
    voucher_type: Mapped[str] = mapped_column(String(100), default="Journal")
    # Ledger that represents THIS branch inside the other branch's Tally company
    inter_branch_ledger: Mapped[str] = mapped_column(String(200), default="")
    is_payment_branch: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    roles: Mapped[str] = mapped_column(String(100), default="employee")
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_director: Mapped[bool] = mapped_column(Boolean, default=False)
    is_short_term: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_centre: Mapped[str] = mapped_column(String(200), default="")
    party_ledger: Mapped[str] = mapped_column(String(200), default="Payable to Employee")
    bill_ref_name: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    branch: Mapped[Branch | None] = relationship(lazy="joined")
    # post_update allows a Director to be their own Manager without a circular flush dependency
    manager: Mapped["User | None"] = relationship(remote_side=[id], lazy="joined", join_depth=1,
                                                  post_update=True)

    @property
    def role_list(self) -> list[str]:
        return [r for r in (self.roles or "").split(",") if r]

    def has_role(self, role: str) -> bool:
        return role in self.role_list

    @property
    def tally_name(self) -> str:
        return self.bill_ref_name or self.full_name

    @property
    def is_self_managed(self) -> bool:
        return self.manager_id is not None and self.manager_id == self.id


class ExpenseType(Base):
    __tablename__ = "expense_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    ledger_name: Mapped[str] = mapped_column(String(200), default="")
    bill_suffix: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    fields_json: Mapped[str] = mapped_column(Text, default="[]")
    # Comma-separated words that suggest this type on a receipt (used before the model has learned)
    keywords: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=100)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def fields(self) -> list[dict]:
        try:
            return json.loads(self.fields_json or "[]")
        except ValueError:
            return []


class PolicyRule(Base):
    __tablename__ = "policy_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    expense_type_id: Mapped[int] = mapped_column(ForeignKey("expense_types.id"), index=True)
    rule_type: Mapped[str] = mapped_column(String(40))
    params_json: Mapped[str] = mapped_column(Text, default="{}")
    description: Mapped[str] = mapped_column(String(300), default="")
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    expense_type: Mapped[ExpenseType] = relationship(lazy="joined")

    @property
    def params(self) -> dict:
        try:
            return json.loads(self.params_json or "{}")
        except ValueError:
            return {}


class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    stored_name: Mapped[str] = mapped_column(String(300))
    original_name: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="receipt")  # receipt | approval
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    purged: Mapped[bool] = mapped_column(Boolean, default=False)
    # AI reading of the receipt, kept server-side so reviewers see what the receipt itself showed
    analysis_json: Mapped[str] = mapped_column(Text, default="{}")

    @property
    def analysis(self) -> dict:
        try:
            return json.loads(self.analysis_json or "{}")
        except ValueError:
            return {}


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), default=DRAFT, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    manager_decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ap_approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ap_approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    exported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    narration: Mapped[str] = mapped_column(Text, default="")
    submission_count: Mapped[int] = mapped_column(Integer, default=0)

    employee: Mapped[User] = relationship(foreign_keys=[employee_id], lazy="joined")
    branch: Mapped[Branch | None] = relationship(lazy="joined")
    lines: Mapped[list["LineItem"]] = relationship(
        back_populates="report", cascade="all, delete-orphan",
        order_by="(LineItem.expense_date, LineItem.id)",
    )

    @property
    def code(self) -> str:
        return f"EXP-{self.id:05d}"

    @property
    def total_base(self) -> Decimal:
        return sum((li.amount_base or Decimal("0") for li in self.lines), Decimal("0"))


class LineItem(Base):
    __tablename__ = "line_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    expense_type_id: Mapped[int | None] = mapped_column(ForeignKey("expense_types.id"), nullable=True)
    expense_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(100), default="")
    invoice_norm: Mapped[str] = mapped_column(String(100), default="", index=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    exchange_rate: Mapped[Decimal | None] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=True)
    amount_base: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    purpose: Mapped[str] = mapped_column(Text, default="")
    extra_json: Mapped[str] = mapped_column(Text, default="{}")
    attachment_id: Mapped[int | None] = mapped_column(ForeignKey("attachments.id"), nullable=True)
    exception_attachment_id: Mapped[int | None] = mapped_column(ForeignKey("attachments.id"), nullable=True)
    policy_status: Mapped[str] = mapped_column(String(20), default="Incomplete")
    policy_detail_json: Mapped[str] = mapped_column(Text, default="{}")
    excess_base: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    # AI: text read from the receipt, and what was predicted before the employee confirmed the line
    receipt_text: Mapped[str] = mapped_column(Text, default="")
    predicted_type_id: Mapped[int | None] = mapped_column(ForeignKey("expense_types.id"), nullable=True)
    predicted_confidence: Mapped[float | None] = mapped_column(nullable=True)
    predicted_fields_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    report: Mapped[Report] = relationship(back_populates="lines")
    expense_type: Mapped[ExpenseType | None] = relationship(foreign_keys=[expense_type_id], lazy="joined")
    attachment: Mapped[Attachment | None] = relationship(foreign_keys=[attachment_id], lazy="joined")
    exception_attachment: Mapped[Attachment | None] = relationship(
        foreign_keys=[exception_attachment_id], lazy="joined")

    @property
    def extra(self) -> dict:
        try:
            return json.loads(self.extra_json or "{}")
        except ValueError:
            return {}

    @property
    def policy_detail(self) -> dict:
        try:
            return json.loads(self.policy_detail_json or "{}")
        except ValueError:
            return {}


class ReportComment(Base):
    __tablename__ = "report_comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    stage: Mapped[str] = mapped_column(String(30))
    decision: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User | None] = relationship(lazy="joined")


class AuditLog(Base):
    """Append-only. Database triggers reject UPDATE and DELETE."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(Text, default="")
    ip: Mapped[str] = mapped_column(String(60), default="")

    user: Mapped[User | None] = relationship(lazy="joined")


class HistoricalClaim(Base):
    __tablename__ = "historical_claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expense_type_id: Mapped[int] = mapped_column(ForeignKey("expense_types.id"))
    expense_date: Mapped[date] = mapped_column(Date)
    amount_base: Mapped[Decimal] = mapped_column(Money)
    note: Mapped[str] = mapped_column(String(300), default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    employee: Mapped[User] = relationship(foreign_keys=[employee_id], lazy="joined")
    expense_type: Mapped[ExpenseType] = relationship(lazy="joined")


class ExportBatch(Base):
    __tablename__ = "export_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_code: Mapped[str] = mapped_column(String(40), unique=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_reexport: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    files_json: Mapped[str] = mapped_column(Text, default="[]")
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    report: Mapped[Report] = relationship(lazy="joined")
    created_by: Mapped[User | None] = relationship(lazy="joined")

    @property
    def files(self) -> list[dict]:
        return json.loads(self.files_json or "[]")


class OutboxEmail(Base):
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    to_addr: Mapped[str] = mapped_column(String(400))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|sent|failed|logged
    error: Mapped[str] = mapped_column(Text, default="")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)


class ModelRun(Base):
    """One training run of a learning model (expense-type predictor or decline-risk model)."""
    __tablename__ = "model_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))          # type_classifier | risk_model
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    samples: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ok")   # ok | insufficient_data | failed
    notes: Mapped[str] = mapped_column(Text, default="")


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
