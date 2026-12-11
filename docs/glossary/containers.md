# Containers

Running services such as Postgres in Docker for local development.

- **Container and image** — an *image* is a packaged, read-only filesystem plus a start command (`postgres:18`); a *container* is a running instance of it, isolated from your machine. Pin the image to a major version so it doesn't jump to a new major by itself.
  **Seen in:** `image: postgres:18` in `compose.yaml`.

- **Docker Compose** — describes one or more containers in a `compose.yaml` file and starts them together: `docker compose up -d` starts them in the background, `ps` shows status, `logs -f db` follows a service's log, `exec db <cmd>` runs a command inside it, `down` stops them.
  **Seen in:** `compose.yaml` at the repository root.

- **YAML indentation is structure** — in YAML, how far a line is indented decides what it belongs to. Two extra spaces turned `ports:` into an environment variable, and Compose failed with `services.db.environment.ports must be a boolean, null, number or string`. Quote values that contain colons, such as port mappings.
  **Seen in:** `compose.yaml` and the GitHub Actions workflows.

- **Port mapping** — `"127.0.0.1:5433:5432"` means "port 5433 on my machine, only on localhost, forwards to port 5432 inside the container". The left side is yours to choose; the right side is what the program listens on. Without the `127.0.0.1:` prefix Docker opens the port to the whole network.
  **Seen in:** `ports:` under the `db` service.

- **DNS resolution chain** — a program asks the operating system for a name, the OS asks its configured resolver (a VPN such as Tailscale's MagicDNS, or the router), and that resolver usually forwards to the internet provider's DNS. A failure anywhere in the chain looks the same: `nodename nor servname provided` (macOS) or `Temporary failure in name resolution` (Linux, containers). `dig name @1.1.1.1` asks one server directly, so testing each server in turn finds the broken link; `scutil --dns` lists the Mac's resolvers. Containers use Docker's resolver, which forwards to the host's, so they inherit the same problem, and `docker run --dns 1.1.1.1` bypasses it for one container. Pointing the Mac at a public resolver (`networksetup -setdnsservers Wi-Fi 1.1.1.1 8.8.8.8`; `empty` undoes it) fixes it for everything.
  **Seen in:** an internet provider's DNS refusing Neon's hostnames (`status: REFUSED`) while Cloudflare's `1.1.1.1` answered, which broke psql in Docker, then Alembic on the Mac.

- **Volume** — storage that lives outside the container, so data survives restarts and `docker compose down`. Without one, every restart starts with an empty database. `docker compose down -v` deletes the volume too.
  **Seen in:** `pgdata:/var/lib/postgresql`.

- **Bind mount** — a folder from your own machine mapped into the container, written `./host/path:/container/path`. A named volume is storage Docker manages; a bind mount shows your files as they are, so edits appear inside at once. Adding `:ro` makes it read-only inside the container.
  **Seen in:** `./db/init:/docker-entrypoint-initdb.d:ro` in `compose.yaml`.

- **Init scripts (`/docker-entrypoint-initdb.d`)** — `.sql` and `.sh` files the Postgres image runs, in name order and as the superuser, the first time it starts. They run only when the data volume is empty, so on an existing volume they are silently skipped; `docker compose down -v` deletes the volume so they run again (and deletes the data).
  **Seen in:** `db/init/01-roles.sql` creating the roles and `shortlink_test`.

- **Healthcheck** — a command Docker runs repeatedly to decide whether a container is *ready*, not just started. Status goes `health: starting` → `healthy`, or `unhealthy` if the check keeps failing. For Postgres the check is `pg_isready`.
  **Seen in:** `docker compose ps` showing `(healthy)`.

- **Docker vs Podman** — both run the same images and `compose.yaml`. Docker Desktop is the most documented and has a GUI, but needs a paid plan at companies with more than 250 employees; Podman is free, runs without a background daemon and is rootless by default.
  **Seen in:** choosing a container runtime on a work laptop.
