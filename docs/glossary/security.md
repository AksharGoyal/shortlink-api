# Security

Attacks a link shortener invites, and the GitHub features that guard the repo.

## Attacks a link shortener invites

- **Open redirect** — a site that sends visitors wherever a user asks. A link shortener is exactly that by design, so scammers like to hide bad links behind a trusted-looking domain. We limit the damage by accepting only `http` and `https` links, capping the length, and offering a way to report links.
  **Seen in:** the scheme check on submitted URLs.

- **SSRF (Server-Side Request Forgery)** — tricking *your* server into making a request for an attacker. Your server sits inside a trusted network, so it can reach places outsiders cannot, like `http://169.254.169.254/`, an address on cloud machines that hands out credentials. It is like a stranger asking a hotel employee to open a staff-only door for them. The defence is to check where a URL really points before following it.
  **Seen in:** the URL validation for `POST /links`; the OWASP SSRF page.

- **Enumeration attack** — guessing codes one by one (`/1`, `/2`, `/3`) to read things you were never given. If codes are sequential, anyone can list every link. If they are random, guessing is hopeless.
  **Seen in:** how short codes are generated.

- **`secrets` vs `random`** — Python's `random` is fine for games but predictable: someone who sees enough output can guess what comes next. `secrets` uses a cryptographically secure generator, so codes cannot be predicted. Use it for anything that must be unguessable.
  **Seen in:** short-code generation for `POST /links`.

- **Spoofed client IP (`X-Forwarded-For`)** — proxies add the address they received a request from to `X-Forwarded-For`, so the server can see who really called. But the client can send the header too, and the proxies only *append* to it: the leftmost entry is whatever the client typed. Trusting it lets an attacker claim a new IP on every request and walk past a per-IP rate limit. Trust only a header your outermost proxy *sets* and refuses to accept from outside, like a passport stamp only the border guard can add. Cloudflare's `CF-Connecting-IP` is that header: Cloudflare overwrites it, and a request that arrives already carrying one is rejected with `403 error code: 1000`.

  ```text
  curl -H 'X-Forwarded-For: 1.2.3.4'   →  request.client.host == "1.2.3.4"   (faked)
  curl -H 'CF-Connecting-IP: 5.6.7.8'  →  403 from Cloudflare             (refused)
  ```

  **Seen in:** a temporary `/debug/ip` route on FastAPI Cloud, which showed `request.client.host` taking the faked value.

- **IPv6 `/64` per household** — an internet provider usually gives each home or phone a whole block of IPv6 addresses (a `/64`: the first half of the address is fixed, the second half is free). A script can switch to a new address inside its block for free, so per-address limits count IPv6 clients by their `/64` block; IPv4 clients are counted per address. Like a block of flats: limit the building, not each door number.
  **Seen in:** the rate limiter's client key, using Python's `ipaddress.ip_network(f"{ip}/64", strict=False)`.

- **Pasting secrets with `read -s`** — `read -s M` waits for you to paste something, without showing it on screen, and stores it in the variable `M`. The command that uses `"$M"` never contains the secret itself, so it isn't saved in your shell history or seen over your shoulder; `unset M` forgets it afterwards. Like typing a PIN at a covered keypad, then clearing it from the machine.

  ```bash
  read -s M && MIGRATION_DATABASE_URL="$M" uv run alembic upgrade head; unset M
  ```

  **Seen in:** migrating Neon with the `shortlink_migrator` connection string from the password manager.

- **Don't store input you can't verify** — a value that should be an IP address but isn't one is not stored as-is: every such client shares the key `unknown`. Stored as-is, a 100-character fake header would break the database's 64-character limit and crash the request, and each made-up value would get its own fresh rate limit. Like a cloakroom that only accepts its own numbered tickets, not notes written by the customer.
  **Seen in:** `client_key` in `ratelimit.py`.

- **Public-key encryption (`age`)** — a pair of keys where the *public* one can only lock and the *private* one unlocks. The backup workflow holds just the public key, so even someone who takes over the workflow can't read old backups. Like a mailbox: anyone can drop a letter in, only the owner can take letters out. Losing the private key means losing every backup locked with its pair, so it's kept in a password manager with a second copy offline.
  **Seen in:** `.github/backup-public-key.txt` and `backup.yml`.

- **Process substitution (`<(...)`)** — the shell runs the command inside and hands its output to another program as if it were a file. It suits a program that insists on a key *file* when you don't want the key saved on disk. Like showing your ID through a window instead of leaving a photocopy at the desk.

  ```bash
  age -d -i <(printf '%s\n' "$K") backup.dump.age
  ```

  `-d` means decrypt, and `-i` (identity) names the file with the private key.
  **Seen in:** decrypting a backup straight into `pg_restore`, so neither the key nor the readable data is saved to a file.

## Calls from web pages

```text
 page on akshargoyal.github.io                     shortlink-api
   1. browser asks first ── OPTIONS /v1/links ──►  is this origin allowed?
                         ◄── yes, for POST ──────
   2. the real request   ── POST /v1/links ─────►  creates the link
                         ◄── 201 + allow-origin ─  the page may read the answer
```

- **Origin** — the scheme, host and port of a page, such as `https://akshargoyal.github.io`. No path and no trailing slash. If any of the three differ, it's a different origin: `http://localhost:8000` and `http://localhost:8001` are strangers to each other.
  **Seen in:** the `Origin` header browsers add to requests from a page on another site.

