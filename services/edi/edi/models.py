"""EDI persistence: trading partners, every transaction in either direction, and the dead-letter queue.

A transaction is unique per tenant, direction, partner, document type and control number, so a retransmitted
interchange is recognised and never processed twice. Dead letters keep the raw text, so a failed message can be
replayed after the cause is fixed.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base


class TradingPartner(Base):
    __tablename__ = "trading_partners"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(160))
    sender_id: Mapped[str] = mapped_column(String(15))
    customer_id: Mapped[str] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class EdiTransaction(Base):
    __tablename__ = "edi_transactions"
    __table_args__ = (UniqueConstraint("tenant_id", "direction", "partner_id", "doc_type", "control_number",
                                       name="uq_edi_transaction_identity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True)
    direction: Mapped[str] = mapped_column(String(8))
    doc_type: Mapped[str] = mapped_column(String(3))
    partner_id: Mapped[str | None] = mapped_column(String(40), ForeignKey("trading_partners.id"), nullable=True)
    control_number: Mapped[str] = mapped_column(String(9))
    status: Mapped[str] = mapped_column(String(24))
    order_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    raw: Mapped[str] = mapped_column(Text, default="")
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeadLetter(Base):
    __tablename__ = "dead_letters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    transaction_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("edi_transactions.id"), nullable=True)
    raw: Mapped[str] = mapped_column(Text)
    reason_code: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(500))
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
