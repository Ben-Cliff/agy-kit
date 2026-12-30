#!/usr/bin/env python3
"""Behavioral tests for scripts/stop-check.py."""

from __future__ import annotations

import json
import os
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

    def run_stop(self, env: dict[str, str] | None = None, **overrides: object) -> dict[str, object]:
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
            env=env,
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

    def test_caps_retries_when_artifact_dir_is_absent(self) -> None:
        self.write_check("#!/usr/bin/env bash\nexit 1\n")
        env = {**os.environ, "TMPDIR": self.tmp.name}
        res1 = self.run_stop(env=env, artifactDirectoryPath="", continuationActive=False)
        res2 = self.run_stop(env=env, artifactDirectoryPath="", continuationActive=True)
        res3 = self.run_stop(env=env, artifactDirectoryPath="", continuationActive=True)
        self.assertEqual(res1["decision"], "continue")
        self.assertEqual(res2["decision"], "continue")
        self.assertEqual(res3, {})

    def test_runs_check_when_changes_are_committed_on_branch(self) -> None:
        git(self.repo, "checkout", "-qb", "fix/committed")
        self.write_check("#!/usr/bin/env bash\nexit 1\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "commit failing check")
        self.assertEqual(self.run_stop()["decision"], "continue")

        # Passing at HEAD records passedHead so pure Q&A turns on the same clean HEAD skip check.sh.
        marker = Path(self.tmp.name) / ".ran"
        self.write_check(f"#!/usr/bin/env bash\ntouch {marker}\nexit 0\n")
        git(self.repo, "add", "scripts/check.sh")
        git(self.repo, "commit", "-qm", "commit passing check")
        self.assertEqual(self.run_stop(), {})
        self.assertTrue(marker.exists())
        marker.unlink()
        self.assertEqual(self.run_stop(), {})
        self.assertFalse(marker.exists())

    def test_catches_subprocess_timeout_expired(self) -> None:
        import importlib.util
        from io import StringIO
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("stop_check", STOP_CHECK)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.write_check("#!/usr/bin/env bash\nexit 0\n")
        payload = json.dumps({
            "terminationReason": "NO_TOOL_CALL",
            "fullyIdle": True,
            "continuationActive": False,
            "conversationId": "conv-timeout",
            "artifactDirectoryPath": str(self.artifacts),
            "cwd": str(self.repo),
        })
        real_run = subprocess.run

        def fake_run(cmd: list[str], **kwargs: object) -> object:
            if cmd[:2] == ["bash", str(mod.CHECK_SCRIPT)]:
                raise subprocess.TimeoutExpired(cmd, 90)
            return real_run(cmd, **kwargs)

        out = StringIO()
        with (
            patch.object(sys, "stdin", StringIO(payload)),
            patch.object(sys, "stdout", out),
            patch.object(mod.subprocess, "run", side_effect=fake_run),
        ):
            mod.main()
        res = json.loads(out.getvalue())
        self.assertEqual(res["decision"], "continue")
        self.assertIn("timed out", res["reason"])


if __name__ == "__main__":
    unittest.main()
