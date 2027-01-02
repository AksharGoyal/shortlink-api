# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.0] - 2027-01-02

### Added

- The API docs at `/docs` describe what each route does and what it returns.
- Each request is logged as one line of JSON with its route, status and duration.

### Changed

- When the database is down, too slow or overloaded, the API returns `503` with a `Retry-After` header instead of `500`.
- Opening a database connection, waiting for one, running a query and waiting for a lock in a migration all have a time limit.

### Fixed

- A burst of requests could freeze the whole app, `/health` included, until waiting requests timed out.
- `GET /v1/links` with an `offset` too big for Postgres returns `422` instead of `500`.

## [1.1.0] - 2026-12-25

### Added

- Web pages on `https://akshargoyal.github.io` can create links from the browser (CORS). Set `WEB_ORIGIN` to allow a different site.

## [1.0.0] - 2026-12-25

The first stable release. The API works as it did in 0.10.0.

### Changed

- The API is now stable: a change that breaks existing clients of the `/v1` routes or the short links will only come with a new major version, `2.0.0`.

## [0.10.0] - 2026-12-24

### Added

- Weekly encrypted backups of the production database, kept for 90 days, made through a new read-only database role, `shortlink_backup`. The role must exist before this version's migration runs.

## [0.9.0] - 2026-12-24

### Added

- `GET /v1/links` includes each link's `expires_at`, so admins can see which links have expired.
- `/docs` lists the errors each short-link route can return, in the Problem Details format.

## [0.8.2] - 2026-12-14

### Fixed

- A client address that isn't a valid IP no longer causes a `500` when links are stored in Postgres; all such clients share one rate limit.
- Paths that can't be a short code (such as `/favicon.ico`) return `404` without a database lookup.

### Changed

- Re-running a deploy, for example to roll back to an earlier tag, no longer fails because its GitHub release already exists.
- CI saves its dependency cache only from `main`; pull requests reuse it without uploading their own.

## [0.8.1] - 2026-12-14

### Fixed

- Short links answer `HEAD` requests (they returned `405`), so link checkers and link previews see them as working.

## [0.8.0] - 2026-12-14

### Changed

- **Breaking:** every error response uses Problem Details (RFC 9457): `{"type", "title", "status", "detail"}` with `content-type: application/problem+json`, instead of `{"detail": ...}`. Validation errors (`422`) list the invalid fields in `errors`. Unexpected server errors return a `500` in the same format, without internal details. Headers such as `Retry-After` are kept.
- **Breaking:** the API moved under `/v1`: `POST /v1/links`, `GET /v1/links` and `DELETE /v1/links/{code}`. The old `/links` routes are gone. Short links (`GET /{code}`), `/health` and `/docs` stay where they were.
- The Deploy workflow installs only the app's own dependencies, not the development tools, and creates the GitHub release itself once the new version is live.

## [0.7.0] - 2026-12-13

### Added

- `/health` reports the running version, `{"status": "ok", "version": "..."}`, read from the installed package. The interactive docs show it too.
- Pushing a version tag deploys to production: a GitHub Actions workflow checks that the tag is on `main` and matches `pyproject.toml`, runs the migrations, deploys, and waits until `/health` reports the new version.

### Fixed

- The OpenAPI schema no longer gives `GET /health` and `HEAD /health` the same operation ID, which code generators reject.

## [0.6.0] - 2026-12-13

### Added

- Links expire. `POST /links` accepts an optional `expires_in_days` (1–365, default 7) and returns the link's `expires_at`. Following an expired link returns `410 Gone`. Expired links are deleted 30 days after they expire; their code then returns `404` and can be given out again.
- A migration adds the `expires_at` column to `links`, with an index for the clean-up. Run `alembic upgrade head` before deploying.
- `/health` answers `HEAD` requests as well as `GET`.

### Changed

- **Existing links now expire.** The migration gives every link that already exists an expiry 7 days after the migration runs. Recreate any link you need to keep for longer.

## [0.5.0] - 2026-12-13

### Added

