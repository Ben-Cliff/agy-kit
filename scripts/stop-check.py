#!/usr/bin/env python3
"""Antigravity Stop hook: run repo scripts/check.sh before letting the agent finish."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

MAX_RETRIES = 2
CHECK_SCRIPT = Path("scripts") / "check.sh"


def git(cwd: str, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def state_file(data: dict) -> Path | None:
    artifact_dir = data.get("artifactDirectoryPath")
    if not artifact_dir:
        return None
    return Path(str(artifact_dir)) / "scratch" / ".agy_stop_check_state.json"


def load_attempts(path: Path | None, conv_id: str, continuation: bool) -> int:
    if not continuation or not path or not path.exists():
        return 0
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        return int(state.get(conv_id, 0))
    except (OSError, json.JSONDecodeError, ValueError):
        return 0


def save_attempts(path: Path | None, conv_id: str, attempts: int) -> None:
    if not path:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        state = {}
        if path.exists():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                state = {}
        if attempts <= 0:
            state.pop(conv_id, None)
        else:
            state[conv_id] = attempts
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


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

    # Skip pure Q&A turns where nothing in the repo changed.
    if not git(root, "status", "--porcelain"):
        sys.stdout.write("{}")
        return

    conv_id = str(data.get("conversationId") or "default")
    continuation = bool(data.get("continuationActive"))
    s_path = state_file(data)
    attempts = load_attempts(s_path, conv_id, continuation)
    if attempts >= MAX_RETRIES:
        save_attempts(s_path, conv_id, 0)
        sys.stdout.write("{}")
        return

    proc = subprocess.run(
        ["bash", str(CHECK_SCRIPT)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if proc.returncode == 0:
        save_attempts(s_path, conv_id, 0)
        sys.stdout.write("{}")
        return

    attempts += 1
    save_attempts(s_path, conv_id, attempts)
    combined = (proc.stdout + "\n" + proc.stderr).strip()
    tail = "\n".join(combined.splitlines()[-30:]) if combined else f"exit code {proc.returncode}"
    sys.stdout.write(json.dumps({
        "decision": "continue",
        "reason": f"scripts/check.sh failed (attempt {attempts}/{MAX_RETRIES}). Fix the failures before finishing:\n{tail}",
    }))


if __name__ == "__main__":
    main()
