# Working habits

Habits for keeping changes small, clear and reviewable.

- **YAGNI ("you aren't gonna need it")** — don't build or install something just in case. Add it when you actually need it. Every extra piece is something to maintain and keep safe.
  **Seen in:** dependencies added only when a feature needs them.

- **One concern per pull request** — CI, pre-commit and a feature each get their own branch and PR. Easier to review, one clear changelog line, and each can be reverted alone.
  **Seen in:** the `ci/`, `chore/` and `feat/` branches.

- **`$'...'` and heredocs in the shell** — two ways to pass multi-line text to a command. `$'## Changes\n- item'` turns `\n` into a real newline (plain `'...'` would keep the backslash). A heredoc lets you type the lines for real:
  ```bash
  gh pr create --title "…" --body-file - <<'EOF'
  ## Changes
  - item
  EOF
  ```
  `--body-file -` means "read the body from standard input", and quoting `'EOF'` stops the shell from expanding backticks or `$` inside it.
  **Seen in:** the `gh pr create` commands used for this repo's PRs.

- **Single source of truth** — each fact lives in one place that everything else reads. Two copies drift apart. CI installs from the same `uv.lock` you use, and the pre-commit hook runs `uv run ruff`, so the ruff version has exactly one owner.
  **Seen in:** `uv sync --locked` in `ci.yml`; `repo: local` hooks in `.pre-commit-config.yaml`.

- **Fail loudly on bad input** — reject input that makes no sense instead of quietly guessing what was meant. Turning `limit=-5` into the default would hide a bug in the client; a `422` tells them right away.
  **Seen in:** `Query(20, ge=1, le=100)` on `GET /links`.

- **Isolate the risky change** — put the change most likely to break things on its own, so a failure points straight at it. Majors get their own Dependabot PR; features, CI and pre-commit each get their own PR.
  **Seen in:** `update-types: ["minor", "patch"]` in `dependabot.yml`.

- **Automation needs a gate it can't skip** — a bot that opens PRs is only safe when a required check stands between it and `main`. Set up the gate before the bot.
  **Seen in:** the `protect-main` ruleset requiring `lint-and-test`, set up before Dependabot.

- **Look at the data before guessing** — when something fails, print or inspect the actual value before changing code. `print(body)` with `pytest -s` showed that `items` held strings, which explained the `TypeError` at once.
  **Seen in:** `uv run pytest -q -s -k list_links`.

- **Don't reuse a branch after a squash merge** — a squash merge puts a *new* commit on `main` with the same changes. The old commits are still on your branch, so git sees both sides editing the same lines and the next PR from that branch conflicts. After merging, delete the branch and start the next work from fresh `main`. To rescue one, replay only the new commits: `git rebase --onto origin/main <last-merged-commit>`, then `git push --force-with-lease`.
  **Seen in:** PR #10 conflicting after PR #9 was squash-merged from the same branch.

- **Check what's staged before committing** — `git commit` takes *everything* staged, not just the files you added last. An earlier `git add .` or an editor's "commit all" button can sweep code into a "docs" commit. Run `git status` and `git diff --staged --stat` first; `git restore --staged <file>` takes a file back out.
  **Seen in:** a "docs: …" commit that also carried `main.py` and tests into PR #9.
