# shortlink-api

[![Lint](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/lint.yml)
[![Test](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml/badge.svg?branch=main&event=push)](https://github.com/AksharGoyal/shortlink-api/actions/workflows/test.yml)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2FAksharGoyal%2Fshortlink-api%2Fmain%2Fpyproject.toml)](pyproject.toml)
[![License: MIT](https://img.shields.io/github/license/AksharGoyal/shortlink-api)](LICENSE)
[![Release](https://img.shields.io/github/v/release/AksharGoyal/shortlink-api)](https://github.com/AksharGoyal/shortlink-api/releases)
[![API](https://img.shields.io/website?url=https%3A%2F%2Fshortlink-api.fastapicloud.dev%2Fhealth&label=api)](https://shortlink-api.fastapicloud.dev/docs)
[![Project Status: Active](https://www.repostatus.org/badges/latest/active.svg)](https://www.repostatus.org/#active)

A small URL shortener API built with FastAPI. It is a learning project that grows one feature at a time, covering REST design, validation, testing, CI and Postgres storage.

## Status

Version `1.1.0`, live at https://shortlink-api.fastapicloud.dev (interactive docs at [`/docs`](https://shortlink-api.fastapicloud.dev/docs)). Links are stored in Postgres when `DATABASE_URL` is set (see [Database](#database)). Without it, the app refuses to start, unless you set `STORAGE=memory` to keep links **in memory** for local development (they are lost whenever the server restarts). The API lives under `/v1`; short links, `/health` and the docs stay at the root. See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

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
| `GET`, `HEAD` | `/health` | Reports that the service is up, and which version is running | `200` |
| `POST` | `/v1/links` | Creates a short link from `{"url": "...", "expires_in_days": 7}` (`http` or `https`, at most 2048 characters; expiry optional, 1–365 days, default 7) | `201` |
| `GET` | `/v1/links` | **Admin.** Lists links with their `expires_at`, expired ones included until they're deleted; paginated with `limit` (1–100, default 20) and `offset` | `200` |
| `DELETE` | `/v1/links/{code}` | **Admin.** Deletes a link | `204` |
| `GET` | `/{code}` | Redirects to the original URL, until the link expires | `302` |

Invalid input returns `422`. An unknown code returns `404` with the detail `Link not found`. In the unlikely case that no free code is found, `POST /v1/links` returns `503`. Any route that uses the database returns `503` with a `Retry-After` header when the database is down, too slow or has too many requests waiting (see [Limits](#limits)). Posting the same URL twice creates two separate links, each with its own code.

Every error uses the standard [Problem Details](https://www.rfc-editor.org/rfc/rfc9457) format, with `content-type: application/problem+json`:

```json
{"type": "about:blank", "title": "Gone", "status": 410, "detail": "Link expired"}
```

A `422` lists what was wrong with the input instead of a `detail`: `"errors": [{"field": "url", "message": "..."}]`.

Every link expires, 7 days after it's created unless you set `expires_in_days`. Following an expired link returns `410` with the detail `Link expired`. Expired links are kept for 30 more days, then deleted; after that their code returns `404` and may be given to a new link. The clean-up runs whenever a link is created, so no scheduled job is needed.

`POST /v1/links` is rate limited to 10 requests per minute per client. The 11th request in the same minute returns `429` with a `Retry-After` header giving the seconds until the next minute. Clients are told apart by the `CF-Connecting-IP` header that Cloudflare sets, not by `X-Forwarded-For`, which clients can fake; IPv6 clients are counted per `/64` block. Counts are kept in the `rate_limits` table, and each request deletes the counts of past minutes. Following links and the admin routes are not limited.

Admin routes need an `X-API-Key` header that matches the server's `ADMIN_API_KEY` environment variable. A missing or wrong key returns `401`, and so does every request when `ADMIN_API_KEY` is not set. Generate a key with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`.

Web pages on `https://akshargoyal.github.io` may create links from the visitor's browser; browsers block pages on other sites. To allow a different site, such as a page you're testing locally, set `WEB_ORIGIN` to its origin, without a trailing slash: `WEB_ORIGIN=http://localhost:8000`. This rule (CORS) only applies to web pages, so it isn't access control: other clients, such as `curl`, can call the API as before.

### Example

Create a link:

```bash
curl -X POST http://127.0.0.1:8000/v1/links \
  -H "content-type: application/json" \
  -d '{"url": "https://example.com"}'
```

```json
{"code": "vDmrLs", "url": "https://example.com/", "expires_at": "2026-12-20T10:00:00.123456+00:00"}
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

Every public function needs a docstring: what it does, then any preconditions, then `>>>` examples where they can run without a database. `pytest` runs those examples as tests, and Ruff reports a missing docstring. Docstrings on public routes also appear in [`/docs`](https://shortlink-api.fastapicloud.dev/docs), so write those for people using the API.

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

On its first start, Postgres creates the `shortlink_test` database and runs the scripts in `db/init/`, which create the `shortlink_migrator`, `shortlink_app` and `shortlink_backup` roles. They run only on an empty volume. After changing them, recreate the volume with `docker compose down -v` (this deletes your local data).

Migrations connect through `MIGRATION_DATABASE_URL`, separate from the app's `DATABASE_URL`, so they can run as the role that owns the tables. Migrations grant `shortlink_app` only what it uses: `SELECT`, `INSERT` and `DELETE` on `links` (deleting is also how expired links are cleaned up), and `SELECT`, `INSERT`, `UPDATE` and `DELETE` on `rate_limits`. `shortlink_backup` can read every table, including ones added later, and change nothing.

### Limits

Nothing waits for the database forever, so a slow database can't freeze the app:

| What | Limit |
|---|---|
| Opening a connection | 10 seconds |
| Waiting for one of the 5 shared connections | 10 seconds, and at most 20 requests at once; the next one gets a `503` straight away |
| One query | 5 seconds |
| A migration waiting for a table that's in use | 5 seconds, then the deploy stops and nothing has changed |

## Logs

The app logs each request as one line of JSON, so you can filter, count and group them:

```json
{"event": "request", "method": "GET", "route": "/{code}", "status": 302, "duration_ms": 12.4}
```

`route` is the route's pattern, not the address that was asked for, and it's `null` for the docs and unknown paths. When the database can't be used, a `database_unavailable` event says why. These lines never contain client addresses or link URLs; the web server's own access log is separate.

## Deploying

Production runs on FastAPI Cloud with Neon Postgres. Releasing deploys it: pushing a version tag such as `v0.7.0` runs the [Deploy workflow](.github/workflows/deploy.yml), which

1. checks that the tagged commit is on `main`, so only reviewed code that passed CI is deployed, that the tag matches the version in `pyproject.toml`, and that `CHANGELOG.md` has a section for it,
2. runs the migrations on Neon (`alembic upgrade head`),
3. deploys with `fastapi deploy`,
4. waits until `/health` reports the new version, and fails if it doesn't within a few minutes.
5. creates the GitHub release, using that CHANGELOG section as the release notes.

After the release PR is merged, sign and push the tag from an up-to-date `main`:

```bash
git tag -s vX.Y.Z -m "vX.Y.Z"
git push origin vX.Y.Z
```

Migrations always come before the deploy, and each one must keep the code that's already running working, because the old version serves requests until the new one is live.

The workflow reads its settings from the `production` environment in the repository's GitHub settings, so no other workflow can see them:

| Name | Kind | What it is |
|---|---|---|
| `MIGRATION_DATABASE_URL` | secret | Neon's *direct* connection string (not the pooled one) for the `shortlink_migrator` role |
| `FASTAPI_CLOUD_TOKEN` | secret | a deploy token for this app, from `fastapi cloud tokens create`; it expires after a year |
| `FASTAPI_CLOUD_APP_ID` | variable | the app's ID on FastAPI Cloud |

To deploy by hand instead, for example if the workflow is down, run the same steps from an up-to-date `main`. `read -s` keeps the connection string off the screen and out of your shell history:

```bash
read -s M && MIGRATION_DATABASE_URL="$M" uv run alembic upgrade head; unset M
uv run fastapi deploy
```

## Backups

Every Monday the [Backup workflow](.github/workflows/backup.yml) copies the production database with `pg_dump`, encrypts the copy with [`age`](https://github.com/FiloSottile/age), and keeps it for 90 days as an artifact of the workflow run. To make one now, run `gh workflow run backup.yml`.

- **Encryption:** the repository is public, so anyone signed in to GitHub can download the artifacts. The workflow only has the [public key](.github/backup-public-key.txt), which can encrypt but not decrypt. The private key is kept outside GitHub; without it the backups can't be read.
- **Left out:** the rows of `rate_limits`. They hold client IP addresses and are useless after a minute.
- **Setting:** the `backup` environment has one secret, `BACKUP_DATABASE_URL`: Neon's *direct* connection string for the read-only `shortlink_backup` role.
- **Pauses:** GitHub turns off scheduled workflows in a public repository after 60 days without activity. Turn it back on from the Actions tab.

### Restoring

Try Neon's own point-in-time restore first: it is quicker and loses less data. Use a backup when the problem is older than Neon's restore window, or the Neon project is gone. Anything created after the backup is lost.

Restore into a new, empty database, never over the live one:

1. In Neon, create a database owned by `shortlink_migrator`. In a new Neon project, first create the `shortlink_migrator`, `shortlink_app` and `shortlink_backup` roles, because a backup doesn't include roles.
2. Find the run to restore and download its backup (needs `age` 1.3 or newer for the next step):

   ```bash
   gh run list --workflow backup.yml
   gh run download RUN_ID -n database-backup -D ~/Downloads/shortlink-restore
   ```

3. Paste the private key, then the new database's direct connection string for `shortlink_migrator`. Check that the last command prints the **new** database's name:

   ```bash
   read -s K
   read -s R
   psql "$R" -c 'SELECT current_database(), current_user'
   ```

4. Decrypt and restore, without saving the readable data to disk:

   ```bash
   age -d -i <(printf '%s\n' "$K") ~/Downloads/shortlink-restore/*.dump.age | docker run --rm -i postgres:18 pg_restore --no-owner -d "$R"
   ```

   Two errors about default privileges for `cloud_admin` are expected: that role is internal to Neon.

5. Check the data, the table owners and the permissions. `seq` must not be lower than `max_id`, or new links would reuse existing ids:

   ```bash
   psql "$R" -c 'SELECT (SELECT count(*) FROM links) AS links, (SELECT max(id) FROM links) AS max_id, (SELECT last_value FROM links_id_seq) AS seq, (SELECT version_num FROM alembic_version) AS migration' -c '\dt' -c '\dp'
   unset K R
   ```

6. Point `DATABASE_URL` (FastAPI Cloud), `MIGRATION_DATABASE_URL` and `BACKUP_DATABASE_URL` (GitHub environments) at the new database, then redeploy.

Steps 1 to 5 were last practiced on 2026-12-24. Practice them again after changing the backup workflow or the database roles.

## Glossary

New to any of the terms above? See [docs/glossary](docs/glossary/README.md).

## License

See [LICENSE](LICENSE).
