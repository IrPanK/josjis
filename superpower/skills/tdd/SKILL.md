---
name: tdd
description: >-
  Test-driven development loop: write a failing test that captures the required
  behavior, confirm it fails for the right reason, implement the minimum to pass,
  then refactor with tests green. Use when the user asks for TDD, test-first, or
  wants a feature/bugfix built against tests.
---

# Test-driven development

## 0. Learn the test setup
Find the framework, file layout, naming, fixtures, and the command to run a single test (look at existing tests and the manifest; `/verify` can detect commands). Match the existing style exactly.

## 1. Red
- Write the smallest test (or a few) that expresses the required behavior, including at least one edge case (empty, boundary, error path).
- Run only the new test(s). Confirm they **fail**, and fail for the expected reason (assertion on missing behavior — not an import error or typo). If they pass already, the behavior exists or the test is wrong: investigate.

## 2. Green
- Implement the minimum production code to make the test pass. No speculative extras.
- Run the new test(s) until green. Never modify the test to fit the implementation unless the test was wrong (say so).

## 3. Refactor
- Clean up duplication and naming in both code and tests while keeping everything green.
- Run the surrounding suite / full suite (`/verify`).

## 4. Repeat
Iterate red → green → refactor per behavior until the request is covered.

## 5. Report
The behaviors covered (test names), commands run with results, and anything intentionally left untested.
