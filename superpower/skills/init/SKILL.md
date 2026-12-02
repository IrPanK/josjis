---
name: init
description: >-
  Analyze the repository and create or improve an AGENTS.md file that gives
  future agent sessions the essential commands, architecture, and conventions.
  Use when the user asks to initialize the repo for agents, write/update
  AGENTS.md or GEMINI.md, or document how an agent should work in this codebase.
---

# Initialize AGENTS.md

AGENTS.md at the repository root is loaded into every Antigravity session in this repo (always on, 24 KB cap, no frontmatter). Make it short, specific, and high-signal: everything in it costs context on every turn.

## 1. Gather (parallelize; delegate broad sweeps to `explorer` subagents)
- Existing agent docs: AGENTS.md, GEMINI.md, CLAUDE.md, `.agents/rules/*`, `.cursor/rules`, `.cursorrules`, `.github/copilot-instructions.md`
- README, CONTRIBUTING, manifests (package.json, pyproject.toml, go.mod, Cargo.toml, Makefile, …), CI config (`.github/workflows/`), lint/format config
- Verification commands: `python3 <verify-skill-dir>/scripts/detect_checks.py <root>` (from the `verify` skill)
- Top-level layout: `git ls-files | awk -F/ '{print $1}' | sort | uniq -c | sort -rn | head -30`

## 2. Write
If AGENTS.md exists, improve it in place: keep correct content, fix stale facts, remove fluff. Otherwise create it with:

```markdown
# AGENTS.md

## Commands
- Install: …
- Build: …
- Test (all / single test): … / …
- Lint / format / typecheck: …

## Architecture
<The big picture that requires reading several files to understand: main components, how they talk, where the entry points are, key data flow. 5-15 lines.>

## Conventions
<Only non-obvious, project-specific rules: patterns to follow, things to avoid, naming, error handling, test layout, generated files not to edit.>
```

Rules:
- Include only what an agent can't trivially discover and would otherwise get wrong. No generic advice ("write clean code", "add tests"), no exhaustive file listings, no invented sections.
- Every command must come from the repo (scripts, CI, docs) — never guess. Note how to run a **single** test.
- Important content from CLAUDE.md, `.cursorrules`, or Copilot instructions should be merged in. If the team keeps CLAUDE.md, you may include it with `@[CLAUDE.md](CLAUDE.md)` instead of duplicating it.
- Keep it well under 24 KB (aim for < 150 lines).

## 3. Confirm
Show a short summary of what was written or changed. Do not commit unless asked.
