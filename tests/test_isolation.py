"""Two users, one database. Bob must never see, change or even learn about Alice's data.
This is the test that protects against the classic 'forgot the owner filter' bug, so it is deliberately exhaustive:
every endpoint that takes an id or returns user data is attacked, and a guard fails when a new one is not covered."""
import copy
import re
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.clock import get_now, get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import DocumentStatus, Notification
from mailroom.ownership import adopt_orphans
from mailroom.reminder_service import deliver_due_reminders
from mailroom.storage import Storage
from tests.helpers import as_user, get_or_make_user
from tests.test_costs import utility
from tests.test_pipeline import EXTRACTION, make_doc
from tests.test_upload import files, image_bytes

NOW = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


def build_client(session, tmp_path, username):
    app = create_app()
    as_user(app, session, username)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    app.dependency_overrides[get_today] = lambda: date(2025, 3, 1)
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app)


@pytest.fixture
def alice(session, tmp_path):
    return build_client(session, tmp_path, "alice")


@pytest.fixture
def bob(session, tmp_path):
    return build_client(session, tmp_path, "bob")


@pytest.fixture
def world(session, tmp_path, alice):
    """Alice owns: a confirmed letter with an armed deadline (so a reminder), and a delivered notification."""
    storage = Storage(tmp_path)
    owner = get_or_make_user(session, "alice")
    doc = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW, owner=owner)
    e = copy.deepcopy(EXTRACTION)
    e["letter_date"] = {"value": "2025-02-20", "quote": "x", "page": 1}
    e["deadlines"] = [{"kind": "objection", "date": "2025-03-20", "description": "Object.", "quote": "bis 20.03.2025", "page": 1}]
    doc.extraction = e
    session.commit()
    assert alice.post(f"/documents/{doc.id}/confirm").status_code == 200
    bills = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW, owner=owner)  # a utility statement: cost records
    bills.extraction, bills.doc_type = utility().model_dump(mode="json"), "utility_statement"
    session.commit()
    assert alice.post(f"/documents/{bills.id}/confirm").status_code == 200
    failed = make_doc(session, storage, status=DocumentStatus.FAILED, owner=owner)       # for /retry
    deliver_due_reminders(session, NOW + timedelta(days=10), Settings())                 # creates Alice's notification
    deadline = alice.get("/deadlines").json()["items"][0]["id"]
    notification = alice.get("/notifications").json()["items"][0]["id"]
    assert alice.get("/reminders", params={"state": "all"}).json(), "setup must give Alice a reminder"
    return {"document_id": str(doc.id), "failed_id": str(failed.id), "deadline_id": deadline, "notification_id": notification}


# every endpoint that addresses one object of someone else, with the verb and a body where one is required
OBJECT_CASES = [
    ("get", "/documents/{document_id}", None),
    ("delete", "/documents/{document_id}", None),
    ("get", "/documents/{document_id}/pages/{page_number}", None),
    ("get", "/documents/{document_id}/pages/{page_number}/thumbnail", None),
    ("put", "/documents/{document_id}/review", EXTRACTION),
    ("post", "/documents/{document_id}/deadline-preview", EXTRACTION),
    ("post", "/documents/{document_id}/confirm", None),
    ("post", "/documents/{document_id}/reopen", None),
    ("post", "/documents/{document_id}/summary-translation", {"language": "hi"}),
    ("post", "/documents/{failed_id}/retry", None),
    ("get", "/deadlines/{deadline_id}", None),
    ("post", "/deadlines/{deadline_id}/done", None),
    ("post", "/deadlines/{deadline_id}/dismiss", None),
    ("post", "/deadlines/{deadline_id}/reopen", None),
    ("post", "/deadlines/{deadline_id}/arm-reminders", None),
    ("post", "/notifications/{notification_id}/read", None),
]
LIST_CASES = [
    ("/documents", lambda b: b["total"] == 0 and b["items"] == []),
    ("/deadlines?status=open", lambda b: b["total"] == 0 and b["items"] == []),
    ("/deadlines?status=done", lambda b: b["total"] == 0),
    ("/reminders?state=all", lambda b: b == []),
    ("/costs", lambda b: b == {"items": [], "total": 0}),
    ("/costs/summary", lambda b: b == {"categories": [], "series": []}),
    ("/consumption", lambda b: b == {"items": [], "total": 0}),
    ("/consumption/summary", lambda b: b == {"units": [], "categories": [], "series": []}),
    ("/notifications", lambda b: b["items"] == [] and b["unread_count"] == 0),
]


def call(client, method, template, ids, body=None):
    url = template.format(page_number=1, **ids)
    kwargs = {"json": body} if body is not None else {}
    return getattr(client, method)(url, **kwargs)


def snapshot(session):
    """Everything Alice owns, in a form that changes if anybody touches it."""
    return {
        "docs": session.execute(text("select id, status, doc_type, reviewed, user_id from documents order by id")).all(),
        "deadlines": session.execute(text("select id, status, reminders_armed from deadlines order by id")).all(),
        "reminders": session.execute(text("select id, sent_at from reminders order by id")).all(),
        "notes": session.execute(text("select id, read_at, user_id from notifications order by id")).all(),
        "costs": session.execute(text("select id, amount, category from cost_records order by id")).all(),
        "consumption": session.execute(text("select id, quantity, unit from consumption_records order by id")).all(),
    }


