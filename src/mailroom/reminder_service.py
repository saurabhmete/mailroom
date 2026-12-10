"""Scheduling and delivering reminders. Scheduling runs inside the confirm/arm transactions; delivery runs in the worker."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailroom.config import Settings
from mailroom.models import Deadline, DeadlineStatus, Notification, Reminder
from mailroom.reminders import plan_reminders

BATCH = 50
OVERDUE_GRACE_MINUTES = 15       # a reminder unsent this long after its time counts as 'stuck' in the health signal

_LABEL = {"payment_due": "Payment", "objection": "Objection", "cancellation": "Cancellation", "response": "Reply",
          "submit_document": "Document", "other": "Deadline"}


def schedule_reminders(deadline: Deadline, now: datetime, settings: Settings) -> int:
    """Create the reminders for one deadline (no-op unless armed and open, or if it already has reminders)."""
    if not deadline.reminders_armed or deadline.status is not DeadlineStatus.OPEN or deadline.reminders:
        return 0
    moments = plan_reminders(deadline.kind, deadline.due_date, now, settings.timezone,
                             settings.reminder_offsets_days, settings.reminder_hour)
    for m in moments:
        deadline.reminders.append(Reminder(remind_at=m))
    return len(moments)


def _plural(n: int) -> str:
    return "day" if n == 1 else "days"


def _message(deadline: Deadline, now: datetime, settings: Settings) -> tuple[str, str, str]:
    """Title, body and priority of the in-app notification. It is shown only to the owner on their own server,
    so it can carry the details (description, sender)."""
    days = (deadline.due_date - now.astimezone(ZoneInfo(settings.timezone)).date()).days
    if days == 0:
        when = "today"
    elif days > 0:
        when = f"in {days} {_plural(days)}"
    else:
        when = f"overdue by {-days} {_plural(-days)}"
    title = f"{_LABEL.get(deadline.kind, 'Deadline')} deadline {when}"
    sender = ((deadline.document.reviewed or {}).get("sender") or {}).get("value")
    body = f"{deadline.description} Due {deadline.due_date:%d.%m.%Y}." + (f" From: {sender}." if sender else "")
    return title, body, "high" if days <= 1 else "default"


def _due_query(now: datetime):
    return (select(Reminder).join(Deadline)
            .where(Reminder.sent_at.is_(None), Reminder.remind_at <= now,
                   Deadline.status == DeadlineStatus.OPEN, Deadline.reminders_armed.is_(True)))


def deliver_due_reminders(session: Session, now: datetime, settings: Settings) -> int:
    """Turn every due reminder into an in-app notification. Returns how many were delivered.

    The notification row and `sent_at` are written in ONE transaction per reminder, so delivery is exactly-once: a
    crash before the commit leaves the reminder unsent (it is retried on the next tick), a commit leaves both rows.
    Rows are locked with SKIP LOCKED so several workers never deliver the same reminder. A reminder is NOT skipped
    because it is late."""
    rows = session.scalars(_due_query(now).order_by(Reminder.remind_at).limit(BATCH)
                           .with_for_update(of=Reminder, skip_locked=True)).all()
    for rem in rows:
        title, body, priority = _message(rem.deadline, now, settings)
        session.add(Notification(deadline_id=rem.deadline_id, user_id=rem.deadline.document.user_id,
                                 title=title, body=body, priority=priority))
        rem.sent_at = now
        session.commit()
    return len(rows)


def overdue_status(session: Session, now: datetime) -> tuple[int, datetime | None]:
    """How many due reminders are stuck unsent beyond the grace period, and when the oldest was due."""
    q = _due_query(now - timedelta(minutes=OVERDUE_GRACE_MINUTES)).subquery()
    count, oldest = session.execute(select(func.count(), func.min(q.c.remind_at))).one()
    return count, oldest
