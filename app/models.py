from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Sequence, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Status(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    CHECKS = "checks"
    DECISION = "decision"
    APPROVED = "approved"
    RECEIVED = "received"
    REJECTED = "rejected"
    EXPIRED = "expired"


status_values = ", ".join(f"'{status}'" for status in Status)
supply_numbers = Sequence("supply_numbers", metadata=Base.metadata)


class Supply(Base):
    __tablename__ = "supplies"
    __table_args__ = (
        CheckConstraint(f"status IN ({status_values})", name="valid_supply_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[str] = mapped_column(String(24), unique=True)
    status: Mapped[str] = mapped_column(String(16), default=Status.DRAFT, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    supplier_name: Mapped[str] = mapped_column(String(120))
    waybill_number: Mapped[str] = mapped_column(String(40))
    product_name: Mapped[str] = mapped_column(String(120))
    expected_quantity: Mapped[int]
    documents_complete: Mapped[bool]
    actual_quantity: Mapped[int | None]
    quality_result: Mapped[bool | None]
    accounting_result: Mapped[bool | None]


class History(Base):
    __tablename__ = "supply_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    supply_id: Mapped[UUID] = mapped_column(ForeignKey("supplies.id"), index=True)
    action: Mapped[str] = mapped_column(String(24))
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    actor_role: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(120))
    comment: Mapped[str | None] = mapped_column(String(500))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
