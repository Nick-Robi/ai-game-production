from __future__ import annotations

import copy
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "studio/vocabulary/vocab_index.json"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import vocab_matcher as vm


def _row(term, *signals, extends=""):
    return {"term": term, "signals": list(signals), "extends_core_term": extends, "reference_pack": term}


def _hits(prompt, index, limit=8):
    response = vm.match_prompt(prompt, index, limit=limit)
    return [(e["term"], e["matched"]) for e in response["entries"]]


def _all_signals(words, token_stems, rows, lookup):
    return {pos: range(len(signals)) for pos, (_, _, signals) in enumerate(rows)}


def speed_profile(baseline=None, *, rounds=5, stride=211):
    from scripts.test_phase1_r5_closure import DEFINITIONAL_CARRIERS
    from scripts.test_vocab_parity_and_quality import ADVERSARIAL_PARITY_PROMPTS

    index = json.loads(INDEX.read_text(encoding="utf-8"))
    definitions = [
        template.format(t=row["term"])
        for template in DEFINITIONAL_CARRIERS for row in index["entries"][::stride]
    ]
    matchers = [("indexed", vm.match_prompt)]
    if baseline is not None:
        matchers.insert(0, ("baseline", baseline))
    reports = []
    for corpus, prompts in (("definitions", definitions), ("adversarial", ADVERSARIAL_PARITY_PROMPTS)):
        expected = [matchers[0][1](q, index) for q in prompts]
        samples = {name: [] for name, _ in matchers}
        for trial in range(rounds):
            for name, match in (matchers if trial % 2 == 0 else reversed(matchers)):
                start = perf_counter_ns()
                for query, wanted in zip(prompts, expected, strict=True):
                    if match(query, index) != wanted:
                        raise AssertionError(query)
                samples[name].append(round((perf_counter_ns() - start) / (1000 * len(prompts)), 1))
        for name, micros in samples.items():
            reports.append({"corpus": corpus, "queries": len(prompts), "matcher": name,
                            "median_us": median(micros), "samples_us": micros})
    return reports


