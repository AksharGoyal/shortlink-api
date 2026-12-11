# Containers

Running services such as Postgres in Docker for local development.

## Running containers

- **Container and image** — an *image* is a packaged, read-only filesystem plus a start command (`postgres:18`); a *container* is a running instance of it, isolated from your machine. Pin the image to a major version so it doesn't jump to a new major by itself.
  **Seen in:** `image: postgres:18` in `compose.yaml`.

- **Docker Compose** — describes one or more containers in a `compose.yaml` file and starts them together.

  | Command | Does |
  |---|---|
  | `docker compose up -d` | start in the background |
  | `docker compose ps` | show status (and health) |
  | `docker compose logs -f db` | follow one service's log |
  | `docker compose exec db <cmd>` | run a command inside it |
  | `docker compose down` | stop (`-v` also deletes the data volume) |

  **Seen in:** `compose.yaml` at the repository root.

- **YAML indentation is structure** — in YAML, how far a line is indented decides what it belongs to. Two extra spaces turned `ports:` into an environment variable, and Compose failed with `services.db.environment.ports must be a boolean, null, number or string`. Quote values that contain colons, such as port mappings.
  **Seen in:** `compose.yaml` and the GitHub Actions workflows.

- **Port mapping** — `"127.0.0.1:5433:5432"` means "port 5433 on my machine, only on localhost, forwards to port 5432 inside the container". The left side is yours to choose; the right side is what the program listens on. Without the `127.0.0.1:` prefix Docker opens the port to the whole network.
  **Seen in:** `ports:` under the `db` service.

- **DNS resolution chain** — a name is looked up through a chain of resolvers, and a failure anywhere looks the same: `nodename nor servname provided` (macOS) or `Temporary failure in name resolution` (Linux, containers).

  ```text
  program ──► OS ──► configured resolver (VPN such as Tailscale, or the router) ──► internet provider's DNS
  container ──► Docker's resolver ──► the host's chain above
  ```

  Find the broken link by asking servers directly, then bypass it:

  ```bash
  dig neon.tech @1.1.1.1                                   # ask one server directly
  scutil --dns                                             # list the Mac's resolvers
  docker run --dns 1.1.1.1 ...                             # bypass for one container
  networksetup -setdnsservers Wi-Fi 1.1.1.1 8.8.8.8        # bypass for the whole Mac ("empty" undoes it)
  ```

  **Seen in:** an internet provider's DNS refusing Neon's hostnames (`status: REFUSED`) while Cloudflare's `1.1.1.1` answered, which broke psql in Docker, then Alembic on the Mac.

## Data and files

- **Volume** — storage that lives outside the container, so data survives restarts and `docker compose down`. Without one, every restart starts with an empty database. `docker compose down -v` deletes the volume too.
  **Seen in:** `pgdata:/var/lib/postgresql`.

- **Bind mount** — a folder from your own machine mapped into the container, written `./host/path:/container/path`. A named volume is storage Docker manages; a bind mount shows your files as they are, so edits appear inside at once. Adding `:ro` makes it read-only inside the container.
  **Seen in:** `./db/init:/docker-entrypoint-initdb.d:ro` in `compose.yaml`.

- **Init scripts (`/docker-entrypoint-initdb.d`)** — `.sql` and `.sh` files the Postgres image runs, in name order and as the superuser, the first time it starts. They run only when the data volume is empty, so on an existing volume they are silently skipped; `docker compose down -v` deletes the volume so they run again (and deletes the data).
  **Seen in:** `db/init/01-roles.sql` creating the roles and `shortlink_test`.

## Readiness and tools

- **Healthcheck** — a command Docker runs repeatedly to decide whether a container is *ready*, not just started. Status goes `health: starting` → `healthy`, or `unhealthy` if the check keeps failing. For Postgres the check is `pg_isready`.
  **Seen in:** `docker compose ps` showing `(healthy)`.

- **Docker vs Podman** — both run the same images and `compose.yaml`. Docker Desktop is the most documented and has a GUI, but needs a paid plan at companies with more than 250 employees; Podman is free, runs without a background daemon and is rootless by default.
  **Seen in:** choosing a container runtime on a work laptop.
