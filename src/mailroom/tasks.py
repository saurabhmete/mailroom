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
