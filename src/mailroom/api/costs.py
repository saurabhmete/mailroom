"""Cost history: the normalized money figures from confirmed letters, and sums for charts (decision 021)."""
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailroom.auth_deps import active_user
from mailroom.db import get_session
from mailroom.models import CostRecord, User
from mailroom.ownership import owned_costs

router = APIRouter(prefix="/costs", tags=["costs"], dependencies=[Depends(active_user)])


class CostOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    category: str
    label: str
    amount: float                # positive = you pay, negative = you get money back
    currency: str
    period_start: date | None
    period_end: date | None
    effective_date: date
    quote: str | None
    page: int | None
    sender: str | None


class CostList(BaseModel):
    items: list[CostOut]
    total: int


class SeriesPoint(BaseModel):
    period: str                  # "2024" or "2024-03", depending on `group`
    category: str
    amount: float                # sum of the records in this bucket
    records: int


class CostSummary(BaseModel):
    categories: list[str]        # every category this user has records for (to build a picker), unfiltered
    series: list[SeriesPoint]    # sorted by period, then category


def _filtered(user: User, category: str | None, start: date | None, end: date | None):
    q = owned_costs(user)
    if category:
        q = q.where(CostRecord.category == category)
    if start:
        q = q.where(CostRecord.effective_date >= start)
    if end:
        q = q.where(CostRecord.effective_date <= end)
    return q


@router.get("", response_model=CostList)
def list_costs(
    session: Annotated[Session, Depends(get_session)], user: Annotated[User, Depends(active_user)],
    category: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> CostList:
    """Individual records, newest first; each points back to its letter and quote so a figure can be checked."""
    q = _filtered(user, category, date_from, date_to)
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = session.scalars(q.order_by(CostRecord.effective_date.desc(), CostRecord.label).limit(limit)).all()
    items = []
    for r in rows:
        source = (r.document.reviewed or {}).get("sender") or {}
        items.append(CostOut(id=r.id, document_id=r.document_id, category=r.category, label=r.label, amount=float(r.amount),
                             currency=r.currency, period_start=r.period_start, period_end=r.period_end,
                             effective_date=r.effective_date, quote=r.quote, page=r.page, sender=source.get("value")))
    return CostList(items=items, total=total)


@router.get("/summary", response_model=CostSummary)
def cost_summary(
    session: Annotated[Session, Depends(get_session)], user: Annotated[User, Depends(active_user)],
    category: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    group: Literal["year", "month"] = "year",
) -> CostSummary:
    """Sums per period and category, for charts. Periods are placed by each record's effective date (the end of the
    billing period; for a monthly premium, the day the change starts)."""
    own = owned_costs(user).subquery()
    categories = list(session.scalars(select(own.c.category).distinct().order_by(own.c.category)))
    filtered = _filtered(user, category, date_from, date_to).subquery()
    period = (func.to_char(filtered.c.effective_date, "YYYY") if group == "year"
              else func.to_char(filtered.c.effective_date, "YYYY-MM"))
    rows = session.execute(
        select(period.label("period"), filtered.c.category, func.sum(filtered.c.amount), func.count())
        .group_by(period, filtered.c.category).order_by(period, filtered.c.category)).all()
    return CostSummary(categories=categories, series=[SeriesPoint(period=p, category=c, amount=float(a), records=n)
                                                      for p, c, a, n in rows])
