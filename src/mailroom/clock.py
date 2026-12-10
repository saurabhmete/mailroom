"""'Today' as a dependency, so tests can pin the date and the rest of the code never calls date.today() itself."""
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends

from mailroom.config import Settings, get_settings


def get_today(settings: Annotated[Settings, Depends(get_settings)]) -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()
