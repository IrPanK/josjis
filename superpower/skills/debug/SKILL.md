---
name: debug
description: >-
  Systematic root-cause debugging: reproduce the failure, form and test
  hypotheses with evidence, fix the cause (not the symptom), and prove the fix
  with a regression test. Use when the user reports a bug, a failing test, a
  crash, an error message, flaky behavior, or "it doesn't work".
---

# Debug

Never guess-and-patch. Every step is driven by evidence.

## 1. Reproduce
- Get the exact failure: command, input, error text, stack trace, logs. If the user gave an error, find where it is raised (`rg -n "<message>"`).
- Reproduce it locally with the smallest command possible (single test, one-off script in a temp dir). Record the command — you will re-run it.
- If you cannot reproduce, gather more evidence (logs, versions, env, config differences) before changing anything; tell the user what you need if blocked.

## 2. Localize
- Read the stack trace bottom-up to the first frame in project code; read that code and its callers.
- Check what changed recently: `git log -p --since=<when it last worked> -- <paths>` or `git bisect run <repro>` when there is a known good commit (non-interactive only).
- For broad hunts across many files, delegate to an `explorer` subagent.

## 3. Hypothesize and test
- Write down 1–3 concrete hypotheses ranked by likelihood.
- Test the top one with the cheapest decisive experiment: a targeted print/log, an assertion, a debugger-free script, a narrowed input. Remove temporary instrumentation afterwards.
- If evidence refutes it, move to the next. Don't stack speculative fixes.

## 4. Fix the root cause
- Fix where the defect originates, not where it surfaces. No catch-and-ignore, no special-casing the failing input, no weakened assertions.
- Search for the same bug pattern elsewhere (`rg`) and mention other occurrences.

## 5. Prove it
- Add or update a regression test that fails before the fix and passes after (run it both ways when practical).
- Re-run the original reproduction and the surrounding test suite (`/verify`).
- For a non-trivial or high-stakes fix, ask a `verifier` subagent to try to refute it.

## 6. Report
Root cause (one or two sentences, with `path:line`), the fix, the evidence it works (commands + results), and any related risks.
