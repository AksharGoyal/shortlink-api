# Packaging and dependencies

Version numbers, lockfiles, dependency updates and releases.

## Version numbers

- **Semantic versioning (SemVer)** — a version number `MAJOR.MINOR.PATCH` that tells you how risky an upgrade is:
  - `PATCH` (`1.0.0 → 1.0.1`): a bug fix. Safe.
  - `MINOR` (`1.0.1 → 1.1.0`): a new feature that doesn't break anything. Safe.
  - `MAJOR` (`1.1.0 → 2.0.0`): something changed that can break you. Read the notes.

  A version starting with `0.` means "still unstable, anything may change".
  **Seen in:** `version` in `pyproject.toml`; the Git tags.

- **Breaking change** — an update that makes code that worked yesterday fail today. Renaming a JSON field breaks clients that read the old name. Adding a new optional field usually doesn't, because old clients simply ignore it.
  **Seen in:** `CHANGELOG.md`.

## Dependencies and lockfiles

- **Constraint vs lockfile** — two files, two jobs. `pyproject.toml` holds *constraints*: "any `fastapi` version from 0.165.0 upward is fine." `uv.lock` holds the *exact* versions that were installed, like a receipt. Everyone who installs from the receipt gets the same result. Commit both.
  **Seen in:** `pyproject.toml` and `uv.lock`; `uv sync --locked` in CI.

- **Keeping `uv.lock` in sync** — the lockfile must match `pyproject.toml`, or installs fail or drift.

  | Command | Does | Use it |
  |---|---|---|
  | `uv lock` | updates the lockfile to match `pyproject.toml` | after editing dependencies |
  | `uv lock --check` | only checks; errors if stale, writes nothing | pre-commit hook |
  | `uv sync --locked` | installs, but refuses if the lockfile would change | CI |
  | `uv sync --frozen` | installs without checking against `pyproject.toml` | rarely: it hides staleness |

  Commit `pyproject.toml` and `uv.lock` together.
  **Seen in:** `uv sync --locked` in both workflows, and the `uv-lock-check` pre-commit hook.

- **Pinning the tool version (`required-version`)** — `[tool.uv] required-version` in `pyproject.toml` makes any uv outside the allowed versions refuse to run in the project, with a clear error, instead of quietly writing a different lockfile. `setup-uv` in CI reads the same line when its `version` input is left out, so the rule lives in one place.
  An exact pin (`==0.13.13`) works only where you choose the tool's version: your laptop and CI. A hosting platform's builder brings its own uv and failed with `Required uv version ==0.13.13 does not match the running version 0.13.10`. A narrow range (`>=0.13.10,<0.14`) keeps every machine on the same minor version and accepts the platform's. The lockfile still pins every package exactly, so builds stay reproducible.
  **Seen in:** `required-version = ">=0.13.10,<0.14"` in `pyproject.toml`, relaxed from `==0.13.13` after the first FastAPI Cloud build.

- **Lockfile revision** — `revision = N` at the top of `uv.lock` is the *format* version of the file, not a count of edits. A newer uv can read older revisions and leaves a lockfile that is already up to date alone; it writes its own revision only when it has to rewrite the file. An *older* uv rewriting the file downgrades the revision, so the lockfile flips back and forth between machines. The same tool version everywhere stops that.
  **Seen in:** `revision = 5` from Dependabot vs `revision = 3` from uv 0.9.22.

- **Extra** — an optional add-on bundle for a package. `fastapi` alone is the bare framework. `fastapi[standard]` adds the usual extras, such as the server and the dev command. It's convenient, but it means more code installed, and more code to keep up to date.
  **Seen in:** `fastapi[standard]` in `pyproject.toml`; `uv tree --depth 1`.

- **Dependency group** — a list of tools that are for *developing* the project, not for *running* it, such as `pytest` and `ruff`. They are installed on your machine and in CI, but they are left out of what users install.
  **Seen in:** the `dev` group under `[dependency-groups]` in `pyproject.toml`.

## Python packages

- **`__init__.py`** — marks a folder as a regular Python package, so `from shortlink_api.main import app` works. It runs on first import, so keep it light. It can re-export names (`from shortlink_api.main import app`, with `__all__ = ["app"]`) to give users a short import path that hides the file layout. Ours is empty, which is fine. `tests/` has none on purpose, so tests aren't importable as part of the package.
  **Seen in:** `src/shortlink_api/__init__.py`.

- **Check a dependency's health before adopting it** — look at the latest release date, open issues and how many people use it before you depend on it. A tool with no release in two years may break on the next Python version or never fix a security bug, and replacing it later costs far more than choosing well now.
  **Seen in:** choosing Alembic (released Oct 2026) over yoyo-migrations (last released Aug 2024).

- **Dependabot version updates** — a bot that opens PRs when your dependencies release new versions. `.github/dependabot.yml` says what to watch:

  ```yaml
  version: 2                          # the config format's version, not yours
  updates:
    - package-ecosystem: "uv"         # also "github-actions" (reads .github/workflows/)
      directory: "/"
      schedule:
        interval: "weekly"            # fewer PRs; security fixes ignore the schedule
      cooldown:
        default-days: 7               # skip releases younger than a week
      groups:
        python-deps:
          patterns: ["*"]
          update-types: ["minor", "patch"]   # one PR for these; majors stay separate
      commit-message:
        prefix: "chore(deps)"         # conventional-commit PR titles
  ```

  Watch out: Dependabot reads version numbers literally, so a `0.16 → 0.17` bump of a `0.x` tool such as ruff counts as *minor* and lands in the group, even though `0.x` means anything may change.
  **Seen in:** `.github/dependabot.yml`; the required `lint` and `test` checks are what make these PRs safe to merge.

