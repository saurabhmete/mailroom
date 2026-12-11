import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from mailroom.auth_deps import active_user
from mailroom.clock import get_now
from mailroom.db import get_session
from mailroom.models import Notification, User
from mailroom.ownership import get_owned_notification, owned_notifications

router = APIRouter(prefix="/notifications", tags=["notifications"], dependencies=[Depends(active_user)])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    deadline_id: uuid.UUID | None
    document_id: uuid.UUID | None     # the letter it is about, to open it from the list
    title: str
    body: str
    priority: str
    created_at: datetime
    read_at: datetime | None


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread_count: int          # for the badge in the portal's header, independent of the page returned


@router.get("", response_model=NotificationList)
def list_notifications(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    unread: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> NotificationList:
    """Newest first. The portal polls `?unread=true` and shows `unread_count` as a badge."""
    query = owned_notifications(user).options(selectinload(Notification.deadline))
    if unread:
        query = query.where(Notification.read_at.is_(None))
    items = session.scalars(query.order_by(Notification.created_at.desc(), Notification.id).limit(limit)).all()
    unread_count = session.scalar(select(func.count()).select_from(Notification)
                                  .where(Notification.user_id == user.id, Notification.read_at.is_(None)))
    return NotificationList(items=[NotificationOut.model_validate(n) for n in items], unread_count=unread_count)


@router.post("/read-all", status_code=204)
def read_all(session: Annotated[Session, Depends(get_session)], user: Annotated[User, Depends(active_user)],
             now: Annotated[datetime, Depends(get_now)]) -> None:
    session.execute(update(Notification)
                    .where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=now))
    session.commit()


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
              user: Annotated[User, Depends(active_user)], now: Annotated[datetime, Depends(get_now)]) -> Notification:
    n = get_owned_notification(session, user, notification_id, lock=True)
    if n.read_at is None:               # idempotent: reading twice keeps the first timestamp
        n.read_at = now
        session.commit()
    return n
