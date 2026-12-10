from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from mailroom.config import Settings
from mailroom.reminders import plan_reminders

OFFSETS = Settings().reminder_offsets_days
BERLIN = ZoneInfo("Europe/Berlin")


def plan(kind, due, now):
    return plan_reminders(kind, due, now, "Europe/Berlin", OFFSETS)


def at(y, m, d, h=9):
    return datetime(y, m, d, h, 0, tzinfo=BERLIN)


def test_all_offsets_in_the_future_give_one_reminder_each_at_nine_local():
    now = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
    assert plan("objection", date(2025, 5, 1), now) == [at(2025, 4, 17), at(2025, 4, 28)]    # 14 and 3 days before


def test_kind_decides_the_offsets():
    now = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
    assert plan("payment_due", date(2025, 5, 1), now) == [at(2025, 4, 24), at(2025, 4, 29)]  # 7 and 2
    assert plan("response", date(2025, 5, 1), now) == [at(2025, 4, 26), at(2025, 4, 30)]     # 5 and 1


def test_late_offsets_collapse_into_one_immediate_reminder():
    now = datetime(2025, 4, 25, 12, 0, tzinfo=UTC)                  # 6 days before: the 14-day offset is gone
    assert plan("objection", date(2025, 5, 1), now) == [now, at(2025, 4, 28)]


def test_all_offsets_gone_gives_a_single_immediate_reminder():
    now = datetime(2025, 4, 30, 12, 0, tzinfo=UTC)                  # one day before an objection deadline
    assert plan("objection", date(2025, 5, 1), now) == [now]


def test_due_today_still_gets_a_reminder():
    now = datetime(2025, 5, 1, 12, 0, tzinfo=UTC)
    assert plan("payment_due", date(2025, 5, 1), now) == [now]


def test_a_passed_due_date_gets_nothing():
    assert plan("payment_due", date(2025, 4, 30), datetime(2025, 5, 1, 12, 0, tzinfo=UTC)) == []


def test_today_is_judged_in_the_configured_timezone_not_utc():
    # 23:30 UTC on 30 April is already 1 May in Berlin: a deadline of 30 April has passed there.
    now = datetime(2025, 4, 30, 23, 30, tzinfo=UTC)
    assert plan("response", date(2025, 4, 30), now) == []
    assert plan("response", date(2025, 5, 1), now) == [now]


def test_unknown_kind_uses_the_default_offsets():
    now = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
    assert plan("something_new", date(2025, 5, 1), now) == plan("other", date(2025, 5, 1), now)


def test_summer_time_is_handled_by_the_timezone_database():
    now = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
    first = plan("payment_due", date(2025, 4, 3), now)[0]          # 27 March: before DST starts on 30 March
    last = plan("response", date(2025, 4, 3), now)[-1]             # 2 April: after
    assert first.utcoffset().total_seconds() == 3600 * 1 and last.utcoffset().total_seconds() == 3600 * 2
