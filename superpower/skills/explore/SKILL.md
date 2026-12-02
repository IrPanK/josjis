---
name: explore
description: >-
  Map an unfamiliar codebase or answer a broad "how does X work / where is Y"
  question by fanning out parallel read-only explorer subagents and synthesizing
  their findings into a concise, referenced overview. Use when onboarding to a
  repository, before a large change, or for questions spanning many files.
---

# Explore

## 1. Frame the question
Turn the request into 2–5 independent investigation tracks. Defaults for "explain this repo":
1. Entry points, build/run/test commands, and top-level layout
2. Core domain model and data flow (request/input → processing → storage/output)
3. External integrations, configuration, and environments
4. Testing strategy and CI
For a targeted question, split by subsystem or by the stages of the flow.

## 2. Fan out
Do a quick orientation yourself first (`git ls-files | head -200`, read README/AGENTS.md, the manifest). Then call `invoke_subagent` once with one `explorer` subagent per track (they run in parallel). Give each the track question, the relevant directories, and ask for conclusions with `path:line` references, not file dumps.

## 3. Synthesize
Combine results into a short overview:
- One-paragraph summary
- Key components (path → responsibility)
- The main flow, step by step with `path:line`
- How to build, run, and test
- Gotchas / open questions
Cross-check any claim that two subagents disagree on before reporting it. Offer to save the overview (e.g. into AGENTS.md via `/init`) rather than writing files unasked.
