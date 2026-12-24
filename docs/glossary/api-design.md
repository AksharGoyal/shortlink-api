# API design

How the endpoints are shaped: URLs, methods, validation, status codes and list responses.

## Routes and URLs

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

- **Route order and route shadowing** — FastAPI checks routes top to bottom and uses the first match. `/{code}` matches *any* single path segment, so a one-segment route declared below it can never be reached: it is *shadowed*. Specific routes first, catch-alls last.

  ```python
  @app.get("/{code}")  # catch-all first: wrong
  def redirect(code: str): ...


  @app.get("/links")  # never reached; GET /links is treated as code "links" → 404
  def list_links(): ...
  ```

  **Seen in:** `/{code}` at the bottom of `main.py`; before `GET /links` existed, the list test got `{"detail": "Link not found"}` and failed with `KeyError: 'total'`.

- **Path segments and what can shadow what** — a segment is the part of a path between slashes: `/links/aB3x9Q` has two. A plain `{code}` matches exactly one segment and stops at `/`, and the router matches the method too. So `GET /{code}` can shadow `GET /links` (one segment, same method) but never `DELETE /links/{code}` (two segments, different method). The `{code:path}` converter is the exception: it matches slashes.
  **Seen in:** `/{code}` and `/links/{code}` living side by side in `main.py`.

- **Reserved words** — paths the app needs for itself (`health`, `links`, `docs`, `redoc`, `openapi.json`) that a short code must never take. A random 6-character code could come out as `health` and be unreachable forever. Only `health` can collide at today's length, but the set lists them all so changing `CODE_LENGTH` can't quietly open a hole.
  **Seen in:** `RESERVED_CODES` in `codes.py`; `create_link` regenerates any code that is reserved or already taken.

- **API versioning (`/v1`)** — putting a version in the URL, so the contract can change later without breaking clients that rely on the old one: a future `/v2/links` can live next to `/v1/links`. Only the API moves under it; short links stay at the root, because `sho.rt/aB3x9Q` must stay short, and `/health` belongs to the hosting, not the contract. Like a building adding a new wing instead of rebuilding the old one while people are inside.
  **Seen in:** `POST /v1/links` and friends in 0.8.0.

- **`APIRouter`** — a group of routes defined together and attached to the app in one line, optionally under a shared prefix. `APIRouter(prefix="/v1")` makes every route in it start with `/v1`, so the prefix is written once. `app.include_router` copies the routes that exist *at that moment*, so call it after defining them; a route added later is silently missing. Like a Flask blueprint.
  **Seen in:** the `/v1` routes in `main.py`.

## Validation and the published contract

- **Pydantic model (declarative validation)** — a class that *describes* valid input instead of checking it with `if` statements. `url: HttpUrl` alone rejects anything that isn't an `http` or `https` URL, before your function even runs. The same model also builds the `/docs` page.
  **Seen in:** `LinkCreate` in `src/shortlink_api/main.py`.

- **OpenAPI schema and `include_in_schema`** — FastAPI describes every route in a machine-readable OpenAPI document at `/openapi.json`. The interactive `/docs` page and client generators (tools that write code to call the API, for example a TypeScript client for a frontend) are built from it, so it works as the published contract. `include_in_schema=True` is the default; `False` keeps a working route out of the document. List what API users rely on; leave out conveniences and internals such as a redirect to the docs or a debug route.
  **Seen in:** `@app.get("/", include_in_schema=False)` redirecting to `/docs`.

- **Documented error responses** — the published contract should list how a request can fail, not only what success looks like, so people and client generators can handle errors without triggering them first. The documented format has to match what's really sent: FastAPI's `model=` shortcut would label these errors `application/json`, while the API sends `application/problem+json`. Like a medicine leaflet that lists the side effects, not just the benefits.
  **Seen in:** `error_docs` in `main.py`, passed to each route as `responses=`.