@pytest.mark.parametrize("method,template,body", OBJECT_CASES, ids=[f"{m.upper()} {t}" for m, t, _ in OBJECT_CASES])
def test_bob_gets_404_for_every_object_endpoint(bob, world, method, template, body):
    r = call(bob, method, template, world, body)
    assert r.status_code == 404, f"{method.upper()} {template} answered {r.status_code} to the wrong user"


@pytest.mark.parametrize("method,template,body", OBJECT_CASES, ids=[f"{m.upper()} {t}" for m, t, _ in OBJECT_CASES])
def test_alice_still_reaches_her_own_objects(alice, world, method, template, body):
    """Without this the 404 test above would also pass if the endpoints were simply broken."""
    r = call(alice, method, template, world, body)
    assert r.status_code != 404, f"{method.upper()} {template} is not reachable for its owner"


@pytest.mark.parametrize("url,is_empty", LIST_CASES, ids=[u for u, _ in LIST_CASES])
def test_bob_sees_nothing_in_any_list(bob, world, url, is_empty):
    assert is_empty(bob.get(url).json())


@pytest.mark.parametrize("url", ["/documents", "/deadlines", "/reminders?state=all", "/notifications", "/costs", "/consumption"])
def test_alice_sees_her_data_in_the_same_lists(alice, world, url):
    body = alice.get(url).json()
    assert body and (body if isinstance(body, list) else body["items"])


def test_nothing_of_alices_changes_after_bob_tries_everything(alice, bob, session, world):
    before = snapshot(session)
    for method, template, body in OBJECT_CASES:
        call(bob, method, template, world, body)
    bob.post("/notifications/read-all")                    # must only touch Bob's own (zero) notifications
    assert snapshot(session) == before


def test_read_all_by_bob_leaves_alices_notifications_unread(alice, bob, world):
    assert bob.post("/notifications/read-all").status_code == 204
    assert alice.get("/notifications").json()["unread_count"] == 1


def test_a_foreign_object_looks_exactly_like_a_missing_one(bob, world):
    """Same status and same body, so Bob cannot even tell that Alice's id exists."""
    for method, template, body in OBJECT_CASES:
        theirs = call(bob, method, template, world, body)
        nothing = call(bob, method, template, {k: str(uuid.uuid4()) for k in world}, body)
        assert (theirs.status_code, theirs.json()) == (nothing.status_code, nothing.json()), template


def test_uploads_belong_to_the_uploader(alice, bob, session):
    doc_id = bob.post("/documents", files=files(image_bytes())).json()["id"]
    assert bob.get(f"/documents/{doc_id}").status_code == 200
    assert alice.get(f"/documents/{doc_id}").status_code == 404
    assert alice.get("/documents").json()["total"] == 0
    assert session.scalar(text("select user_id from documents where id = :i"), {"i": doc_id}) == get_or_make_user(session, "bob").id


def test_the_delivered_notification_belongs_to_the_documents_owner(alice, bob, world, session):
    assert session.query(Notification).one().user_id == get_or_make_user(session, "alice").id
    assert bob.get("/notifications").json()["items"] == []


def test_documents_without_an_owner_are_invisible_until_adopted(alice, bob, session, tmp_path):
    orphan = make_doc(session, Storage(tmp_path))
    session.execute(text("update documents set user_id = null where id = :i"), {"i": orphan.id})
    session.commit()
    for client in (alice, bob):
        assert client.get("/documents").json()["total"] == 0
        assert client.get(f"/documents/{orphan.id}").status_code == 404
    assert adopt_orphans(session, get_or_make_user(session, "alice"))[0] == 1
    session.commit()
    assert alice.get(f"/documents/{orphan.id}").status_code == 200
    assert bob.get(f"/documents/{orphan.id}").status_code == 404


# ---- the guard: a new endpoint cannot slip in without an isolation case ----
UNOWNED = {("get", "/health"), ("get", "/ready"), ("post", "/auth/login"), ("post", "/auth/logout"), ("get", "/auth/me"),
           ("post", "/auth/change-password"), ("patch", "/auth/me"), ("post", "/auth/logout-all"), ("get", "/meta"), ("get", "/admin/status"), ("post", "/documents"), ("get", "/documents"),
           ("get", "/costs"), ("get", "/costs/summary"), ("get", "/consumption"), ("get", "/consumption/summary"), ("get", "/deadlines"), ("get", "/reminders"), ("get", "/notifications"), ("post", "/notifications/read-all")}


def test_every_endpoint_is_covered_by_an_isolation_case(alice):
    covered = {(m, re.sub(r"\{failed_id\}", "{document_id}", t)) for m, t, _ in OBJECT_CASES}
    for path, operations in alice.app.openapi()["paths"].items():
        for method in operations:
            if (method, path) in UNOWNED or path.startswith("/admin/"):      # admin endpoints: see test_admin.py
                continue
            assert (method, path) in covered, f"{method.upper()} {path} has no isolation test: add it to OBJECT_CASES"


def test_profile_changes_only_ever_touch_the_caller(alice, bob, session):
    """PATCH /auth/me takes no id: it can only act on whoever is logged in. Prove it, rather than assume it."""
    from sqlalchemy import text
    alice_id = get_or_make_user(session, "alice").id
    before = session.execute(text("select display_name from users where id = :i"), {"i": alice_id}).scalar()
    assert bob.patch("/auth/me", json={"display_name": "Bob Was Here"}).status_code == 200
    assert session.execute(text("select display_name from users where id = :i"), {"i": alice_id}).scalar() == before
    assert get_or_make_user(session, "bob").display_name == "Bob Was Here"
