"""Structured logs: one line of JSON for each request or problem."""

import json
import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("shortlink_api")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False  # or the server's own logging could print each line twice


def log_event(event: str, level: int = logging.INFO, **fields: object) -> None:
    """Log one named event as a line of JSON, with each value in its own field.

    Preconditions:
        - every field can be written as JSON
        - no field holds a client address, a key or a link's URL
    """
    logger.log(level, json.dumps({"event": event, **fields}))


class RequestLogMiddleware:
    """Logs the method, route, status and duration of every request.

    It logs the route's pattern, such as `/{code}`, not the path that was asked
    for, so requests can be grouped and the log doesn't show who followed what.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        status = 500  # what the client gets if the app crashes before answering
        start = time.perf_counter()

        async def send_and_note_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_status)
        finally:
            log_event(
                "request",
                method=scope["method"],
                route=getattr(scope.get("route"), "path", None),
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )
