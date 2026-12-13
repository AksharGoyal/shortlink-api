# How a web request travels

What happens between a browser and your code, what sits in front of a hosted app, and how a running app scales to more traffic.

```text
 browser ──► CDN (Cloudflare) ──► reverse proxy (Envoy) ──► replica ──► worker ──► your route
   you        nearest city         routes and balances       a copy      a process   main.py
                                   load across replicas      of the app
```

Locally the chain is much shorter: `browser ──► Uvicorn ──► your route`.

## Inside one server

Imagine a restaurant. Keep this picture in mind for the next four entries.

- **Socket** — the "phone line" between two programs. When you open a website, your browser dials your server's address and port (for example `127.0.0.1:8000`). The socket carries raw bytes back and forth and understands nothing about what they mean.
  **Seen in:** the line "Uvicorn running on http://127.0.0.1:8000" printed when the dev server starts.

- **Web server** — the receptionist. It answers the phone, listens to the raw bytes, and writes a clean order slip: "a `GET` request for `/health`". It later reads your answer back down the phone. It does not cook; it knows nothing about what your app does.
  **Seen in:** `uvicorn`, installed with `fastapi[standard]` in `pyproject.toml`.

- **Framework** — the kitchen's workflow. A framework does the repetitive work (matching a request to the right function, checking the input, turning results into JSON) and calls *your* code at the right moment. You write the recipes, and the framework decides when each one runs. That "it calls you" idea is called *inversion of control*.
  **Seen in:** FastAPI, and the route functions such as `/health`.

- **ASGI** — the standard order-slip format. It is a rule that says how a server hands a request to an app. Because every server and app follows it, you can swap one for another without changing your code. The "A" (asynchronous) means one worker can serve many customers while it waits on something slow, instead of standing idle. Its older cousin, WSGI, handles one thing at a time.
  **Seen in:** the `app` object that the server imports and calls on every request.

- **Uvicorn** — the ASGI server that actually listens on the port, reads HTTP requests and hands them to your FastAPI `app`. `fastapi dev` and `fastapi run` start Uvicorn for you, which is why local responses carry `server: uvicorn`.
  **Seen in:** `server: uvicorn` in `curl -i` output.

## In front of a hosted app

- **Reverse proxy (Envoy)** — a server that sits in front of your app, receives every request first, and forwards it to a running copy of the app, like a receptionist passing calls to whichever desk is free. Platforms use one to route traffic, spread load across replicas and add headers. Envoy is a widely used open-source reverse proxy; Nginx and Traefik are others. Your app never talks to visitors directly, only to the proxy.
  **Seen in:** the `x-envoy-upstream-service-time` header on responses from FastAPI Cloud, which is Envoy reporting how long the app took.

- **CDN (content delivery network)** — a company (Cloudflare, Fastly, Akamai) with servers in many cities that sits in front of a website, answers from the location nearest you and can cache responses. Headers give it away: `server: cloudflare`, `cf-cache-status: HIT` (served from cache), `cf-ray: ...-FRA` (answered by the Frankfurt location).
  **Seen in:** the second hop of `curl -iL` to example.com; `cf-ray: ...-BOM` (Mumbai) on shortlink-api's responses.

- **Load balancer** — the front door that receives every request and hands it to one of the replicas, so clients see a single address however many copies are running.
  **Seen in:** the one URL a hosting platform gives you.

- **Replica** — one complete running copy of the app, usually its own container or machine. Several replicas behind a load balancer share the traffic and keep the service up if one dies. Autoscaling adds or removes replicas as traffic changes. Replicas share nothing in memory, which is why links (and rate-limit counters) must live in a database.
  **Seen in:** a hosting dashboard showing "3 instances".

- **Worker (process)** — one Python process inside a replica that handles requests. A replica often runs several workers (one per CPU core) because one Python process mostly uses one core. Each worker has its own memory: its own dict, its own connection pool.
  **Seen in:** `fastapi run --workers 4`.

- **Client IP behind a proxy** — with a CDN and a proxy in front, the connection your app sees comes from the proxy, so every visitor appears to have the same address. The proxy passes the real address in a header (`X-Forwarded-For`, or `CF-Connecting-IP` from Cloudflare). Trust that header only when your platform's proxy sets it: a client talking to the app directly could write any value into it and dodge per-IP limits.
  **Seen in:** choosing which address to rate-limit by on FastAPI Cloud.

## Reading responses

- **Response headers** — every HTTP response starts with a status line and headers about it: `server` names the software that answered, `content-length` the body size (`0` for a redirect), `location` where to go next, `age` how long a cached copy has been stored. Each hop of a redirect is a separate response with its own headers.
  **Seen in:** `curl -i` and `curl -iL`.

- **Headers added by the platform** — each server in the chain adds its own headers. On shortlink-api: `server: cloudflare`, `cf-ray` (a request ID ending in the data-centre code, such as `BOM`) and `cf-cache-status: DYNAMIC` (passed through, not cached) come from the CDN; `x-envoy-upstream-service-time: 2` comes from Envoy and says your app took 2 ms. So in production `server` names the front door, not your code.
  **Seen in:** `curl -i https://shortlink-api.fastapicloud.dev/health`.

- **`HEAD` requests and `405 Method Not Allowed`** — `HEAD` asks for a response's status and headers without the body: a cheap "are you there?". Uptime checkers and status badges often use it. A FastAPI route declared with `@app.get` answers only `GET`, so `HEAD /health` returns `405 Method Not Allowed` and the checker reports the service as down even though it is up. Either point the checker at a route that answers `HEAD`, or declare the route with `@app.api_route("/health", methods=["GET", "HEAD"])`. Like ringing a doorbell to check someone's home: a house that only answers knocks looks empty.
  **Seen in:** the shields.io `api` badge reading "down" for `/health` (`curl -I` gave `405`) and "up" for `/docs`.

- **`curl` flags for checking an API** — `curl URL` sends a `GET` and prints the body.

  | Flag | Does |
  |---|---|
  | `-i` | also print the status line and headers (what you need for redirects) |
  | `-X POST -H 'Content-Type: application/json' -d '{...}'` | send JSON with another method |
  | `-s` | hide the progress bar |
  | `-o /dev/null` | throw the body away |
  | `-w '%{http_code} %{redirect_url} %{time_total}'` | print just these facts after the request |
  | `-L` | follow redirects (off by default, so you see the `302` itself) |

  **Seen in:** the smoke test after each deploy, for example `curl -s -o /dev/null -w '%{http_code} -> %{redirect_url}' URL/CODE`.
