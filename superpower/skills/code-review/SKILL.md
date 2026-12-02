---
name: code-review
description: >-
  Review code changes for real correctness bugs and verify each finding before
  reporting it. Use when the user asks to review their changes, a diff, a branch,
  a commit, a pull request number, or specific files. Not for style-only cleanup
  (use simplify) or a security audit (use security-review).
---

# Code review

Goal: a short list of **verified** defects, ranked by severity. No nits, no padding.

## 1. Determine the target
Interpret the user's arguments (if any):
- Nothing given → uncommitted work: `git diff HEAD` plus untracked files from `git status --short`. If that is empty, the current branch vs its base: `git diff $(git merge-base HEAD <main>)...HEAD` (main branch from the session snapshot, or `git symbolic-ref --short refs/remotes/origin/HEAD`).
- A PR number/URL → `gh pr view <n>` and `gh pr diff <n>`.
- A branch, commit, or range → `git diff <base>...<branch>` / `git show <sha>`.
- File paths → review those files as they are now.
Read the project's AGENTS.md / GEMINI.md rules: violations of explicit project rules count as findings.

## 2. Review
- Small change (< ~300 changed lines): review it yourself.
- Larger change: split it by file or area and call `invoke_subagent` with one `code-reviewer` subagent per chunk **in a single call** so they run in parallel. Give each the exact command to see its chunk and the intent of the change.

What counts: logic errors, wrong conditions, boundary/off-by-one, null/empty handling, swallowed or mis-reported errors, leaks, races, broken callers/contracts, missing migrations, wrong types/units, security flaws, project-rule violations.

## 3. Verify every candidate
For each candidate, trace a concrete input to the wrong outcome. When cheap, prove it (run an existing test, a one-off script in a temp dir). For high-stakes findings, ask a `verifier` subagent to try to refute it. Drop anything that doesn't survive.

## 4. Report
Most severe first:

```
1. path/to/file.ts:42 — <defect in one sentence>
   Scenario: <input/state> → <wrong result>
   Confidence: confirmed | plausible   Fix: <one line>
```

End with one line: what was reviewed and how many candidates were discarded. If nothing survived, say "No verified issues" and what you checked.

## 5. Fixing
Only change code if the user asked for fixes (e.g. "review and fix"). Then fix the confirmed findings, run the relevant checks (`/verify`), and report each finding as fixed / skipped (with reason).
