"""Enforce actual HTTP body limits before large inputs reach request handlers."""

from starlette.datastructures import Headers
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

API_LIMIT = 110 * 1024**2
AUTH_LIMIT = 16 * 1024


class BodyLimit:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, send)

        headers = Headers(scope=scope)
        limit = AUTH_LIMIT if scope["path"].startswith("/api/v1/auth/") else API_LIMIT
        size = headers.get("content-length")
        exceeded = size is not None and (
            not size.isascii()
            or not size.isdigit()
            or len(size) > 20
            or int(size) > limit
        )
        total = 0

        async def limited_receive():
            nonlocal total, exceeded
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    exceeded = True
                    # Starlette closes partial spooled uploads on this exception.
                    raise MultiPartException("REQUEST_TOO_LARGE")
            return message

        async def guarded_send(message):
            # FastAPI and the multipart parser can translate a read error to 400.
            if not exceeded:
                await send(message)

        if not exceeded:
            try:
                await self.app(scope, limited_receive, guarded_send)
            except MultiPartException:
                if not exceeded:
                    raise
        if exceeded:
            error = JSONResponse(
                {"code": "REQUEST_TOO_LARGE", "detail": "REQUEST_TOO_LARGE"},
                status_code=413,
            )
            await error(scope, receive, send)
