#!/usr/bin/env python3
"""Detect a project's verification commands (tests, lint, typecheck, build).

Usage: python3 detect_checks.py [project_dir] [--json]

Prints one command per line (or JSON with --json). Detection is read-only:
it inspects manifest files and never runs anything. Python 3.8+, stdlib only.
"""

import json
import os
import re
import sys


def _read(path, limit=200_000):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _node_runner(root):
    if os.path.exists(os.path.join(root, "pnpm-lock.yaml")):
        return "pnpm"
    if os.path.exists(os.path.join(root, "yarn.lock")):
        return "yarn"
    if os.path.exists(os.path.join(root, "bun.lockb")) or os.path.exists(os.path.join(root, "bun.lock")):
        return "bun"
    return "npm"


def detect(root):
    """Return a list of {"kind", "command", "source"} dicts, most useful first."""
    checks = []

    def add(kind, command, source):
        if not any(c["command"] == command for c in checks):
            checks.append({"kind": kind, "command": command, "source": source})

    pkg_path = os.path.join(root, "package.json")
    if os.path.isfile(pkg_path):
        try:
            pkg = json.loads(_read(pkg_path))
        except ValueError:
            pkg = {}
        scripts = pkg.get("scripts") if isinstance(pkg, dict) else None
        if not isinstance(scripts, dict):
            scripts = {}
        runner = _node_runner(root)
        for kind, names in (
            ("typecheck", ("typecheck", "type-check", "tsc", "check-types")),
            ("lint", ("lint",)),
            ("test", ("test", "test:unit")),
            ("build", ("build",)),
        ):
            for name in names:
                body = scripts.get(name)
                if isinstance(body, str) and "no test specified" not in body:
                    cmd = "%s run %s" % (runner, name)
                    if runner == "npm" and name == "test":
                        cmd = "npm test"
                    add(kind, cmd, "package.json")
                    break
        if "typecheck" not in [c["kind"] for c in checks] and os.path.isfile(os.path.join(root, "tsconfig.json")):
            add("typecheck", "npx tsc --noEmit", "tsconfig.json")

    pyproject = _read(os.path.join(root, "pyproject.toml"))
    has_py = bool(pyproject) or any(
        os.path.isfile(os.path.join(root, f)) for f in ("setup.py", "setup.cfg", "requirements.txt", "pytest.ini", "tox.ini")
    )
    if has_py:
        uv = os.path.isfile(os.path.join(root, "uv.lock"))
        poetry = "[tool.poetry]" in pyproject
        prefix = "uv run " if uv else ("poetry run " if poetry else "")
        if "ruff" in pyproject or os.path.isfile(os.path.join(root, "ruff.toml")):
            add("lint", prefix + "ruff check .", "pyproject.toml")
        if "[tool.mypy]" in pyproject or os.path.isfile(os.path.join(root, "mypy.ini")):
            add("typecheck", prefix + "mypy .", "pyproject.toml")
        if (
            "pytest" in pyproject
            or os.path.isfile(os.path.join(root, "pytest.ini"))
            or os.path.isdir(os.path.join(root, "tests"))
        ):
            add("test", prefix + "pytest -q", "pyproject.toml/tests")

    if os.path.isfile(os.path.join(root, "go.mod")):
        add("build", "go build ./...", "go.mod")
        add("lint", "go vet ./...", "go.mod")
        add("test", "go test ./...", "go.mod")

    if os.path.isfile(os.path.join(root, "Cargo.toml")):
        add("typecheck", "cargo check", "Cargo.toml")
        add("lint", "cargo clippy --all-targets -- -D warnings", "Cargo.toml")
        add("test", "cargo test", "Cargo.toml")

    for gradle in ("gradlew", "build.gradle", "build.gradle.kts"):
        if os.path.isfile(os.path.join(root, gradle)):
            tool = "./gradlew" if os.path.isfile(os.path.join(root, "gradlew")) else "gradle"
            add("test", tool + " test", gradle)
            break
    if os.path.isfile(os.path.join(root, "pom.xml")):
        add("test", "mvn -q test", "pom.xml")

    if os.path.isfile(os.path.join(root, "Gemfile")):
        if os.path.isdir(os.path.join(root, "spec")):
            add("test", "bundle exec rspec", "Gemfile")
        elif os.path.isdir(os.path.join(root, "test")):
            add("test", "bundle exec rake test", "Gemfile")

    if os.path.isfile(os.path.join(root, "Package.swift")):
        add("test", "swift test", "Package.swift")

    if os.path.isfile(os.path.join(root, "mix.exs")):
        add("test", "mix test", "mix.exs")

    makefile = _read(os.path.join(root, "Makefile"))
    for target, kind in (("check", "test"), ("test", "test"), ("lint", "lint"), ("typecheck", "typecheck")):
        if re.search(r"^%s\s*:" % re.escape(target), makefile, re.M):
            add(kind, "make " + target, "Makefile")

    return checks


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    root = os.path.abspath(args[0] if args else os.getcwd())
    checks = detect(root)
    if "--json" in argv:
        print(json.dumps({"root": root, "checks": checks}, indent=2))
    elif not checks:
        print("No verification commands detected in %s" % root)
    else:
        for c in checks:
            print("%-9s %s    (%s)" % (c["kind"], c["command"], c["source"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
