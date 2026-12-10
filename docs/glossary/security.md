# Security

Attacks a link shortener invites, and the GitHub features that guard the repo.

- **Open redirect** — a site that sends visitors wherever a user asks. A link shortener is exactly that by design, so scammers like to hide bad links behind a trusted-looking domain. We limit the damage by accepting only `http` and `https` links, capping the length, and offering a way to report links.
  **Seen in:** the scheme check on submitted URLs.

- **SSRF (Server-Side Request Forgery)** — tricking *your* server into making a request for an attacker. Your server sits inside a trusted network, so it can reach places outsiders cannot, like `http://169.254.169.254/`, an address on cloud machines that hands out credentials. It is like a stranger asking a hotel employee to open a staff-only door for them. The defence is to check where a URL really points before following it.
  **Seen in:** the URL validation for `POST /links`; the OWASP SSRF page.

- **Enumeration attack** — guessing codes one by one (`/1`, `/2`, `/3`) to read things you were never given. If codes are sequential, anyone can list every link. If they are random, guessing is hopeless.
  **Seen in:** how short codes are generated.

- **`secrets` vs `random`** — Python's `random` is fine for games but predictable: someone who sees enough output can guess what comes next. `secrets` uses a cryptographically secure generator, so codes cannot be predicted. Use it for anything that must be unguessable.
  **Seen in:** short-code generation for `POST /links`.

- **Repository security features** — free switches for public repos under Settings → Advanced Security:
  - *Dependabot alerts*: tell you when a dependency has a known vulnerability (a CVE).
  - *Dependabot security updates*: open a fix PR for that vulnerability straight away, skipping the weekly schedule and the cooldown.
  - *Secret scanning + push protection*: refuse a push that contains an API key or token.
  - *CodeQL default setup*: reads the code for security bugs on every PR, with no workflow file to maintain.
  **Seen in:** the `Analyze (python)` and `Analyze (actions)` checks on pull requests.

- **Verifying a signature** — a signature proves which *key* signed a commit or tag; something else has to map that key to a person. Locally, `git verify-commit <sha>`, `git verify-tag <tag>` or `git log --show-signature` check it; with SSH signing, Git names the signer from `gpg.ssh.allowedSignersFile` (`email key` per line), and an unknown key gives `No principal matched`. On GitHub, **Verified** means the key matches one uploaded to a GitHub account. Squash-merge commits are signed by GitHub's own key, because GitHub created them.
  **Seen in:** the Verified badge on `v0.1.1`; `~/.ssh/allowed_signers`.
