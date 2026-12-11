import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from mailroom.clock import get_now
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import Notification
from tests.helpers import as_user, get_or_make_user

NOW = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def client(session):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app)


def add(session, title, minute):
    n = Notification(user_id=get_or_make_user(session).id, title=title, body="b", created_at=datetime(2025, 3, 1, 10, minute, tzinfo=UTC))
    session.add(n)
    session.commit()
    return n


def test_list_is_newest_first_with_an_unread_count(client, session):
    add(session, "old", 1)
    add(session, "new", 5)
    body = client.get("/notifications").json()
    assert [n["title"] for n in body["items"]] == ["new", "old"]
    assert body["unread_count"] == 2


def test_mark_read_is_idempotent_and_updates_the_badge(client, session):
    n = add(session, "x", 1)
    add(session, "y", 2)
    first = client.post(f"/notifications/{n.id}/read").json()
    assert first["read_at"] is not None
    assert client.post(f"/notifications/{n.id}/read").json()["read_at"] == first["read_at"]
    body = client.get("/notifications").json()
    assert body["unread_count"] == 1
    assert [i["title"] for i in client.get("/notifications", params={"unread": True}).json()["items"]] == ["y"]


def test_read_all(client, session):
    add(session, "a", 1)
    add(session, "b", 2)
    assert client.post("/notifications/read-all").status_code == 204
    assert client.get("/notifications").json()["unread_count"] == 0


def test_unknown_notification(client):
    assert client.post(f"/notifications/{uuid.uuid4()}/read").status_code == 404


def test_limit_is_validated(client):
    assert client.get("/notifications", params={"limit": 0}).status_code == 422


def test_a_notification_points_to_its_letter_until_the_deadline_is_gone(client, session, tmp_path):
    from sqlalchemy import text

    from mailroom.models import Deadline, DocumentStatus
    from mailroom.storage import Storage
    from tests.test_pipeline import make_doc
    doc = make_doc(session, Storage(tmp_path), status=DocumentStatus.CONFIRMED)
    deadline = Deadline(document_id=doc.id, kind="response", due_date=NOW.date(), description="d", quote="q", page=1,
                        warnings=[], reminders_armed=True)
    session.add(deadline)
    session.flush()
    session.add(Notification(user_id=get_or_make_user(session).id, deadline_id=deadline.id, title="t", body="b"))
    session.commit()
    assert client.get("/notifications").json()["items"][0]["document_id"] == str(doc.id)
    session.execute(text("delete from deadlines"))                    # as when a letter is reopened: the text stays, the link goes
    session.commit()
    session.expire_all()
    assert client.get("/notifications").json()["items"][0]["document_id"] is None
