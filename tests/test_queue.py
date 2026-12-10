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
    with create_engine(test_db_url).connect() as c:
        row = c.execute(text("select status, attempts from procrastinate_jobs where task_name='ping'")).one()
    assert row.status == "succeeded"
    assert row.attempts == 1


def test_ping_function_returns_pong():
    assert asyncio.run(ping("x")) == "pong: x"
