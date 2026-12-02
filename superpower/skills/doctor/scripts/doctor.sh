#!/bin/sh
# Superpower self-test. Read-only except for writing to the plugin's state dir.
SKILL_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ROOT=$(CDPATH= cd -- "$SKILL_DIR/../.." && pwd)
RUN="$ROOT/scripts/hooks/run.sh"

ok()   { printf "OK    %s\n" "$*"; }
warn() { printf "WARN  %s\n" "$*"; }
fail() { printf "FAIL  %s\n" "$*"; }

echo "Superpower doctor — plugin root: $ROOT"

PY=""
for c in "$(command -v python3 2>/dev/null)" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -n "$c" ] && [ -x "$c" ]; then PY="$c"; break; fi
done
if [ -n "$PY" ]; then ok "python3: $PY ($("$PY" --version 2>&1))"; else fail "python3 not found — all hooks are inactive (they fail open)"; fi

if command -v git >/dev/null 2>&1; then ok "git: $(git --version)"; else warn "git not found — session git context unavailable"; fi
if command -v gh >/dev/null 2>&1; then
  if gh auth status >/dev/null 2>&1; then ok "gh: authenticated"; else warn "gh: installed but not authenticated (needed for /create-pr; run: gh auth login)"; fi
else
  warn "gh not found (needed only for /create-pr and PR reviews)"
fi

for f in plugin.json hooks.json rules/AGENTS.md; do
  if [ -f "$ROOT/$f" ]; then ok "present: $f"; else fail "missing: $f"; fi
done

[ -n "$PY" ] || exit 1

PROBE_DATA=$(mktemp -d 2>/dev/null || echo "${TMPDIR:-/tmp}/superpower-doctor-$$")
probe() { # name, expected substring, payload
  out=$(printf '%s' "$3" | PLUGIN_DATA="$PROBE_DATA" sh "$RUN" "$1" 2>/dev/null)
  if printf '%s' "$out" | "$PY" -c 'import json,sys; json.load(sys.stdin)' >/dev/null 2>&1; then
    case "$out" in
      *"$2"*) ok "hook $1 → $out" ;;
      *) fail "hook $1 returned unexpected: $out (expected $2)" ;;
    esac
  else
    fail "hook $1 did not return valid JSON: $out"
  fi
}

probe guard_command '"deny"' '{"toolCall":{"name":"run_command","args":{"CommandLine":"rm -rf /"}}}'
probe guard_command '"force_ask"' '{"toolCall":{"name":"run_command","args":{"CommandLine":"git reset --hard"}}}'
probe guard_command '"allow"' '{"toolCall":{"name":"run_command","args":{"CommandLine":"ls -la"}}}'
probe guard_files '"deny"' '{"toolCall":{"name":"write_file","args":{"Path":"/tmp/x/.git/config"}}}'
probe guard_files '"ask"' '{"toolCall":{"name":"read_file","args":{"Path":"/tmp/x/.env"}}}'
probe session_context 'injectSteps' "{\"cwd\":\"$ROOT\",\"conversationId\":\"doctor\"}"
probe verify_gate '{}' '{"conversationId":"doctor-probe","terminationReason":"NO_TOOL_CALL","fullyIdle":true}'

rm -rf "$PROBE_DATA"

CFG="$HOME/.gemini/config/superpower.json"
if [ -f "$CFG" ]; then ok "config: $CFG → $(tr -d '\n' < "$CFG")"; else ok "config: defaults (no $CFG)"; fi

echo
echo "Recent guard decisions:"
found=0
for STATE in ${PLUGIN_DATA:+"$PLUGIN_DATA/state"} \
    "$HOME/.gemini/antigravity-cli/plugin_data/superpower/state" \
    "$HOME/.gemini/antigravity/plugin_data/superpower/state" \
    "$HOME/.gemini/antigravity-ide/plugin_data/superpower/state" \
    "${TMPDIR:-/tmp}/superpower-antigravity/state"; do
  if [ -f "$STATE/audit.log" ]; then
    found=1
    echo "-- $STATE/audit.log"
    tail -n 15 "$STATE/audit.log"
  fi
done
[ "$found" = 1 ] || echo "  (none recorded yet)"
