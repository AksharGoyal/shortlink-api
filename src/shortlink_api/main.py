"""The API: creates short links and redirects visitors to the long ones."""

import logging
import os
from collections.abc import AsyncGenerator, Iterator, Mapping
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from http import HTTPStatus
from importlib.metadata import version
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg import OperationalError
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, HttpUrl, UrlConstraints
from starlette.exceptions import HTTPException as StarletteHTTPException

from shortlink_api.auth import require_admin
from shortlink_api.codes import (
    MAX_ATTEMPTS,
    RESERVED_CODES,
    generate_code,
    is_valid_code,
)
from shortlink_api.logs import RequestLogMiddleware, log_event
from shortlink_api.ratelimit import (
    LIMIT,
    client_key,
    retry_after,
    utc_now,
    window_start,
)
from shortlink_api.repository import (
    InMemoryLinkRepository,
    LinkRepository,
    PostgresLinkRepository,
)

APP_VERSION = version("shortlink-api")

MAX_URL_LENGTH = 2048  # matches the CHECK in the links table
MAX_OFFSET = 2**63 - 1  # the largest number Postgres accepts
PURGE_AFTER = timedelta(days=30)

CONNECT_TIMEOUT = 10  # seconds, for opening one connection
POOL_TIMEOUT = 10.0  # seconds a request waits for a free connection
# Waiting requests each hold one of the server's 40 threads, and a request that has
# a connection needs a thread to finish. Without a limit, a burst takes them all.
MAX_WAITING = 20
QUERY_TIMEOUT = "5s"
DATABASE_RETRY_AFTER = 5  # seconds

# the only site whose pages may call the API from a browser
WEB_ORIGIN = os.environ.get("WEB_ORIGIN", "https://akshargoyal.github.io")


class LinkCreate(BaseModel):
    url: Annotated[HttpUrl, UrlConstraints(max_length=MAX_URL_LENGTH)]
    expires_in_days: int = Field(default=7, ge=1, le=365)


class LinkOut(BaseModel):
    code: str
    url: str
    expires_at: str


