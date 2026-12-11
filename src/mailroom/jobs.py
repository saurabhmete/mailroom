"""Putting jobs on the queue from request handlers (transactional enqueue, decision 008)."""
import uuid

from sqlalchemy.orm import Session

from mailroom.tasks import process_document, translate_summary


def enqueue_process_document(session: Session, document_id: uuid.UUID) -> None:
    """Insert the job on the SAME database connection (and therefore the same transaction) as the session.

    `session.connection().connection.driver_connection` is the raw psycopg connection SQLAlchemy is using.
    Procrastinate runs its INSERT through it instead of opening its own connection, so the job row becomes
    visible to workers only when the session commits, and disappears if the session rolls back."""
    raw = session.connection().connection.driver_connection
    process_document.configure(connection=raw).defer(document_id=str(document_id))


def enqueue_translate_summary(session: Session, document_id: uuid.UUID, language: str) -> None:
    """Same transactional enqueue as above. Repeated clicks may queue it twice; the second run finds the stored
    translation and does nothing."""
    raw = session.connection().connection.driver_connection
    translate_summary.configure(connection=raw).defer(document_id=str(document_id), language=language)
