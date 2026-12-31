"""Resource limits for one local ASGI process. No patient payloads in logs."""
import asyncio
from collections import deque
import json
import logging
import math
from time import monotonic, time
from uuid import uuid4

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

audit = logging.getLogger("cosmos.audit")


class ResponseLimit(Exception):
    """An oversized JSON response must never be sent partially."""


class Window:
    """Sliding minute, bounded by the configured count. Called on the event loop."""
    def __init__(self, limit):
        self.limit = limit
        self.times = deque()

    def retry_after(self):
        now = monotonic()
        while self.times and self.times[0] <= now - 60:
            self.times.popleft()
        if len(self.times) >= self.limit:
            return max(1, math.ceil(self.times[0] + 60 - now))
        self.times.append(now)
        return 0


class LocalGuard:
    def __init__(self, app, concurrency=24, body_limit=16384, body_timeout=5, rpm=600):
        self.app = app
        self.concurrency = concurrency
        self.active = 0
        self.body_limit = body_limit
        self.body_timeout = body_timeout
        self.window = Window(rpm)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        started = monotonic()
        request_id = uuid4().hex
        status = None

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                # Every current route returns a complete JSON response.
                if int(headers.get("content-length", "0")) > 2 * 1024 * 1024:
                    raise ResponseLimit()
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Request-ID"] = request_id
                status = message["status"]
            await send(message)

        async def reject(code, detail, headers=None):
            await JSONResponse({"detail": detail}, code, headers=headers)(scope, receive, respond)

        try:
            if not request.client or request.client.host not in ("127.0.0.1", "::1"):
                return await reject(403, "Local access only")
            retry = self.window.retry_after()
            if retry:
                return await reject(429, "Request limit reached", {"Retry-After": str(retry)})
            if self.active >= self.concurrency:
                return await reject(503, "Service busy", {"Retry-After": "1"})
            self.active += 1
            try:
                lengths = request.headers.getlist("content-length")
                if lengths:
                    if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 12:
                        return await reject(400, "Invalid content length")
                    if int(lengths[0]) > self.body_limit:
                        return await reject(413, "Request too large")
                if request.method == "POST":
                    media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
                    if media != "application/json" or request.headers.get("content-encoding", "identity") != "identity":
                        return await reject(415, "Expected uncompressed JSON")
                # Count actual bytes as well, including requests with chunked transfer.
                body = bytearray()
                deadline = monotonic() + self.body_timeout
                while True:
                    try:
                        part = await asyncio.wait_for(receive(), timeout=deadline - monotonic())
                    except asyncio.TimeoutError:
                        return await reject(408, "Request body timed out")
                    if part["type"] == "http.disconnect":
                        return
                    chunk = part.get("body", b"")
                    if len(body) + len(chunk) > self.body_limit:
                        return await reject(413, "Request too large")
                    body.extend(chunk)
                    if not part.get("more_body"):
                        break
                if body and request.method != "POST":
                    return await reject(400, "Unexpected request body")
                delivered = False

                async def replay():
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                await self.app(scope, replay, respond)
            finally:
                self.active -= 1
        except ResponseLimit:
            await reject(409, "Result too large. Use focused reads.")
        except Exception:
            if status is not None:
                raise
            await reject(500, "Internal service error")
        finally:
            # Only the registered route template is safe to log. Never use the raw URL.
            audit.info(json.dumps(dict(
                timestamp=int(time()), request_id=request_id,
                actor=getattr(request.state, "actor", "anonymous"),
                route=getattr(scope.get("route"), "path", "unmatched"),
                status=status or 499, elapsed_ms=round((monotonic() - started) * 1000, 1),
            )))
