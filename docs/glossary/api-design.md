# API design

How the endpoints are shaped: URLs, methods, status codes and validation.

- **Resource-oriented design (REST)** — name the *things*, and let the HTTP method be the action. Instead of `/createLink`, you use `POST /links`. Think of a filing cabinet: `/links` is the whole drawer, `/links/abc123` is one folder.

  | Action | Request |
  |---|---|
  | Create a link | `POST /links` |
  | Read one link | `GET /links/{code}` |
  | List links | `GET /links` |
  | Delete a link | `DELETE /links/{code}` |

  **Seen in:** the routes in `src/shortlink_api/`.

- **Redirect: 301 vs 302** — both say "go to this other address". `301` means "moved for good", so browsers remember it and may stop asking you. `302` means "just for now", so browsers ask you every time. We use `302` so we can count clicks and change a link's target later.
  **Seen in:** the response to `GET /{code}`; browser DevTools → Network → Status column.

- **`Location` header** — where a redirect actually says "go here". The status code (`302`) tells the browser *that* it should go somewhere; the `Location` header tells it *where*. Tests for a redirect check both.
  **Seen in:** `response.headers["location"]` in `tests/test_links.py`.

- **Path parameter** — a part of the URL that is a value, not a fixed name. In `@app.get("/{code}")`, whatever comes after `/` is handed to the function as `code`. `/abc123` calls it with `code="abc123"`.
  **Seen in:** the redirect route in `src/shortlink_api/main.py`.

- **Route order and catch-all routes** — FastAPI checks routes top to bottom and uses the first match. `/{code}` matches *any* single path segment, so it must come last; placed above `/health`, it would treat `health` as a short code. Specific routes first, catch-alls last. A future `GET /links` must also sit above it.
  **Seen in:** `/{code}` at the bottom of `main.py`; moving it up makes `test_health` fail.

- **Reserved words** — paths the app needs for itself (`health`, `docs`, `links`) that a short code must never take. A random 6-letter code could, in theory, come out as `health` and be unreachable forever. Shorteners keep a list of reserved words and reject or regenerate codes that hit one.
  **Seen in:** the `# TODO: handle collision` in `create_link`.

- **Your own 404 vs the framework's** — FastAPI answers `404 {"detail": "Not Found"}` for any path it doesn't know. A route that handles a missing link on purpose should say something different (`"Link not found"`), so a test can tell "my code said not found" from "there is no route at all".
  **Seen in:** `raise HTTPException(status_code=404, detail="Link not found")`.

- **201 vs 200** — `201 Created` says "something new now exists"; `200 OK` only says "here is a result". A create endpoint returns `201` so clients and tools can tell the difference.
  **Seen in:** `@app.post("/links", status_code=201)`.

- **400 vs 422** — `400` means the request itself is broken (the JSON doesn't parse). `422` means it parsed, but the values break the rules (`"url": "not a url"`). FastAPI sends `422` for you when the body fails its model.
  **Seen in:** the invalid-URL tests in `tests/test_links.py`.

- **Pydantic model (declarative validation)** — a class that *describes* valid input instead of checking it with `if` statements. `url: HttpUrl` alone rejects anything that isn't an `http` or `https` URL, before your function even runs. The same model also builds the `/docs` page.
  **Seen in:** `LinkCreate` in `src/shortlink_api/main.py`.

- **Uniqueness vs idempotency** — easy to mix up. *Uniqueness*: two different links get two different codes. *Idempotency*: sending the *same* request twice has the same effect as once. Whether posting the same URL twice makes one link or two is an idempotency choice.
  **Seen in:** the unique-codes test for `POST /links`.

- **Idempotency** — a fancy word for "safe to repeat". Pressing an elevator's call button five times is the same as pressing it once. Creating a record five times is not. Networks drop replies, so clients retry, so the server must handle repeats.
  **Seen in:** HTTP method rules in the MDN HTTP reference.

- **Idempotency key** — a unique ticket number the client attaches to a request. If the same ticket shows up again, the server says "I already did that one" and returns the saved result instead of doing it twice.
  **Seen in:** the Stripe API docs on idempotent requests.

- **Pagination** — serving a long list a page at a time, instead of dumping everything in one go. *Offset* style (`?limit=20&offset=40`) is simple, like "skip 40 and give me 20", but slows down on huge lists and can repeat or skip items if new ones arrive. *Cursor* style (`?after=abc`) is like a bookmark: fast and stable, but you can't jump straight to page 50.
  **Seen in:** `GET /links` once it is implemented.
