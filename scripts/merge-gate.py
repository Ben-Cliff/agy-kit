#!/usr/bin/env python3
"""Antigravity PreToolUse hook: early-warning push guard and Lane A merge gate.

Best-effort only: it parses shell text, so it cannot catch every way to push or
merge. GitHub branch protection on main/master is the real control.

This file is the single source of truth for Lane A limits and sensitive paths.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

MAX_LANE_A_FILES = 5
MAX_LANE_A_LINES = 250
PROTECTED_BRANCHES = {"main", "master"}
SENSITIVE_PATH_PATTERNS = (
    r"(^|/)auth(/|$|\.)",
    r"(^|/)security(/|$|\.)",
    r"(^|/)billing(/|$|\.)",
    r"(^|/)payments?(/|$|\.)",
    r"(^|/)migrations?(/|$)",
    r"(^|/)schema\.",
    r"(^|/)infra(/|$)",
    r"(^|/)terraform(/|$)",
    r"^\.github/workflows/",
    r"(^|/)hooks\.json$",
    r"(^|/)merge-gate\.py$",
)
RECEIPT = Path(".git") / "agy-verify-receipt.json"


def emit(decision: str, reason: str | None = None) -> None:
    payload = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload))
    sys.exit(0)


def git(cwd: str, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def segments(cmd: str) -> list[list[str]]:
    """Split a shell line into simple commands, flattening quotes and `sh -c`."""
    flat = cmd.replace('"', " ").replace("'", " ")
    parts = re.split(r";|&&|\|\||\||\n|\$\(|`|\(|\)", flat)
    out = []
    for part in parts:
        try:
            tokens = shlex.split(part)
        except ValueError:
            tokens = part.split()
        if tokens:
            out.append(tokens)
    return out


def git_subcommand(tokens: list[str], cwd: str) -> tuple[str, list[str], str] | None:
    """Return (subcommand, args, effective_cwd) for a `git ...` invocation."""
    if "git" not in tokens:
        return None
    rest = tokens[tokens.index("git") + 1 :]
    while rest and rest[0].startswith("-"):
        opt = rest.pop(0)
        if opt in ("-C", "-c", "--git-dir", "--work-tree") and rest:
            val = rest.pop(0)
            if opt == "-C":
                cwd = os.path.join(cwd, val)
    return (rest[0], rest[1:], cwd) if rest else None


def push_block_reason(args: list[str], cwd: str) -> str | None:
    flags = [a for a in args if a.startswith("-")]
    positional = [a for a in args if not a.startswith("-")]
    if "--all" in flags or "--mirror" in flags:
        return "Blocked `git push --all/--mirror` (may update main/master)."
    refspecs = positional[1:]
    implicit = not refspecs or any(r.lstrip("+") == "HEAD" for r in refspecs)
    for ref in refspecs:
        dest = ref.lstrip("+").split(":")[-1].removeprefix("refs/heads/")
        if dest in PROTECTED_BRANCHES:
            return f"Blocked push to `{dest}`. Push a feature branch and open a PR."
    if implicit:
        branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
        upstream = git(cwd, "rev-parse", "--abbrev-ref", "@{u}").split("/")[-1]
        if branch in PROTECTED_BRANCHES or (not refspecs and upstream in PROTECTED_BRANCHES):
            return f"Blocked push from `{branch}` that would update main/master. Use a feature branch."
    return None


def branch_diff(root: str) -> tuple[int, int, list[str]]:
    base = next(
        (b for b in ("origin/main", "origin/master", "main", "master")
         if git(root, "rev-parse", "--verify", "--quiet", b)),
        None,
    )
    if not base:
        return 0, 0, []
    files, lines = [], 0
    for row in git(root, "diff", "--numstat", f"{base}...HEAD").splitlines():
        added, deleted, path = (row.split("\t") + ["", "", ""])[:3]
        files.append(path)
        lines += sum(int(n) for n in (added, deleted) if n.isdigit())
    sensitive = [f for f in files if any(re.search(p, f) for p in SENSITIVE_PATH_PATTERNS)]
    return len(files), lines, sensitive


def match_head_commit(args: list[str]) -> str | None:
    for i, arg in enumerate(args):
        if arg == "--match-head-commit" and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--match-head-commit="):
            return arg.split("=", 1)[1]
    return None


def merge_decision(args: list[str], cwd: str) -> tuple[str, str]:
    root = git(cwd, "rev-parse", "--show-toplevel")
    if not root:
        return "force_ask", "Not in a git repo; cannot verify Lane A receipt."
    try:
        receipt = json.loads((Path(root) / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "force_ask", f"No valid {RECEIPT}; this is not an authorized Lane A merge."

    head = git(root, "rev-parse", "HEAD")
    pinned = match_head_commit(args)
    problems = []
    if receipt.get("lane") != "A":
        problems.append("receipt lane is not 'A'")
    if receipt.get("headSha") != head:
        problems.append("receipt headSha does not match local HEAD (stale)")
    if pinned != receipt.get("headSha"):
        problems.append("`--match-head-commit <receipt headSha>` is required so GitHub merges exactly the verified commit")
    files, lines, sensitive = branch_diff(root)
    if files > MAX_LANE_A_FILES:
        problems.append(f"{files} files changed (limit {MAX_LANE_A_FILES})")
    if lines > MAX_LANE_A_LINES:
        problems.append(f"{lines} lines changed (limit {MAX_LANE_A_LINES})")
    if sensitive:
        problems.append(f"sensitive paths touched: {', '.join(sensitive[:5])}")
    if problems:
        return "force_ask", "Lane A gate needs human approval: " + "; ".join(problems)
    return "allow", "Lane A receipt, head pin, and diff bounds verified."


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        emit("allow")
    call = data.get("toolCall") or {}
    if call.get("name") != "run_command":
        emit("allow")
    args = call.get("args") or {}
    cmd = str(args.get("CommandLine") or "")
    cwd = str(args.get("Cwd") or data.get("cwd") or os.getcwd())

    for tokens in segments(cmd):
        sub = git_subcommand(tokens, cwd)
        if sub and sub[0] == "push":
            reason = push_block_reason(sub[1], sub[2])
            if reason:
                emit("deny", reason)
        gh = tokens[tokens.index("gh") :] if "gh" in tokens else []
        if gh[:3] == ["gh", "pr", "merge"]:
            emit(*merge_decision(gh[3:], cwd))
        if gh[:2] == ["gh", "api"] and re.search(
            r"pulls/\d+/merge|mergePullRequest|enablePullRequestAutoMerge", " ".join(gh)
        ):
            emit("force_ask", "Merging via `gh api` bypasses the Lane A gate; use `gh pr merge`.")
    emit("allow")


if __name__ == "__main__":
    main()
