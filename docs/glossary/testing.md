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
