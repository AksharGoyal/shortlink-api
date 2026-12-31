# Working habits

Habits and design principles for keeping changes small, clear, safe and reviewable.

## Simplicity and safe defaults

- **YAGNI ("you aren't gonna need it")** — don't build or install something just in case. Add it when you need it. Every extra piece is something to maintain and keep safe.
  **Seen in:** dependencies added only when a feature needs them.

- **Single source of truth** — each fact lives in one place that everything else reads. Two copies drift apart. CI installs from the same `uv.lock` you use, and the pre-commit hook runs `uv run ruff`, so the ruff version has exactly one owner.
  **Seen in:** `uv sync --locked` in the workflows; `repo: local` hooks in `.pre-commit-config.yaml`.

- **Choose the option that's safe to get wrong** — when two designs are both reasonable, prefer the one that is cheaper to reverse. Creating a new code for every `POST` can later be changed to reuse codes (merging links); starting with shared codes and splitting them later means untangling links that several people depend on.
  **Seen in:** deciding what happens when the same URL is posted twice.

- **Fail loudly on bad input** — reject input that makes no sense instead of quietly guessing what was meant. Turning `limit=-5` into the default would hide a bug in the client; a `422` tells them right away.
  **Seen in:** `Query(20, ge=1, le=100)` on `GET /links`.

- **A silent fallback is a hidden failure** — code that quietly switches to a weaker mode when something is missing ("no `DATABASE_URL`, so keep links in memory") keeps working while doing the wrong thing. Locally that is a convenience; in production it means data lost on every restart and no error to warn you. Let required settings fail at startup in production, and keep fallbacks for development only.
  **Seen in:** early versions of the app using in-memory storage whenever `DATABASE_URL` was unset; it now refuses to start instead (see the next entry).

- **Opt in to the risky mode, not out of it** — make the safe behaviour the default and require an explicit setting for the shortcut. "Use memory unless `APP_ENV=production`" fails silently when someone forgets the flag; "require a database unless `STORAGE=memory`" fails loudly at startup instead. The same idea as fail closed, and as tests that set their own fake key: whatever is fake or unsafe is switched on on purpose, where you can see it.
  **Seen in:** the app refusing to start without `DATABASE_URL` unless `STORAGE=memory` is set for local development and tests.

- **Every retry loop needs an exit** — retrying is a good fix for rare failures (a random code that is already taken), but "retry forever" turns a bug or a full keyspace into a hang. Cap the attempts and fail clearly when they run out.
  **Seen in:** the bounded retry in `create_link`.

- **Look at the data before guessing** — when something fails, print or inspect the actual value before changing code. `print(body)` with `pytest -s` showed that `items` held strings, which explained the `TypeError` at once.
  **Seen in:** `uv run pytest -q -s -k list_links`.

- **Don't fetch what you already have** — after storing a value, return the value you stored instead of reading it back. On a database the read-back is an extra query, and its type (`str | None`) is looser than what you know (`str`).
  **Seen in:** `create_link` returning `url` instead of `repo.get(code)`.

- **Monolith vs microservices** — a *monolith* is one program deployed as one unit; *microservices* split the work into separate programs that talk over the network, each deployed on its own. A monolith is the right start: one deploy, one log, function calls instead of network calls. Splitting pays off when separate teams need to ship separately or parts need very different scaling, and it costs network failures, versioned APIs between services and harder debugging. Like a restaurant kitchen: one kitchen with stations works fine until there are so many cooks that a second building makes sense.
  **Seen in:** shortlink-api, a single FastAPI app on FastAPI Cloud.

- **Modular monolith** — still one deployable program, but split *inside* into modules that each own one job and talk through small interfaces. "Monolithic" is a problem when everything lives in one tangled file, not when everything ships together. Split a module out when a file mixes jobs that change for different reasons, or when you scroll to find things.
  **Seen in:** `main.py` (routes and startup) beside `repository.py` (storage), `ratelimit.py` (rate limiting), `auth.py` (admin key) and `codes.py` (short codes).

## Pull requests and git

- **One concern per pull request** — CI, pre-commit and a feature each get their own branch and PR. That is easier to review, gives one clear changelog line, and lets each be reverted alone.
  **Seen in:** the `ci/`, `chore/` and `feat/` branches.

- **Isolate the risky change** — put the change most likely to break things on its own, so a failure points straight at it. Majors get their own Dependabot PR; features, CI and pre-commit each get their own PR.
  **Seen in:** `update-types: ["minor", "patch"]` in `dependabot.yml`.

- **Automation needs a gate it can't skip** — a bot that opens PRs is only safe when a required check stands between it and `main`. Set up the gate before the bot.
  **Seen in:** the `protect-main` ruleset requiring `lint` and `test`, set up before Dependabot.

