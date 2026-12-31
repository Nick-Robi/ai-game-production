import re
from pathlib import Path
from unittest import TestCase

from scripts.repository_frontmatter import parse_frontmatter

SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
FIELDS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}


class SkillDescriptors(TestCase):
    def assert_descriptor(self, text: str):
        parsed = parse_frontmatter(text)
        self.assertIsNotNone(parsed)
        fields, _ = parsed
        self.assertEqual(fields.keys() - FIELDS, set())
        description = fields.get("description")
        self.assertIsInstance(description, str)
        self.assertNotRegex(description, r"[<>]")
        if re.search(r":(?:\s|$)", description):
            header = text.partition("\n---")[0]
            self.assertRegex(header, r"""(?m)^['"]?description['"]?:[ \t]*['"|>]""", "Quote colons in descriptions")

    def test_local_skills(self):
        paths = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(skill=path.parent.name):
                self.assert_descriptor(path.read_text(encoding="utf-8"))

    def test_body_example_cannot_quote_a_plain_description(self):
        with self.assertRaisesRegex(AssertionError, "Quote colons"):
            self.assert_descriptor("---\nname: sample\ndescription: Rig: IK\n---\ndescription: 'Rig: IK'\n")

    def test_supported_descriptions_and_metadata(self):
        values = ('"Rig: IK"', "'Rig: IK'", ">-\n  Rig: IK", "|\n  Rig: IK", "https://example.org")
        for value in values:
            with self.subTest(value=value):
                self.assert_descriptor(
                    f"---\nname: sample\ndescription: {value}\nmetadata:\n  argument-hint: '<name>'\n---\n"
                )
