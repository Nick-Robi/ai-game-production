from __future__ import annotations

import copy
import csv
import io
import json
import re
import sys
import unittest
from collections import defaultdict
from contextlib import redirect_stdout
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
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

ADVERSARIAL_PARITY_PROMPTS: tuple[str, ...] = (
    "",
    "   ",
    "instancing",
    "batching",
    "bloom",
    "bvh",
    "panning",
    "vision",
    "rubber banding",
    "level of detail popping",
    "rubber banding opponents in kart racing",
    "My boots keep sliding down steps",
    "Plant roses so flowers bloom in the spring garden",
    "Plant roses so flowers bloom in our game garden",
    "Neon lights bloom too aggressively in our HDR post-processing pass",
    "Bloom glow around magic lanterns looks too intense",
    "Our GPU ray tracing BVH acceleration structure slows down shader traversal",
    "Physics collision broadphase BVH bounding volume hierarchy misses moving hits",
    "MMO server sharding and instancing splits crowded dungeon realm players",
    "GPU mesh instancing cuts forest foliage draw calls in half",
    "Audio stereo panning places footsteps left and right in headphones",
    "The camera panning feels too jerky when turning",
    "Shadow map peter panning makes objects float above the ground",
    "A copper frying pan on the kitchen table",
    "High ping packet loss causes rubber-banding snapping back across the map",
    "Players rubber-band backwards when ping spikes online",
    "Racing AI opponent catch-up rubber-banding feels unfair on the final lap",
    "Explain company vision statement",
    "Define our game vision and creative vision for M0",
    "Use computer vision OCR to check HUD health bar parity",
    "Reconcile office payroll and mortgage tax forms",
    "Fix my checkout flow on the e-commerce website",
    "Fix my checkout flow in the game shop for the cosmetic store",
    "Please tune box projection in our game",
    "Please tune rough reflections in our game",
    "Indoor room mirror reflections look misaligned with room walls",
    "The menu buttons on mobile are too small to tap",
    "My characters look too dark in indoor rooms",
    "the shadows look blocky",
    "the game stutters on steam deck",
    "my npc ai is dumb",
    "make it feel juicy",
    "My fast bullets pass through thin walls and enemies all attack at once",
    "NPCs get stuck in doorways and walk right through each other",
    "Matte sweater looks like wet shiny plastic in Unity",
    "Cliff textures look stretched and smeared on vertical walls",
    "MCP server said 200 OK but the scene never saved on disk",
    "AI 3D character mesh has glued fingers and fused sleeves",
    "Player lost items crossing zones and got duplicated gold on reconnect",
    "Health bar didn't update after drinking a healing potion",
    "Music drowns out character dialogue during cutscenes",
    "Footsteps sound robotic like a machine gun",
    "HUD counters are cut off on my TV and under the phone notch",
    "Game freezes every few seconds when spawning projectiles",
    "Shadows are floating above the ground under shoes",
    "Floor textures look blurry at oblique angles",
    "Trees keep popping in right in front of the player",
    "Jumping feels floaty and unresponsive near cliff edges",
    "Camera clips through walls in narrow corridors",
    "Cape and hair keep clipping through the character shoulders",
    "Jagged shimmering edges on thin fences and hair strands",
    "Colors look washed out and overexposed under noon sunlight",
    "Other players keep teleporting around online",
    "Can't tell where enemy footsteps are coming from in headphones",
    "New players get lost and don't know where to go in the tutorial",
    "Enemies see me and shoot through solid walls",
    "Players have way too much gold and old gear is useless",
    "Frame rate tanks with thousands of trees and props",
    "Save files get corrupted when the game crashes",
    "Fix normal map handedness between Blender and Unreal",
    "Configure emissive map glow without breaking AgX",
    "Add an area light softbox for portrait lighting",
    "Reduce froxel fog ghosting on fast camera turns",
    "Calibrate Rayleigh and Mie scattering in sky atmosphere",
    "Profile CPU spikes with a flame graph",
    "Tune animation canceling windows for dodge rolls",
    "Set up delta compression for multiplayer snapshots",
    "Check SH probes and room bounce in indoor hallways",
    "Enable directional lightmap and lightmap UV padding",
    "Configure cascaded shadow maps with PCF soft filtering",
    "Compare forward rendering vs deferred rendering on mobile TBDR",
    "Optimize draw calls with occlusion culling and frustum culling",
    "Author a toon cel shader with clean stepped shadows",
    "Use triplanar mapping for steep canyon rock surfaces",
    "Enable TAA with contrast adaptive sharpening",
    "Tune depth of field bokeh for cutscene portraits",
    "Validate skeletal mesh skinning weight painting under 4 bones",
    "Author additive animation layers with root motion",
    "Add hitstop impact freeze and trauma camera shake",
    "Configure coyote time and jump buffering for snappy platformer feel",
    "Use swept collision CCD to stop fast bullet tunneling",
    "Bake a NavMesh with RVO local avoidance for crowds",
    "Build a hierarchical state machine and behavior tree for guards",
    "Replace variable timestep physics with fixed-timestep accumulator",
    "Implement object pooling to eliminate garbage collection spikes",
    "Use client-side prediction with server reconciliation and jitter buffer",
    "Add binaural HRTF audio with reverb zones and sidechain ducking",
    "Design diegetic UI with safe area overscan and nine-slice scaling",
    "Balance economy sinks and faucets to prevent power creep",
    "Audit Unreal Engine 5.9 ACP external agents and MCP resources",
    "Run an MCP conformance scorecard with post-write independent state verification",
    "Track episodic agent memory with RSIGames-Play action receipts",
    "Evaluate QuadLoom deformation edge flow and AtlasField UV seams",
    "Measure ManyBody foot contact locking under 1 cm slide",
    "Verify Nostos world revisit consistency across procedural zones",
    "Run transitive commercial license audit blocking nvdiffrast and nvdiffrec",
    "Analyze Diablo III auction house reward loop displacement postmortem",
)

