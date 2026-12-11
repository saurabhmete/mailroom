import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from mailroom.auth_deps import active_user
from mailroom.clock import get_now, get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.models import Deadline, DeadlineStatus, User
from mailroom.ownership import get_owned_deadline, owned_deadlines
from mailroom.reminder_service import schedule_reminders

router = APIRouter(prefix="/deadlines", tags=["deadlines"], dependencies=[Depends(active_user)])


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    kind: str
    due_date: date
    description: str
    quote: str                 # what the letter says, so the date can be checked against its source
    page: int
    sender: str | None         # who the letter is from, for lists
    warnings: list[str]        # why the engine did not arm reminders (empty = nothing suspicious)
    reminders_armed: bool
    status: DeadlineStatus
    created_at: datetime
    updated_at: datetime


class DeadlineList(BaseModel):
    items: list[DeadlineOut]
    total: int


@router.get("", response_model=DeadlineList)
def list_deadlines(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    status: DeadlineStatus | None = DeadlineStatus.OPEN,
    due_from: date | None = None,
    due_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DeadlineList:
    """Soonest first. Defaults to open deadlines: the 'what do I have to do' list."""
    query = owned_deadlines(user).options(contains_eager(Deadline.document))
    if status is not None:
        query = query.where(Deadline.status == status)
    if due_from is not None:
        query = query.where(Deadline.due_date >= due_from)
    if due_to is not None:
        query = query.where(Deadline.due_date <= due_to)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(query.order_by(Deadline.due_date, Deadline.id).limit(limit).offset(offset)).all()
    return DeadlineList(items=[DeadlineOut.model_validate(r) for r in rows], total=total)


@router.get("/{deadline_id}", response_model=DeadlineOut)
def get_deadline(deadline_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
                 user: Annotated[User, Depends(active_user)]) -> Deadline:
    return get_owned_deadline(session, user, deadline_id)


def _move(session: Session, user: User, deadline_id: uuid.UUID, target: DeadlineStatus,
          allowed_from: set[DeadlineStatus]) -> Deadline:
    d = get_owned_deadline(session, user, deadline_id, lock=True)
    if d.status not in allowed_from:
        raise HTTPException(409, f"cannot mark a deadline that is {d.status.value} as {target.value}")
    d.status = target
    session.commit()
    return d


@router.post("/{deadline_id}/done", response_model=DeadlineOut)
def mark_done(deadline_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)]) -> Deadline:
    return _move(session, user, deadline_id, DeadlineStatus.DONE, {DeadlineStatus.OPEN})


@router.post("/{deadline_id}/dismiss", response_model=DeadlineOut)
def dismiss(deadline_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)]) -> Deadline:
    return _move(session, user, deadline_id, DeadlineStatus.DISMISSED, {DeadlineStatus.OPEN})


@router.post("/{deadline_id}/reopen", response_model=DeadlineOut)
def reopen(deadline_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)]) -> Deadline:
    return _move(session, user, deadline_id, DeadlineStatus.OPEN, {DeadlineStatus.DONE, DeadlineStatus.DISMISSED})


@router.post("/{deadline_id}/arm-reminders", response_model=DeadlineOut)
def arm_reminders(
    deadline_id: uuid.UUID,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    now: Annotated[datetime, Depends(get_now)],
    today: Annotated[date, Depends(get_today)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Deadline:
    """Override the engine: 'I looked at the warning, this one matters, remind me anyway.' Idempotent."""
    d = get_owned_deadline(session, user, deadline_id, lock=True)
    if d.status is not DeadlineStatus.OPEN:
        raise HTTPException(409, f"cannot arm reminders for a deadline that is {d.status.value}")
    if d.due_date < today:                    # nothing would ever be scheduled, so do not pretend that reminders are on
        raise HTTPException(409, "this date has already passed, so there is nothing left to remind you about")
    d.reminders_armed = True
    schedule_reminders(d, now, settings)
    session.commit()
    return d
