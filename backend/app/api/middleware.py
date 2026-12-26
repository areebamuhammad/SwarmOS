"""Minimal single-worker, in-memory public API safeguards.

NOTE: Rate-limit and reset-cooldown state is stored in process memory and is
designed for a single Uvicorn worker (``--workers 1``). It is NOT distributed
rate limiting.
"""

from collections import deque
import ipaddress
import json
import math
import time
from typing import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 16 * 1024
POST_RATE_LIMIT = 30
POST_RATE_WINDOW_SECONDS = 60.0
RESET_COOLDOWN_SECONDS = 30.0
MAX_TRACKED_CLIENTS = 10_000
RESET_PATH = "/simulation/reset"


def _parse_ip(raw: str) -> str | None:
    candidate = raw.strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _get_headers(headers: list[tuple[bytes, bytes]], name: bytes) -> list[str]:
    target = name.lower()
    values: list[str] = []
    for key, value in headers:
        if key.lower() == target:
            try:
                values.append(value.decode("latin-1"))
            except UnicodeDecodeError:
                values.append("")
    return values


def extract_client_ip(scope: Scope) -> str:
    """Return the direct ASGI peer IP address as a conservative client key.

    Forwarding headers (``True-Client-IP``, ``CF-Connecting-IP``,
    ``X-Forwarded-For``) are intentionally **not** trusted because a verified,
    guaranteed edge-overwrite contract is not assumed here.

    LIMITATION: Behind a reverse proxy such as Render, multiple visitors may
    share the proxy's peer IP address and therefore share one rate-limit bucket.
    """

    client = scope.get("client")
    if client and isinstance(client[0], str):
        parsed = _parse_ip(client[0])
        if parsed is not None:
            return parsed

    return "unknown"


async def _send_json_error(
    send: Send,
    status_code: int,
    detail: str,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> None:
    body = json.dumps({"detail": detail}).encode("utf-8")
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": headers,
        }
    )
    await send({"type": "http.response.body", "body": body})


SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
)


class SecurityHeadersMiddleware:
    """Pure ASGI middleware that appends standard HTTP security headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {key.lower() for key, _ in headers}
                for key, value in SECURITY_HEADERS:
                    if key not in existing:
                        headers.append((key, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class PublicApiSafeguardsMiddleware:
    """Pure ASGI middleware enforcing body size, POST rate limit, and reset cooldown.

    Single-worker / in-memory protection only (not distributed).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int = MAX_BODY_BYTES,
        post_rate_limit: int = POST_RATE_LIMIT,
        post_window_seconds: float = POST_RATE_WINDOW_SECONDS,
        reset_cooldown_seconds: float = RESET_COOLDOWN_SECONDS,
        max_tracked_clients: int = MAX_TRACKED_CLIENTS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.post_rate_limit = post_rate_limit
        self.post_window_seconds = post_window_seconds
        self.reset_cooldown_seconds = reset_cooldown_seconds
        self.max_tracked_clients = max_tracked_clients
        self._clock = clock
        self._post_hits: dict[str, deque[float]] = {}
        self._last_reset: dict[str, float] = {}

    def _cleanup_post_hits(self, now: float) -> None:
        cutoff = now - self.post_window_seconds
        expired = [
            key
            for key, hits in self._post_hits.items()
            if not hits or hits[-1] <= cutoff
        ]
        for key in expired:
            del self._post_hits[key]

        if len(self._post_hits) > self.max_tracked_clients:
            oldest = sorted(
                self._post_hits.items(),
                key=lambda item: item[1][-1] if item[1] else 0.0,
            )
            excess = len(self._post_hits) - self.max_tracked_clients
            for key, _ in oldest[:excess]:
                del self._post_hits[key]

    def _cleanup_resets(self, now: float) -> None:
        cutoff = now - self.reset_cooldown_seconds
        expired = [
            key
            for key, ts in self._last_reset.items()
            if ts <= cutoff
        ]
        for key in expired:
            del self._last_reset[key]

        if len(self._last_reset) > self.max_tracked_clients:
            oldest = sorted(self._last_reset.items(), key=lambda item: item[1])
            excess = len(self._last_reset) - self.max_tracked_clients
            for key, _ in oldest[:excess]:
                del self._last_reset[key]

    def _check_reset_cooldown(self, client_ip: str, now: float) -> int | None:
        self._cleanup_resets(now)
        last = self._last_reset.get(client_ip)
        if last is not None:
            elapsed = now - last
            if elapsed < self.reset_cooldown_seconds:
                return max(1, math.ceil(self.reset_cooldown_seconds - elapsed))
        self._last_reset[client_ip] = now
        return None

    def _check_post_rate_limit(self, client_ip: str, now: float) -> int | None:
        self._cleanup_post_hits(now)
        cutoff = now - self.post_window_seconds
        hits = self._post_hits.setdefault(client_ip, deque())
        while hits and hits[0] <= cutoff:
            hits.popleft()

        if len(hits) >= self.post_rate_limit:
            retry_after = self.post_window_seconds - (now - hits[0])
            return max(1, math.ceil(retry_after))

        hits.append(now)
        return None

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        if method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if method == "POST":
            now = self._clock()
            client_ip = extract_client_ip(scope)

            retry_after = self._check_post_rate_limit(client_ip, now)
            if retry_after is not None:
                await _send_json_error(
                    send,
                    429,
                    "Too many requests. Please slow down.",
                    [(b"retry-after", str(retry_after).encode("ascii"))],
                )
                return

            if path == RESET_PATH:
                reset_retry = self._check_reset_cooldown(client_ip, now)
                if reset_retry is not None:
                    await _send_json_error(
                        send,
                        429,
                        "Reset cooldown active. Please wait before resetting again.",
                        [(b"retry-after", str(reset_retry).encode("ascii"))],
                    )
                    return

        headers = scope.get("headers") or []
        content_length_values = _get_headers(headers, b"content-length")
        if content_length_values:
            if len(content_length_values) > 1:
                await _send_json_error(
                    send,
                    400,
                    "Multiple Content-Length headers are not allowed.",
                )
                return
            try:
                content_length = int(content_length_values[0].strip())
            except ValueError:
                await _send_json_error(
                    send,
                    400,
                    "Invalid Content-Length header.",
                )
                return
            if content_length < 0:
                await _send_json_error(
                    send,
                    400,
                    "Invalid Content-Length header.",
                )
                return
            if content_length > self.max_body_bytes:
                await _send_json_error(
                    send,
                    413,
                    "Request body too large.",
                )
                return

        if method in ("POST", "PUT", "PATCH"):
            buffered_chunks: list[bytes] = []
            total_bytes = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body = message.get("body", b"")
                total_bytes += len(body)
                if total_bytes > self.max_body_bytes:
                    await _send_json_error(
                        send,
                        413,
                        "Request body too large.",
                    )
                    return
                if body:
                    buffered_chunks.append(body)
                if not message.get("more_body", False):
                    break

            full_body = b"".join(buffered_chunks)
            sent = False

            async def replay_receive() -> Message:
                nonlocal sent
                if not sent:
                    sent = True
                    return {
                        "type": "http.request",
                        "body": full_body,
                        "more_body": False,
                    }
                return {"type": "http.disconnect"}

            await self.app(scope, replay_receive, send)
            return

        await self.app(scope, receive, send)
