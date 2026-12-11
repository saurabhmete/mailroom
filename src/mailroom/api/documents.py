import logging
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from mailroom.api.deadlines import DeadlineOut
from mailroom.auth_deps import active_user
from mailroom.clock import get_now, get_today
from mailroom.config import Settings, get_settings
from mailroom.cost_service import remove_costs, replace_costs
from mailroom.db import get_session
from mailroom.deadline_service import create_deadlines, remove_open_deadlines
from mailroom.deadlines import derive_deadlines
from mailroom.extraction.schema import Extraction
from mailroom.jobs import enqueue_process_document, enqueue_translate_summary
from mailroom.models import Deadline, Document, DocumentStatus, Notification, Page, User
from mailroom.ownership import get_owned_document, owned_documents
from mailroom.storage import InvalidImage, Storage, StorageLocked, sniff_image
from mailroom.translation import current_translations, source_summary

log = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"], dependencies=[Depends(active_user)])


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    page_number: int
    content_type: str
    byte_size: int
    sha256: str


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: DocumentStatus
    is_synthetic: bool
    created_at: datetime
    pages: list[PageOut]


class DocumentSummary(BaseModel):
    id: uuid.UUID
    status: DocumentStatus
    is_synthetic: bool
    doc_type: str | None
    sender: str | None            # copied out of the extraction for list views
    letter_date: str | None
    page_count: int
    error: str | None
    created_at: datetime
    updated_at: datetime


class PageInfo(BaseModel):
    page_number: int
    content_type: str
    byte_size: int
    url: str


class DocumentDetail(DocumentSummary):
    extraction: dict[str, Any] | None     # exactly what the model returned (validated); None until processed
    reviewed: dict[str, Any] | None       # the human-approved version; None until someone saves or confirms a review
    reviewed_at: datetime | None
    provider: str | None
    model: str | None
    prompt_version: str | None
    input_tokens: int | None
    output_tokens: int | None
    pages: list[PageInfo]
    deadlines: list[DeadlineOut]          # created when the document is confirmed; empty before
    summary_translations: dict[str, str] = {}   # language code -> the English summary translated (cached, decision 022)


class DroppedOut(BaseModel):
    date_text: str
    reason: str
    quote: str


class ConfirmResult(DocumentDetail):
    dropped_deadlines: list[DroppedOut]   # candidates that could not be turned into a date (e.g. 30 February)
    cost_notes: list[str] = []            # why some figure did not become a cost record (shown after confirming)


class DocumentList(BaseModel):
    items: list[DocumentSummary]
    total: int


def _extracted(doc: Document, key: str) -> str | None:
    """List views show the human-approved value when there is one, else what the model said."""
    node = (doc.reviewed or doc.extraction or {}).get(key) or {}
    return node.get("value")


def summarize(doc: Document) -> dict:
    return dict(
        id=doc.id, status=doc.status, is_synthetic=doc.is_synthetic, doc_type=doc.doc_type,
        sender=_extracted(doc, "sender"), letter_date=_extracted(doc, "letter_date"),
        page_count=len(doc.pages), error=doc.error, created_at=doc.created_at, updated_at=doc.updated_at)


def detail(doc: Document) -> DocumentDetail:
    return DocumentDetail(
        **summarize(doc), extraction=doc.extraction,
        reviewed=doc.reviewed, reviewed_at=doc.reviewed_at, provider=doc.provider, model=doc.model,
        prompt_version=doc.prompt_version, input_tokens=doc.input_tokens, output_tokens=doc.output_tokens,
        pages=[PageInfo(page_number=p.page_number, content_type=p.content_type, byte_size=p.byte_size,
                        url=f"/documents/{doc.id}/pages/{p.page_number}") for p in doc.pages],
        deadlines=[DeadlineOut.model_validate(x) for x in doc.deadlines],
        summary_translations=current_translations(doc))


def read_limited(upload: UploadFile, limit: int) -> bytes:
    """Read at most limit bytes. We read one byte more to detect 'too big' without loading a huge file."""
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"{upload.filename or 'file'} is larger than {limit // (1024 * 1024)} MB")
    return data


