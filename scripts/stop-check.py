#!/usr/bin/env python3
"""Antigravity Stop hook: run repo scripts/check.sh before letting the agent finish."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_RETRIES = 2
CHECK_SCRIPT = Path("scripts") / "check.sh"


def git(cwd: str, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def state_file(data: dict) -> Path:
    artifact_dir = data.get("artifactDirectoryPath")
    if artifact_dir:
        return Path(str(artifact_dir)) / "scratch" / ".agy_stop_check_state.json"
    return Path(tempfile.gettempdir()) / ".agy_stop_check_state.json"


def load_state(path: Path, conv_id: str, continuation: bool) -> tuple[int, str]:
    if not path.exists():
        return 0, ""
    try:
        entry = json.loads(path.read_text(encoding="utf-8")).get(conv_id)
    except (OSError, json.JSONDecodeError):
        return 0, ""
    if isinstance(entry, dict):
        attempts = int(entry.get("attempts", 0)) if continuation else 0
        return attempts, str(entry.get("passedHead") or "")
    return (int(entry) if continuation and isinstance(entry, int) else 0), ""


def save_state(path: Path, conv_id: str, attempts: int, passed_head: str = "") -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        state = {}
        if path.exists():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                state = {}
        if attempts <= 0 and not passed_head:
            state.pop(conv_id, None)
        else:
            state[conv_id] = {"attempts": max(attempts, 0), "passedHead": passed_head}
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def has_changes(root: str, passed_head: str) -> tuple[bool, str]:
    head = git(root, "rev-parse", "HEAD")
    if git(root, "status", "--porcelain"):
        return True, head
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if branch in ("main", "master"):
        return False, head
    base = next(
        (b for b in ("origin/main", "origin/master", "main", "master")
         if git(root, "rev-parse", "--verify", "--quiet", b)),
        None,
    )
    if not base:
        return False, head
    count = git(root, "rev-list", "--count", f"{base}..HEAD")
    changed = count.isdigit() and int(count) > 0 and head != passed_head
    return changed, head


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.stdout.write("{}")
        return

    if data.get("terminationReason") != "NO_TOOL_CALL" or not data.get("fullyIdle", True):
        sys.stdout.write("{}")
        return

    cwd = str(data.get("cwd") or os.getcwd())
    root = git(cwd, "rev-parse", "--show-toplevel")
    if not root:
        sys.stdout.write("{}")
        return

    check_path = Path(root) / CHECK_SCRIPT
    if not check_path.is_file():
        sys.stdout.write("{}")
        return

    conv_id = str(data.get("conversationId") or "default")
    continuation = bool(data.get("continuationActive"))
    s_path = state_file(data)
    attempts, passed_head = load_state(s_path, conv_id, continuation)

    # Skip pure Q&A turns where nothing in the repo changed since the last pass.
    changed, head = has_changes(root, passed_head)
    if not changed:
        sys.stdout.write("{}")
        return

    if attempts >= MAX_RETRIES:
        save_state(s_path, conv_id, 0, passed_head)
        sys.stdout.write("{}")
        return

    try:
        proc = subprocess.run(
            ["bash", str(CHECK_SCRIPT)],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired:
        attempts += 1
        save_state(s_path, conv_id, attempts, passed_head)
        sys.stdout.write(json.dumps({
            "decision": "continue",
            "reason": f"scripts/check.sh timed out after 90s (attempt {attempts}/{MAX_RETRIES}).",
        }))
        return

    if proc.returncode == 0:
        save_state(s_path, conv_id, 0, "" if git(root, "status", "--porcelain") else head)
        sys.stdout.write("{}")
        return

    attempts += 1
    save_state(s_path, conv_id, attempts, passed_head)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    tail = "\n".join(combined.splitlines()[-30:]) if combined else f"exit code {proc.returncode}"
    sys.stdout.write(json.dumps({
        "decision": "continue",
        "reason": f"scripts/check.sh failed (attempt {attempts}/{MAX_RETRIES}). Fix the failures before finishing:\n{tail}",
    }))


if __name__ == "__main__":
    main()
