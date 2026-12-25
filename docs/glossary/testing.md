# Testing

Writing tests that catch mistakes: habits, pytest fixtures, and testing against a real database.

## Habits

- **TDD (test-driven development)** — write the test first and watch it fail (*red*), write just enough code to make it pass (*green*), then tidy up (*refactor*). Seeing it fail first proves the test can catch a mistake. A test that has never failed might be testing nothing.
  **Seen in:** `tests/test_health.py` before `src/shortlink_api/main.py` existed.

- **Fake it, then make it** — in TDD's green step, return a hard-coded value (`"abc123"`) to pass, then write a test the fake can't pass (two links must get different codes). Each real behaviour ends up pinned by a test.
  **Seen in:** the first version of `create_link`.

- **Arrange / Act / Assert** — the three-step shape of a readable test: *arrange* the inputs, *act* by doing the one thing under test, *assert* that the result is what you expect.
  **Seen in:** any function in `tests/`.

- **One test, one behaviour** — each test checks one thing, so its name says what broke when it fails. The unique-codes test uses two *different* URLs so it isn't also deciding what happens when the same URL is posted twice.
  **Seen in:** `test_create_link_returns_unique_codes`.

- **Name the scenario, not just the outcome** — `test_always_return_503` says what happens; `test_create_link_returns_503_when_no_free_code` says when. In a failure report, the name is often all you read first.
  **Seen in:** the `503` test for running out of code attempts.

- **Warnings as errors** — a warning is a library saying "this works, but something's wrong". Left alone, it scrolls past in test output and nobody reads it. Setting pytest's `filterwarnings = ["error"]` makes any warning fail the test, so it gets fixed while it's fresh. Like a smoke alarm that stops you rather than one you learn to ignore.
  **Seen in:** `[tool.pytest.ini_options]` in `pyproject.toml`, added after a duplicate operation ID warning went unnoticed through the 0.6.0 release.

## Tests that catch bugs

- **Assert the status first** — check `response.status_code` before reading the body. Otherwise a wrong route shows up as a confusing `KeyError: 'total'` instead of a clear `assert 404 == 200`. A failing test should point at the cause.
  **Seen in:** `test_list_links_returns_items_and_total`.

- **Vacuous pass** — a test that passes for the wrong reason, so it would keep passing if the code under test broke. Two ways it happened here:
  - A test expected `404` from a route that didn't exist yet. FastAPI's own `404` satisfied it. Assert something only your code produces, such as `{"detail": "Link not found"}`.
  - "Wrong key → `401`" passed with no key configured, because the "key not set" check refused first and the comparison never ran. Set up exactly the state the test is about (a configured key), so only the behaviour under test can make it pass.

  **Seen in:** the first invalid-URL test; `@pytest.mark.usefixtures("admin_headers")` on the wrong-key test.

- **Mutation testing (by hand)** — break the code on purpose (change `201` to `200`) and check that a test fails. One failing test is enough: the bug is "killed". Only the test that covers that behaviour should fail; if nothing fails, no test was really checking it.
  **Seen in:** flipping `status_code` in `main.py`; moving `/{code}` above `/health` fails only `test_health` (7 passed, 1 failed).

- **Characterization test** — a test that pins down what the code *already* does, so the behaviour becomes a deliberate, documented decision instead of an accident. It passes the first time; its value is that a future change to that behaviour now fails loudly.
  **Seen in:** `test_create_same_url_twice_returns_different_codes`.

## Covering more cases

- **Parametrized test** — one test body run once per input, each reported separately, instead of copy-pasting the test.
  **Seen in:** `@pytest.mark.parametrize("bad_url", [...])` in `tests/test_links.py`.

- **Boundary value testing** — test right at the edges of an allowed range, because off-by-one bugs (`<` vs `<=`) live there. For `1 ≤ limit ≤ 100`, the invalid edges are `0` and `101`, and the valid ones are `1` and `100`.
  **Seen in:** `@pytest.mark.parametrize("bad_limit", [0, -5, 101])`.

