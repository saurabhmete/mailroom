from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from mailroom.auth_deps import admin_user
from mailroom.clock import get_now
from mailroom.db import get_session
from mailroom.reminder_service import overdue_status

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])


@router.get("/status")
def system_status(session: Annotated[Session, Depends(get_session)], now: Annotated[datetime, Depends(get_now)]) -> dict:
    """Operator view, across all users, counts only (no letter content). The signal that matters most: reminders that
    are due and still undelivered, which means the worker is down or stuck. A missed reminder looks exactly like a
    working system unless something reports it."""
    overdue, oldest = overdue_status(session, now)
    return {"reminders_overdue": overdue, "oldest_overdue_since": oldest.isoformat() if oldest else None}
