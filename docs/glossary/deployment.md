# Deployment

How the app goes from a laptop to a public URL: the hosting platform, secrets, and the order of steps that keeps a deploy safe.

```text
 PR merged ──► main ──► migrate (alembic upgrade head) ──► deploy (fastapi deploy) ──► smoke test ──► tag + release
               reviewed,   as shortlink_migrator,             app runs as                curl checks    only once
               CI green    direct Neon URL                    shortlink_app                in prod        verified
```

## The platform

- **Platform as a service (PaaS)** — a host that takes your code, builds it and runs it, so you never manage servers. You give it the code and settings; it gives you a URL, scaling and restarts. FastAPI Cloud, Render and Heroku are examples. The trade-off is less control over the machine, and features such as regions arrive on the platform's schedule.
  **Seen in:** deploying shortlink-api to FastAPI Cloud with `fastapi deploy`.

- **Entrypoint** — the `module:object` path that tells a server or platform which app to run, such as `shortlink_api.main:app` (the `app` object in `shortlink_api/main.py`). Tools guess common layouts (`main.py`, `app/main.py`); a src layout needs it written down. Leave `src` out: the package is installed, so it is imported by package name.
  **Seen in:** `[tool.fastapi] entrypoint = "shortlink_api.main:app"` in `pyproject.toml`, checked locally with a bare `fastapi dev`.

- **What a deploy uploads** — deploy tools send your project folder, minus what `.gitignore` lists (and anything in a tool-specific ignore file such as `.fastapicloudignore`). That is why `.env` must stay in `.gitignore`: otherwise local passwords would be uploaded too. Local link folders that a tool writes (such as `.fastapicloud/`) also go in `.gitignore`; CI gets the same information from secrets.
  **Seen in:** `.env` and `.fastapicloud/` in `.gitignore`.

- **Database region next to the app** — put the database in the same cloud region as the app, not near the users. A visitor's request crosses the distance once, but the app talks to the database several times per request, so a far database multiplies the delay.
  **Seen in:** Neon's `us-east-1` region, chosen to match where the app runs.

- **Continuous deployment (CD)** — a release triggers the deploy automatically, so production is updated the same way every time, without someone remembering the steps and their order. CI checks a change; CD ships it. Like a checklist built into the machine, instead of on a sticky note.
  **Seen in:** `deploy.yml` running migrate → deploy → check when a `v*` tag is pushed.

## Settings and secrets

- **Environment variable vs secret** — both reach the app as environment variables. A secret is also encrypted at rest and hidden after you save it, so nobody can read it back from the dashboard. Mark passwords and connection strings as secrets when you create them; FastAPI Cloud, for one, cannot turn a plain variable into a secret later.
  **Seen in:** `DATABASE_URL` and `ADMIN_API_KEY` stored as secrets in FastAPI Cloud.

- **Each credential lives only where it is used** — the app runs as a role that can only read, add and delete rows, so only the app's URL goes into the platform's secrets. The owner role's URL is needed only by whatever runs migrations: your laptop today, a CI job later. Giving it to the app too would undo the least-privilege split, because one leak of the app's settings would hand over the power to drop tables.

  ```text
  FastAPI Cloud secrets ── DATABASE_URL (shortlink_app, pooled) ──► the running app
  your shell / CI secret ── MIGRATION_DATABASE_URL (shortlink_migrator, direct) ──► alembic
  ```

  **Seen in:** `DATABASE_URL` in FastAPI Cloud; `MIGRATION_DATABASE_URL` only in the shell that runs `alembic upgrade head`, later in a GitHub Actions secret.

- **Configure before the first deploy** — set required settings (secrets, URLs) before the code first runs in production, so it never starts in a half-configured state. Create the app in the dashboard, add the secrets, then deploy and link to that app.
  **Seen in:** adding `DATABASE_URL` in FastAPI Cloud before the first `fastapi deploy`. The app now refuses to start without it, so a missing secret shows up as a failed deploy instead of a silent fallback.

- **Deploy token** — a key that can do one thing: deploy one app. CI uses it instead of your personal login, which could do anything your account can. If it leaks, the damage is limited and it expires on its own. Like a valet key that starts the car but won't open the boot.
  **Seen in:** `FASTAPI_CLOUD_TOKEN`, created with `fastapi cloud tokens create`.

- **GitHub environment** — a named place, such as `production`, that holds secrets and rules for jobs that deploy there. Only a job that names the environment can read its secrets, so the test workflow, or a pull request from someone else, can't. Like a locked room that only people on one list can enter, rather than keys left on the front desk.
  **Seen in:** `environment: production` in `deploy.yml`.

## Shipping safely

- **Deploy from `main`** — ship only commits that went through review and CI on the protected branch, so production always matches a known, checked version of the code. A deploy from a local branch ships whatever happens to be on your laptop.
  **Seen in:** merging each PR first, then running `fastapi deploy` from an up-to-date `main`.

- **One database per job** — each database exists so that a mistake in one place can't damage another:

  | Database | Where | Job | Can be wiped? |
  |---|---|---|---|
  | `shortlink_test` | local Docker | automated tests, which undo their changes; also for trying a migration before production | yes |
  | CI's Postgres | GitHub Actions, created fresh each run | tests on a clean machine | thrown away every run |
  | Neon | the cloud | real users' links | **never** |

  Like a kitchen: a tasting station, an inspector's test kitchen, and the restaurant floor. Spoiling a dish at the first two costs nothing. Trying the app by hand needs no database at all: `STORAGE=memory` keeps links in memory.
  **Seen in:** `TEST_DATABASE_URL` in the local env file; the `services: db` block in `test.yml`.

