#!/usr/bin/env python3
"""Behavioral tests for scripts/merge-gate.py (run: python3 -m unittest discover tests)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "scripts" / "merge-gate.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def run_gate(cmd: str, agent_cwd: Path, command_cwd: Path | None = None) -> dict[str, str]:
    args = {"CommandLine": cmd}
    if command_cwd:
        args["Cwd"] = str(command_cwd)
    payload = {"cwd": str(agent_cwd), "toolCall": {"name": "run_command", "args": args}}
    proc = subprocess.run(
        [sys.executable, str(GATE)], input=json.dumps(payload),
        capture_output=True, text=True, check=True,
    )
    return json.loads(proc.stdout)


class MergeGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / "app.py").write_text("print('bug')\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")
        git(self.repo, "checkout", "-qb", "fix/bug")
        (self.repo / "app.py").write_text("print('fixed')\n")
        git(self.repo, "commit", "-qam", "fix")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.merge = f"gh pr merge 12 --squash --auto --match-head-commit {self.sha}"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def receipt(self, **kw: object) -> None:
        data = {"headSha": self.sha, "lane": "A", **kw}
        (self.repo / ".git" / "agy-verify-receipt.json").write_text(json.dumps(data))

    def decision(self, cmd: str) -> str:
        return run_gate(cmd, self.repo)["decision"]

    def tool_decision(self, name: str, args: dict[str, object]) -> str:
        payload = {"cwd": str(self.repo), "toolCall": {"name": name, "args": args}}
        proc = subprocess.run(
            [sys.executable, str(GATE)], input=json.dumps(payload),
            capture_output=True, text=True, check=True,
        )
        return json.loads(proc.stdout)["decision"]

    def test_allows_normal_commands(self) -> None:
        for cmd in ("pytest -q", "git push origin fix/bug", "git push -u origin HEAD",
                    "git push --force-with-lease origin fix/bug",
                    "git restore --staged app.py", "cat .env.example"):
            self.assertEqual(self.decision(cmd), "allow", cmd)

    def test_denies_destructive_git_and_no_verify(self) -> None:
        for cmd in ("git reset --hard HEAD~1", "git clean -fd", "git checkout -- .",
                    "git restore app.py", "git stash drop", "git stash clear",
                    "git commit --no-verify -m x", "git commit -n -m x",
                    "git push --no-verify origin fix/bug"):
            self.assertEqual(self.decision(cmd), "deny", cmd)

    def test_force_asks_unleased_force_push(self) -> None:
        self.assertEqual(self.decision("git push --force origin fix/bug"), "force_ask")

    def test_denies_secret_reads_and_writes(self) -> None:
        for cmd in ("cat .env", "head -n 5 .env.local", "cat ~/.ssh/id_rsa"):
            self.assertEqual(self.decision(cmd), "deny", cmd)
        for path in ("/repo/.env", "/repo/.env.production", "~/.ssh/id_ed25519", "/repo/cert.pem"):
            self.assertEqual(self.tool_decision("view_file", {"AbsolutePath": path}), "deny", path)
            self.assertEqual(self.tool_decision("write_to_file", {"TargetFile": path}), "deny", path)
        self.assertEqual(self.tool_decision("view_file", {"AbsolutePath": "/repo/.env.example"}), "allow")

    def test_force_asks_guardrail_edits(self) -> None:
        for path in ("hooks.json", "scripts/merge-gate.py", "scripts/stop-check.py",
                     "scripts/check.sh", ".github/workflows/ci.yml"):
            self.assertEqual(self.tool_decision("replace_file_content", {"TargetFile": path}), "force_ask", path)
        self.assertEqual(self.tool_decision("replace_file_content", {"TargetFile": "app.py"}), "allow")

    def test_denies_pushes_to_protected_branches(self) -> None:
        for cmd in ("git push origin main", "git push --force origin main",
                    "git push origin feature:main", "git push origin +main",
                    "git push origin fix/bug:refs/heads/master", "git push origin :main",
                    "git -C . push origin main", "bash -c 'git push origin main'",
                    "cd x && git push origin main", "git push --all origin"):
            self.assertEqual(self.decision(cmd), "deny", cmd)

    def test_denies_implicit_push_while_on_main(self) -> None:
        git(self.repo, "checkout", "-q", "main")
        for cmd in ("git push", "git push origin", "git push origin HEAD"):
            self.assertEqual(self.decision(cmd), "deny", cmd)

    def test_uses_command_cwd_over_agent_cwd(self) -> None:
        git(self.repo, "checkout", "-q", "main")
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(run_gate("git push", Path(other), self.repo)["decision"], "deny")

    def test_gh_api_merge_requires_approval(self) -> None:
        self.assertEqual(self.decision("gh api -X PUT repos/o/r/pulls/1/merge"), "force_ask")

    def test_merge_without_receipt_or_with_stale_receipt(self) -> None:
        self.assertEqual(self.decision(self.merge), "force_ask")
        self.receipt(headSha="deadbeef")
        self.assertIn("stale", run_gate(self.merge, self.repo)["reason"])

    def test_merge_requires_lane_a(self) -> None:
        self.receipt(lane="B")
        self.assertEqual(self.decision(self.merge), "force_ask")

    def test_merge_requires_match_head_commit(self) -> None:
        self.receipt()
        res = run_gate("gh pr merge 12 --squash --auto", self.repo)
        self.assertEqual(res["decision"], "force_ask")
        self.assertIn("--match-head-commit", res["reason"])

    def test_allows_valid_lane_a_merge(self) -> None:
        self.receipt()
        self.assertEqual(self.decision(self.merge), "allow")
        self.assertEqual(
            self.decision(f"gh pr merge 12 --squash --match-head-commit={self.sha}"), "allow"
        )

    def test_blocks_sensitive_paths(self) -> None:
        (self.repo / "auth").mkdir()
        (self.repo / "auth" / "login.py").write_text("x = 1\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "auth")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.receipt()
        res = run_gate(f"gh pr merge 12 --match-head-commit {self.sha}", self.repo)
        self.assertEqual(res["decision"], "force_ask")
        self.assertIn("sensitive", res["reason"])

    def test_hardened_bypasses_and_secret_rules(self) -> None:
        self.assertEqual(
            self.tool_decision("replace_file_content", {"TargetFile": "/repo/.github/workflows/ci.yml"}),
            "force_ask",
        )
        for cmd in (
            "/usr/bin/git push origin main",
            "git --namespace ns push origin main",
            "git push --repo=origin main",
            "git push --repo origin main",
            "git restore --staged --worktree app.py",
            "git restore -SW app.py",
            "env cat .env",
            "FOO=1 cat .env",
            "sudo -u root cat .env",
            "sh -c 'cat .env'",
            "python3 -c \"print(open('.env').read())\"",
            "cat <.env",
            "cat < .env",
            "dd if=.env",
            "cat terraform.tfstate",
            "cat prod.tfvars",
        ):
            self.assertEqual(self.decision(cmd), "deny", cmd)

        for cmd in (
            'git commit -m "fix .env and terraform.tfstate"',
            'gh pr create --body "checks .env and prod.tfvars"',
            "git rm --cached .env",
            "echo .env",
        ):
            self.assertEqual(self.decision(cmd), "allow", cmd)

        for path in ("/repo/cert.p12", "/repo/terraform.tfstate", "/repo/prod.tfvars", "/repo/sa_key.json"):
            self.assertEqual(self.tool_decision("view_file", {"AbsolutePath": path}), "deny", path)
        for path in (
            "/repo/terraform.tfvars.example",
            "/repo/credentials.example.json",
            "/repo/tests/fixtures/mock_credentials.json",
        ):
            self.assertEqual(self.tool_decision("view_file", {"AbsolutePath": path}), "allow", path)

        self.receipt()
        for cmd in (
            f"gh -R owner/repo pr merge 12 --match-head-commit {self.sha}",
            f"/usr/bin/gh --repo=owner/repo pr merge 12 --match-head-commit {self.sha}",
        ):
            self.assertEqual(self.decision(cmd), "allow", cmd)

    def test_fails_closed_on_invalid_json_and_missing_base_branch(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(GATE)], input="{bad json",
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(proc.stdout)["decision"], "deny")

        git(self.repo, "branch", "-D", "main")
        self.receipt()
        res = run_gate(self.merge, self.repo)
        self.assertEqual(res["decision"], "force_ask")
        self.assertIn("branch diff", res["reason"])

    def _run_with_fake_gh(self, body: str) -> dict[str, str]:
        bin_dir = self.repo / ".fake-bin"
        bin_dir.mkdir(exist_ok=True)
        gh_bin = bin_dir / "gh"
        gh_bin.write_text(f"#!/usr/bin/env python3\nimport sys\nprint({body!r})\n")
        gh_bin.chmod(0o755)
        import os
        env = dict(os.environ)
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        payload = {"cwd": str(self.repo), "toolCall": {"name": "run_command", "args": {"CommandLine": self.merge}}}
        proc = subprocess.run(
            [sys.executable, str(GATE)], input=json.dumps(payload),
            capture_output=True, text=True, check=True, env=env,
        )
        return json.loads(proc.stdout)

    def test_ui_changes_require_pr_assets_screenshot_evidence(self) -> None:
        (self.repo / "index.html").write_text("<h1>Hi</h1>\n")
        git(self.repo, "add", "index.html")
        git(self.repo, "commit", "-qm", "ui")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.merge = f"gh pr merge 12 --squash --auto --match-head-commit {self.sha}"
        self.receipt()

        missing = self._run_with_fake_gh("## Summary\n- updated heading\n")
        self.assertEqual(missing["decision"], "force_ask")
        self.assertIn("pr-assets", missing["reason"])

        with_img = self._run_with_fake_gh(
            "## Screenshots\n![Updated](https://github.com/o/r/blob/abc1234/pr-12/home.png?raw=true)\n"
        )
        self.assertEqual(with_img["decision"], "allow")

        waived = self._run_with_fake_gh("screenshots-waived: whitespace only\n")
        self.assertEqual(waived["decision"], "allow")

    def test_ui_test_files_do_not_require_screenshots(self) -> None:
        (self.repo / "app.test.js").write_text("test('ok', () => {})\n")
        git(self.repo, "add", "app.test.js")
        git(self.repo, "commit", "-qm", "ui test")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.merge = f"gh pr merge 12 --squash --auto --match-head-commit {self.sha}"
        self.receipt()
        self.assertEqual(self.decision(self.merge), "allow")


if __name__ == "__main__":
    unittest.main()
