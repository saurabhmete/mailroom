"""Queue tests. The integration test uses the real Postgres schema (built by migration 0002) and a real worker."""
import asyncio

import procrastinate
from sqlalchemy import create_engine, text

from mailroom.queue import app
from mailroom.tasks import ping


def test_ping_is_registered_with_retries():
    assert "ping" in app.tasks
    assert app.tasks["ping"].retry_strategy.max_attempts == 3


def test_job_is_deferred_and_run_by_a_worker(test_db_url):
    dsn = test_db_url.replace("postgresql+psycopg://", "postgresql://")

    async def scenario():
        with app.replace_connector(procrastinate.PsycopgConnector(conninfo=dsn)) as test_app:
            async with test_app.open_async():
                await ping.defer_async(message="hi")
                await test_app.run_worker_async(wait=False)     # run what is queued, then stop

    asyncio.run(scenario())
    engine = create_engine(test_db_url)
    with engine.connect() as c:
        row = c.execute(text("select status, attempts from procrastinate_jobs where task_name='ping'")).one()
    engine.dispose()
    assert row.status == "succeeded"
    assert row.attempts == 1


def test_ping_function_returns_pong():
    assert asyncio.run(ping("x")) == "pong: x"


def test_contrast_job_on_a_separate_connection_survives_a_rollback(test_db_url):
    """Why transactional enqueue matters. If the job is inserted over its own connection, it is committed at once.
    Rolling back the 'document' transaction afterwards does not take it back: a job for a document that
    does not exist. (test_upload.py shows the same flow with the shared connection: nothing is left.)"""
    dsn = test_db_url.replace("postgresql+psycopg://", "postgresql://")
    engine = create_engine(test_db_url)

    async def enqueue_separately():
        with app.replace_connector(procrastinate.PsycopgConnector(conninfo=dsn)) as test_app:
            async with test_app.open_async():
                return await ping.defer_async(message="orphan")

    with engine.connect() as conn:
        tx = conn.begin()
        conn.execute(text("insert into documents default values"))      # the 'upload' ...
        job_id = asyncio.run(enqueue_separately())                      # ... and a job on another connection
        tx.rollback()                                                   # the upload fails
    try:
        with engine.connect() as conn:
            assert conn.execute(text("select count(*) from documents")).scalar() == 0
            assert conn.execute(text("select count(*) from procrastinate_jobs where id = :i"), {"i": job_id}).scalar() == 1
    finally:
        with engine.begin() as conn:
            conn.execute(text("delete from procrastinate_jobs where id = :i"), {"i": job_id})
        engine.dispose()


def test_periodic_maintenance_tasks_are_registered():
    assert {"send_due_reminders", "recover_stalled_documents"} <= set(app.tasks)
