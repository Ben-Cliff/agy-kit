#!/usr/bin/env python3
"""Unit tests for scripts/check-upstream-drift.py (offline, mocked gh_api_json)."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "check-upstream-drift.py"
SPEC = importlib.util.spec_from_file_location("check_upstream_drift", SCRIPT_PATH)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


SAMPLE_MANIFEST = {
    "skills": [
        {
            "name": "verify-this",
            "upstreamRepo": "cursor/plugins",
            "upstreamBranch": "main",
            "upstreamPath": "cursor-team-kit/skills/verify-this/SKILL.md",
            "syncedCommit": "aaa1111111111111111111111111111111111111",
        }
    ]
}


class UpstreamDriftTests(unittest.TestCase):
    def test_reports_up_to_date_when_sha_matches(self) -> None:
        fake_commits = [
            {
                "sha": "aaa1111111111111111111111111111111111111",
                "commit": {
                    "committer": {"date": "2026-05-28T16:57:25Z"},
                    "message": "Initial commit",
                },
            }
        ]
        with mock.patch.object(MOD, "gh_api_json", return_value=fake_commits):
            code, results = MOD.evaluate_manifest(SAMPLE_MANIFEST)

        self.assertEqual(code, 0)
        self.assertEqual(results[0]["status"], "UP_TO_DATE")

    def test_reports_drifted_with_exit_code_2_and_compare_url(self) -> None:
        fake_commits = [
            {
                "sha": "bbb2222222222222222222222222222222222222",
                "commit": {
                    "committer": {"date": "2026-12-20T12:00:00Z"},
                    "message": "Improve verify-this rubric",
                },
            },
            {
                "sha": "aaa1111111111111111111111111111111111111",
                "commit": {
                    "committer": {"date": "2026-05-28T16:57:25Z"},
                    "message": "Old commit",
                },
            },
        ]
        with mock.patch.object(MOD, "gh_api_json", return_value=fake_commits):
            code, results = MOD.evaluate_manifest(SAMPLE_MANIFEST)

        self.assertEqual(code, 2)
        self.assertEqual(results[0]["status"], "DRIFTED")
        self.assertEqual(results[0]["commitsAhead"], 1)
        self.assertIn("compare/aaa1111111...bbb2222222", results[0]["compareUrl"])


if __name__ == "__main__":
    unittest.main()