- **Migrate before you deploy** — run the database migrations first, then release the code that uses them. New code that reads a column that doesn't exist yet fails on every request; old code keeps working against a schema with an extra column. So each schema change must be safe for the code already running. The full order is **merge, then migrate, then deploy**: merging first means the migration has passed review and CI before it touches real data.
  **Seen in:** running `alembic upgrade head` on Neon as `shortlink_migrator` before the app's first deploy.

- **Rollback (code back, schema forward)** — undoing a bad release by deploying the previous version's code again, while leaving the database as it is. It's safe because every migration keeps older code working; downgrading the schema instead would drop columns and the data in them. Often better still is fixing forward: revert the change and release a new patch version. Like reinstalling last month's version of an app but keeping your documents, even the ones saved in the newer format.

  ```bash
  git switch --detach v0.8.0 && uv run fastapi deploy   # code back; no alembic downgrade
  ```

  Re-running one job in GitHub also re-runs the jobs that depend on it, and a re-run uses the workflow file *from that tag*; for tags before 0.8.2 the release job then fails with "already exists", so judge a rollback by the `deploy` job and `/health`, not the run's overall colour.
  **Seen in:** rolling production back from 0.8.1 to 0.8.0 by re-running the `v0.8.0` Deploy, then forward again with 0.8.2.

- **Never edit a migration that has already run** — once a database has run a migration, Alembic records it as done and won't run it again, even if the file changes. Editing it afterwards makes the file lie about what that database looks like, and other databases that run the new version end up different. Fix mistakes with a *new* migration instead. Like a bank statement: you don't rewrite last month's, you add a correcting entry to this month's.
  **Seen in:** the `expires_at` migration, applied to Neon before its pull request was merged, so it was frozen from then on.

- **A new required column needs a default** — between running a migration and deploying new code, the *old* code is still serving requests. If the migration adds a `NOT NULL` column with no default, every insert from the old code fails, because it doesn't know the column exists. Give the column a `DEFAULT`, so old inserts get a sensible value, and fill existing rows in the same migration. Like adding a new required field to a paper form: until everyone has the new form, the office fills that box in for them.

  ```sql
  ALTER TABLE links ADD COLUMN expires_at timestamptz NOT NULL DEFAULT now() + interval '7 days';
  ```

  Postgres fills existing rows with the default too, so one statement covers old rows, old code and new code.
  **Seen in:** the `expires_at` migration for link expiry (0.6.0).

- **Push vs pull deploys** — in a *pull* (git integration) deploy, the platform watches the repository and deploys every push to `main` by itself. In a *push* deploy, your CI decides when to deploy and runs the deploy command with a token. Pull is simpler; push lets you put steps in front of the deploy, such as tests and migrations, so the order is guaranteed.
  **Seen in:** the planned `deploy.yml`, which runs `alembic upgrade head` and then `fastapi deploy`, instead of FastAPI Cloud deploying on every push.

- **Smoke test** — a few quick requests right after a deploy, proving the essentials work in the real environment:
  - the app answers (`/health` returns `200`)
  - it can write (`POST /links` returns `201`)
  - it can read back what it wrote (the code redirects with `302`)
  - protected routes refuse without a key (`401`)

  It doesn't replace the test suite. It catches what only production has: a wrong secret, a missing permission, a network rule. The name comes from electronics: switch it on and check nothing smokes.
  **Seen in:** the `curl` checks run against the FastAPI Cloud URL after `fastapi deploy`.

- **Rollout: "deployed" isn't "live" yet** — a platform builds the new version (a *revision*), starts it, checks it's healthy, and only then moves traffic over from the old one. Your deploy command can finish while requests still reach the old revision for a little while. A smoke test run in that gap tests the old code and passes or fails for the wrong reason. Make the new version identifiable (for example a `version` field in `/health`) and wait until it shows up before smoke testing. Like a shop changing its menu: the printer finished, but the old menus are still on the tables until a waiter swaps them.
  **Seen in:** the first `0.5.0` smoke run returning eleven `201`s with no `rate_limits` row, while a later run counted to 10 and then refused.

- **Release after a verified deploy** — tag a version only once that code is running in production and passed its smoke test. A release says "this version works"; tagging before the first successful deploy can promise something the platform then rejects, such as a build that fails on a tool version. The tag is the release, not the version bump: the bump can ride in the same PR as the change, as long as the tag waits for the verified deploy.
  **Seen in:** holding `v0.3.0` and `v0.4.0` until their deploys were up and smoke-tested.

## Logs and measurements

- **Structured logging** — writing each log line as named fields (usually JSON) instead of a sentence. "GET /abc took 12ms" has to be picked apart with text tricks; `{"route": "/{code}", "status": 302, "duration_ms": 12.4}` can be filtered, counted and grouped like rows of a table. Write one line per request, with the same fields every time. Like a spreadsheet instead of a diary.
  **Seen in:** `logs.py`, which logs one `request` event for each request.

- **Log the route, not the path** — log `/{code}`, not `/aB3xY9`. All redirects then group together, instead of every code being its own group, and the log doesn't record which link someone followed.
  **Seen in:** `RequestLogMiddleware` in `logs.py`.
