import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import DocumentStatus
from mailroom.storage import Storage
from tests.helpers import as_user
from tests.test_pipeline import EXTRACTION, make_doc


@pytest.fixture
def storage(tmp_path):
    return Storage(tmp_path)


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    return TestClient(app)


def test_list_is_newest_first_filterable_and_paginated(client, session, storage):
    a = make_doc(session, storage, status=DocumentStatus.UPLOADED)
    b = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    c = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    session.execute(text("update documents set created_at = now() + (case id when :a then 0 when :b then 1 else 2 end) * interval '1 minute'"),
                    {"a": a.id, "b": b.id})
    session.commit()

    body = client.get("/documents").json()
    assert body["total"] == 3
    assert [i["id"] for i in body["items"]] == [str(c.id), str(b.id), str(a.id)]

    inbox = client.get("/documents", params={"status": "needs_review"}).json()
    assert inbox["total"] == 2 and {i["id"] for i in inbox["items"]} == {str(b.id), str(c.id)}

    page2 = client.get("/documents", params={"limit": 1, "offset": 1}).json()
    assert page2["total"] == 3 and [i["id"] for i in page2["items"]] == [str(b.id)]


def test_list_rejects_bad_parameters(client):
    assert client.get("/documents", params={"status": "banana"}).status_code == 422
    assert client.get("/documents", params={"limit": 0}).status_code == 422
    assert client.get("/documents", params={"limit": 1000}).status_code == 422


def test_summary_shows_sender_and_date_from_the_extraction(client, session, storage):
    doc = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    doc.extraction, doc.doc_type = EXTRACTION, "generic"
    session.commit()
    item = client.get("/documents").json()["items"][0]
    assert (item["sender"], item["letter_date"], item["doc_type"], item["page_count"]) == ("Test GmbH", "2025-01-02", "generic", 2)


def test_detail_has_extraction_pages_and_processing_info(client, session, storage):
    doc = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    doc.extraction, doc.model, doc.input_tokens = EXTRACTION, "m1", 99
    session.commit()
    body = client.get(f"/documents/{doc.id}").json()
    assert body["extraction"]["summary_en"] == "A test letter."
    assert body["model"] == "m1" and body["input_tokens"] == 99
    assert [p["url"] for p in body["pages"]] == [f"/documents/{doc.id}/pages/1", f"/documents/{doc.id}/pages/2"]


def test_failed_document_shows_its_error(client, session, storage):
    doc = make_doc(session, storage, status=DocumentStatus.FAILED)
    doc.error = "boom"
    session.commit()
    body = client.get(f"/documents/{doc.id}").json()
    assert body["status"] == "failed" and body["error"] == "boom" and body["extraction"] is None


def test_unknown_and_malformed_ids(client):
    assert client.get(f"/documents/{uuid.uuid4()}").status_code == 404
    assert client.get("/documents/not-a-uuid").status_code == 422


def test_page_image_is_served_privately(client, session, storage):
    doc = make_doc(session, storage)
    r = client.get(f"/documents/{doc.id}/pages/1")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.content.startswith(b"\xff\xd8\xff")


def test_missing_page_number_is_404(client, session, storage):
    doc = make_doc(session, storage)
    assert client.get(f"/documents/{doc.id}/pages/9").status_code == 404


def test_page_path_escaping_the_storage_root_is_refused(client, session, storage, tmp_path):
    doc = make_doc(session, storage, pages=1)
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("top secret")
    doc.pages[0].storage_path = "../secret.txt"      # as if a bug or an attacker had corrupted the row
    session.commit()
    r = client.get(f"/documents/{doc.id}/pages/1")
    assert r.status_code == 404 and b"top secret" not in r.content


def test_missing_file_on_disk_is_404(client, session, storage, tmp_path):
    doc = make_doc(session, storage, pages=1)
    (tmp_path / doc.pages[0].storage_path).unlink()
    assert client.get(f"/documents/{doc.id}/pages/1").status_code == 404


def jobs(session, doc):
    return session.execute(text("select status from procrastinate_jobs where task_name='process_document' and args->>'document_id' = :d"),
                           {"d": str(doc.id)}).all()


def test_retry_queues_a_failed_document(client, session, storage):
    doc = make_doc(session, storage, status=DocumentStatus.FAILED)
    r = client.post(f"/documents/{doc.id}/retry")
    assert r.status_code == 202
    assert len(jobs(session, doc)) == 1


@pytest.mark.parametrize("status", [DocumentStatus.UPLOADED, DocumentStatus.PROCESSING,
                                    DocumentStatus.NEEDS_REVIEW, DocumentStatus.CONFIRMED])
def test_only_failed_documents_can_be_retried(client, session, storage, status):
    doc = make_doc(session, storage, status=status)
    assert client.post(f"/documents/{doc.id}/retry").status_code == 409
    assert jobs(session, doc) == []


def test_retry_unknown_document(client):
    assert client.post(f"/documents/{uuid.uuid4()}/retry").status_code == 404


def test_several_statuses_can_be_requested_together(client, session, storage):
    make_doc(session, storage, status=DocumentStatus.UPLOADED)
    make_doc(session, storage, status=DocumentStatus.PROCESSING)
    make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    make_doc(session, storage, status=DocumentStatus.FAILED)
    r = client.get("/documents", params=[("status", "uploaded"), ("status", "processing")]).json()
    assert r["total"] == 2 and {i["status"] for i in r["items"]} == {"uploaded", "processing"}
    assert client.get("/documents", params=[("status", "failed")]).json()["total"] == 1
    assert client.get("/documents").json()["total"] == 4
