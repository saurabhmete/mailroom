import copy
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.clock import get_now, get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import Deadline, DeadlineStatus, DocumentStatus, Notification, Reminder, UserRole
from mailroom.reminder_service import deliver_due_reminders, overdue_status
from mailroom.storage import Storage
from tests.helpers import as_user
from tests.test_pipeline import EXTRACTION, make_doc

NOW = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
SETTINGS = Settings()


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    app.dependency_overrides[get_today] = lambda: date(2025, 3, 1)
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app)


def confirmed_doc(client, session, tmp_path, *deadlines):
    d = make_doc(session, Storage(tmp_path), status=DocumentStatus.NEEDS_REVIEW)
    e = copy.deepcopy(EXTRACTION)
    e["letter_date"] = {"value": "2025-02-20", "quote": "x", "page": 1}
    e["sender"] = {"value": "Finanzamt Beispielstadt", "quote": "x", "page": 1}
    e["deadlines"] = [{"kind": k, "date": dt, "description": "Reply to the office.", "quote": q, "page": 1} for k, dt, q in deadlines]
    d.extraction = e
    session.commit()
    client.post(f"/documents/{d.id}/confirm")
    return d


def reminders_of(session, doc):
    return session.execute(text("select r.remind_at, r.sent_at from reminders r join deadlines d on d.id = r.deadline_id "
                                "where d.document_id = :d order by r.remind_at"), {"d": doc.id}).all()


# ---- scheduling ----
def test_confirm_schedules_reminders_for_armed_deadlines(client, session, tmp_path):
    doc = confirmed_doc(client, session, tmp_path, ("objection", "2025-05-01", "Einspruch bis 01.05.2025"))
    assert len(reminders_of(session, doc)) == 2                       # 14 and 3 days before


def test_warned_deadlines_get_no_reminders_until_armed(client, session, tmp_path):
    doc = confirmed_doc(client, session, tmp_path, ("payment_due", "2025-06-05", "wird am 05.06.2025 abgebucht"))
    assert reminders_of(session, doc) == []
    dl = client.get("/deadlines").json()["items"][0]["id"]
    assert client.post(f"/deadlines/{dl}/arm-reminders").status_code == 200
    assert len(reminders_of(session, doc)) == 2                       # 7 and 2 days before
    client.post(f"/deadlines/{dl}/arm-reminders")                     # arming twice must not duplicate
    assert len(reminders_of(session, doc)) == 2


def test_reopening_the_document_removes_its_unsent_reminders(client, session, tmp_path):
    doc = confirmed_doc(client, session, tmp_path, ("objection", "2025-05-01", "bis 01.05.2025"))
    client.post(f"/documents/{doc.id}/reopen")
    assert reminders_of(session, doc) == []


def test_late_letter_still_gets_an_immediate_reminder(client, session, tmp_path):
    doc = confirmed_doc(client, session, tmp_path, ("response", "2025-03-03", "bis 03.03.2025"))
    rows = reminders_of(session, doc)
    assert [r.remind_at for r in rows][0] == NOW                       # 5-day offset is gone: one reminder right now


# ---- delivery ----
def due_reminder(session, deadline_status=DeadlineStatus.OPEN, armed=True, minutes_ago=0, due=date(2025, 3, 5)):
    d = make_doc(session, Storage("/tmp"), status=DocumentStatus.CONFIRMED, pages=0)
    d.reviewed = {"sender": {"value": "Finanzamt Beispielstadt"}}
    dl = Deadline(document_id=d.id, kind="payment_due", due_date=due, description="Pay the invoice.", quote="q", page=1,
                  warnings=[], reminders_armed=armed, status=deadline_status)
    dl.reminders.append(Reminder(remind_at=NOW - timedelta(minutes=minutes_ago)))
    session.add(dl)
    session.commit()
    return dl.reminders[0]


def notifications(session):
    return session.query(Notification).order_by(Notification.created_at).all()


def test_a_due_reminder_becomes_one_notification_exactly_once(session):
    rem = due_reminder(session)
    assert deliver_due_reminders(session, NOW, SETTINGS) == 1
    assert deliver_due_reminders(session, NOW, SETTINGS) == 0       # second tick: nothing left
    session.refresh(rem)
    assert rem.sent_at == NOW and len(notifications(session)) == 1


