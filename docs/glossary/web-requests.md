# How a web request travels

What happens between a browser and your code.

Imagine a restaurant. Keep this picture in mind for the next four entries.

- **Socket** — the "phone line" between two programs. When you open a website, your browser dials your server's address and port (for example `127.0.0.1:8000`). The socket carries raw bytes back and forth and understands nothing about what they mean.
  **Seen in:** the line "Uvicorn running on http://127.0.0.1:8000" printed when the dev server starts.

- **Web server** — the receptionist. It answers the phone, listens to the raw bytes, and writes a clean order slip: "a `GET` request for `/health`". It later reads your answer back down the phone. It does not cook; it knows nothing about what your app does.
  **Seen in:** `uvicorn`, installed with `fastapi[standard]` in `pyproject.toml`.

- **Framework** — the kitchen's workflow. A framework does the repetitive work (matching a request to the right function, checking the input, turning results into JSON) and calls *your* code at the right moment. You write the recipes, and the framework decides when each one runs. That "it calls you" idea is called *inversion of control*.
  **Seen in:** FastAPI, and the route functions such as `/health`.

- **ASGI** — the standard order-slip format. It is a rule that says how a server hands a request to an app. Because every server and app follows it, you can swap one for another without changing your code. The "A" (asynchronous) means one worker can serve many customers while it waits on something slow, instead of standing idle. Its older cousin, WSGI, handles one thing at a time.
  **Seen in:** the `app` object that the server imports and calls on every request.
