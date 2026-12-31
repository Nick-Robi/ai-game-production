from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import studio_orchestrator as so, vocab_hook, vocab_translator as vt

JUMP = "Our gameplay test passes even when I remove the jump mechanic"
SEED = "Our test bot clears the demo path but fails on a different level seed"
REPLAY = "Deterministic input tape replay"
ORACLE = "Authoritative State Oracle"
COVERAGE = "Spatial & State Exploration Coverage"
TRAJECTORY = "Interaction Trajectory Checkpoints (UniGameBench)"
NEIGHBORS = (
    "A mutant enemy attacks the hero every tick",
    "Our preview trailer only shows the first level",
    "Our test bot passes on demo data but fails on a new database seed",
    "Our checkout tests pass even when I remove the jump link",
    "A gameplay trailer shows the player jumping one tick earlier",
    "My gameplay test passes when the jump mechanic is enabled",
)


class GameplayLanguageTests(unittest.TestCase):
    def test_autonomous_labels(self) -> None:
        entries = [e for e in vt.load_pack_entries(ROOT) if e["subgroup"] == "Autonomous testing"]
        self.assertGreaterEqual(len(entries), 16)
        index = vocab_hook._load_index(ROOT)
        self.assertIsNotNone(index)
        for row in entries:
            with self.subTest(term=row["term"]):
                result = vt.translate(row["term"], root=ROOT, limit=1)
                hits, _ = vocab_hook.match_prompt_fast(row["term"], index, max_hits=1)
                for matches in (hits, result["detected_concepts"]):
                    self.assertEqual([(c["term"], c["roles"]) for c in matches], [(row["term"], row["roles"])])

    def test_gameplay_symptoms(self) -> None:
        index = vocab_hook._load_index(ROOT)
        self.assertIsNotNone(index)
        for prompt, expected in (
            (JUMP, ORACLE),
            ("Our automated gameplay tests still pass when jumping is disabled", ORACLE),
            ("The gameplay test checks the final score but misses a one-tick health drop", ORACLE),
            ("Gameplay mutation testing", ORACLE),
            ("Tick-level gameplay oracle", ORACLE),
            (SEED, COVERAGE),
            ("Our playtest bot wins the tutorial but gets stuck on a new dungeon seed", COVERAGE),
            ("Held-out level seeds", COVERAGE),
            ("Gameplay regression neighbors", TRAJECTORY),
            ("The gameplay test fails when I jump one tick earlier", TRAJECTORY),
            (REPLAY, "Deterministic Input Tape Replay"),
        ):
            with self.subTest(prompt=prompt):
                result = vt.translate(prompt, root=ROOT, limit=5, audience="technical")
                translated = [c["term"] for c in result["detected_concepts"]]
                self.assertEqual(translated[:1], [expected])
                self.assertIn("autonomous_qa_engineer", result["recommended_roles"])
                hits, packs = vocab_hook.match_prompt_fast(prompt, index)
                self.assertEqual([hit["term"] for hit in hits], translated)
                self.assertEqual(packs, result["reference_packs_to_load"])

    def test_ambiguous_and_non_game_neighbors(self) -> None:
        for prompt in NEIGHBORS:
            with self.subTest(prompt=prompt):
                result = vt.translate(prompt, root=ROOT, audience="technical")
                self.assertNotIn("autonomous_qa_engineer", result["recommended_roles"])
                self.assertNotIn("autonomous_qa_engineer", json.dumps(vocab_hook.build_hook_output(prompt)))

    def test_route_skill_query(self) -> None:
        for prompt, owner in (
            (JUMP, "autonomous_qa_engineer"),
            (SEED, "autonomous_qa_engineer"),
            (REPLAY, "engine_harness_engineer"),
        ):
            with self.subTest(prompt=prompt), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(so.main(["route-skill", "--query", prompt, "--format", "json"]), 0)
                self.assertEqual(json.loads(output.getvalue())["owning_roles"], [owner])


class VocabularyHookTests(unittest.TestCase):
    def run_hook(self, payload: bytes) -> tuple[dict[str, Any], int]:
        with io.TextIOWrapper(io.BytesIO(payload), encoding="utf-8") as stream, patch.object(sys, "stdin", stream):
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                self.assertEqual(vocab_hook.main(), 0)
            self.assertEqual(err.getvalue(), "")
            return json.loads(out.getvalue()), stream.buffer.tell()

    def test_invalid_prompts_skip_index(self) -> None:
        with patch.object(vocab_hook, "_load_index_with_path", return_value=(None, None)) as load:
            for prompt in (None, "", " \n\t", False, 42, [REPLAY], {"question": REPLAY}, REPLAY.ljust(8193)):
                with self.subTest(prompt_type=type(prompt)):
                    self.assertEqual(self.run_hook(json.dumps({"prompt": prompt}).encode())[0], {})
                    load.assert_not_called()
            for malformed in (b"", b"{", b"[]", b"null", b"{}", b"\xff"):
                self.assertEqual(self.run_hook(malformed)[0], {})
                load.assert_not_called()

    def test_bounded_input_without_prompt_echo(self) -> None:
        marker = "sample-private-987"
        event = json.dumps({"prompt": (REPLAY + " " + marker).ljust(8192)}).encode()
        valid = event.ljust(65536)
        output, consumed = self.run_hook(valid)
        self.assertEqual(consumed, len(valid))
        hook = output["hookSpecificOutput"]
        self.assertEqual(hook["hookEventName"], "UserPromptSubmit")
        self.assertIn("Deterministic Input Tape Replay", hook["additionalContext"])
        self.assertNotIn(marker, json.dumps(output))
        oversized, consumed = self.run_hook(valid.ljust(196608))
        self.assertLessEqual(consumed, len(valid) + 1)
        self.assertEqual(oversized, {})
        self.assertEqual(self.run_hook(valid + b" ")[0], {})


if __name__ == "__main__":
    unittest.main()
