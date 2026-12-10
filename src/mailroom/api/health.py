from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from mailroom import __version__
from mailroom.config import Settings, get_settings
from mailroom.db import get_session

router = APIRouter(tags=["ops"])


@router.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Liveness: 'the process is up and can answer HTTP'. It deliberately checks nothing else, so a database
    outage doesn't make the orchestrator restart a healthy API."""
    return {"status": "ok", "version": __version__, "environment": settings.environment}


@router.get("/ready")
def ready(session: Annotated[Session, Depends(get_session)]) -> dict:
    """Readiness: 'I can do useful work right now'. Checks the database and that the queue schema is installed.
    Answers 503 when not ready, so a load balancer stops sending traffic without killing the process."""
    try:
        session.execute(text("select 1"))
        session.execute(text("select count(*) from procrastinate_jobs where false"))   # table exists = migrations ran
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"not ready: {type(e).__name__}") from e
    return {"status": "ready"}
