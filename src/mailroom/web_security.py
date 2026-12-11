"""Small ASGI middlewares that protect the server and browsers. (Non-browser clients such as curl or a phone app send
no Origin header and are unaffected by the Origin check.)"""
from urllib.parse import urlsplit

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class OriginCheckMiddleware:
    """Refuse state-changing browser requests that come from another origin (CSRF defence).

    The session cookie is `SameSite=Lax`, which already stops other WEBSITES. It does not stop another app on the same
    machine, for example something else listening on localhost:3000 (same 'site', different origin). Browsers always
    send an `Origin` header on POST/PUT/PATCH/DELETE, so we compare it with the host the request was addressed to,
    plus any origins the operator listed in `allowed_origins` (for example a separately served frontend)."""

    def __init__(self, app: ASGIApp, allowed_origins: list[str] | None = None):
        self.app = app
        self.allowed = {o.strip().rstrip("/").lower() for o in (allowed_origins or [])}

    def _acceptable(self, origin: str, host: str) -> bool:
        if origin.lower() == "null":                                  # sandboxed frames, some redirects: never ours
            return False
        if origin.rstrip("/").lower() in self.allowed:
            return True
        return bool(host) and urlsplit(origin).netloc.lower() == host.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE_METHODS:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            if origin is not None and not self._acceptable(origin, headers.get("host", "")):
                await JSONResponse({"detail": "cross-origin request refused"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Headers that cost nothing and close common browser-side holes. HSTS only when we know we are served over HTTPS."""

    def __init__(self, app: ASGIApp, hsts: bool = False):
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")                 # nobody may embed the app in a frame
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Cache-Control", "no-store")               # private data; page images set their own
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", "max-age=31536000")
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimitMiddleware:
    """Cap request body sizes, so an anonymous caller cannot make the server swallow gigabytes.

    The login endpoint is reachable by anyone once the app is public; without a cap, one POST with a huge JSON body
    would be read into memory. Ordinary requests get `default_limit`; only the letter upload gets the large one.
    A declared Content-Length is checked up front; for chunked bodies the bytes are counted as they arrive and the
    read is aborted with an HTTPException (FastAPI turns any OTHER exception during body parsing into a vague 400,
    but lets an HTTPException through, which is why this one is used)."""

    def __init__(self, app: ASGIApp, default_limit: int, upload_limit: int, upload_paths: tuple[str, ...] = ("/documents",)):
        self.app = app
        self.default_limit = default_limit
        self.upload_limit = upload_limit
        self.upload_paths = upload_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in UNSAFE_METHODS:
            await self.app(scope, receive, send)
            return
        is_upload = scope["method"] == "POST" and scope["path"].rstrip("/") in self.upload_paths
        limit = self.upload_limit if is_upload else self.default_limit
        message = f"request body larger than {limit // 1024} KiB"
        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": message}, status_code=413)(scope, receive, send)
            return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            event = await receive()
            if event["type"] == "http.request":
                received += len(event.get("body", b""))
                if received > limit:
                    raise HTTPException(413, message)
            return event

        await self.app(scope, limited_receive, send)
