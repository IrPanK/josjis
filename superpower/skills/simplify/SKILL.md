---
name: simplify
description: >-
  Review recently changed code for reuse, simplification, and efficiency, then
  apply the cleanups without changing behavior. Use when the user asks to
  simplify, clean up, tidy, or de-duplicate their changes. Quality only: it does
  not hunt for bugs (use code-review for that).
---

# Simplify

## 1. Scope
Default to the pending changes (`git diff HEAD` + untracked files). If the user named files, use those. Never expand to unrelated code.

## 2. Look for
- **Reuse**: new code that duplicates an existing helper/util/component in the repo (search for it) → call the existing one.
- **Dead weight**: unused variables, imports, parameters, branches; commented-out code; debug prints; narrating comments ("// added X").
- **Over-engineering**: needless abstractions, single-use wrappers, premature generalization, config for things that never vary.
- **Clarity**: deeply nested conditionals → early returns; long functions with separable steps; unclear names.
- **Efficiency**: repeated work in loops, N+1 queries, quadratic scans with an obvious linear form, needless copies.
- **Consistency**: deviations from the file's/codebase's established patterns.

## 3. Apply
- Make each change behavior-preserving. If a cleanup would change behavior or public API, list it instead of applying it.
- Keep diffs minimal and in the project's style.

## 4. Verify and report
Run the relevant checks (`/verify`). Report the cleanups applied (`path:line` + one line each), and any you deliberately skipped and why.
