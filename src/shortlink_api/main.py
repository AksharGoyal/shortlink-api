import secrets
import string

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

app = FastAPI()

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
links: dict[str, str] = {}


class LinkCreate(BaseModel):
    url: HttpUrl


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/links", status_code=201)
def create_link(payload: LinkCreate) -> dict[str, str]:
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    # TODO: handle collision
    links[code] = str(payload.url)
    return {"code": code, "url": links[code]}


@app.get("/{code}")
def redirect(code: str) -> RedirectResponse:
    url = links.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(url, status_code=302)
