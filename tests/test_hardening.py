"""Login throttling, the Origin check and security headers."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.auth_service import create_user
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from tests.helpers import as_user

PASSWORD = "correct horse battery"
T0 = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


class Clock:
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
        settings = Settings(**settings_kw)
        app = create_app(settings)
        app.dependency_overrides[get_session] = lambda: session
        app.dependency_overrides[get_now] = clock
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)
    return make


@pytest.fixture
def alice(session):
    user = create_user(session, "alice", PASSWORD)
    session.commit()
    return user


def attempt(client, username="alice", password="wrong password!!", ip=None):
    headers = {"X-Forwarded-For": ip} if ip else {}
    return client.post("/auth/login", json={"username": username, "password": password}, headers=headers)


def fail_times(client, n, **kw):
    for _ in range(n):
        assert attempt(client, **kw).status_code == 401


# ---- throttling ----
def test_five_wrong_passwords_lock_the_pair_even_for_the_right_password(make_client, alice):
    client = make_client()
    fail_times(client, 5)
    r = attempt(client, password=PASSWORD)
    assert r.status_code == 429
    assert 1 <= int(r.headers["retry-after"]) <= 15 * 60 + 1
    assert r.json() == {"detail": "too many failed attempts; try again later"}


def test_four_wrong_passwords_do_not_lock(make_client, alice):
    client = make_client()
    fail_times(client, 4)
    assert attempt(client, password=PASSWORD).status_code == 200


def test_the_lock_lifts_when_the_window_has_passed(make_client, clock, alice):
    client = make_client()
    fail_times(client, 5)
    clock.now = T0 + timedelta(minutes=15, seconds=2)
    assert attempt(client, password=PASSWORD).status_code == 200


def test_hammering_a_lock_does_not_extend_it(make_client, clock, alice):
    client = make_client()
    fail_times(client, 5)
    for minutes in (3, 7, 12):
        clock.now = T0 + timedelta(minutes=minutes)
        assert attempt(client).status_code == 429               # blocked attempts are not counted again
    clock.now = T0 + timedelta(minutes=15, seconds=2)
    assert attempt(client, password=PASSWORD).status_code == 200


def test_retry_after_counts_down(make_client, clock, alice):
    client = make_client()
    fail_times(client, 5)
    first = int(attempt(client).headers["retry-after"])
    clock.now = T0 + timedelta(minutes=10)
    assert int(attempt(client).headers["retry-after"]) < first - 500


def test_a_successful_login_resets_the_counter(make_client, alice):
    client = make_client()
    fail_times(client, 4)
    assert attempt(client, password=PASSWORD).status_code == 200
    fail_times(client, 4)                                       # four again: still below five
    assert attempt(client, password=PASSWORD).status_code == 200


def test_unknown_usernames_are_throttled_the_same_way(make_client, alice):
    """Otherwise the lock itself would reveal which usernames exist."""
    client = make_client()
    fail_times(client, 5, username="nobody")
    locked_unknown = attempt(client, username="nobody")
    fail_times(client, 5, username="alice")
    locked_real = attempt(client, username="alice")
    assert (locked_unknown.status_code, locked_unknown.json()) == (locked_real.status_code, locked_real.json())


def test_locking_one_username_does_not_block_another_from_the_same_address(make_client, session, alice):
    create_user(session, "bob", "bob has a long password")
    session.commit()
    client = make_client()
    fail_times(client, 5, username="alice")
    assert attempt(client, username="bob", password="bob has a long password").status_code == 200


def test_a_different_address_is_not_locked(make_client, alice):
    client = make_client(trusted_proxy_hops=1)
    fail_times(client, 5, ip="1.1.1.1")
    assert attempt(client, password=PASSWORD, ip="1.1.1.1").status_code == 429
    assert attempt(client, password=PASSWORD, ip="2.2.2.2").status_code == 200       # a stranger cannot lock YOU out elsewhere


def test_spraying_one_password_across_many_usernames_hits_the_per_address_limit(make_client, alice):
    client = make_client(login_max_failures_per_ip=6)
    for i in range(6):
        assert attempt(client, username=f"user{i}").status_code == 401           # one failure each: no pair is locked
    assert attempt(client, username="alice", password=PASSWORD).status_code == 429


def test_forwarded_header_is_ignored_unless_proxies_are_declared(make_client, alice):
    client = make_client()                                       # 0 trusted hops
    for i in range(5):
        assert attempt(client, ip=f"10.0.0.{i}").status_code == 401  # changing the forged address does not help
    assert attempt(client, password=PASSWORD, ip="10.9.9.9").status_code == 429


def test_with_a_trusted_proxy_only_the_entry_it_added_counts(make_client, alice):
    client = make_client(trusted_proxy_hops=1)
    for i in range(5):                                           # the caller forges the left part, our proxy appended 7.7.7.7
        assert attempt(client, ip=f"6.6.6.{i}, 7.7.7.7").status_code == 401
    assert attempt(client, password=PASSWORD, ip="1.2.3.4, 7.7.7.7").status_code == 429


def test_the_audit_log_notes_each_lock_once_not_every_blocked_try(make_client, session, alice):
    client = make_client()
    fail_times(client, 5)
    for _ in range(10):
        attempt(client)
    actions = [r.action for r in session.execute(text("select action from audit_log")).all()]
    assert actions.count("login_failed") == 5 and actions.count("login_locked") == 1


def test_old_failure_rows_are_purged(make_client, clock, session, alice):
    client = make_client()
    fail_times(client, 1)
    clock.now = T0 + timedelta(days=2)
    fail_times(client, 1)
    assert session.scalar(text("select count(*) from login_failures")) == 1


# ---- Origin check ----
@pytest.fixture
def logged_in(make_client, alice):
    client = make_client()
    assert attempt(client, password=PASSWORD).status_code == 200
    return client


@pytest.mark.parametrize("origin,expected", [
    ("http://testserver", 204),              # the page was served from this very host
    ("http://TESTSERVER", 204),
    ("https://evil.example", 403),
    ("http://localhost:3000", 403),          # another app on the same machine: same site, different origin
    ("null", 403),
])
def test_unsafe_requests_need_a_matching_origin(logged_in, origin, expected):
    assert logged_in.post("/auth/logout", headers={"Origin": origin}).status_code == expected


def test_requests_without_an_origin_header_are_allowed(logged_in):           # curl, scripts, native apps
    assert logged_in.post("/auth/logout").status_code == 204


def test_safe_methods_are_never_blocked(logged_in):
    assert logged_in.get("/auth/me", headers={"Origin": "https://evil.example"}).status_code == 200


def test_login_itself_is_protected_against_cross_origin_posts(make_client, alice):
    r = make_client().post("/auth/login", json={"username": "alice", "password": PASSWORD}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and "set-cookie" not in r.headers


def test_listed_origins_are_allowed(make_client, alice):
    client = make_client(allowed_origins=["http://localhost:5173"])
    ok = attempt(client, password=PASSWORD)
    assert client.post("/auth/logout", headers={"Origin": "http://localhost:5173"}).status_code == 204
    assert client.post("/auth/logout", headers={"Origin": "http://localhost:5174"}).status_code == 403
    assert ok.status_code == 200


# ---- headers ----
def test_security_headers_are_on_every_response(make_client):
    r = make_client().get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in r.headers          # plain HTTP: HSTS would be meaningless


def test_hsts_only_when_served_over_https(make_client):
    assert "max-age" in make_client(cookie_secure=True).get("/health").headers["strict-transport-security"]


def test_an_endpoints_own_cache_header_is_not_overridden(session, tmp_path, make_client):
    from mailroom.storage import Storage
    from tests.test_pipeline import make_doc
    client = make_client(storage_root=tmp_path)
    user = as_user(client.app, session, "viewer")
    doc = make_doc(session, Storage(tmp_path), owner=user)
    assert client.get(f"/documents/{doc.id}/pages/1").headers["cache-control"] == "private, no-store"


# ---- body size limits (the login is reachable by anyone once the app is public) ----
def test_an_oversized_login_body_is_refused_with_413(make_client):
    r = make_client(max_body_bytes=2048).post("/auth/login", json={"username": "a", "password": "x" * 5000})
    assert r.status_code == 413


def test_a_chunked_body_without_content_length_is_counted_as_it_arrives(make_client):
    def chunks():
        for _ in range(10):
            yield b'{"username": "a", "password": "' + b"x" * 500 + b'"}'
    r = make_client(max_body_bytes=2048).post("/auth/login", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_normal_login_bodies_are_unaffected(make_client, alice):
    assert make_client(max_body_bytes=2048).post("/auth/login", json={"username": "alice", "password": PASSWORD}).status_code == 200


def test_uploads_get_the_large_limit_but_not_unlimited(session, tmp_path, make_client):
    client = make_client(storage_root=tmp_path, max_pages=2, max_upload_bytes=100_000, max_body_bytes=4096)
    as_user(client.app, session, "uploader")
    big = b"\xff\xd8\xff" + b"0" * (2 * 100_000 + 4096 + 10)               # beyond pages x per-file limit + overhead
    assert client.post("/documents", files=[("files", ("a.jpg", big, "image/jpeg"))]).status_code == 413
    from tests.test_upload import files, image_bytes
    assert client.post("/documents", files=files(image_bytes())).status_code == 201


def test_docs_can_be_switched_off(make_client):
    assert make_client().get("/docs").status_code == 200
    off = make_client(docs_enabled=False)
    assert off.get("/docs").status_code == 404 and off.get("/openapi.json").status_code == 404
