"""Background tasks. Plain async functions; the decorator registers them by name with the queue.
Arguments must be JSON-serialisable (they are stored in the jobs table), so tasks receive ids, not objects."""
import logging

from procrastinate import RetryStrategy

from mailroom.queue import app

log = logging.getLogger(__name__)


@app.task(name="ping", retry=RetryStrategy(max_attempts=3, wait=2))
async def ping(message: str) -> str:
    """Dummy job that proves the whole chain: defer -> Postgres row -> worker -> result."""
    log.info("ping received: %s", message)
    return f"pong: {message}"


@app.task(name="process_document", retry=RetryStrategy(max_attempts=5, wait=30))
async def process_document(document_id: str) -> None:
    """Extract the data of one uploaded letter. Step 2b: only the stub, so the queue wiring can be tested first;
    the real work (load pages, call the provider, store the result) comes in 2c."""
    log.info("process_document %s: not implemented yet", document_id)
