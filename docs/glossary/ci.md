# Continuous integration

The checks every change goes through, how the workflows run them, and the rules that enforce them.

```text
 your laptop                         GitHub
 ───────────                         ──────
 git commit                          push ──► pull request
   └─ pre-commit hooks                         ├─ Lint / lint   format check → lint → type check
      (format, lint, ty, uv lock)              ├─ Test / test   Postgres service → migrations → pytest
                                               └─ CodeQL        security analysis
                                                      │
                                     all required checks green ──► merge into main (ruleset)
```

## What CI is for

- **Continuous integration (CI)** — every change is checked the same way, on a clean machine, before it can reach `main`. It catches "works on my laptop" problems: a missing dependency, a file you forgot to commit, a test that only passes with your local data. Think of it as a bouncer at the door: no green check, no entry.
  **Seen in:** `.github/workflows/lint.yml` and `test.yml`; the checks list on a pull request.

- **Quality gate** — a check that must pass before work moves on. Formatting, linting and tests are gates. A gate only works if it can block: a check nobody is required to pass is a suggestion.
  **Seen in:** branch protection on `main` requiring the `lint` and `test` checks.

- **Fail fast** — run the cheapest, quickest checks first so a silly mistake stops the run in seconds instead of minutes. A formatting slip should not wait behind a long test suite to be reported.
  **Seen in:** step order in `lint.yml`: format check, then lint, then type check; tests run in their own workflow.

- **Gate vs fixer** — `ruff format --check` only *reports* (exit code `1` if anything is wrong). `ruff format` *fixes* files. CI runs the checking version because a runner is thrown away after the job: any fix it made would vanish, and a green check would hide that the branch is still wrong. Fix on your machine, then commit.
  **Seen in:** `--check` in `lint.yml` versus `uv run ruff format` locally.

## Writing workflows

- **Split workflows by need** — give each workflow one job of work and name the file for it (`lint.yml`, `test.yml`, later `deploy.yml`) instead of one `ci.yml` doing everything. Lint needs no database, so it starts and fails fast; tests get their Postgres service; deployment gets its own trigger and secrets. Separate workflows run in parallel, and a red check says what broke.
  **Seen in:** `.github/workflows/lint.yml` and `test.yml`.

- **Job name = check name** — GitHub shows the check as `<workflow name> / <job name>` (here `Lint / lint` and `Test / test`), but branch rules require only the job name, such as `test`. Renaming the workflow is safe; renaming the job is not. Rename the job later and the required check never shows up, so every PR waits forever. Name it for everything it does before making it required.
  **Seen in:** the `lint` and `test` jobs.

- **Skipping a required check safely** — a workflow-level `paths-ignore` stops the workflow from starting, so a required check never reports and the PR waits forever ("Expected — Waiting for status"). Skip at the *job* level instead: a small job decides, and the required job runs only `if:` it said so. A job skipped by `if:` counts as passed. Make the skip fail-safe: run unless the decision is a clear "no", so a broken decision job runs the tests instead of skipping them.

  ```yaml
  test:
    needs: changes
    if: ${{ !cancelled() && needs.changes.outputs.code != 'false' }}
  ```

  **Seen in:** `test.yml`, where pull requests that change only `docs/` skip the tests; `lint` still runs, because ruff checks the code in Markdown too.

- **`concurrency` and `cancel-in-progress`** — runs of the same workflow on the same branch share one queue, and a new push cancels the older run, so CI minutes aren't spent testing a commit nobody cares about anymore.

  ```yaml
  concurrency:
    group: ${{ github.workflow }}-${{ github.ref }}
    cancel-in-progress: true
  ```

  **Seen in:** the top of each workflow.

- **Default variables (`GITHUB_REF_NAME`, `GITHUB_SHA`)** — GitHub sets these on the machine before each step runs, so a script can ask what it is running for: `GITHUB_REF_NAME` is the branch or tag name, `GITHUB_SHA` the commit. You won't find them defined in the repository. Like a delivery slip already filled in when the parcel reaches you.
  **Seen in:** `deploy.yml`, where `${GITHUB_REF_NAME#v}` turns the tag `v0.10.0` into the version `0.10.0`.

- **`timeout-minutes`** — the longest a job may run before GitHub kills it. The default is 6 hours, so a hung test or a database that never becomes healthy would burn minutes and block the PR all that time. Set it a few times above the normal run time.
  **Seen in:** `timeout-minutes: 5` for lint and `10` for tests.

## Keeping CI safe and repeatable

- **Least privilege** — give a job only the permissions it needs. A job that only reads code gets `contents: read`, so a compromised step cannot push or open releases.
  **Seen in:** the `permissions:` block in each workflow.

- **Supply-chain pinning** — a third-party action is someone else's code running with access to your repo. A tag like `v4` can be moved to point at different code; a full commit SHA cannot. Pin the SHA and keep the version in a comment for humans:

  ```yaml
  - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
  ```

  **Seen in:** every `uses:` line in the workflows.

