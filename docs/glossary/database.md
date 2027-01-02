# Databases

Storing data in Postgres: tables and constraints, safe writes, migrations, roles, connections and recovery.

## Choosing a database

- **OLTP vs OLAP** — OLTP (online transaction processing) databases such as Postgres, MySQL and SQLite handle many small reads and writes of single rows from many users at once, with locking and constraints. OLAP (online analytical processing) engines such as DuckDB, Snowflake and BigQuery scan and aggregate large amounts of data and are tuned for big reads. A web API that looks up one link per click is an OLTP workload.
  **Seen in:** choosing Postgres, not DuckDB, for link storage.

## Tables and constraints

- **Constraint** — a rule the database enforces on every write: `NOT NULL`, `UNIQUE`, `PRIMARY KEY` (unique and not null), `CHECK (condition)` and foreign keys. A write that breaks one fails with an error naming the constraint, so naming them (`CONSTRAINT code_not_reserved CHECK (...)`) makes errors readable.
  **Seen in:** the `links` table definition.

- **Regex match (`~`)** — Postgres's operator for "matches this regular expression", as in `CHECK (code ~ '^[A-Za-z0-9]{6}$')`: `^` start, `[A-Za-z0-9]` one letter or digit, `{6}` exactly six times, `$` end. `~*` ignores case; `!~` means "does not match".
  **Seen in:** the `code` and `url` checks.

- **Surrogate vs natural key** — a *natural* key is a value with real meaning that is already unique (the short `code`); a *surrogate* key is a meaningless number the database assigns (`id bigint GENERATED ALWAYS AS IDENTITY`). A common design makes the surrogate the `PRIMARY KEY`, for small fast joins and stable ordering, and keeps the natural key `UNIQUE NOT NULL`, so it is still guaranteed and indexed for lookups.
  **Seen in:** `id` and `code` on the `links` table.

- **Identity columns have gaps** — an identity (auto-increment) value is used up even when the insert then fails or rolls back, so ids can go 1, 2, 8. That is normal and keeps concurrent inserts fast. Never use `max(id)` as a row count or expect ids without holes.
  **Seen in:** failed test inserts leaving ids 2 to 7 unused.

- **`timestamptz`** — a timestamp with time zone: Postgres stores an exact moment (in UTC) and converts it to your session's zone when shown. Plain `timestamp` stores a wall-clock reading with no zone, which becomes ambiguous across servers and daylight saving. Use `timestamptz` for "when did this happen".
  **Seen in:** `created_at timestamptz NOT NULL DEFAULT now()`.

- **Index (B-tree)** — a sorted lookup structure kept beside a table, so Postgres can jump to matching rows instead of reading every row (a *sequential scan*). Like a book's index, or a phone book sorted by surname: you open near the right page instead of reading from page one. A *B-tree* is the default kind: a shallow, balanced tree of sorted pages, a few levels deep even for millions of rows, so a lookup touches only a handful of pages. Because it is sorted it serves `=`, `<`, `>`, `BETWEEN` and `ORDER BY`. A multi-column index is sorted by the first column, then the second, so `(key, window_start)` helps `WHERE key = ...` but not `WHERE window_start < ...` on its own; that needs its own index. The cost: every insert and update also updates each index. Snowflake has no indexes like this; it skips whole micro-partitions using min/max metadata instead.

  ```text
                [ m ]                  root: which half?
              /       \
        [ c  g ]      [ r  w ]         branch pages
        /  |  \       /  |  \
     a-b  d-f  h-l  n-q  s-v  x-z      leaf pages → rows
  ```

  **Seen in:** `\d rate_limits`: `rate_limits_pkey PRIMARY KEY, btree (key, window_start)` (a primary key always gets one) and `rate_limits_window_start_idx btree (window_start)` for cleanup.

- **`count(*)` vs `count(column)`** — `count(*)` counts rows; `count(column)` counts only the rows where that column isn't `NULL`; `count(DISTINCT column)` counts different values. In pandas terms, `len(df)` vs `df["col"].count()`. The `*` doesn't mean "read every column", as it does in `SELECT *`. Like counting the people in a room vs counting the people wearing a hat.
  **Seen in:** comparing the number of links in a restored backup with the original.

