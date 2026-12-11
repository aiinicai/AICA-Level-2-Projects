import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tax_core.db import Base


class MsmeCategory(str, enum.Enum):
    micro = "micro"
    small = "small"
    unknown = "unknown"


class ReminderStatus(str, enum.Enum):
    draft = "draft"
    pending_approval = "pending_approval"
    approved = "approved"
    sent = "sent"


class Vendor(Base):
    __tablename__ = "msme_vendors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    pan: Mapped[str | None] = mapped_column(String(10))
    gstin: Mapped[str | None] = mapped_column(String(15))
    is_msme: Mapped[bool] = mapped_column(default=False)
    category: Mapped[MsmeCategory] = mapped_column(Enum(MsmeCategory), default=MsmeCategory.unknown)
    udyam_number: Mapped[str | None] = mapped_column(String(64))
    udyam_valid_until: Mapped[date | None] = mapped_column(Date)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (Index("ix_msme_vendors_org_client", "org_id", "client_id"),)


class PayableLine(Base):
    __tablename__ = "msme_payable_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("msme_vendors.id"))
    vendor_name_raw: Mapped[str] = mapped_column(String(512))
    invoice_no: Mapped[str | None] = mapped_column(String(128))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    outstanding: Mapped[float] = mapped_column(Float, default=0.0)
    age_days: Mapped[int | None] = mapped_column(Integer)
    gl_account: Mapped[str | None] = mapped_column(String(128))
    match_confidence: Mapped[float | None] = mapped_column(Float)

    __table_args__ = (Index("ix_msme_payables_batch", "batch_id"),)


class IngestionBatch(Base):
    __tablename__ = "msme_ingestion_batches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id"))
    column_mapping: Mapped[dict] = mapped_column(JSONB, default=dict)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExposureLine(Base):
    __tablename__ = "msme_exposure_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    analysis_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payable_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("msme_payable_lines.id"))
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("msme_vendors.id"))
    days_overdue: Mapped[int] = mapped_column(Integer)
    threshold_days: Mapped[int] = mapped_column(Integer)
    rule_key: Mapped[str] = mapped_column(String(64))
    outstanding: Mapped[float] = mapped_column(Float)
    indicative_disallowance: Mapped[float] = mapped_column(Float, default=0.0)
    fy_label: Mapped[str | None] = mapped_column(String(32))

    __table_args__ = (Index("ix_msme_exposure_analysis", "analysis_id"),)


class ReminderDraft(Base):
    __tablename__ = "msme_reminder_drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    analysis_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject: Mapped[str] = mapped_column(String(512))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[ReminderStatus] = mapped_column(Enum(ReminderStatus), default=ReminderStatus.draft)
    recipient_email: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())