- **Duplicate test name** — pytest finds tests by name (`test_*`). Two functions with the same name in one file means the second silently replaces the first, so one test never runs. Ruff flags it as `F811`.
  **Seen in:** `uv run ruff check`; `uv run pytest -v` lists what actually ran.

## Testing an API

- **`TestClient`** — FastAPI's pretend browser. It turns `client.get("/health")` into the same description of a request that a real server would hand to the app, calls the app directly as a function, and packs the answer into a `response`. No server, port or network is involved, so tests are fast. Using it in a `with` block also runs the app's startup and shutdown code. Like testing a restaurant kitchen by passing orders through the hatch, without opening the dining room.
  **Seen in:** the `client` fixture in `tests/conftest.py`.

- **Test through the public API** — set up data the way a real client would (`POST /links`), not by writing into the store directly. The test then keeps working when the store changes, such as a dict being replaced by a database.
  **Seen in:** the redirect and list tests creating links with `client.post`.

- **Test the effect, not just the response** — a `204` only proves the route answered. Following the delete with a `GET` that must return `404` proves the link is gone. Removing `del links[code]` left the status check passing and failed only on that follow-up (`302 == 404`).
  **Seen in:** `test_delete_link_returns_204_and_removes_it`.

- **Following redirects in tests** — `TestClient` sends *every* request to your own app, even ones addressed to `https://example.com`. With `follow_redirects=True` it follows your `302` back into your app and hands you that answer (a `404`), with the real `302` hidden in `response.history`. Check the redirect yourself:

  ```python
  response = client.get(f"/{code}", follow_redirects=False)
  assert response.status_code == 302
  assert response.headers["location"] == "https://example.com/"
  ```

  **Seen in:** `test_redirect_to_original_url`.

- **Seeing inside a test** — pytest hides `print` output unless the test fails. Remove debugging prints before committing.

  | Option | Does |
  |---|---|
  | `-s` | show `print` output |
  | `-k name` | run only tests whose name matches |
  | `-l` | show local variables on failure |
  | `-rs` | list skipped tests and why |
  | `--pdb` | open a debugger at the failure |
  | `breakpoint()` (in code) | pause right there |

  **Seen in:** `uv run pytest -q -s -k offset_past_end`.

## pytest fixtures

What pytest does around every test that asks for `client`:

```text
 setup     client fixture: STORAGE=memory, fresh in-memory repo, start the app
   │       admin_headers fixture: ADMIN_API_KEY=test-key
   ▼
 test      arrange → act → assert, using what the fixtures returned
   │
   ▼
 teardown  code after `yield` runs, pass or fail; monkeypatch undoes its env changes
```

- **Fixture and `conftest.py`** — a fixture is setup code that pytest runs for you. A test asks for one by naming it as a parameter (dependency injection). `conftest.py` holds shared test setup and is loaded automatically for every test in its folder and every folder below:
  - *Shared fixtures*: one `client` fixture instead of `client = TestClient(app)` in every file.
  - *`autouse=True`*: runs the fixture before *every* test without being asked. An early `clear_links` fixture used it to empty the `links` dict so every test started clean.
  - *Scope*: `function` (default, once per test) keeps tests isolated; `session` (once per run) suits slow setup but lets state leak.
  - *Factory fixtures*: return a function such as `make_link(url)` so a test can create as many objects as it needs.
  **Seen in:** `tests/conftest.py`.

- **Setup and teardown with `yield`** — in a fixture, code before `yield` runs before the test, the test runs at the `yield`, and code after it runs once the test ends, pass or fail. `yield` makes the function a *generator* (it can pause and resume), which is how pytest wraps each test.

  ```python
  @pytest.fixture
  def client(monkeypatch):
      monkeypatch.setenv("STORAGE", "memory")  # setup
      app.dependency_overrides[get_repo] = lambda: repo
      with TestClient(app) as test_client:
          yield test_client  # the test runs here
      app.dependency_overrides.clear()  # teardown
  ```

  **Seen in:** `client` in `tests/conftest.py`.