- **Check what's staged before committing** — `git commit` takes *everything* staged, not just the files you added last. An earlier `git add .` or an editor's "commit all" button can sweep code into a "docs" commit.

  ```bash
  git status                         # what changed, what's staged
  git diff --staged --stat           # files the commit will contain
  git restore --staged <file>        # take a file back out
  git show --stat                    # after committing: what the commit really holds
  ```

  **Seen in:** a "docs: …" commit that also carried `main.py` and tests into PR #9.

- **Check the diff, not the title** — a PR title and commit message only claim what changed; the file list shows what did. Before merging, look at the PR's *Files changed* tab or run `git show --stat`, and match every claim in the title to a file. A title that promises a fix whose file was never staged ships nothing and misleads whoever reads the history.
  **Seen in:** a merged PR titled "check pooled connections" that never included `main.py`, found afterwards and fixed in its own PR.

- **Don't reuse a branch after a squash merge** — a squash merge puts a *new* commit on `main` with the same changes. The old commits are still on your branch, so git sees both sides editing the same lines and the next PR from that branch conflicts. After merging, delete the branch and start the next work from fresh `main`. To rescue one, replay only the new commits: `git rebase --onto origin/main <last-merged-commit>`, then `git push --force-with-lease`.
  **Seen in:** PR #10 conflicting after PR #9 was squash-merged from the same branch.

- **`$'...'` and heredocs in the shell** — two ways to pass multi-line text to a command. `$'## Changes\n- item'` turns `\n` into a real newline (plain `'...'` would keep the backslash). A heredoc lets you type the lines for real:
  ```bash
  gh pr create --title "…" --body-file - <<'EOF'
  ## Changes
  - item
  EOF
  ```
  `--body-file -` means "read the body from standard input", and quoting `'EOF'` stops the shell from expanding backticks or `$` inside it.
  **Seen in:** the `gh pr create` commands used for this repo's PRs.

## Docs and releases

