import copy
import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.clock import get_now, get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import DocumentStatus
from mailroom.storage import Storage
from tests.helpers import as_user
from tests.test_pipeline import EXTRACTION, make_doc

TODAY = date(2025, 3, 1)
NOW = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    app.dependency_overrides[get_today] = lambda: TODAY          # the clock is pinned
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app)


def review_doc(session, tmp_path, *deadlines):
    """A document in needs_review whose extraction carries the given (kind, date, quote) candidates."""
    d = make_doc(session, Storage(tmp_path), status=DocumentStatus.NEEDS_REVIEW)
    e = copy.deepcopy(EXTRACTION)
    e["letter_date"] = {"value": "2025-02-20", "quote": "x", "page": 1}
    e["deadlines"] = [{"kind": k, "date": dt, "description": "Do it.", "quote": q, "page": 1} for k, dt, q in deadlines]
    d.extraction = e
    session.commit()
    return d


def deadlines_in_db(session, doc):
    return session.execute(text("select kind, due_date, status, reminders_armed, warnings from deadlines "
                                "where document_id = :d order by due_date"), {"d": doc.id}).all()


def test_confirm_creates_deadlines_and_arms_clean_ones(client, session, tmp_path):
    doc = review_doc(session, tmp_path,
                     ("objection", "2025-04-30", "Einspruch bis 30.04.2025"),
                     ("payment_due", "2025-06-05", "wird am 05.06.2025 abgebucht"))
    r = client.post(f"/documents/{doc.id}/confirm")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "confirmed"
    got = {d["due_date"]: d for d in body["deadlines"]}
    assert got["2025-04-30"]["reminders_armed"] is True and got["2025-04-30"]["warnings"] == []
    assert got["2025-06-05"]["reminders_armed"] is False and got["2025-06-05"]["warnings"] == ["looks_like_direct_debit"]
    assert all(d["status"] == "open" for d in body["deadlines"])
    assert body["dropped_deadlines"] == []


