# Continuous integration

The checks every change goes through, and the rules that enforce them.

- **Continuous integration (CI)** — a robot that checks every change the same way, every time, on a clean machine. It catches "works on my laptop" problems before they reach `main`. Think of it as a bouncer at the door: no green check, no entry.
  **Seen in:** `.github/workflows/ci.yml`; the checks list on a pull request.

- **Quality gate** — a check that must pass before work moves on. Formatting, linting and tests are gates. A gate only works if it can block: a check nobody is required to pass is a suggestion.
  **Seen in:** branch protection on `main` requiring the CI check.

- **Fail fast** — run the cheapest, quickest checks first so a silly mistake stops the run in seconds instead of minutes. A formatting slip should not wait behind a long test suite to be reported.
  **Seen in:** step order in `ci.yml`: format check, then lint, then tests.

- **Build matrix** — one job definition run several times with different settings, such as each supported Python version. It answers "does this still work on the oldest version we promise to support?"
  This project chose not to use one: CI tests only `3.13`, the oldest supported version, which keeps the `requires-python = ">=3.13"` promise honest. The cost is that a break only on newer Pythons shows up locally instead of in CI. A library, where users pick the Python version, would test the whole range.
  **Seen in:** `python-version` in `ci.yml`; `requires-python` in `pyproject.toml`.

- **Gate vs fixer** — `ruff format --check` only *reports* (exit code `1` if anything is wrong). `ruff format` *fixes* files. CI runs the checking version because a runner is thrown away after the job: any fix it made would vanish, and a green check would hide that the branch is still wrong. Fix on your machine, then commit.
  **Seen in:** `--check` in `ci.yml` versus `uv run ruff format` locally.

- **Pinned tool version** — `setup-uv` installs uv itself, and without a version it grabs the newest release. A new release could change behaviour on a day nothing in the repo changed. Pinning keeps CI on the same uv as your laptop.
  **Seen in:** `version: "0.9.22"` in `ci.yml`.

- **Job name = check name** — GitHub shows the check as `<workflow name> / <job name>` (here `Lint and Test / lint-and-test`), but branch rules require only the job name, `lint-and-test`. Renaming the workflow is safe; renaming the job is not. Rename the job later and the required check never shows up, so every PR waits forever. Name it for everything it does before making it required.
  **Seen in:** the `lint-and-test` job in `ci.yml`.

- **Pre-commit hook** — a check that runs on your machine every time you `git commit`, so a formatting slip is fixed before it ever reaches CI ("shift left"). It is a convenience, not a gate: it only runs where someone installed it, and `--no-verify` skips it. A `repo: local` hook runs `uv run ruff`, so it uses the same ruff version as `uv.lock` and CI.
  **Seen in:** `.pre-commit-config.yaml`.

- **Supply-chain pinning** — a third-party action is someone else's code running with access to your repo. A tag like `v4` can be moved to point at different code; a full commit SHA cannot. Pin the SHA and keep the version in a comment for humans.
  **Seen in:** every `uses:` line in `ci.yml`.

- **Least privilege** — give a job only the permissions it needs. A job that only reads code gets `contents: read`, so a compromised step cannot push or open releases.
  **Seen in:** the `permissions:` block in `ci.yml`.

- **Branch ruleset** — GitHub rules that guard a branch. Ours on `main` blocks deletion and force pushes, requires a pull request, and requires the `lint-and-test` check to pass. Two choices worth knowing:
  - *Bypass list*: who may skip the rules. Ours is empty, so not even the owner can push straight to `main`. Safer, but if CI ever breaks you must turn the ruleset off to fix it.
  - *Require branches to be up to date*: stops two PRs that each pass alone from breaking `main` together. Costs an update click whenever `main` moves. Off here, since it's a solo repo.
  **Seen in:** Settings → Rules → Rulesets → `protect-main`.

- **Auto-delete head branches** — a repo setting that deletes a PR's branch on GitHub once it merges. Your local copy stays; `git pull --prune` clears the stale remote reference and `git branch -D` removes the local branch (`-D` because a squash merge makes a new commit, so git can't tell the branch was merged).
  **Seen in:** Settings → General → Pull Requests.

- **Duplicated facts in config** — CI's `python-version: "3.13"` repeats the floor from `requires-python`. Bump one without the other and CI fails loudly (`uv sync --locked` refuses an unsupported Python), which is safe but still two places to edit. Options: change both in the same PR, or derive one from the other in a workflow step.
  **Seen in:** `ci.yml` and `pyproject.toml`.

- **Release automation (release-please)** — a workflow that reads conventional commits on `main` and keeps a *release PR* open with the version bump and changelog entries (`feat` → minor, `fix` → patch, `feat!` → major). Merging that PR creates the tag and GitHub Release. You still choose *when* to release. semantic-release is the alternative that releases on every qualifying merge. It needs `contents: write` and `pull-requests: write`, and tags made with the default `GITHUB_TOKEN` don't trigger other workflows.
  **Seen in:** planned for after the hand-made `v0.1.0` release.

- **Why a fixing hook still fails the commit** — when a pre-commit hook changes a file (ruff reformatting it), pre-commit stops the commit on purpose: the fixed version is not what you staged, so you look at it, `git add` it and commit again. Auto-staging the fix is possible with a custom hook but risky, because it can also stage unrelated unstaged edits in the same file. Format on save in the editor avoids the failed commit in the first place.
  **Seen in:** `ruff format` reporting "files were modified by this hook".
