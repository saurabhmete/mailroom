import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from mailroom.models import TRANSITIONS, Document, DocumentStatus, IllegalTransition, Page


# ---- state machine (no database needed) ----
def test_every_status_has_transition_rules():
    assert set(TRANSITIONS) == set(DocumentStatus)


def test_happy_path():
    d = Document(status=DocumentStatus.UPLOADED)
    for step in (DocumentStatus.PROCESSING, DocumentStatus.NEEDS_REVIEW, DocumentStatus.CONFIRMED):
        d.transition_to(step)
    assert d.status is DocumentStatus.CONFIRMED


@pytest.mark.parametrize("start,target", [
    (DocumentStatus.UPLOADED, DocumentStatus.CONFIRMED),       # cannot skip processing and review
    (DocumentStatus.PROCESSING, DocumentStatus.CONFIRMED),     # cannot confirm what no human reviewed
    (DocumentStatus.FAILED, DocumentStatus.CONFIRMED),
    (DocumentStatus.CONFIRMED, DocumentStatus.PROCESSING),
])
def test_illegal_transitions_raise(start, target):
    d = Document(status=start)
    with pytest.raises(IllegalTransition):
        d.transition_to(target)
    assert d.status is start     # unchanged after the failed attempt


def test_failed_documents_can_be_retried():
    d = Document(status=DocumentStatus.FAILED)
    d.transition_to(DocumentStatus.PROCESSING)


# ---- database (real Postgres, real migrations) ----
def test_defaults_are_filled_by_the_database(session):
    d = Document()
    session.add(d)
    session.flush()
    session.refresh(d)
    assert isinstance(d.id, uuid.UUID)
    assert d.status is DocumentStatus.UPLOADED
    assert d.created_at is not None and d.updated_at is not None


def test_extraction_roundtrips_as_jsonb(session):
    d = Document(extraction={"doc_type": "tax_notice", "deadlines": [{"date": "2025-08-25"}]})
    session.add(d)
    session.flush()
    hit = session.scalar(text("select count(*) from documents where extraction @> '{\"doc_type\": \"tax_notice\"}'"))
    assert hit == 1       # JSONB is queryable inside Postgres, not just stored


def test_pages_are_ordered_and_cascade_on_delete(session):
    d = Document()
    d.pages = [Page(page_number=n, storage_path=f"x/{n}.jpg", content_type="image/jpeg", byte_size=1, sha256="0" * 64)
               for n in (2, 1)]
    session.add(d)
    session.flush()
    session.expire(d)
    assert [p.page_number for p in d.pages] == [1, 2]
    session.delete(d)
    session.flush()
    assert session.scalar(text("select count(*) from pages")) == 0


def test_duplicate_page_number_is_rejected(session):
    d = Document()
    mk = lambda: Page(page_number=1, storage_path="x.jpg", content_type="image/jpeg", byte_size=1, sha256="0" * 64)
    d.pages = [mk(), mk()]
    session.add(d)
    with pytest.raises(IntegrityError):
        session.flush()


def test_database_rejects_unknown_status(session):
    with pytest.raises(IntegrityError):
        session.execute(text("insert into documents (status) values ('banana')"))
