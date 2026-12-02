---
name: verify
description: >-
  Detect and run a project's verification commands (typecheck, lint, tests,
  build), then fix or report failures. Use after changing code, before
  committing, when the user asks to run checks or tests, or when the Superpower
  verify-gate asks for verification.
---

# Verify

## 1. Find the checks
Run the detector from this skill's directory against the project root:

`python3 <this-skill-dir>/scripts/detect_checks.py <project-root>`

Also honor anything the project's AGENTS.md / GEMINI.md / CONTRIBUTING / README says about how to test — the project's own instructions win over detection. If nothing is found, look for CI config (`.github/workflows/*.yml`) and mirror its steps.

## 2. Run them, cheapest first
typecheck → lint → targeted tests (for the files you changed) → full test suite → build (if the change affects packaging or the user asked).
- Long or noisy suites: delegate to a `test-runner` subagent so the output stays out of your context.
- Commands needing network/services the sandbox lacks: say so, and ask the user before running outside the sandbox.
- Never edit tests to make them pass unless the test itself is wrong (and say why).

## 3. Fix and re-run
For failures caused by your change: fix the root cause and re-run the failing check, then the broader suite. For pre-existing failures (fail on a clean checkout too — check with `git stash` only if the user agrees, or compare with CI), report them separately; don't hide them.

## 4. Report
One line per check: command → pass/fail (counts). List remaining failures with `path:line` and whether they are pre-existing. Never claim a check passed unless you saw it pass in this session.
