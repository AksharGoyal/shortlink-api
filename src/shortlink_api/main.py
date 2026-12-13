import os
import secrets
import string
from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.responses import RedirectResponse
from fastapi.security import APIKeyHeader
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, HttpUrl, UrlConstraints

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

MAX_URL_LENGTH = 2048  # matches the CHECK in the links table


class LinkCreate(BaseModel):
    url: Annotated[HttpUrl, UrlConstraints(max_length=MAX_URL_LENGTH)]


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


app = FastAPI(lifespan=lifespan)

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
MAX_ATTEMPTS = 10
RESERVED_CODES = {"health", "links", "docs", "redoc", "openapi.json"}


_memory_repo = InMemoryLinkRepository()


def get_repo(request: Request) -> Iterator[LinkRepository]:
    pool = request.app.state.pool
    if pool is None:
        yield _memory_repo
        return
    with pool.connection() as conn:
        yield PostgresLinkRepository(conn)


Repo = Annotated[LinkRepository, Depends(get_repo, scope="function")]


api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_admin(key: Annotated[str | None, Security(api_key_header)]) -> None:
    expected = os.environ.get("ADMIN_API_KEY")
    if (
        not expected
        or key is None
        or not secrets.compare_digest(key.encode(), expected.encode())
    ):  # refuse: no expected key, no key sent, or not equal (constant time)
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def rate_limit(
    request: Request, repo: Repo, now: Annotated[datetime, Depends(utc_now)]
) -> None:
    window = window_start(now)
    repo.purge_rate_limits(window)
    if repo.hit(client_key(request), window) > LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {LIMIT} requests per minute",
            headers={"Retry-After": str(retry_after(now))},
        )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


@app.post("/links", status_code=201, dependencies=[Depends(rate_limit)])
def create_link(payload: LinkCreate, repo: Repo) -> dict[str, str]:
    url = str(payload.url)
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        if code not in RESERVED_CODES and repo.add(code, url):
            return {"code": code, "url": url}
    raise HTTPException(status_code=503, detail="Could not generate a unique code")


@app.get("/links", dependencies=[Depends(require_admin)])
def list_links(
    repo: Repo,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    items = repo.list_links(limit, offset)
    return {
        "items": [{"code": code, "url": url} for code, url in items],
        "total": repo.count(),
    }


@app.delete("/links/{code}", status_code=204, dependencies=[Depends(require_admin)])
def delete_link(code: str, repo: Repo) -> None:
    if not repo.delete(code):
        raise HTTPException(status_code=404, detail="Link not found")


@app.get("/{code}")
def redirect(code: str, repo: Repo) -> RedirectResponse:
    url = repo.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(url, status_code=302)
