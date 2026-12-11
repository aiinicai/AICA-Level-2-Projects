import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tax_core.db import Base


class MatterStatus(str, enum.Enum):
    open = "open"
    draft_ready = "draft_ready"
    locked = "locked"


class GstMatter(Base):
    __tablename__ = "gst_matters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(512))
    notice_type: Mapped[str | None] = mapped_column(String(64))
    reference_no: Mapped[str | None] = mapped_column(String(128))
    tax_period: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[MatterStatus] = mapped_column(Enum(MatterStatus), default=MatterStatus.open)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GstChunk(Base):
    __tablename__ = "gst_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    matter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gst_matters.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (Index("ix_gst_chunks_matter", "matter_id"),)


class StatuteChunk(Base):
    __tablename__ = "gst_statute_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    act: Mapped[str] = mapped_column(String(32), default="CGST")
    section: Mapped[str] = mapped_column(String(32))
    title: Mapped[str | None] = mapped_column(String(512))
    content: Mapped[str] = mapped_column(Text)
    version_tag: Mapped[str] = mapped_column(String(32), default="v1")


class GstAllegation(Base):
    __tablename__ = "gst_allegations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gst_matters.id"), nullable=False)
    seq: Mapped[int] = mapped_column(default=1)
    text: Mapped[str] = mapped_column(Text)
    amount: Mapped[float | None] = mapped_column(Float)
    theme: Mapped[str | None] = mapped_column(String(128))
    citations: Mapped[list] = mapped_column(JSONB, default=list)


class GstReplyDraft(Base):
    __tablename__ = "gst_reply_drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gst_matters.id"), nullable=False)
    version: Mapped[int] = mapped_column(default=1)
    locked: Mapped[bool] = mapped_column(default=False)
    body_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    body_markdown: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())