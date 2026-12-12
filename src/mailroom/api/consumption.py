"""Consumption history: kWh / m³ figures from confirmed utility statements (decision 023). Never mixed with euros, and a
sum is always per unit, so kWh are never added to m³."""
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailroom.auth_deps import active_user
from mailroom.db import get_session
from mailroom.models import ConsumptionRecord, User
from mailroom.ownership import owned_consumption

router = APIRouter(prefix="/consumption", tags=["consumption"], dependencies=[Depends(active_user)])


class ConsumptionOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    category: str
    label: str
    quantity: float
    unit: str
    period_start: date | None
    period_end: date | None
    effective_date: date
    quote: str | None
    page: int | None
    sender: str | None


class ConsumptionList(BaseModel):
    items: list[ConsumptionOut]
    total: int


class UsagePoint(BaseModel):
    period: str
    category: str
    unit: str
    quantity: float
    records: int


class ConsumptionSummary(BaseModel):
    units: list[str]             # every unit this user has records in (to build a picker), unfiltered
    categories: list[str]
    series: list[UsagePoint]     # sorted by period, category, unit


def _filtered(user: User, category: str | None, unit: str | None, start: date | None, end: date | None):
    q = owned_consumption(user)
    if category:
        q = q.where(ConsumptionRecord.category == category)
    if unit:
        q = q.where(ConsumptionRecord.unit == unit)
    if start:
        q = q.where(ConsumptionRecord.effective_date >= start)
    if end:
        q = q.where(ConsumptionRecord.effective_date <= end)
    return q


@router.get("", response_model=ConsumptionList)
def list_consumption(
    session: Annotated[Session, Depends(get_session)], user: Annotated[User, Depends(active_user)],
    category: str | None = None, unit: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> ConsumptionList:
    q = _filtered(user, category, unit, date_from, date_to)
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = session.scalars(q.order_by(ConsumptionRecord.effective_date.desc(), ConsumptionRecord.label).limit(limit)).all()
    items = []
    for r in rows:
        source = (r.document.reviewed or {}).get("sender") or {}
        items.append(ConsumptionOut(
            id=r.id, document_id=r.document_id, category=r.category, label=r.label, quantity=float(r.quantity), unit=r.unit,
            period_start=r.period_start, period_end=r.period_end, effective_date=r.effective_date, quote=r.quote,
            page=r.page, sender=source.get("value")))
    return ConsumptionList(items=items, total=total)


@router.get("/summary", response_model=ConsumptionSummary)
def consumption_summary(
    session: Annotated[Session, Depends(get_session)], user: Annotated[User, Depends(active_user)],
    category: str | None = None, unit: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    group: Literal["year", "month"] = "year",
) -> ConsumptionSummary:
    own = owned_consumption(user).subquery()
    units = list(session.scalars(select(own.c.unit).distinct().order_by(own.c.unit)))
    categories = list(session.scalars(select(own.c.category).distinct().order_by(own.c.category)))
    f = _filtered(user, category, unit, date_from, date_to).subquery()
    period = func.to_char(f.c.effective_date, "YYYY") if group == "year" else func.to_char(f.c.effective_date, "YYYY-MM")
    rows = session.execute(
        select(period.label("period"), f.c.category, f.c.unit, func.sum(f.c.quantity), func.count())
        .group_by(period, f.c.category, f.c.unit).order_by(period, f.c.category, f.c.unit)).all()
    return ConsumptionSummary(units=units, categories=categories, series=[
        UsagePoint(period=p, category=c, unit=u, quantity=float(q), records=n) for p, c, u, q, n in rows])