POSITIVE_RECALL_CORPUS: tuple[tuple[str, set[str]], ...] = (
    ("the shadows look blocky", {"Shadow Mapping", "Cascaded Shadow Maps (CSM)", "Percentage-Closer Filtering (PCF)"}),
    ("the game stutters on steam deck", {"Micro-stutter", "Frame Pacing", "Hitches / stutter"}),
    ("my npc ai is dumb", {"Behavior Trees (BT)", "Utility AI", "Vision Cone"}),
    ("make it feel juicy", {"Juice", "Hitstop / Impact Freeze", "Screen Shake / Trauma-Based Camera Shake"}),
    ("fast bullets pass straight through thin walls", {"Swept Collision / Continuous Collision Detection (CCD)", "Tunneling"}),
    ("enemies all attack me at once", {"Token / Slot System (Attack Tokens so enemies don't attack simultaneously)"}),
    ("villagers get stuck in doorways", {"NavMesh (Navigation Mesh)", "Local Avoidance (RVO / ORCA)"}),
    ("matte cloth looks like wet shiny plastic", {"Smoothness / Glossiness Map", "Roughness Map"}),
    ("cliff textures look stretched", {"Triplanar Mapping"}),
    ("mcp server said 200 ok but the scene didn't save", {"Post-Write Independent State Verification", "Action Receipt"}),
    ("ai 3d model has glued fingers", {"False Surface Bridge / Welding Defect"}),
    ("player lost items crossing zones", {"Cross-Zone / Shard Handoff", "Monotonic Fencing Token"}),
    ("health bar didn't update after healing", {"HUD-vs-Authoritative-State Parity", "Health/Resource Bar Fill-Ratio Oracle"}),
    ("music drowns out dialogue in cutscenes", {"Sidechain Compression / Ducking"}),
    ("footsteps sound robotic like a machine gun", {"Pitch & Volume Randomization", "Foley"}),
    ("hud is cut off under the phone notch", {"Safe Area / Overscan", "Responsive Anchoring"}),
    ("freezes every few seconds when spawning", {"Object Pooling", "Garbage Collection (GC) Spikes"}),
    ("shadows are floating under character feet", {"Contact Shadows", "Shadow Bias", "Peter-Panning"}),
    ("floor textures look really blurry", {"Anisotropic Filtering", "Mipmapping"}),
    ("trees keep popping in as I walk", {"Level of Detail (LOD)", "Frustum Culling"}),
    ("jumping feels floaty and unresponsive", {"Coyote Time", "Jump Buffering", "Input-to-photon latency"}),
    ("camera clips through the walls", {"Camera Collision / Spring Arm", "Camera Damping / Smooth Follow"}),
    ("cape keeps clipping through the shoulders", {"Skinning / Weight Painting", "Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)"}),
    ("jagged shimmering edges on thin fences", {"Anti-Aliasing (AA)", "TAA (Temporal Anti-Aliasing)"}),
    ("scene colors look washed out and overexposed", {"Tone Mapping (ACES, Filmic, Reinhard, AgX)", "Global Illumination (GI)"}),
    ("other players keep teleporting online", {"Client-Side Prediction", "Server Reconciliation", "Snapshot Interpolation"}),
    ("can't tell where the sound is coming from", {"Spatial / 3D Audio", "Audio Occlusion & Obstruction"}),
    ("new players get lost and menus look cluttered", {"Visual Hierarchy", "Onboarding / FTUE (First-Time User Experience)", "Sightlines"}),
    ("guards see me through solid walls", {"Line of Sight (LoS)", "Vision Cone"}),
    ("players have way too much gold and old gear is useless", {"Economy Sinks & Faucets", "Power Creep"}),
)

