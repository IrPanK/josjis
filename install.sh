#!/bin/sh
# Install (or update) the Superpower plugin into Antigravity.
# Runs the test suite and strict validation first; installs only if both pass.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PLUGIN="$ROOT/superpower"

command -v agy >/dev/null 2>&1 || { echo "agy (Antigravity CLI) not found on PATH" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 not found: the hooks need it" >&2; exit 1; }

echo "==> Running hook tests"
(cd "$ROOT" && python3 -B -m unittest discover -s tests)

echo "==> Validating plugin (strict)"
agy plugin validate --strict "$PLUGIN"

find "$PLUGIN" -name __pycache__ -type d -prune -exec rm -rf {} +

echo "==> Installing"
agy plugin install "$PLUGIN"

echo
echo "Done. Start a new agy conversation to load it, then try /doctor."