- **Metadata** — data *about* data: not the rows themselves, but facts describing them, such as a table's column names and types, a file's size, or the smallest and largest value in a chunk. Like the label on a moving box ("kitchen, plates, fragile"): you know what's inside without opening it.
  **Seen in:** `\d rate_limits` (column names, types, constraints) is metadata about the table, not its rows.

- **Min/max metadata and pruning** — a database that stores data in big chunks can record, for each chunk and column, the smallest and largest value inside (*min/max metadata*, or a *zone map*). A query for `WHERE event_date = '2026-12-13'` then skips every chunk whose range can't contain that date without reading it: that skipping is *pruning*. Like moving boxes labelled "A–F", "G–M": to find "Kapoor" you open only the G–M box. It works best when similar values sit together (data loaded in date order); if every chunk spans every date, nothing can be skipped. Snowflake does this automatically for its micro-partitions, which is why it needs no indexes, and the query profile shows it as "partitions scanned" vs "partitions total". Postgres's closest equivalent is a *BRIN* index (block range index), which stores min/max per range of table pages: tiny, and good for huge tables appended in time order; a B-tree instead points at individual rows.

  ```text
  chunk 1: event_date 2026-12-01 … 2026-12-05   → skip
  chunk 2: event_date 2026-12-06 … 2026-12-12   → skip
  chunk 3: event_date 2026-12-13 … 2026-12-15   → read
  ```

  **Seen in:** Snowflake query profiles ("Partitions scanned"); a comparison point for the B-tree indexes on `rate_limits`.

- **Micro-partition (Snowflake)** — the chunk Snowflake stores table data in: roughly 50–500 MB of rows before compression, stored by column, with min/max metadata for each column. Snowflake creates them automatically on every write (`COPY INTO`, `INSERT`, `CREATE TABLE AS`); you never define them. They are *immutable*: `UPDATE`, `DELETE` and `MERGE` write new micro-partitions with the changed rows and retire the old ones, which Time Travel keeps around for a while. Rows land in the order they were loaded, so data loaded day by day prunes well by date for free; a *clustering key* makes Snowflake re-sort rows in the background when that natural order isn't good enough. Like pages of a ledger written in ink: you never erase a page, you write a corrected page and file the old one away.
  **Seen in:** Snowflake's `SYSTEM$CLUSTERING_INFORMATION` and query profiles; a comparison point for Postgres, which stores rows in 8 KB pages and writes a new version of just the changed row.

## Writing safely

- **`INSERT ... ON CONFLICT DO NOTHING`** — an insert that skips the row, without an error, when it would break a `UNIQUE` or primary key constraint. The check and the insert happen in one statement, so it closes a check-then-act race. The variant `ON CONFLICT DO UPDATE` is an *upsert* (insert, or update the existing row).

  ```sql
  INSERT INTO links (code, url) VALUES ('aB3x9Q', 'https://example.com/')
  ON CONFLICT (code) DO NOTHING;
  -- rowcount 1: inserted · rowcount 0: the code was taken
  ```

  **Seen in:** `PostgresLinkRepository.add` returning `result.rowcount == 1`.

- **Shared counters in the database (fixed window)** — a rate limit needs one count that every replica sees, so it lives in the database, not in each process's memory. A *fixed window* counts per client per period (say per minute). One statement adds one and reads the new total atomically, so two simultaneous requests can't both see the old count:

  ```sql
  INSERT INTO rate_limits (key, window_start, count) VALUES (%s, %s, 1)
  ON CONFLICT (key, window_start) DO UPDATE SET count = rate_limits.count + 1
  RETURNING count;
  ```

  Old windows are deleted by the requests themselves (`DELETE FROM rate_limits WHERE window_start < %s`), so no scheduler is needed; the index on `window_start` keeps that delete fast.
  **Seen in:** `PostgresLinkRepository.hit` and `purge_rate_limits`.