- **Package metadata (`importlib.metadata`)** — when a Python package is installed, its name, version and dependencies are recorded alongside it. `importlib.metadata.version("shortlink-api")` reads the version back at runtime, so the code never needs its own copy. Like reading a product's label instead of keeping a separate note of what's in the box.
  **Seen in:** `/health` reporting `"version"`.

- **Single source of truth** — keep each fact in exactly one place and read it from there everywhere else. Two copies drift apart: bump `pyproject.toml`, forget a `VERSION = "0.6.0"` constant, and `/health` lies. Like a shared calendar versus everyone keeping their own paper diary.
  **Seen in:** the version living only in `pyproject.toml`; the test reads it from there too.

## Releases

- **Released versions are permanent** — a tag name points to exactly one commit, and once a version is published it never moves. Git can force a tag onto another commit (`git tag -f`), but everyone who already fetched it keeps the old one, so "0.7.0" would mean different code to different people; here it would also redeploy. Fix a mistake by releasing the next patch version instead. Like a book's printing: you don't swap pages in copies already sold, you print a corrected edition.
  **Seen in:** fixing problems in 0.7.0 by planning 0.7.1, never by re-tagging `v0.7.0`.

- **Changelog (Keep a Changelog)** — a file written for *users* of the project, not a copy of the git log. Each version gets a dated section with groups such as *Added*, *Changed*, *Fixed* and *Removed*; an *Unreleased* section collects changes waiting for the next release. Listing *Known limitations* is honest about what a version doesn't do.
  **Seen in:** `CHANGELOG.md`.

- **Don't rewrite released notes** — once a version's changelog section is published, leave it as it was: it describes what that version really did. A later version's *Fixed* entry says the limitation is gone.
  **Seen in:** `0.1.0`'s *Known limitations* staying put while `0.1.1` lists the collision fix.

- **Package version vs API version** — `0.1.0` versions the *code you ship*. An API version (`/v1`) is a *contract with clients* and changes only when that contract breaks. They move independently.
  **Seen in:** `version` in `pyproject.toml` versus routes, which have no `/v1` prefix yet.

- **Choosing the next version** — read what changed since the last release (the `Unreleased` section of the changelog) and let the biggest change decide: breaking → major, new feature → minor, fix only → patch. While on `0.x`, breaking changes usually bump the minor (`0.1.0 → 0.2.0`); `1.0.0` is the promise that breaking changes will now cost a major. Branch names describe the work (`feat/...`, `docs/...`), not the version; the version lives in `pyproject.toml`, the tag and the changelog.
  **Seen in:** `## [Unreleased]` in `CHANGELOG.md`; `version` in `pyproject.toml`.

- **What `1.0.0` promises** — under `0.x`, anything may change and a breaking change only bumps the minor number. `1.0.0` is a promise: from now on, breaking the API needs a new major version (`2.0.0`), so clients can upgrade within `1.x` safely. Release it when the API's shape is settled, not when it is "finished": make the remaining breaking changes (URL prefix, error format, auth model, new required fields) while still in `0.x`, then freeze.
  **Seen in:** shortlink-api staying on `0.x` until the `/v1` prefix, link expiry, rate limiting and tested backups were in, then releasing `1.0.0`.

- **Ship security fixes on their own** — when a live service has a security hole, release the fix as soon as it is deployed and verified, instead of waiting for the features planned for the same version. Bundling makes users wait for unrelated work and makes the release harder to review. Locking down an endpoint that used to be open breaks clients that relied on it, so under 0.x it is a minor bump (`0.3.0` → `0.4.0`).
  **Seen in:** releasing the admin API key as `0.4.0` by itself, moving rate limiting to the next version.

- **Bumping the version (`uv version --bump`)** — `uv version --bump patch` changes `version` in `pyproject.toml` and re-locks, so the project's own entry in `uv.lock` matches. Editing `pyproject.toml` by hand and forgetting `uv lock` makes `uv sync --locked` fail in CI. Add `--dry-run` to preview.
  **Seen in:** the `0.1.0 → 0.1.1` release PR.

- **Release PR** — a small PR whose only job is to prepare a release: bump the version and turn the changelog's `Unreleased` heading into the new version and date. Merging it, then tagging that commit, keeps "what changed" and "when it shipped" in separate, reviewable steps. Release automation tools open this PR for you.
  **Seen in:** `chore: release 0.1.1`.

- **Git tag (annotated vs lightweight)** — a permanent name for one commit, such as `v0.4.0`. An *annotated* tag stores who tagged it, when and a message, and is the kind to use for releases; a *lightweight* tag is only a name. Tags are pushed separately. Never move a released tag: fix forward with the next version.

  ```bash
  git tag -s v0.4.0 -m "v0.4.0"   # annotated and signed (-a: annotated, unsigned)
  git push origin v0.4.0          # tags don't travel with a normal push
  ```

  **Seen in:** every release; the tag must match `version` in `pyproject.toml`.

- **GitHub Release** — a page attached to a tag, with release notes and optional downloads. It is created after the tag is pushed (`gh release create v0.1.0 --notes-file ...`). The tag pins the code; the release explains it. Here the notes are copied from the CHANGELOG by the workflow, so they are written once and can't disagree. Like a book's back cover printed from the author's own summary, not retyped by the shop.
  **Seen in:** the repository's Releases page, and the `release` job in `deploy.yml`.
