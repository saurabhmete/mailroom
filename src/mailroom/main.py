"""Application factory. Tests and uvicorn both build the app through `create_app()`."""
from fastapi import FastAPI

from mailroom import __version__
from mailroom.api import deadlines, documents, health


def create_app() -> FastAPI:
    app = FastAPI(title="Mailroom", version=__version__)
    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(deadlines.router)
    return app


app = create_app()   # `uvicorn mailroom.main:app`
