import json
from pathlib import Path
import re
import unittest

from scripts import vocab_hook, vocab_matcher


ROOT = Path(__file__).resolve().parents[1]
VOCABULARY = ROOT / "studio/vocabulary"
CASES = (
    ("UV \u0131ndex", True), ("\u017fpreadsheet", True),
    ("UV \u0131slands", False), ("\u017fhadows", False),
    ("UV index", True), ("spreadsheet", True),
    ("UV islands", False), ("shadows", False),
)


class VocabularyPrefilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((VOCABULARY / "vocab_index.json").read_bytes())
        source = json.loads((VOCABULARY / "symptom_patterns.json").read_bytes())
        cls.patterns = [re.compile(p, re.IGNORECASE) for p in source["negative_non_game_patterns"]]

    def _cases(self):
        for subject, expected in CASES:
            prompt = f"{subject} of Deferred Rendering in my game"
            filtered = any(pattern.search(prompt) for pattern in self.patterns)
            self.assertEqual(filtered, expected, prompt)
            yield prompt, filtered

    def test_full_index_respects_unfiltered_patterns(self):
        for prompt, filtered in self._cases():
            with self.subTest(prompt=prompt):
                result = vocab_matcher.match_prompt(prompt, self.index)
                self.assertEqual(result["non_game_filtered"], filtered)
                self.assertEqual(result["non_game_confidence"], "high" if filtered else "none")
                if filtered:
                    self.assertEqual(result["entries"], [])
                else:
                    self.assertIn("Deferred Rendering", [entry["term"] for entry in result["entries"]])

    def test_hook_respects_unfiltered_patterns(self):
        for prompt, filtered in self._cases():
            with self.subTest(prompt=prompt):
                output = vocab_hook.build_hook_output(prompt, ROOT)
                if filtered:
                    self.assertEqual(output, {})
                else:
                    self.assertIn("- Deferred Rendering [", output["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
