import secrets
import string

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

app = FastAPI()

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
MAX_ATTEMPTS = 10
RESERVED_CODES = {"health", "links", "docs", "redoc", "openapi.json"}
links: dict[str, str] = {}


class LinkCreate(BaseModel):
    url: HttpUrl


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


@app.post("/links", status_code=201)
def create_link(payload: LinkCreate) -> dict[str, str]:
    for _ in range(MAX_ATTEMPTS):
        code = generate_code()
        if code not in RESERVED_CODES and code not in links:
            links[code] = str(payload.url)
            return {"code": code, "url": links[code]}
    raise HTTPException(status_code=503, detail="Could not generate a unique code")


@app.get("/links")
def list_links(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    items = list(links.items())[offset : offset + limit]
    return {
        "items": [{"code": code, "url": url} for code, url in items],
        "total": len(links),
    }


@app.delete("/links/{code}", status_code=204)
def delete_link(code: str) -> None:
    if code not in links:
        raise HTTPException(status_code=404, detail="Link not found")
    del links[code]


@app.get("/{code}")
def redirect(code: str) -> RedirectResponse:
    url = links.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(url, status_code=302)
