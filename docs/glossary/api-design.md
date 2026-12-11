# API design

How the endpoints are shaped: URLs, methods, validation, status codes and list responses.

- **Resource-oriented design (REST)** — name the *things*, and let the HTTP method be the action. Instead of `/createLink`, you use `POST /links`. Think of a filing cabinet: `/links` is the whole drawer, `/links/abc123` is one folder.

  | Action | Request |
  |---|---|
  | Create a link | `POST /links` |
  | Read one link | `GET /links/{code}` |
  | List links | `GET /links` |
  | Delete a link | `DELETE /links/{code}` |

  **Seen in:** the routes in `src/shortlink_api/`.

- **Path parameter** — a part of the URL that is a value, not a fixed name. In `@app.get("/{code}")`, whatever comes after `/` is handed to the function as `code`. `/abc123` calls it with `code="abc123"`.
  **Seen in:** the redirect route in `src/shortlink_api/main.py`.

- **Route order and route shadowing** — FastAPI checks routes top to bottom and uses the first match. `/{code}` matches *any* single path segment, so a route declared below it with one segment, like `/health` or `/links`, is *shadowed*: it can never be reached. `GET /links` would be treated as a lookup for the code `"links"` and answer `404 Link not found`. Specific routes first, catch-alls last.
  **Seen in:** `/{code}` at the bottom of `main.py`; before `GET /links` existed, the list test got `{"detail": "Link not found"}` and failed with `KeyError: 'total'`.

- **Path segments and what can shadow what** — a segment is the part of a path between slashes: `/links/aB3x9Q` has two. A plain `{code}` matches exactly one segment and stops at `/`, and the router matches the method too. So `GET /{code}` can shadow `GET /links` (one segment, same method) but never `DELETE /links/{code}` (two segments, different method). The `{code:path}` converter is the exception: it matches slashes.
  **Seen in:** `/{code}` and `/links/{code}` living side by side in `main.py`.

- **Reserved words** — paths the app needs for itself (`health`, `links`, `docs`, `redoc`, `openapi.json`) that a short code must never take. A random 6-character code could come out as `health` and be unreachable forever. Only `health` can collide at today's length, but the set lists them all so changing `CODE_LENGTH` can't quietly open a hole.
  **Seen in:** `RESERVED_CODES` in `main.py`; `create_link` regenerates any code that is reserved or already taken.

- **Pydantic model (declarative validation)** — a class that *describes* valid input instead of checking it with `if` statements. `url: HttpUrl` alone rejects anything that isn't an `http` or `https` URL, before your function even runs. The same model also builds the `/docs` page.
  **Seen in:** `LinkCreate` in `src/shortlink_api/main.py`.

- **OpenAPI schema and `include_in_schema`** — FastAPI describes every route in a machine-readable OpenAPI document at `/openapi.json`. The interactive `/docs` page and client generators (tools that write code to call the API, for example a TypeScript client for a frontend) are built from it, so it works as the published contract. `include_in_schema=True` is the default; `False` keeps a working route out of the document. List what API users rely on; leave out conveniences and internals such as a redirect to the docs or a debug route.
  **Seen in:** `@app.get("/", include_in_schema=False)` redirecting to `/docs`.

- **201 vs 200** — `201 Created` says "something new now exists"; `200 OK` only says "here is a result". A create endpoint returns `201` so clients and tools can tell the difference.
  **Seen in:** `@app.post("/links", status_code=201)`.

- **`204 No Content`** — success with deliberately no body. It fits `DELETE`: once the link is gone there is nothing useful to send back, and `204` tells the client not to look for a body.
  **Seen in:** `DELETE /links/{code}`.

- **Redirect: 301 vs 302 vs 307** — all say "go to this other address", and the `Location` header says where. `301` means "moved for good", so browsers remember it and may stop asking you. `302` means "just for now", so browsers ask you every time. `307` is also temporary, but promises the client keeps the same method and body (a `POST` stays a `POST`); it is what FastAPI's `RedirectResponse` sends by default. We use `302` for short links, so we can count clicks and change a link's target later, and `307` for `/` → `/docs`, so we can replace it with a landing page later without browsers having cached the old answer.
  **Seen in:** the responses to `GET /{code}` and `GET /`; browser DevTools → Network → Status column.

- **`Location` header** — where a redirect actually says "go here". The status code (`302`) tells the browser *that* it should go somewhere; the `Location` header tells it *where*. Tests for a redirect check both.
  **Seen in:** `response.headers["location"]` in `tests/test_links.py`.

