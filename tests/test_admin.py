import re
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.auth_service import AccountError, create_user, ensure_another_active_admin
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import Notification, UserRole
from mailroom.storage import Storage
from tests.helpers import as_user, get_or_make_user
from tests.test_pipeline import make_doc

NOW = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)


def make_app(session, tmp_path):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_now] = lambda: NOW
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    return app


@pytest.fixture
def admin(session, tmp_path):
    """A client acting as the administrator 'boss' (no login form; the real login flow is tested in test_auth.py)."""
    app = make_app(session, tmp_path)
    as_user(app, session, "boss", UserRole.ADMIN)
    return TestClient(app)


@pytest.fixture
def real_client(session, tmp_path):
    """Factory for clients that use the real cookie login, one browser each."""
    return lambda: TestClient(make_app(session, tmp_path))


def users_by_name(admin):
    return {u["username"]: u for u in admin.get("/admin/users").json()}


# ---- who may call the admin API ----
def test_every_admin_endpoint_refuses_ordinary_users(session, tmp_path):
    app = make_app(session, tmp_path)
    as_user(app, session, "normal")
    client = TestClient(app)
    some = "00000000-0000-0000-0000-000000000001"
    for path, operations in client.app.openapi()["paths"].items():
        if not path.startswith("/admin/"):
            continue
        for method in operations:
            r = getattr(client, method)(path.replace("{user_id}", some), **({"params": {"confirm": "x"}} if method == "delete" else {}))
            assert r.status_code == 403, f"{method.upper()} {path} answered {r.status_code} to an ordinary user"


# ---- creating accounts ----
def test_admin_creates_a_user_with_a_generated_temporary_password(admin, session, real_client):
    r = admin.post("/admin/users", json={"username": "Maria", "display_name": "Maria K."})
    assert r.status_code == 201
    body = r.json()
    assert body["username"] == "maria" and body["role"] == "user" and body["must_change_password"] is True
    temp = body["temporary_password"]
    assert len(temp) >= 12

    maria = real_client()                                           # the full journey of the new person
    assert maria.post("/auth/login", json={"username": "maria", "password": temp}).json()["must_change_password"] is True
    assert maria.get("/documents").status_code == 403               # blocked until the password is replaced
    assert maria.post("/auth/change-password", json={"current_password": temp, "new_password": "my own long passphrase"}).status_code == 200
    assert maria.get("/documents").status_code == 200


def test_admin_can_choose_the_initial_password_and_it_is_not_echoed(admin):
    r = admin.post("/admin/users", json={"username": "tom", "password": "chosen by the admin 1"})
    assert r.status_code == 201 and r.json()["temporary_password"] is None


def test_new_admin_can_be_created(admin):
    assert admin.post("/admin/users", json={"username": "second.admin", "role": "admin"}).json()["role"] == "admin"


@pytest.mark.parametrize("payload,status", [
    ({"username": "ab"}, 422),                                           # too short
    ({"username": "ok.name", "password": "short"}, 422),                 # weak chosen password
    ({"username": "ok.name", "role": "superuser"}, 422),                 # unknown role
])
def test_invalid_account_requests(admin, payload, status):
    assert admin.post("/admin/users", json=payload).status_code == status


def test_duplicate_usernames_conflict_ignoring_case(admin):
    admin.post("/admin/users", json={"username": "anna"})
    assert admin.post("/admin/users", json={"username": "ANNA"}).status_code == 409


def test_list_shows_accounts_and_document_counts_but_no_secrets(admin, session, tmp_path):
    admin.post("/admin/users", json={"username": "anna"})
    anna = get_or_make_user(session, "anna")
    make_doc(session, Storage(tmp_path), owner=anna)
    listing = admin.get("/admin/users").json()
    row = next(u for u in listing if u["username"] == "anna")
    assert row["document_count"] == 1
    assert "password" not in str(listing).lower().replace("must_change_password", "") and "hash" not in str(listing).lower()