def test_confirm_reports_dropped_candidates(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-02-30", "bis 30.02.2025"))
    body = client.post(f"/documents/{doc.id}/confirm").json()
    assert body["deadlines"] == []
    assert body["dropped_deadlines"][0]["date_text"] == "2025-02-30"


def test_confirm_uses_the_reviewed_deadlines_not_the_models(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    corrected = copy.deepcopy(doc.extraction)
    corrected["deadlines"] = []                       # the human deleted the false candidate
    assert client.put(f"/documents/{doc.id}/review", json=corrected).status_code == 200
    assert client.post(f"/documents/{doc.id}/confirm").json()["deadlines"] == []
    assert deadlines_in_db(session, doc) == []


def test_confirm_is_atomic_when_the_commit_fails(client, session, tmp_path, monkeypatch):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))

    def boom():
        raise RuntimeError("commit failed")
    monkeypatch.setattr(session, "commit", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/documents/{doc.id}/confirm")
    session.rollback()
    session.refresh(doc)
    assert doc.status is DocumentStatus.NEEDS_REVIEW and doc.reviewed is None
    assert deadlines_in_db(session, doc) == []


def test_reopen_removes_open_deadlines_but_keeps_handled_ones(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"), ("objection", "2025-05-01", "bis 01.05.2025"))
    client.post(f"/documents/{doc.id}/confirm")
    first = client.get("/deadlines").json()["items"][0]
    client.post(f"/deadlines/{first['id']}/done")
    client.post(f"/documents/{doc.id}/reopen")
    rows = deadlines_in_db(session, doc)
    assert [(r.kind, r.status) for r in rows] == [("response", "done")]       # only the handled one survives


def test_reconfirming_does_not_resurrect_a_dismissed_deadline(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    client.post(f"/documents/{doc.id}/confirm")
    dl = client.get("/deadlines").json()["items"][0]
    client.post(f"/deadlines/{dl['id']}/dismiss")
    client.post(f"/documents/{doc.id}/reopen")
    client.post(f"/documents/{doc.id}/confirm")
    rows = deadlines_in_db(session, doc)
    assert len(rows) == 1 and rows[0].status == "dismissed"
    assert client.get("/deadlines").json()["total"] == 0


def test_list_is_soonest_first_filtered_and_defaults_to_open(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-06-01", "a"), ("response", "2025-04-01", "b"), ("objection", "2025-05-01", "c"))
    client.post(f"/documents/{doc.id}/confirm")
    items = client.get("/deadlines").json()["items"]
    assert [i["due_date"] for i in items] == ["2025-04-01", "2025-05-01", "2025-06-01"]
    client.post(f"/deadlines/{items[0]['id']}/done")
    assert client.get("/deadlines").json()["total"] == 2
    assert client.get("/deadlines", params={"status": "done"}).json()["total"] == 1
    window = client.get("/deadlines", params={"due_from": "2025-05-01", "due_to": "2025-05-31"}).json()
    assert [i["due_date"] for i in window["items"]] == ["2025-05-01"]


def test_actions_and_their_rules(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    client.post(f"/documents/{doc.id}/confirm")
    dl = client.get("/deadlines").json()["items"][0]["id"]
    assert client.post(f"/deadlines/{dl}/done").json()["status"] == "done"
    assert client.post(f"/deadlines/{dl}/done").status_code == 409           # already done
    assert client.post(f"/deadlines/{dl}/dismiss").status_code == 409
    assert client.post(f"/deadlines/{dl}/reopen").json()["status"] == "open"
    assert client.post(f"/deadlines/{dl}/reopen").status_code == 409         # already open
    assert client.post(f"/deadlines/{dl}/dismiss").json()["status"] == "dismissed"


def test_arm_reminders_overrides_a_warning(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("payment_due", "2025-06-05", "wenn nicht per Lastschrift, überweisen Sie bis 05.06.2025"))
    dl = client.post(f"/documents/{doc.id}/confirm").json()["deadlines"][0]
    assert dl["reminders_armed"] is False
    armed = client.post(f"/deadlines/{dl['id']}/arm-reminders").json()
    assert armed["reminders_armed"] is True and armed["warnings"] == ["looks_like_direct_debit"]   # the warning stays visible
    assert client.post(f"/deadlines/{dl['id']}/arm-reminders").json()["reminders_armed"] is True    # idempotent


def test_arming_a_handled_deadline_is_refused(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    client.post(f"/documents/{doc.id}/confirm")
    dl = client.get("/deadlines").json()["items"][0]["id"]
    client.post(f"/deadlines/{dl}/dismiss")
    assert client.post(f"/deadlines/{dl}/arm-reminders").status_code == 409


def test_unknown_deadline(client):
    u = uuid.uuid4()
    assert client.get(f"/deadlines/{u}").status_code == 404
    for action in ("done", "dismiss", "reopen", "arm-reminders"):
        assert client.post(f"/deadlines/{u}/{action}").status_code == 404


def test_document_detail_lists_its_deadlines(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    assert client.get(f"/documents/{doc.id}").json()["deadlines"] == []
    client.post(f"/documents/{doc.id}/confirm")
    assert len(client.get(f"/documents/{doc.id}").json()["deadlines"]) == 1


def test_arming_reminders_for_a_date_that_has_passed_is_refused(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-02-25", "bis 25.02.2025"))        # the pinned clock says 1 March 2025
    dl = client.post(f"/documents/{doc.id}/confirm").json()["deadlines"][0]
    assert dl["warnings"] == ["already_past"] and dl["reminders_armed"] is False
    r = client.post(f"/deadlines/{dl['id']}/arm-reminders")
    assert r.status_code == 409 and "already passed" in r.json()["detail"]
    assert client.get(f"/deadlines/{dl['id']}").json()["reminders_armed"] is False


def test_deadlines_name_the_sender_of_their_letter(client, session, tmp_path):
    doc = review_doc(session, tmp_path, ("response", "2025-04-01", "bis 01.04.2025"))
    corrected = copy.deepcopy(doc.extraction)
    corrected["sender"] = {"value": "Corrected GmbH", "quote": "q", "page": 1}
    client.put(f"/documents/{doc.id}/review", json=corrected)
    client.post(f"/documents/{doc.id}/confirm")
    item = client.get("/deadlines").json()["items"][0]
    assert item["sender"] == "Corrected GmbH"                    # the human-approved name, not the model's
    assert item["document_id"] == str(doc.id)
