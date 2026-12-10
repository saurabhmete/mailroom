"""Persisting what the deadline engine derives. Called inside the confirm/reopen transactions (the caller commits)."""
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mailroom.config import Settings
from mailroom.deadlines import DroppedDeadline, derive_deadlines
from mailroom.extraction.schema import Extraction
from mailroom.models import Deadline, DeadlineStatus, Document
from mailroom.reminder_service import schedule_reminders


def create_deadlines(session: Session, doc: Document, today: date, now: datetime, settings: Settings) -> list[DroppedDeadline]:
    """Derive deadlines from the human-reviewed data and store them. Returns the candidates that were dropped.

    A deadline the user already marked done/dismissed (kept across a reopen) is not created again, so confirming a
    second time never resurrects something the user dealt with."""
    result = derive_deadlines(Extraction.model_validate(doc.reviewed), today)
    existing = {(d.kind, d.due_date) for d in session.scalars(select(Deadline).where(Deadline.document_id == doc.id))}
    for draft in result.deadlines:
        if (draft.kind, draft.due_date) in existing:
            continue
        deadline = Deadline(
            kind=draft.kind, due_date=draft.due_date, description=draft.description, quote=draft.quote, page=draft.page,
            warnings=list(draft.warnings), reminders_armed=draft.arm_reminders,
            status=DeadlineStatus.OPEN)     # explicit: column defaults only apply at INSERT, but scheduling looks at it now
        doc.deadlines.append(deadline)
        schedule_reminders(deadline, now, settings)      # no-op unless armed; same transaction as the confirm
    return result.dropped


def remove_open_deadlines(session: Session, doc: Document) -> None:
    """On reopen: open deadlines came from a review that is being changed, so they go; done/dismissed ones stay."""
    session.execute(delete(Deadline).where(Deadline.document_id == doc.id, Deadline.status == DeadlineStatus.OPEN))
    session.expire(doc, ["deadlines"])
