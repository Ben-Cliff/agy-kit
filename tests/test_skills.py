"""Structural checks for skills/*/SKILL.md (run: python3 -m unittest discover -s tests)."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
MAX_SKILL_LINES = 140
FENCED_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
REL_LINK_RE = re.compile(r"\]\((?!(?:https?|mailto):|#)([^)#\s]+)")
INLINE_PY_RE = re.compile(r"python3 -c '([^']+)'", re.DOTALL)


def _extract_release_run_script(workflow_text: str) -> str:
    marker = "run: |\n"
    idx = workflow_text.find(marker)
    if idx == -1:
        raise AssertionError("release.yml missing `run: |` block")
    raw = workflow_text[idx + len(marker) :]
    lines: list[str] = []
    for line in raw.splitlines():
        if line.strip() and not line.startswith("          "):
            break
        lines.append(line[10:] if line.startswith("          ") else "")
    return "\n".join(lines).strip()


class SkillFrontmatterTest(unittest.TestCase):
    def test_every_skill_has_matching_name_description_and_line_budget(self) -> None:
        skill_files = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(skill_files)
        for path in skill_files:
            with self.subTest(skill=path.parent.name):
                text = path.read_text(encoding="utf-8")
                match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
                self.assertIsNotNone(match, "missing frontmatter")
                front = match.group(1)
                self.assertRegex(front, rf"(?m)^name: {re.escape(path.parent.name)}$")
                self.assertRegex(front, r"(?m)^description: \S")
                lines = len(text.splitlines())
                self.assertLessEqual(lines, MAX_SKILL_LINES, f"{path.name} has {lines} lines (> {MAX_SKILL_LINES})")

    def test_relative_links_in_skills_and_readme_resolve_on_disk(self) -> None:
        md_files = [ROOT / "README.md", *sorted(SKILLS.rglob("*.md"))]
        for md_path in md_files:
            stripped = FENCED_BLOCK_RE.sub("", md_path.read_text(encoding="utf-8"))
            for rel in REL_LINK_RE.findall(stripped):
                target = (md_path.parent / rel).resolve()
                with self.subTest(source=str(md_path.relative_to(ROOT)), link=rel):
                    self.assertTrue(target.exists(), f"broken relative link {rel} in {md_path}")

    def test_every_skill_is_listed_in_readme(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for path in sorted(SKILLS.glob("*/SKILL.md")):
            name = path.parent.name
            with self.subTest(skill=name):
                listed = f"`{name}`" in readme or (
                    name == "create-verification-skill" and "`create-` / `maintain-verification-skill`" in readme
                )
                self.assertTrue(listed, f"`{name}` missing from README.md")

    def test_staging_environment_wired_into_turn1_rule_and_skills(self) -> None:
        staging_skill = SKILLS / "staging-environment" / "SKILL.md"
        staging_ref = SKILLS / "staging-environment" / "references" / "github-actions-gcp-wif.md"
        self.assertTrue(staging_skill.is_file(), "missing skills/staging-environment/SKILL.md")
        self.assertTrue(staging_ref.is_file(), "missing staging-environment GCP/GitHub reference")
        rules_text = (ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("staging-environment", rules_text)
        self.assertIn("stand-in boundary", rules_text)

    def test_inline_python_c_snippets_compile(self) -> None:
        for md_path in sorted(SKILLS.rglob("*.md")):
            for idx, snippet in enumerate(INLINE_PY_RE.findall(md_path.read_text(encoding="utf-8"))):
                with self.subTest(source=str(md_path.relative_to(ROOT)), snippet=idx):
                    compile(textwrap.dedent(snippet), f"{md_path.name}#py-{idx}", "exec")

    def test_mandatory_issue_and_pr_regiment_enforced(self) -> None:
        rules_text = (ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("github-projects", rules_text)
        self.assertRegex(rules_text, r"(?i)tracked issue|Closes #<n>")
        self.assertRegex(rules_text, r"(?i)branch")

        auto_ship = (SKILLS / "autonomous-ship" / "SKILL.md").read_text(encoding="utf-8")
        pr_ev = (SKILLS / "pr-evidence" / "SKILL.md").read_text(encoding="utf-8")
        for label, text in (("autonomous-ship", auto_ship), ("pr-evidence", pr_ev)):
            with self.subTest(skill=label):
                self.assertIn("--label", text)
                self.assertIn("Closes #<n>", text)
                self.assertIn("pr-assets", text)
                self.assertIn("screenshots-waived:", text)
                self.assertIn("no-ui-change", text)
        self.assertRegex(auto_ship, r"(?i)consolidated|roll-up")
        self.assertRegex(auto_ship, r"(?i)superseded")

        sdlc = (SKILLS / "github-sdlc-defaults" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("autonomous-ship", sdlc)
        self.assertIn("pr-evidence", sdlc)

        checked_files = [
            ROOT / "rules" / "AGENTS.md",
            ROOT / "README.md",
            ROOT / "templates" / "PROMPT_TEMPLATE.md",
            SKILLS / "agy-kit" / "SKILL.md",
            SKILLS / "autonomous-ship" / "SKILL.md",
            SKILLS / "pr-evidence" / "SKILL.md",
            SKILLS / "github-projects" / "SKILL.md",
            SKILLS / "github-sdlc-defaults" / "SKILL.md",
        ]
        forbidden = (
            "when untracked",
            "Board sync (optional)",
            "Board state (if applicable)",
            "Tracking issue (optional)",
        )
        for path in checked_files:
            content = path.read_text(encoding="utf-8")
            for phrase in forbidden:
                with self.subTest(file=str(path.relative_to(ROOT)), phrase=phrase):
                    self.assertNotIn(phrase, content)

    def test_no_env_context_in_workflow_concurrency_blocks(self) -> None:
        concurrency_re = re.compile(r"^([ \t]*)concurrency:[ \t]*(.*)$")
        env_ctx_re = re.compile(r"\$\{\{\s*env\.")
        workflow_sources = [
            *sorted(SKILLS.rglob("*.md")),
            *sorted(SKILLS.rglob("*.yml")),
            *sorted((ROOT / ".github" / "workflows").glob("*.yml")),
        ]
        for src_path in workflow_sources:
            text = src_path.read_text(encoding="utf-8")
            blocks = FENCED_BLOCK_RE.findall(text) if src_path.suffix == ".md" else [f"```yaml\n{text}\n```"]
            for block_idx, raw_block in enumerate(blocks):
                lines = raw_block.splitlines()[1:]
                if lines and lines[-1].strip().startswith("```"):
                    lines = lines[:-1]
                i = 0
                while i < len(lines):
                    match = concurrency_re.match(lines[i])
                    if not match:
                        i += 1
                        continue
                    base_indent = len(match.group(1).expandtabs(2))
                    block_lines = [lines[i]]
                    j = i + 1
                    while j < len(lines):
                        nxt = lines[j]
                        if not nxt.strip():
                            block_lines.append(nxt)
                            j += 1
                            continue
                        nxt_indent = len(nxt[: len(nxt) - len(nxt.lstrip(" \t"))].expandtabs(2))
                        if nxt_indent <= base_indent:
                            break
                        block_lines.append(nxt)
                        j += 1
                    snippet = "\n".join(block_lines)
                    with self.subTest(source=str(src_path.relative_to(ROOT)), block=block_idx, line=lines[i]):
                        self.assertIsNone(
                            env_ctx_re.search(snippet),
                            f"concurrency block must not reference ${{{{ env.* }}}}: {snippet}",
                        )
                    i = j

    def test_github_sdlc_defaults_auto_release_and_private_badge_rules(self) -> None:
        sdlc = (SKILLS / "github-sdlc-defaults" / "SKILL.md").read_text(encoding="utf-8")
        badges = (SKILLS / "github-sdlc-defaults" / "references" / "readme-badges.md").read_text(encoding="utf-8")
        ref_release = (SKILLS / "github-sdlc-defaults" / "references" / "release.yml").read_text(encoding="utf-8")
        repo_release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

        self.assertEqual(repo_release, ref_release, ".github/workflows/release.yml drifted from references/release.yml")
        self.assertIn("branches:", ref_release)
        self.assertIn("concurrency:", ref_release)
        self.assertIn("cancel-in-progress: false", ref_release)
        self.assertIn("pull-requests: read", ref_release)
        self.assertIn("ignore-for-release", sdlc)
        self.assertIn("dependencies", sdlc)
        self.assertRegex(sdlc, r"(?i)v0\.1\.0")
        self.assertRegex(sdlc, r"(?i)private")
        self.assertRegex(badges, r"(?i)public.*only|omit.*private|private.*omit")

    def test_release_workflow_script_semver_and_idempotency(self) -> None:
        ref_release = (SKILLS / "github-sdlc-defaults" / "references" / "release.yml").read_text(encoding="utf-8")
        script = _extract_release_run_script(ref_release)

        def run_case(
            *,
            github_ref: str,
            github_sha: str,
            tag_name: str,
            tags: list[dict[str, object]],
            pulls: list[dict[str, object]],
            existing_releases: list[str] | None = None,
            commit_message: str = "chore: update",
            compare_status: str = "ahead",
        ) -> list[list[str]]:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                state_file = tmp_dir / "state.json"
                calls_file = tmp_dir / "calls.jsonl"
                state_file.write_text(
                    json.dumps(
                        {
                            "tags": tags,
                            "pulls": pulls,
                            "existing_releases": existing_releases or [],
                            "commit": {"commit": {"message": commit_message}},
                            "compare": {"status": compare_status},
                        }
                    ),
                    encoding="utf-8",
                )
                fake_gh = tmp_dir / "gh"
                fake_gh.write_text(
                    textwrap.dedent(
                        """\
                        #!/usr/bin/env python3
                        import json, os, subprocess, sys
                        state = json.loads(open(os.environ["FAKE_GH_STATE"], encoding="utf-8").read())
                        args = sys.argv[1:]
                        with open(os.environ["FAKE_GH_CALLS"], "a", encoding="utf-8") as fh:
                            fh.write(json.dumps(args) + "\\n")
                        if args[:2] == ["release", "view"]:
                            sys.exit(0 if args[2] in state["existing_releases"] else 1)
                        if args[:2] == ["release", "create"]:
                            sys.exit(0)
                        if args[:1] == ["api"]:
                            jq_expr = None
                            slurp = "--slurp" in args
                            clean = []
                            i = 1
                            while i < len(args):
                                if args[i] == "--jq":
                                    jq_expr = args[i + 1]
                                    i += 2
                                elif args[i] in ("--paginate", "--slurp"):
                                    i += 1
                                else:
                                    clean.append(args[i])
                                    i += 1
                            path_only = clean[0].split("?", 1)[0]
                            if path_only.endswith("/tags"):
                                payload = [state["tags"]] if slurp else state["tags"]
                            elif "/compare/" in path_only:
                                payload = state["compare"]
                            elif path_only.endswith("/pulls"):
                                payload = state["pulls"]
                            else:
                                payload = state["commit"]
                            raw = json.dumps(payload)
                            if jq_expr:
                                out = subprocess.check_output(["jq", "-r", jq_expr], input=raw, text=True)
                                sys.stdout.write(out)
                            else:
                                sys.stdout.write(raw)
                            sys.exit(0)
                        sys.exit(2)
                        """
                    ),
                    encoding="utf-8",
                )
                fake_gh.chmod(fake_gh.stat().st_mode | stat.S_IEXEC)
                env = {
                    **os.environ,
                    "PATH": f"{tmp_dir}:{os.environ['PATH']}",
                    "FAKE_GH_STATE": str(state_file),
                    "FAKE_GH_CALLS": str(calls_file),
                    "GH_TOKEN": "test-token",
                    "GH_REPO": "Ben-Cliff/agy-kit",
                    "GITHUB_REF": github_ref,
                    "GITHUB_SHA": github_sha,
                    "TAG_NAME": tag_name,
                }
                proc = subprocess.run(
                    ["bash", "-euo", "pipefail", "-c", script],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"script failed: {proc.stderr}\n{proc.stdout}")
                if not calls_file.exists():
                    return []
                return [json.loads(line) for line in calls_file.read_text(encoding="utf-8").splitlines()]

        sha = "aaa111"
        # 1. First release on main -> v0.1.0
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "enhancement"}]}],
        )
        creates = [c for c in calls if c[:2] == ["release", "create"]]
        self.assertEqual(creates, [["release", "create", "v0.1.0", "--target", sha, "--title", "v0.1.0", "--generate-notes"]])

        # 2. Patch bump on bug PR -> v0.1.1
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.1.0", "commit": {"sha": "old000"}}],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "bug"}]}],
        )
        creates = [c for c in calls if c[:2] == ["release", "create"]]
        self.assertEqual(creates, [["release", "create", "v0.1.1", "--target", sha, "--title", "v0.1.1", "--generate-notes"]])

        # 3. Minor bump with multi-digit patch (v0.1.10 > v0.1.9) and pre-release ignored -> v0.2.0
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[
                {"name": "v0.1.9", "commit": {"sha": "old009"}},
                {"name": "v0.1.10", "commit": {"sha": "old010"}},
                {"name": "v0.3.0-rc1", "commit": {"sha": "rc001"}},
            ],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "enhancement"}]}],
        )
        creates = [c for c in calls if c[:2] == ["release", "create"]]
        self.assertEqual(creates, [["release", "create", "v0.2.0", "--target", sha, "--title", "v0.2.0", "--generate-notes"]])

        # 4. Merged PR labeled ignore-for-release -> skipped
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.2.0", "commit": {"sha": "old020"}}],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "ignore-for-release"}]}],
        )
        self.assertEqual([c for c in calls if c[:2] == ["release", "create"]], [])

        # 5. Open stacked PR with ignore-for-release does not suppress merged bug PR
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.2.0", "commit": {"sha": "old020"}}],
            pulls=[
                {"merged_at": None, "base": {"ref": "main"}, "merge_commit_sha": None, "labels": [{"name": "ignore-for-release"}]},
                {"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "bug"}]},
            ],
        )
        creates = [c for c in calls if c[:2] == ["release", "create"]]
        self.assertEqual(creates, [["release", "create", "v0.2.1", "--target", sha, "--title", "v0.2.1", "--generate-notes"]])

        # 6. Idempotent re-run when GITHUB_SHA is already tagged OR behind latest SemVer tag -> skipped
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.2.1", "commit": {"sha": sha}}],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": sha, "labels": [{"name": "bug"}]}],
        )
        self.assertEqual([c for c in calls if c[:2] == ["release", "create"]], [])

        calls = run_case(
            github_ref="refs/heads/main",
            github_sha="older001",
            tag_name="main",
            tags=[{"name": "v0.2.1", "commit": {"sha": sha}}],
            pulls=[{"merged_at": "2027-01-01T00:00:00Z", "base": {"ref": "main"}, "merge_commit_sha": "older001", "labels": [{"name": "bug"}]}],
            compare_status="behind",
        )
        self.assertEqual([c for c in calls if c[:2] == ["release", "create"]], [])

        # 7. Manual pre-release and stable tag pushes + manual-tag idempotency
        calls = run_case(
            github_ref="refs/tags/v1.0.0-rc1",
            github_sha=sha,
            tag_name="v1.0.0-rc1",
            tags=[{"name": "v1.0.0-rc1", "commit": {"sha": sha}}],
            pulls=[],
        )
        self.assertEqual(
            [c for c in calls if c[:2] == ["release", "create"]],
            [["release", "create", "v1.0.0-rc1", "--title", "v1.0.0-rc1", "--generate-notes", "--verify-tag", "--prerelease"]],
        )

        calls = run_case(
            github_ref="refs/tags/v1.0.0",
            github_sha=sha,
            tag_name="v1.0.0",
            tags=[{"name": "v1.0.0", "commit": {"sha": sha}}],
            pulls=[],
        )
        self.assertEqual(
            [c for c in calls if c[:2] == ["release", "create"]],
            [["release", "create", "v1.0.0", "--title", "v1.0.0", "--generate-notes", "--verify-tag"]],
        )

        calls = run_case(
            github_ref="refs/tags/v1.0.0",
            github_sha=sha,
            tag_name="v1.0.0",
            tags=[{"name": "v1.0.0", "commit": {"sha": sha}}],
            pulls=[],
            existing_releases=["v1.0.0"],
        )
        self.assertEqual([c for c in calls if c[:2] == ["release", "create"]], [])

        # 8. Fallback without PR labels: fix -> patch, feat(scope) -> minor, [skip release] -> skip
        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.2.0", "commit": {"sha": "old020"}}],
            pulls=[],
            commit_message="fix: direct hotfix\n\nbody",
        )
        self.assertEqual(
            [c for c in calls if c[:2] == ["release", "create"]],
            [["release", "create", "v0.2.1", "--target", sha, "--title", "v0.2.1", "--generate-notes"]],
        )

        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.2.1", "commit": {"sha": "old021"}}],
            pulls=[],
            commit_message="feat(cli)!: breaking enhancement",
        )
        self.assertEqual(
            [c for c in calls if c[:2] == ["release", "create"]],
            [["release", "create", "v0.3.0", "--target", sha, "--title", "v0.3.0", "--generate-notes"]],
        )

        calls = run_case(
            github_ref="refs/heads/main",
            github_sha=sha,
            tag_name="main",
            tags=[{"name": "v0.3.0", "commit": {"sha": "old030"}}],
            pulls=[],
            commit_message="chore: sync docs [skip release]",
        )
        self.assertEqual([c for c in calls if c[:2] == ["release", "create"]], [])

    def test_wif_pool_and_provider_display_name_within_32_chars(self) -> None:
        resource_re = re.compile(
            r'^\s*resource\s+"(google_iam_workload_identity_pool(?:_provider)?)"\s+"([^"]+)"\s*\{',
        )
        display_name_re = re.compile(r'^\s*display_name\s*=\s*"([^"]*)"', re.MULTILINE)
        checked_blocks = 0
        for md_path in sorted(SKILLS.rglob("*.md")):
            text = md_path.read_text(encoding="utf-8")
            for raw_block in FENCED_BLOCK_RE.findall(text):
                lines = raw_block.splitlines()[1:]
                if lines and lines[-1].strip().startswith("```"):
                    lines = lines[:-1]
                i = 0
                while i < len(lines):
                    match = resource_re.match(lines[i])
                    if not match:
                        i += 1
                        continue
                    res_type, res_name = match.group(1), match.group(2)
                    depth = lines[i].count("{") - lines[i].count("}")
                    block_lines = [lines[i]]
                    j = i + 1
                    while j < len(lines) and depth > 0:
                        block_lines.append(lines[j])
                        depth += lines[j].count("{") - lines[j].count("}")
                        j += 1
                    snippet = "\n".join(block_lines)
                    for dn_match in display_name_re.finditer(snippet):
                        checked_blocks += 1
                        display_name = dn_match.group(1)
                        with self.subTest(
                            source=str(md_path.relative_to(ROOT)),
                            resource=f"{res_type}.{res_name}",
                            display_name=display_name,
                        ):
                            self.assertLessEqual(
                                len(display_name),
                                32,
                                f"{res_type}.{res_name} display_name {display_name!r} is {len(display_name)} chars (> 32)",
                            )
                    i = j
        self.assertGreater(checked_blocks, 0, "expected at least one WIF pool/provider display_name in skills/**/*.md")

    def test_staging_workflow_disables_buildkit_attestations_and_reads_status_url(self) -> None:
        staging_ref = (SKILLS / "staging-environment" / "references" / "github-actions-gcp-wif.md").read_text(
            encoding="utf-8"
        )
        docker_build_lines = [line.strip() for line in staging_ref.splitlines() if "docker build " in line]
        self.assertTrue(docker_build_lines, "expected a docker build command in github-actions-gcp-wif.md")
        for line in docker_build_lines:
            self.assertIn("--provenance=false", line)
            self.assertIn("--sbom=false", line)
        self.assertNotIn('st["uri"]', staging_ref)
        self.assertNotIn("st['uri']", staging_ref)
        self.assertIn('st.get("url") or st.get("uri")', staging_ref)
        self.assertRegex(
            staging_ref,
            r"gcloud artifacts docker tags add\b[\s\S]*?--project=\"\$\{GCP_PROJECT_ID\}\"",
        )

    def test_adk_eval_gate_documented_in_verify_this_and_autonomous_ship(self) -> None:
        for skill in ("verify-this", "autonomous-ship"):
            text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=skill):
                self.assertLessEqual(len(text.splitlines()), MAX_SKILL_LINES)
                self.assertIn("adk eval", text)
                self.assertIn("*.evalset.json", text)
                self.assertRegex(text, r"(?i)offline")
                self.assertRegex(text, r"(?i)isolated fixture")


if __name__ == "__main__":
    unittest.main()
