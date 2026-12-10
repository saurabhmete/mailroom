import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.jobs import enqueue_process_document
from mailroom.models import Document, DocumentStatus, Page
from mailroom.storage import InvalidImage, Storage, sniff_image

router = APIRouter(prefix="/documents", tags=["documents"])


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


def read_limited(upload: UploadFile, limit: int) -> bytes:
    """Read at most limit bytes. We read one byte more to detect 'too big' without loading a huge file."""
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"{upload.filename or 'file'} is larger than {limit // (1024 * 1024)} MB")
    return data


@router.post("", status_code=201, response_model=DocumentOut)
def upload_document(
    files: list[UploadFile],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    synthetic: Annotated[bool, Form(description="Declare the letter as synthetic/test data (default: treated as real).")] = False,
) -> Document:
    """One letter = one request. The files are its pages, in order (first file = page 1)."""
    if not 1 <= len(files) <= settings.max_pages:
        raise HTTPException(422, f"a letter must have between 1 and {settings.max_pages} pages")
    storage = Storage(settings.storage_root)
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
        doc = Document(id=doc_id, status=DocumentStatus.UPLOADED, is_synthetic=synthetic, pages=pages)
        session.add(doc)
        enqueue_process_document(session, doc_id)   # same transaction: the job exists if and only if the document does
        session.commit()
    except BaseException:
        session.rollback()
        storage.remove_document(doc_id)    # no orphan files if anything failed: bad page 3 must not leave pages 1-2 behind
        raise
    return doc
