# shortlink-api

[![Lint](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml)
[![Test](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2FAksharGoyal%2Fshortlink-api%2Fmain%2Fpyproject.toml)](pyproject.toml)
[![License: MIT](https://img.shields.io/github/license/AksharGoyal/shortlink-api)](LICENSE)
[![Release](https://img.shields.io/github/v/release/AksharGoyal/shortlink-api)](https://github.com/AksharGoyal/shortlink-api/releases)
[![Project Status: WIP](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)

A small URL shortener API built with FastAPI. It is a learning project that grows one feature at a time, covering REST design, validation, testing and CI.

## Status

Version `0.1.0`. Links are stored **in memory**, so they are lost whenever the server restarts. Persistence, rate limiting and versioned routes (`/v1`) are planned but not built yet.

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer.

```bash
uv sync
uv run fastapi dev src/shortlink_api/main.py
```

The API answers at `http://127.0.0.1:8000`, and interactive docs are at `http://127.0.0.1:8000/docs`.

## Endpoints

| Method | Path | Does | Success |
|---|---|---|---|
| `GET` | `/health` | Reports that the service is up | `200` |
| `POST` | `/links` | Creates a short link from `{"url": "..."}` (`http` or `https`, at most 2048 characters) | `201` |
| `GET` | `/links` | Lists links, paginated with `limit` (1–100, default 20) and `offset` | `200` |
| `DELETE` | `/links/{code}` | Deletes a link | `204` |
| `GET` | `/{code}` | Redirects to the original URL | `302` |

Invalid input returns `422`. An unknown code returns `404` with `{"detail": "Link not found"}`. In the unlikely case that no free code is found, `POST /links` returns `503`. Posting the same URL twice creates two separate links, each with its own code.

See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Example

Create a link:

```bash
curl -X POST http://127.0.0.1:8000/links \
  -H "content-type: application/json" \
  -d '{"url": "https://example.com"}'
```

```json
{"code": "vDmrLs", "url": "https://example.com/"}
```

Follow it (your code will differ):

```bash
curl -i http://127.0.0.1:8000/vDmrLs
```

```
HTTP/1.1 302 Found
location: https://example.com/
```

## Development

```bash
uv run pytest
uv run ruff check --fix
uv run ruff format
uv run ty check
```

Install the pre-commit hooks once after cloning, so formatting and lint fixes run on every commit:

```bash
uv run pre-commit install
```

### Database

When `DATABASE_URL` is set, the app stores links in Postgres and they survive restarts. Without it, links live in memory and are lost when the server stops. Postgres runs in Docker:

```bash
docker compose up -d                                          # start Postgres on localhost:5433
cp .env.example .env                                          # local connection settings
docker compose exec db createdb -U shortlink shortlink_test   # once: a separate database for tests
uv run --env-file .env alembic upgrade head                   # create the tables in the dev database
uv run --env-file .env fastapi dev src/shortlink_api/main.py  # run the app against Postgres
uv run --env-file .env pytest                                 # run all tests, Postgres included
```

Without `--env-file .env`, the Postgres tests are skipped locally. CI always runs them.

CI runs the same checks on every pull request, and `main` only accepts changes that pass them.

## Glossary

New to any of the terms above? See [docs/glossary](docs/glossary/README.md).

## License

See [LICENSE](LICENSE).
