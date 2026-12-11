import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from mailroom import security
from mailroom.auth_deps import admin_user
from mailroom.auth_service import (
    AccountError,
    audit,
    create_user,
    ensure_another_active_admin,
    generate_temporary_password,
    revoke_sessions,
)
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.models import AuditLog, Document, User, UserRole
from mailroom.reminder_service import overdue_status
from mailroom.storage import Storage

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    display_name: str
    role: UserRole
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None
    document_count: int = 0          # a number only: admins manage accounts, they do not read letters


class CreateUserIn(BaseModel):
    username: str
    display_name: str | None = None
    role: UserRole = UserRole.USER
    password: str | None = Field(None, description="Leave out to have a random temporary password generated.")


class CreatedUserOut(AdminUserOut):
    temporary_password: str | None = None      # present only when it was generated; shown once, never stored in clear


class UpdateUserIn(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=100)
    role: UserRole | None = None
    is_active: bool | None = None


class ResetPasswordIn(BaseModel):
    password: str | None = Field(None, description="Leave out to have a random temporary password generated.")


class TemporaryPasswordOut(BaseModel):
    temporary_password: str


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    at: datetime
    actor_user_id: uuid.UUID | None
    action: str
    target: str | None
    detail: str | None


def _user_out(session: Session, user: User, cls=AdminUserOut, **extra):
    count = session.scalar(select(func.count()).select_from(Document).where(Document.user_id == user.id))
    return cls(**AdminUserOut.model_validate(user).model_dump(exclude={"document_count"}), document_count=count, **extra)


def _get_user(session: Session, user_id: uuid.UUID, *, lock: bool = False) -> User:
    query = select(User).where(User.id == user_id)
    user = session.scalars(query.with_for_update() if lock else query).first()
    if user is None:
        raise HTTPException(404, "user not found")
    return user


def _as_http(error: AccountError, status: int = 422) -> HTTPException:
    return HTTPException(status, str(error))


class SystemStatus(BaseModel):
    reminders_overdue: int
    oldest_overdue_since: str | None


@router.get("/status", response_model=SystemStatus)
def system_status(session: Annotated[Session, Depends(get_session)], now: Annotated[datetime, Depends(get_now)]) -> SystemStatus:
    """Operator view, across all users, counts only (no letter content). The signal that matters most: reminders that
    are due and still undelivered, which means the worker is down or stuck. A missed reminder looks exactly like a
    working system unless something reports it."""
    overdue, oldest = overdue_status(session, now)
    return SystemStatus(reminders_overdue=overdue, oldest_overdue_since=oldest.isoformat() if oldest else None)


@router.get("/users", response_model=list[AdminUserOut])
def list_users(session: Annotated[Session, Depends(get_session)]) -> list[AdminUserOut]:
    return [_user_out(session, u) for u in session.scalars(select(User).order_by(User.username))]


@router.post("/users", response_model=CreatedUserOut, status_code=201)
def create_account(body: CreateUserIn, admin: Annotated[User, Depends(admin_user)],
                   session: Annotated[Session, Depends(get_session)]) -> CreatedUserOut:
    """The new person logs in with this password and is forced to choose their own before doing anything else."""
    temporary = body.password or generate_temporary_password()
    try:
        user = create_user(session, body.username, temporary, body.role, body.display_name, must_change_password=True)
    except AccountError as e:
        raise _as_http(e, 409 if "taken" in str(e) else 422) from e
    audit(session, "user_created", actor=admin, target=user.username, detail=f"role={user.role.value}")
    session.commit()
    return _user_out(session, user, CreatedUserOut, temporary_password=None if body.password else temporary)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_account(user_id: uuid.UUID, body: UpdateUserIn, admin: Annotated[User, Depends(admin_user)],
                   session: Annotated[Session, Depends(get_session)]) -> AdminUserOut:
    if not body.model_fields_set:
        raise HTTPException(422, "nothing to change")
    user = _get_user(session, user_id, lock=True)
    loses_admin_power = (body.role is not None and body.role is not UserRole.ADMIN) or body.is_active is False
    if user.role is UserRole.ADMIN and user.is_active and loses_admin_power:
        if user.id == admin.id:
            raise HTTPException(409, "you cannot demote or deactivate yourself; ask another administrator")
        try:
            ensure_another_active_admin(session, user)
        except AccountError as e:
            raise _as_http(e, 409) from e
    changes = []
    if body.display_name is not None and body.display_name.strip() != user.display_name:
        user.display_name = body.display_name.strip()
        changes.append("display_name")
    if body.role is not None and body.role is not user.role:
        user.role = body.role
        changes.append(f"role={body.role.value}")
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        changes.append(f"is_active={body.is_active}")
        if not body.is_active:
            revoke_sessions(session, user.id)          # deactivation takes effect at once, not at the next login
    if changes:
        audit(session, "user_updated", actor=admin, target=user.username, detail=", ".join(changes))
    session.commit()
    return _user_out(session, user)


@router.post("/users/{user_id}/reset-password", response_model=TemporaryPasswordOut)
def reset_password(user_id: uuid.UUID, body: ResetPasswordIn, admin: Annotated[User, Depends(admin_user)],
                   session: Annotated[Session, Depends(get_session)]) -> TemporaryPasswordOut:
    """Set a temporary password. The person must replace it at next login, and every login they currently have ends."""
    user = _get_user(session, user_id, lock=True)
    temporary = body.password or generate_temporary_password()
    problem = security.password_problem(temporary, user.username)
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = security.hash_password(temporary)
    user.must_change_password = True
    revoke_sessions(session, user.id)
    audit(session, "password_reset", actor=admin, target=user.username)       # the password itself is never recorded
    session.commit()
    return TemporaryPasswordOut(temporary_password=temporary)


@router.delete("/users/{user_id}", status_code=204)
def delete_account(
    user_id: uuid.UUID,
    admin: Annotated[User, Depends(admin_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    confirm: Annotated[str, Query(description="The username again, to confirm. This deletes all their data.")],
) -> None:
    """Delete the account AND everything it owns: letters, pages (files too), deadlines, reminders, notifications.
    There is no undo. The username has to be typed again so a wrong id or a stray click cannot do it."""
    user = _get_user(session, user_id, lock=True)
    if confirm.strip().lower() != user.username:
        raise HTTPException(400, "confirm must be the username of the account to delete")
    if user.id == admin.id:
        raise HTTPException(409, "you cannot delete yourself; ask another administrator")
    if user.role is UserRole.ADMIN and user.is_active:
        try:
            ensure_another_active_admin(session, user)
        except AccountError as e:
            raise _as_http(e, 409) from e
    document_ids = list(session.scalars(select(Document.id).where(Document.user_id == user.id)))
    username = user.username
    session.execute(delete(User).where(User.id == user.id))        # the database cascades to documents, pages, deadlines, ...
    audit(session, "user_deleted", actor=admin, target=username, detail=f"documents={len(document_ids)}")
    session.commit()
    storage = Storage.from_settings(settings)
    for doc_id in document_ids:                                    # files last: a failed commit must not lose any
        storage.remove_document(doc_id)


@router.get("/audit", response_model=list[AuditOut])
def audit_log(session: Annotated[Session, Depends(get_session)],
              limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[AuditLog]:
    """Newest first: logins, failed logins, account changes. Never contains passwords, tokens or letter content."""
    return list(session.scalars(select(AuditLog).order_by(AuditLog.at.desc(), AuditLog.id).limit(limit)))
