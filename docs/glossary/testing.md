# Testing

Writing tests that can actually catch mistakes.

- **TDD (test-driven development)** — write the test first and watch it fail (*red*), write just enough code to make it pass (*green*), then tidy up (*refactor*). Seeing it fail first proves the test can catch a mistake. A test that has never failed might be testing nothing.
  **Seen in:** `tests/test_health.py` before `src/shortlink_api/main.py` existed.

- **Arrange / Act / Assert** — the three-step shape of a readable test: *arrange* the inputs, *act* by doing the one thing under test, *assert* that the result is what you expect.
  **Seen in:** any function in `tests/`.

- **Vacuous pass** — a test that passes for the wrong reason. A test expecting `404` from a route that doesn't exist yet passes today and breaks the day you build the route correctly. Guard against it by asserting something only your code produces, such as `{"detail": "Link not found"}` instead of FastAPI's default `Not Found`.
  **Seen in:** the first draft of the invalid-URL test.

- **Duplicate test name** — pytest finds tests by name (`test_*`). Two functions with the same name in one file means the second silently replaces the first, so one test never runs. Ruff flags it as `F811`.
  **Seen in:** `uv run ruff check`; `uv run pytest -v` lists what actually ran.

- **Parametrized test** — one test body run once per input, each reported separately, instead of copy-pasting the test.
  **Seen in:** `@pytest.mark.parametrize("bad_url", [...])` in `tests/test_links.py`.

- **Mutation testing (by hand)** — break the code on purpose (change `201` to `200`) and check that a test fails. One failing test is enough: the bug is "killed". Only the test that covers that behaviour should fail; if nothing fails, no test was really checking it.
  **Seen in:** flipping `status_code` in `main.py`; moving `/{code}` above `/health` fails only `test_health` (7 passed, 1 failed).

- **Following redirects in tests** — `TestClient` sends *every* request to your own app, even ones addressed to `https://example.com`. With `follow_redirects=True`, it follows your `302` back into your app, asks it for `/`, and hands you that answer (a `404`) with the real `302` hidden in `response.history`. Use `follow_redirects=False` and check the status and `Location` header yourself.
  **Seen in:** `client.get(f"/{code}", follow_redirects=False)`.

- **Fake it, then make it** — in TDD's green step, return a hard-coded value (`"abc123"`) to pass, then write a test the fake can't pass (two links must get different codes). Each real behaviour ends up pinned by a test.
  **Seen in:** the first version of `create_link`.

- **Shared state between tests** — every test talks to the same `links` dict, so links created by one test are still there in the next. A list test that expects 2 links might see 5, and the result depends on which tests ran first. Each test should start from a known, empty state.
  **Seen in:** the list tests in `tests/test_links.py`.
  **Fixed by:** giving each test a fresh repository through `dependency_overrides` (see *One fresh dependency per test*).

- **Fixture (`conftest.py`, `autouse`)** — setup code that pytest runs for you. `conftest.py` is loaded automatically for every test in its folder, and `autouse=True` runs the fixture before *every* test without asking. Ours empties the `links` dict, so every test starts clean.
  **Seen in:** `clear_links` in `tests/conftest.py`.

- **Assert the status first** — check `response.status_code` before reading the body. Otherwise a wrong route shows up as a confusing `KeyError: 'total'` instead of a clear `assert 404 == 200`. A failing test should point at the cause.
  **Seen in:** `test_list_links_returns_items_and_total`.

- **Boundary value testing** — test right at the edges of an allowed range, because off-by-one bugs (`<` vs `<=`) live there. For `1 ≤ limit ≤ 100`, the invalid edges are `0` and `101`, and the valid ones are `1` and `100`.
  **Seen in:** `@pytest.mark.parametrize("bad_limit", [0, -5, 101])`.

- **One test, one behaviour** — each test checks one thing, so its name says what broke when it fails. The unique-codes test uses two *different* URLs so it isn't also deciding what happens when the same URL is posted twice.
  **Seen in:** `test_create_link_returns_unique_codes`.

- **Test through the public API** — set up data the way a real client would (`POST /links`), not by writing into the `links` dict directly. The test then keeps working when the dict is replaced by a database.
  **Seen in:** the redirect and list tests creating links with `client.post`.

- **What `conftest.py` is for** — shared test setup, loaded automatically for its folder and every folder below:
  - *Shared fixtures*: one `client` fixture instead of `client = TestClient(app)` in every file. A test asks for it by naming it as a parameter (dependency injection).
  - *Teardown with `yield`*: code after `yield` runs after the test, even when the test fails.
  - *Scope*: `function` (default, once per test) keeps tests isolated; `session` (once per run) suits slow setup but lets state leak.
  - *Factory fixtures*: return a function such as `make_link(url)` so a test can create as many objects as it needs.
  **Seen in:** `tests/conftest.py`.

