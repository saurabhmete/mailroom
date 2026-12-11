from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom import security
from mailroom.auth_service import AccountError, create_user, normalize_username
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import UserSession

PASSWORD = "correct horse battery"
T0 = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


class Clock:
    """A clock the test can move."""
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make_client(session, clock):
    def make(**settings_kw):
        app = create_app()
        app.dependency_overrides[get_session] = lambda: session
        app.dependency_overrides[get_now] = clock
        app.dependency_overrides[get_settings] = lambda: Settings(**settings_kw)
        return TestClient(app)
    return make


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def alice(session):
    user = create_user(session, "alice", PASSWORD, display_name="Alice A.")
    session.commit()
    return user


def login(client, username="alice", password=PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


# ---- account creation rules ----
@pytest.mark.parametrize("name", ["ab", "a" * 33, "has space", "ümlaut", "-leading", ""])
def test_bad_usernames_are_rejected(name):
    with pytest.raises(AccountError):
        normalize_username(name)


def test_usernames_are_normalised_and_unique_ignoring_case(session, alice):
    assert normalize_username("  Alice.Smith ") == "alice.smith"
    with pytest.raises(AccountError, match="taken"):
        create_user(session, "ALICE", PASSWORD)


def test_weak_password_is_refused_at_creation(session):
    with pytest.raises(AccountError, match="at least 12"):
        create_user(session, "bob", "short")


# ---- login ----
def test_login_sets_a_hardened_cookie_and_returns_the_user(client, alice):
    r = login(client)
    assert r.status_code == 200
    assert r.json() == {"id": str(alice.id), "username": "alice", "display_name": "Alice A.", "role": "user",
                        "language": "en", "must_change_password": False}
    cookie = r.headers["set-cookie"].lower()
    assert "mailroom_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie
    assert "max-age=2592000" in cookie                           # 30 days


def test_cookie_is_secure_when_configured(make_client, alice):
    assert "secure" in login(make_client(cookie_secure=True)).headers["set-cookie"].lower()


def test_login_ignores_case_and_surrounding_spaces_in_the_username(client, alice):
    assert login(client, "  ALICE ").status_code == 200


def test_every_kind_of_failure_looks_the_same(client, session, alice):
    inactive = create_user(session, "carol", PASSWORD)
    inactive.is_active = False
    session.commit()
    answers = {(r.status_code, r.text) for r in (login(client, "alice", "wrong password!!"),
                                                 login(client, "nobody", PASSWORD),
                                                 login(client, "carol", PASSWORD))}
    assert len(answers) == 1 and answers.pop()[0] == 401


def test_the_cookie_value_is_not_what_the_database_stores(client, session, alice):
    login(client)
    token = client.cookies.get("mailroom_session")
    stored = session.scalars(__import__("sqlalchemy").select(UserSession.id)).all()
    assert token not in stored and security.token_id(token) in stored


def test_login_updates_last_login_and_writes_audit_rows_without_secrets(client, session, alice):
    login(client, "alice", "wrong password!!")
    login(client)
    session.refresh(alice)
    assert alice.last_login_at == T0
    rows = session.execute(text("select action, target, detail from audit_log order by at")).all()
    assert [r.action for r in rows] == ["login_failed", "login_ok"]
    assert "wrong password" not in " ".join(str(c) for r in rows for c in r) and PASSWORD not in str(rows)


def test_an_old_hash_is_upgraded_on_login(client, session, alice):
    from argon2 import PasswordHasher
    alice.password_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    session.commit()
    assert login(client).status_code == 200
    session.refresh(alice)
    assert not security.needs_rehash(alice.password_hash) and security.verify_password(alice.password_hash, PASSWORD)


# ---- sessions ----
def test_me_needs_a_login(client, alice):
    assert client.get("/auth/me").status_code == 401
    login(client)
    assert client.get("/auth/me").json()["username"] == "alice"


def test_logout_ends_the_session_server_side(client, alice):
    login(client)
    token = client.cookies.get("mailroom_session")
    assert client.post("/auth/logout").status_code == 204
    client.cookies.set("mailroom_session", token)              # a stolen copy of the cookie is useless now
    assert client.get("/auth/me").status_code == 401


def test_an_expired_session_is_refused(client, clock, alice):
    login(client)
    clock.now = T0 + timedelta(days=30, seconds=1)
    assert client.get("/auth/me").status_code == 401


def test_using_the_app_extends_the_session(client, clock, session, alice):
    login(client)
    clock.now = T0 + timedelta(days=20)
    assert client.get("/auth/me").status_code == 200           # renewed to day 50
    clock.now = T0 + timedelta(days=45)
    assert client.get("/auth/me").status_code == 200


def test_renewal_is_not_written_on_every_request(client, clock, session, alice):
    login(client)
    clock.now = T0 + timedelta(minutes=1)
    client.get("/auth/me")
    row = session.query(UserSession).one()
    assert row.last_seen_at == T0


def test_deactivating_a_user_locks_them_out_immediately(client, session, alice):
    login(client)
    alice.is_active = False
    session.commit()
    assert client.get("/auth/me").status_code == 401


def test_garbage_cookie_is_just_not_logged_in(client):
    client.cookies.set("mailroom_session", "definitely-not-a-token")
    assert client.get("/auth/me").status_code == 401


# ---- temporary passwords ----
@pytest.fixture
def temp_user(session):
    user = create_user(session, "dave", "temporary-password-1", must_change_password=True)
    session.commit()
    return user


def test_temporary_password_blocks_everything_but_changing_it(client, temp_user):
    assert login(client, "dave", "temporary-password-1").json()["must_change_password"] is True
    assert client.get("/auth/me").status_code == 200
    r = client.get("/documents")
    assert r.status_code == 403 and r.json()["detail"] == "password_change_required"


def test_changing_the_password_unblocks_and_ends_other_logins(make_client, session, temp_user):
    here, elsewhere = make_client(), make_client()
    login(here, "dave", "temporary-password-1")
    login(elsewhere, "dave", "temporary-password-1")
    r = here.post("/auth/change-password", json={"current_password": "temporary-password-1", "new_password": "a much better passphrase"})
    assert r.status_code == 200 and r.json()["must_change_password"] is False
    assert here.get("/documents").status_code == 200                       # this browser got a fresh login
    assert elsewhere.get("/auth/me").status_code == 401                    # every other login was ended
    assert login(make_client(), "dave", "temporary-password-1").status_code == 401
    assert login(make_client(), "dave", "a much better passphrase").status_code == 200


@pytest.mark.parametrize("current,new,status", [
    ("wrong current pw!", "a much better passphrase", 400),
    ("temporary-password-1", "short", 422),
    ("temporary-password-1", "temporary-password-1", 422),
])
def test_change_password_rules(client, temp_user, current, new, status):
    login(client, "dave", "temporary-password-1")
    assert client.post("/auth/change-password", json={"current_password": current, "new_password": new}).status_code == status


# ---- every protected endpoint refuses anonymous callers ----
PROTECTED = [
    ("get", "/documents"), ("post", "/documents"), ("get", "/documents/00000000-0000-0000-0000-000000000001"),
    ("get", "/documents/00000000-0000-0000-0000-000000000001/pages/1"),
    ("put", "/documents/00000000-0000-0000-0000-000000000001/review"),
    ("post", "/documents/00000000-0000-0000-0000-000000000001/confirm"),
    ("post", "/documents/00000000-0000-0000-0000-000000000001/reopen"),
    ("post", "/documents/00000000-0000-0000-0000-000000000001/retry"),
    ("get", "/deadlines"), ("get", "/deadlines/00000000-0000-0000-0000-000000000001"),
    ("post", "/deadlines/00000000-0000-0000-0000-000000000001/done"),
    ("post", "/deadlines/00000000-0000-0000-0000-000000000001/arm-reminders"),
    ("get", "/reminders"), ("get", "/notifications"), ("post", "/notifications/read-all"),
    ("post", "/notifications/00000000-0000-0000-0000-000000000001/read"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_anonymous_callers_get_401(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_every_endpoint_is_either_listed_as_open_or_refuses_anonymous_callers(client):
    """Walks the real OpenAPI schema, so a new endpoint is covered automatically. It fails until the endpoint is
    protected, or consciously added to OPEN below."""
    import re
    open_endpoints = {("get", "/health"), ("get", "/ready"), ("post", "/auth/login"), ("post", "/auth/logout")}
    checked = 0
    for path, operations in client.app.openapi()["paths"].items():
        for method in operations:
            if (method, path) in open_endpoints:
                continue
            url = re.sub(r"\{page_number\}", "1", path)
            url = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000001", url)
            r = getattr(client, method)(url)
            assert r.status_code == 401, f"{method.upper()} {path} answered {r.status_code} to an anonymous caller"
            checked += 1
    assert checked >= 20          # guards against this test silently checking nothing, as an earlier version did


def test_health_endpoints_stay_open(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


# ---- own profile and signing out everywhere ----
def test_a_member_can_change_their_display_name(client, alice):
    login(client)
    r = client.patch("/auth/me", json={"display_name": "  Alice the Great  "})
    assert r.status_code == 200 and r.json()["display_name"] == "Alice the Great"
    assert r.json()["username"] == "alice" and r.json()["role"] == "user"          # nothing else changes


@pytest.mark.parametrize("body,status", [({"display_name": ""}, 422), ({"display_name": "   "}, 422), ({"display_name": "x" * 101}, 422), ({}, 422)])
def test_display_name_rules(client, alice, body, status):
    login(client)
    assert client.patch("/auth/me", json=body).status_code == status


def test_a_user_cannot_change_role_or_username_through_their_profile(client, alice):
    login(client)
    r = client.patch("/auth/me", json={"display_name": "Alice", "role": "admin", "username": "root", "is_active": False})
    assert r.status_code == 200
    me = client.get("/auth/me").json()
    assert me["role"] == "user" and me["username"] == "alice"


def test_profile_needs_a_login_and_a_finished_password_change(client, alice, temp_user):
    assert client.patch("/auth/me", json={"display_name": "x"}).status_code == 401
    login(client, "dave", "temporary-password-1")
    assert client.patch("/auth/me", json={"display_name": "x"}).status_code == 403


def test_logout_everywhere_ends_every_login_of_the_account(make_client, session, alice):
    phone, laptop, other = make_client(), make_client(), make_client()
    login(phone)
    login(laptop)
    bob = create_user(session, "bob", "bob has a long password")
    session.commit()
    login(other, "bob", "bob has a long password")
    assert phone.post("/auth/logout-all").status_code == 204
    assert phone.get("/auth/me").status_code == 401 and laptop.get("/auth/me").status_code == 401
    assert other.get("/auth/me").status_code == 200 and bob is not None             # other people are unaffected
    assert session.execute(text("select action from audit_log where action = 'logout_all'")).all()
