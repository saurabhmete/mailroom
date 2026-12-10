"""FastAPI dependencies that decide who is calling. Routers declare `dependencies=[Depends(active_user)]`,
so "needs a login" is the default and an open endpoint is the visible exception."""
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from mailroom.auth_service import user_for_token
from mailroom.clock import get_now
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.models import User, UserRole


def current_user(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    now: Annotated[datetime, Depends(get_now)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Anyone with a valid login, even one that still has to change its temporary password."""
    user = user_for_token(session, request.cookies.get(settings.cookie_name), now, settings)
    if user is None:
        raise HTTPException(401, "not logged in")
    return user


def active_user(user: Annotated[User, Depends(current_user)]) -> User:
    """A logged-in user who may use the application: the temporary password has been replaced."""
    if user.must_change_password:
        raise HTTPException(403, "password_change_required")
    return user


def admin_user(user: Annotated[User, Depends(active_user)]) -> User:
    if user.role is not UserRole.ADMIN:
        raise HTTPException(403, "admin only")
    return user
