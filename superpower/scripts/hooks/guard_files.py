"""PreToolUse guard for ``read_file``, ``write_file`` and ``edit_file``.

* Writes inside a ``.git`` directory are denied (use git commands instead).
* Writes to secret files (.env, private keys, credentials) always ask.
* Reads of secret files ask, since their contents would enter the conversation.
* Hand edits of dependency lockfiles ask (regenerate them with the package manager).
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hooklib  # noqa: E402

SECRET_NAME_RE = re.compile(
    r"^(\.env(\.[\w.-]+)?|\.envrc|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|.*\.(pem|p12|pfx|key|keystore|jks)|"
    r"\.netrc|\.npmrc|\.pypirc|\.git-credentials|credentials(\.json)?|"
    r"service[-_]?account.*\.json|secrets?\.(json|ya?ml|toml))$",
    re.I,
)
SECRET_SAFE_RE = re.compile(r"\.(example|sample|template|dist|defaults?|pub)$", re.I)
SECRET_DIRS = ("/.ssh/", "/.aws/", "/.gnupg/", "/.config/gcloud/", "/.kube/", "/.docker/")

LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock",
    "Cargo.lock", "poetry.lock", "Pipfile.lock", "uv.lock", "Gemfile.lock",
    "composer.lock", "go.sum", "Package.resolved", "pubspec.lock", "mix.lock",
    "flake.lock", "gradle.lockfile",
}


def is_secret(path):
    norm = path.replace("\\", "/")
    name = os.path.basename(norm)
    if SECRET_SAFE_RE.search(name):
        return False
    if SECRET_NAME_RE.match(name):
        return True
    return any(d in "/" + norm.lstrip("/") for d in SECRET_DIRS)


def in_git_dir(path):
    parts = path.replace("\\", "/").split("/")
    return ".git" in parts[:-1]


def handle(payload):
    if not hooklib.load_config()["fileGuard"]:
        return {"decision": "allow"}
    tool, args = hooklib.tool_args(payload)
    path = hooklib.path_arg(args)
    if not path:
        return {"decision": "allow"}

    decision, reason = "allow", ""
    writing = tool in ("write_file", "edit_file")
    if writing and in_git_dir(path):
        decision, reason = "deny", "Do not edit files inside .git/ directly; use git commands."
    elif is_secret(path):
        if writing:
            decision, reason = "force_ask", "Modifies a secrets file (%s)." % os.path.basename(path)
        else:
            decision, reason = "ask", (
                "Reads a secrets file (%s); its contents would enter the conversation."
                % os.path.basename(path)
            )
    elif writing and os.path.basename(path) in LOCKFILES:
        decision, reason = "ask", (
            "Hand-edits a lockfile (%s); prefer regenerating it with the package manager."
            % os.path.basename(path)
        )

    if decision == "allow":
        return {"decision": "allow"}
    reason = "Superpower guard: " + reason
    hooklib.audit("file_guard", {
        "decision": decision,
        "tool": tool,
        "path": path,
        "reason": reason,
        "conversationId": payload.get("conversationId", ""),
    })
    return {"decision": decision, "reason": reason}


if __name__ == "__main__":
    sys.exit(hooklib.run(handle, {"decision": "allow"}))
