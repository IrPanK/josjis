# Superpower — a disciplined harness for Antigravity

Superpower turns the Antigravity agent into a careful senior engineer: it reads before it edits, verifies before it claims success, asks before anything irreversible, and has a toolbox of proven workflows. One plugin bundles an always-on rule, 11 skills, 6 subagents, and 4 lifecycle hooks.

## What's inside

### Always-on rule (`rules/AGENTS.md`)
The operating doctrine: act rather than narrate; understand code before changing it; small root-cause fixes; verify and report outcomes faithfully; track multi-step work; confirm before hard-to-undo actions; git discipline; concise communication with `file:line` references.

### Hooks (`hooks.json`)
| Hook | Event | What it does |
| --- | --- | --- |
| `superpower-command-guard` | PreToolUse `run_command` | **Denies** catastrophic or hanging commands (`rm -rf /` or `~`, `mkfs`, `dd` to disks, fork bombs, `git rebase -i`, `git add -p`, `git commit` without `-m`). **Force-asks** for irreversible or outward-facing actions (`git reset --hard`, `git clean -f`, `rm -r` of non-build paths, discarding uncommitted changes, `branch -D`, `stash drop`, force push, `curl … \| sh` or download-then-run, `sudo`, publish, `terraform apply`, `DROP TABLE`/unbounded `DELETE`, ORM database resets, `gh pr merge`). **Asks** for risky but recoverable ones (push to main, `--amend`, `--no-verify`, `kill`, reading `.env` via the shell). Quote- and heredoc-aware; looks inside `$( )`, backticks, subshells, `if`/`for` bodies, `sh -c`, `eval`, `xargs`. |
| `superpower-file-guard` | PreToolUse `read_file\|write_file\|edit_file` | Denies writes inside `.git/`; always asks before writing secrets (`.env*`, keys, credentials); asks before reading them; asks before hand-editing lockfiles. |
| `superpower-session-context` | SessionStart | Injects a snapshot: date, platform, cwd, git branch, main branch, upstream ahead/behind, status, last 5 commits, and the project's detected test/lint/build commands. |
| `superpower-verify-gate` | PostToolUse + Stop | Tracks code edits and verification commands per conversation. If the agent tries to finish after editing code without running tests/lint/build, it is sent back **once** to verify — or to say plainly why it can't. Never loops. |

How decisions behave (verified live through the CLI and the ACP server):

| Decision | Default / Request-review mode | Auto / Turbo mode | Headless `agy -p` |
| --- | --- | --- | --- |
| `deny` | blocked | blocked | blocked |
| `force_ask` | always prompts | always prompts | auto-denied (nobody to ask) |
| `ask` | prompts (honors "always allow") | the mode's own policy decides | the mode's own policy decides |

All hooks fail open (a broken hook never blocks your work) and need only `python3` (3.8+), found automatically even when PATH is minimal.

### Skills (slash commands)
| Skill | Use |
| --- | --- |
| `/init` | Create or improve `AGENTS.md` with real commands, architecture, conventions |
| `/explore` | Map a codebase with parallel read-only explorer subagents |
| `/debug` | Reproduce → hypothesize → root-cause fix → regression test |
| `/tdd` | Red → green → refactor loop |
| `/verify` | Detect and run typecheck/lint/tests/build; fix or report failures |
| `/code-review` | Find and verify real bugs in a diff, branch, commit, PR, or files |
| `/security-review` | Trace untrusted input to sinks; verified, exploitable findings only |
| `/simplify` | Behavior-preserving cleanup of your changes |
| `/commit` | Safe commit protocol (explicit staging, repo-style message, no hook bypass) — runs only when you invoke it |
| `/create-pr` | Push and open a PR with `gh` from the full branch diff — runs only when you invoke it |
| `/doctor` | Self-test the harness and show recent guard decisions |

### Subagents
`code-reviewer`, `security-auditor`, `explorer` (flash), `architect` (pro), `test-runner` (flash), `verifier` — all read-only (`read_file`, `run_command` in the sandbox), invoked via `invoke_subagent`.

## Configuration
Optional `~/.gemini/config/superpower.json` (every key defaults to `true`):
```json
{ "commandGuard": true, "fileGuard": true, "sessionContext": true, "verifyGate": true }
```
Guard decisions are logged to `~/.gemini/<antigravity-cli|antigravity|antigravity-ide>/plugin_data/superpower/state/audit.log`.

Disable everything: `agy plugin disable superpower`. Remove: `agy plugin uninstall superpower`.
