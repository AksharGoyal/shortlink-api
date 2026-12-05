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