- **Teardown in `finally`** — wrapping the `yield` in `try/finally` makes the cleanup run even if something goes wrong while the fixture is being torn down. For a database fixture the cleanup is `conn.rollback()`, which matters because psycopg's `with connect(...)` block commits on exit.
  **Seen in:** the `repo` fixture.

- **Fixture caching (and its trap)** — within one test, pytest builds each fixture once and hands the same object to everything that asks for it. `make_link` and the test both request `client`, so they talk to the same app; the next test gets fresh copies. The trap: if one fixture changes that shared object (adds a default header to `client`), the change reaches every other user of it in that test. Build a separate object when you need different behaviour.
  **Seen in:** `make_link(client)` in `tests/conftest.py`.

- **Tests use fake secrets** — a test sets its own made-up secret (`"test-key"`) instead of reading the real one from the env file. Tests then pass anywhere (CI has no access to your real key), the real key never appears in test output or CI logs, and changing the real key never breaks a test.
  **Seen in:** the `admin_headers` fixture setting `ADMIN_API_KEY` to `"test-key"`.

## Isolation, fakes and the environment

- **Shared state between tests** — when every test talks to the same store, links created by one test are still there in the next. A list test that expects 2 links might see 5, and the result depends on which tests ran first. Each test should start from a known, empty state.
  **Seen in:** the list tests in `tests/test_links.py`, back when every test shared one `links` dict.
  **Fixed by:** giving each test a fresh repository through `dependency_overrides` (see the next entry).

- **One fresh dependency per test** — override the provider to return *the same* new object for every request in a test.

  ```python
  repo = InMemoryLinkRepository()
  app.dependency_overrides[get_repo] = lambda: repo  # right: one store per test
  app.dependency_overrides[get_repo] = (
      InMemoryLinkRepository  # wrong: a new, empty store per request
  )
  ```

  With the wrong version, a link created by `POST` is gone for the next `GET`.
  **Seen in:** the `client` fixture in `tests/conftest.py`.

- **Monkeypatching (mocking)** — temporarily replacing a function in a test with a fake that returns what you choose, so you can force rare situations such as a random collision. pytest's built-in `monkeypatch` fixture restores the original after the test. The code under test needs a seam to patch: here, code generation is pulled out into `generate_code()`.
  **Seen in:** `monkeypatch.setattr("shortlink_api.main.generate_code", ...)`.

- **Return value vs side effect** — a function's *return value* is what it hands back to the caller. A *side effect* is any change it makes to the world outside itself: setting an environment variable, writing a database row, printing, sending a request. `len(x)` only returns; `print(x)` only has a side effect; `dict.pop(k)` does both. Side effects are why tests need setup and cleanup, and why "pure" functions (return value only) are the easiest to test.
  **Seen in:** the `admin_headers` fixture, whose side effect sets `ADMIN_API_KEY` and whose return value is the header to send.

- **`monkeypatch.setenv` / `delenv`** — set or remove an environment variable for one test only; pytest restores the original afterwards. Use it to test code that reads settings from the environment, without touching your real shell or env file.

  ```python
  def test_admin_routes_refuse_when_key_not_configured(client, monkeypatch):
      monkeypatch.delenv(
          "ADMIN_API_KEY", raising=False
      )  # raising=False: fine if already unset
      response = client.delete("/links/abc123", headers={"X-API-Key": "anything"})
      assert response.status_code == 401
  ```

  **Seen in:** the `admin_headers` fixture, and the tests above.

- **Fixture as a parameter vs `usefixtures`** — both run the fixture before the test. A parameter also hands its return value to the test; `usefixtures` only runs it, for its side effect. Use a parameter when the test reads the value, `usefixtures` when it only needs the setup: the difference then tells the reader something.

  ```python
  def test_delete_link_returns_204(client, make_link, admin_headers):  # needs the value
      code = make_link()["code"]
      assert client.delete(f"/links/{code}", headers=admin_headers).status_code == 204


  @pytest.mark.usefixtures("admin_headers")  # needs only the server's key configured
  def test_list_without_key(client):
      assert client.get("/links").status_code == 401
  ```

  **Seen in:** the admin tests in `tests/test_links.py`.

