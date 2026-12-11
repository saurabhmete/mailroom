import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from mailroom import security
from mailroom.auth_deps import active_user, current_user
from mailroom.auth_service import audit, authenticate, end_session, revoke_sessions, start_session
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.models import User, UserRole
from mailroom.throttle import clear_failures, client_ip, normalize_attempt, record_failure, seconds_locked

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


class UpdateMeIn(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=100)
    language: Literal["en", "de", "hi", "mr"] | None = Field(None, description="Language for translated letter summaries.")

    @model_validator(mode="after")
    def _something_to_change(self):
        if self.display_name is None and self.language is None:
            raise ValueError("send display_name and/or language")
        return self


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    display_name: str
    role: UserRole
    language: str
    must_change_password: bool


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(settings.cookie_name, token, max_age=settings.session_days * 86400, path="/",
                        httponly=True, samesite="lax", secure=settings.cookie_secure)


@router.post("/login", response_model=UserOut, responses={429: {"description": "Too many wrong passwords; see Retry-After"}})
def login(body: LoginIn, request: Request, response: Response, session: Annotated[Session, Depends(get_session)],
          now: Annotated[datetime, Depends(get_now)], settings: Annotated[Settings, Depends(get_settings)]):
    ip = client_ip(request, settings)
    attempted = normalize_attempt(body.username)
    wait = seconds_locked(session, ip, attempted, now, settings)
    if wait:                                   # refused before the password is even looked at
        return JSONResponse({"detail": "too many failed attempts; try again later"}, status_code=429,
                            headers={"Retry-After": str(wait)})
    user = authenticate(session, body.username, body.password, now)
    if user is None:
        locked_now = record_failure(session, ip, attempted, now, settings)
        audit(session, "login_failed", target=attempted, detail=f"ip={ip}")
        if locked_now:
            audit(session, "login_locked", target=attempted, detail=f"ip={ip}")        # once per lock, not per blocked try
        session.commit()
        raise HTTPException(401, "wrong username or password")    # one message for every kind of failure
    clear_failures(session, ip, attempted)
    token = start_session(session, user, now, settings)
    audit(session, "login_ok", actor=user, target=user.username, detail=f"ip={ip}")
    session.commit()
    _set_cookie(response, token, settings)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: Annotated[Session, Depends(get_session)],
           settings: Annotated[Settings, Depends(get_settings)]) -> None:
    end_session(session, request.cookies.get(settings.cookie_name))
    session.commit()
    response.delete_cookie(settings.cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: Annotated[User, Depends(current_user)]) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(
    body: UpdateMeIn,
    user: Annotated[User, Depends(active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    """Change how your name is shown and which language summaries are translated into. (Username, role and active
    status are changed by an administrator.)"""
    if body.display_name is not None:
        name = body.display_name.strip()
        if not name:
            raise HTTPException(422, "the name cannot be empty")
        user.display_name = name
    if body.language is not None:
        user.language = body.language
    session.commit()
    return user


@router.post("/logout-all", status_code=204)
def logout_everywhere(
    response: Response,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """End every login of this account (phone, laptop, a shared computer you forgot to sign out of), including this one."""
    revoke_sessions(session, user.id)
    audit(session, "logout_all", actor=user, target=user.username)
    session.commit()
    response.delete_cookie(settings.cookie_name, path="/")


@router.post("/change-password", response_model=UserOut)
def change_password(body: ChangePasswordIn, response: Response, user: Annotated[User, Depends(current_user)],
                    session: Annotated[Session, Depends(get_session)], now: Annotated[datetime, Depends(get_now)],
                    settings: Annotated[Settings, Depends(get_settings)]) -> User:
    """Works while a temporary password is still in place (that is its main job). Every existing login of this account
    is ended, in case the old password had leaked, and a fresh one is started for this browser."""
    if not security.verify_password(user.password_hash, body.current_password):
        raise HTTPException(400, "current password is wrong")
    problem = security.password_problem(body.new_password, user.username)
    if problem:
        raise HTTPException(422, problem)
    if body.new_password == body.current_password:
        raise HTTPException(422, "the new password must differ from the current one")
    user.password_hash = security.hash_password(body.new_password)
    user.must_change_password = False
    revoke_sessions(session, user.id)
    token = start_session(session, user, now, settings)
    audit(session, "password_changed", actor=user, target=user.username)
    session.commit()
    _set_cookie(response, token, settings)
    return user
