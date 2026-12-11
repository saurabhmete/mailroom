"""Processing one uploaded document: load pages, call the provider, store the result, move the status.

Plain synchronous code with everything injected (session, storage, provider), so it is tested with a fake
provider and a real database. The Procrastinate task in tasks.py is a thin wrapper around `process_document`."""
import logging
import uuid

from sqlalchemy.orm import Session

from mailroom.extraction.provider import Provider, ProviderBusy, ProviderError
from mailroom.models import Document, DocumentStatus
from mailroom.storage import Storage, StorageLocked

log = logging.getLogger(__name__)


def _fail(session: Session, doc: Document, message: str) -> None:
    doc.error = message[:1000]
    doc.transition_to(DocumentStatus.FAILED)
    session.commit()
    log.warning("document %s failed: %s", doc.id, message)


def process_document(session: Session, storage: Storage, provider: Provider, document_id: uuid.UUID,
                     *, final_attempt: bool) -> None:
    """Run extraction for one document.

    Returns normally when the document reached a final state (needs_review or failed) or needs nothing.
    Raises ProviderBusy when the problem is temporary AND the queue may retry; the document then stays in
    'processing'. On the final attempt a temporary problem is recorded as 'failed' instead."""
    # Lock the row so two workers can never process the same document at once (the second waits, then sees the new status).
    doc = session.get(Document, document_id, with_for_update=True)
    if doc is None:
        log.warning("document %s does not exist; nothing to do", document_id)
        return

    if doc.status in (DocumentStatus.NEEDS_REVIEW, DocumentStatus.CONFIRMED):
        return                                        # duplicate or late job: the work is already done
    if doc.status is not DocumentStatus.PROCESSING:   # a retry arrives with the status already 'processing'
        doc.transition_to(DocumentStatus.PROCESSING)
        doc.error = None
        session.commit()
        doc = session.get(Document, document_id, with_for_update=True)

    # Safety rule: a real letter goes only to a provider that is cleared for real letters.
    if not doc.is_synthetic and not provider.config.allows_real_letters:
        _fail(session, doc, f"provider {provider.config.provider!r} is not cleared for real letters; "
                            "upload with synthetic=true or configure a cleared provider")
        return

    try:
        pages = [storage.read_page(p.storage_path) for p in doc.pages]
        extraction, meta = provider.extract(pages)
    except ProviderBusy as e:
        if final_attempt:
            _fail(session, doc, f"gave up after repeated temporary errors: {e}")
            return
        session.rollback()          # release the row lock; status stays 'processing' for the retry
        raise
    except (ProviderError, OSError, StorageLocked) as e:
        _fail(session, doc, f"{type(e).__name__}: {e}")
        return

    doc.extraction = extraction.model_dump(mode="json")
    doc.reviewed = None          # a fresh model answer makes any earlier human review stale
    doc.reviewed_at = None
    doc.doc_type = extraction.doc_type
    doc.provider = provider.config.provider
    doc.model = meta.model
    doc.prompt_version = _prompt_version()
    doc.input_tokens = meta.input_tokens
    doc.output_tokens = meta.output_tokens
    doc.error = None
    doc.transition_to(DocumentStatus.NEEDS_REVIEW)
    session.commit()


def _prompt_version() -> str:
    from mailroom.extraction.prompt import PROMPT_VERSION
    return PROMPT_VERSION
