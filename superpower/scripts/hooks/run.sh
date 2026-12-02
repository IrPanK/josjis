#!/bin/sh
# Launcher for Superpower hooks.
# Hooks may run from a GUI process whose PATH lacks Homebrew, so look for
# python3 in the usual places. If none is found, exit non-zero: Antigravity
# logs the failure and fails open (the default permission policy still applies).
# Usage: sh ./scripts/hooks/run.sh <hook_name>

HOOK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
NAME="$1"

case "$NAME" in
  guard_command|guard_files|session_context|track_activity|verify_gate) ;;
  *) echo "superpower: unknown hook '$NAME'" >&2; exit 2 ;;
esac

PY=""
for candidate in "$(command -v python3 2>/dev/null)" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -n "$candidate" ] && [ -x "$candidate" ]; then
    PY="$candidate"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "superpower: python3 not found; hook '$NAME' skipped" >&2
  exit 1
fi

exec "$PY" -B "$HOOK_DIR/$NAME.py"
