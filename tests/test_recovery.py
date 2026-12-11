"""Recovery of letters whose processing job was lost."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from mailroom.models import DocumentStatus
from mailroom.recovery import recover_stalled_documents, stalled_count
from tests.test_pipeline import make_doc, storage  # noqa: F401  (storage is a fixture)

AFTER = timedelta(minutes=20)


def age(session, doc, minutes):
    session.execute(text("update documents set updated_at = now() - make_interval(mins => :m) where id = :i"),
                    {"m": minutes, "i": doc.id})
    session.commit()
    session.refresh(doc)


def add_job(session, doc, status):
    session.execute(text("insert into procrastinate_jobs (queue_name, task_name, priority, lock, args, status) "
                         "values ('default', 'process_document', 0, :l, cast(:a as jsonb), :s)"),
                    {"l": f"l-{doc.id}-{status}-{id(object())}", "a": f'{{"document_id": "{doc.id}"}}', "s": status})
    session.commit()


def job_count(session, doc, status=None):
    q = "select count(*) from procrastinate_jobs where args->>'document_id' = :i"
    if status:
        q += " and status = :s"
    return session.execute(text(q), {"i": str(doc.id), "s": status}).scalar()


def run(session):
    return recover_stalled_documents(session, datetime.now(UTC), stalled_after=AFTER, max_runs=3)


@pytest.mark.parametrize("status", [DocumentStatus.UPLOADED, DocumentStatus.PROCESSING])
def test_stalled_letter_without_a_job_is_queued_again(session, storage, status):  # noqa: F811
    doc = make_doc(session, storage, status=status)
    age(session, doc, 30)
    assert run(session) == (1, 0)
    assert job_count(session, doc, "todo") == 1
    assert doc.status is status


def test_requeue_touches_the_letter_so_the_next_tick_leaves_it_alone(session, storage):  # noqa: F811
    doc = make_doc(session, storage, status=DocumentStatus.PROCESSING)
    age(session, doc, 30)
    run(session)
    assert run(session) == (0, 0)
    assert job_count(session, doc) == 1


def test_recent_letters_are_left_alone(session, storage):  # noqa: F811
    doc = make_doc(session, storage, status=DocumentStatus.PROCESSING)
    age(session, doc, 5)
    assert run(session) == (0, 0)
    assert job_count(session, doc) == 0


def test_a_job_still_waiting_in_the_queue_is_not_duplicated(session, storage):  # noqa: F811
    doc = make_doc(session, storage, status=DocumentStatus.UPLOADED)
    add_job(session, doc, "todo")
    age(session, doc, 60)
    assert run(session) == (0, 0)
    assert job_count(session, doc) == 1


def test_a_dead_job_stuck_in_doing_counts_as_lost(session, storage):  # noqa: F811
    doc = make_doc(session, storage, status=DocumentStatus.PROCESSING)
    add_job(session, doc, "doing")          # the worker died while holding it
    age(session, doc, 60)
    assert run(session) == (1, 0)


@pytest.mark.parametrize("status", [DocumentStatus.UPLOADED, DocumentStatus.PROCESSING])
def test_after_too_many_lost_jobs_the_letter_fails_visibly(session, storage, status):  # noqa: F811
    doc = make_doc(session, storage, status=status)
    for i in range(3):
        add_job(session, doc, "failed" if i else "doing")
    age(session, doc, 60)
    assert run(session) == (0, 1)
    assert doc.status is DocumentStatus.FAILED
    assert "Retry" in doc.error
    assert job_count(session, doc, "todo") == 0


def test_finished_letters_are_never_touched(session, storage):  # noqa: F811
    docs = [make_doc(session, storage, status=s) for s in
            (DocumentStatus.NEEDS_REVIEW, DocumentStatus.CONFIRMED, DocumentStatus.FAILED)]
    for d in docs:
        age(session, d, 600)
    assert run(session) == (0, 0)


def test_stalled_count_matches(session, storage):  # noqa: F811
    doc = make_doc(session, storage, status=DocumentStatus.PROCESSING)
    assert stalled_count(session, datetime.now(UTC), AFTER) == 0
    age(session, doc, 30)
    assert stalled_count(session, datetime.now(UTC), AFTER) == 1