- **Additive change** — adding a field to a response doesn't break existing clients, because they ignore fields they don't know; renaming or removing one does, and needs a new API version. Like adding a column to a table: queries that name their columns keep working.
  **Seen in:** `expires_at` joining the `GET /v1/links` items without leaving `/v1`.

- **Operation ID** — each endpoint's unique name in the OpenAPI schema, such as `health_check_health_get`. Tools that generate client code from the schema turn each one into a function name, so two endpoints sharing an ID would mean two functions with the same name. Like two houses on one street with the same number: the post can't be delivered.
  **Seen in:** `/health` getting separate `@app.get` and `@app.head` decorators, with `HEAD` left out of the docs.

## Status codes

Which code a request gets, roughly in the order the app decides:

```text
 request arrives
  ├─ no route for this path .................. 404 Not Found (FastAPI's own)
  ├─ path exists, method doesn't ............. 405 Method Not Allowed
  ├─ admin route without a valid key ......... 401 Unauthorized
  ├─ body or query breaks the rules .......... 422 Unprocessable Entity
  ├─ the code it names doesn't exist ......... 404 "Link not found" (ours)
  ├─ the server couldn't do it ............... 503 Service Unavailable
  └─ success ................................. 201 created · 204 deleted · 302 redirect · 200 otherwise
```

- **201 vs 200** — `201 Created` says "something new now exists"; `200 OK` only says "here is a result". A create endpoint returns `201` so clients and tools can tell the difference.
  **Seen in:** `@app.post("/links", status_code=201)`.

- **`204 No Content`** — success with deliberately no body. It fits `DELETE`: once the link is gone there is nothing useful to send back, and `204` tells the client not to look for a body.
  **Seen in:** `DELETE /links/{code}`.

