"""Application factory. Tests and uvicorn both build the app through `create_app()`."""
from fastapi import FastAPI

from mailroom import __version__
from mailroom.api import admin, auth, deadlines, documents, health, notifications, reminders


def create_app() -> FastAPI:
    app = FastAPI(title="Mailroom", version=__version__)
    app.include_router(health.router)      # open: the container healthcheck needs it
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(documents.router)
    app.include_router(deadlines.router)
    app.include_router(reminders.router)
    app.include_router(notifications.router)
    return app


app = create_app()   # `uvicorn mailroom.main:app`
