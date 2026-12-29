import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import vocab_retrieval as app


class Regression(unittest.TestCase):
    def test_stable_synonyms(self):
        class Ordered(frozenset):
            def __new__(cls, values):
                result = super().__new__(cls, values)
                result.values = values
                return result

            def __iter__(self):
                return iter(self.values)

        scores = []
        for order in [("pear", "quill"), ("quill", "pear")]:
            query = [("anchor", frozenset()), ("alpha", Ordered(order)), ("beta", frozenset(["pear"]))]
            scores.append(app._bm25_field(query, ["anchor", "pear", "quill"], dict(anchor=1, pear=1, quill=1), 3))
        self.assertGreater(scores[0], 0)
        self.assertEqual(scores[0], scores[1])
        self.assertEqual(app.tokenize_text("Forward+ Wi-Fi Colour", frozenset(), {}),
                         app.tokenize_text("forward plus wifi color", frozenset(), {}))


if __name__ == "__main__":
    unittest.main()
