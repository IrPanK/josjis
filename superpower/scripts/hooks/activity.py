"""Per-conversation activity state shared by track_activity and verify_gate."""

import contextlib
import json
import os
import re
import shlex
import tempfile
import time

import hooklib

try:
    import fcntl
except ImportError:  # Windows: no advisory locks; best effort
    fcntl = None

STATE_TTL_SECONDS = 7 * 24 * 3600

# Tools that verify something whenever they run.
VERIFY_TOOLS = {
    "pytest", "py.test", "jest", "vitest", "mocha", "ava", "rspec", "phpunit", "pest", "nose2",
    "tox", "nox", "ctest", "tsc", "vue-tsc", "mypy", "pyright", "flake8", "pylint",
    "eslint", "biome", "oxlint", "stylelint", "golangci-lint", "staticcheck", "shellcheck",
    "playwright", "cypress", "xcodebuild", "mvn", "gradle", "gradlew", "mvnw",
    "bazel", "bazelisk", "buck2", "pants", "ninja", "rake", "phpstan", "ktlint", "detekt",
    "swiftlint", "rubocop", "svelte-check", "behave", "cucumber",
}
# Tools that verify only with certain subcommands.
VERIFY_SUBCOMMANDS = {
    "go": {"test", "vet", "build", "run"},
    "cargo": {"test", "check", "clippy", "build", "nextest", "run", "bench"},
    "swift": {"test", "build", "run"},
    "deno": {"test", "check", "lint", "run"},
    "mix": {"test", "compile"},
    "dotnet": {"test", "build", "run"},
    "zig": {"build", "test"},
    "flutter": {"test", "analyze", "build"},
    "dart": {"test", "analyze"},
    "sbt": {"test", "compile"},
    "stack": {"test", "build"},
    "cabal": {"test", "build"},
    "cmake": {"--build"},
    "nx": {"test", "lint", "build", "run-many", "affected"},
    "turbo": {"test", "lint", "build", "run"},
    "ruff": {"check"},
    "rails": {"test", "spec"},
    "hatch": {"test"},
}
SCRIPT_RUNNERS = {"npm", "pnpm", "yarn", "bun"}
# Script names count when one of their parts (split on : - _ .) is a check word.
CHECK_WORDS = {
    "test", "tests", "lint", "build", "check", "typecheck", "types", "tsc", "verify",
    "ci", "e2e", "spec", "compile", "unit", "integration", "validate",
}
# Runner flags that take a value before the script name (monorepos).
RUNNER_VALUE_FLAGS = {"--filter", "-F", "-w", "--workspace", "--prefix", "-C", "--dir", "--cwd", "--project"}
MAKE_VALUE_FLAGS = {"-C", "-f", "--file", "--directory", "-I", "-j", "-l", "-o", "-W"}
PY_MODULES = {"pytest", "unittest", "py_compile", "compileall", "doctest", "mypy", "ruff", "pyright", "pylint", "flake8"}
# Prefixes that run another tool: npx vitest, uv run pytest, poetry run mypy ...
LAUNCHERS = {"npx", "bunx", "pnpx"}
RUN_LAUNCHERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye", "pnpm", "yarn", "bundle", "conda"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
# Interpreters that "run" an edited file passed as their script operand.
RUNNERS = {
    "python", "python3", "node", "deno", "bun", "ruby", "perl", "php", "sh", "bash", "zsh",
    "ts-node", "tsx", "Rscript", "julia", "lua", "java", "kotlin", "swift", "go", "elixir", "dart",
}
INFO_FLAGS = {"--version", "-V", "--help", "-h", "--init", "--showConfig", "--print-config"}
SCRIPT_FILE_RE = re.compile(r"(^|[_.-])(test|tests|check|lint|verify|ci|spec)([_.-]|$)", re.I)

NON_RUNNING_ERRORS = re.compile(r"exit status 12[67]\b|command not found", re.I)
SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||;|\||\n|\(|\)")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=\S*$")
PREFIX_WORDS = {"sudo", "time", "env", "command", "nohup", "exec", "then", "do", "!", "{", "caffeinate"}


def _path(conversation_id, suffix="json"):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", conversation_id)
    return os.path.join(hooklib.state_dir(), "conv-%s.%s" % (safe, suffix))


@contextlib.contextmanager
def locked(conversation_id):
    """Serialize load-modify-save for one conversation across hook processes."""
    fh = open(_path(conversation_id, "lock"), "a+")
    try:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def load(conversation_id):
    try:
        with open(_path(conversation_id), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"seq": 0, "lastEditSeq": 0, "lastVerifySeq": 0, "remindedForSeq": 0, "editedFiles": []}


def save(conversation_id, state):
    fd, tmp = tempfile.mkstemp(prefix=".conv-", suffix=".tmp", dir=hooklib.state_dir())
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        os.replace(tmp, _path(conversation_id))
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def prune_old_state():
    cutoff = time.time() - STATE_TTL_SECONDS
    try:
        for name in os.listdir(hooklib.state_dir()):
            if name.startswith(("conv-", ".conv-")):
                full = os.path.join(hooklib.state_dir(), name)
                if os.path.getmtime(full) < cutoff:
                    os.remove(full)
    except OSError:
        pass


