from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    studio_orchestrator as so,
    sync_terminology,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))

DEFINITIONAL_CARRIERS: tuple[str, ...] = (
    "what is {t}?",
    "What's {t}?",
    "define {t}",
    "explain {t} to me",
    "can you explain {t}",
    "Can you please explain {t}?",
    "Could you explain what {t} is?",
    "Tell me what {t} is",
    "What is meant by {t}?",
    "what does {t} mean",
    "how does {t} work",
    "How does {t} work in Unity?",
    "tell me about {t}",
    "What are {t}?",
    "Can you tell me what {t} means in game dev?",
    "{t}?",
    "I keep hearing about {t}, what is it?",
    "ELI5 {t}",
    "Explain {t} like I'm 5",
    "Quick definition of {t}",
)


def _has_git_ref(ref: str) -> bool:
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0


def _has_git_path(ref: str, path: str) -> bool:
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{ref}:{path}"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0


def _staging_routes(prompts: list[str], *, ref: str = "staging") -> dict[str, list[str]] | None:
    if not _has_git_ref(ref) or _has_git_path(ref, "scripts/vocab_translator.py"):
        return None
    res = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=zip", ref],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        return None
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
    with tempfile.TemporaryDirectory() as td:
        sroot = Path(td)
        with ZipFile(io.BytesIO(res.stdout)) as zf:
            zf.extractall(sroot)
        code = (
            "import json, sys; from pathlib import Path; "
            "from scripts import studio_orchestrator as so; "
            "r = Path('.'); "
            "ps = json.loads(sys.stdin.read()); "
            "out = {p: [a['role_id'] for a in so.route_prompt(r, p)['assignments']] for p in ps}; "
            "print(json.dumps(out))"
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-c", code],
            input=json.dumps(prompts),
            cwd=sroot,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)