- **Redirect: 301 vs 302 vs 307** — all say "go to this other address", and the `Location` header says where.

  | Code | Meaning | Browser caches it? | Used here for |
  |---|---|---|---|
  | `301` | moved for good | yes, may stop asking you | nothing (hard to undo) |
  | `302` | moved for now | no, asks every time | short links: count clicks, change targets later |
  | `307` | moved for now, keep the same method and body | no | `/` → `/docs` (FastAPI's `RedirectResponse` default) |

  **Seen in:** the responses to `GET /{code}` and `GET /`; browser DevTools → Network → Status column.

- **`Location` header** — where a redirect actually says "go here". The status code (`302`) tells the browser *that* it should go somewhere; the `Location` header tells it *where*. Tests for a redirect check both.
  **Seen in:** `response.headers["location"]` in `tests/test_links.py`.

- **400 vs 422 vs 404** — `400`: the request itself is broken (the JSON doesn't parse). `422`: it parsed, but a value breaks the rules (`"url": "not a url"`); FastAPI sends it for you when the body fails its model. `404`: the request is fine, but the thing it names doesn't exist, so `DELETE /links/aB3x9Q` for an unknown code is a `404`, not a `400`.
  **Seen in:** the invalid-URL tests; the delete and redirect routes returning `"Link not found"`.

- **Your own 404 vs the framework's** — FastAPI answers `404 {"detail": "Not Found"}` for any path it doesn't know. A route that handles a missing link on purpose should say something different (`"Link not found"`), so a test can tell "my code said not found" from "there is no route at all".
  **Seen in:** `raise HTTPException(status_code=404, detail="Link not found")`.

- **`405 Method Not Allowed`** — the path matches a route, but not for this method. Once `DELETE /links/{code}` exists, `GET /links/aB3x9Q` answers `405` (with an `Allow: DELETE` header), not `404`.
  **Seen in:** `curl -i localhost:8000/links/aB3x9Q`.

- **`410 Gone`** — "this existed, but it's gone for good". Different from `404`, which says "never heard of it". A library telling you "that book was withdrawn" instead of "we never had it": the reader knows not to keep looking. Once the expired row is deleted, the server no longer remembers it, and the answer falls back to `404`.
  **Seen in:** `GET /{code}` for a link past its `expires_at` (0.6.0).

- **Grace period** — keeping something for a while after it stops working, before deleting it for good. Expired links stay in the table for 30 days, so visitors get a clear `410` instead of a confusing `404`. Like a shop that keeps a "we've moved" sign on the door for a month before taking it down.
  **Seen in:** `PURGE_AFTER = timedelta(days=30)` and `repo.purge_expired(now - PURGE_AFTER)` in `create_link`.

- **`5xx` means the server failed** — `500 Internal Server Error` is the generic "something broke on our side"; `503 Service Unavailable` adds "temporarily, try again". When the server can't find a free code after its retries, that's not the client's fault, so it's a `503`, not a `400` or `422`.
  **Seen in:** `create_link` running out of attempts.

- **Problem Details (RFC 9457)** — a standard shape for error responses, so every error looks the same and tools already understand it. The body has `type` (a link describing the kind of problem, or `about:blank` for "just the HTTP status"), `title` (the status's name, like "Gone"), `status` (the number again, for clients that only keep the body) and `detail` (what went wrong this time); the `content-type` is `application/problem+json`. Extra fields are allowed, such as `errors` listing which input fields were wrong. Like a standard incident form: whoever reads it knows where to look.

  ```json
  {"type": "about:blank", "title": "Gone", "status": 410, "detail": "Link expired"}
  ```

  **Seen in:** every error response from 0.8.0 on.

- **Exception handler** — a function FastAPI calls when a request raises a given kind of error, to turn it into a response. One handler for `HTTPException` and one for validation errors change the shape of every error in the app, instead of every route formatting its own. Like a single complaints desk that answers all customers the same way.
  **Seen in:** the Problem Details handlers in `main.py`.

- **Reject impossible input early** — if a value can't possibly be valid, answer straight away instead of asking the database. Every short code is exactly 6 letters or digits, so `/favicon.ico` or `/wp-admin`, which browsers and bots request all day, get a `404` without a query. Like a bouncer turning away someone with no ticket before checking the guest list.
  **Seen in:** `is_valid_code` in `codes.py`, used by the redirect route.

## Protecting the service

- **Rate limiting** — capping how many requests one client may make in a time window, to protect the service from overload and abuse. A rejected request gets `429 Too Many Requests` with a `Retry-After` header saying how many seconds to wait. Limit what is costly or abusable, not only what is slow: a request that writes permanent rows (storage grows forever, spam links) matters more than a fast lookup, and limiting a popular redirect would punish the people clicking it.
  **Seen in:** the limit on `POST /links` in shortlink-api; the `X-RateLimit-*` response headers on the GitHub API.

- **Fixed window vs sliding window vs token bucket** — three ways to count "10 per minute".

  | Algorithm | Counts | Good | Bad |
  |---|---|---|---|
  | Fixed window | requests per calendar minute (`10:00:00–10:00:59`) | one row per client per minute, one upsert | a burst at the boundary: 10 at `10:00:59` and 10 at `10:01:00` is 20 in two seconds |
  | Sliding window | requests in the last 60 seconds, from now | no boundary burst | stores each request's time, or estimates from two windows |
  | Token bucket | a bucket refilled at a steady rate; each request takes a token | allows short bursts, smooth average | more state and maths |

  Like a gym that resets its "10 visits" counter on the 1st of each month (fixed), counts your last 30 days (sliding), or gives you a pass that refills one visit every 3 days (bucket). Fixed window is the simplest and is enough when the boundary burst is acceptable.
  **Seen in:** shortlink-api's fixed one-minute windows; `retry_after` rounding up to the next whole second, so a client never retries too early.

## Lists

- **Pagination** — serving a long list a page at a time, instead of dumping everything in one go.

  | Style | Request | Good | Bad |
  |---|---|---|---|
  | Offset | `?limit=20&offset=40` ("skip 40, give me 20") | simple, can jump to any page | slow on huge lists; items repeat or vanish when new ones arrive |
  | Cursor | `?after=abc` (a bookmark) | fast and stable | no jumping straight to page 50 |

  This project chose offset in v0.1.0, when links lived in a dict that keeps insertion order and the data was small. The Postgres store keeps offset and orders by `id`. Cursor becomes worth it with long lists.
  **Seen in:** `GET /links?limit=20&offset=0`; `ORDER BY id LIMIT %s OFFSET %s` in the Postgres store.

- **Limits on list endpoints** — a default (`20`) so clients get something sensible without asking, a maximum (`100`) so one request can't ask the server to build a giant response, and a `422` for nonsense like `limit=0` or `limit=-5`. Rejecting is better than quietly using the default, which would hide a bug in the client.
  **Seen in:** `limit: int = Query(20, ge=1, le=100)` (`ge` means "greater than or equal", `le` means "less than or equal").

- **Response envelope** — wrapping a list in an object instead of returning a bare list. The object can gain fields later (`limit`, a cursor) without breaking anyone; turning a bare list into an object is a breaking change. `total` counts everything, not just this page, so a client knows how many pages there are.

  ```json
  {"items": [{"code": "aB3x9Q", "url": "https://example.com/"}], "total": 42}
  ```

  **Seen in:** the `GET /links` response.

- **A response is a contract** — clients write code against the shape you return, so changing it can break them. Prefer objects with named fields (`{"code": ..., "url": ...}`) over positional lists (`["aB3x9Q", "https://…"]`): names are readable and new fields can be added safely.
  **Seen in:** each item in the `GET /links` response.

- **Every item carries its identifier** — each object in a list includes the id a client needs to act on it. Without `code`, a client listing links couldn't build the short URL or delete one.
  **Seen in:** `{"code": code, "url": url}` in `list_links`.

- **Empty page is `200`, not `404`** — asking for a page past the end of a list returns `200 {"items": [], "total": 2}`. The collection exists; that page just has nothing on it. `404` would claim the endpoint itself is missing, and clients that "fetch the next page until it is empty" rely on the `200`.
  **Seen in:** `GET /links?offset=5` with two links.

## Repeated requests

- **Idempotency** — a fancy word for "safe to repeat". Pressing an elevator's call button five times is the same as pressing it once. Creating a record five times is not. Networks drop replies, so clients retry, so the server must handle repeats.
  **Seen in:** HTTP method rules in the MDN HTTP reference.

- **Idempotency key** — a unique ticket number the client attaches to a request. If the same ticket shows up again, the server says "I already did that one" and returns the saved result instead of doing it twice.
  **Seen in:** the Stripe API docs on idempotent requests.

- **Uniqueness vs idempotency** — easy to mix up. *Uniqueness*: two different links get two different codes. *Idempotency*: sending the *same* request twice has the same effect as once. Whether posting the same URL twice makes one link or two is an idempotency choice.
  **Seen in:** the unique-codes test for `POST /links`.

- **Idempotent means same state, not same response** — `DELETE` is idempotent because deleting twice leaves the server in the same state as deleting once (the link is gone). The responses may differ: `204` the first time, `404` the second. This project returns `404` for a missing link so a typo'd code fails loudly instead of "succeeding".
  **Seen in:** `test_delete_unknown_link_returns_404`.

## Storage

- **In-memory store** — keeping data in a plain Python object (here a `dict`) inside the running process. It is fast and needs no setup, but everything is lost when the server restarts, and each server process has its own copy. On a host that runs several replicas, a link created on one replica is a `404` on the others, and a redeploy or an idle shutdown wipes them all. So it is useful only for tests and local development, never in production. It was the only store in v0.1.0; since v0.2.0 the app uses Postgres, and it now uses memory only when you opt in with `STORAGE=memory`.
  **Seen in:** `InMemoryLinkRepository` in `repository.py`, used by `get_repo` in `main.py` when the app runs with `STORAGE=memory`.