NEGATIVE_NON_GAME_CONTROLS: tuple[str, ...] = (
    "Calculate monthly mortgage amortization schedule",
    "Reconcile monthly bank statements for office payroll",
    "Write an employee onboarding checklist for HR",
    "Prepare our quarterly tax return receipts",
    "Build a grocery list after running errands",
    "Draft a company vision statement for investors",
    "Fix my checkout flow on the e-commerce website",
    "Plant roses so flowers bloom in the spring garden",
    "A copper frying pan on the kitchen table",
    "Flight crew before landing safety briefing",
)


class Phase1ParityAndQualityTests(unittest.TestCase):
    def test_word_boundary_triggers_block_substring_regressions(self) -> None:
        audio = so.route_prompt(ROOT, "Mix the footstep audio so it sounds better in headphones")
        audio_roles = [a["role_id"] for a in audio["assignments"]]
        self.assertIn("audio_director", audio_roles)
        self.assertIn("ux_researcher", audio_roles)
        self.assertNotIn("policy_analyst", audio_roles)
        self.assertNotIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in audio["tripwires"]})

        for name_prompt in ("Brian wants the potion icons redrawn", "Gabriela needs fresh inventory badges"):
            res = so.route_prompt(ROOT, name_prompt)
            self.assertNotIn("policy_analyst", [a["role_id"] for a in res["assignments"]], name_prompt)
            self.assertNotIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in res["tripwires"]}, name_prompt)

        wolves = so.route_prompt(ROOT, "Wolves should act territorial around their den and growl when players approach")
        self.assertNotIn("policy_analyst", [a["role_id"] for a in wolves["assignments"]])
        self.assertNotIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in wolves["tripwires"]})

        for legal_prompt, want_legal_gate in (
            ("Audit Udio and Suno tracks before adding them to our game", False),
            ("Check whether BRIA RMBG 2.0 can be used in our 3D AI pipeline", True),
            ("Verify territorial restrictions and commercial licensing for Hunyuan3D weights", True),
        ):
            res = so.route_prompt(ROOT, legal_prompt)
            self.assertIn("policy_analyst", [a["role_id"] for a in res["assignments"]], legal_prompt)
            if want_legal_gate:
                self.assertIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in res["tripwires"]}, legal_prompt)

    def test_context_aware_non_game_filter_and_explicit_fallback(self) -> None:
        shop_q = "Fix my checkout flow in the game shop for the cosmetic store"
        shop_res = so.route_prompt(ROOT, shop_q)
        self.assertFalse(shop_res["vocabulary_translation"]["non_game_filtered"])
        shop_roles = [a["role_id"] for a in shop_res["assignments"]]
        self.assertIn("systems_designer", shop_roles)
        self.assertNotEqual(shop_roles, ["game_director"])

        ecom_q = "Fix my checkout flow on the e-commerce website"
        ecom_res = so.route_prompt(ROOT, ecom_q)
        self.assertTrue(ecom_res["vocabulary_translation"]["non_game_filtered"])
        self.assertEqual(ecom_res["vocabulary_translation"]["detected_concepts"], [])
        self.assertEqual([a["role_id"] for a in ecom_res["assignments"]], ["game_director"])

        agents = so.load_studio_agents(ROOT)
        roles = ["systems_designer"]
        rationale = {"systems_designer": ["store"]}
        rg.reserve_policy_analyst_slot(
            roles, rationale, [(8, "systems_designer", ["store"])], agents,
            prompt_lower=ecom_q.lower(), is_studio_meta=False, max_roles=6,
        )
        self.assertEqual(roles, ["systems_designer"])
        collapsed = rg.apply_non_game_role_fallback(
            roles, rationale, agents,
            prompt_lower=ecom_q.lower(), is_studio_meta=False, translation={"non_game_filtered": True},
        )
        self.assertTrue(collapsed)
        self.assertEqual(roles, ["game_director"])

    def test_105_adversarial_prompts_exact_ordered_3_engine_parity(self) -> None:
        self.assertGreaterEqual(len(ADVERSARIAL_PARITY_PROMPTS), 100)
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        mismatches: list[str] = []
        for q in ADVERSARIAL_PARITY_PROMPTS:
            vt_res = vt.translate(q, root=ROOT, limit=5)
            vt_terms = [c["term"] for c in vt_res["detected_concepts"]]
            hk_hits, hk_packs = vocab_hook.match_prompt_fast(q, idx, max_hits=5)
            hk_terms = [e["term"] for e in hk_hits]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
            if not (vt_terms == hk_terms == lt_terms) or vt_res["reference_packs_to_load"] != hk_packs:
                mismatches.append(f"{q!r}: vt={vt_terms} hk={hk_terms} lt={lt_terms}")
        self.assertEqual(mismatches, [], "\n".join(mismatches[:10]))
        self.assertEqual([c["term"] for c in vt.translate("instancing", root=ROOT, limit=5)["detected_concepts"]], ["GPU Instancing"])
        self.assertEqual([c["term"] for c in vt.translate("level of detail popping", root=ROOT, limit=5)["detected_concepts"]], ["Level of Detail (LOD)"])
        self.assertEqual([c["term"] for c in vt.translate("rubber banding opponents in kart racing", root=ROOT, limit=5)["detected_concepts"]], ["Rubber-Banding"])

    def test_tsv_quality_lint_caps_duplicates_and_rejects_artifacts(self) -> None:
        ext_path = ROOT / "studio/vocabulary/core_gamedev_ext.tsv"
        pe_path = ROOT / "studio/vocabulary/production_engineering.tsv"
        for p in (ext_path, pe_path):
            for lno, raw_line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                self.assertEqual(raw_line, raw_line.rstrip(" \t"), f"trailing whitespace at {p.name}:{lno}")

        with ext_path.open(encoding="utf-8", newline="") as f:
            ext_rows = list(csv.DictReader(f, delimiter="\t"))
        with pe_path.open(encoding="utf-8", newline="") as f:
            pe_rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(ext_rows), 479)
        self.assertEqual(len(pe_rows), 224)

        for label, rows in (("core_gamedev_ext", ext_rows), ("production_engineering", pe_rows)):
            for col in ("test", "example_prompt", "plain_english", "guidance"):
                ratio = len({r[col] for r in rows}) / len(rows)
                self.assertGreaterEqual(ratio, 0.95, f"{label}.{col} unique ratio too low: {ratio:.3f}")

        alias_owners: dict[str, set[str]] = defaultdict(set)
        for row in ext_rows:
            self.assertFalse(re.match(r"^(?:Apply .+ to address:|Address this using |Diagnose and fix |Improve or configure )", row["example_prompt"]), row["term"])
            self.assertFalse(row["guidance"].rstrip().endswith("-"), row["term"])
            self.assertNotIn(". - ", row["guidance"], row["term"])
            self.assertNotIn("; ", row["symptoms"], row["term"])
            for alias in [a.strip() for a in row["aliases"].split(",") if a.strip()]:
                alias_owners[vm.normalize(alias)].add(f"ext:{row['term']}")
            if row["term"] == "Rubber-Banding":
                self.assertNotIn("online", row["symptoms"].lower())
                self.assertNotIn("snapping backwards", row["symptoms"].lower())
                self.assertNotIn("wcag", row["test"].lower())

        for row in pe_rows:
            self.assertFalse(row["guidance"].rstrip().endswith("-"), row["term"])
            for alias in [a.strip() for a in row["aliases"].split(",") if a.strip()]:
                alias_owners[vm.normalize(alias)].add(f"pe:{row['term']}")

        collisions = {k: sorted(v) for k, v in alias_owners.items() if len(v) > 1}
        self.assertEqual(collisions, {}, f"Cross-row alias collisions: {collisions}")

    def test_data_driven_swapped_core_alias_override(self) -> None:
        patterns = vt.load_symptom_patterns(ROOT / "studio/vocabulary/symptom_patterns.json")
        overrides = patterns.get("swapped_core_alias_overrides") or []
        self.assertGreaterEqual(len(overrides), 2)
        idx = copy.deepcopy(lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json"))
        self.assertEqual(idx.get("swapped_core_alias_overrides"), overrides)
        before = [e["term"] for e in vm.match_prompt("Please tune mipmapping in our game", idx, limit=5)["entries"]]
        self.assertIn("Mipmapping", before)
        idx["swapped_core_alias_overrides"].append({"core_term": "Mipmapping", "suppressed_alias": "mipmapping"})
        after = [e["term"] for e in vm.match_prompt("Please tune mipmapping in our game", idx, limit=5)["entries"]]
        self.assertNotIn("Mipmapping", after)

    def test_plain_english_symptom_recall_corpus_and_non_game_controls(self) -> None:
        hits = 0
        missed: list[str] = []
        for phrase, expected_any in POSITIVE_RECALL_CORPUS:
            got = {c["term"] for c in vt.translate(phrase, root=ROOT, limit=8)["detected_concepts"]}
            if got & expected_any:
                hits += 1
            else:
                missed.append(f"{phrase!r} -> got={sorted(got)} expected_any={sorted(expected_any)}")
        recall = hits / len(POSITIVE_RECALL_CORPUS)
        self.assertGreaterEqual(recall, 0.95, f"Recall {recall:.2%} below 95%: {missed}")
        self.assertEqual(missed, [], f"Missed recall items: {missed}")

        for neg in NEGATIVE_NON_GAME_CONTROLS:
            got = vt.translate(neg, root=ROOT, limit=5)["detected_concepts"]
            self.assertEqual(got, [], f"False positive on non-game control {neg!r}: {[c['term'] for c in got]}")

    def test_translate_audience_technical_differs_from_non_coder(self) -> None:
        q = "My fast bullets pass through thin walls and enemies all attack at once"
        p_nc = vt.translate(q, root=ROOT, audience="cannot_read_code")
        p_tech = vt.translate(q, root=ROOT, audience="technical")
        self.assertEqual(p_nc["delivery_style"], "plain_english_4part_no_code_dump")
        self.assertEqual(p_tech["delivery_style"], "engineering_spec_and_verification_gates")
        self.assertIn("owner_report_sections", p_nc)
        self.assertNotIn("owner_report_sections", p_tech)
        self.assertIn("technical_summary", p_tech)
        self.assertIn("recommended_skills", p_tech)
        self.assertNotIn("technical_summary", p_nc)

        md_nc = vt.format_translation_markdown(p_nc)
        md_tech = vt.format_translation_markdown(p_tech)
        self.assertNotEqual(md_nc, md_tech)
        self.assertIn("# Autonomous Non-Coder Concept Translation", md_nc)
        self.assertIn("Owner Report Structure (4-Part Plain English)", md_nc)
        self.assertIn("# Technical Concept & Specialist Specification", md_tech)
        self.assertIn("## Engineering Specifications & Verification Gates", md_tech)
        self.assertIn("**Bound Skills**", md_tech)

        buf_tech = io.StringIO()
        with redirect_stdout(buf_tech):
            rc = so.main(["translate", "--prompt", q, "--audience", "technical", "--format", "markdown"])
        self.assertEqual(rc, 0)
        self.assertIn("# Technical Concept & Specialist Specification", buf_tech.getvalue())


if __name__ == "__main__":
    unittest.main()
