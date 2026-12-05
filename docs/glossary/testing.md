# Testing

Writing tests that can actually catch mistakes.

- **TDD (test-driven development)** — write the test first and watch it fail (*red*), write just enough code to make it pass (*green*), then tidy up (*refactor*). Seeing it fail first proves the test can catch a mistake. A test that has never failed might be testing nothing.
  **Seen in:** `tests/test_health.py` before `src/shortlink_api/main.py` existed.

- **Arrange / Act / Assert** — the three-step shape of a readable test: *arrange* the inputs, *act* by doing the one thing under test, *assert* that the result is what you expect.
  **Seen in:** any function in `tests/`.

- **Vacuous pass** — a test that passes for the wrong reason. A test expecting `404` from a route that doesn't exist yet passes today and breaks the day you build the route correctly.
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
