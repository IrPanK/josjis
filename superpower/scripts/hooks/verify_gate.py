"""Stop hook: don't let the agent finish with unverified code changes.

If code files were edited after the last test/lint/build/typecheck command,
the agent is sent back once (per batch of edits) with a reminder to verify,
or to state plainly why verification is not possible. It never loops:
it stays quiet during a continuation it caused and reminds only once per
batch of edits.
"""

import os
import sys

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOOK_DIR)
sys.path.insert(0, os.path.join(HOOK_DIR, "..", "..", "skills", "verify", "scripts"))

import activity  # noqa: E402
import hooklib  # noqa: E402

ALLOW = {}


def suggested_checks(cwd):
    try:
        import detect_checks  # noqa: WPS433
        return [c["command"] for c in detect_checks.detect(cwd)][:4] if cwd else []
    except Exception:  # noqa: BLE001
        return []


def handle(payload):
    if not hooklib.load_config()["verifyGate"]:
        return ALLOW
    if payload.get("continuationActive"):
        return ALLOW
    if payload.get("terminationReason") not in (None, "", "NO_TOOL_CALL"):
        return ALLOW  # errors, cancellations and budget stops are not ours to block
    if payload.get("fullyIdle") is False:
        return ALLOW  # background work (maybe the tests) is still running

    conv = payload.get("conversationId")
    if not conv or not isinstance(conv, str):
        return ALLOW
    with activity.locked(conv):
        state = activity.load(conv)
        last_edit = int(state.get("lastEditSeq", 0))
        if last_edit == 0 or last_edit <= int(state.get("lastVerifySeq", 0)):
            return ALLOW
        if int(state.get("remindedForSeq", 0)) == last_edit:
            return ALLOW
        state["remindedForSeq"] = last_edit
        activity.save(conv, state)

    files = state.get("editedFiles", [])
    shown = ", ".join(os.path.basename(f) for f in files[:8])
    if len(files) > 8:
        shown += ", +%d more" % (len(files) - 8)
    checks = suggested_checks(payload.get("cwd") or "")
    hint = (" Detected checks: " + "; ".join(checks) + ".") if checks else ""
    reason = (
        "[superpower verify-gate] You changed code (%s) but no test, lint, typecheck or "
        "build command has run since. Before finishing, run the relevant checks and fix "
        "what fails.%s If verification is genuinely impossible or not applicable here, "
        "say so explicitly in your final message instead of implying the change is "
        "verified." % (shown, hint)
    )
    hooklib.audit("verify_gate", {"conversationId": conv, "files": files[:20]})
    return {"decision": "continue", "reason": reason}


if __name__ == "__main__":
    sys.exit(hooklib.run(handle, ALLOW))