- **Transaction (`BEGIN` / `COMMIT` / `ROLLBACK`)** — a group of statements that succeed or fail as one unit. `BEGIN` starts it, `COMMIT` makes every change permanent, `ROLLBACK` undoes every change since `BEGIN`. Until `COMMIT`, other connections don't see the changes.
  **Seen in:** trying a `CREATE TABLE` and test inserts, then rolling them back.

- **`now()` is the transaction's start time** — in Postgres `now()` returns the same timestamp for every row in one transaction, and two separate inserts can also land in the same microsecond. So `created_at` can tie and can't on its own give a stable order; sort by a unique column such as `id`, or use `created_at, id`.
  **Seen in:** every test row showing the same `created_at`.

- **Transactional DDL** — in Postgres, schema changes such as `CREATE TABLE` and `ALTER TABLE` are part of the transaction too, so `ROLLBACK` removes a table you just created. Many databases (MySQL among them) commit schema changes immediately. It makes migrations safer: a half-applied migration rolls back cleanly.
  **Seen in:** `\dt` listing a table inside a transaction and not after `ROLLBACK`.

- **Aborted transaction** — in Postgres, one failing statement inside a transaction marks the whole transaction as failed; every later statement errors with `current transaction is aborted` until you `ROLLBACK`. This stops you from committing half of what you meant.
  **Seen in:** running several inserts that are expected to fail in one transaction.

- **Savepoint** — a bookmark inside a transaction: undo only part of it and carry on.

  ```sql
  BEGIN;
  INSERT INTO links (code, url) VALUES ('good01', 'https://ok.example/');
  SAVEPOINT a;
  INSERT INTO links (code, url) VALUES ('bad', 'ftp://x');   -- fails a CHECK
  ROLLBACK TO a;                                              -- undo only the bad insert
  COMMIT;                                                     -- good01 is kept
  ```

  `RELEASE a` drops the bookmark.
  **Seen in:** testing each bad insert between `SAVEPOINT a` and `ROLLBACK TO a`.

- **Rollback per test** — each test runs inside a transaction (or savepoint) that is rolled back at the end, so the database is back to empty for the next test without dropping and recreating tables. The database version of a fresh fixture per test.
  **Seen in:** the `repo` fixture in `tests/conftest.py`, which calls `conn.rollback()` after each test; `PostgresLinkRepository` never commits, so the caller decides.

## Migrations

- **Schema migration** — a small, numbered file in git that changes the database's structure by one step, such as "create the `rate_limits` table" or "add a column". It has an `upgrade` and usually a `downgrade` to undo it. The migration tool remembers inside each database which steps have run (Alembic's `alembic_version` table) and applies only the missing ones, in order. That way every database (your laptop, CI, production) ends up with the same structure, and existing rows are kept instead of the table being dropped and rebuilt. Think of git for the database structure: each migration is a commit, and `alembic upgrade head` is pulling the latest. Without migrations, someone types `CREATE TABLE` by hand into each database, one gets forgotten, and the app fails with `relation "rate_limits" does not exist` only in production.

  | Database | Who runs the migrations |
  |---|---|
  | local Docker | you, `uv run alembic upgrade head` |
  | CI's throwaway Postgres | the test setup, automatically |
  | Neon (production) | you, before deploying the code that needs it |

  **Seen in:** `migrations/versions/` and `alembic upgrade head`, which connects through `MIGRATION_DATABASE_URL` (read in `migrations/env.py`).

