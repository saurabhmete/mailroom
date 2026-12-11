"""Background tasks. Plain async functions; the decorator registers them by name with the queue.
Arguments must be JSON-serialisable (they are stored in the jobs table), so tasks receive ids, not objects."""
import asyncio
import logging
import uuid

from procrastinate import RetryStrategy

from mailroom.queue import app

log = logging.getLogger(__name__)


@app.task(name="ping", retry=RetryStrategy(max_attempts=3, wait=2))
async def ping(message: str) -> str:
    """Dummy job that proves the whole chain: defer -> Postgres row -> worker -> result."""
    log.info("ping received: %s", message)
    return f"pong: {message}"


MAX_ATTEMPTS = 5


@app.task(name="process_document", pass_context=True, retry=RetryStrategy(max_attempts=MAX_ATTEMPTS, wait=30))
async def process_document(context, document_id: str) -> None:
    """Extract one uploaded letter. The work is blocking (database, file reads, an HTTP call to the LLM), so it
    runs in a thread and the worker's event loop stays free. Temporary provider problems raise ProviderBusy,
    which makes Procrastinate retry after 30 s; on the last attempt the document is marked failed instead."""
    final = context.job.attempts + 1 >= MAX_ATTEMPTS      # job.attempts counts the attempts made before this one
    await asyncio.to_thread(_run, uuid.UUID(document_id), final)


def _run(document_id: uuid.UUID, final_attempt: bool) -> None:
    from sqlalchemy.orm import sessionmaker

    from mailroom import pipeline
    from mailroom.config import get_settings
    from mailroom.db import get_engine
    from mailroom.extraction.factory import build_provider
    from mailroom.storage import Storage

    settings = get_settings()
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        pipeline.process_document(session, Storage.from_settings(settings), build_provider(settings),
                                  document_id, final_attempt=final_attempt)


@app.task(name="translate_summary", pass_context=True, retry=RetryStrategy(max_attempts=3, wait=30))
async def translate_summary(context, document_id: str, language: str) -> None:
    """Translate one letter's English summary (decision 022). Temporary provider problems are retried; a permanent
    one is logged and the job ends (the screen then offers the button again)."""
    await asyncio.to_thread(_translate, uuid.UUID(document_id), language)


def _translate(document_id: uuid.UUID, language: str) -> None:
    from sqlalchemy.orm import sessionmaker

    from mailroom.config import get_settings
    from mailroom.db import get_engine
    from mailroom.extraction.factory import build_provider
    from mailroom.extraction.provider import ProviderError
    from mailroom.translation import translate_summary as run

    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        try:
            run(session, build_provider(get_settings()), document_id, language)
        except ProviderError as e:
            session.rollback()
            log.warning("translation of document %s to %s failed: %s", document_id, language, e)


@app.periodic(cron="*/5 * * * *")
@app.task(name="send_due_reminders", queueing_lock="send_due_reminders")
async def send_due_reminders(timestamp: int) -> None:
    """Every 5 minutes: deliver the reminders that are due (as in-app notifications). `queueing_lock` allows
    only one waiting run at a time, so a slow tick cannot pile up a queue of identical jobs."""
    await asyncio.to_thread(_deliver)


def _deliver() -> None:
    from datetime import UTC, datetime

    from sqlalchemy.orm import sessionmaker

    from mailroom.config import get_settings
    from mailroom.db import get_engine
    from mailroom.reminder_service import deliver_due_reminders

    settings = get_settings()
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        sent = deliver_due_reminders(session, datetime.now(UTC), settings)
    if sent:
        log.info("delivered %s reminder(s)", sent)


@app.periodic(cron="*/5 * * * *")
@app.task(name="recover_stalled_documents", queueing_lock="recover_stalled_documents")
async def recover_stalled(timestamp: int) -> None:
    """Every 5 minutes: queue again (or fail visibly) letters whose processing job was lost."""
    await asyncio.to_thread(_recover)


def _recover() -> None:
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import sessionmaker

    from mailroom.config import get_settings
    from mailroom.db import get_engine
    from mailroom.recovery import recover_stalled_documents

    settings = get_settings()
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        recover_stalled_documents(session, datetime.now(UTC),
                                  stalled_after=timedelta(minutes=settings.stalled_after_minutes),
                                  max_runs=settings.max_process_runs)
