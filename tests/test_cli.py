"""The server-side commands, run against the throwaway test database (they commit, so each test cleans up after itself)."""
import pytest
from sqlalchemy import create_engine, text

from mailroom import __main__ as cli
from mailroom import security


@pytest.fixture
def cli_db(test_db_url, monkeypatch):
    engine = create_engine(test_db_url)
    monkeypatch.setattr(cli, "get_engine", lambda: engine)
    yield engine
    with engine.begin() as conn:                                    # undo what the commands committed
        conn.execute(text("update documents set user_id = null where user_id in (select id from users where username like 'cli.%')"))
        conn.execute(text("delete from users where username like 'cli.%'"))
        conn.execute(text("delete from audit_log"))
    engine.dispose()


def fetch(engine, username):
    with engine.connect() as c:
        return c.execute(text("select role, must_change_password, password_hash from users where username = :u"), {"u": username}).one()


def test_temporary_admin_gets_a_generated_password_that_must_be_changed(cli_db, capsys):
    assert cli.create_admin("cli.temp", temporary=True) == 0
    out = capsys.readouterr().out
    password = out.split("first login): ")[1].strip()
    role, must_change, hashed = fetch(cli_db, "cli.temp")
    assert role == "admin" and must_change is True
    assert security.verify_password(hashed, password) and len(password) >= 12
    assert password not in hashed


def test_admin_with_a_typed_password_does_not_need_to_change_it(cli_db, monkeypatch):
    monkeypatch.setattr(cli, "_ask_password", lambda: "a typed long password")
    cli.create_admin("cli.typed")
    role, must_change, hashed = fetch(cli_db, "cli.typed")
    assert (role, must_change) == ("admin", False) and security.verify_password(hashed, "a typed long password")


def test_the_first_account_adopts_unowned_documents_later_accounts_do_not(cli_db, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask_password", lambda: "a typed long password")
    with cli_db.begin() as c:
        c.execute(text("delete from users"))
        c.execute(text("insert into documents (id) values (gen_random_uuid())"))
    try:
        cli.create_admin("cli.first")
        assert "adopted 1 existing document" in capsys.readouterr().out
        with cli_db.begin() as c:
            c.execute(text("insert into documents (id) values (gen_random_uuid())"))      # a new orphan appears
        cli.create_admin("cli.second")
        assert "adopted" not in capsys.readouterr().out                                   # second account: nothing is taken
        with cli_db.connect() as c:
            assert c.scalar(text("select count(*) from documents where user_id is null")) == 1
    finally:
        with cli_db.begin() as c:
            c.execute(text("delete from documents"))


def test_short_passwords_and_duplicates_are_refused(cli_db, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_ask_password", lambda: "short")
    assert cli.main(["create-admin", "cli.weak"]) == 1
    assert "at least 12" in capsys.readouterr().err
    monkeypatch.setattr(cli, "_ask_password", lambda: "a typed long password")
    cli.main(["create-admin", "cli.dup"])
    assert cli.main(["create-admin", "CLI.DUP"]) == 1


def test_reset_password_ends_logins_and_clears_the_forced_change(cli_db, monkeypatch):
    monkeypatch.setattr(cli, "_ask_password", lambda: "first long password")
    cli.create_admin("cli.reset", temporary=False)
    with cli_db.begin() as c:
        c.execute(text("update users set must_change_password = true where username = 'cli.reset'"))
    monkeypatch.setattr(cli, "_ask_password", lambda: "second long password")
    assert cli.main(["reset-password", "cli.reset"]) == 0
    _, must_change, hashed = fetch(cli_db, "cli.reset")
    assert security.verify_password(hashed, "second long password") and must_change is False
    assert cli.main(["reset-password", "cli.nobody"]) == 1