def test_notification_text_carries_the_details(session):
    due_reminder(session)
    deliver_due_reminders(session, NOW, SETTINGS)
    n = notifications(session)[0]
    assert n.title == "Payment deadline in 4 days" and n.priority == "default"
    assert "Pay the invoice." in n.body and "05.03.2025" in n.body and "Finanzamt Beispielstadt" in n.body
    assert n.read_at is None and n.deadline_id is not None


def test_urgent_reminders_get_high_priority_and_overdue_wording(session):
    due_reminder(session, due=date(2025, 3, 2))
    due_reminder(session, due=date(2025, 2, 27))
    deliver_due_reminders(session, NOW, SETTINGS)
    assert sorted(n.title for n in notifications(session)) == ["Payment deadline in 1 day", "Payment deadline overdue by 2 days"]
    assert {n.priority for n in notifications(session)} == {"high"}


def test_future_reminders_wait(session):
    rem = due_reminder(session, minutes_ago=-60)
    assert deliver_due_reminders(session, NOW, SETTINGS) == 0
    session.refresh(rem)
    assert rem.sent_at is None and notifications(session) == []


def test_a_late_reminder_is_still_delivered(session):
    rem = due_reminder(session, minutes_ago=60 * 24 * 3)               # three days late (worker was down)
    assert deliver_due_reminders(session, NOW, SETTINGS) == 1
    session.refresh(rem)
    assert rem.sent_at is not None


@pytest.mark.parametrize("status", [DeadlineStatus.DONE, DeadlineStatus.DISMISSED])
def test_handled_deadlines_deliver_nothing(session, status):
    due_reminder(session, deadline_status=status)
    assert deliver_due_reminders(session, NOW, SETTINGS) == 0 and notifications(session) == []


def test_unarmed_deadlines_deliver_nothing(session):
    due_reminder(session, armed=False)
    assert deliver_due_reminders(session, NOW, SETTINGS) == 0


def test_a_failure_before_commit_leaves_the_reminder_for_the_next_tick(session, monkeypatch):
    """Exactly-once: notification and sent_at are one transaction. If the commit does not happen, neither exists."""
    rem = due_reminder(session)
    real_commit = session.commit

    def boom():
        raise RuntimeError("db hiccup")
    monkeypatch.setattr(session, "commit", boom)
    with pytest.raises(RuntimeError):
        deliver_due_reminders(session, NOW, SETTINGS)
    session.rollback()
    monkeypatch.setattr(session, "commit", real_commit)
    session.refresh(rem)
    assert rem.sent_at is None and notifications(session) == []
    assert deliver_due_reminders(session, NOW + timedelta(minutes=5), SETTINGS) == 1     # next tick succeeds


# ---- the health signal and the listing ----
def test_stuck_reminders_show_up_in_the_admin_status(client, session):
    due_reminder(session, minutes_ago=60)
    admin_client = TestClient(client.app)
    as_user(client.app, session, "boss", UserRole.ADMIN)
    body = admin_client.get("/admin/status").json()
    assert body["reminders_overdue"] == 1 and body["oldest_overdue_since"] is not None
    assert overdue_status(session, NOW)[0] == 1


def test_a_reminder_just_due_is_not_yet_counted_as_stuck(client, session):
    due_reminder(session, minutes_ago=2)
    as_user(client.app, session, "boss", UserRole.ADMIN)
    assert client.get("/admin/status").json()["reminders_overdue"] == 0


def test_the_admin_status_is_for_admins_only(client):
    assert client.get("/admin/status").status_code == 403         # the default test user is an ordinary user


def test_reminders_listing_filters_by_state(client, session):
    due_reminder(session, minutes_ago=5)
    sent = due_reminder(session, minutes_ago=10)
    deliver_due_reminders(session, NOW - timedelta(minutes=7), SETTINGS)    # sends only `sent`
    assert [r["id"] for r in client.get("/reminders", params={"state": "sent"}).json()] == [str(sent.id)]
    assert len(client.get("/reminders", params={"state": "pending"}).json()) == 1
    assert len(client.get("/reminders", params={"state": "all"}).json()) == 2


# ---- task registration ----
def test_delivery_is_registered_as_a_periodic_task():
    from mailroom.queue import app
    assert "send_due_reminders" in app.tasks
    assert any(p.task.name == "send_due_reminders" for p in app.periodic_registry.periodic_tasks.values())
