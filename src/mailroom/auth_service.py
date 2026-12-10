"""Accounts and sessions. Functions take a session and flush; the caller (route or CLI) commits."""
import re
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mailroom import security
from mailroom.config import Settings
from mailroom.models import AuditLog, User, UserRole, UserSession

USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
RENEW_AFTER = timedelta(minutes=5)     # extend a session at most this often, so reading does not write on every request


class AccountError(ValueError):
    """The request is invalid in a way the caller should be told about (message is safe to show)."""


def normalize_username(raw: str) -> str:
    name = raw.strip().lower()
    if not USERNAME_RE.fullmatch(name):
        raise AccountError("username must be 3-32 characters: letters, digits, '.', '_' or '-', starting with a letter or digit")
    return name


def audit(session: Session, action: str, actor: User | None = None, target: str | None = None, detail: str | None = None) -> None:
    session.add(AuditLog(actor_user_id=actor.id if actor else None, action=action, target=target and target[:100],
                         detail=detail and detail[:500]))


def create_user(session: Session, username: str, password: str, role: UserRole = UserRole.USER,
                display_name: str | None = None, must_change_password: bool = False) -> User:
    name = normalize_username(username)
    problem = security.password_problem(password, name)
    if problem:
        raise AccountError(problem)
    if session.scalar(select(User.id).where(User.username == name)) is not None:
        raise AccountError("username is already taken")
    user = User(username=name, display_name=(display_name or name).strip()[:100], password_hash=security.hash_password(password),
                role=role, must_change_password=must_change_password)
    session.add(user)
    session.flush()
    return user


def authenticate(session: Session, username: str, password: str, now: datetime) -> User | None:
    """Return the user if the credentials are right and the account is active, else None.
    A wrong password, an unknown name and a deactivated account are indistinguishable to the caller."""
    name = username.strip().lower()
    user = session.scalar(select(User).where(User.username == name))
    if user is None:
        security.burn_time(password)
        return None
    if not security.verify_password(user.password_hash, password) or not user.is_active:
        return None
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)     # quietly upgrade old hashes while we know the password
    user.last_login_at = now
    return user


def start_session(session: Session, user: User, now: datetime, settings: Settings) -> str:
    """Create a login and return the token for the cookie (the only place the token exists in clear)."""
    token = security.new_token()
    session.add(UserSession(id=security.token_id(token), user_id=user.id, created_at=now, last_seen_at=now,
                            expires_at=now + timedelta(days=settings.session_days)))
    session.flush()
    return token


def user_for_token(session: Session, token: str | None, now: datetime, settings: Settings) -> User | None:
    if not token:
        return None
    row = session.get(UserSession, security.token_id(token))
    if row is None:
        return None
    if row.expires_at <= now:
        session.delete(row)
        session.commit()
        return None
    user = session.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    if now - row.last_seen_at > RENEW_AFTER:        # sliding expiry
        row.last_seen_at = now
        row.expires_at = now + timedelta(days=settings.session_days)
        session.commit()
    return user


def end_session(session: Session, token: str | None) -> None:
    if token:
        session.execute(delete(UserSession).where(UserSession.id == security.token_id(token)))


def revoke_sessions(session: Session, user_id: uuid.UUID) -> None:
    session.execute(delete(UserSession).where(UserSession.user_id == user_id))


def generate_temporary_password() -> str:
    """A random password for an admin to hand over. It is only ever shown once and must be changed at first login."""
    return secrets.token_urlsafe(15)       # 20 characters, about 120 bits


def ensure_another_active_admin(session: Session, user: User) -> None:
    """Refuse to remove the last way to administer the system. The admin rows are locked while counting, so two admins
    demoting each other at the same moment cannot both succeed."""
    others = session.scalars(select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True), User.id != user.id)
                             .with_for_update()).all()
    if not others:
        raise AccountError("this is the last active administrator; make someone else an administrator first")
