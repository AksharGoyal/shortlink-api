# Glossary

Plain-language explanations of the terms used in this project. No prior knowledge assumed. Each entry says what the thing is, why you would care, and **Seen in:** where to find it in this repo or the real world.

## Topics

Read in this order if you are new; each page builds on the ones before it.

- [How a web request travels](web-requests.md) — servers and ASGI, what sits in front of a hosted app (CDN, proxy, replicas), and reading responses with `curl`.
- [API design](api-design.md) — routes, validation, status codes, rate limiting, lists and idempotency.
- [Security](security.md) — attacks a link shortener invites, calls from other web pages (CORS), protecting admin routes with an API key, and GitHub's repository security features.
- [Packaging and dependencies](dependencies.md) — version numbers, lockfiles, Dependabot, changelogs and releases.
- [Continuous integration](ci.md) — the lint and test workflows, pre-commit hooks and branch rules.
- [Testing](testing.md) — test habits, pytest fixtures, fakes and environment variables, and testing against a real database.
- [Databases](database.md) — constraints, safe writes, migrations, roles and privileges, connections, and backups.
- [Containers](containers.md) — running Postgres locally with Docker Compose, and DNS problems.
- [Deployment](deployment.md) — the hosting platform, secrets, the safe order of deploy steps, and logs.
- [Working habits](practices.md) — safe defaults, pull requests and git, interfaces and types, and correctness.
