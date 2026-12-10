# Databases

Storing data in Postgres: tables, constraints and transactions.

- **Surrogate vs natural key** — a *natural* key is a value with real meaning that is already unique (the short `code`); a *surrogate* key is a meaningless number the database assigns (`id bigint GENERATED ALWAYS AS IDENTITY`). A common design makes the surrogate the `PRIMARY KEY`, for small fast joins and stable ordering, and keeps the natural key `UNIQUE NOT NULL`, so it is still guaranteed and indexed for lookups.
  **Seen in:** `id` and `code` on the `links` table.

- **Identity columns have gaps** — an identity (auto-increment) value is used up even when the insert then fails or rolls back, so ids can go 1, 2, 8. That is normal and keeps concurrent inserts fast. Never use `max(id)` as a row count or expect ids without holes.
  **Seen in:** failed test inserts leaving ids 2 to 7 unused.

- **`now()` is the transaction's start time** — in Postgres `now()` returns the same timestamp for every row in one transaction, and two separate inserts can also land in the same microsecond. So `created_at` can tie and can't on its own give a stable order; sort by a unique column such as `id`, or use `created_at, id`.
  **Seen in:** every test row showing the same `created_at`.

- **OLTP vs OLAP** — OLTP (online transaction processing) databases such as Postgres, MySQL and SQLite handle many small reads and writes of single rows from many users at once, with locking and constraints. OLAP (online analytical processing) engines such as DuckDB, Snowflake and BigQuery scan and aggregate large amounts of data and are tuned for big reads. A web API that looks up one link per click is an OLTP workload.
  **Seen in:** choosing Postgres, not DuckDB, for link storage.

- **Transaction (`BEGIN` / `COMMIT` / `ROLLBACK`)** — a group of statements that succeed or fail as one unit. `BEGIN` starts it, `COMMIT` makes every change permanent, `ROLLBACK` undoes every change since `BEGIN`. Until `COMMIT`, other connections don't see the changes.
  **Seen in:** trying a `CREATE TABLE` and test inserts, then rolling them back.

- **Transactional DDL** — in Postgres, schema changes such as `CREATE TABLE` and `ALTER TABLE` are part of the transaction too, so `ROLLBACK` removes a table you just created. Many databases (MySQL among them) commit schema changes immediately. It makes migrations safer: a half-applied migration rolls back cleanly.
  **Seen in:** `\dt` listing a table inside a transaction and not after `ROLLBACK`.

- **Aborted transaction** — in Postgres, one failing statement inside a transaction marks the whole transaction as failed; every later statement errors with `current transaction is aborted` until you `ROLLBACK`. This stops you from committing half of what you meant.
  **Seen in:** running several inserts that are expected to fail in one transaction.

- **Savepoint** — a bookmark inside a transaction. `SAVEPOINT a` marks the spot, `ROLLBACK TO a` undoes only what came after it and lets the transaction carry on, and `RELEASE a` drops the bookmark. Useful for trying something that might fail without losing the rest of the transaction; test frameworks use it to roll back after each test.
  **Seen in:** testing each bad insert between `SAVEPOINT a` and `ROLLBACK TO a`.

- **Rollback per test** — each test runs inside a transaction (or savepoint) that is rolled back at the end, so the database is back to empty for the next test without dropping and recreating tables. The database version of a fresh fixture per test.
  **Seen in:** the planned Postgres test fixtures.

- **Constraint** — a rule the database enforces on every write: `NOT NULL`, `UNIQUE`, `PRIMARY KEY` (unique and not null), `CHECK (condition)` and foreign keys. A write that breaks one fails with an error naming the constraint, so naming them (`CONSTRAINT code_not_reserved CHECK (...)`) makes errors readable.
  **Seen in:** the `links` table definition.

- **Regex match (`~`)** — Postgres's operator for "matches this regular expression", as in `CHECK (code ~ '^[A-Za-z0-9]{6}$')`: `^` start, `[A-Za-z0-9]` one letter or digit, `{6}` exactly six times, `$` end. `~*` ignores case; `!~` means "does not match".
  **Seen in:** the `code` and `url` checks.

- **`timestamptz`** — a timestamp with time zone: Postgres stores an exact moment (in UTC) and converts it to your session's zone when shown. Plain `timestamp` stores a wall-clock reading with no zone, which becomes ambiguous across servers and daylight saving. Use `timestamptz` for "when did this happen".
  **Seen in:** `created_at timestamptz NOT NULL DEFAULT now()`.

