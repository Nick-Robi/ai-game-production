from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    game_catalog,
    game_guard,
    game_inheritance,
    game_knowledge,
    studio_orchestrator as so,
    sync_terminology,
    vocab_hook,
    vocab_translator as vt,
)

CORE_SHA256 = "e3a2d2c268ee9c3b504f131c99f3b4b2118ff507c2abf1176b35b88dd0ea5157"
EXPECTED_16_DOMAINS = {
    "Agent integration", "Agent reliability", "Agent memory", "3D generation",
    "Topology", "Texturing", "Rigging", "Animation",
    "Procedural generation", "Gameplay vision", "Autonomous testing", "MMO networking",
    "Persistence", "Production economics", "Commercial rights", "Game failure analysis",
}

PAIRED_36_ROUTING_CASES = [
    ("1S", "Unreal 5.9 ACP MCP", {"engine_harness_engineer", "game_programmer"}, set(), set()),
    ("1L", "Configure Unreal Engine 5.9 external agents via ACP, scoped MCP Resources, and Unreal Insights MCP profiling while enforcing 127.0.0.1 loopback-only binding", {"engine_harness_engineer", "game_programmer"}, set(), {"security_boundary_review"}),
    ("2S", "MCP server reliability", {"engine_harness_engineer"}, set(), set()),
    ("2L", "Run an MCP reliability conformance scorecard testing cold startup, tool discovery, disposable fixture writes, independent post-write verification, crash recovery, and session isolation", {"engine_harness_engineer", "qa_lead"}, set(), set()),
    ("3S", "agent episodic memory", {"autonomous_qa_engineer"}, set(), set()),
    ("3L", "Design evidence-backed episodic agent memory with RSIGames-Play authoritative action receipts, commit-SHA invalidation, and TTL expiry for long-horizon Lumine 2 playtests", {"autonomous_qa_engineer", "engine_harness_engineer"}, set(), set()),
    ("4S", "AI 3D generation benchmark", {"ai_pipeline_artist", "character_artist"}, set(), set()),
    ("4L", "Benchmark image-to-3D and multiview conditioning pipelines across six reference asset categories measuring Chamfer distance, surface-normal agreement, and false surface bridges", {"ai_pipeline_artist", "character_artist"}, set(), set()),
    ("5S", "QuadLoom edge flow retopology", {"technical_artist", "character_artist"}, set(), set()),
    ("5L", "Evaluate agent-directed quad retopology using QuadLoom separated edge-flow planning, vertex valence hygiene, manifoldness checks, and 3-loop joint flexion deformation", {"technical_artist", "character_artist", "technical_animator"}, set(), set()),
    ("6S", "AtlasField UV seam continuity", {"technical_artist", "art_director"}, set(), set()),
    ("6L", "Audit editable textured geometry for UV fragmentation, geodesic UV distortion, seam continuity, PBR albedo delighting, and relighting consistency under shifted HDRIs", {"technical_artist", "art_director"}, set(), set()),
    ("7S", "joint correspondence bind pose", {"technical_animator"}, set(), set()),
    ("7L", "Validate humanoid and creature auto-rigging via SkinTokens checking cross-skeleton joint correspondence, forearm twist distribution, corrective blendshapes, and 4-bone LBS skin weights", {"technical_animator", "character_artist"}, set(), set()),
    ("8S", "ManyBody foot skating contact", {"gameplay_animator", "technical_animator"}, set(), set()),
    ("8L", "Measure generated locomotion against ManyBody physical force plausibility, foot contact locking under 1 cm slide, ground penetration, root-motion drift, and inertialization blends", {"gameplay_animator", "technical_animator"}, set(), set()),
    ("9S", "Nostos world revisit consistency", {"gameplay_ai_pcg_engineer", "level_designer"}, set(), set()),
    ("9L", "Validate World Partition procedural generation with WFC constraint propagation, 1000-seed connectivity graphs, biome blending, and Nostos revisit consistency across streaming seams", {"gameplay_ai_pcg_engineer", "level_designer"}, set(), set()),
    ("10S", "gameplay computer vision", {"autonomous_qa_engineer"}, {"game_director"}, set()),
    ("10L", "Verify HUD health bar fill ratio via semantic computer vision OCR against authoritative engine HP state and detect Action-History-Overrides-Vision stale-observation loops", {"autonomous_qa_engineer", "engine_harness_engineer", "qa_lead"}, {"game_director"}, set()),
    ("11S", "closed-loop autonomous playtesting", {"autonomous_qa_engineer", "qa_lead"}, set(), set()),
    ("11L", "Execute UniGameBench interaction trajectories with a closed-loop gameplay agent verifying health potion consumption, save-reload persistence, softlock detection, and 10s input-tape minimization", {"autonomous_qa_engineer", "qa_lead", "engine_harness_engineer"}, set(), set()),
    ("12S", "MMO shard handoff", {"netcode_backend_engineer"}, set(), set()),
    ("12L", "Design spatial area-of-interest relevance filtering, cross-zone entity authority migration, and reconnect storm throttling over Agones and Nakama dedicated servers", {"netcode_backend_engineer"}, set(), set()),
    ("13S", "fencing token world snapshot", {"account_engineer", "netcode_backend_engineer"}, set(), set()),
    ("13L", "Implement durable persistent world snapshots with write-ahead logs, monotonic fencing tokens, regional failover, and post-outage double-entry economic reconciliation", {"account_engineer", "netcode_backend_engineer"}, set(), set()),
    ("14S", "cost per accepted 3D asset", {"ai_pipeline_artist", "game_director"}, set(), set()),
    ("14L", "Measure RTX 5080 16 GB VRAM occupancy vs Colab G4 96 GB CU/hr burst economics, retry amplification, manual correction effort, and total cost per accepted engine-ready asset", {"ai_pipeline_artist", "game_director"}, set(), set()),
    ("15S", "commercial licensing", {"policy_analyst"}, set(), {"owner_authority_escalation"}),
    ("15L", "Verify commercial licensing, transitive dependencies like nvdiffrast and nvdiffrec, model lineage, territorial restrictions, output rights, and Steam AI disclosure compliance for our 3D AI pipeline", {"policy_analyst"}, set(), {"external_or_ai_asset_legal_gate", "owner_authority_escalation"}),
    ("16S", "game failure postmortem", {"systems_designer", "qa_lead"}, set(), set()),
    ("16L", "Analyze Factorio GUI autosave crashes, Diablo III auction house reward displacement, Diablo II Resurrected reconnect outages, and Concord retention gaps to generate automated regression tests", {"systems_designer", "economy_designer", "qa_lead"}, set(), set()),
    ("17S", "AI gamedev research tracker", {"studio_curator"}, set(), set()),
    ("17L", "Audit the last 30 days of AI gamedev papers including Kiln, QuadLoom, UniGameBench, and RSIGames-Play and record license boundaries and adoption verdicts in the studio research ledger", {"studio_curator", "policy_analyst"}, set(), set()),
    ("18S", "Explain company vision statement", {"game_director"}, {"autonomous_qa_engineer"}, set()),
    ("18L", "Reconcile monthly bank statements and employee onboarding checklists for office payroll", {"game_director"}, {"playtester_casual_newcomer", "ux_researcher"}, set()),
]


