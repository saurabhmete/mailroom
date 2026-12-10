from typing import Annotated

from fastapi import APIRouter, Depends

from mailroom import __version__
from mailroom.config import Settings, get_settings

router = APIRouter(tags=["ops"])


@router.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Liveness: 'the process is up and can answer HTTP'. It deliberately checks nothing else, so a database
    outage doesn't make the orchestrator restart a healthy API. A /ready check (database, queue) comes later."""
    return {"status": "ok", "version": __version__, "environment": settings.environment}
