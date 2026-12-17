from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .db import get_db
from .models import Supply, History, Status, supply_numbers
from .schemas import (
    ActionBody, SupplyCreate, SupplyList, SupplyRead, ErrorResponse, Health, HistoryRead,
)
from .states import states

app = FastAPI(title="Приёмка товара на склад")
router = APIRouter(
    prefix="/api/v1/supplies",
    responses={code: {"model": ErrorResponse} for code in (403, 404, 409, 422, 500)},
)
DB = Annotated[Session, Depends(get_db)]
Role = Annotated[str, Header(alias="X-Role", min_length=1, max_length=24)]
Actor = Annotated[str, Header(alias="X-Actor", min_length=1, max_length=120)]

error_codes = {
    403: "forbidden",
    404: "not_found",
    409: "invalid_action",
    422: "invalid_data",
    500: "internal_error",
    503: "database_unavailable",
}


@app.exception_handler(StarletteHTTPException)
async def http_error(_, error):
    return JSONResponse(
        status_code=error.status_code,
        content={
            "error": error_codes.get(error.status_code, f"http_{error.status_code}"),
            "detail": str(error.detail),
        },
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(_, error):
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    return JSONResponse(
        status_code=422,
        content={"error": "invalid_data", "detail": f"{field}: {first['msg']}"},
    )


@app.exception_handler(Exception)
async def server_error(_, error):
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": "Внутренняя ошибка сервера"},
    )


def find_supply(db, supply_id, lock=False):
    query = select(Supply).where(Supply.id == supply_id)
    if lock:
        query = query.with_for_update()
    supply = db.scalar(query)
    if supply is None:
        raise HTTPException(404, "Поставка не найдена")
    return supply


@router.post("", response_model=SupplyRead, status_code=201)
def create_supply(body: SupplyCreate, role: Role, actor: Actor, db: DB):
    if role != "supplier":
        raise HTTPException(403, "Поставку может создать поставщик")
    with db.begin():
        number = db.scalar(select(supply_numbers.next_value()))
        supply = Supply(number=f"SUP-{number:06d}", **body.model_dump())
        db.add(supply)
        db.flush()
        db.add(History(
            supply_id=supply.id,
            action="create",
            to_status=supply.status,
            actor_role=role,
            actor=actor,
        ))
    return supply


@router.get("", response_model=SupplyList)
def list_supplies(
    db: DB,
    status: Annotated[list[Status] | None, Query()] = None,
    created_from: AwareDatetime | None = None,
    created_to: AwareDatetime | None = None,
    supplier_name: Annotated[str | None, Query(min_length=1, max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if created_from is not None and created_to is not None and created_from > created_to:
        raise HTTPException(422, "Начало периода позже окончания")
    conditions = []
    if status:
        conditions.append(Supply.status.in_(status))
    if created_from is not None:
        conditions.append(Supply.created_at >= created_from)
    if created_to is not None:
        conditions.append(Supply.created_at <= created_to)
    if supplier_name is not None:
        conditions.append(Supply.supplier_name == supplier_name)
    total = db.scalar(select(func.count()).select_from(Supply).where(*conditions))
    items = db.scalars(
        select(Supply).where(*conditions)
        .order_by(Supply.created_at.desc(), Supply.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return {"items": items, "total": total}


@router.get("/{id}", response_model=SupplyRead)
def get_supply(id: UUID, db: DB):
    return find_supply(db, id)


@router.get("/{id}/actions", response_model=list[str])
def available_actions(id: UUID, role: Role, db: DB):
    supply = find_supply(db, id)
    state = states[supply.status]()
    return [action for action, (allowed_role, _) in state.actions.items() if role == allowed_role]


@router.post("/{id}/actions/{action}", response_model=SupplyRead)
def perform_action(id: UUID, action: str, role: Role, actor: Actor, db: DB, body: ActionBody | None = None):
    body = body or ActionBody()
    with db.begin():
        supply = find_supply(db, id, lock=True)
        previous = supply.status
        state = states[previous]()
        if action not in state.actions:
            raise HTTPException(409, "Действие недоступно в текущем состоянии")
        allowed_role, target = state.actions[action]
        if role != allowed_role:
            raise HTTPException(403, "У роли нет права на это действие")
        changes = body.model_dump(exclude={"comment"}, exclude_none=True)
        supply.status = state.apply(supply, action, changes, target)
        supply.updated_at = datetime.now(UTC)
        db.add(History(
            supply_id=supply.id,
            action=action,
            from_status=previous,
            to_status=supply.status,
            actor_role=role,
            actor=actor,
            comment=body.comment,
        ))
    return supply


@router.get("/{id}/history", response_model=list[HistoryRead])
def get_history(id: UUID, db: DB):
    find_supply(db, id)
    return db.scalars(select(History).where(History.supply_id == id).order_by(History.id)).all()


@app.get("/health", response_model=Health, responses={503: {"model": ErrorResponse}})
def health(db: DB):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(503, "База данных недоступна") from error
    return {"status": "ok", "db": "ok"}


app.include_router(router)
