"""'Today' as a dependency, so tests can pin the date and the rest of the code never calls date.today() itself."""
from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends

from mailroom.config import Settings, get_settings


def get_now() -> datetime:
    return datetime.now(UTC)


def get_today(settings: Annotated[Settings, Depends(get_settings)], now: Annotated[datetime, Depends(get_now)]) -> date:
    return now.astimezone(ZoneInfo(settings.timezone)).date()
