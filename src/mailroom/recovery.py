"""Finding letters whose processing job got lost, and either queueing them again or failing them visibly.

Why this exists: the queue retries a job that RAISES, but nobody notices a job that simply disappears (the worker was
killed mid-call, the container restarted, the job row was lost). The letter then sits in 'uploaded'/'processing'
forever and looks exactly like "still working". This is the silent failure the design notes warn about."""
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from mailroom.jobs import enqueue_process_document
from mailroom.models import Document, DocumentStatus

log = logging.getLogger(__name__)

_JOBS = text("""select count(*) filter (where status = 'todo') as waiting, count(*) as total
                from procrastinate_jobs where task_name = 'process_document' and args->>'document_id' = :id""")


def recover_stalled_documents(session: Session, now: datetime, *, stalled_after: timedelta,
                              max_runs: int) -> tuple[int, int]:
    """Returns (requeued, failed).

    A document is stalled when it is 'uploaded'/'processing' and has not changed for `stalled_after`.
    - A job still waiting in the queue ('todo') means the system is simply behind or retrying later: leave it.
    - Otherwise the job is gone or died. Queue it again, and touch `updated_at` so it is not requeued every tick.
    - After `max_runs` jobs for the same letter, stop: something about it kills the worker. Mark it failed with a
      clear reason, so a human sees it and decides (the Retry button)."""
    stale = session.scalars(
        select(Document).where(Document.status.in_([DocumentStatus.UPLOADED, DocumentStatus.PROCESSING]),
                               Document.updated_at < now - stalled_after)
        .with_for_update(skip_locked=True)).all()
    requeued = failed = 0
    for doc in stale:
        waiting, total = session.execute(_JOBS, {"id": str(doc.id)}).one()
        if waiting:
            continue
        if total >= max_runs:
            if doc.status is DocumentStatus.UPLOADED:
                doc.transition_to(DocumentStatus.PROCESSING)
            doc.error = f"processing stopped responding {total} times; use Retry once the cause is fixed"
            doc.transition_to(DocumentStatus.FAILED)
            failed += 1
            log.warning("document %s marked failed after %s lost jobs", doc.id, total)
        else:
            enqueue_process_document(session, doc.id)
            doc.updated_at = func.now()
            requeued += 1
            log.warning("document %s was stalled in %s; queued again", doc.id, doc.status.value)
    session.commit()
    return requeued, failed


def stalled_count(session: Session, now: datetime, stalled_after: timedelta) -> int:
    """For the admin status: letters that look stuck (same test as above, without acting)."""
    return session.scalar(select(func.count()).select_from(Document).where(
        Document.status.in_([DocumentStatus.UPLOADED, DocumentStatus.PROCESSING]),
        Document.updated_at < now - stalled_after)) or 0
