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
PURGE_AFTER = timedelta(days=30)

# the only site whose pages may call the API from a browser
WEB_ORIGIN = os.environ.get("WEB_ORIGIN", "https://akshargoyal.github.io")


class LinkCreate(BaseModel):
    url: Annotated[HttpUrl, UrlConstraints(max_length=MAX_URL_LENGTH)]
    expires_in_days: int = Field(default=7, ge=1, le=365)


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
        url, min_size=1, max_size=5, check=ConnectionPool.check_connection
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

_memory_repo = InMemoryLinkRepository()


def get_repo(request: Request) -> Iterator[LinkRepository]:
    pool = request.app.state.pool
    if pool is None:
        yield _memory_repo
        return
    with pool.connection() as conn:
        yield PostgresLinkRepository(conn)


Repo = Annotated[LinkRepository, Depends(get_repo, scope="function")]
Now = Annotated[datetime, Depends(utc_now)]


def rate_limit(request: Request, repo: Repo, now: Now) -> None:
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
    # not {"model": Problem}: FastAPI would document it as application/json
    content = {"application/problem+json": {"schema": Problem.model_json_schema()}}
    return {
        status: {"description": HTTPStatus(status).phrase, "content": content}
        for status in statuses
    }


@app.exception_handler(StarletteHTTPException)
def http_problem(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem(exc.status_code, exc.detail, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def validation_problem(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {"field": error["loc"][-1], "message": error["msg"]} for error in exc.errors()
    ]
    return problem(422, errors=errors)


@app.exception_handler(Exception)
def crash_problem(request: Request, exc: Exception) -> JSONResponse:
    return problem(500)  # never echo exc: it may contain internals


@app.get("/health")
@app.head("/health", include_in_schema=False)
def health_check() -> dict[str, str]:
    return {"status": "ok", "version": APP_VERSION}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


v1 = APIRouter(prefix="/v1")


@v1.post(
    "/links",
    status_code=201,
    dependencies=[Depends(rate_limit)],
    responses=error_docs(422, 429, 503),
)
def create_link(payload: LinkCreate, repo: Repo, now: Now) -> dict[str, str]:
    repo.purge_expired(now - PURGE_AFTER)
    url = str(payload.url)
    expires_at = now + timedelta(days=payload.expires_in_days)
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        if code not in RESERVED_CODES and repo.add(code, url, expires_at):
            return {"code": code, "url": url, "expires_at": expires_at.isoformat()}
    raise HTTPException(status_code=503, detail="Could not generate a unique code")


@v1.get("/links", dependencies=[Depends(require_admin)], responses=error_docs(401, 422))
def list_links(
    repo: Repo,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    items = repo.list_links(limit, offset)
    return {
        "items": [
            {"code": code, "url": link.url, "expires_at": link.expires_at.isoformat()}
            for code, link in items
        ],
        "total": repo.count(),
    }


@v1.delete(
    "/links/{code}",
    status_code=204,
    dependencies=[Depends(require_admin)],
    responses=error_docs(401, 404, 422),
)
def delete_link(code: str, repo: Repo) -> None:
    if not repo.delete(code):
        raise HTTPException(status_code=404, detail="Link not found")


app.include_router(v1)  # after the routes above: it copies them, later ones are missed


@app.get("/{code}", responses=error_docs(404, 410, 422))
@app.head("/{code}", include_in_schema=False)
def redirect(code: str, repo: Repo, now: Now) -> RedirectResponse:
    link = repo.get(code) if is_valid_code(code) else None
    if link is None:
        raise HTTPException(status_code=404, detail="Link not found")
    if link.expires_at <= now:
        raise HTTPException(status_code=410, detail="Link expired")
    return RedirectResponse(link.url, status_code=302)
