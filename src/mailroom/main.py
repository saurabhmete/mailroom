"""Application factory. Tests and uvicorn both build the app through `create_app()`."""
from fastapi import FastAPI

from mailroom import __version__
from mailroom.api import admin, auth, consumption, costs, deadlines, documents, health, meta, notifications, reminders
from mailroom.config import Settings, get_settings
from mailroom.frontend import mount_frontend
from mailroom.web_security import BodyLimitMiddleware, OriginCheckMiddleware, SecurityHeadersMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Mailroom", version=__version__,
                  docs_url="/docs" if settings.docs_enabled else None, redoc_url=None,
                  openapi_url="/openapi.json" if settings.docs_enabled else None)
    upload_limit = settings.max_pages * settings.max_upload_bytes + settings.max_body_bytes      # all pages plus form overhead
    app.add_middleware(BodyLimitMiddleware, default_limit=settings.max_body_bytes, upload_limit=upload_limit,
                       upload_paths=("/documents", "/app/share"))     # photos, and photos shared into the app
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.cookie_secure)
    app.include_router(health.router)      # open: the container healthcheck needs it
    app.include_router(auth.router)
    app.include_router(meta.router)
    app.include_router(admin.router)
    app.include_router(documents.router)
    app.include_router(costs.router)
    app.include_router(consumption.router)
    app.include_router(deadlines.router)
    app.include_router(reminders.router)
    app.include_router(notifications.router)
    if settings.frontend_dir is not None:
        mount_frontend(app, settings.frontend_dir)
    return app


app = create_app()   # `uvicorn mailroom.main:app`