- **Documentation IP addresses** — address ranges reserved for examples and tests; they never belong to a real machine, the way `555` phone numbers in films never ring anyone. Using them means a test can't accidentally point at, or expose, a real person's address.

  | Range | Kind |
  |---|---|
  | `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` | IPv4 (RFC 5737) |
  | `2001:db8::/32` | IPv6 (RFC 3849) |

  `example.com` is the same idea for domain names.
  **Seen in:** `tests/test_ratelimit.py` (`198.51.100.1`, `203.0.113.7`, `2001:db8:1:2::aaaa`).

- **Building a request by hand (ASGI scope)** — a function that only reads a request's headers or client address doesn't need a server or `TestClient`: build a `Request` from a small dict, the *scope*, which is the raw description an ASGI server hands to the app. Header names and values are bytes. Like testing a letter-sorting rule by writing an envelope yourself instead of waiting for the post.

  ```python
  Request(
      {
          "type": "http",
          "headers": [(b"cf-connecting-ip", b"203.0.113.7")],
          "client": ("198.51.100.1", 1234),
      }
  )
  ```

  **Seen in:** `make_request` in `tests/test_ratelimit.py`.

- **Injecting the clock** — code that reads the current time directly (`datetime.now()`) can only be tested by waiting, so a "resets after a minute" test would `sleep(60)` and slow the suite forever. Make "now" a dependency instead, and let tests replace it with fixed times: "a minute later" is then just a different value, and the test takes milliseconds. Like rehearsing a play with the clock hands set by the stage crew instead of waiting for the real hour.

  ```python
  def rate_limit(
      request: Request, repo: Repo, now: Annotated[datetime, Depends(utc_now)]
  ) -> None: ...


  app.dependency_overrides[utc_now] = lambda: T0  # in a test: time stands still at T0
  ```

  **Seen in:** `freeze_time()` in `tests/test_links.py`; `utc_now` in `ratelimit.py`.

## Refactoring and multiple implementations

- **Pure refactor** — changing the shape of code without changing its behaviour; the existing tests must pass unchanged. Commit it separately from behaviour changes, so each commit does one thing.
  **Seen in:** `refactor: extract generate_code`.

- **Contract tests** — one set of tests that every implementation of an interface must pass, run against each of them (a pytest fixture with `params=["memory", "postgres"]`). They catch implementations drifting apart, such as one returning newest-first while the other returns oldest-first. Choose test data that tells the behaviours apart: inserting `ccc333, aaa111, bbb222` fails if a store sorts by code instead of insertion order.
  **Seen in:** `tests/test_repository.py` and the `repo` fixture.

## Testing against a real database

- **Testing a migration on existing rows** — a test can go back in time: downgrade to the revision before a migration, insert a row the old way, upgrade, then check what happened to that row. That proves the migration handles data that was already there, which an empty test database never shows. Like checking that a renovation didn't damage the furniture: you need furniture in the room first.
  **Seen in:** `test_existing_links_expire_7_days_after_migration` in `tests/test_migrations.py`.

- **Separate test database** — tests connect to their own database (`TEST_DATABASE_URL`), migrated to the latest schema at the start of the run, never to the one you develop against. Otherwise leftover dev rows break assertions like `count() == 0`, and a test that forgets to roll back changes your data.
  **Seen in:** the `test_database_url` fixture in `tests/conftest.py`; `shortlink_test`, created by `db/init/01-roles.sql`.

- **A skip in CI is a silent pass** — a skipped test didn't run, but the build still goes green. Skipping when a database isn't configured is friendly on a laptop and dangerous in CI, where a deleted `env:` line would quietly stop testing Postgres. Turn the skip into a failure when `CI` is set (GitHub Actions sets `CI=true`), and run `pytest -rs` so skips are listed.
  **Seen in:** the `test_database_url` fixture and `uv run pytest -rs` in `test.yml`.
