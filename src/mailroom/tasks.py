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
        pipeline.process_document(session, Storage(settings.storage_root), build_provider(settings),
                                  document_id, final_attempt=final_attempt)