class LinkPage(BaseModel):
    items: list[LinkOut]
    total: int


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    errors: list[dict[str, str | int]] | None = Field(
        default=None, description="Invalid fields; only on 422"
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Keep a pool of database connections open for as long as the API runs.

    Without DATABASE_URL, refuse to start unless STORAGE is "memory".
    """
    url = os.environ.get("DATABASE_URL")
    if url is None:
        if os.environ.get("STORAGE") != "memory":
            raise RuntimeError(
                "DATABASE_URL is not set. Set it, or set STORAGE=memory "
                "for local development."
            )
        app.state.pool = None
        yield
        return
    with ConnectionPool(
        url,
        min_size=1,
        max_size=5,
        timeout=POOL_TIMEOUT,
        max_waiting=MAX_WAITING,
        check=ConnectionPool.check_connection,
        kwargs={"connect_timeout": CONNECT_TIMEOUT},
    ) as pool:
        app.state.pool = pool
        yield


app = FastAPI(version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[WEB_ORIGIN],
    allow_methods=["POST"],
    expose_headers=["Retry-After"],
)
app.add_middleware(RequestLogMiddleware)  # last, so it sees every response

_memory_repo = InMemoryLinkRepository()


def get_repo(request: Request) -> Iterator[LinkRepository]:
    """Give one request its storage, and save its changes when the route returns.

    If the route raises an error, its changes are undone instead.
    """
    pool = request.app.state.pool
    if pool is None:
        yield _memory_repo
        return
    with pool.connection() as conn:
        # "true": only for this transaction, as Neon's pooler shares connections
        conn.execute(
            "SELECT set_config('statement_timeout', %s, true)", (QUERY_TIMEOUT,)
        )
        yield PostgresLinkRepository(conn)


Repo = Annotated[LinkRepository, Depends(get_repo, scope="function")]
Now = Annotated[datetime, Depends(utc_now)]


def rate_limit(request: Request, repo: Repo, now: Now) -> None:
    """Count this request, and refuse it with a 429 if the client is over the limit."""
    window = window_start(now)
    repo.purge_rate_limits(window)
    if repo.hit(client_key(request), window) > LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {LIMIT} requests per minute",
            headers={"Retry-After": str(retry_after(now))},
        )


def problem(
    status: int,
    detail: str | None = None,
    headers: Mapping[str, str] | None = None,
    **extra: object,
) -> JSONResponse:
    """Return an error response in the Problem Details format (RFC 9457).

    Any extra arguments become extra fields in the body.

    Preconditions:
        - status is a standard HTTP status code

    >>> problem(404).body
    b'{"type":"about:blank","title":"Not Found","status":404}'
    """
    body: dict[str, object] = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
    }
    if detail is not None:
        body["detail"] = detail
    body.update(extra)
    return JSONResponse(
        body,
        status_code=status,
        headers=headers,
        media_type="application/problem+json",
    )


def error_docs(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Return what the API docs should say about these error responses.

    >>> docs = error_docs(404, 429)
    >>> [docs[status]["description"] for status in docs]
    ['Not Found', 'Too Many Requests']
    """
    # not {"model": Problem}: FastAPI would document it as application/json
    content = {"application/problem+json": {"schema": Problem.model_json_schema()}}
    return {
        status: {"description": HTTPStatus(status).phrase, "content": content}
        for status in statuses
    }


@app.exception_handler(StarletteHTTPException)
def http_problem(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Answer an HTTP error, such as a 404, in the Problem Details format."""
    return problem(exc.status_code, exc.detail, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def validation_problem(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Answer invalid input with a 422 that names each wrong field."""
    errors = [
        {"field": error["loc"][-1], "message": error["msg"]} for error in exc.errors()
    ]
    return problem(422, errors=errors)


@app.exception_handler(OperationalError)
def database_problem(request: Request, exc: OperationalError) -> JSONResponse:
    """Answer a 503 when the database is down, too slow or has too many waiting."""
    log_event(
        "database_unavailable",
        logging.ERROR,
        error=type(exc).__name__,
        message=str(exc),
    )
    return problem(
        503,
        "The database is unavailable, try again shortly",
        headers={"Retry-After": str(DATABASE_RETRY_AFTER)},
    )


@app.exception_handler(Exception)
def crash_problem(request: Request, exc: Exception) -> JSONResponse:
    """Answer an unexpected error with a plain 500."""
    return problem(500)  # never echo exc: it may contain internals


@app.get("/health")
@app.head("/health", include_in_schema=False)
def health_check() -> dict[str, str]:
    """Say that the API is running, and which version it is."""
    return {"status": "ok", "version": APP_VERSION}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Send visitors of the bare address to the docs."""
    return RedirectResponse(url="/docs")


v1 = APIRouter(prefix="/v1")


@v1.post(
    "/links",
    status_code=201,
    dependencies=[Depends(rate_limit)],
    responses=error_docs(422, 429, 503),
)
def create_link(payload: LinkCreate, repo: Repo, now: Now) -> LinkOut:
    """Create a short link that works until it expires.

    Each client can send 10 requests a minute.
    """
    repo.purge_expired(now - PURGE_AFTER)
    url = str(payload.url)
    expires_at = now + timedelta(days=payload.expires_in_days)
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        if code not in RESERVED_CODES and repo.add(code, url, expires_at):
            return LinkOut(code=code, url=url, expires_at=expires_at.isoformat())
    raise HTTPException(status_code=503, detail="Could not generate a unique code")


@v1.get(
    "/links",
    dependencies=[Depends(require_admin)],
    responses=error_docs(401, 422, 503),
)
def list_links(
    repo: Repo,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
) -> LinkPage:
    """List links, oldest first, including recently expired ones. Admin only."""
    items = repo.list_links(limit, offset)
    return LinkPage(
        items=[
            LinkOut(code=code, url=link.url, expires_at=link.expires_at.isoformat())
            for code, link in items
        ],
        total=repo.count(),
    )


@v1.delete(
    "/links/{code}",
    status_code=204,
    dependencies=[Depends(require_admin)],
    responses=error_docs(401, 404, 422, 503),
)
def delete_link(code: str, repo: Repo) -> None:
    """Delete a link, so its code stops working. Admin only."""
    if not repo.delete(code):
        raise HTTPException(status_code=404, detail="Link not found")


app.include_router(v1)  # after the routes above: it copies them, later ones are missed


@app.get("/{code}", responses=error_docs(404, 410, 422, 503))
@app.head("/{code}", include_in_schema=False)
def redirect(code: str, repo: Repo, now: Now) -> RedirectResponse:
    """Send the visitor to the link's address.

    An expired link answers 410, and later 404 once it has been removed.
    """
    link = repo.get(code) if is_valid_code(code) else None
    if link is None:
        raise HTTPException(status_code=404, detail="Link not found")
    if link.expires_at <= now:
        raise HTTPException(status_code=410, detail="Link expired")
    return RedirectResponse(link.url, status_code=302)
