"""PreToolUse guard for ``run_command``.

Classifies a shell command line and returns the most severe decision found:

* ``deny``      - catastrophic or certain to hang (wiping /, mkfs, interactive git)
* ``force_ask`` - irreversible or outward-facing (reset --hard, rm -r, force push,
                  publish). Antigravity prompts for these in every permission mode.
* ``ask``       - risky but recoverable (push to main, amend, --no-verify, kill).
                  Prompts in Default/Request-review mode; in Auto/Turbo/headless
                  Antigravity's own mode policy decides.
* ``allow``     - defer to Antigravity's normal permission policy

Parsing is quote-aware: operators inside quotes (for example a commit message
that mentions ``rm -rf /``) are not treated as commands, while command
substitutions (``$(...)``, backticks), subshells, brace groups and shell
keywords (if/then/do/!) are looked into.
"""

import os
import posixpath
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hooklib  # noqa: E402

RANK = {"allow": 0, "ask": 1, "force_ask": 2, "deny": 3}
MAX_DEPTH = 4

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
INTERPRETERS = SHELLS | {"python", "python3", "perl", "ruby", "node", "php", "source", "."}
RESERVED_WORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{", "(", "time"}
DB_CLIENTS = {
    "psql", "pgcli", "mysql", "mariadb", "mycli", "sqlite3", "sqlite", "litecli",
    "sqlcmd", "duckdb", "clickhouse", "clickhouse-client", "cockroach", "usql",
    "snowsql", "bq", "turso", "trino", "presto", "cqlsh",
}

HOME = posixpath.normpath(os.path.expanduser("~"))

# Normalized absolute paths whose recursive deletion is never acceptable.
CRITICAL_ABS = {
    "/", HOME, posixpath.dirname(HOME), "/Users", "/home", "/root", "/System",
    "/Library", "/Applications", "/usr", "/etc", "/var", "/bin", "/sbin", "/opt",
    "/private", "/boot", "/lib", "/lib64", "/dev", "/Volumes",
}

# Build and cache directories that are routinely deleted and regenerated.
DISPOSABLE_DIRS = {
    "node_modules", "dist", "build", "out", "target", ".next", ".nuxt",
    ".turbo", ".cache", ".parcel-cache", "coverage", ".nyc_output",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox",
    ".gradle", "DerivedData", ".svelte-kit", ".angular", "tmp", ".tmp",
    ".venv", "venv", ".eggs", "htmlcov", ".expo", ".dart_tool",
}

SECRET_FILE_RE = re.compile(
    r"(^|/)(\.env(\.[\w.-]+)?|\.envrc|id_(rsa|dsa|ecdsa|ed25519)|[^/]*\.pem|[^/]*\.p12|"
    r"[^/]*\.key|\.netrc|\.npmrc|\.pypirc|credentials(\.json)?|\.git-credentials|"
    r"service[-_]?account[^/]*\.json|secrets?\.(json|ya?ml|toml))$",
    re.I,
)
SECRET_SAFE_RE = re.compile(r"\.(example|sample|template|dist|defaults?|pub)$", re.I)

SHELL_RC_RE = re.compile(
    r">>?\s*(~|\$HOME|\$\{HOME\}|" + re.escape(HOME) + r")/"
    r"\.(zshrc|bashrc|bash_profile|profile|zprofile|zshenv)\b"
)
FORK_BOMB_RE = re.compile(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:")
RAW_DEVICE_WRITE_RE = re.compile(r">\s*/dev/(r?disk\d|sd[a-z]|nvme\d|hd[a-z]|mmcblk\d)")
SQL_DROP_RE = re.compile(r"\b(drop\s+(table|database|schema)|truncate\s+table)\b", re.I)
SQL_DELETE_ALL_RE = re.compile(r"\bdelete\s+from\s+[\w.\"`]+\s*(;|\"|'|$)", re.I)
HEREDOC_RE = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
PROC_SUBST_FETCH_RE = re.compile(r"<\(\s*(curl|wget)\b|\$\(\s*(curl|wget)\b")
PROC_SUBST_RUNNER_RE = re.compile(r"\b((ba|z|da|k)?sh|source|eval|python3?|node|ruby|perl|php)\b")
QUOTED_HEREDOC_RE = re.compile(r"<<(-?)\s*(['\"])([A-Za-z_][A-Za-z0-9_]*)\2")
EDITOR_ASSIGN_RE = re.compile(
    r"(?:\b(?:GIT_EDITOR|GIT_SEQUENCE_EDITOR|EDITOR|VISUAL)=|core\.editor=|sequence\.editor=)"
    r"(\"[^\"]*\"|'[^']*'|\S*)"
)
INTERACTIVE_EDITORS = {
    "vi", "vim", "nvim", "gvim", "mvim", "nano", "pico", "emacs", "emacsclient", "code",
    "code-insiders", "cursor", "subl", "mate", "micro", "hx", "helix", "kak", "joe", "ne",
    "zed", "idea", "atom", "gedit", "kate", "open", "xdg-open",
}
MAX_COMMAND_CHARS = 200000


class Verdict:
    def __init__(self):
        self.decision = "allow"
        self.reasons = []

    def flag(self, decision, reason):
        if reason not in self.reasons:
            self.reasons.append(reason)
        if RANK[decision] > RANK[self.decision]:
            self.decision = decision


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

def extract_substitutions(command):
    """Return the bodies of $(...), <(...), >(...) and `...` (also inside double quotes)."""
    bodies = []
    i, n = 0, len(command)
    in_double = False
    while i < n:
        ch = command[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "'" and not in_double:
            end = command.find("'", i + 1)
            i = n if end == -1 else end + 1
            continue
        if ch == '"':
            in_double = not in_double
            i += 1
            continue
        if ch in "$<>" and command.startswith("(", i + 1) and not command.startswith("((", i + 1):
            depth, j, quote = 1, i + 2, None
            while j < n and depth:
                c = command[j]
                if quote:
                    if c == "\\" and quote == '"':
                        j += 1
                    elif c == quote:
                        quote = None
                elif c in ("'", '"'):
                    quote = c
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                j += 1
            bodies.append(command[i + 2:j - 1] if depth == 0 else command[i + 2:])
            i = j
            continue
        if ch == "`":
            end = i + 1
            while end < n and command[end] != "`":
                end += 2 if command[end] == "\\" else 1
            bodies.append(command[i + 1:end].replace("\\`", "`"))
            i = end + 1
            continue
        i += 1
    return bodies


def split_segments(command):
    """Split into simple commands outside quotes.

    Separators: ; && || | & newline, and unquoted ( ) plus standalone { }.
    Heredoc bodies are removed (they are data) and returned separately.
    Returns (segments, heredoc_bodies) where segments is a list of
    (segment_text, operator_that_followed).
    """
    segments = []
    bodies = []
    buf = []
    quote = None
    heredocs = []  # pending (delimiter, strip_tabs) awaiting their bodies
    i = 0
    n = len(command)

    def flush(op):
        segments.append(("".join(buf), op))
        del buf[:]

    while i < n:
        ch = command[i]
        if ch == "\n" and not quote and heredocs:
            flush(";")
            i += 1
            for delim, strip_tabs in heredocs:
                body = []
                while i < n:
                    end = command.find("\n", i)
                    line = command[i:] if end == -1 else command[i:end]
                    i = n if end == -1 else end + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delim:
                        break
                    body.append(line)
                bodies.append("\n".join(body))
            heredocs = []
            continue
        if not quote and command.startswith("<<", i) and not command.startswith("<<<", i):
            m = HEREDOC_RE.match(command, i)
            if m:
                heredocs.append((m.group(3), bool(m.group(1))))
                buf.append(m.group(0))
                i = m.end()
                continue
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            if command[i + 1] == "\n":  # line continuation
                buf.append(" ")
            else:
                buf.append(ch)
                buf.append(command[i + 1])
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        two = command[i:i + 2]
        if two in ("&&", "||"):
            flush(two)
            i += 2
            continue
        if ch in (";", "\n"):
            flush(";")
            i += 1
            continue
        if ch == "|":
            flush("|")
            i += 2 if two == "|&" else 1
            continue
        if ch in "()":
            flush(";")
            i += 1
            continue
        if ch in "{}":
            prev = command[i - 1] if i > 0 else " "
            nxt = command[i + 1] if i + 1 < n else " "
            if prev in " \t\n;&|(" and nxt in " \t\n;&|)":
                flush(";")
                i += 1
                continue
        if ch == "&":
            prev = command[i - 1] if i > 0 else ""
            nxt = command[i + 1] if i + 1 < n else ""
            if prev in (">", "<") or nxt == ">":
                buf.append(ch)  # redirection such as 2>&1 or &>
                i += 1
                continue
            flush("&")
            i += 1
            continue
        buf.append(ch)
        i += 1
    flush("")
    return [(s.strip(), op) for s, op in segments if s.strip()], bodies


def tokenize(segment):
    try:
        return shlex.split(segment, comments=False, posix=True)
    except ValueError:
        return segment.split()


def strip_wrappers(tokens, verdict):
    """Remove env assignments, shell keywords and wrappers such as sudo, env, nohup."""
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        base = os.path.basename(tok.lstrip("\\"))
        if tok in RESERVED_WORDS:
            i += 1
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            i += 1
            continue
        if base in ("sudo", "doas"):
            verdict.flag("force_ask", "Runs with elevated privileges (%s)." % base)
            i += 1
            while i < n and tokens[i].startswith("-"):
                if tokens[i] in ("-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t"):
                    i += 1
                i += 1
            continue
        if base == "env":
            i += 1
            while i < n and (tokens[i].startswith("-") or "=" in tokens[i]):
                if tokens[i] in ("-u", "-C", "-S"):
                    i += 1
                i += 1
            continue
        if base in ("command", "builtin", "exec", "nohup", "time", "caffeinate"):
            i += 1
            while i < n and tokens[i].startswith("-"):
                i += 1
            continue
        if base == "nice":
            i += 1
            if i < n and tokens[i] == "-n":
                i += 2
            elif i < n and re.match(r"^-\d+$", tokens[i]):
                i += 1
            continue
        if base in ("timeout", "gtimeout"):
            i += 1
            while i < n and tokens[i].startswith("-"):
                if tokens[i] in ("-s", "-k", "--signal", "--kill-after"):
                    i += 1
                i += 1
            if i < n:
                i += 1  # the duration
            continue
        if base == "xargs":
            i += 1
            while i < n and tokens[i].startswith("-"):
                if tokens[i] in ("-I", "-n", "-P", "-L", "-d", "-s", "-E", "-J", "-R"):
                    i += 1
                i += 1
            continue
        break
    rest = tokens[i:]
    if rest:
        rest = [os.path.basename(rest[0].lstrip("\\"))] + rest[1:]
    return rest


def short_flags(tokens):
    """Collect characters from single-dash flags, e.g. ['-rf', '-v'] -> 'rfv'."""
    chars = ""
    for tok in tokens:
        if tok == "--":
            break
        if tok.startswith("-") and not tok.startswith("--") and len(tok) > 1:
            chars += tok[1:]
    return chars


def long_flags(tokens):
    return set(t.split("=", 1)[0] for t in tokens if t.startswith("--") and t != "--")


def positional(tokens):
    out = []
    after_dd = False
    for tok in tokens:
        if after_dd:
            out.append(tok)
        elif tok == "--":
            after_dd = True
        elif not tok.startswith("-") or tok == "-":
            out.append(tok)
    return out


def expand_home(p):
    p = re.sub(r"^\$\{HOME(:[-?=+][^}]*)?\}", lambda m: HOME, p)
    p = re.sub(r"^\$HOME(?=/|$)", lambda m: HOME, p)
    if p == "~" or p.startswith("~/"):
        p = HOME + p[1:]
    return p


def normalize_target(t):
    """Return (normalized_path, had_trailing_glob)."""
    t = expand_home(t.strip())
    glob = False
    while True:
        for suffix in ("/*", "/.*", "/{*,.*}"):
            if t.endswith(suffix) and len(t) > len(suffix) - 1:
                t = t[: -len(suffix)] or "/"
                glob = True
                break
        else:
            break
    if t.startswith("/"):
        t = posixpath.normpath("/" + t.lstrip("/"))
    elif t:
        t = posixpath.normpath(t)
    return t, glob


def is_critical(norm):
    if norm in CRITICAL_ABS:
        return True
    parts = [p for p in norm.split("/") if p]
    return bool(parts) and all(p == ".." for p in parts)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

def check_rm(args, verdict):
    flags = short_flags(args)
    longs = long_flags(args)
    recursive = "r" in flags or "R" in flags or "--recursive" in longs
    raw_targets = positional(args)
    if "--no-preserve-root" in longs:
        verdict.flag("deny", "rm --no-preserve-root is never allowed.")
        return
    targets = [normalize_target(t) for t in raw_targets]
    for raw, (norm, glob) in zip(raw_targets, targets):
        if is_critical(norm) and (recursive or glob):
            verdict.flag("deny", "Refusing to delete a system or home directory (%s)." % raw)
            return
    if not recursive:
        return
    if any(norm in (".", "*", ".*") for norm, _ in targets):
        verdict.flag("force_ask", "Recursive delete of the whole current directory.")
        return

    def disposable(norm):
        parts = [p for p in norm.split("/") if p and p != "."]
        if not parts or ".." in parts:
            return False
        if norm.startswith("/"):
            # /Users/me/proj/node_modules yes; /tmp or /build at the filesystem top, no.
            return len(parts) >= 3 and parts[-1] in DISPOSABLE_DIRS
        return parts[0] in DISPOSABLE_DIRS or parts[-1] in DISPOSABLE_DIRS

    if targets and all(disposable(norm) for norm, _ in targets):
        return  # regenerable build/cache output
    verdict.flag("force_ask", "Recursive delete (rm -r) of: %s." % (", ".join(raw_targets) or "?"))


def noninteractive_editor(raw):
    """True when the command sets a git editor that won't wait for a human."""
    for m in EDITOR_ASSIGN_RE.finditer(raw):
        value = m.group(1).strip("'\"").split()
        if value and os.path.basename(value[0]) not in INTERACTIVE_EDITORS:
            return True
    return False


def strip_quoted_heredoc_bodies(command):
    """Remove bodies of heredocs with a quoted delimiter (<<'EOF').

    Bash never expands those bodies, so backticks and $( ) inside them are
    text, not commands. Delimiter lines are kept. Returns (command, bodies).
    """
    if "<<" not in command:
        return command, []
    lines = command.split("\n")
    out, bodies = [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in QUOTED_HEREDOC_RE.finditer(line):
            delim, strip_tabs = m.group(3), bool(m.group(1))
            body = []
            while i < len(lines):
                cur = lines[i]
                if (cur.lstrip("\t") if strip_tabs else cur) == delim:
                    out.append(cur)
                    i += 1
                    break
                body.append(cur)
                i += 1
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def git_subcommand(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
            i += 1
        i += 1
    if i >= len(args):
        return "", []
    return args[i], args[i + 1:]


def check_git(args, verdict, raw=""):
    sub, rest = git_subcommand(args)
    flags = short_flags(rest)
    longs = long_flags(rest)
    pos = positional(rest)
    editor_set = noninteractive_editor(raw)
    patch = "-p" in rest or "--patch" in longs or "--interactive" in longs

    def has_message(extra=""):
        return any(c in flags for c in "mF" + extra) or bool(longs & {
            "--message", "--file", "--reuse-message", "--fixup", "--squash",
            "--no-edit", "--allow-empty-message",
        })

    if sub == "push":
        if "--mirror" in longs:
            verdict.flag("force_ask", "git push --mirror overwrites every remote ref.")
        if "--force" in longs or "f" in flags or any(p.startswith("+") for p in pos):
            verdict.flag("force_ask", "Force push rewrites remote history.")
        elif "--force-with-lease" in longs or "--force-if-includes" in longs:
            verdict.flag("ask", "Force push (with lease) rewrites remote history.")
        if "--delete" in longs or "d" in flags or any(p.startswith(":") for p in pos[1:]):
            verdict.flag("ask", "Deletes a remote branch or tag.")
        if "--no-verify" in longs:
            verdict.flag("ask", "--no-verify skips pre-push hooks.")
        for p in pos[1:]:
            dest = p.split(":")[-1].lstrip("+")
            if dest in ("main", "master", "refs/heads/main", "refs/heads/master"):
                verdict.flag("ask", "Pushes directly to %s." % dest.split("/")[-1])
                break
    elif sub == "reset":
        if patch:
            verdict.flag("deny", "git reset -p is interactive and would hang.")
        if "--hard" in longs:
            verdict.flag("force_ask", "git reset --hard discards uncommitted work irreversibly.")
    elif sub == "clean":
        if "i" in flags or "--interactive" in longs:
            verdict.flag("deny", "git clean -i is interactive and would hang.")
        elif ("f" in flags or "--force" in longs) and not ("n" in flags or "--dry-run" in longs):
            verdict.flag("force_ask", "git clean deletes untracked files irreversibly.")
    elif sub in ("checkout", "restore", "switch"):
        if patch and sub != "switch":
            verdict.flag("deny", "git %s -p is interactive and would hang." % sub)
            return
        if sub == "switch":
            if "f" in flags or "--force" in longs or "--discard-changes" in longs:
                verdict.flag("force_ask", "git switch --discard-changes/-f throws away local changes.")
            return
        if sub == "restore" and ("--staged" in longs or "S" in flags) and not (
            "--worktree" in longs or "W" in flags
        ):
            return
        if sub == "checkout" and ("--force" in longs or "f" in flags):
            verdict.flag("force_ask", "git checkout --force discards local changes.")
            return
        paths = pos if sub == "restore" else (rest[rest.index("--") + 1:] if "--" in rest else [])
        if sub == "checkout" and not paths and pos == ["."]:
            paths = ["."]
        if any(p in (".", "./", ":/", "*") for p in paths):
            verdict.flag("force_ask", "Discards all uncommitted changes in the working tree.")
        elif paths:
            verdict.flag("force_ask", "Discards uncommitted changes to: %s." % ", ".join(paths))
    elif sub == "branch":
        if "D" in flags or ("d" in flags and "f" in flags) or (
            ("--delete" in longs or "d" in flags) and "--force" in longs
        ):
            verdict.flag("force_ask", "Force-deletes a branch (unmerged commits may be lost).")
    elif sub == "stash":
        if patch:
            verdict.flag("deny", "git stash -p is interactive and would hang.")
        if pos and pos[0] in ("drop", "clear"):
            verdict.flag("force_ask", "Permanently drops stashed changes.")
    elif sub == "add":
        if any(a in ("-i", "--interactive", "-p", "--patch", "-e", "--edit") for a in rest):
            verdict.flag("deny", "Interactive git add would hang; stage explicit paths instead.")
    elif sub == "rebase":
        if ("i" in flags or "--interactive" in longs) and not editor_set:
            verdict.flag("deny", "Interactive rebase opens an editor and would hang.")
        if "--edit-todo" in longs and not editor_set:
            verdict.flag("deny", "git rebase --edit-todo opens an editor and would hang.")
    elif sub == "commit":
        if patch:
            verdict.flag("deny", "git commit -p is interactive and would hang.")
        if "--amend" in longs:
            verdict.flag("ask", "Amending rewrites the previous commit; prefer a new commit.")
        if "n" in flags or "--no-verify" in longs:
            verdict.flag("ask", "--no-verify skips pre-commit hooks.")
        if not editor_set and (not has_message("C") or "e" in flags or "--edit" in longs):
            verdict.flag("deny", "git commit would open an editor and hang; pass -m (without -e).")
    elif sub == "merge":
        if ("e" in flags or "--edit" in longs) and not editor_set:
            verdict.flag("deny", "git merge --edit opens an editor and would hang.")
    elif sub == "tag":
        annotated = "a" in flags or "s" in flags or "--annotate" in longs or "--sign" in longs
        if annotated and not has_message() and not editor_set:
            verdict.flag("deny", "git tag -a without -m would open an editor and hang.")
    elif sub == "cherry-pick" or sub == "revert":
        if ("e" in flags or "--edit" in longs) and not editor_set:
            verdict.flag("deny", "git %s --edit opens an editor and would hang." % sub)
    elif sub == "notes":
        if pos[:1] in (["add"], ["edit"], ["append"]) and not has_message() and not editor_set:
            verdict.flag("deny", "git notes without -m would open an editor and hang.")
    elif sub == "config":
        reading = longs & {"--get", "--get-all", "--get-regexp", "--list", "--show-origin"} or "l" in flags
        if ("--global" in longs or "--system" in longs) and not reading:
            verdict.flag("ask", "Changes global git configuration.")
    elif sub in ("filter-branch", "filter-repo"):
        verdict.flag("force_ask", "Rewrites the entire repository history.")
    elif sub == "reflog" and pos[:1] == ["expire"]:
        verdict.flag("force_ask", "Expiring the reflog removes recovery points.")
    elif sub == "update-ref" and "d" in flags:
        verdict.flag("force_ask", "Deletes a git ref directly.")


def check_gh(args, verdict):
    pos = positional(args)
    pair = tuple(pos[:2])
    if pair == ("pr", "merge"):
        verdict.flag("force_ask", "Merges a pull request (outward-facing).")
    elif pair == ("repo", "delete"):
        verdict.flag("force_ask", "Deletes a GitHub repository.")
    elif pair in (("release", "create"), ("release", "delete"), ("repo", "archive")):
        verdict.flag("force_ask", "Changes a published GitHub release or repository.")
    elif pos[:1] == ["api"]:
        joined = " ".join(args)
        if re.search(r"(-X|--method)\s*=?\s*DELETE", joined):
            verdict.flag("ask", "Sends a DELETE request to the GitHub API.")


def check_publish(cmd, args, verdict):
    # Membership tests tolerate global flags with values before the subcommand
    # (npm --registry x publish, pnpm --filter web publish, yarn npm publish).
    head = positional(args)[:4]
    if cmd in ("npm", "pnpm", "yarn", "bun") and ({"publish", "unpublish", "deprecate"} & set(head)):
        verdict.flag("force_ask", "Publishes a package to a public registry.")
    elif cmd == "cargo" and ({"publish", "yank"} & set(head)):
        verdict.flag("force_ask", "Publishes a crate to crates.io.")
    elif cmd == "twine" and "upload" in head:
        verdict.flag("force_ask", "Uploads a package to PyPI.")
    elif cmd in ("python", "python3") and "-m" in args:
        i = args.index("-m")
        if args[i + 1:i + 2] == ["twine"] and "upload" in args[i + 2:]:
            verdict.flag("force_ask", "Uploads a package to PyPI.")
    elif cmd in ("poetry", "uv", "hatch", "flit") and "publish" in head:
        verdict.flag("force_ask", "Publishes a Python package.")
    elif cmd == "gem" and ({"push", "yank"} & set(head)):
        verdict.flag("force_ask", "Publishes a Ruby gem.")
    elif cmd == "docker":
        pos = positional(args)
        if "push" in head:
            verdict.flag("ask", "Pushes an image to a container registry.")
        elif ("system" in head and "prune" in pos) or ("volume" in head and ({"rm", "prune"} & set(pos))):
            verdict.flag("ask", "Deletes Docker data.")


def check_infra(cmd, args, verdict):
    pos = positional(args)
    head = set(pos[:4])
    if cmd in ("terraform", "tofu", "terragrunt") and head & {"apply", "destroy"}:
        verdict.flag("force_ask", "Changes real infrastructure (%s apply/destroy)." % cmd)
    elif cmd == "pulumi" and head & {"up", "destroy", "update"}:
        verdict.flag("force_ask", "Changes real infrastructure (pulumi up/destroy).")
    elif cmd == "kubectl" and head & {"delete", "drain", "replace", "scale", "rollout", "cordon"}:
        verdict.flag("ask", "Changes a Kubernetes cluster.")
    elif cmd == "helm" and head & {"uninstall", "delete", "rollback"}:
        verdict.flag("ask", "Changes a Helm release.")
    elif cmd == "aws" and "s3" in pos:
        sub = pos[pos.index("s3") + 1:pos.index("s3") + 2]
        if sub == ["rb"] or (sub == ["rm"] and "--recursive" in args):
            verdict.flag("force_ask", "Deletes S3 data.")
    elif cmd in ("gcloud", "az") and "delete" in pos:
        verdict.flag("force_ask", "Deletes cloud resources.")


def check_disk_and_perms(cmd, args, verdict):
    lowered = [a.lower() for a in args]
    if cmd.startswith("mkfs") or cmd.startswith("newfs") or cmd in ("fdisk", "sfdisk", "parted", "wipefs", "gpt"):
        verdict.flag("deny", "Disk formatting/partitioning is never allowed.")
    elif cmd == "dd" and any(re.match(r"of=/dev/", a) for a in args):
        verdict.flag("deny", "Writing raw data to a device is never allowed.")
    elif cmd == "diskutil" and any(
        a.startswith(("erase", "partition", "zero", "secureerase", "reformat", "deletecontainer", "deletevolume", "randomdisk"))
        for a in lowered
    ):
        verdict.flag("deny", "Erasing or partitioning disks is never allowed.")
    elif cmd in ("chmod", "chown", "chgrp"):
        recursive = "R" in short_flags(args) or "--recursive" in args
        targets = [normalize_target(t)[0] for t in positional(args)[1:]]
        if recursive and any(is_critical(t) for t in targets):
            verdict.flag("deny", "Recursive permission change on a system or home directory.")
        elif recursive and cmd == "chmod" and any(m in ("777", "a+rwx", "ugo+rwx") for m in positional(args)[:1]):
            verdict.flag("ask", "Makes files world-writable recursively.")
    elif cmd in ("shred", "srm"):
        verdict.flag("force_ask", "Securely destroys files (unrecoverable).")
    elif cmd in ("kill", "killall", "pkill"):
        if cmd == "kill" and "-1" in args and ("-9" in args or "-KILL" in args):
            verdict.flag("force_ask", "Kills every process you own.")
        else:
            verdict.flag("ask", "Terminates processes (%s)." % cmd)
    elif cmd in ("shutdown", "reboot", "halt", "poweroff"):
        verdict.flag("deny", "Shutting down or rebooting the machine is never allowed.")
    elif cmd == "find":
        if "-delete" in args or ("-exec" in args and any(os.path.basename(a) == "rm" for a in args)):
            end = next((i for i, a in enumerate(args) if a.startswith("-")), len(args))
            roots = [normalize_target(a)[0] for a in args[:end]]
            if any(is_critical(r) for r in roots):
                verdict.flag("deny", "find -delete over a system or home directory.")
            else:
                verdict.flag("force_ask", "find deletes matching files.")


def check_secret_reads(cmd, args, verdict):
    readers = ("cat", "less", "more", "head", "tail", "bat", "strings", "xxd", "base64", "open", "od", "hexdump")
    copiers = ("cp", "scp", "rsync")
    if cmd not in readers and cmd not in copiers:
        return
    files = positional(args)
    if cmd in copiers:
        files = files[:-1]  # the last operand is the destination
    for a in files:
        if SECRET_FILE_RE.search(a) and not SECRET_SAFE_RE.search(a):
            verdict.flag("ask", "Reads a secrets file (%s); its contents would enter the conversation." % a)
            return


def check_sql(text, verdict):
    if SQL_DROP_RE.search(text):
        verdict.flag("force_ask", "Destructive SQL (DROP/TRUNCATE).")
    elif SQL_DELETE_ALL_RE.search(text):
        verdict.flag("force_ask", "SQL DELETE without a WHERE clause.")


def download_outputs(cmd, args):
    """File names a curl/wget call saves to (best effort)."""
    names = set()
    for i, a in enumerate(args):
        nxt = args[i + 1] if i + 1 < len(args) else ""
        if a in (">", ">>", "1>") and nxt:
            names.add(os.path.basename(nxt))
        elif a.startswith(">") and not a.startswith(">&") and len(a.lstrip(">")) > 0:
            names.add(os.path.basename(a.lstrip(">")))
        elif cmd == "curl" and (a == "--output" or re.match(r"^-[a-zA-Z]*o$", a)) and nxt:
            names.add(os.path.basename(nxt))
        elif cmd == "curl" and a.startswith("--output="):
            names.add(os.path.basename(a.split("=", 1)[1]))
        elif cmd == "wget" and a in ("-O", "--output-document") and nxt:
            names.add(os.path.basename(nxt))
        elif cmd == "wget" and a.startswith("--output-document="):
            names.add(os.path.basename(a.split("=", 1)[1]))
    remote_name = (
        (cmd == "wget" and not any(a in ("-O", "--output-document") or a.startswith("--output-document=") for a in args))
        or "--remote-name" in args
        or any(re.match(r"^-[a-zA-Z]*O[a-zA-Z]*$", a) for a in args)
    ) if cmd == "curl" or cmd == "wget" else False
    if remote_name:
        for a in positional(args):
            if re.match(r"^https?://", a):
                base = posixpath.basename(a.split("?", 1)[0].rstrip("/"))
                if base:
                    names.add(base)
    names.discard("-")
    names.discard("")
    return names


def script_operand(args):
    """The script an interpreter would run: its first operand, unless -c/-m/-e is used."""
    for a in args:
        if a in ("-c", "-m", "-e", "--eval", "-r", "-E"):
            return None
        if a.startswith("-"):
            continue
        return os.path.basename(a)
    return None


def check_db_tools(cmd, args, segment, verdict):
    """Database wipes through ORMs and admin CLIs (not raw SQL)."""
    toks = [os.path.basename(t) for t in positional([cmd] + args)]
    low = [t.lower() for t in toks]
    if "prisma" in toks and (("migrate" in toks and "reset" in toks) or "--force-reset" in args):
        verdict.flag("force_ask", "Resets the database (prisma).")
    elif any(re.match(r"^db:(drop|reset|purge|schema:load|structure:load|truncate_all|seed:replant)$", t) for t in toks):
        verdict.flag("force_ask", "Drops or resets the database (rails/rake).")
    elif "artisan" in toks and ({"migrate:fresh", "migrate:reset", "db:wipe", "migrate:refresh"} & set(toks)):
        verdict.flag("force_ask", "Wipes the database (artisan).")
    elif "manage.py" in toks and ({"flush", "reset_db", "sqlflush"} & set(toks)):
        verdict.flag("force_ask", "Wipes the database (django).")
    elif cmd in ("dropdb", "dropuser"):
        verdict.flag("force_ask", "Drops a PostgreSQL database or role.")
    elif cmd == "redis-cli" and ({"flushall", "flushdb"} & set(low)):
        verdict.flag("force_ask", "Wipes Redis data.")
    elif cmd in ("mongo", "mongosh") and re.search(r"dropDatabase|\.drop\(|deleteMany\(\s*\{\s*\}\s*\)", segment):
        verdict.flag("force_ask", "Drops MongoDB data.")
    elif "supabase" in toks and "db" in toks and "reset" in toks:
        verdict.flag("force_ask", "Resets the database (supabase).")
    elif "sequelize" in toks and ({"db:drop", "db:migrate:undo:all"} & set(toks)):
        verdict.flag("force_ask", "Drops or rolls back the database (sequelize).")


def evaluate(command, verdict, depth=0):
    if depth > MAX_DEPTH or not command.strip():
        return
    if FORK_BOMB_RE.search(command):
        verdict.flag("deny", "Fork bomb.")
    command, quoted_bodies = strip_quoted_heredoc_bodies(command)

    for body in extract_substitutions(command):
        evaluate(body, verdict, depth + 1)

    segments, heredoc_bodies = split_segments(command)
    # Heredoc bodies are data; scan only the command text itself.
    text = "\n".join(seg for seg, _ in segments)
    if RAW_DEVICE_WRITE_RE.search(text):
        verdict.flag("deny", "Redirects output onto a raw disk device.")
    if SHELL_RC_RE.search(text):
        verdict.flag("ask", "Modifies a shell startup file.")
    if PROC_SUBST_FETCH_RE.search(command) and PROC_SUBST_RUNNER_RE.search(command):
        verdict.flag("force_ask", "Executes a script downloaded from the internet.")

    parsed = []
    for segment, op in segments:
        parsed.append((segment, op, strip_wrappers(tokenize(segment), verdict)))

    downloaded = set()
    uses_db = False
    for idx, (segment, op, tokens) in enumerate(parsed):
        if not tokens:
            continue
        cmd, args = tokens[0], tokens[1:]

        if cmd in ("curl", "wget"):
            # Downloaded content piped (possibly via tee) into an interpreter.
            j = idx
            while j + 1 < len(parsed) and parsed[j][1] == "|":
                j += 1
                nxt = parsed[j][2]
                if nxt and nxt[0] in INTERPRETERS:
                    verdict.flag("force_ask", "Pipes a downloaded script straight into %s." % nxt[0])
                    break
            downloaded |= download_outputs(cmd, args)
        elif downloaded:
            ran = cmd if cmd in downloaded else None
            if cmd in INTERPRETERS and script_operand(args) in downloaded:
                ran = script_operand(args)
            if ran:
                verdict.flag("force_ask", "Executes a script just downloaded from the internet (%s)." % ran)

        # Recurse into sh -c "...", bash -lc '...', eval "..."
        if cmd in SHELLS:
            ci = next((k for k, a in enumerate(args) if re.match(r"^-[A-Za-z]*c[A-Za-z]*$", a)), None)
            if ci is not None and ci + 1 < len(args):
                evaluate(args[ci + 1], verdict, depth + 1)
                continue
        if cmd == "eval" and args:
            evaluate(" ".join(args), verdict, depth + 1)
            continue

        if cmd in DB_CLIENTS or any(os.path.basename(a) in DB_CLIENTS for a in args[:6]):
            uses_db = True
            check_sql(segment, verdict)
            j = idx  # SQL piped in: echo "DROP TABLE x" | psql
            while j > 0 and parsed[j - 1][1] == "|":
                j -= 1
                check_sql(parsed[j][0], verdict)
        check_db_tools(cmd, args, segment, verdict)

        if cmd == "rm":
            check_rm(args, verdict)
        elif cmd == "git":
            check_git(args, verdict, segment)
        elif cmd == "gh":
            check_gh(args, verdict)
        check_publish(cmd, args, verdict)
        check_infra(cmd, args, verdict)
        check_disk_and_perms(cmd, args, verdict)
        check_secret_reads(cmd, args, verdict)

    if uses_db:  # heredoc fed to a database client: psql <<EOF ... EOF
        for body in heredoc_bodies + quoted_bodies:
            check_sql(body, verdict)


def handle(payload):
    if not hooklib.load_config()["commandGuard"]:
        return {"decision": "allow"}
    _, args = hooklib.tool_args(payload)
    command = args.get("CommandLine") or args.get("commandLine") or args.get("command") or ""
    if not isinstance(command, str) or not command.strip():
        return {"decision": "allow"}
    verdict = Verdict()
    if len(command) > MAX_COMMAND_CHARS:
        verdict.flag("ask", "Command is too long to analyze fully (%d chars)." % len(command))
        command = command[:MAX_COMMAND_CHARS]
    evaluate(command, verdict)
    if verdict.decision == "allow":
        return {"decision": "allow"}
    reason = "Superpower guard: " + " ".join(verdict.reasons)
    hooklib.audit("command_guard", {
        "decision": verdict.decision,
        "command": command[:500],
        "reason": reason,
        "conversationId": payload.get("conversationId", ""),
    })
    return {"decision": verdict.decision, "reason": reason}


if __name__ == "__main__":
    sys.exit(hooklib.run(handle, {"decision": "allow"}))
