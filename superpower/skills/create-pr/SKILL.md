---
name: create-pr
description: >-
  Open a GitHub pull request for the current branch with the gh CLI: verify the
  branch state, push it, and write a clear title and description from the full
  branch diff. Use only when the user asks to open/create a pull request.
disable-model-invocation: true
---

# Create a pull request

## 1. Preflight (run in parallel)
- `gh auth status` (if not authenticated, ask the user to run `gh auth login` themselves and stop)
- `git status --short`, `git branch --show-current`
- Base branch: from the session snapshot, or `git symbolic-ref --short refs/remotes/origin/HEAD` → strip `origin/`
- `git log --oneline <base>..HEAD` and `git diff <base>...HEAD --stat`
- `gh pr view --json url,state 2>/dev/null` (a PR may already exist → report its URL and stop unless asked to update it)

Stop and tell the user if: the current branch is the base branch (offer to create a feature branch), there are uncommitted changes they likely want included (offer `/commit`), or there are no commits ahead of base.

## 2. Understand the whole change
Read the full `git diff <base>...HEAD`, not just the last commit. The PR describes everything on the branch.

## 3. Push
`git push -u origin HEAD` (never force-push unless the user explicitly asked; never push to the base branch).

## 4. Create
Write the body to a temp file and pass it with `--body-file` to avoid quoting problems:

```
## Summary
- <1-3 bullets: what changed and why>

## Testing
- <commands run and results; or what still needs manual testing>
```

`gh pr create --base <base> --title "<concise title in repo style>" --body-file <tmpfile>`
Add `--draft` if the user asked for a draft or the work is incomplete.

## 5. Report
Return the PR URL. Never merge the PR.