def find_duplicate(session: Session, user: User, hashes: list[str]) -> uuid.UUID | None:
    """The id of this user's newest letter whose pages (in order) have exactly these SHA-256 hashes, if any.
    Only the user's own letters are searched, so this can never reveal that someone else holds the same file.
    It catches the same files sent twice; a fresh photo of the same paper is a different file and is not caught."""
    candidates = session.scalars(
        select(Page.document_id).join(Document).where(Document.user_id == user.id, Page.page_number == 1,
                                                       Page.sha256 == hashes[0])
        .order_by(Document.created_at.desc())).all()
    for doc_id in candidates:
        stored = session.scalars(select(Page.sha256).where(Page.document_id == doc_id).order_by(Page.page_number)).all()
        if list(stored) == hashes:
            return doc_id
    return None


@router.post("", status_code=201, response_model=DocumentOut)
def upload_document(
    files: list[UploadFile],
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    synthetic: Annotated[bool, Form(description="Declare the letter as synthetic/test data (default: treated as real).")] = False,
    allow_duplicate: Annotated[bool, Form(description="Upload even if you already sent these exact pages.")] = False,
) -> Document:
    """One letter = one request. The files are its pages, in order (first file = page 1)."""
    if not 1 <= len(files) <= settings.max_pages:
        raise HTTPException(422, f"a letter must have between 1 and {settings.max_pages} pages")
    storage = Storage.from_settings(settings)
    doc_id = uuid.uuid4()          # generated here so file paths are known before the row exists
    try:
        pages = []
        for number, upload in enumerate(files, start=1):
            data = read_limited(upload, settings.max_upload_bytes)
            try:
                content_type, ext = sniff_image(data)
            except InvalidImage as e:
                raise HTTPException(415, f"page {number}: {e}") from e
            stored = storage.save_page(doc_id, number, ext, content_type, data)
            pages.append(Page(page_number=number, storage_path=stored.relative_path, content_type=stored.content_type,
                              byte_size=stored.byte_size, sha256=stored.sha256))
        if not allow_duplicate:
            existing = find_duplicate(session, user, [p.sha256 for p in pages])
            if existing is not None:
                raise HTTPException(409, {"code": "duplicate", "document_id": str(existing),
                                          "message": "You already uploaded these exact pages."})
        doc = Document(id=doc_id, user_id=user.id, status=DocumentStatus.UPLOADED, is_synthetic=synthetic, pages=pages)
        session.add(doc)
        enqueue_process_document(session, doc_id)   # same transaction: the job exists if and only if the document does
        session.commit()
    except BaseException:
        session.rollback()
        storage.remove_document(doc_id)    # no orphan files if anything failed: bad page 3 must not leave pages 1-2 behind
        raise
    return doc


@router.get("", response_model=DocumentList)
def list_documents(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    status: Annotated[list[DocumentStatus] | None, Query(description="Repeat to match several statuses")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentList:
    """Newest first. `status=needs_review` is the 'inbox' of letters waiting for a human."""
    query = owned_documents(user)
    if status:
        query = query.where(Document.status.in_(status))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(query.options(selectinload(Document.pages))
                           .order_by(Document.created_at.desc(), Document.id).limit(limit).offset(offset)).all()
    return DocumentList(items=[DocumentSummary(**summarize(r)) for r in rows], total=total)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
                 user: Annotated[User, Depends(active_user)]) -> DocumentDetail:
    return detail(get_owned_document(session, user, document_id))


def _page_file(session: Session, user: User, settings: Settings, document_id: uuid.UUID, page_number: int,
               size: str | None = None) -> tuple[Page, bytes]:
    """The stored image of one page of one of the caller's documents (full size, or a thumbnail), decrypted. The path
    comes from our database, never from the request, and is checked to stay inside the storage root."""
    doc = get_owned_document(session, user, document_id)
    page = next((p for p in doc.pages if p.page_number == page_number), None)
    if page is None:
        raise HTTPException(404, "page not found")
    storage = Storage.from_settings(settings)
    try:
        data = storage.thumbnail_bytes(page.storage_path, size) if size else storage.read_page(page.storage_path)
    except ValueError:
        log.error("page %s of document %s points outside the storage root", page_number, document_id)
        raise HTTPException(404, "page not found") from None
    except StorageLocked as e:
        log.error("cannot decrypt document %s page %s: %s", document_id, page_number, e)
        raise HTTPException(503, "stored pages cannot be decrypted: check the storage key") from None
    except (FileNotFoundError, OSError):
        log.error("page file missing or unreadable: document %s page %s", document_id, page_number)
        raise HTTPException(404, "page file missing") from None
    return page, data


_PRIVATE_IMAGE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}   # letters are private


