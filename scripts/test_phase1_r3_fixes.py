from __future__ import annotations

import csv
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    routing_guards as rg,
    studio_orchestrator as so,
    sync_terminology,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))


class Phase1Round3FixesTests(unittest.TestCase):
    def test_inflected_narrative_and_everyday_alias_no_hijack(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for prompt, expected_roles in FIXTURES["r3_narrative_inflection_no_hijack"]:
            tr = vt.translate(prompt, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], prompt)
            routed = [a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]]
            self.assertEqual(routed, expected_roles, f"{prompt!r}: got={routed}")

        raid_q = "Join the instanced dungeon raid with friends"
        raid_terms = [c["term"] for c in vt.translate(raid_q, root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Sharding / Instancing", raid_terms)
        self.assertNotIn("GPU Instancing", raid_terms)
        raid_roles = {a["role_id"] for a in so.route_prompt(ROOT, raid_q)["assignments"]}
        self.assertIn("netcode_backend_engineer", raid_roles)
        self.assertFalse(raid_roles & {"technical_artist", "game_programmer", "release_engineer"}, raid_roles)

        dots_roles = {a["role_id"] for a in so.route_prompt(ROOT, "Draw red dots on the dungeon map")["assignments"]}
        self.assertNotIn("game_programmer", dots_roles)

        for neg in FIXTURES["r3_fresh_non_game_zero_fp"]:
            self.assertEqual([c["term"] for c in vt.translate(neg, root=ROOT, limit=5)["detected_concepts"]], [], neg)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(neg, idx, max_hits=5)[0]], [], neg)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, neg, limit=5)], [], neg)

        for tech_q, want in (
            ("instanced trees in our game", "GPU Instancing"),
            ("batched draw calls in our game", "Static Batching"),
            ("skinned mesh in our game", "Skinning / Weight Painting"),
            ("streamed levels in our game", "Level Streaming"),
            ("dithered gradient in our game", "Dithering"),
            ("add occlusion cull pass in our game", "Occlusion Culling"),
            ("baked lighting in our game", "Baked GI"),
            ("Use Forward+ rendering in our game", "Forward+ (Tiled Forward)"),
        ):
            got = [c["term"] for c in vt.translate(tech_q, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(want, got, f"{tech_q!r}: got={got}")

    def test_compositional_symptom_coverage_and_misclassification_guards(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for prompt, want_list, absent_list in FIXTURES["r3_compositional_symptom_probes"]:
            want_any = set(want_list)
            must_absent = set(absent_list)
            vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=5)]
            self.assertEqual(vt_terms, hk_terms, prompt)
            self.assertEqual(vt_terms, lt_terms, prompt)
            self.assertTrue(set(vt_terms) & want_any, f"{prompt!r}: got={vt_terms} want_any={sorted(want_any)}")
            self.assertFalse(set(vt_terms) & must_absent, f"{prompt!r}: forbidden={set(vt_terms) & must_absent}")

    def test_g02_and_cross_group_role_discipline_matrix(self) -> None:
        forbidden_by_group: dict[str, set[str]] = {
            "G01": {"release_engineer", "netcode_backend_engineer", "account_engineer", "security_engineer"},
            "G02": {"release_engineer", "netcode_backend_engineer", "account_engineer", "policy_analyst"},
            "G03": {"release_engineer", "netcode_backend_engineer", "account_engineer", "policy_analyst"},
            "G04": {"release_engineer", "netcode_backend_engineer", "account_engineer", "policy_analyst"},
            "G05": {"release_engineer", "netcode_backend_engineer", "account_engineer", "policy_analyst"},
            "G11": {"release_engineer", "technical_artist", "netcode_backend_engineer", "account_engineer"},
        }
        with (ROOT / "studio/vocabulary/core_gamedev_ext.tsv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        g02_rows = [r for r in rows if r["group"] == "G02"]
        self.assertEqual(len(g02_rows), 45)
        for row in rows:
            forb = forbidden_by_group.get(row["group"], set())
            roles = set(row["roles"].split())
            self.assertFalse(roles & forb, f"{row['group']} {row['term']}: {sorted(roles & forb)}")
            if row["group"] == "G02":
                self.assertNotIn("release-engineer", set(row["skills"].split()), row["term"])

        for prompt in FIXTURES["r3_pure_rendering_no_release_eng"]:
            roles = {a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]}
            self.assertNotIn("release_engineer", roles, f"{prompt!r}: got={sorted(roles)}")
        pbr_roles = {a["role_id"] for a in so.route_prompt(ROOT, "Use PBR materials for the knight armor")["assignments"]}
        self.assertNotIn("game_programmer", pbr_roles, pbr_roles)

    def test_reachability_garbage_collection_aoi_single_words_and_subphrases(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        gc_got = [e["term"] for e in vm.match_prompt("help me tune the garbage collection in our game", idx, limit=5)["entries"]]
        self.assertIn("Garbage Collection (GC) Spikes", gc_got)

        aoi_got = [e["term"] for e in vm.match_prompt("how do I tune area of interest in our game", idx, limit=5)["entries"]]
        self.assertIn("Area of Interest (AOI)", aoi_got)
        marker_q = "Add an area of interest marker on the world map"
        self.assertEqual([e["term"] for e in vm.match_prompt(marker_q, idx, limit=5)["entries"]], [])
        self.assertNotIn("netcode_backend_engineer", {a["role_id"] for a in so.route_prompt(ROOT, marker_q)["assignments"]})

        for q, want in FIXTURES["r3_unambiguous_single_word_reachability"]:
            got = [e["term"] for e in vm.match_prompt(q, idx, limit=5)["entries"]]
            self.assertIn(want, got, f"{q!r}: got={got}")

        for sub, parent in FIXTURES["r3_subphrase_reachability"]:
            got = [e["term"] for e in vm.match_prompt(f"how do I tune {sub} in our game", idx, limit=8)["entries"]]
            self.assertIn(parent, got, f"{sub!r} -> {parent!r}: got={got}")

    def test_custom_specialist_vocab_boost_cap_predicate_isolated(self) -> None:
        known = frozenset({"technical_artist", "game_programmer", "environment_artist"})
        sample_tr = {
            "detected_concepts": [
                {"term": "Signed Distance Fields (SDF)", "pack_id": "gamedev_ext", "roles": ["technical_artist", "game_programmer"]}
            ]
        }
        self.assertTrue(
            rg.should_cap_vocab_for_custom_specialist(
                "technical_artist", role_skill_boosts={"shader_toy_specialist": 6}, known_roles=known
            )
        )
        self.assertFalse(
            rg.should_cap_vocab_for_custom_specialist(
                "technical_artist", role_skill_boosts={"shader_toy_specialist": 6, "technical_artist": 4}, known_roles=known
            )
        )
        self.assertFalse(
            rg.should_cap_vocab_for_custom_specialist(
                "technical_artist", role_skill_boosts={"game_programmer": 6}, known_roles=known
            )
        )
        self.assertFalse(
            rg.should_cap_vocab_for_custom_specialist("technical_artist", role_skill_boosts=None, known_roles=known)
        )
        self.assertFalse(
            rg.should_cap_vocab_for_custom_specialist("technical_artist", role_skill_boosts={"shader_toy_specialist": 6}, known_roles=None)
        )

        capped_boost, hits = rg.vocabulary_role_boost(
            "technical_artist",
            sample_tr,
            is_studio_meta=False,
            is_m0_discovery=False,
            role_skill_boosts={"shader_toy_specialist": 6},
            known_roles=known,
        )
        self.assertEqual(capped_boost, rg.CUSTOM_SPECIALIST_VOCAB_CAP)
        self.assertEqual(hits, ["vocab:Signed Distance Fields (SDF)"])

        uncapped_boost, _ = rg.vocabulary_role_boost(
            "technical_artist",
            sample_tr,
            is_studio_meta=False,
            is_m0_discovery=False,
            role_skill_boosts={"game_programmer": 6},
            known_roles=known,
        )
        self.assertEqual(uncapped_boost, 8)
        self.assertEqual(
            rg.vocabulary_role_boost("technical_artist", sample_tr, is_studio_meta=True, is_m0_discovery=False),
            (0, []),
        )

    def test_exported_bundle_docs_use_valid_bundle_paths_and_working_commands(self) -> None:
        forbidden_repo_refs = (
            ".agents/skills/",
            "studio/vocabulary/",
            "studio/game_knowledge.tsv",
            "scripts/studio_orchestrator.py",
            "scripts/sync_terminology.py",
            "scripts/check_repository.py",
            "scripts/release_compliance_pipeline.py",
        )
        path_re = re.compile(r"(?:mm-terminology|vocabulary|scripts)/[A-Za-z0-9_.*?/-]+|claude_settings_hook_snippet\.json")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}

        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            for rel in ("mm-terminology/SKILL.md", "non-coder-translation.md"):
                doc_text = (bdir / rel).read_text(encoding="utf-8")
                for bad in forbidden_repo_refs:
                    self.assertNotIn(bad, doc_text, f"{rel} leaked repo-only ref {bad!r}")
                refs = set(path_re.findall(doc_text))
                self.assertTrue(refs, f"No bundle paths found in {rel}")
                for ref in sorted(refs):
                    if "*" in ref:
                        self.assertTrue(list(bdir.glob(ref)), f"{rel} glob matched nothing: {ref}")
                    else:
                        self.assertTrue((bdir / ref).is_file(), f"{rel} missing target: {ref}")

            skill_text = (bdir / "mm-terminology/SKILL.md").read_text(encoding="utf-8")
            cli_cmds = [ln.strip() for ln in skill_text.splitlines() if ln.strip().startswith("python -B mm-terminology/scripts/lookup_term.py")]
            self.assertGreaterEqual(len(cli_cmds), 4)
            for cmd_str in cli_cmds:
                args = [sys.executable, *shlex.split(cmd_str)[1:]]
                proc = subprocess.run([args[0], "-B", "-I", *args[2:]], cwd=str(bdir), env=env, capture_output=True, check=False)
                self.assertEqual(proc.returncode, 0, f"{cmd_str}: {proc.stderr.decode('utf-8', 'replace')}")
                self.assertTrue(proc.stdout.decode("utf-8").strip(), cmd_str)


if __name__ == "__main__":
    unittest.main()