# ---- changing accounts ----
def test_promote_rename_and_deactivate(admin):
    uid = admin.post("/admin/users", json={"username": "lena"}).json()["id"]
    assert admin.patch(f"/admin/users/{uid}", json={"role": "admin"}).json()["role"] == "admin"
    assert admin.patch(f"/admin/users/{uid}", json={"display_name": "Lena Z."}).json()["display_name"] == "Lena Z."
    assert admin.patch(f"/admin/users/{uid}", json={"is_active": False}).json()["is_active"] is False
    assert admin.patch(f"/admin/users/{uid}", json={"is_active": True}).json()["is_active"] is True


def test_empty_patch_is_rejected(admin):
    uid = admin.post("/admin/users", json={"username": "lena"}).json()["id"]
    assert admin.patch(f"/admin/users/{uid}", json={}).status_code == 422


def test_deactivating_ends_the_persons_logins_immediately(admin, real_client):
    created = admin.post("/admin/users", json={"username": "kim", "password": "kim has a long password"}).json()
    kim = real_client()
    kim.post("/auth/login", json={"username": "kim", "password": "kim has a long password"})
    assert kim.get("/auth/me").status_code == 200
    admin.patch(f"/admin/users/{created['id']}", json={"is_active": False})
    assert kim.get("/auth/me").status_code == 401
    assert real_client().post("/auth/login", json={"username": "kim", "password": "kim has a long password"}).status_code == 401


def test_an_admin_cannot_demote_deactivate_or_delete_themselves(admin, session):
    me = get_or_make_user(session, "boss")
    create_user(session, "backup.admin", "another long password", UserRole.ADMIN)         # so it is not just the last-admin rule
    session.commit()
    assert admin.patch(f"/admin/users/{me.id}", json={"role": "user"}).status_code == 409
    assert admin.patch(f"/admin/users/{me.id}", json={"is_active": False}).status_code == 409
    assert admin.delete(f"/admin/users/{me.id}", params={"confirm": "boss"}).status_code == 409
    assert admin.patch(f"/admin/users/{me.id}", json={"display_name": "The Boss"}).status_code == 200   # harmless edits are fine


def test_another_admin_can_be_demoted_while_one_remains(admin, session):
    other = create_user(session, "other.admin", "another long password", UserRole.ADMIN)
    session.commit()
    assert admin.patch(f"/admin/users/{other.id}", json={"role": "user"}).status_code == 200


def test_the_last_active_administrator_is_protected(session):
    """Direct test of the guard (through the API it is shadowed by the self-protection rule, and matters for races)."""
    only = create_user(session, "solo", "a long solo password", UserRole.ADMIN)
    with pytest.raises(AccountError, match="last active administrator"):
        ensure_another_active_admin(session, only)
    create_user(session, "mate", "a long mate password", UserRole.ADMIN)
    ensure_another_active_admin(session, only)                                              # no error now


def test_an_inactive_admin_does_not_count_as_a_spare(session):
    a = create_user(session, "adm.a", "a long password one", UserRole.ADMIN)
    b = create_user(session, "adm.b", "a long password two", UserRole.ADMIN)
    b.is_active = False
    with pytest.raises(AccountError):
        ensure_another_active_admin(session, a)


def test_unknown_user_is_404(admin):
    u = uuid.uuid4()
    assert admin.patch(f"/admin/users/{u}", json={"is_active": False}).status_code == 404
    assert admin.post(f"/admin/users/{u}/reset-password", json={}).status_code == 404
    assert admin.delete(f"/admin/users/{u}", params={"confirm": "x"}).status_code == 404


# ---- password reset ----
def test_reset_password_gives_a_temporary_one_and_ends_old_logins(admin, real_client):
    created = admin.post("/admin/users", json={"username": "olga", "password": "olga original password"}).json()
    olga = real_client()
    olga.post("/auth/login", json={"username": "olga", "password": "olga original password"})
    temp = admin.post(f"/admin/users/{created['id']}/reset-password", json={}).json()["temporary_password"]
    assert olga.get("/auth/me").status_code == 401                                          # old login ended
    assert real_client().post("/auth/login", json={"username": "olga", "password": "olga original password"}).status_code == 401
    again = real_client()
    assert again.post("/auth/login", json={"username": "olga", "password": temp}).json()["must_change_password"] is True


