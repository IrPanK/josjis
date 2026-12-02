"""PostToolUse hook: remember code edits and verification commands.

Feeds verify_gate, which asks the agent to verify before it finishes when
code changed after the last test/lint/build run. Always returns ``{}``.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import activity  # noqa: E402
import hooklib  # noqa: E402

MAX_TRACKED_FILES = 50


def handle(payload):
    if not hooklib.load_config()["verifyGate"]:
        return {}
    conv = payload.get("conversationId")
    if not conv or not isinstance(conv, str):
        return {}  # without an id, state could leak between conversations
    tool, args = hooklib.tool_args(payload)
    if tool not in ("write_file", "edit_file", "run_command"):
        return {}
    error = payload.get("error") or ""
    if not isinstance(error, str):
        error = str(error)

    with activity.locked(conv):
        state = activity.load(conv)
        state["seq"] = int(state.get("seq", 0)) + 1
        if state["seq"] == 1:
            activity.prune_old_state()

        if tool in ("write_file", "edit_file"):
            if error:
                return {}  # failed edits change nothing
            path = hooklib.path_arg(args)
            if not activity.counts_as_code_edit(path, args, payload):
                return {}
            state["lastEditSeq"] = state["seq"]
            files = [f for f in state.get("editedFiles", []) if f != path]
            files.append(path)
            state["editedFiles"] = files[-MAX_TRACKED_FILES:]
        else:
            command = args.get("CommandLine") or ""
            if not (isinstance(command, str) and activity.is_verification(
                    command, state.get("editedFiles", []), error)):
                return {}
            state["lastVerifySeq"] = state["seq"]
            state["editedFiles"] = []

        activity.save(conv, state)
    return {}


if __name__ == "__main__":
    sys.exit(hooklib.run(handle, {}))
