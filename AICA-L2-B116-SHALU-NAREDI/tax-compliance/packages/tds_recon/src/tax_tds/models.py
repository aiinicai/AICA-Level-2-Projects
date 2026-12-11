import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tax_core.db import Base


class ReconSeverity(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class ReconRun(Base):
    __tablename__ = "tds_recon_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id"))
    assessment_year: Mapped[str] = mapped_column(String(16))
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReconException(Base):
    __tablename__ = "tds_recon_exceptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tds_recon_runs.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(64))
    severity: Mapped[ReconSeverity] = mapped_column(Enum(ReconSeverity), default=ReconSeverity.medium)
    description: Mapped[str] = mapped_column(String(1024))
    ledger_ref: Mapped[dict] = mapped_column(JSONB, default=dict)
    external_ref: Mapped[dict] = mapped_column(JSONB, default=dict)
    suggested_action: Mapped[str | None] = mapped_column(String(512))

    __table_args__ = (Index("ix_tds_exceptions_run", "run_id"),)