- **400 vs 422** — `400` means the request itself is broken (the JSON doesn't parse). `422` means it parsed, but the values break the rules (`"url": "not a url"`). FastAPI sends `422` for you when the body fails its model.
  **Seen in:** the invalid-URL tests in `tests/test_links.py`.

- **Your own 404 vs the framework's** — FastAPI answers `404 {"detail": "Not Found"}` for any path it doesn't know. A route that handles a missing link on purpose should say something different (`"Link not found"`), so a test can tell "my code said not found" from "there is no route at all".
  **Seen in:** `raise HTTPException(status_code=404, detail="Link not found")`.

- **Malformed vs missing (`400`/`422` vs `404`)** — `400` and `422` mean the request itself is wrong (bad JSON, a value that breaks a rule). `404` means the request is fine but the thing it names doesn't exist. `DELETE /links/aB3x9Q` for an unknown code is well-formed, so it's a `404`.
  **Seen in:** the delete and redirect routes returning `"Link not found"`.

- **`405 Method Not Allowed`** — the path matches a route, but not for this method. Once `DELETE /links/{code}` exists, `GET /links/aB3x9Q` answers `405` (with an `Allow: DELETE` header), not `404`.
  **Seen in:** `curl -i localhost:8000/links/aB3x9Q`.

- **`5xx` means the server failed** — `500 Internal Server Error` is the generic "something broke on our side"; `503 Service Unavailable` adds "temporarily, try again". When the server can't find a free code after its retries, that's not the client's fault, so it's a `503`, not a `400` or `422`.
  **Seen in:** `create_link` running out of attempts.

- **Pagination** — serving a long list a page at a time, instead of dumping everything in one go. *Offset* style (`?limit=20&offset=40`) is simple, like "skip 40 and give me 20", but slows down on huge lists and can repeat or skip items if new ones arrive. *Cursor* style (`?after=abc`) is like a bookmark: fast and stable, but you can't jump straight to page 50.
  This project chose offset in v0.1.0, when links lived in a dict that keeps insertion order and the data was small. The Postgres store keeps offset and orders by `id`. Cursor becomes worth it with long lists.
  **Seen in:** `GET /links?limit=20&offset=0`; the slice `[offset : offset + limit]` in the in-memory store and `ORDER BY id LIMIT %s OFFSET %s` in the Postgres one.

- **Limits on list endpoints** — a default (`20`) so clients get something sensible without asking, a maximum (`100`) so one request can't ask the server to build a giant response, and a `422` for nonsense like `limit=0` or `limit=-5`. Rejecting is better than quietly using the default, which would hide a bug in the client.
  **Seen in:** `limit: int = Query(20, ge=1, le=100)` (`ge` means "greater than or equal", `le` means "less than or equal").

- **Response envelope** — wrapping a list in an object: `{"items": [...], "total": 42}` instead of a bare `[...]`. The object can gain fields later (`limit`, a cursor) without breaking anyone; turning a bare list into an object is a breaking change. `total` counts everything, not just this page, so a client knows how many pages there are.
  **Seen in:** the `GET /links` response.

- **A response is a contract** — clients write code against the shape you return, so changing it can break them. Prefer objects with named fields (`{"code": ..., "url": ...}`) over positional lists (`["aB3x9Q", "https://…"]`): names are readable and new fields can be added safely.
  **Seen in:** each item in the `GET /links` response.

- **Every item carries its identifier** — each object in a list includes the id a client needs to act on it. Without `code`, a client listing links couldn't build the short URL or delete one.
  **Seen in:** `{"code": code, "url": url}` in `list_links`.

- **Empty page is `200`, not `404`** — asking for a page past the end of a list returns `200 {"items": [], "total": 2}`. The collection exists; that page just has nothing on it. `404` would claim the endpoint itself is missing, and clients that "fetch the next page until it is empty" rely on the `200`.
  **Seen in:** `GET /links?offset=5` with two links.

- **Idempotency** — a fancy word for "safe to repeat". Pressing an elevator's call button five times is the same as pressing it once. Creating a record five times is not. Networks drop replies, so clients retry, so the server must handle repeats.
  **Seen in:** HTTP method rules in the MDN HTTP reference.

- **Idempotency key** — a unique ticket number the client attaches to a request. If the same ticket shows up again, the server says "I already did that one" and returns the saved result instead of doing it twice.
  **Seen in:** the Stripe API docs on idempotent requests.

- **Uniqueness vs idempotency** — easy to mix up. *Uniqueness*: two different links get two different codes. *Idempotency*: sending the *same* request twice has the same effect as once. Whether posting the same URL twice makes one link or two is an idempotency choice.
  **Seen in:** the unique-codes test for `POST /links`.

- **Idempotent means same state, not same response** — `DELETE` is idempotent because deleting twice leaves the server in the same state as deleting once (the link is gone). The responses may differ: `204` the first time, `404` the second. This project returns `404` for a missing link so a typo'd code fails loudly instead of "succeeding".
  **Seen in:** `test_delete_unknown_link_returns_404`.

- **In-memory store** — keeping data in a plain Python object (here a `dict`) inside the running process. It is fast and needs no setup, but everything is lost when the server restarts, and each server process has its own copy. On a host that runs several replicas, a link created on one replica is a `404` on the others, and a redeploy or an idle shutdown wipes them all. So it is useful only for tests and local development, never in production. It was the only store in v0.1.0; since v0.2.0 the app uses Postgres whenever `DATABASE_URL` is set.
  **Seen in:** `InMemoryLinkRepository` in `repository.py`, used by `get_repo` in `main.py` when there is no database.
