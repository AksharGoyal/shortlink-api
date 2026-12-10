# How a web request travels

What happens between a browser and your code, and how a running app scales to more traffic.

Imagine a restaurant. Keep this picture in mind for the next four entries.

- **Socket** — the "phone line" between two programs. When you open a website, your browser dials your server's address and port (for example `127.0.0.1:8000`). The socket carries raw bytes back and forth and understands nothing about what they mean.
  **Seen in:** the line "Uvicorn running on http://127.0.0.1:8000" printed when the dev server starts.

- **Web server** — the receptionist. It answers the phone, listens to the raw bytes, and writes a clean order slip: "a `GET` request for `/health`". It later reads your answer back down the phone. It does not cook; it knows nothing about what your app does.
  **Seen in:** `uvicorn`, installed with `fastapi[standard]` in `pyproject.toml`.

- **Framework** — the kitchen's workflow. A framework does the repetitive work (matching a request to the right function, checking the input, turning results into JSON) and calls *your* code at the right moment. You write the recipes, and the framework decides when each one runs. That "it calls you" idea is called *inversion of control*.
  **Seen in:** FastAPI, and the route functions such as `/health`.

- **ASGI** — the standard order-slip format. It is a rule that says how a server hands a request to an app. Because every server and app follows it, you can swap one for another without changing your code. The "A" (asynchronous) means one worker can serve many customers while it waits on something slow, instead of standing idle. Its older cousin, WSGI, handles one thing at a time.
  **Seen in:** the `app` object that the server imports and calls on every request.

- **Uvicorn** — the ASGI server that actually listens on the port, reads HTTP requests and hands them to your FastAPI `app`. `fastapi dev` and `fastapi run` start Uvicorn for you, which is why responses carry `server: uvicorn`.
  **Seen in:** `server: uvicorn` in `curl -i` output.

- **`server` and other response headers** — every HTTP response starts with a status line and headers about it: `server` names the software that answered, `content-length` the body size (`0` for a redirect), `location` where to go next, `age` how long a cached copy has been stored. Each hop of a redirect is a separate response with its own headers.
  **Seen in:** `curl -i` and `curl -iL`.

- **CDN (content delivery network)** — a company (Cloudflare, Fastly, Akamai) with servers in many cities that sits in front of a website, answers from the copy nearest you and caches responses. Headers give it away: `server: cloudflare`, `cf-cache-status: HIT` (served from cache), `cf-ray: ...-FRA` (answered by the Frankfurt location).
  **Seen in:** the second hop of `curl -iL` to example.com.

- **Replica** — one complete running copy of the app, usually its own container or machine. Several replicas behind a load balancer share the traffic and keep the service up if one dies. Autoscaling adds or removes replicas as traffic changes. Replicas share nothing in memory, which is why links must live in a database.
  **Seen in:** a hosting dashboard showing "3 instances".

- **Load balancer** — the front door that receives every request and hands it to one of the replicas, so clients see a single address however many copies are running.
  **Seen in:** the one URL a hosting platform gives you.

- **Worker (process)** — one Python process inside a replica that handles requests. A replica often runs several workers (one per CPU core) because one Python process mostly uses one core. Each worker has its own memory: its own dict, its own connection pool.
  **Seen in:** `fastapi run --workers 4`.