- **Setup and teardown with `yield`** — in a fixture, code before `yield` runs before the test, the test runs at the `yield`, and code after it runs once the test ends, pass or fail. `yield` makes the function a *generator* (it can pause and resume), which is how pytest wraps each test. Teardown earns its place when it releases something: closing a client, a database connection, a temp folder.
  **Seen in:** `clear_links` and `client` in `tests/conftest.py`.

- **Fixture caching** — within one test, pytest builds each fixture once and gives the same instance to everything that asks for it. `make_link` and the test both request `client`, so they talk to the same app. The default `function` scope means the next test gets fresh copies.
  **Seen in:** `make_link(client)` in `tests/conftest.py` and tests that take both `client` and `make_link`.

- **Seeing inside a test** — pytest hides `print` output unless the test fails or you pass `-s`. Other tools: `-k name` runs only matching tests, `-l` shows local variables on failure, `--pdb` opens a debugger at the failure, and `breakpoint()` pauses anywhere. Remove debugging prints before committing.
  **Seen in:** `uv run pytest -q -s -k offset_past_end`.

- **Test the effect, not just the response** — a `204` only proves the route answered. Following the delete with a `GET` that must return `404` proves the link is gone. Removing `del links[code]` left the status check passing and failed only on that follow-up (`302 == 404`).
  **Seen in:** `test_delete_link_returns_204_and_removes_it`.

- **Characterization test** — a test that pins down what the code *already* does, so the behaviour becomes a deliberate, documented decision instead of an accident. It passes the first time; its value is that a future change to that behaviour now fails loudly.
  **Seen in:** `test_create_same_url_twice_returns_different_codes`.

- **Monkeypatching (mocking)** — temporarily replacing a function in a test with a fake that returns what you choose, so you can force rare situations such as a random collision. pytest's built-in `monkeypatch` fixture restores the original after the test. The code under test needs a seam to patch: here, code generation is pulled out into `generate_code()`.
  **Seen in:** `monkeypatch.setattr("shortlink_api.main.generate_code", ...)`.

- **Pure refactor** — changing the shape of code without changing its behaviour; the existing tests must pass unchanged. Commit it separately from behaviour changes, so each commit does one thing.
  **Seen in:** `refactor: extract generate_code`.

- **Name the scenario, not just the outcome** — `test_always_return_503` says what happens; `test_create_link_returns_503_when_no_free_code` says when. In a failure report, the name is often all you read first.
  **Seen in:** the `503` test for running out of code attempts.

- **One fresh dependency per test** — override the provider to return *the same* new object for every request in a test: `repo = InMemoryLinkRepository()` then `dependency_overrides[get_repo] = lambda: repo`. Passing the class itself (`= InMemoryLinkRepository`) builds a new, empty store on every request, so a link created by `POST` is gone for the next `GET`.
  **Seen in:** the `client` fixture in `tests/conftest.py`.

- **Contract tests** — one set of tests that every implementation of an interface must pass, run against each of them (a pytest fixture with `params=["memory", "postgres"]`). They catch implementations drifting apart, such as one returning newest-first while the other returns oldest-first. Choose test data that tells the behaviours apart: inserting `ccc333, aaa111, bbb222` fails if a store sorts by code instead of insertion order.
  **Seen in:** `tests/test_repository.py` and the `repo` fixture.

- **Separate test database** — tests connect to their own database (`TEST_DATABASE_URL`), migrated to the latest schema at the start of the run, never to the one you develop against. Otherwise leftover dev rows break assertions like `count() == 0`, and a test that forgets to roll back changes your data.
  **Seen in:** the `test_database_url` fixture in `tests/conftest.py`.

- **Teardown in `finally`** — code after `yield` in a fixture is cleanup; wrapping the `yield` in `try/finally` makes the cleanup run even if something goes wrong while the fixture is being torn down. For a database fixture the cleanup is `conn.rollback()`, which matters because psycopg's `with connect(...)` block commits on exit.
  **Seen in:** the `repo` fixture.

- **A skip in CI is a silent pass** — a skipped test didn't run, but the build still goes green. Skipping when a database isn't configured is friendly on a laptop and dangerous in CI, where a deleted `env:` line would quietly stop testing Postgres. Turn the skip into a failure when `CI` is set (GitHub Actions sets `CI=true`), and run `pytest -rs` so skips are listed.
  **Seen in:** the `test_database_url` fixture and `uv run pytest -rs` in `test.yml`.