def counts_as_code_edit(path, args, payload):
    if not isinstance(path, str) or not path:
        return False
    if args.get("ArtifactMetadata"):
        return False  # plans, walkthroughs and other Antigravity artifacts
    norm = path.replace("\\", "/")
    if norm.lower().endswith(hooklib.DOC_EXTENSIONS):
        return False
    artifact_dir = payload.get("artifactDirectoryPath") or ""
    if artifact_dir and norm.startswith(artifact_dir.replace("\\", "/")):
        return False
    if "/.gemini/" in norm:
        return False
    workspaces = [w.replace("\\", "/").rstrip("/") for w in payload.get("workspacePaths") or [] if w]
    if os.path.isabs(norm) and workspaces:
        return any(norm == w or norm.startswith(w + "/") for w in workspaces)
    return True


def _words(segment):
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    i = 0
    while i < len(words):
        w = words[i]
        if ENV_ASSIGN_RE.match(w) or w in PREFIX_WORDS:
            i += 1
        elif w in ("timeout", "gtimeout"):
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 1
            i += 1  # duration
        elif w == "nice":
            i += 1
            if i < len(words) and words[i] == "-n":
                i += 2
        else:
            break
    return words[i:]


def _script_words(rest):
    """Non-flag words of a script runner, skipping flags that take a value."""
    out = []
    skip = False
    for w in rest:
        if skip:
            skip = False
            continue
        if w in RUNNER_VALUE_FLAGS:
            skip = True
            continue
        if not w.startswith("-"):
            out.append(w)
    return out


def _is_check_name(name):
    return any(part.lower() in CHECK_WORDS for part in re.split(r"[:._-]", name))


def _verifies(words):
    if not words:
        return False
    tool = os.path.basename(words[0])
    rest = words[1:]
    if any(w in INFO_FLAGS for w in rest):
        return False  # pytest --version, eslint --init ...
    nonflag = [w for w in rest if not w.startswith("-")]
    if tool in SHELLS:
        ci = next((k for k, w in enumerate(rest) if re.match(r"^-[A-Za-z]*c[A-Za-z]*$", w)), None)
        if ci is not None and ci + 1 < len(rest):
            return is_verification(rest[ci + 1], [])
        return bool(nonflag) and bool(SCRIPT_FILE_RE.search(os.path.basename(nonflag[0])))
    if tool in LAUNCHERS:
        i = 0
        while i < len(rest) and rest[i].startswith("-"):
            i += 1
        return _verifies(rest[i:])
    if tool in RUN_LAUNCHERS and nonflag[:1] in (["run"], ["exec"]):
        after = rest[rest.index(nonflag[0]) + 1:]
        if tool in ("pnpm", "yarn", "hatch") and nonflag[0] == "run" and after:
            return _is_check_name(after[0]) or _verifies(after)
        return _verifies(after)
    if tool in ("python", "python3") and "-m" in rest:
        i = rest.index("-m")
        return rest[i + 1:i + 2] != [] and rest[i + 1] in PY_MODULES
    if tool in ("python", "python3") and nonflag[:1] and os.path.basename(nonflag[0]) == "manage.py":
        return nonflag[1:2] == ["test"]
    if tool == "php" and nonflag[:1] and os.path.basename(nonflag[0]) == "artisan":
        return nonflag[1:2] == ["test"]
    if tool == "artisan":
        return nonflag[:1] == ["test"]
    if tool in VERIFY_TOOLS:
        return True
    if tool in VERIFY_SUBCOMMANDS:
        return bool(set(rest[:2]) & VERIFY_SUBCOMMANDS[tool])
    if tool in SCRIPT_RUNNERS:
        words = _script_words(rest)
        if words[:1] == ["workspace"] and tool == "yarn":
            words = words[2:]
        if not words:
            return False
        if words[0] in ("test", "t"):
            return True
        if words[0] in ("run", "run-script") and len(words) > 1:
            return _is_check_name(words[1])
        if tool in ("yarn", "pnpm", "bun") and words[0] not in ("install", "add", "remove", "i", "up", "upgrade", "dlx", "create", "init", "x", "exec"):
            return _is_check_name(words[0])
        return False
    if tool in ("make", "gmake", "just", "task"):
        targets, skip = [], False
        for w in rest:
            if skip:
                skip = False
                continue
            if w in MAKE_VALUE_FLAGS:
                skip = True
                continue
            if not w.startswith("-") and "=" not in w:
                targets.append(w)
        return not targets or any(_is_check_name(t) for t in targets)
    if tool == "node" and "--test" in rest:
        return True
    # ./scripts/run_tests.sh, bin/check
    if "/" in words[0] and SCRIPT_FILE_RE.search(tool):
        return True
    return False


def _script_operand(rest):
    for w in rest:
        if w in ("-c", "-m", "-e", "--eval"):
            return None
        if not w.startswith("-"):
            return os.path.basename(w)
    return None


def is_verification(command, edited_files, error=""):
    if error and NON_RUNNING_ERRORS.search(error):
        return False  # the tool never ran (missing binary or file)
    edited = set(os.path.basename(f) for f in edited_files if f)
    for segment in SEGMENT_SPLIT_RE.split(command):
        words = _words(segment.strip())
        if not words:
            continue
        if _verifies(words):
            return True
        # Running an edited file directly (python3 tool.py, node app.js, ./run.sh) also verifies it.
        tool = os.path.basename(words[0])
        if tool in edited and words[0] != tool or words[0].startswith("./") and tool in edited:
            return True
        if tool in RUNNERS and _script_operand(words[1:]) in edited:
            return True
    return False
