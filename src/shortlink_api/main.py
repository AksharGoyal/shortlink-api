import secrets
import string
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

from shortlink_api.repository import InMemoryLinkRepository, LinkRepository

app = FastAPI()

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
MAX_ATTEMPTS = 10
RESERVED_CODES = {"health", "links", "docs", "redoc", "openapi.json"}


_repo = InMemoryLinkRepository()


def get_repo() -> LinkRepository:
    return _repo


Repo = Annotated[LinkRepository, Depends(get_repo)]


class LinkCreate(BaseModel):
    url: HttpUrl


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


@app.post("/links", status_code=201)
def create_link(payload: LinkCreate, repo: Repo) -> dict[str, str]:
    url = str(payload.url)
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        if code not in RESERVED_CODES and repo.get(code) is None:
            repo.add(code, url)
            return {"code": code, "url": url}
    raise HTTPException(status_code=503, detail="Could not generate a unique code")


@app.get("/links")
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


@app.delete("/links/{code}", status_code=204)
def delete_link(code: str, repo: Repo) -> None:
    if not repo.delete(code):
        raise HTTPException(status_code=404, detail="Link not found")


@app.get("/{code}")
def redirect(code: str, repo: Repo) -> RedirectResponse:
    url = repo.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(url, status_code=302)
