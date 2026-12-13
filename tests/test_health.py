import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).parent.parent / "pyproject.toml"
VERSION = tomllib.loads(PYPROJECT.read_text())["project"]["version"]


def test_health_returns_ok_and_version(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": VERSION}


def test_health_answers_head(client):
    assert client.head("/health").status_code == 200


def test_docs_show_version(client):
    assert client.get("/openapi.json").json()["info"]["version"] == VERSION