@router.get("/{document_id}/pages/{page_number}")
def get_page(
    document_id: uuid.UUID, page_number: int,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    """The stored page image, as uploaded."""
    page, data = _page_file(session, user, settings, document_id, page_number)
    return Response(data, media_type=page.content_type, headers=_PRIVATE_IMAGE)


@router.get("/{document_id}/pages/{page_number}/thumbnail")
def get_thumbnail(
    document_id: uuid.UUID, page_number: int,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    size: Annotated[Literal["s", "m"], Query(description="s = 240 px, m = 720 px (longest side)")] = "s",
) -> Response:
    """A small JPEG of the page, for lists and previews, so they do not download full phone photos."""
    _, data = _page_file(session, user, settings, document_id, page_number, size)
    return Response(data, media_type="image/jpeg", headers=_PRIVATE_IMAGE)


@router.post("/{document_id}/retry", status_code=202, response_model=DocumentDetail)
def retry_document(document_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
                   user: Annotated[User, Depends(active_user)]) -> DocumentDetail:
    """Queue a failed document again, for example after fixing the provider key or configuration.
    Only `failed` documents can be retried; the worker performs the status change."""
    doc = get_owned_document(session, user, document_id, lock=True)
    if doc.status is not DocumentStatus.FAILED:
        raise HTTPException(409, f"only failed documents can be retried (this one is {doc.status.value})")
    enqueue_process_document(session, doc.id)
    session.commit()
    return detail(doc)


class TranslateIn(BaseModel):
    language: Literal["de", "hi", "mr"]


@router.post("/{document_id}/summary-translation", status_code=202, response_model=DocumentDetail)
def request_summary_translation(
    document_id: uuid.UUID, body: TranslateIn, session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)], settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentDetail:
    """Ask for the English summary in another language. The worker translates it (a text-only call that never sees the
    letter) and stores it; poll the document until `summary_translations` has the language. Already stored: nothing is
    queued. The same safety rule as extraction applies: a real letter's summary goes only to a provider cleared for it."""
    doc = get_owned_document(session, user, document_id, lock=True)
    if source_summary(doc) is None:
        raise HTTPException(409, "this letter has no summary yet")
    if not doc.is_synthetic and not settings.provider_allows_real_letters:
        raise HTTPException(409, "this server is not set up to send real letters to a provider, so it cannot translate")
    if body.language not in current_translations(doc):
        enqueue_translate_summary(session, doc.id, body.language)
        session.commit()
    return detail(doc)


def _require_status(doc: Document, *allowed: DocumentStatus, action: str) -> None:
    if doc.status not in allowed:
        raise HTTPException(409, f"cannot {action} a document that is {doc.status.value}")


@router.put("/{document_id}/review", response_model=DocumentDetail)
def save_review(document_id: uuid.UUID, body: Extraction, session: Annotated[Session, Depends(get_session)],
                user: Annotated[User, Depends(active_user)]) -> DocumentDetail:
    """Save the human-corrected version (the whole object, validated by the same schema as the model's answer).
    The model's original `extraction` is never touched."""
    doc = get_owned_document(session, user, document_id, lock=True)
    _require_status(doc, DocumentStatus.NEEDS_REVIEW, action="edit the review of")
    doc.reviewed = body.model_dump(mode="json")
    doc.reviewed_at = datetime.now(UTC)
    doc.doc_type = body.doc_type            # the type column follows the human's correction
    session.commit()
    return detail(doc)


