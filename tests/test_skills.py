"""Structural checks for skills/*/SKILL.md (run: python3 -m unittest discover -s tests)."""

from __future__ import annotations

import re
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
MAX_SKILL_LINES = 140
FENCED_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
REL_LINK_RE = re.compile(r"\]\((?!(?:https?|mailto):|#)([^)#\s]+)")
INLINE_PY_RE = re.compile(r"python3 -c '([^']+)'", re.DOTALL)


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
        for md_path in sorted(SKILLS.rglob("*.md")):
            text = md_path.read_text(encoding="utf-8")
            for block_idx, raw_block in enumerate(FENCED_BLOCK_RE.findall(text)):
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
                    with self.subTest(source=str(md_path.relative_to(ROOT)), block=block_idx, line=lines[i]):
                        self.assertIsNone(
                            env_ctx_re.search(snippet),
                            f"concurrency block must not reference ${{{{ env.* }}}}: {snippet}",
                        )
                    i = j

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


if __name__ == "__main__":
    unittest.main()
