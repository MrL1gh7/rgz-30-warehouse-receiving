from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from .models import Status

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Waybill = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
ExpectedQuantity = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
ActualQuantity = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]


class SupplyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: Name
    waybill_number: Waybill
    product_name: Name
    expected_quantity: ExpectedQuantity
    documents_complete: StrictBool


class SupplyRead(SupplyCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: Status
    created_at: datetime
    updated_at: datetime
    actual_quantity: int | None
    quality_result: bool | None
    accounting_result: bool | None


class SupplyList(BaseModel):
    items: list[SupplyRead]
    total: int


class ActionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: Annotated[str, Field(max_length=500)] | None = None
    supplier_name: Name | None = None
    waybill_number: Waybill | None = None
    product_name: Name | None = None
    expected_quantity: ExpectedQuantity | None = None
    documents_complete: StrictBool | None = None
    actual_quantity: ActualQuantity | None = None
    result: StrictBool | None = None


class HistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    supply_id: UUID
    action: str
    from_status: Status | None
    to_status: Status
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime


class Health(BaseModel):
    status: str
    db: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
