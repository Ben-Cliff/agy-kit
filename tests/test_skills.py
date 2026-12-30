"""Structural checks for skills/*/SKILL.md (run: python3 -m unittest discover -s tests)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "skills"


class SkillFrontmatterTest(unittest.TestCase):
    def test_every_skill_has_matching_name_and_description(self) -> None:
        skill_files = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(skill_files)
        for path in skill_files:
            with self.subTest(skill=path.parent.name):
                match = re.match(r"---\n(.*?)\n---\n", path.read_text(), re.DOTALL)
                self.assertIsNotNone(match, "missing frontmatter")
                front = match.group(1)
                self.assertRegex(front, rf"(?m)^name: {re.escape(path.parent.name)}$")
                self.assertRegex(front, r"(?m)^description: \S")


if __name__ == "__main__":
    unittest.main()
