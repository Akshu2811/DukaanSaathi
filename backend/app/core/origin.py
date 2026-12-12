"""Refuses state-changing requests sent from another website (CSRF), Round 3 Module 4.

The session cookie is SameSite=Lax, so browsers already leave it off cross-site POSTs. As a
second layer, a POST / PUT / PATCH / DELETE that carries an `Origin` header is refused (403
ORIGIN_NOT_ALLOWED) unless that origin is one of `CORS_ORIGINS` or is the request's own host
(the frontend reached on a LAN address through the Vite proxy).

Requests without `Origin`: modern browsers send `Origin` on every cross-site POST / PUT / PATCH /
DELETE (and on same-origin fetch POSTs), so a missing `Origin` normally means a non-browser client
(curl, scripts, tests). Those stay allowed: they cannot carry a victim's cookie from a web page,
and they still need a valid session. As a further browser check, a write without `Origin` whose
`Sec-Fetch-Site` header (set by the browser, not by page scripts) says `cross-site` or
`same-site` is refused too; `same-origin` and `none` (typed or bookmarked by the user) pass.
"""

from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# Sec-Fetch-Site values that mean another site started the request.
FOREIGN_FETCH = {"cross-site", "same-site"}


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, allowed: list[str]) -> None:
        self.app = app
        self.allowed = {origin.rstrip("/").lower() for origin in allowed}

    def _ok(self, origin: str, host: str | None) -> bool:
        origin = origin.rstrip("/").lower()
        if origin in self.allowed:
            return True
        parts = urlsplit(origin)
        return parts.scheme in ("http", "https") and host is not None and parts.netloc == host.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            if origin is not None:
                refused = not self._ok(origin, headers.get("host"))
            else:
                refused = (headers.get("sec-fetch-site") or "").strip().lower() in FOREIGN_FETCH
            if refused:
                response = JSONResponse(
                    status_code=403,
                    content={"error": {"code": "ORIGIN_NOT_ALLOWED",
                                       "message": "Requests from this website are not allowed.", "details": {}}},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
