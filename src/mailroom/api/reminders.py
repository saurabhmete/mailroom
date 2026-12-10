import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from mailroom.auth_deps import active_user
from mailroom.db import get_session
from mailroom.models import Reminder, User
from mailroom.ownership import owned_reminders

router = APIRouter(prefix="/reminders", tags=["reminders"], dependencies=[Depends(active_user)])


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    deadline_id: uuid.UUID
    remind_at: datetime
    sent_at: datetime | None


@router.get("", response_model=list[ReminderOut])
def list_reminders(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    state: Literal["pending", "sent", "all"] = "pending",
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[Reminder]:
    """What is scheduled (`pending`) or has already been delivered to the portal (`sent`)."""
    query = owned_reminders(user).order_by(Reminder.remind_at).limit(limit)
    if state == "pending":
        query = query.where(Reminder.sent_at.is_(None))
    elif state == "sent":
        query = query.where(Reminder.sent_at.is_not(None))
    return list(session.scalars(query))
