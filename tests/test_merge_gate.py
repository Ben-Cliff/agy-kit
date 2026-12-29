#!/usr/bin/env python3
"""Focused behavioral tests for .agents/scripts/merge-gate.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATE_SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "scripts" / "merge-gate.py"


def run_gate(cmd: str, cwd: Path) -> dict[str, str]:
    payload = {
        "hookEventName": "PreToolUse",
        "cwd": str(cwd),
        "toolCall": {
            "id": "test_1",
            "name": "run_command",
            "args": {"CommandLine": cmd},
        },
    }
    proc = subprocess.run(
        [sys.executable, str(GATE_SCRIPT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout.strip()


class MergeGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.com")
        (self.repo / "app.py").write_text("print('ok')\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "init")
        git(self.repo, "checkout", "-b", "fix/small-bug")
        (self.repo / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "fix bug")
        self.head_sha = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_receipt(self, **overrides: object) -> None:
        receipt = {
            "headSha": self.head_sha,
            "lane": "A",
            "testsPassed": True,
            "verifyVerdict": "VERIFIED",
            "reviewVerdict": "Ship",
            "filesChanged": 1,
            "linesChanged": 2,
            "sensitivePathsTouched": False,
        }
        receipt.update(overrides)
        (self.repo / ".git" / "agy-verify-receipt.json").write_text(
            json.dumps(receipt), encoding="utf-8"
        )

    def test_allows_normal_commands(self) -> None:
        res = run_gate("pytest -q", self.repo)
        self.assertEqual(res["decision"], "allow")

    def test_denies_direct_push_to_main(self) -> None:
        self.assertEqual(run_gate("git push origin main", self.repo)["decision"], "deny")
        self.assertEqual(run_gate("git push --force origin main", self.repo)["decision"], "deny")
        self.assertEqual(run_gate("git reset --hard HEAD~1", self.repo)["decision"], "deny")

    def test_requires_approval_when_receipt_missing_or_stale(self) -> None:
        self.assertEqual(run_gate("gh pr merge 12 --squash", self.repo)["decision"], "force_ask")
        self.write_receipt(headSha="deadbeef")
        res = run_gate("gh pr merge 12 --squash", self.repo)
        self.assertEqual(res["decision"], "force_ask")
        self.assertIn("headSha", res["reason"])

    def test_allows_valid_lane_a_merge(self) -> None:
        self.write_receipt()
        res = run_gate("gh pr merge 12 --squash --auto", self.repo)
        self.assertEqual(res["decision"], "allow")

    def test_blocks_lane_a_if_sensitive_file_actually_touched(self) -> None:
        auth_dir = self.repo / "auth"
        auth_dir.mkdir()
        (auth_dir / "login.py").write_text("x = 1\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "touch auth")
        self.head_sha = git(self.repo, "rev-parse", "HEAD")
        self.write_receipt(sensitivePathsTouched=False)
        res = run_gate("gh pr merge 12 --squash --auto", self.repo)
        self.assertEqual(res["decision"], "force_ask")
        self.assertIn("sensitive paths", res["reason"])


if __name__ == "__main__":
    unittest.main()