class VocabularyPerformanceTests(unittest.TestCase):
    def _compare_full_scan(self, index, prompts):
        for n, query in enumerate(prompts):
            with self.subTest(query=query):
                limit = (8, 3, 1, 0)[n % 4]
                with patch.object(vm, "_signal_candidates", _all_signals):
                    expected = vm.match_prompt(query, index, limit=limit)
                self.assertEqual(vm.match_prompt(query, index, limit=limit), expected)

    def test_real_terms_and_symptoms_match_exhaustive_scan(self):
        from scripts.test_vocab_parity_and_quality import ADVERSARIAL_PARITY_PROMPTS

        index = json.loads(INDEX.read_text(encoding="utf-8"))
        prompts = list(ADVERSARIAL_PARITY_PROMPTS)
        for row in index["entries"][::41]:
            prompts.extend((f"What is {row['term']}?", f"please tune {row['signals'][-1]} in the game"))
        self._compare_full_scan(index, prompts)

    def test_stem_and_context_changes_match_exhaustive_scan(self):
        index = {
            "entries": [
                _row("Sparks", "z burst", "sky trails", "3 points", "g", "q", "sky"),
                _row("Physics", "jump pad", "jumping", "boxes", "buses", "tried"),
                _row("Drift", "slide", "trails", "blur", "after running off"),
                _row("Split / Screen"),
            ],
            "verb_inflection_guards": {"contextual_verb_stems": {"jump": ["game"], "try": ["game"]}},
            "game_context_tokens": ["game"],
            "always_clear_acronyms": ["g"],
            "short_context_acronyms": ["q"],
            "signal_context_guards": {"blur": ["screen"]},
        }
        prompts = (
            "z burst", "g", "q", "game q", "blur", "screen blur", "jumping pads in game", "try in game",
            "jump in game", "box", "buses", "bus", "3 point", "after running off", "jump after running off",
            "Please tune the split-screen", "SKY TRAIL", "z bursts and boxes", "fix g and q", "game tries",
        )
        self._compare_full_scan(index, prompts)
        self.assertEqual(_hits("jump in game", index), [("Physics", "jumping")])
        index["verb_inflection_guards"]["contextual_verb_stems"].clear()
        self.assertEqual(_hits("jump in game", index), [])
        self._compare_full_scan(index, prompts)

    def test_impossible_signals_skip_exact_checks_and_repeated_prefix_reads(self):
        checks = []

        class Probe(str):
            def __format__(self, spec):
                checks.append("exact")
                return super().__format__(spec)

            def __getitem__(self, key):
                checks.append("slice")
                return super().__getitem__(key)

            def split(self, *args, **kwargs):
                checks.append("split")
                return super().split(*args, **kwargs)

        decoys = [Probe(f"unused phrase {n}") for n in range(64)]
        index = {"entries": [_row("Fixture", *decoys, "render pass")]}
        self.assertEqual(_hits("render pass", index), [("Fixture", "render pass")])
        self.assertEqual(checks.count("exact"), 0)
        self.assertEqual(checks.count("split"), 0)
        checks.clear()
        self.assertEqual(_hits("render passes", index), [("Fixture", "render pass")])
        self.assertEqual(checks, [])

    def test_one_letter_first_word_survives_exact_and_stem_lookup(self):
        index = {"entries": [_row("Fixture", "z buffer", "3 axis")]}
        for phrase, signal in (("Z-buffer", "z buffer"), ("fix z buffers", "z buffer"), ("3 axis", "3 axis")):
            with self.subTest(phrase=phrase):
                self.assertEqual(_hits(phrase, index), [("Fixture", signal)])
        self.assertEqual(_hits("zoom buffers", index), [])
        self.assertEqual(_hits("buffers", index), [])

    def test_key_and_payload_edits_in_place_and_on_equal_copies(self):
        index = {"entries": [_row("First", "flare"), _row("Second", "flame")]}
        initial = copy.deepcopy(index)
        self.assertEqual(_hits("flare", index), [("First", "flare")])
        self.assertEqual(index, initial)
        other = copy.deepcopy(index)
        other["entries"][0].update(reference_pack="new", roles=["new"])
        response = vm.match_prompt("flare", other)
        self.assertEqual(response["reference_packs_to_load"], ["new"])
        self.assertEqual(response["entries"][0]["roles"], ["new"])
        self.assertIs(response["entries"][0]["signals"], other["entries"][0]["signals"])
        other["entries"].reverse()
        other["entries"][1]["signals"][0] = "spark"
        other["entries"][1]["term"] = "Revised"
        self.assertEqual(_hits("flare", other), [])
        self.assertEqual(_hits("spark", other), [("Revised", "spark")])
        self.assertEqual(_hits("First", other), [])
        self.assertEqual(_hits("Revised", other), [("Revised", "revised")])
        self.assertEqual(_hits("flare", index), [("First", "flare")])

    def test_swapped_aliases_apply_to_own_and_inherited_stems(self):
        row = _row("Lens", "spark", "flare", "soft lights", extends="Glass; Optics")
        swaps = []
        index = {"entries": [row], "swapped_core_alias_overrides": swaps}
        self.assertEqual(_hits("sparks", index), [("Lens", "spark")])
        swaps.append({"core_term": "Lens", "suppressed_alias": "spark"})
        self.assertEqual(_hits("sparks", index), [])
        swaps[0].update(core_term="Optics", suppressed_alias="soft light")
        self.assertEqual(_hits("soft light", index), [])
        self.assertEqual(_hits("soft lights", index), [("Lens", "soft lights")])
        swaps[0]["suppressed_alias"] = "soft lights"
        self.assertEqual(_hits("soft lights", index), [])
        row["extends_core_term"] = "Glass"
        self.assertEqual(_hits("soft lights", index), [("Lens", "soft lights")])

    def test_tied_aliases_and_duplicate_terms_obey_input_order(self):
        a = _row("One", "water", "earth")
        b = _row("ONE", "stone")
        index = {"entries": [a, b]}
        prompt = "earth stone water"
        self.assertEqual(_hits(prompt, index), [("One", "water")])
        a["signals"].reverse()
        self.assertEqual(_hits(prompt, index), [("One", "earth")])
        self.assertEqual(_hits("One", index), [("ONE", "one")])
        index["entries"].reverse()
        self.assertEqual(_hits(prompt, index), [("ONE", "stone")])
        self.assertEqual(_hits("One", index), [("One", "one")])

    def test_ordered_extension_resolution_and_multi_word_terms_without_signals(self):
        first = _row("One Thing", extends="A Core; Common")
        second = _row("Two Things", extends="Common")
        rule = {"id": "probe", "patterns": ["fixture"], "terms": ["Common"]}
        index = {"entries": [first, second], "symptom_rules": [rule]}
        self.assertEqual(_hits("fixture", index), [("One Thing", "symptom:probe")])
        first["extends_core_term"] = "A Core"
        self.assertEqual(_hits("fixture", index), [("Two Things", "symptom:probe")])
        self.assertEqual(_hits("Fix one thing", index), [("One Thing", "one thing")])
        first["term"] = "A Third"
        self.assertEqual(_hits("Fix one thing", index), [])
        self.assertEqual(_hits("Fix a third", index), [("A Third", "a third")])
        index["entries"].append(_row("Common"))
        self.assertEqual(_hits("fixture", index), [("Common", "symptom:probe")])


if __name__ == "__main__":
    if sys.argv[1:] == ["--profile"]:
        print(json.dumps(speed_profile(), indent=2))
    else:
        unittest.main()