- **Fix the generator, not each output** — when a tool generates files that keep needing the same fix (Alembic's migration stubs failing ruff), change the template or add a hook once, instead of hand-fixing every generated file. Alembic's `script.py.mako` is the template, and `post_write_hooks` in `alembic.ini` runs ruff on each new revision.
  **Seen in:** `migrations/script.py.mako` and `[post_write_hooks]` in `alembic.ini`.

- **An empty migration "succeeds"** — Alembic printed `Running upgrade -> 4810e9def14e, create links table` for a migration whose `upgrade()` was just `pass`: it recorded the version and changed nothing. Success messages say the step ran, not that it did anything. Make the stub `raise NotImplementedError` so a forgotten migration fails loudly, and check the result (`\d links`).
  **Seen in:** the first `create links table` revision.

- **`alembic stamp`** — sets the version recorded in `alembic_version` without running any migration code. It is a repair tool for when the record and the real schema disagree (an empty migration was "applied", or you adopt Alembic on a database that already has tables). The version table records what Alembic believes happened, not what is actually there.
  **Seen in:** `alembic stamp base` after the empty first migration left the record at `4810e9def14e` with no table.

- **Lock timeout in migrations** — `ALTER TABLE` needs the table to itself, so it waits for running queries to finish, and every new query then waits behind it. One slow query plus one migration can stop the whole app. `lock_timeout` makes the migration give up after a few seconds; since it's one transaction, nothing has changed and you can try again. Like someone holding the lift door for a friend: after a few seconds, let it go.
  **Seen in:** `lock_timeout=5s` in `migrations/env.py`.

## Roles and privileges

Who may do what, in this project:

```text
 shortlink            superuser, local Docker only: setup and admin work
     │
 shortlink_migrator   owns the database objects ── runs alembic ──► creates links, alembic_version
     │
     │ GRANT SELECT, INSERT, DELETE ON links
     ▼
 shortlink_app        the running app: read, add and delete rows; no UPDATE, TRUNCATE or DROP
```

- **Superuser** — a role that skips every permission check: it can read any database, drop anything and create other roles. The Docker image makes `POSTGRES_USER` a superuser. Use it only for setup, never as the app's login, because whoever holds its password holds the whole server.
  **Seen in:** `shortlink`, the role from `compose.yaml`, kept for admin work only.

- **Roles and least privilege in Postgres** — give each kind of caller its own login role, with only the rights it needs:
  - the **app** can read, add and delete rows, but can't drop or change tables
  - the **migration role** owns the tables and changes their structure
  - **people** get personal, read-only logins

  Only a table's owner (or a superuser) can drop it, so even a leaked app password can't destroy the tables. Like a shop: cashiers can use the till but not move the walls.
  **Seen in:** `db/init/01-roles.sql` creating `shortlink_migrator` (owns the tables) and `shortlink_app` (only row rights).

- **Object owner vs database owner** — every table belongs to the role that ran `CREATE TABLE`, which is the role you logged in as. Owning the database does not make you own the tables inside it. Only the owner (or a superuser) can `ALTER` or `DROP` a table, so migrations must always run as the same owning role: a table created by the wrong role makes the next migration fail with `must be owner of table`.
  **Seen in:** `alembic upgrade head` creating `links`, so its login decides who owns the table.

- **`GRANT` and `REVOKE`** — give a role a right on an object, and take it back. A table's owner can grant rights on it without being a superuser. Keeping the grants in a migration versions them together with the table:

  ```sql
  GRANT SELECT, INSERT, DELETE ON links TO shortlink_app;     -- upgrade
  REVOKE SELECT, INSERT, DELETE ON links FROM shortlink_app;  -- downgrade
  ```

  **Seen in:** the `grant app role access to links` migration (`2a994602ede6`), which gives `shortlink_app` only the three rights the endpoints use.

- **Schema and `search_path`** — a schema is a named folder for tables inside one database, so `sales.orders` and `archive.orders` can both exist. It works like a schema in Snowflake: database, then schema, then table. New Postgres databases come with one called `public`. When a query says just `links`, Postgres looks through the schemas listed in `search_path`, which includes `public` by default. Separate schemas pay off when several apps or teams share a database; one small app doesn't need them. (Confusingly, "schema" also means the design of your tables, as in *schema migration*.)
  **Seen in:** `public.links`, which the app simply calls `links`.

- **Schema rights: `USAGE` and `CREATE`** — a schema is a namespace for tables (`public` is the default). `U` (`USAGE`) lets a role look up objects in it, `C` (`CREATE`) lets it create new ones. `pg_database_owner` is a built-in stand-in for "whoever owns this database", so `public` is owned by the database's owner without naming it. Since Postgres 15, only that owner may create in `public`; other roles need `GRANT CREATE ON SCHEMA public`.
  **Seen in:** `shortlink_migrator=C/pg_database_owner` on Neon, where the migrator gets `CREATE` on `public` instead of owning the database.

- **Access privileges column** — the compact permission list that `\l` and `\dp` print, one `grantee=rights/grantor` entry per line: *grantee* has these *rights*, given by *grantor*. An empty grantee means `PUBLIC` (every role), an empty column means the defaults apply, and the owner's entry lists every letter. It is Snowflake's `SHOW GRANTS` packed into one cell. Case matters:

  | On | Letters |
  |---|---|
  | databases | `c` connect · `C` create schemas · `T` temporary tables |
  | tables | `r` select · `a` insert · `w` update · `d` delete · `D` truncate · `x` references · `t` trigger · `m` maintain |
  | schemas | `U` usage · `C` create |

  ```text
  shortlink_app=ard/shortlink_migrator     shortlink_app may insert (a), select (r), delete (d); granted by the owner
  =c/shortlink                             every role (empty grantee) may connect
  ```

  A `+` at the end of a line means the cell continues on the next line: one grant per line.
  **Seen in:** `\dp links`, `\dp rate_limits` and `\l`.

- **Setting a role's password: `\password` vs `ALTER ROLE`** — psql's `\password name` asks for the password without showing it and sends only a hash, so it never appears in SQL, logs or history. Some managed hosts refuse hashes because they manage passwords themselves (Neon replies `Neon only supports being given plaintext passwords`); there you use `ALTER ROLE name PASSWORD '...'` over an encrypted connection, from a client whose history is thrown away. Use long random passwords of letters and digits, so they need no escaping in connection URLs.
  **Seen in:** setting the `shortlink_migrator` and `shortlink_app` passwords on Neon from a throwaway `docker run --rm` psql.

- **Audit logging** — recording who did what, and when. Postgres can log every schema change with `log_statement = 'ddl'` and every login with `log_connections = on`; the `pgaudit` extension gives fuller, structured audit logs. It only names a person if each person has their own login: with one shared password, the log says `shortlink` did it.
  **Seen in:** a managed database's log viewer.

## Using psql

- **`psql` flags and meta-commands** — `psql` is Postgres's command-line client. Backslash commands talk to psql itself, not to the database.

  | Command | Does |
  |---|---|
  | `psql -U shortlink -d shortlink_test -c 'SQL'` | connect as a user to a database, run one command, exit |
  | `\dt` · `\d links` | list tables · describe one |
  | `\du` · `\l` | list roles · list databases with owners |
  | `\dp` · `\dn+` | table privileges · schemas with their rights |
  | `\r` · `\q` | clear an unfinished statement · quit |

  `\dp` also has a *Column privileges* column, for rights on single columns, and a *Policies* column, for row-level security rules.
  **Seen in:** `docker compose exec db psql -U shortlink -d shortlink_test -c '\dt'`.

- **psql prompt states** — the prompt shows what psql is waiting for. `neondb=>` is ready for a new statement; `neondb->` means the previous statement is unfinished (usually a missing `;`), so nothing has been sent yet; `'` or `"` in that spot means an open quote. `\r` clears the unfinished buffer.
  **Seen in:** `CREATE ROLE` lines that never ran because they sat in the buffer at a `neondb-?>` prompt.

- **psql variables (`-v name=value`)** — values passed to psql from outside, so a password or a name isn't typed into the SQL. Write `:'name'` to insert one as a safely quoted string and `:"name"` as a quoted identifier. They work in SQL that is piped in or read from a file, but not inside `-c`.
  **Seen in:** `echo "ALTER ROLE shortlink_backup PASSWORD :'pw';" | psql "$O" -v pw="$P"`.

- **`ON_ERROR_STOP`** — by default, psql running a script prints an error, carries on with the next statement, and still exits with `0`, which means success. With `-v ON_ERROR_STOP=1` it stops at the first error and exits with `3`. Like a cook who notices the oven is broken: stop there, rather than carry on and serve raw cake.
  **Seen in:** setting the backup role's password from the terminal.

## Connections

```text
 app worker ──► pool (1–5 connections) ──► Neon pooler, PgBouncer (-pooler host) ──► Postgres
 alembic, psql ───────────────────────────── direct host ──────────────────────────► Postgres
```

- **Connection pool** — a small set of database connections opened once and lent out to requests, then returned and reused. Opening a connection costs a network round trip, a login and a new server process, so connecting per request is slow; a pool makes it near-free. Each worker has its own pool, so total connections = replicas × workers × pool size, which must stay under the database's limit (`max_connections`, 100 by default) or new connections fail with `too many clients already`.
  **Seen in:** `ConnectionPool(url, min_size=1, max_size=5, check=...)` in `main.py`.

- **Connection pooler (PgBouncer) and pooled vs direct URLs** — a pooler is a separate service between the app and Postgres that lets thousands of app connections share a few real database connections. Managed hosts give two addresses for the same database: a pooled one (Neon's has `-pooler` in the host) that goes through PgBouncer, and a direct one straight to Postgres. The app uses the pooled URL. Migrations and admin work use the direct URL, because schema changes and session settings can misbehave when consecutive statements land on different real connections. Neon's pooler runs in *transaction mode*: you keep one real connection only until your transaction ends. Anything meant to last for the whole session breaks: `SET lock_timeout = ...` vanishes after the next transaction, session advisory locks are released early, and `CREATE INDEX CONCURRENTLY` (which must run outside a transaction) has no steady connection. A plain migration in one transaction usually works through the pooler anyway; the direct URL is about not depending on that luck. Like a shared office desk you can only keep until lunch: fine for one task, wrong for anything you leave on the desk overnight.
  **Seen in:** the app's `DATABASE_URL` using the `-pooler` host, and `MIGRATION_DATABASE_URL` and psql using the direct host.

- **Scale to zero** — a serverless database (Neon's free plan) stops its compute after a few minutes without queries and starts it again on the next connection. It saves cost, but the first query after a pause waits for the wake-up (around half a second), and open idle connections are cut with `terminating connection due to administrator command`. Clients should reconnect and retry.
  **Seen in:** a psql session to Neon dropping after a few idle minutes, then reconnecting with `Attempting reset: Succeeded`.

- **Stale pooled connections** — a pool keeps connections open between requests, but the server can close them behind its back: a serverless database suspending (scale to zero), a restart, a network timeout. The next request then gets a dead connection and fails. Ask the pool to test each connection before lending it out:

  ```python
  ConnectionPool(url, min_size=1, max_size=5, check=ConnectionPool.check_connection)
  ```

  A dead connection is quietly replaced, at the cost of one quick round trip.
  **Seen in:** the app's pool in `main.py`, which talks to Neon, a database that drops idle connections when it sleeps.

- **Thread starvation** — every thread is stuck waiting for something that only another thread can free. This app has 40 threads and 5 database connections: in a burst, 5 requests got a connection while 40 others took every thread to wait for one, so the 5 had no thread left to finish on. Nothing moved until the waiting requests timed out. The cure is to let fewer requests wait than there are threads. Like a restaurant where people waiting for a table fill the kitchen doorway, so no food comes out and no table ever frees up.
  **Seen in:** `MAX_WAITING` in `main.py`, and `test_burst_is_refused_quickly_instead_of_freezing`, which fails after 10 seconds without it.

- **Load shedding** — when too much work arrives, refusing some at once (`503` with `Retry-After`) instead of letting everyone wait. Those who get in are served quickly, and the rest know right away to come back later. To pick how many may wait, multiply how many you finish per second by the longest wait you accept. Like a "full, try again in 10 minutes" sign instead of a three-hour queue.
  **Seen in:** `max_waiting=MAX_WAITING` on the pool; `database_problem` turns the refusal into a `503`.

- **Connect, pool and statement timeouts** — three separate waits, each needing its own limit: opening a connection (`connect_timeout`), waiting for a free one from the pool (`timeout`), and running a query (Postgres's `statement_timeout`). Missing one leaves a way to wait forever. Through a pooler in transaction mode, set the query limit inside each transaction (`SET LOCAL`, or `set_config(..., true)`), because a plain `SET` could land on a connection that someone else gets next.
  **Seen in:** `CONNECT_TIMEOUT`, `POOL_TIMEOUT` and `QUERY_TIMEOUT` in `main.py`.

## Backups and recovery

- **A committed change can't be rolled back** — `ROLLBACK` only undoes the current, uncommitted transaction. Once a `DROP TABLE` is committed, the only way back is a backup.
  **Seen in:** recovering from an accidental drop.

- **Backups: `pg_dump` vs point-in-time restore (PITR)** — `pg_dump` makes a logical copy you can restore with `pg_restore`, but you lose everything since the last dump. PITR keeps the write-ahead log (WAL, Postgres's record of every change) for a set period, the *restore window*, so you can rewind to any second inside it, such as one second before a bad migration. Past the window, changes are gone unless you also keep your own dumps elsewhere. A backup you have never restored is not a backup: test it.
  **Seen in:** Neon's restore window, set per plan in the project settings.

- **Sequence** — a small counter, separate from any table, that hands out the next number for an identity column. It has to be backed up along with the rows: a restored table whose counter starts at 1 again would hand out ids that are already taken. Like the "now serving" machine at a ticket counter.

  Its `last_value` is the last number ever handed out, while `max(id)` is the highest number still in the table. Delete the newest row and `max(id)` drops, but the sequence doesn't. After a restore, `last_value` should be equal to or higher than `max(id)`.
  **Seen in:** `links_id_seq`, which numbers `links.id`.

- **Default privileges** — `GRANT ... ON ALL TABLES` covers only the tables that exist at that moment; `ALTER DEFAULT PRIVILEGES` also covers those created later, by the role that ran it. Like cutting an employee keys to every room in the building, plus a standing order to cut one for each new room.
  **Seen in:** the migration that gives `shortlink_backup` read access.

- **Recovery point objective (RPO)** — how much recent data you accept losing in a disaster, measured in time. It sets how often you back up: weekly backups mean losing up to a week of changes. Like saving a long document: whatever you typed since the last save is what a crash can take.
  **Seen in:** the weekly schedule in `backup.yml`.

- **Practice restore** — loading a backup into a spare database and comparing it with the original, before you need it for real. A green backup job only proves that a file was made. Like a fire drill: the time to find the locked exit is not during the fire.
  **Seen in:** restoring the first backup into a local database called `restore_test` and comparing row counts, the sequence and the migration version.

- **Restore beside, not over** — restore into a new, empty database, check it, then point the app at it. The damaged database stays untouched, in case the backup is worse or you need something from it. Like moving house: check that the new place has water and power before you hand back the old keys.
  **Seen in:** the restore steps for this project, which never write to the live database.

- **What `pg_dump` leaves out** — a dump covers one database, but roles belong to the whole server, so they aren't in it. The dump still mentions them ("this table belongs to `shortlink_migrator`"), so create the roles before restoring, or expect `role ... does not exist` errors. `pg_restore --no-owner` skips the ownership commands, and everything belongs to whoever runs the restore. Like shipping furniture with name tags on it: the tags arrive, the people don't.
  **Seen in:** the two harmless errors about Neon's own `neon_superuser` role when restoring locally.

- **Database branch** — an instant copy of a database at a moment in time, like a git branch for data. It is cheap because it is *copy-on-write*: the branch shares the parent's data and stores only what changes afterwards. Use one to try a risky migration on real data, to give a pull request its own database, or as a restore point before a big change; delete it afterwards.
  **Seen in:** Neon branches, created from the console or by the Neon GitHub integration for each pull request.
