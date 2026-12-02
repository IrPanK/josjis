---
name: security-review
description: >-
  Security review of pending changes or a component: traces untrusted input to
  dangerous sinks and reports only exploitable, verified vulnerabilities with
  fixes. Use when the user asks for a security review/audit, or before shipping
  code that handles auth, user input, files, URLs, secrets, or payments.
---

# Security review

## 1. Scope
- Default: the pending changes (`git diff HEAD` + untracked files; else current branch vs main via `git merge-base`). If the user names a component, path, or PR, use that.
- List the entry points and trust boundaries touched by the scope before auditing.

## 2. Audit
For larger scopes, call `invoke_subagent` with `security-auditor` subagents in parallel (one per component), each given its file list and entry points. Otherwise audit directly.

Checklist (trace source → sink for each):
- Injection: SQL/NoSQL, shell/exec, template, XSS/HTML, LDAP, header/log injection
- AuthN/AuthZ: missing checks, IDOR, privilege escalation, JWT/session handling
- Files & URLs: path traversal, unsafe upload, SSRF, open redirect
- Data: secrets in code/logs/config, PII exposure, weak crypto/randomness, insecure deserialization
- Web: CSRF, CORS, cookie flags, clickjacking where relevant
- Supply chain: new dependencies (typosquats, unpinned versions, install scripts)
- Concurrency: TOCTOU on security checks

## 3. Verify
Every finding needs a concrete exploit path in this code (input → sink → impact) and confirmation that no existing mitigation blocks it. Discard theoretical issues.

## 4. Report
Table or list, most severe first: severity, `path:line`, class, exploit scenario (described, not weaponized), fix. Then "Reviewed, no findings:" with the areas covered. Do not modify code unless asked.
