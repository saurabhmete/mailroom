import os
import sys
from pathlib import Path

# Tests must not depend on a developer's .env (it holds the DB password, which they do need, but also deployment
# choices such as secure cookies or a trusted proxy). Environment variables beat .env, so pin the deployment-specific
# settings to their defaults before anything reads Settings.
for _name, _default in {"MAILROOM_COOKIE_SECURE": "false", "MAILROOM_TRUSTED_PROXY_HOPS": "0", "MAILROOM_ALLOWED_ORIGINS": "[]",
                        "MAILROOM_STORAGE_ROOT": "data/storage", "MAILROOM_ENVIRONMENT": "test"}.items():
    os.environ[_name] = _default

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "spike"))


# ---- database fixtures: a throwaway `mailroom_test` database built by the real migrations ----
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from mailroom.config import Settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def test_db_url():
    s = Settings()
    admin = create_engine(s.model_copy(update={"db_name": "postgres"}).database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS mailroom_test WITH (FORCE)"))
            c.execute(text("CREATE DATABASE mailroom_test"))
    except Exception as e:      # no Postgres running: skip DB tests instead of failing the whole suite
        pytest.skip(f"Postgres not reachable: {type(e).__name__}")
    finally:
        admin.dispose()
    url = s.model_copy(update={"db_name": "mailroom_test"}).database_url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")        # tests exercise the migrations, not a shortcut like create_all()
    return url


@pytest.fixture
def session(test_db_url):
    """A session whose changes are rolled back after each test, so tests don't see each other's data."""
    engine = create_engine(test_db_url)
    try:
        with engine.connect() as conn:
            trans = conn.begin()
            with Session(conn, join_transaction_mode="create_savepoint") as s:
                yield s
            trans.rollback()
    finally:
        engine.dispose()      # without this every test leaves its connection pool open until Postgres runs out of clients
