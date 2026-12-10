import io

import pytest
from PIL import Image

from mailroom.extraction.provider import CallMeta, ProviderBusy, ProviderConfig, ProviderError
from mailroom.extraction.schema import Extraction
from mailroom.models import Document, DocumentStatus, Page
from mailroom.pipeline import process_document
from mailroom.storage import Storage
from tests.helpers import get_or_make_user

EXTRACTION = {
    "doc_type": "generic", "doc_type_confidence": 0.9,
    "sender": {"value": "Test GmbH", "quote": "Test GmbH", "page": 1},
    "letter_date": {"value": "2025-01-02", "quote": "02.01.2025", "page": 1},
    "summary_en": "A test letter.", "deadlines": [],
}


class FakeProvider:
    def __init__(self, result=None, raises=None, allows_real=False):
        self.config = ProviderConfig("fake", "fake-model", "NO_KEY", allows_real_letters=allows_real)
        self.result, self.raises, self.calls = result, raises, []

    def extract(self, pages):
        self.calls.append(len(pages))
        if self.raises:
            raise self.raises
        return Extraction.model_validate(EXTRACTION), CallMeta("fake-model", 0.1, 111, 22)


@pytest.fixture
def storage(tmp_path):
    return Storage(tmp_path)


def make_doc(session, storage, *, synthetic=True, pages=2, status=DocumentStatus.UPLOADED, owner=None):
    owner = owner or get_or_make_user(session)
    doc = Document(status=status, is_synthetic=synthetic, user_id=owner.id)
    session.add(doc)
    session.flush()
    for n in range(1, pages + 1):
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "JPEG")
        stored = storage.save_page(doc.id, n, "jpg", "image/jpeg", buf.getvalue())
        doc.pages.append(Page(page_number=n, storage_path=stored.relative_path, content_type="image/jpeg",
                              byte_size=stored.byte_size, sha256=stored.sha256))
    session.commit()
    return doc


def test_success_stores_result_and_waits_for_review(session, storage):
    doc = make_doc(session, storage)
    p = FakeProvider()
    process_document(session, storage, p, doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.NEEDS_REVIEW
    assert p.calls == [2]                                   # both pages in ONE call (decision 005)
    assert doc.extraction["sender"]["value"] == "Test GmbH"
    assert (doc.doc_type, doc.provider, doc.model) == ("generic", "fake", "fake-model")
    assert (doc.input_tokens, doc.output_tokens) == (111, 22)
    assert doc.prompt_version and doc.error is None


def test_real_letter_is_never_sent_to_an_uncleared_provider(session, storage):
    doc = make_doc(session, storage, synthetic=False)
    p = FakeProvider(allows_real=False)
    process_document(session, storage, p, doc.id, final_attempt=False)
    session.refresh(doc)
    assert p.calls == []                                    # the provider was never called
    assert doc.status is DocumentStatus.FAILED
    assert "not cleared for real letters" in doc.error


def test_real_letter_goes_to_a_cleared_provider(session, storage):
    doc = make_doc(session, storage, synthetic=False)
    process_document(session, storage, FakeProvider(allows_real=True), doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.NEEDS_REVIEW


def test_temporary_error_keeps_processing_and_asks_for_retry(session, storage):
    doc = make_doc(session, storage)
    with pytest.raises(ProviderBusy):
        process_document(session, storage, FakeProvider(raises=ProviderBusy("503")), doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.PROCESSING


def test_retry_after_temporary_error_succeeds(session, storage):
    doc = make_doc(session, storage)
    with pytest.raises(ProviderBusy):
        process_document(session, storage, FakeProvider(raises=ProviderBusy("503")), doc.id, final_attempt=False)
    process_document(session, storage, FakeProvider(), doc.id, final_attempt=False)   # second attempt, status is 'processing'
    session.refresh(doc)
    assert doc.status is DocumentStatus.NEEDS_REVIEW


def test_temporary_error_on_last_attempt_marks_failed(session, storage):
    doc = make_doc(session, storage)
    process_document(session, storage, FakeProvider(raises=ProviderBusy("503")), doc.id, final_attempt=True)
    session.refresh(doc)
    assert doc.status is DocumentStatus.FAILED
    assert "temporary" in doc.error


def test_permanent_error_fails_immediately_without_retry(session, storage):
    doc = make_doc(session, storage)
    process_document(session, storage, FakeProvider(raises=ProviderError("bad key")), doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.FAILED
    assert "bad key" in doc.error


def test_missing_page_file_fails_the_document(session, storage, tmp_path):
    doc = make_doc(session, storage, pages=1)
    (tmp_path / doc.pages[0].storage_path).unlink()
    process_document(session, storage, FakeProvider(), doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.FAILED


def test_duplicate_job_for_a_finished_document_does_nothing(session, storage):
    doc = make_doc(session, storage, status=DocumentStatus.NEEDS_REVIEW)
    p = FakeProvider()
    process_document(session, storage, p, doc.id, final_attempt=False)
    assert p.calls == []


def test_failed_document_can_be_retried_and_clears_the_error(session, storage):
    doc = make_doc(session, storage)
    process_document(session, storage, FakeProvider(raises=ProviderError("x")), doc.id, final_attempt=False)
    process_document(session, storage, FakeProvider(), doc.id, final_attempt=False)
    session.refresh(doc)
    assert doc.status is DocumentStatus.NEEDS_REVIEW and doc.error is None


def test_unknown_document_id_is_ignored(session, storage):
    import uuid
    process_document(session, storage, FakeProvider(), uuid.uuid4(), final_attempt=False)