- **`psql` flags and meta-commands** — `psql` is Postgres's command-line client. `-U shortlink` picks the user, `-d` the database (defaults to the user's name), `-c 'SQL'` runs one command and exits. Inside the prompt, backslash commands talk to psql itself: `\dt` lists tables, `\d links` describes one, `\q` quits.
  **Seen in:** `docker compose exec db psql -U shortlink -c '\dt'`.

- **Roles and least privilege in Postgres** — give each kind of caller its own role with only what it needs: the app can `SELECT`, `INSERT` and `DELETE` on `links` but cannot `DROP` or `ALTER` it, the migration role owns the tables, and people get personal read-only logins. Only a table's owner (or a superuser) can drop it, so the app's role can't, even if it is compromised.
  **Seen in:** the planned app user that is not the table owner.

- **Audit logging** — recording who did what, and when. Postgres can log every schema change with `log_statement = 'ddl'` and every login with `log_connections = on`; the `pgaudit` extension gives fuller, structured audit logs. It only names a person if each person has their own login: with one shared password, the log says `shortlink` did it.
  **Seen in:** a managed database's log viewer.

- **A committed change can't be rolled back** — `ROLLBACK` only undoes the current, uncommitted transaction. Once a `DROP TABLE` is committed, the only way back is a backup.
  **Seen in:** recovering from an accidental drop.

- **Backups and point-in-time recovery (PITR)** — `pg_dump` makes a logical copy of a database you can restore with `pg_restore`, but you lose everything since the last dump. PITR keeps a base backup plus the write-ahead log (WAL, Postgres's record of every change), so you can restore the database to any moment, such as one second before the `DROP`. Managed hosts (Neon, Supabase, RDS) offer it built in. A backup you have never restored is not a backup: test it.
  **Seen in:** a managed Postgres's "restore to a point in time" option.

- **Schema migration** — a numbered, version-controlled file that changes the database schema one step (create a table, add a column), with an `upgrade` and usually a `downgrade`. A migration tool records in the database which migrations have run (Alembic's `alembic_version` table) and applies only the new ones, in order, so every database — your laptop, CI, production — ends up with the same schema built from files in git, and existing data is changed in place instead of being dropped and recreated.
  **Seen in:** `migrations/versions/` and `alembic upgrade head`.

- **Fix the generator, not each output** — when a tool generates files that keep needing the same fix (Alembic's migration stubs failing ruff), change the template or add a hook once, instead of hand-fixing every generated file. Alembic's `script.py.mako` is the template, and `post_write_hooks` in `alembic.ini` runs ruff on each new revision.
  **Seen in:** `migrations/script.py.mako` and `[post_write_hooks]` in `alembic.ini`.

- **An empty migration "succeeds"** — Alembic printed `Running upgrade -> 4810e9def14e, create links table` for a migration whose `upgrade()` was just `pass`: it recorded the version and changed nothing. Success messages say the step ran, not that it did anything. Make the stub `raise NotImplementedError` so a forgotten migration fails loudly, and check the result (`\d links`).
  **Seen in:** the first `create links table` revision.

- **`alembic stamp`** — sets the version recorded in `alembic_version` without running any migration code. A repair tool for when the record and the real schema disagree (an empty migration was "applied", or you adopt Alembic on a database that already has tables). The version table records what Alembic believes happened, not what is actually there.
  **Seen in:** `alembic stamp base` after the empty first migration left the record at `4810e9def14e` with no table.

- **Connection pool** — a small set of database connections opened once and lent out to requests, then returned and reused. Opening a connection costs a network round trip, a login and a new server process, so connecting per request is slow; a pool makes it near-free. Each worker has its own pool, so total connections = replicas × workers × pool size, which must stay under the database's limit (`max_connections`, 100 by default) or new connections fail with `too many clients already`.
  **Seen in:** `ConnectionPool(url, min_size=1, max_size=5)` in `main.py`.

- **Connection pooler (PgBouncer)** — a separate service between the app and Postgres that lets thousands of app connections share a few real database connections. Managed hosts often offer one as a second, "pooled" connection URL.
  **Seen in:** a managed Postgres offering a pooled and a direct connection string.

- **`INSERT ... ON CONFLICT DO NOTHING`** — an insert that skips the row, without an error, when it would break a `UNIQUE` or primary key constraint. The cursor's `rowcount` says what happened: `1` means inserted, `0` means the key was taken. The check and the insert happen in one statement, so it closes a check-then-act race. The variant `ON CONFLICT DO UPDATE` is an upsert.
  **Seen in:** `PostgresLinkRepository.add` returning `result.rowcount == 1`.
