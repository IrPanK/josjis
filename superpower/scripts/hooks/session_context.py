"""SessionStart hook: inject a compact environment + git snapshot.

Gives the agent the same situational awareness Claude Code starts with:
date, platform, working directory, git branch, main branch, working-tree
status, recent commits, and the project's detected verification commands.
The snapshot is taken once at session start and is not updated afterwards.
"""

import datetime
import os
import platform
import subprocess
import sys

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOOK_DIR)
sys.path.insert(0, os.path.join(HOOK_DIR, "..", "..", "skills", "verify", "scripts"))

import hooklib  # noqa: E402

MAX_STATUS_LINES = 25


def git(cwd, *args):
    try:
        out = subprocess.run(
            ("git",) + args,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
            check=False,
            env=dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0"),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", errors="replace").rstrip()


def git_snapshot(cwd):
    top = git(cwd, "rev-parse", "--show-toplevel")
    if top is None:
        return ["Git: not a git repository."]
    lines = ["Git repository root: %s" % top]
    branch = git(cwd, "branch", "--show-current") or "(detached HEAD)"
    lines.append("Current branch: %s" % branch)
    default = git(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if default:
        lines.append("Main branch (use for PRs): %s" % default.split("/", 1)[-1])
    upstream = git(cwd, "rev-list", "--left-right", "--count", "@{upstream}...HEAD")
    if upstream:
        parts = upstream.split()
        if len(parts) == 2:
            lines.append("Upstream: %s behind, %s ahead" % (parts[0], parts[1]))
    status = git(cwd, "status", "--porcelain", "--untracked-files=normal")
    if status is not None:
        entries = [s for s in status.splitlines() if s.strip()]
        if not entries:
            lines.append("Status: clean")
        else:
            lines.append("Status (%d changed):" % len(entries))
            lines.extend("  " + e for e in entries[:MAX_STATUS_LINES])
            if len(entries) > MAX_STATUS_LINES:
                lines.append("  ... %d more" % (len(entries) - MAX_STATUS_LINES))
    log = git(cwd, "log", "-5", "--pretty=format:%h %s")
    if log:
        lines.append("Recent commits:")
        lines.extend("  " + l for l in log.splitlines())
    return lines


def checks_snapshot(cwd):
    try:
        import detect_checks  # noqa: WPS433
        checks = detect_checks.detect(cwd)
    except Exception:  # noqa: BLE001
        return []
    if not checks:
        return ["Verification commands: none detected (ask or inspect the repo)."]
    return ["Verification commands detected:"] + [
        "  %s: %s" % (c["kind"], c["command"]) for c in checks[:8]
    ]


def handle(payload):
    if not hooklib.load_config()["sessionContext"]:
        return {}
    cwd = payload.get("cwd") or (payload.get("workspacePaths") or [""])[0]
    lines = [
        "[superpower] Session environment snapshot (taken at session start; it does not update):",
        "Date: %s" % datetime.date.today().isoformat(),
        "Platform: %s %s" % (platform.system(), platform.release()),
    ]
    if cwd and os.path.isdir(cwd):
        lines.append("Working directory: %s" % cwd)
        lines.extend(git_snapshot(cwd))
        lines.extend(checks_snapshot(cwd))
    else:
        lines.append("Working directory: (none)")
    text = "\n".join(lines)
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


if __name__ == "__main__":
    sys.exit(hooklib.run(handle, {}))