class Phase1Round5ClosureTests(unittest.TestCase):
    def test_fresh_narrative_verb_and_signal_staging_diff_zero_owner_displacement(self) -> None:
        self.assertIsNone(_staging_routes(["test"], ref="nonexistent_ref_for_ci_fallback_check"))
        self.assertIsNone(_staging_routes(["test"], ref="HEAD"))
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertEqual(
            vm._context_rule_terms({"water", "layered", "weirdly"}, {"water", "layer", "layered", "weird", "weirdly"}, idx["context_rules"], idx["irregular_lemmas"], has_ctx=False),
            [],
        )

        narrative_prompts: list[str] = (
            FIXTURES["r5_narrative_verb_and_signal_no_hijack"]
            + FIXTURES["r6_story_no_displacement"]
            + FIXTURES["r7_story_no_displacement"]
        )
        nongame_prompts: list[str] = FIXTURES["r6_everyday_nongame_zero_fp"] + FIXTURES["r7_clean_nongame_zero_fp"]
        self.assertGreaterEqual(sum(1 for r in idx["symptom_rules"] if r.get("require_ctx")), 5)
        for rid in ("ctx_colorblind_red_green_apart", "ctx_overbright_bloom_glare", "ctx_texture_tiling_grid", "ctx_anim_snap_no_blend", "ctx_z_fighting_overlap"):
            rule = next(r for r in idx["context_rules"] if r["id"] == rid)
            grps = rule["any_of_groups"]
            for i in range(len(grps)):
                for j in range(i + 1, len(grps)):
                    self.assertEqual(set(grps[i]) & set(grps[j]), set(), f"overlapping groups in {rid}")
        all_baselined = list(dict.fromkeys(narrative_prompts + nongame_prompts))
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in all_baselined:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")

        live_map = _staging_routes(all_baselined)
        if live_map is not None:
            for p in all_baselined:
                self.assertEqual(live_map[p], frozen_map[p], f"frozen staging baseline drifted on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        displacements: list[str] = []
        for prompt in narrative_prompts:
            vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=5)]
            self.assertEqual(vt_terms, [], f"narrative concept hijack on {prompt!r}: {vt_terms}")
            self.assertEqual(hk_terms, [], f"hook narrative hijack on {prompt!r}: {hk_terms}")
            self.assertEqual(lt_terms, [], f"lookup narrative hijack on {prompt!r}: {lt_terms}")
            head_roles = [a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]]
            if head_roles != staging_map[prompt]:
                displacements.append(f"{prompt!r}: head={head_roles} staging={staging_map[prompt]}")
        self.assertEqual(displacements, [], "\n".join(displacements))

        for tech_prompt, want in FIXTURES["r5_positive_tech_counterparts"]:
            got = [c["term"] for c in vt.translate(tech_prompt, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(want, got, f"{tech_prompt!r}: got={got}")

        for gd_prompt, want_list in FIXTURES["r7_gamedev_everyday_nouns_not_filtered"]:
            tr = vt.translate(gd_prompt, root=ROOT, limit=8)
            self.assertFalse(tr["non_game_filtered"], f"real game-dev prompt falsely non-game filtered: {gd_prompt!r}")
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(gd_prompt, idx, max_hits=8)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, gd_prompt, limit=8)]
            self.assertEqual(vt_terms, hk_terms, gd_prompt)
            self.assertEqual(vt_terms, lt_terms, gd_prompt)
            self.assertTrue(set(vt_terms) & set(want_list), f"{gd_prompt!r}: got={vt_terms} want_any={want_list}")

        for neg in FIXTURES["r5_fresh_non_game_zero_fp"] + nongame_prompts:
            tr = vt.translate(neg, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], neg)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(neg, idx, max_hits=5)[0]], [], neg)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, neg, limit=5)], [], neg)
            if neg in staging_map:
                head_roles = [a["role_id"] for a in so.route_prompt(ROOT, neg)["assignments"]]
                if head_roles != staging_map[neg]:
                    self.assertTrue(tr["non_game_filtered"] and head_roles == ["game_director"], f"{neg!r}: head={head_roles} staging={staging_map[neg]}")

    def test_per_group_regression_recall_and_lemma_generalization_all_13_groups(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        r5_prompts = {p for cases in FIXTURES["r5_per_group_regression_recall"].values() for p, _ in cases}
        r6_prompts = {p for cases in FIXTURES["r6_expanded_plain_english_regression"].values() for p, _ in cases}
        self.assertEqual(r5_prompts & r6_prompts, set())
        for corpus_key, min_per_group in (("r5_per_group_regression_recall", 5), ("r6_expanded_plain_english_regression", 6)):
            by_group: dict[str, list[list]] = FIXTURES[corpus_key]
            self.assertEqual(sorted(by_group), [f"G{i:02d}" for i in range(1, 14)])
            for group_code, cases in sorted(by_group.items()):
                self.assertGreaterEqual(len(cases), min_per_group, f"{corpus_key}:{group_code}")
                hits = 0
                misses: list[str] = []
                for prompt, want_list in cases:
                    want = set(want_list)
                    vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=8)["detected_concepts"]]
                    hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=8)[0]]
                    lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=8)]
                    self.assertEqual(vt_terms, hk_terms, prompt)
                    self.assertEqual(vt_terms, lt_terms, prompt)
                    if set(vt_terms) & want:
                        hits += 1
                    else:
                        misses.append(f"{prompt!r} -> got={vt_terms} want={sorted(want)}")
                self.assertEqual(misses, [], f"{corpus_key}:{group_code} recall {hits}/{len(cases)}:\n" + "\n".join(misses))

        hacks_terms = [
            c["term"]
            for c in vt.translate("people are using hacks to get infinite money", root=ROOT, limit=8)["detected_concepts"]
        ]
        self.assertIn("Anti-Cheat (Server-side validation, Kernel-level)", hacks_terms)
        self.assertNotIn("Economy Sinks & Faucets", hacks_terms)

    def test_all_846_entries_definitional_reachability_across_20_carriers(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertEqual(len(idx["entries"]), 846)
        self.assertGreaterEqual(len(DEFINITIONAL_CARRIERS), 16)
        for carrier in DEFINITIONAL_CARRIERS:
            misses: list[str] = []
            for entry in idx["entries"]:
                term = entry["term"]
                got = [e["term"] for e in vm.match_prompt(carrier.format(t=term), idx, limit=8)["entries"]]
                if not got or got[0] != term:
                    misses.append(f"{term!r} -> {got[:3]}")
            self.assertEqual(misses, [], f"Carrier {carrier!r} missed {len(misses)}:\n" + "\n".join(misses[:10]))

    def test_bundle_doc_templates_and_exhaustive_backticked_path_validation(self) -> None:
        with self.assertRaises(ValueError):
            sync_terminology._require_counts({})
        with self.assertRaises(ValueError):
            sync_terminology._require_counts({"core_309_preserved_unique": 143})
        live_counts = vt.build_vocab_index(ROOT)["counts"]
        repo_skill = (ROOT / ".agents/skills/mm-terminology/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(sync_terminology._validate_skill_counts(repo_skill, live_counts), [])
        drifted_counts = {**live_counts, "production_eng_pack": 999}
        self.assertTrue(sync_terminology._validate_skill_counts(repo_skill, drifted_counts))
        drifted_verbatim = {**live_counts, "verbatim_gamedev_total": 999}
        self.assertTrue(sync_terminology._validate_skill_counts(repo_skill, drifted_verbatim))
        missing_verbatim = {k: v for k, v in live_counts.items() if k != "verbatim_gamedev_total"}
        with self.assertRaises(ValueError):
            sync_terminology._require_counts(missing_verbatim)

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            checked = sync_terminology.validate_bundle_doc_paths(bdir)
            self.assertGreaterEqual(len(checked), 18, checked)

            for rel in ("mm-terminology/SKILL.md", "non-coder-translation.md"):
                txt = (bdir / rel).read_text(encoding="utf-8")
                self.assertNotIn(".agents/skills/", txt, rel)
                self.assertNotIn("studio/vocabulary/", txt, rel)
                self.assertNotIn("studio/game_knowledge.tsv", txt, rel)
                self.assertNotIn("studio_orchestrator.py", txt, rel)

            fake_root = Path(td) / "fake_repo"
            (fake_root / ".agents/skills/mm-terminology").mkdir(parents=True)
            (fake_root / ".agents/rules").mkdir(parents=True)
            marker = "Unique shared prose marker for derivation check."
            (fake_root / ".agents/skills/mm-terminology/SKILL.md").write_text(repo_skill + f"\n- {marker}\n", encoding="utf-8")
            derived_skill = sync_terminology._derive_bundle_skill_md(fake_root, live_counts)
            self.assertIn(marker, derived_skill)
            repo_rule = (ROOT / ".agents/rules/non-coder-translation.md").read_text(encoding="utf-8")
            (fake_root / ".agents/rules/non-coder-translation.md").write_text(repo_rule + f"\n- {marker}\n", encoding="utf-8")
            derived_rule = sync_terminology._derive_bundle_rule_md(fake_root)
            self.assertIn(marker, derived_rule)
            (fake_root / ".agents/skills/mm-terminology/SKILL.md").write_text(repo_skill.replace("481 verbatim entries", "999 verbatim entries"), encoding="utf-8")
            bad_sync = sync_terminology.sync_all(fake_root, check_only=False)
            self.assertFalse(bad_sync["in_sync"])
            self.assertIn(".agents/skills/mm-terminology/SKILL.md", bad_sync["drifted_files"])
            self.assertIn(".agents/skills/mm-terminology/SKILL.md", bad_sync["doc_drift_errors"])

            skill_md = bdir / "mm-terminology/SKILL.md"
            original = skill_md.read_text(encoding="utf-8")
            skill_md.write_text(original + "\nBroken ref: `scripts/nonexistent_helper.py`.\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                sync_terminology.validate_bundle_doc_paths(bdir)
            skill_md.write_text(
                original + "\n```bash\npython -B mm-terminology/scripts/missing_cli.py --help\n```\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                sync_terminology.validate_bundle_doc_paths(bdir)
            skill_md.write_text(original, encoding="utf-8")
            sync_terminology.validate_bundle_doc_paths(bdir)

            proc = subprocess.run(
                [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", "ELI5 Bloom", "--format", "json"],
                cwd=str(bdir),
                env=env,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
            data = json.loads(proc.stdout.decode("utf-8"))
            self.assertGreaterEqual(data["count"], 1)
            self.assertEqual(data["entries"][0]["term"], "Bloom")


if __name__ == "__main__":
    unittest.main()
