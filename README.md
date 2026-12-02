# ClaudeCodeAntiGravity

The **Superpower** plugin for Google Antigravity (`agy` CLI, Antigravity App, IDE): a Claude Code–style harness with safety guards, a verify-before-done gate, git-aware session context, review/debug/TDD/commit workflows, and specialist subagents.

See [superpower/README.md](superpower/README.md) for everything it contains.

## Install / update
```sh
./install.sh
```
This runs the hook test suite and `agy plugin validate --strict`, then `agy plugin install ./superpower` (re-running replaces the installed copy). Start a new conversation and run `/doctor`.

## Develop
```sh
python3 -m unittest discover -s tests -v       # hook tests (run through the real launcher)
agy plugin validate --strict ./superpower      # official loader checks
sh superpower/skills/doctor/scripts/doctor.sh  # self-test
```

Layout:
```
superpower/
  plugin.json  hooks.json  rules/AGENTS.md
  agents/*.md            6 subagents
  skills/*/SKILL.md      11 skills (+ verify/scripts/detect_checks.py, doctor/scripts/doctor.sh)
  scripts/hooks/         run.sh launcher + Python hooks
tests/test_hooks.py
```
