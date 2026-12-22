"""Loopback-only browser boundary for the single-operator Web UI."""

from __future__ import annotations

import re
from tempfile import SpooledTemporaryFile
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

_HOST = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", re.IGNORECASE)
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CHUNK_BYTES = 64 * 1024


def _local_authority(value: str, scheme: str) -> tuple[str, str, int] | None:
    match = _HOST.fullmatch(value)
    if not match or scheme not in {"http", "https"}:
        return None
    port = int(match[2]) if match[2] else (443 if scheme == "https" else 80)
    if not 1 <= port <= 65535:
        return None
    return scheme, match[1].lower(), port


def _same_origin(value: str, target: tuple[str, str, int], *, referer: bool = False) -> bool:
    try:
        parsed = urlsplit(value)
        if parsed.username is not None or parsed.password is not None:
            return False
        if not referer and (parsed.path or parsed.query or parsed.fragment):
            return False
        return _local_authority(parsed.netloc, parsed.scheme) == target
    except ValueError:
        return False


class LocalWebBoundary:
    """Reject foreign hosts/origins and oversized bodies before multipart parsing.

    Headerless local CLI clients remain supported; this is not authentication
    against other processes on the same host. Do not expose the app on a LAN.
    """

    def __init__(self, app, *, max_body_bytes: int):
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.active_requests = 0
        self.restoring = False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        target = _local_authority(hosts[0], scope.get("scheme", "http")) if len(hosts) == 1 else None
        if target is None:
            await JSONResponse({"detail": "Недопустимый Host локального Web"}, status_code=400)(scope, receive, send)
            return

        origins = headers.getlist("origin")
        referers = headers.getlist("referer")
        fetch_sites = headers.getlist("sec-fetch-site")
        if (
            len(origins) > 1
            or (origins and not _same_origin(origins[0], target))
            or len(referers) > 1
            or (referers and not _same_origin(referers[0], target, referer=True))
            or (fetch_sites and fetch_sites not in (["same-origin"], ["none"]))
            or (fetch_sites == ["none"] and scope["method"] not in _SAFE_METHODS)
        ):
            await JSONResponse({"detail": "Запрос из другого источника запрещён"}, status_code=403)(
                scope, receive, send
            )
            return

        async def secured_send(message):
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Frame-Options"] = "DENY"
                response_headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        lengths = headers.getlist("content-length")
        if lengths:
            try:
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                    raise ValueError
                length = int(lengths[0])
            except ValueError:
                await JSONResponse({"detail": "Некорректный Content-Length"}, status_code=400)(
                    scope, receive, secured_send
                )
                return
            if length > self.max_body_bytes:
                await JSONResponse({"detail": "Слишком большой запрос"}, status_code=413)(scope, receive, secured_send)
                return

        if scope["method"] in _SAFE_METHODS:
            await self._dispatch(scope, receive, secured_send)
            return

        # Verify the actual body too (including chunked requests). Spool rather
        # than accumulate large uploads in memory, and replay only after validation.
        with SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b") as body:
            size = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > self.max_body_bytes:
                    await JSONResponse({"detail": "Слишком большой запрос"}, status_code=413)(
                        scope, receive, secured_send
                    )
                    return
                body.write(chunk)
                if not message.get("more_body", False):
                    break
            body.seek(0)
            remaining = size
            finished = False

            async def replay():
                nonlocal remaining, finished
                if finished:
                    return await receive()
                data = body.read(_CHUNK_BYTES)
                remaining -= len(data)
                finished = remaining == 0
                return {"type": "http.request", "body": data, "more_body": not finished}

            await self._dispatch(scope, replay, secured_send)

    async def _dispatch(self, scope, receive, send):
        # Starlette runs response BackgroundTasks before returning from the
        # inner ASGI app. Keep the request counted until those tasks finish.
        path = scope["path"]
        restore = scope["method"] == "POST" and path.startswith("/system/backups/") and path.endswith("/restore")
        if self.restoring or (restore and self.active_requests):
            await JSONResponse(
                {"detail": "Дождитесь завершения активных операций и повторите восстановление"},
                status_code=409,
            )(scope, receive, send)
            return
        if restore:
            self.restoring = True
        self.active_requests += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.active_requests -= 1
            if restore:
                self.restoring = False
