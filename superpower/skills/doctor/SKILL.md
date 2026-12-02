---
name: doctor
description: >-
  Diagnose the Superpower harness itself: check that python3/git/gh are
  reachable, every hook responds with valid JSON, the guards block what they
  should, and show recent guard decisions. Use when hooks seem inactive, a
  command was unexpectedly blocked, or the user asks if the harness is working.
---

# Superpower doctor

1. Run the self-test from this skill's directory:
   `sh <this-skill-dir>/scripts/doctor.sh`
2. Read its report. Each line is `OK`, `WARN`, or `FAIL` with a reason.
3. Explain any WARN/FAIL to the user with the concrete fix (e.g. install python3, `gh auth login`, re-enable a guard in `~/.gemini/config/superpower.json`).
4. If the user asked why something was blocked, show the matching entries from the "Recent guard decisions" section.

Configuration (all default `true`), in `~/.gemini/config/superpower.json`:
```json
{ "commandGuard": true, "fileGuard": true, "sessionContext": true, "verifyGate": true }
```
To disable the whole plugin: `agy plugin disable superpower`.