- **Pinned tool version** — `setup-uv` installs uv itself, and without a version it grabs the newest release, which could change behaviour on a day nothing in the repo changed. Leaving its `version` input out makes it read `required-version` from `pyproject.toml`, so CI, your laptop and the deploy builder all use a uv from the same range (see *Pinning the tool version* in the dependencies page).
  **Seen in:** the `setup-uv` step in the workflows, with no `version`.

- **Build matrix** — one job definition run several times with different settings, such as each supported Python version. It answers "does this still work on the oldest version we promise to support?"
  This project chose not to use one: CI tests only `3.13`, the oldest supported version, which keeps the `requires-python = ">=3.13"` promise honest. The cost is that a break only on newer Pythons shows up locally instead of in CI. A library, where users pick the Python version, would test the whole range.
  **Seen in:** `.python-version`, which CI reads; `requires-python` in `pyproject.toml`.

- **Duplicated facts in config** — the `3.13` in `.python-version`, which CI reads, repeats the floor from `requires-python`. Bump one without the other and CI fails loudly (`uv sync --locked` refuses an unsupported Python), which is safe but still two places to edit. Options: change both in the same PR, or derive one from the other in a workflow step.
  **Seen in:** `.python-version` and `pyproject.toml`.

- **`pipefail`** — in `a | b`, the shell normally reports only whether `b` worked, so a failed dump piped into a working encryption step would look like a successful backup. With `pipefail` the whole line fails if any part does. Like a relay team that's disqualified when any runner drops the baton, not just the last one.
  **Seen in:** `shell: bash` in `backup.yml`; GitHub turns `pipefail` on only when the shell is named explicitly.

- **Dependency cache** — CI keeps the downloaded packages between runs, so it doesn't fetch them from the internet every time. Only runs on `main` save it; pull requests reuse main's copy without uploading their own, which once took 104 seconds for a 7-second lint. Like a shared pantry that only the head chef restocks.
  **Seen in:** `save-cache: ${{ github.ref == 'refs/heads/main' }}` in `lint.yml` and `test.yml`.

- **Re-runnable jobs** — a job should give the same result when run twice, so a retry or a rollback doesn't fail just because the first run already did its work. The release job checks whether the release exists before creating it. The same idea as idempotency in the API.
  **Seen in:** the release job in `deploy.yml`.

## Checks on your machine

- **Pre-commit hook** — a check that runs on your machine every time you `git commit`, so a formatting slip is fixed before it ever reaches CI ("shift left"). It is a convenience, not a gate: it only runs where someone installed it, and `--no-verify` skips it. A `repo: local` hook runs `uv run ruff`, so it uses the same ruff version as `uv.lock` and CI.
  **Seen in:** `.pre-commit-config.yaml`, which runs `ruff format`, `ruff check --fix` and `ty check`.

- **Why a fixing hook still fails the commit** — when a pre-commit hook changes a file (ruff reformatting it), pre-commit stops the commit on purpose: the fixed version is not what you staged, so you look at it, `git add` it and commit again. Auto-staging the fix is possible with a custom hook but risky, because it can also stage unrelated unstaged edits in the same file. Format on save in the editor avoids the failed commit in the first place.
  **Seen in:** `ruff format` reporting "files were modified by this hook".

- **Formatters check code inside docs too** — ruff also formats Python code blocks inside Markdown files, so a docs-only change can fail the format check. A pre-commit hook limited to `types: [python]` never looks at `.md` files and lets it through; CI's `ruff format --check` runs on everything and catches it. Give the hook the same reach as CI (`types_or: [python, markdown]`) so the failure shows up on your machine first.
  **Seen in:** glossary code examples with hand-aligned comments failing `Lint / lint` on a Markdown-only PR.

## Repository rules

- **Branch ruleset** — GitHub rules that guard a branch. Ours on `main` blocks deletion and force pushes, requires a pull request, and requires the `lint` and `test` checks to pass. Two choices worth knowing:
  - *Bypass list*: who may skip the rules. Ours is empty, so not even the owner can push straight to `main`. Safer, but if CI ever breaks you must turn the ruleset off to fix it.
  - *Require branches to be up to date*: stops two PRs that each pass alone from breaking `main` together. Costs an update click whenever `main` moves. Off here, since it's a solo repo.
  **Seen in:** Settings → Rules → Rulesets → `protect-main`.

- **Auto-delete head branches** — a repo setting that deletes a PR's branch on GitHub once it merges. Your local copy of the branch stays until you remove it yourself. Removing it needs `git branch -D` rather than `-d`, because a squash merge puts a new commit on `main`, so git can't tell the branch was merged.
  **Seen in:** Settings → General → Pull Requests.

- **Release automation (release-please)** — a workflow that reads conventional commits on `main` and keeps a *release PR* open with the version bump and changelog entries (`feat` → minor, `fix` → patch, `feat!` → major). Merging that PR creates the tag and GitHub Release. You still choose *when* to release. semantic-release is the alternative that releases on every qualifying merge. It needs `contents: write` and `pull-requests: write`, and tags made with the default `GITHUB_TOKEN` don't trigger other workflows.
  **Seen in:** planned, not set up yet; releases so far, starting with `v0.1.0`, are made by hand.