- `POST /links` is rate limited to 10 requests per minute per client, returning `429` with a `Retry-After` header when exceeded. Clients are identified by Cloudflare's `CF-Connecting-IP` header; IPv6 clients are counted per `/64` block.
- A migration creates the `rate_limits` table and grants `shortlink_app` `SELECT`, `INSERT`, `UPDATE` and `DELETE` on it. Run `alembic upgrade head` before deploying.

### Changed

- The app refuses to start when `DATABASE_URL` is not set, instead of silently keeping links in memory. Set `STORAGE=memory` to use in-memory storage on purpose, for local development.

## [0.4.0] - 2026-12-11

### Security

- `GET /links` and `DELETE /links/{code}` now require an `X-API-Key` header matching the `ADMIN_API_KEY` environment variable. Without a valid key, or when `ADMIN_API_KEY` is not set, they return `401`. Creating links and following them stay public.

## [0.3.0] - 2026-12-11

### Added

- The API is deployed on FastAPI Cloud at https://shortlink-api.fastapicloud.dev, with links stored in Neon Postgres.
- Local Postgres creates two roles on first start: `shortlink_migrator`, which owns the databases and tables, and `shortlink_app`, which gets only `SELECT`, `INSERT` and `DELETE` on `links`. It also creates the `shortlink_test` database.
- `GET /` redirects to the interactive API docs at `/docs`.

### Changed

- Migrations connect through `MIGRATION_DATABASE_URL` instead of `DATABASE_URL`, so they can run as the role that owns the tables while the app runs as a role that can only read, add and delete links.
- The required uv version is now any 0.13 release (`>=0.13.10,<0.14`) instead of exactly 0.13.13, so FastAPI Cloud's builder can install the app.

### Fixed

- The first request after the database has been idle no longer fails with `500`: pooled connections are checked before use, and dead ones are replaced.

## [0.2.0] - 2026-12-10

### Added

- Links are stored in Postgres when `DATABASE_URL` is set, so they survive restarts. Without it, links are kept in memory as before.

### Fixed

- Two requests that generate the same code at the same moment no longer fail with `500`. The code is claimed in one database operation, and the losing request draws a new code.
- URLs longer than 2048 characters are rejected with `422`. Without this limit, a long URL passed validation and then failed in the database with `500`.

## [0.1.1] - 2026-12-05

### Fixed

- A newly generated code no longer overwrites an existing link, and never matches a reserved path such as `health`. If no free code is found after 10 attempts, `POST /links` returns `503`.

## [0.1.0] - 2026-12-05

First release: create, follow, list and delete short links.

### Added

- `POST /links` creates a short link from `{"url": "..."}` and returns `201` with a random 6-character `code`. Only `http` and `https` URLs are accepted; anything else returns `422`.
- `GET /{code}` redirects to the original URL with `302`, or returns `404` with `{"detail": "Link not found"}`.
- `GET /links` lists links as `{"items": [...], "total": n}`, paginated with `limit` (1–100, default 20) and `offset`. Out-of-range values return `422`; an offset past the end returns an empty page.
- `DELETE /links/{code}` deletes a link and returns `204`, or `404` for an unknown code.
- `GET /health` reports that the service is up.
- Posting the same URL twice creates two separate links.

### Known limitations

- Links are stored in memory and are lost when the server restarts.
- Code collisions are not handled yet. With 62⁶ (about 57 billion) possible codes this is unlikely, but not impossible.
- A generated code could match a reserved path such as `health`, which would make that link unreachable.
- There is no authentication or rate limiting: anyone who can reach the API can create and delete links.

[Unreleased]: https://github.com/AksharGoyal/shortlink-api/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/AksharGoyal/shortlink-api/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/AksharGoyal/shortlink-api/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.10.0...v1.0.0
[0.10.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.8.2...v0.9.0
[0.8.2]: https://github.com/AksharGoyal/shortlink-api/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/AksharGoyal/shortlink-api/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/AksharGoyal/shortlink-api/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/AksharGoyal/shortlink-api/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/AksharGoyal/shortlink-api/releases/tag/v0.1.0
