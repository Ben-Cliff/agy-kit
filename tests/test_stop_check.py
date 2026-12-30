#!/usr/bin/env python3
"""Behavioral tests for scripts/stop-check.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

STOP_CHECK = Path(__file__).resolve().parents[1] / "scripts" / "stop-check.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


class StopCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.artifacts = Path(self.tmp.name) / "artifacts"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / "app.py").write_text("print('ok')\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_stop(self, **overrides: object) -> dict[str, object]:
        payload = {
            "terminationReason": "NO_TOOL_CALL",
            "fullyIdle": True,
            "continuationActive": False,
            "conversationId": "conv-1",
            "artifactDirectoryPath": str(self.artifacts),
            "cwd": str(self.repo),
            **overrides,
        }
        proc = subprocess.run(
            [sys.executable, str(STOP_CHECK)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def write_check(self, body: str) -> None:
        scripts_dir = self.repo / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        (scripts_dir / "check.sh").write_text(body)

    def test_skips_when_no_check_script_or_clean_repo(self) -> None:
        self.assertEqual(self.run_stop(), {})
        self.write_check("#!/usr/bin/env bash\nexit 1\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "add check")
        self.assertEqual(self.run_stop(), {})

    def test_allows_stop_when_check_passes(self) -> None:
        self.write_check("#!/usr/bin/env bash\nexit 0\n")
        self.assertEqual(self.run_stop(), {})

    def test_continues_on_failure_up_to_max_retries(self) -> None:
        self.write_check("#!/usr/bin/env bash\necho 'boom' >&2\nexit 1\n")
        res1 = self.run_stop(continuationActive=False)
        self.assertEqual(res1["decision"], "continue")
        self.assertIn("1/2", str(res1["reason"]))
        res2 = self.run_stop(continuationActive=True)
        self.assertEqual(res2["decision"], "continue")
        self.assertIn("2/2", str(res2["reason"]))
        res3 = self.run_stop(continuationActive=True)
        self.assertEqual(res3, {})


if __name__ == "__main__":
    unittest.main()
