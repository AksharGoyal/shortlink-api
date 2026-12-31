# Containers

Running services such as Postgres in Docker for local development.

## Running containers

- **Container and image** — an *image* is a packaged, read-only filesystem plus a start command (`postgres:18`); a *container* is a running instance of it, isolated from your machine. Pin the image to a major version so it doesn't jump to a new major by itself.
  **Seen in:** `image: postgres:18` in `compose.yaml`.

- **Image tags (`v1.0.0`, `latest`)** — labels that point at an image; one image can carry several. A release usually gets a full version tag (`1.0.0`), often moving ones (`1.0`, `1`), and `latest`. `latest` is only a default name, not a promise of the newest image, and it moves only when someone pushes it. Deploy the full version, so you know what is running and can roll back. Like a book: "2nd edition" always means the same text, while "current edition" changes under you.
  **Seen in:** `postgres:18` in `compose.yaml`, a moving tag that takes 18.x updates but never jumps to 19.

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

- **DNS resolution chain** — DNS turns a name like `neon.tech` into an IP address. Your computer doesn't know the answer itself; it asks a *resolver*, which may ask another, and so on. If any link in that chain fails, you get the same vague error: `nodename nor servname provided` on macOS, or `Temporary failure in name resolution` on Linux and in containers.

  ```text
  program ──► operating system ──► resolver it was told to use (a VPN like Tailscale, or the router) ──► internet provider's DNS
  container ──► Docker's resolver ──► the computer's chain above
  ```

  To find the broken link, ask a known-good server directly. If it answers and your normal lookup doesn't, your chain is the problem, not the website:

  ```bash
  dig neon.tech                  # your normal chain
  dig neon.tech @1.1.1.1         # ask Cloudflare's public DNS directly
  scutil --dns                   # macOS: which resolvers are in use
  ```

  **Seen in:** an internet provider's DNS refusing Neon's names (`status: REFUSED`) while Cloudflare's `1.1.1.1` answered. That broke psql in Docker, then Alembic on the Mac, then Neon's web SQL editor.

- **Network service (macOS)** — each way a Mac can connect is a separate *network service* with its own settings, including DNS: `Wi-Fi`, `Ethernet`, a phone tethered by cable, a VPN like `Tailscale`, and `Thunderbolt Bridge`, which networks two Macs joined directly by a Thunderbolt or USB-C cable (used by Migration Assistant to copy files fast). A service only matters while it is connected, so a DNS setting on `Wi-Fi` doesn't need copying to a Thunderbolt Bridge you never use. Like separate doors into a house, each with its own lock.
  **Seen in:** `networksetup -listallnetworkservices`; an asterisk marks a disabled service.

- **Where your DNS server comes from, and fixing it for good** — when you join a network, the router tells your computer which DNS server to use, and by default that is usually your internet provider's. Modern networks often hand out two, one for IPv4 and one for IPv6, and macOS tries the IPv6 one first. If that provider's DNS refuses or blocks a name, every program on your computer fails to find it. Like a hotel phone book with pages torn out: you can bring your own, ask the front desk for a better one, or have yours delivered in a sealed envelope.

  | Fix | Covers | Watch out |
  |---|---|---|
  | **Set DNS on your computer** (macOS command below) | this computer on every Wi-Fi network; survives reboots | a hotel or café login page may not appear, and a few networks block outside DNS: switch it off there for a moment (`empty`) |
  | **Set DNS on the router** (its admin page) | every device at home | some provider routers lock this setting |
  | **Encrypted DNS** (DNS over HTTPS, as a macOS profile or an app) | any network; the provider can't read or rewrite lookups | can clash with a work VPN's DNS, such as Tailscale's |

  The macOS command uses Cloudflare's public DNS. The four addresses are the same service: two IPv4, then two IPv6. Listing IPv6 too matters, or the provider's IPv6 resolver can stay in use:

  ```bash
  networksetup -setdnsservers Wi-Fi 1.1.1.1 1.0.0.1 2606:4700:4700::1111 2606:4700:4700::1001
  networksetup -getdnsservers Wi-Fi        # check it is set
  networksetup -setdnsservers Wi-Fi empty  # undo: back to the network's DNS
  ```

  Trade-offs to know: Cloudflare now sees which names you look up instead of your provider, and plain DNS isn't encrypted. Ethernet or a phone cable connection count as separate "network services" with their own setting.
  **Seen in:** a Mac with no DNS set by hand, using the provider's IPv6 resolver, which refused `*.neon.tech`.

- **Tailscale MagicDNS and your own DNS** — Tailscale is a VPN that links work machines into a private network (a *tailnet*). With its DNS option on, it answers lookups for work machine names itself and passes every other name on, usually to whatever DNS your computer was already set to. So setting DNS on your computer and Tailscale work together: work names go through Tailscale, everything else through your chosen DNS. An encrypted-DNS profile tries to take over all lookups and can break the work names. Like a company switchboard: internal extensions go through reception, outside calls use your own phone line.
  **Seen in:** choosing "set DNS on your computer" over an encrypted-DNS profile on a Mac that uses a work Tailscale network.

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
