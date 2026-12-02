---
name: commit
description: >-
  Create a git commit for the current changes following a strict safety protocol:
  inspect, stage specific files, write a message in the repo's style, handle
  pre-commit hook failures with a new commit. Use only when the user asks to
  commit.
disable-model-invocation: true
---

# Commit

## 1. Inspect (run in parallel)
- `git status --short`
- `git diff HEAD` (staged + unstaged)
- `git log -10 --pretty=format:'%h %s'` (learn the message style: conventional commits? imperative? prefixes?)
- `git branch --show-current`

If there is nothing to commit, say so and stop. If the current branch is the default branch (main/master) and the user did not say to commit there, create a branch first: `git switch -c <type>/<short-topic>`.

## 2. Decide what to stage
- Stage specific paths: `git add -- <path> <path>`. Never `git add -A` / `git add .` blindly.
- Do NOT stage: `.env*` (except examples), keys, credentials, large binaries, build output, editor junk, or unrelated changes the user didn't mention. If any secret-looking file is changed, warn the user and leave it unstaged.
- If the changes mix unrelated concerns, propose splitting into separate commits.

## 3. Write the message
- Match the repository's style. Default: imperative subject ≤ 72 chars (`Fix race in session refresh`), blank line, a short body explaining **why** (not a list of files).
- Pass it with -m (or a heredoc) — never open an editor:
  ```
  git commit -m "Subject" -m "Body paragraph"
  ```
- Never use `--no-verify`, `--amend` (unless the user explicitly asked to amend their own last commit), or change git config.

## 4. Handle hooks
If a pre-commit hook fails: read the output, fix the issue (or let auto-formatters' changes stand), re-stage, and create the commit again as a NEW commit. Never bypass the hook. If it fails for reasons outside the change, report it and stop.

## 5. Confirm
Run `git status --short` and `git log -1 --stat` and report the commit hash and subject. Do not push unless the user asked.