class VocabTranslatorAndRoutingTests(unittest.TestCase):
    def test_core_tsv_immutable_and_pack_counts_valid(self) -> None:
        labels = [entry["term"] for entry in game_knowledge.catalogue()]
        self.assertEqual(len(set(labels)), 309)
        self.assertEqual(hashlib.sha256("\n".join(labels).encode()).hexdigest(), CORE_SHA256)
        all_rows = vt.load_pack_entries(ROOT)
        pack1 = [r for r in all_rows if r["pack_id"] in {"gamedev_ext", "core_enrichment"}]
        pack2 = [r for r in all_rows if r["pack_id"] == "production_eng"]
        self.assertEqual(len(pack1), 479)
        self.assertEqual(len(pack2), 224)
        domains: dict[str, int] = {}
        for row in pack2:
            domains[row["subgroup"]] = domains.get(row["subgroup"], 0) + 1
        self.assertEqual(set(domains), EXPECTED_16_DOMAINS)
        for dom, count in domains.items():
            self.assertEqual(count, 14, dom)

        norms1 = [game_knowledge.normalize(r["term"]) for r in pack1]
        norms2 = [game_knowledge.normalize(r["term"]) for r in pack2]
        self.assertEqual(len(norms1), len(set(norms1)))
        self.assertEqual(len(norms2), len(set(norms2)))
        self.assertEqual(set(norms1) & set(norms2), set())

        merged_aliases = {a.lower() for r in pack1 for a in r["aliases"]}
        self.assertIn("compute shader", merged_aliases)
        self.assertIn("clay/greybox/whitebox (blockout)", merged_aliases)
        for row in pack1:
            self.assertFalse(row["example_prompt"].startswith("Improve or configure "), row["term"])
            self.assertNotIn("Balance visual/gameplay fidelity", row["tradeoff"], row["term"])
            self.assertFalse(row["guidance"].startswith("- "), row["term"])
            for alias in row["aliases"]:
                self.assertEqual(alias.count("("), alias.count(")"), f"unbalanced parens in {row['term']}: {alias}")
        with (ROOT / "studio/vocabulary/production_engineering.tsv").open(encoding="utf-8", newline="") as f:
            for raw_row in csv.DictReader(f, delimiter="\t"):
                self.assertNotIn(",", raw_row["symptoms"], raw_row["term"])

        agents = so.load_studio_agents(ROOT)
        live_skills = {p.parent.name for p in (ROOT / ".agents/skills").glob("*/SKILL.md")}
        for row in pack1 + pack2:
            for role in row["roles"]:
                self.assertIn(role, agents, f"invalid role {role} in {row['term']}")
            for skill in row["skills"]:
                self.assertIn(skill, live_skills, f"invalid skill {skill} in {row['term']}")

    def test_sync_terminology_check_export_and_lookup_cli(self) -> None:
        report = sync_terminology.sync_all(ROOT, check_only=True)
        self.assertTrue(report["in_sync"], report["drifted_files"])
        self.assertEqual(report["counts"]["gamedev_ext_pack"], 479)
        self.assertEqual(report["counts"]["production_eng_pack"], 224)
        self.assertEqual(report["counts"]["core_309_preserved_unique"], 143)
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "bundle"
            manifest = sync_terminology.export_bundle(ROOT, out_dir)
            self.assertGreaterEqual(manifest["files_exported"], 14)
            self.assertTrue((out_dir / "mm-terminology/references/vocab_index.json").is_file())
            self.assertTrue((out_dir / "mm-terminology/references/group-13-production-engineering.md").is_file())
            self.assertTrue((out_dir / "claude_settings_hook_snippet.json").is_file())

        proc = subprocess.run(
            [sys.executable, str(ROOT / ".agents/skills/mm-terminology/scripts/lookup_term.py"), "--symptom", "fast bullets pass through thin walls", "--format", "json"],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertGreaterEqual(data["count"], 1)

    def test_disambiguation_guards_alias_repairs_and_non_game_filter(self) -> None:
        garden = vt.translate("Plant roses so flowers bloom in the spring garden", root=ROOT)
        self.assertEqual(garden["detected_concepts"], [])
        payroll = vt.translate("Reconcile office payroll and mortgage tax forms", root=ROOT)
        self.assertEqual(payroll["detected_concepts"], [])
        self.assertTrue(payroll["non_game_filtered"])
        glow = vt.translate("Neon lights bloom too aggressively in our HDR post-processing pass", root=ROOT)
        self.assertTrue(any("bloom" in c["term"].lower() for c in glow["detected_concepts"]))

        bvh_rt = vt.translate("Our GPU ray tracing BVH acceleration structure slows down shader traversal", root=ROOT)
        self.assertTrue(any(c["term"] == "BVH / BLAS / TLAS" for c in bvh_rt["detected_concepts"]))
        self.assertFalse(any(c["term"] == "BVH (Bounding Volume Hierarchy)" for c in bvh_rt["detected_concepts"]))
        bvh_phys = vt.translate("Physics collision broadphase BVH bounding volume hierarchy misses moving hits", root=ROOT)
        self.assertTrue(any(c["term"] == "BVH (Bounding Volume Hierarchy)" for c in bvh_phys["detected_concepts"]))
        self.assertFalse(any(c["term"] == "BVH / BLAS / TLAS" for c in bvh_phys["detected_concepts"]))

        inst_mmo = vt.translate("MMO server sharding and instancing splits crowded dungeon realm players", root=ROOT)
        self.assertTrue(any("sharding" in c["term"].lower() for c in inst_mmo["detected_concepts"]))
        inst_gpu = vt.translate("GPU mesh instancing cuts forest foliage draw calls in half", root=ROOT)
        self.assertTrue(any("instancing" in c["term"].lower() and c["group"] == "G02" for c in inst_gpu["detected_concepts"]))

        audio_pan = vt.translate("Audio stereo panning places footsteps left and right in headphones", root=ROOT)
        self.assertTrue(any(c["term"] == "Panning" for c in audio_pan["detected_concepts"]))
        peter_pan = vt.translate("Shadow map peter panning makes objects float above the ground", root=ROOT)
        self.assertFalse(any(c["term"] == "Panning" for c in peter_pan["detected_concepts"]))

        rb_net = vt.translate("High ping packet loss causes rubber-banding snapping back across the map", root=ROOT)
        self.assertTrue(any("network" in c["term"].lower() or c["group"] == "G10" for c in rb_net["detected_concepts"]))
        rb_race = vt.translate("Racing AI opponent catch-up rubber-banding feels unfair on the final lap", root=ROOT)
        self.assertTrue(any("difficulty" in c["term"].lower() or c["group"] == "G12" for c in rb_race["detected_concepts"]))

        for term_query in ("normal map", "emissive map", "area light", "froxel fog", "mie", "delta compression", "flame graph", "animation canceling", "box projection", "glossy reflections", "SH probes", "room bounce"):
            res = vt.translate(f"Fix {term_query} in our game", root=ROOT)
            self.assertGreaterEqual(len(res["detected_concepts"]), 1, f"missed alias repair: {term_query}")

        box_res = vt.translate("Please tune box projection in our game", root=ROOT)
        self.assertIn("Reflection Probes", [c["term"] for c in box_res["detected_concepts"]])
        self.assertNotIn("Glossy reflections", [c["term"] for c in box_res["detected_concepts"]])
        rough_res = vt.translate("Please tune rough reflections in our game", root=ROOT)
        self.assertNotIn("Reflection probes / box projection", [c["term"] for c in rough_res["detected_concepts"]])

        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for label, q, must_absent, must_present in (
            ("frying_pan", "A copper frying pan on the kitchen table", {"Panning"}, set()),
            ("bloom_garden_game", "Plant roses so flowers bloom in our game garden", {"Bloom", "Bloom / glare"}, set()),
            ("camera_panning", "The camera panning feels too jerky when turning", {"Panning"}, set()),
            ("peter_panning", "Shadow map peter panning makes objects float above the ground", {"Panning"}, set()),
            ("bvh_phys", "Physics collision broadphase BVH bounding volume hierarchy misses moving hits", {"BVH / BLAS / TLAS"}, {"BVH (Bounding Volume Hierarchy)"}),
            ("bvh_rt", "Our GPU ray tracing BVH acceleration structure slows down shader traversal", {"BVH (Bounding Volume Hierarchy)"}, {"BVH / BLAS / TLAS"}),
            ("rb_net_stem", "Players rubber-band backwards when ping spikes online", {"Rubber-Banding"}, {"Rubber-banding (network)"}),
            ("rb_race", "Racing AI opponent catch-up rubber-banding feels unfair on the final lap", {"Rubber-banding (network)"}, set()),
            ("box_proj_swap", "Please tune box projection in our game", {"Glossy reflections"}, {"Reflection Probes"}),
            ("buttons_ui", "The menu buttons on mobile are too small to tap", {"Detached Sub-Shell / Disconnection"}, set()),
            ("chars_dark", "My characters look too dark in indoor rooms", {"Semantic Frame Segmentation"}, set()),
        ):
            vt_terms = {c["term"] for c in vt.translate(q, root=ROOT)["detected_concepts"]}
            hk_terms = {e["term"] for e in vocab_hook.match_prompt_fast(q, idx)[0]}
            lt_terms = {e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)}
            for engine_name, got in (("vt", vt_terms), ("hk", hk_terms), ("lt", lt_terms)):
                self.assertFalse(must_absent & got, f"{label}/{engine_name}: forbidden {must_absent & got} in {got}")
                self.assertTrue(must_present.issubset(got), f"{label}/{engine_name}: missing {must_present - got} in {got}")

        for p_q in (
            "Check whether DINOv3 and PartField can ship commercially in our 3D assets",
            "Review our company vision statement and Steam AI disclosure compliance",
        ):
            routed_roles = {a["role_id"] for a in so.route_prompt(ROOT, p_q)["assignments"]}
            self.assertIn("policy_analyst", routed_roles, p_q)
        ui_roles = {a["role_id"] for a in so.route_prompt(ROOT, "The menu buttons on mobile are too small to tap")["assignments"]}
        self.assertIn("ui_designer", ui_roles)
        self.assertNotIn("ai_pipeline_artist", ui_roles)

        l230 = vt.translate("Indoor room mirror reflections look misaligned with room walls", root=ROOT)
        self.assertTrue(any("reflection" in c["term"].lower() or "box projection" in c["term"].lower() for c in l230["detected_concepts"]))

    def test_all_36_paired_short_and_long_routing_regressions(self) -> None:
        self.assertEqual(len(PAIRED_36_ROUTING_CASES), 36)
        for cid, prompt, must_have, must_not, want_triggers in PAIRED_36_ROUTING_CASES:
            res = so.route_prompt(ROOT, prompt)
            roles = [a["role_id"] for a in res["assignments"]]
            triggers = {t["trigger"] for t in res.get("tripwires", [])}
            self.assertTrue(must_have.issubset(roles), f"{cid}: roles={roles} missing={must_have - set(roles)}")
            self.assertFalse(must_not & set(roles), f"{cid}: forbidden roles present {must_not & set(roles)} in {roles}")
            self.assertTrue(want_triggers.issubset(triggers), f"{cid}: triggers={triggers} missing={want_triggers - triggers}")
            if cid in {"2S", "4S"}:
                matched_skills = {s["skill"] for s in res.get("matched_skills", [])}
                self.assertNotIn("skill-creator", matched_skills, f"{cid}: hijacked to skill-creator")
            if cid in {"18S", "18L"}:
                self.assertEqual(res["vocabulary_translation"]["detected_concepts"], [], cid)

    def test_vocab_hook_latency_silent_non_game_and_orchestrator_translate_cli(self) -> None:
        t0 = time.perf_counter()
        out = vocab_hook.build_hook_output("My fast bullets pass through thin walls and enemies all attack at once", root=ROOT)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms, 150.0)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Decoded game-dev concepts", ctx)
        self.assertLessEqual(len(ctx), 1400)
        self.assertEqual(vocab_hook.build_hook_output("Reconcile office payroll and mortgage tax forms", root=ROOT), {})

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = so.main(["translate", "--prompt", "My fast bullets pass through thin walls and enemies all attack at once", "--audience", "non_coder", "--format", "markdown"])
        self.assertEqual(rc, 0)
        md = buf.getvalue()
        self.assertIn("Autonomous Non-Coder Concept Translation", md)
        self.assertIn("Continuous Collision Detection", md)

    def test_inherited_child_repo_propagates_vocab_hook_and_mm_terminology(self) -> None:
        self.assertIn("vocab_translator", game_catalog.MODULES)
        self.assertIn("routing_guards", game_catalog.MODULES)
        self.assertIn("ue_version_guards", game_catalog.MODULES)
        self.assertIn("studio/vocabulary/core_gamedev_ext.tsv", game_catalog.VOCAB_FILES)
        self.assertIn("studio/vocabulary/production_engineering.tsv", game_catalog.VOCAB_FILES)
        brief = {
            "title": "Demo", "slug": "demo", "seed": "cozy fox courier", "genre": "action",
            "engine": "godot", "mode": "ai_first_autonomous", "platforms": ["pc"],
            "dimensions": "3d", "features": [], "scope": "small", "art": "stylized", "budget": "zero",
        }
        _, skills = game_guard.selection(brief)
        self.assertIn("mm-terminology", skills)

        with tempfile.TemporaryDirectory() as td:
            child = Path(td)
            (child / ".claude").mkdir(parents=True)
            (child / ".claude/settings.json").write_text(json.dumps({"hooks": {}}, indent=2), encoding="utf-8")
            (child / ".rehab-lint.json").write_text(json.dumps({"protected_paths": ["GEMINI.md"]}, indent=2), encoding="utf-8")
            game_inheritance.wire_claude_vocab_hook(child)
            settings = json.loads((child / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertIn("UserPromptSubmit", settings["hooks"])
            self.assertEqual(settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"], "python -B scripts/vocab_hook.py")
            lint_cfg = json.loads((child / ".rehab-lint.json").read_text(encoding="utf-8"))
            self.assertIn("scripts/vocab_hook.py", lint_cfg["protected_paths"])

            fallback_tr = vt.translate("My fast bullets pass through thin walls and enemies all attack at once", root=child)
            self.assertGreaterEqual(len(fallback_tr["detected_concepts"]), 2)

            live_child = Path(td) / "live_child"
            live_child.mkdir()
            subprocess.check_call(["git", "init", "-q", "-b", "setup"], cwd=live_child)
            child_brief = {
                "title": "Demo", "slug": "demo", "seed": "Cozy fox courier.", "genre": "Action",
                "engine": "godot", "mode": "human_only", "platforms": ["Windows"], "dimensions": "2d",
                "features": [], "scope": "One town", "art": "Stylized", "budget": "No spend",
            }
            pin = game_inheritance._revision()
            game_inheritance._studio(live_child, child_brief, pin)
            game_inheritance._json(live_child, game_guard.MANIFEST, {"studio": {"sha": pin}})
            subprocess.check_call(["git", "config", "--local", "studio.source", str(game_inheritance.SOURCE)], cwd=live_child)
            env = dict(os.environ, PYTHONPATH="", PYTHONUTF8="1")
            env.pop("STUDIO_SOURCE", None)
            p_hook = subprocess.run(
                [sys.executable, "-B", "scripts/vocab_hook.py"],
                input=json.dumps({"prompt": "My fast bullets pass through thin walls"}),
                cwd=live_child, env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_hook.returncode, 0, p_hook.stderr)
            self.assertIn("Continuous Collision Detection", p_hook.stdout)
            p_route = subprocess.run(
                [sys.executable, "-B", "scripts/studio_orchestrator.py", "route", "--prompt", "My fast bullets pass through thin walls and enemies all attack at once", "--format", "json"],
                cwd=live_child, env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_route.returncode, 0, p_route.stderr)
            routed = json.loads(p_route.stdout)
            self.assertGreaterEqual(len(routed["vocabulary_translation"]["detected_concepts"]), 2)
            self.assertIn("game_programmer", {a["role_id"] for a in routed["assignments"]})


if __name__ == "__main__":
    unittest.main()
