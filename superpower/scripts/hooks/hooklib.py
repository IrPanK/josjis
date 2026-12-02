"""Shared helpers for Superpower hooks (Python 3.8+, standard library only).

Contract (Antigravity hooks): the payload arrives as JSON on stdin; the hook
must exit 0 and print one JSON object on stdout. A non-zero exit is logged and
ignored (fail open), so every hook wraps its logic in ``run()`` which always
prints a safe default if anything goes wrong.
"""

import json
import os
import sys
import tempfile
import time

CONFIG_PATH = os.path.expanduser("~/.gemini/config/superpower.json")

DEFAULT_CONFIG = {
    "commandGuard": True,
    "fileGuard": True,
    "sessionContext": True,
    "verifyGate": True,
}

# Doc-like files whose edits do not require running tests before finishing.
DOC_EXTENSIONS = (".md", ".mdx", ".markdown", ".txt", ".rst", ".adoc")


def read_payload():
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.write("\n")
    sys.stdout.flush()


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            for key in DEFAULT_CONFIG:
                if isinstance(user.get(key), bool):
                    cfg[key] = user[key]
    except (OSError, ValueError):
        pass
    return cfg


def state_dir():
    base = os.environ.get("PLUGIN_DATA") or os.path.join(
        tempfile.gettempdir(), "superpower-antigravity"
    )
    path = os.path.join(base, "state")
    os.makedirs(path, exist_ok=True)
    return path


def audit(event, detail):
    """Append one line to the audit log; never raises."""
    try:
        line = json.dumps({"ts": int(time.time()), "event": event, **detail})
        with open(os.path.join(state_dir(), "audit.log"), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:  # noqa: BLE001 - auditing must never break a hook
        pass


def tool_args(payload):
    call = payload.get("toolCall") or {}
    args = call.get("args") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {}
    return call.get("name") or "", args if isinstance(args, dict) else {}


def path_arg(args):
    """The target path of a file tool call (current and legacy argument names)."""
    for key in ("Path", "path", "AbsolutePath", "TargetFile", "FilePath", "file_path"):
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def run(handler, default):
    """Run ``handler(payload)`` and print its result, or ``default`` on error."""
    try:
        payload = read_payload()
        result = handler(payload)
        emit(result if isinstance(result, dict) else default)
    except Exception as exc:  # noqa: BLE001 - fail open with a valid response
        sys.stderr.write("superpower hook error: %r\n" % (exc,))
        emit(default)
    return 0