- **Same-origin policy and CORS** — a browser doesn't let a page read another origin's responses, or any site you visit could read your webmail. Cross-Origin Resource Sharing (CORS) is how a server makes an exception: it answers with `Access-Control-Allow-Origin` naming the page's origin. The *browser* enforces this, so it protects visitors, not the server; `curl` ignores it. Like a receptionist who only passes on messages to people on the list: it doesn't stop anyone from walking in the back door.
  **Seen in:** the API allowing calls from the portfolio site.

- **Preflight request** — before a request that a plain web form couldn't send, such as JSON or a `DELETE`, the browser first sends an `OPTIONS` request asking whether it's allowed. If the answer is no, the real request is never sent. Like phoning a restaurant to ask if they allow dogs before turning up with one.
  **Seen in:** `POST /v1/links` called from a page on another site.

- **Middleware** — code wrapped around every route, which sees each request on the way in and each response on the way out. It suits rules that apply everywhere, so no route has to remember them. Like airport security: every passenger passes through it, whatever their gate.
  **Seen in:** `CORSMiddleware` in `main.py`.

## Protecting admin routes

How a request to an admin route is checked:

```text
 DELETE /links/{code}   with header  X-API-Key: <key>
        │
        ▼
 require_admin
  ├─ ADMIN_API_KEY not set on the server ........ 401   (fail closed)
  ├─ no X-API-Key header sent ................... 401
  ├─ compare_digest(sent, expected) is False .... 401   (constant time)
  └─ match ...................................... route runs
```

- **Authentication vs authorization (`401` vs `403`)** — *authentication* asks "who are you?"; *authorization* asks "are you allowed to do this?". `401 Unauthorized` (badly named) means "I don't know who you are": the credential is missing or wrong. `403 Forbidden` means "I know who you are, and you may not". With a single admin key there is no "known but not allowed", so every failure is `401`.
  **Seen in:** `DELETE /links/{code}` answering `401` without a valid `X-API-Key`.

- **API key** — a long random secret the client sends in a header (here `X-API-Key`) to prove it may use protected routes. The server keeps its own copy in a secret environment variable, never in the code. Simple, but all-or-nothing: anyone holding the key is the admin, so keep it out of the repo and the browser, and rotate it if it leaks.
  **Seen in:** `ADMIN_API_KEY` in the local env file and as a secret in FastAPI Cloud, guarding `DELETE /links/{code}` and `GET /links`.

- **Fail closed** — when a security check can't run (no key configured, the auth service is down), deny instead of allow. Failing *open* turns a missing setting into a public hole nobody notices; failing *closed* turns it into a `401` that someone reports straight away. It is "choose the option that's safe to get wrong" applied to security.
  A quiet default can fail open too: `return row[0] if row else 0` in a rate limiter would read a broken query as "first request, allowed". Raise instead.
  **Seen in:** the admin routes refusing every request when `ADMIN_API_KEY` is unset; `hit` raising `RuntimeError` when the upsert returns no row.

- **Timing attack and `secrets.compare_digest`** — `a == b` on strings stops at the first character that differs, so a guess with the right first few characters takes slightly longer. By timing many requests, an attacker can find the secret one character at a time. `compare_digest` always takes the same time, however much matches.

  ```python
  key == expected  # leaks timing: don't
  secrets.compare_digest(key.encode(), expected.encode())  # constant time
  ```

  Compare bytes (`.encode()`): on `str`, `compare_digest` accepts only ASCII and raises `TypeError` otherwise, so a header with an accented character would give `500` instead of `401`.
  **Seen in:** `require_admin` in `auth.py`.

- **Key rotation** — replacing a secret with a new one. A lost key is not recovered, it is rotated, because good secret stores never show a saved value again.
  1. Generate a new key: `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`.
  2. Store it where the server reads it (the platform's secrets) and in your password manager.
  3. Restart or redeploy; the old key stops working.

  Rotate at once if a key may have leaked: losing a key only locks you out, leaking one lets someone else in. Scheduled rotation only pays off when a secrets manager both updates the server and hands the new key to everyone who uses it; otherwise each automatic rotation just locks the humans out. The long-term alternative is short-lived credentials (tokens that expire in minutes or hours).
  **Seen in:** replacing `ADMIN_API_KEY` in FastAPI Cloud and redeploying.

## Guarding the repository

- **Repository security features** — free switches for public repos under Settings → Advanced Security:
  - *Dependabot alerts*: tell you when a dependency has a known vulnerability (a CVE).
  - *Dependabot security updates*: open a fix PR for that vulnerability straight away, skipping the weekly schedule and the cooldown.
  - *Secret scanning + push protection*: refuse a push that contains an API key or token.
  - *CodeQL default setup*: reads the code for security bugs on every PR, with no workflow file to maintain.
  **Seen in:** the `Analyze (python)` and `Analyze (actions)` checks on pull requests.

- **Verifying a signature** — a signature proves which *key* signed a commit or tag; something else has to map that key to a person.

  ```bash
  git tag -v v0.4.0            # check a signed tag
  git verify-commit <sha>      # check a signed commit
  git log --show-signature     # show signatures in the log
  ```

  With SSH signing, Git names the signer from `gpg.ssh.allowedSignersFile` (`email key` per line); an unknown key gives `No principal matched`. On GitHub, **Verified** means the key matches one uploaded to a GitHub account. Squash-merge commits are signed by GitHub's own key, because GitHub created them.
  **Seen in:** the Verified badge on release tags; `~/.ssh/allowed_signers`.
