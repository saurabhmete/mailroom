"""When to remind. Pure function: the clock is an argument, so every case is testable (decision 011)."""
from datetime import date as date_
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

DEFAULT_KIND = "other"


def plan_reminders(kind: str, due_date: date_, now: datetime, tz: str, offsets_by_kind: dict[str, list[int]],
                   hour: int = 9) -> list[datetime]:
    """Return the moments (timezone-aware) at which to remind about a deadline.

    - Each offset N means: N days before the due date at `hour`:00 local time.
    - Offsets already behind us collapse into ONE reminder right now ("it is late, but here it is"), so a letter
      that arrives with a deadline in 2 days still produces a reminder instead of silence.
    - A due date that has passed gets nothing: there is nothing left to act on.
    - Due today counts as not passed (a due date means 'until the end of that day')."""
    zone = ZoneInfo(tz)
    if due_date < now.astimezone(zone).date():
        return []
    offsets = offsets_by_kind.get(kind) or offsets_by_kind.get(DEFAULT_KIND) or [1]
    moments = sorted({datetime.combine(due_date - timedelta(days=n), time(hour), zone) for n in offsets})
    planned = [m for m in moments if m > now]
    if len(planned) < len(moments):            # at least one offset is already in the past
        planned.insert(0, now)
    return planned