def test_reset_with_a_chosen_weak_password_is_refused(admin):
    uid = admin.post("/admin/users", json={"username": "olga"}).json()["id"]
    assert admin.post(f"/admin/users/{uid}/reset-password", json={"password": "short"}).status_code == 422


# ---- deleting accounts and letters ----
def make_world(session, tmp_path, owner):
    storage = Storage(tmp_path)
    doc = make_doc(session, storage, owner=owner)
    from mailroom.models import Deadline
    dl = Deadline(document_id=doc.id, kind="response", due_date=NOW.date(), description="d", quote="q", page=1,
                  warnings=[], reminders_armed=True)
    session.add(dl)
    session.flush()
    session.add(Notification(user_id=owner.id, deadline_id=dl.id, title="t", body="b"))
    session.commit()
    return doc


def test_deleting_an_account_removes_all_their_data_and_files_but_not_anyone_elses(admin, session, tmp_path):
    victim = create_user(session, "victim", "a long victim password")
    keeper = create_user(session, "keeper", "a long keeper password")
    session.commit()
    gone_id = make_world(session, tmp_path, victim).id
    kept_id = make_world(session, tmp_path, keeper).id
    victim_id = victim.id
    assert (tmp_path / "documents" / str(gone_id)).exists()

    assert admin.delete(f"/admin/users/{victim_id}", params={"confirm": "Victim"}).status_code == 204

    assert session.scalar(text("select count(*) from users where username = 'victim'")) == 0
    assert session.scalar(text("select count(*) from documents where id = :i"), {"i": gone_id}) == 0
    assert session.scalar(text("select count(*) from pages where document_id = :i"), {"i": gone_id}) == 0
    assert session.scalar(text("select count(*) from deadlines where document_id = :i"), {"i": gone_id}) == 0
    assert session.scalar(text("select count(*) from notifications where user_id is null or user_id = :u"), {"u": victim_id}) == 0
    assert not (tmp_path / "documents" / str(gone_id)).exists()                              # the image files are gone too
    assert (tmp_path / "documents" / str(kept_id)).exists()
    assert session.scalar(text("select count(*) from documents where id = :i"), {"i": kept_id}) == 1
    assert session.scalar(text("select count(*) from notifications")) == 1                    # only the keeper's remains


def test_deleting_an_account_requires_the_username_as_confirmation(admin, session):
    victim = create_user(session, "victim", "a long victim password")
    session.commit()
    assert admin.delete(f"/admin/users/{victim.id}").status_code == 422                   # confirm is mandatory
    assert admin.delete(f"/admin/users/{victim.id}", params={"confirm": "somebody else"}).status_code == 400
    assert session.scalar(text("select count(*) from users where username = 'victim'")) == 1


def test_a_user_can_delete_their_own_letter_completely(session, tmp_path):
    app = make_app(session, tmp_path)
    me = as_user(app, session, "tester")
    client = TestClient(app)
    doc = make_world(session, tmp_path, me)
    other = create_user(session, "someone", "a long someone password")
    session.commit()

    assert client.delete(f"/documents/{doc.id}").status_code == 204
    assert client.get(f"/documents/{doc.id}").status_code == 404
    assert session.scalar(text("select count(*) from notifications")) == 0              # the text about its deadline is gone too
    assert not (tmp_path / "documents" / str(doc.id)).exists()
    assert client.delete(f"/documents/{doc.id}").status_code == 404                     # idempotent from the outside
    assert other is not None


# ---- audit trail ----
def test_the_audit_log_records_admin_actions_and_never_a_password(admin):
    created = admin.post("/admin/users", json={"username": "zoe"}).json()
    admin.post(f"/admin/users/{created['id']}/reset-password", json={})
    admin.patch(f"/admin/users/{created['id']}", json={"role": "admin"})
    log = admin.get("/admin/audit").json()
    assert {e["action"] for e in log[:3]} == {"user_updated", "password_reset", "user_created"}   # same transaction time in a test, so no order
    assert all(e["actor_user_id"] for e in log[:3])
    blob = str(log)
    assert created["temporary_password"] not in blob
    assert not re.search(r"password\s*[:=]", blob.replace("password_reset", ""))


def test_audit_limit_is_validated(admin):
    assert admin.get("/admin/audit", params={"limit": 0}).status_code == 422
