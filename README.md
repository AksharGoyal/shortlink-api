# shortlink-api

[![Lint](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml)
[![Test](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2FAksharGoyal%2Fshortlink-api%2Fmain%2Fpyproject.toml)](pyproject.toml)
[![License: MIT](https://img.shields.io/github/license/AksharGoyal/shortlink-api)](LICENSE)
[![Release](https://img.shields.io/github/v/release/AksharGoyal/shortlink-api)](https://github.com/AksharGoyal/shortlink-api/releases)
[![API](https://img.shields.io/website?url=https%3A%2F%2Fshortlink-api.fastapicloud.dev%2Fdocs&label=api)](https://shortlink-api.fastapicloud.dev/docs)
[![Project Status: Active](https://www.repostatus.org/badges/latest/active.svg)](https://www.repostatus.org/#active)

A small URL shortener API built with FastAPI. It is a learning project that grows one feature at a time, covering REST design, validation, testing, CI and Postgres storage.

## Status

Version `0.5.0`, live at https://shortlink-api.fastapicloud.dev (interactive docs at [`/docs`](https://shortlink-api.fastapicloud.dev/docs)). Links are stored in Postgres when `DATABASE_URL` is set (see [Database](#database)). Without it, the app refuses to start, unless you set `STORAGE=memory` to keep links **in memory** for local development (they are lost whenever the server restarts). Versioned routes (`/v1`) are planned but not built yet. See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer.

```bash
uv sync
STORAGE=memory uv run fastapi dev src/shortlink_api/main.py
```

`STORAGE=memory` runs the app without a database, keeping links in memory. To use Postgres instead, see [Database](#database).

The API answers at `http://127.0.0.1:8000`, and interactive docs are at `http://127.0.0.1:8000/docs`.

## Endpoints

| Method | Path | Does | Success |
|---|---|---|---|
| `GET` | `/health` | Reports that the service is up | `200` |
| `POST` | `/links` | Creates a short link from `{"url": "..."}` (`http` or `https`, at most 2048 characters) | `201` |
| `GET` | `/links` | **Admin.** Lists links, paginated with `limit` (1–100, default 20) and `offset` | `200` |
| `DELETE` | `/links/{code}` | **Admin.** Deletes a link | `204` |
| `GET` | `/{code}` | Redirects to the original URL | `302` |

Invalid input returns `422`. An unknown code returns `404` with `{"detail": "Link not found"}`. In the unlikely case that no free code is found, `POST /links` returns `503`. Posting the same URL twice creates two separate links, each with its own code.

`POST /links` is rate limited to 10 requests per minute per client. The 11th request in the same minute returns `429` with a `Retry-After` header giving the seconds until the next minute. Clients are told apart by the `CF-Connecting-IP` header that Cloudflare sets, not by `X-Forwarded-For`, which clients can fake; IPv6 clients are counted per `/64` block. Counts are kept in the `rate_limits` table, and each request deletes the counts of past minutes. Following links and the admin routes are not limited.

Admin routes need an `X-API-Key` header that matches the server's `ADMIN_API_KEY` environment variable. A missing or wrong key returns `401`, and so does every request when `ADMIN_API_KEY` is not set. Generate a key with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`.

### Example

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

CI runs the same checks on every pull request, in two workflows (`Lint` and `Test`), and `main` only accepts changes that pass them.

## Database

When `DATABASE_URL` is set, the app stores links in Postgres and they survive restarts. Without it, the app only starts with `STORAGE=memory`, which keeps links in memory until the server stops. Production uses Postgres; locally, Postgres in Docker is only for the tests and for trying migrations:

```bash
docker compose up -d                                 # start Postgres on localhost:5433
cp .env.example .env                                 # local connection settings
uv run --env-file .env alembic upgrade head          # try migrations on the test database
uv run --env-file .env pytest                        # run all tests, Postgres included
```

Without `--env-file .env`, the Postgres tests are skipped locally. CI always runs them. The tests undo their changes, so the test database stays empty between runs.

On its first start, Postgres creates the `shortlink_test` database and runs the scripts in `db/init/`, which create the `shortlink_migrator` and `shortlink_app` roles. They run only on an empty volume. After changing them, recreate the volume with `docker compose down -v` (this deletes your local data).

Migrations connect through `MIGRATION_DATABASE_URL`, separate from the app's `DATABASE_URL`, so they can run as the role that owns the tables. Migrations grant `shortlink_app` only what it uses: `SELECT`, `INSERT` and `DELETE` on `links`, and `SELECT`, `INSERT`, `UPDATE` and `DELETE` on `rate_limits`.

## Glossary

New to any of the terms above? See [docs/glossary](docs/glossary/README.md).

## License

See [LICENSE](LICENSE).
