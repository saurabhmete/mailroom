"""Serving the built single-page app (docs/frontend-design.md section 3).

The app lives under /app/ so its client-side routes (/app/documents/<id>) cannot collide with the JSON API at /documents.
It is served by the API process itself: same origin, so cookies stay simple and the Origin check passes."""
import logging
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from starlette.staticfiles import StaticFiles

log = logging.getLogger(__name__)
mimetypes.add_type("application/manifest+json", ".webmanifest")      # not known to every Python's mimetypes table

# Everything the app needs comes from its own origin, so scripts can be restricted to it: an injected <script> from
# elsewhere would simply not run. (`blob:` for image previews of photos just taken; no inline script or style.)
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' blob: data:",
    "font-src 'self'",
    "connect-src 'self'",
    "manifest-src 'self'",
    "worker-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


class ImmutableAssets(StaticFiles):
    """Vite gives built files names with a content hash (app-3f9a1c.js), so a name never changes meaning: browsers may
    keep them for a year. A new release has new names."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def mount_frontend(app: FastAPI, directory: Path) -> bool:
    root = Path(directory).resolve()
    index = root / "index.html"
    if not index.is_file():
        log.warning("frontend directory %s has no index.html; serving the API only", root)
        return False

    app.mount("/app/assets", ImmutableAssets(directory=root / "assets", check_dir=False), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    @app.get("/app", include_in_schema=False)
    def to_app() -> RedirectResponse:
        return RedirectResponse("/app/")

    @app.post("/app/share", include_in_schema=False)
    def share_without_worker() -> RedirectResponse:
        """Photos shared from another app are normally caught by the service worker (public/sw.js). If it is not installed
        yet the share lands here: the photos cannot be kept, but the person still ends up on the Add screen, not on an error."""
        return RedirectResponse("/app/add", status_code=303)

    @app.get("/app/{path:path}", include_in_schema=False)
    def single_page_app(path: str) -> FileResponse:
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:         # root-level files: manifest, icons, ...
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        if "." in Path(path).name:
            raise HTTPException(404, "not found")       # a missing .js/.css/.png must not come back as an HTML page
        # Any other path is a client-side route: hand out the app and let the router decide. Never cached, so a new
        # release is picked up at once (the hashed assets it points to are what is cached).
        return FileResponse(index, headers={"Cache-Control": "no-cache", "Content-Security-Policy": CSP})

    return True