class PreviewItem(BaseModel):
    kind: str
    due_date: date
    description: str
    quote: str
    page: int
    warnings: list[str]
    arm_reminders: bool          # False = confirming would NOT schedule reminders for this one (see `warnings` for why)


class DeadlinePreview(BaseModel):
    deadlines: list[PreviewItem]
    dropped: list[DroppedOut]


@router.post("/{document_id}/deadline-preview", response_model=DeadlinePreview)
def preview_deadlines(
    document_id: uuid.UUID,
    body: Extraction,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    today: Annotated[date, Depends(get_today)],
) -> DeadlinePreview:
    """What confirming would do with the deadlines in `body` (the form as it is right now), without saving anything, so
    a person sees the engine's warnings while they can still fix the data. The same pure function as confirm uses."""
    get_owned_document(session, user, document_id)          # only for your own letters
    result = derive_deadlines(body, today)
    return DeadlinePreview(
        deadlines=[PreviewItem(kind=x.kind, due_date=x.due_date, description=x.description, quote=x.quote, page=x.page,
                               warnings=list(x.warnings), arm_reminders=x.arm_reminders) for x in result.deadlines],
        dropped=[DroppedOut(**vars(x)) for x in result.dropped])


@router.post("/{document_id}/confirm", response_model=ConfirmResult)
def confirm_document(
    document_id: uuid.UUID,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(active_user)],
    today: Annotated[date, Depends(get_today)],
    now: Annotated[datetime, Depends(get_now)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConfirmResult:
    """'I checked it, it is right.' With no saved edits, the model's answer is approved as it is.
    The deadline engine runs on the reviewed data IN THE SAME TRANSACTION as the status change: either the
    document is confirmed and its deadlines exist, or nothing happened."""
    doc = get_owned_document(session, user, document_id, lock=True)
    _require_status(doc, DocumentStatus.NEEDS_REVIEW, action="confirm")
    if doc.reviewed is None:
        if doc.extraction is None:
            raise HTTPException(409, "nothing to confirm: the document has no extraction")
        doc.reviewed = doc.extraction
        doc.reviewed_at = datetime.now(UTC)
    try:
        dropped = create_deadlines(session, doc, today, now, settings)
        cost_notes = replace_costs(session, doc)
    except ValidationError as e:
        session.rollback()
        raise HTTPException(409, "the reviewed data no longer matches the schema; save a valid review first") from e
    doc.transition_to(DocumentStatus.CONFIRMED)
    session.commit()
    return ConfirmResult(**detail(doc).model_dump(), dropped_deadlines=[DroppedOut(**vars(x)) for x in dropped],
                         cost_notes=cost_notes)


@router.post("/{document_id}/reopen", response_model=DocumentDetail)
def reopen_document(document_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
                    user: Annotated[User, Depends(active_user)]) -> DocumentDetail:
    """Take a confirmed document back to review to fix a mistake. The saved review is kept and editable.
    Open deadlines (and with them their reminders) are removed; done and dismissed ones are kept."""
    doc = get_owned_document(session, user, document_id, lock=True)
    _require_status(doc, DocumentStatus.CONFIRMED, action="reopen")
    remove_open_deadlines(session, doc)
    remove_costs(session, doc)
    doc.transition_to(DocumentStatus.NEEDS_REVIEW)
    session.commit()
    return detail(doc)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, session: Annotated[Session, Depends(get_session)],
                    user: Annotated[User, Depends(active_user)], settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """Remove a letter completely: rows, deadlines, reminders, the notifications about its deadlines, and the image files.
    No undo. The database goes first; if the file removal were to fail, a stray folder is better than a lost record."""
    doc = get_owned_document(session, user, document_id, lock=True)
    deadline_ids = select(Deadline.id).where(Deadline.document_id == doc.id)
    session.execute(delete(Notification).where(Notification.deadline_id.in_(deadline_ids)))   # their text would otherwise stay
    session.delete(doc)                                  # pages, deadlines and reminders follow by cascade
    session.commit()
    Storage.from_settings(settings).remove_document(document_id)
