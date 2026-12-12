"""THE place that decides whether something belongs to the caller. Every endpoint that touches a document, deadline,
reminder or notification gets it through here (or through `owned_*` query builders), so "forgot the filter" has one
home to look in. Other people's objects answer 404, not 403: the caller must not learn that they exist."""
import uuid

from fastapi import HTTPException
from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session

from mailroom.models import ConsumptionRecord, CostRecord, Deadline, Document, Notification, Reminder, User


def owned_documents(user: User) -> Select:
    return select(Document).where(Document.user_id == user.id)


def owned_deadlines(user: User) -> Select:
    return select(Deadline).join(Document, Deadline.document_id == Document.id).where(Document.user_id == user.id)


def owned_costs(user: User) -> Select:
    return select(CostRecord).join(Document, CostRecord.document_id == Document.id).where(Document.user_id == user.id)


def owned_consumption(user: User) -> Select:
    return (select(ConsumptionRecord).join(Document, ConsumptionRecord.document_id == Document.id)
            .where(Document.user_id == user.id))


def owned_reminders(user: User) -> Select:
    return (select(Reminder).join(Deadline, Reminder.deadline_id == Deadline.id)
            .join(Document, Deadline.document_id == Document.id).where(Document.user_id == user.id))


def owned_notifications(user: User) -> Select:
    return select(Notification).where(Notification.user_id == user.id)


def get_owned_document(session: Session, user: User, document_id: uuid.UUID, *, lock: bool = False) -> Document:
    query = owned_documents(user).where(Document.id == document_id)
    if lock:
        query = query.with_for_update()
    doc = session.scalars(query).first()
    if doc is None:
        raise HTTPException(404, "document not found")
    return doc


def get_owned_deadline(session: Session, user: User, deadline_id: uuid.UUID, *, lock: bool = False) -> Deadline:
    query = owned_deadlines(user).where(Deadline.id == deadline_id)
    if lock:
        query = query.with_for_update(of=Deadline)
    deadline = session.scalars(query).first()
    if deadline is None:
        raise HTTPException(404, "deadline not found")
    return deadline


def get_owned_notification(session: Session, user: User, notification_id: uuid.UUID, *, lock: bool = False) -> Notification:
    query = owned_notifications(user).where(Notification.id == notification_id)
    if lock:
        query = query.with_for_update()
    notification = session.scalars(query).first()
    if notification is None:
        raise HTTPException(404, "notification not found")
    return notification


def adopt_orphans(session: Session, user: User) -> tuple[int, int]:
    """Give documents and notifications that have no owner (created before accounts existed) to `user`."""
    docs = session.execute(update(Document).where(Document.user_id.is_(None)).values(user_id=user.id)).rowcount
    notes = session.execute(update(Notification).where(Notification.user_id.is_(None)).values(user_id=user.id)).rowcount
    return docs, notes