- **Write the README for the reader** — someone who has never seen the code decides in seconds whether they can use it. Say honestly what exists (not what's planned), give copy-pasteable commands that you have run yourself, show a real example request and response, and mention the setup step people forget (`pre-commit install`).
  **Seen in:** `README.md`.

- **README badges** — the small images at the top of a README. Each is a live image that reports one fact, and the useful ones answer a visitor's first questions: does it build (CI status), what does it need (Python version), can I use it (license), what tools does it use. A badge should be true and informative; star counts and a "release" badge before the first release add noise, not information. Keep it to a few: a *badge wall* on a young project signals more maturity than exists.
  Badges are drawn live each time someone views the page: the Lint and Test badges from the latest run (pinned with `?branch=main&event=push` so PR runs don't affect them), the Python badge from `requires-python` in `pyproject.toml`. A green Lint badge means the last run on `main` passed the format check, lint and type check; a green Test badge means the tests passed on Python 3.13, against Postgres. Nothing more.
  **Seen in:** the top of `README.md`; the CI badges come from GitHub, the others from shields.io.

- **Release when the contract is deliberate** — a release freezes behaviour that people will build on, whether you decided it or not. Before tagging, check:
  - the planned features are built and CI is green
  - the README describes what exists, and the changelog lists the changes
  - any behaviour you got by accident (like posting the same URL twice) is either decided and pinned by a test, or listed as a known limitation

  **Seen in:** the checklist before tagging `v0.1.0`.

- **Trunk-based development vs release branches** — two ways to release. *Trunk-based*: everything merges into `main`, and a release is a tag on `main`; it fits when only one version is ever live, like a web service. *Release branches* (`release/1.4`): cut a branch at release time and put only fixes on it; it fits when several versions are live at once, like Python 3.12 and 3.13 both getting bug fixes. Like a restaurant with one menu versus a publisher still reprinting corrected copies of last year's edition.
  **Seen in:** `deploy.yml` refusing tags whose commit isn't on `main`.

## Interfaces and types

How storage is swapped without touching the routes:

```text
 routes in main.py ──► LinkRepository (a Protocol: add, get, delete, list)
                            ├── InMemoryLinkRepository   tests, and STORAGE=memory locally
                            └── PostgresLinkRepository   production, and tests against Postgres
```

- **Interface** — a list of operations something promises to support (names, inputs, outputs), with no code inside. Callers depend on the list, not on how it is done, so any class that offers the same operations can be swapped in. Like a table schema: queries depend on the columns, not on whether the table lives in Postgres or Parquet.
  **Seen in:** `LinkRepository`, which says what link storage can do without saying how.

- **`Protocol` (structural typing)** — `typing.Protocol` writes an interface in Python. A class matches it just by having methods with the right names and types; it does not need to inherit from it. This is "duck typing" that the type checker can verify.

  ```python
  class LinkRepository(Protocol):
      def get(self, code: str) -> str | None: ...
      def add(self, code: str, url: str) -> bool: ...


  class InMemoryLinkRepository:  # no inheritance, still a LinkRepository
      def get(self, code: str) -> str | None: ...
      def add(self, code: str, url: str) -> bool: ...
  ```

  **Seen in:** `repository.py`.

- **Nominal vs structural typing** — *nominal*: a class fits a type because it says so (`class InMemoryLinkRepository(LinkRepository)`). *Structural*: it fits because it has the right methods, whatever its family tree. `Protocol` is structural, like a schema check that passes any table with the right columns. Inheriting from a `Protocol` is allowed and states the intent, but a missing method then silently falls back to the empty `...` body.
  **Seen in:** `InMemoryLinkRepository`, which does not inherit from `LinkRepository` but still fits it.

- **Type checker** — a tool (mypy, pyright, ty) that reads type hints and reports mismatches before the code runs. Python itself ignores hints at run time, so without a checker a `Protocol` or `-> str` is documentation that nothing enforces: a missing method only shows up as a crash on the request that needs it. Run one in pre-commit and CI like the linter.
  **Seen in:** `get_repo() -> LinkRepository`, the line a checker would flag if the repository lost a method; `uv run ty check` in `lint.yml` and `.pre-commit-config.yaml`.

- **Type narrowing** — a type checker follows your `if`s. Below an early `return`, it knows the `None` case is gone:

  ```python
  url = os.environ.get("DATABASE_URL")  # str | None
  if url is None:
      ...
      return
  ConnectionPool(url, ...)  # str here, so this type-checks
  ```

  When a branch can fall through with `None` still possible, the checker reports it, often catching a real logic bug rather than a typing nit.
  **Seen in:** ty flagging `ConnectionPool(url, ...)` with `url: str | None` because the `STORAGE=memory` case fell through to the pool code.

- **Dependency inversion** — high-level code (the routes, the business rules) should depend on an interface, and the low-level detail (a dict, Postgres) should implement it. Swapping the detail then needs no change to the high-level code. It is the "D" in SOLID.
  **Seen in:** routes taking a `LinkRepository`, so the same routes run on in-memory storage or Postgres.

- **Repository pattern** — hide storage behind an interface such as `add`, `get`, `delete` and `list`, so route code doesn't know whether links live in a dictionary or a database. Tests get a fresh, fast store, and moving to a real database means writing one new class. The cost is an extra layer, which tiny apps may not need.
  **Seen in:** `LinkRepository`, `InMemoryLinkRepository` and `PostgresLinkRepository` in `repository.py`.

- **Dependency injection, `Depends` and `dependency_overrides`** — dependency injection means a function declares what it needs and something else provides it, instead of building it inside. pytest fixtures work this way, and so does FastAPI: a route parameter declared with `Depends(get_repo)` is filled by calling `get_repo()` on every request. In tests, `app.dependency_overrides[get_repo] = lambda: fake` swaps in another provider for the whole app; clear it afterwards.
  **Seen in:** `repo: Repo` in every route; the `client` fixture in `conftest.py`.

- **One dependency per request (dependency caching)** — when several parts of one request ask for the same dependency, FastAPI calls the provider once and hands everyone the same object. So the `rate_limit` dependency and the `create_link` route share one `repo`, one connection and one transaction: the hit, the purge and the new link commit together, or roll back together if the request fails. Like a waiter who takes one order for the whole table instead of opening a new bill for each person.
  **Seen in:** `repo: Repo` in both `rate_limit` and `create_link`; `get_repo` yields one connection per request.

- **Provider function** — a function whose only job is to hand out a dependency, such as `get_repo()`. `Depends` needs something it can call, tests replace it through `dependency_overrides`, and it is where per-request setup goes (opening and closing a database connection) without the routes changing.
  **Seen in:** `get_repo` in `main.py`, which lends out a pooled connection when `DATABASE_URL` is set and the in-memory store under `STORAGE=memory`.

- **`Annotated[T, extra]`** — a type hint that carries extra information: the type is still `T` for editors and type checkers, while libraries read the extra part. FastAPI uses it for `Annotated[LinkRepository, Depends(get_repo)]`, and giving it a name (a type alias such as `Repo`) avoids repeating it on every route.
  **Seen in:** `Repo = Annotated[LinkRepository, Depends(get_repo, ...)]` in `main.py`.

- **`NamedTuple`** — a tuple whose positions have names: `link.url` instead of `link[0]`. Still a plain tuple underneath, so it compares with `==` and unpacks like one. Like a spreadsheet row with column headers, versus the same row with only column letters.
  **Seen in:** `Link(url, expires_at)` returned by `LinkRepository.get`.

## Correctness under concurrency and bad data

- **Check-then-act race** — "check whether X exists, then act on it" in two steps leaves a gap where another request can change X in between. One operation that does both and reports the result (`delete` returning `bool`, or an insert the database rejects on a duplicate key) closes the gap.
  **Seen in:** `delete_link` making one `repo.delete(code)` call instead of a check and then a delete; `create_link` calling `repo.add(code, url)` and using its `bool`, instead of `repo.get(code)` and then `repo.add`.

- **EAFP: just try, then handle the failure** — "easier to ask forgiveness than permission". Attempt the action and handle the "no" it reports, instead of checking first. The check can go stale before the action runs; the action's own answer cannot. The opposite style is LBYL, "look before you leap".

  ```python
  # LBYL: another request can take the code between the two lines
  if repo.get(code) is None:
      repo.add(code, url)

  # EAFP: one atomic call that reports whether it worked
  if repo.add(code, url):
      ...
  ```

  **Seen in:** `if code not in RESERVED_CODES and repo.add(code, url):` in `create_link`.

- **Make illegal states unrepresentable** — design types and schemas so invalid data cannot be stored at all, instead of relying on every piece of code to remember the rules. In a database that means constraints: `NOT NULL`, `PRIMARY KEY`, `UNIQUE`, `CHECK (code ~ '^[A-Za-z0-9]{6}$')`. A bug or a manual `INSERT` that breaks a rule fails loudly instead of leaving bad rows behind.
  **Seen in:** the constraints on the `links` table.

- **Defense in depth** — enforce an important rule in more than one layer, so one layer's bug doesn't let bad data through. The cost is that the rule now lives in two places, so keep them in step, ideally with a test.

  | Rule | API layer (Pydantic) | Database layer (`CHECK`) |
  |---|---|---|
  | URL is `http`/`https` | `HttpUrl` | `url ~ '^https?://'` |
  | URL at most 2048 characters | `UrlConstraints(max_length=2048)` | `length(url) <= 2048` |
  | code is 6 letters or digits | generated by `generate_code()` | `code ~ '^[A-Za-z0-9]{6}$'` |
  | code is not a reserved word | `RESERVED_CODES` | `code NOT IN ('health', ...)` |

  **Seen in:** `main.py` and the table definition. The URL length once drifted apart: `HttpUrl` allowed 2083 characters and the `CHECK` 2048, so URLs in between returned `500` until `UrlConstraints` brought them back in step.

## Code style

- **Nested calls vs explaining variables** — `repo.hit(client_key(request), window_start(now))` is a *nested call* (function composition): inner calls run first and their results are passed straight in. Giving each result a name on its own line (`key = client_key(request)`) is called an *explaining variable*; the refactorings that switch between the two are *inline variable* and *extract variable*. Nesting reads well when each inner call is short and its name already says what it returns; named lines read better when the expression is long, a value is used twice, or you want to inspect it in a debugger or a traceback. Like a recipe: "add the chopped onions" vs "chop the onions. Add them." Both are fine; pick what reads more clearly.
  **Seen in:** the `rate_limit` dependency in `main.py`.

- **Don't change a dict while looping over it** — deleting keys from a dict inside `for key in d:` raises `RuntimeError: dictionary changed size during iteration`. Collect what to delete first, then delete, or loop over a copy (`list(d)`). Like crossing names off a guest list someone else is reading aloud: make your list of cross-outs first, then apply them.
  **Seen in:** `InMemoryLinkRepository.purge_rate_limits` building `old` before deleting.

- **Import groups (`I001`)** — imports go in three blocks separated by a blank line: the standard library (`secrets`, `typing`), third-party packages (`fastapi`, `pydantic`), then your own package (`shortlink_api`), each sorted alphabetically. `ruff check --fix` sorts them for you.
  **Seen in:** the top of `main.py`.

## Documenting functions

- **Function design recipe** — write a function's examples, signature and description before its body, then test it. In Python, type hints are the signature, and the docstring holds the description, any preconditions and `>>>` examples. Like a cooking recipe: say what the dish is and what you need before the steps.
  **Seen in:** `client_key` in `ratelimit.py`.

- **Precondition** — something that must already be true when a function is called. The caller is responsible for it; the function doesn't check. Like "preheat the oven" at the top of a recipe: step 3 assumes you did.
  **Seen in:** the `Preconditions:` list on `LinkRepository.add`.

- **Doctest** — an example in a docstring, written as it would look in the Python shell, that a tool runs to check the answer still matches. Best for small functions with no outside dependencies. An example that never runs can go out of date unnoticed.
  **Seen in:** `>>> retry_after(...)` in `ratelimit.py`; `addopts = "--doctest-modules"` in `pyproject.toml`.

- **Module docstring** — a string on the first line of a Python file that says what the file is for. Unlike a `#` comment, Python keeps it, so `help(module)` shows it. A *module* is simply one `.py` file.
  **Seen in:** the first line of every file in `src/shortlink_api/`; Ruff's `D100` rule.
