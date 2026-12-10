import copy
import uuid

import pytest
from fastapi.testclient import TestClient

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import DocumentStatus
from mailroom.storage import Storage
from tests.helpers import as_user
from tests.test_pipeline import EXTRACTION, make_doc


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    return TestClient(app)


@pytest.fixture
def doc(session, tmp_path):
    d = make_doc(session, Storage(tmp_path), status=DocumentStatus.NEEDS_REVIEW)
    d.extraction, d.doc_type = copy.deepcopy(EXTRACTION), "generic"
    session.commit()
    return d


def corrected(**changes):
    e = copy.deepcopy(EXTRACTION)
    e.update(changes)
    return e


def test_saving_a_review_keeps_the_models_answer_untouched(client, doc):
    new_sender = {"value": "Corrected GmbH", "quote": "Corrected GmbH", "page": 1}
    r = client.put(f"/documents/{doc.id}/review", json=corrected(sender=new_sender))
    assert r.status_code == 200
    body = r.json()
    assert body["reviewed"]["sender"]["value"] == "Corrected GmbH"
    assert body["extraction"]["sender"]["value"] == "Test GmbH"          # the original is never edited
    assert body["reviewed_at"] is not None
    assert body["status"] == "needs_review"
    assert body["sender"] == "Corrected GmbH"                            # list/summary views show the approved value


def test_review_can_correct_the_document_type(client, doc):
    r = client.put(f"/documents/{doc.id}/review", json=corrected(doc_type="tax_notice"))
    assert r.json()["doc_type"] == "tax_notice"


def test_review_body_is_validated_by_the_schema(client, doc):
    bad_date = corrected(letter_date={"value": "02.01.2025", "quote": "x", "page": 1})
    assert client.put(f"/documents/{doc.id}/review", json=bad_date).status_code == 422
    assert client.put(f"/documents/{doc.id}/review", json={"doc_type": "banana"}).status_code == 422
    assert client.get(f"/documents/{doc.id}").json()["reviewed"] is None      # nothing saved


@pytest.mark.parametrize("status", [DocumentStatus.UPLOADED, DocumentStatus.PROCESSING,
                                    DocumentStatus.FAILED, DocumentStatus.CONFIRMED])
def test_review_can_only_be_edited_in_needs_review(client, session, tmp_path, status):
    d = make_doc(session, Storage(tmp_path), status=status)
    assert client.put(f"/documents/{d.id}/review", json=EXTRACTION).status_code == 409


def test_confirm_without_edits_approves_the_models_answer(client, doc):
    r = client.post(f"/documents/{doc.id}/confirm")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "confirmed"
    assert body["reviewed"] == body["extraction"]
    assert body["reviewed_at"] is not None


def test_confirm_keeps_saved_edits(client, doc):
    client.put(f"/documents/{doc.id}/review", json=corrected(summary_en="Edited by a human."))
    body = client.post(f"/documents/{doc.id}/confirm").json()
    assert body["reviewed"]["summary_en"] == "Edited by a human."
    assert body["extraction"]["summary_en"] == "A test letter."


@pytest.mark.parametrize("status", [DocumentStatus.UPLOADED, DocumentStatus.PROCESSING,
                                    DocumentStatus.FAILED, DocumentStatus.CONFIRMED])
def test_confirm_only_from_needs_review(client, session, tmp_path, status):
    d = make_doc(session, Storage(tmp_path), status=status)
    assert client.post(f"/documents/{d.id}/confirm").status_code == 409


def test_reopen_returns_to_review_and_keeps_the_edits(client, doc):
    client.put(f"/documents/{doc.id}/review", json=corrected(summary_en="Edited."))
    client.post(f"/documents/{doc.id}/confirm")
    r = client.post(f"/documents/{doc.id}/reopen")
    assert r.status_code == 200
    assert r.json()["status"] == "needs_review"
    assert r.json()["reviewed"]["summary_en"] == "Edited."
    assert client.put(f"/documents/{doc.id}/review", json=corrected(summary_en="Again.")).status_code == 200


def test_reopen_only_from_confirmed(client, doc):
    assert client.post(f"/documents/{doc.id}/reopen").status_code == 409


def test_unknown_document(client):
    u = uuid.uuid4()
    assert client.put(f"/documents/{u}/review", json=EXTRACTION).status_code == 404
    assert client.post(f"/documents/{u}/confirm").status_code == 404
    assert client.post(f"/documents/{u}/reopen").status_code == 404


def test_a_new_model_answer_discards_an_old_review(session, tmp_path):
    from mailroom.pipeline import process_document
    from tests.test_pipeline import FakeProvider
    storage = Storage(tmp_path)
    d = make_doc(session, storage, status=DocumentStatus.PROCESSING)
    d.reviewed, d.reviewed_at = {"stale": True}, d.created_at
    session.commit()
    process_document(session, storage, FakeProvider(), d.id, final_attempt=False)
    session.refresh(d)
    assert d.reviewed is None and d.reviewed_at is None
