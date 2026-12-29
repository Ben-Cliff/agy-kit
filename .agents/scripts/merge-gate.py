#!/usr/bin/env python3
"""Antigravity PreToolUse hook: deterministic safety & Lane-A merge gate.

Reads Antigravity's camelCase PreToolUse JSON payload from stdin and writes a
strict protojson response (`decision`, `reason`) to stdout.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

MAX_LANE_A_FILES = 5
MAX_LANE_A_LINES = 250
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
    r"^\.agents/hooks\.json$",
    r"^\.agents/scripts/merge-gate\.py$",
)


def emit(decision: str, reason: str | None = None) -> None:
    payload: dict[str, str] = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload))
    sys.stdout.flush()
    sys.exit(0)


def run_git(cwd: str, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip()


def find_repo_root(cwd: str) -> Path | None:
    rc, out = run_git(cwd, "rev-parse", "--show-toplevel")
    return Path(out) if rc == 0 and out else None


def check_direct_main_push(cmd: str) -> str | None:
    if re.search(r"\bgit\s+push\b", cmd):
        if re.search(r"(--force|-f|--force-with-lease)\b", cmd) and re.search(
            r"\b(main|master)\b", cmd
        ):
            return "Blocked force-push to main/master."
        if re.search(r"\bgit\s+push\s+(\S+\s+)?(HEAD:)?(refs/heads/)?(main|master)\b", cmd):
            return "Blocked direct push to main/master. Push a feature branch and open a PR."
    if re.search(r"\bgit\s+reset\s+--hard\b", cmd):
        return "Blocked `git reset --hard`; confirm explicitly before discarding work."
    return None


def inspect_branch_diff(repo_root: Path) -> tuple[int, int, list[str]]:
    base_ref = None
    for candidate in ("origin/main", "origin/master", "main", "master"):
        rc, _ = run_git(str(repo_root), "rev-parse", "--verify", "--quiet", candidate)
        if rc == 0:
            base_ref = candidate
            break
    if not base_ref:
        return 0, 0, []

    rc, numstat = run_git(str(repo_root), "diff", "--numstat", f"{base_ref}...HEAD")
    if rc != 0:
        return 0, 0, []

    files: list[str] = []
    total_lines = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added, deleted, path = parts[0], parts[1], parts[2]
        files.append(path)
        if added.isdigit():
            total_lines += int(added)
        if deleted.isdigit():
            total_lines += int(deleted)

    sensitive = [
        f for f in files if any(re.search(pat, f) for pat in SENSITIVE_PATH_PATTERNS)
    ]
    return len(files), total_lines, sensitive


def validate_pr_merge(cwd: str) -> tuple[str, str]:
    repo_root = find_repo_root(cwd)
    if not repo_root:
        return "force_ask", "Cannot locate git repo to verify Lane A receipt before `gh pr merge`."

    rc, head_sha = run_git(str(repo_root), "rev-parse", "HEAD")
    if rc != 0 or not head_sha:
        return "force_ask", "Unable to resolve HEAD SHA for merge verification."

    receipt_path = repo_root / ".git" / "agy-verify-receipt.json"
    if not receipt_path.is_file():
        return (
            "force_ask",
            "Missing .git/agy-verify-receipt.json. Run the `autonomous-ship` verification gate or approve merge manually.",
        )

    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return "force_ask", f"Invalid verification receipt JSON ({exc}). Manual approval required."

    problems: list[str] = []
    if receipt.get("headSha") != head_sha:
        problems.append("receipt headSha does not match current HEAD (stale verification)")
    if receipt.get("lane") != "A":
        problems.append(f"lane is {receipt.get('lane')!r} (only Lane A is auto-merge eligible)")
    if receipt.get("testsPassed") is not True:
        problems.append("testsPassed is not true")
    if receipt.get("verifyVerdict") != "VERIFIED":
        problems.append(f"verifyVerdict is {receipt.get('verifyVerdict')!r}, expected 'VERIFIED'")
    if receipt.get("reviewVerdict") != "Ship":
        problems.append(f"reviewVerdict is {receipt.get('reviewVerdict')!r}, expected 'Ship'")
    if receipt.get("sensitivePathsTouched") is not False:
        problems.append("sensitivePathsTouched is not false")

    actual_files, actual_lines, sensitive_hits = inspect_branch_diff(repo_root)
    if actual_files > MAX_LANE_A_FILES:
        problems.append(f"diff modifies {actual_files} files (Lane A limit: {MAX_LANE_A_FILES})")
    if actual_lines > MAX_LANE_A_LINES:
        problems.append(f"diff changes {actual_lines} lines (Lane A limit: {MAX_LANE_A_LINES})")
    if sensitive_hits:
        problems.append(f"sensitive paths touched: {', '.join(sensitive_hits[:5])}")

    if problems:
        return "force_ask", "Lane A merge gate requires human approval: " + "; ".join(problems)

    return "allow", "Lane A verification receipt and diff bounds verified."


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        emit("allow")

    tool_call = data.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        emit("allow")

    args = tool_call.get("args") or {}
    cmd = str(args.get("CommandLine") or args.get("commandLine") or "")
    cwd = str(data.get("cwd") or os.getcwd())

    block_reason = check_direct_main_push(cmd)
    if block_reason:
        emit("deny", block_reason)

    if re.search(r"\bgh\s+pr\s+merge\b", cmd):
        decision, reason = validate_pr_merge(cwd)
        emit(decision, reason)

    emit("allow")


if __name__ == "__main__":
    main()
