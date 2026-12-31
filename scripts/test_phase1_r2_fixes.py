from __future__ import annotations

import csv
import datetime as dt
import json
import os
import py_compile
import shutil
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
    research_tracker as rt,
    studio_orchestrator as so,
    sync_terminology,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

GAMEPLAY_NO_HIJACK_CORPUS: tuple[tuple[str, set[str]], ...] = (
    ("Make the health bar bigger", {"autonomous_qa_engineer"}),
    ("Rebalance the health potion heal amount", {"autonomous_qa_engineer"}),
    ("Add a health potion that restores 50 HP", {"autonomous_qa_engineer"}),
    ("The health bar is hard to read during combat", {"autonomous_qa_engineer"}),
    ("Design a red health bar with a damage trail", {"autonomous_qa_engineer"}),
    ("Make the shop prices fair for the health potion", {"autonomous_qa_engineer"}),
    ("Make the boss health bar split into three phases", {"autonomous_qa_engineer"}),
    ("Add a stamina bar next to the minimap", {"autonomous_qa_engineer"}),
    ("Give the player a mana potion in the starter chest", {"autonomous_qa_engineer"}),
    ("Add a damage number popup when hitting enemies", {"autonomous_qa_engineer"}),
    ("Change the quest tracker font size on the HUD", {"autonomous_qa_engineer", "level_designer"}),
    ("Add a pause menu with resume and quit buttons", {"autonomous_qa_engineer"}),
    ("Design an inventory grid with drag and drop", {"autonomous_qa_engineer"}),
    ("Show a cooldown radial sweep on ability icons", {"autonomous_qa_engineer"}),
    ("Make the tooltip appear faster on hover", {"autonomous_qa_engineer"}),
    ("Add controller button prompts to the dialog box", {"autonomous_qa_engineer", "systems_designer"}),
    ("Redesign the main menu title screen layout", {"autonomous_qa_engineer"}),
    ("Add a crafting recipe list UI panel", {"autonomous_qa_engineer"}),
    ("Make the loot rarity border colors easier to tell apart", {"autonomous_qa_engineer"}),
    ("Inventory UI is confusing", {"level_designer", "autonomous_qa_engineer"}),
    ("Add a pottery kiln to the crafting village", {"studio_curator"}),
    ("Build a blacksmith forge and brick kiln in the town square", {"studio_curator"}),
    ("Players collect a crystal shard to open the gate", {"netcode_backend_engineer", "account_engineer", "security_engineer"}),
    ("Hide five star shards around the forest temple", {"netcode_backend_engineer", "account_engineer", "security_engineer"}),
    ("Add a glass shard trap on the dungeon floor", {"netcode_backend_engineer", "account_engineer", "security_engineer"}),
    ("A closed-loop river level with boats", {"autonomous_qa_engineer"}),
    ("Create a circular closed-loop race track through canyons", {"autonomous_qa_engineer"}),
    ("Players complain about jitter in the camera", {"netcode_backend_engineer", "account_engineer", "security_engineer"}),
    ("Improve the smoothness of the turn animation", {"technical_artist"}),
    ("Add a campfire checkpoint before the boss arena", {"netcode_backend_engineer"}),
    ("The tunnel under the castle collapses behind the player", {"game_programmer", "engine_harness_engineer"}),
    ("Dwarves are tunneling through the granite mountain", {"game_programmer"}),
    ("Add a spike trap on the dungeon floor", {"release_engineer"}),
    ("Add a spooky ghost to the haunted castle", {"technical_artist"}),
    ("Add a wall slide mechanic for the ninja character", {"technical_animator"}),
    ("Build a concord treaty quest between two kingdoms", {"systems_designer"}),
    ("Add an area of interest marker on the world map", {"netcode_backend_engineer"}),
    ("Add thunder rumble sound effects during storms", {"systems_designer", "voice_director", "vfx_artist"}),
    ("Rubber banding in kart racing is unfair", {"netcode_backend_engineer"}),
    ("Check ping latency for the lobby", {"account_engineer", "security_engineer"}),
    ("Design a dungeon room with a locked iron gate", {"autonomous_qa_engineer", "netcode_backend_engineer"}),
    ("Place torches along the cavern corridor", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a secret waterfall cave behind the river", {"autonomous_qa_engineer", "netcode_backend_engineer"}),
    ("Build a wooden bridge over the ravine", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add destructible crates and barrels in the warehouse", {"autonomous_qa_engineer", "studio_curator"}),
    ("Create a snowy mountain village hub area", {"autonomous_qa_engineer", "netcode_backend_engineer"}),
    ("Add a puzzle door triggered by three pressure plates", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a stealth courtyard with patrolling guards", {"autonomous_qa_engineer", "studio_curator"}),
    ("Place climbable vines on the ruin walls", {"autonomous_qa_engineer", "studio_curator"}),
    ("Build a harbor dock with moored fishing boats", {"autonomous_qa_engineer", "studio_curator"}),
    ("Create a dense pine forest clearing with wildflowers", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add an elevator platform connecting upper and lower mines", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a haunted library with moving bookshelves", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make the sprint animation feel faster and leaner", {"autonomous_qa_engineer", "technical_artist"}),
    ("Tune the camera follow distance when riding a horse", {"autonomous_qa_engineer", "netcode_backend_engineer"}),
    ("Add a double jump ability unlocked in chapter two", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make the sword combo feel heavier on the third swing", {"autonomous_qa_engineer", "studio_curator"}),
    ("Adjust dodge roll invincibility window during boss fights", {"autonomous_qa_engineer", "studio_curator"}),
    ("Smooth out the camera zoom when aiming a bow", {"autonomous_qa_engineer", "technical_artist"}),
    ("Make ladder climbing speed slightly faster", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add an idle breathing animation for the shopkeeper", {"autonomous_qa_engineer", "studio_curator"}),
    ("Fix the shoulder twist when raising a shield", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a landing dust puff after high jumps", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make swimming controls feel less sluggish underwater", {"autonomous_qa_engineer", "studio_curator"}),
    ("Tune horse gallop acceleration on grassy hills", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a grappling hook swing across chasms", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make lock-on targeting switch smoothly between enemies", {"autonomous_qa_engineer", "technical_artist"}),
    ("Tune crouch walk speed for stealth sections", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a parry spark effect when timing a block", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make the glider pitch control more responsive", {"autonomous_qa_engineer", "studio_curator"}),
    ("Wolves should act territorial around their den and growl", {"policy_analyst", "studio_curator"}),
    ("Give goblin archers a retreat behavior when players get close", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a dragon boss with breath attack and tail swipe phases", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a merchant NPC who buys monster trophies for gold", {"autonomous_qa_engineer", "studio_curator"}),
    ("Balance weapon upgrade costs from level one to ten", {"autonomous_qa_engineer", "studio_curator"}),
    ("Write tavern rumors hinting at the sunken temple", {"autonomous_qa_engineer", "studio_curator"}),
    ("Create a branching side quest for the missing baker", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a fishing minigame by the village pond", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a skill tree for fire and ice magic", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make rare gems drop more often from elite chests", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a pet dog companion that fetches herbs", {"autonomous_qa_engineer", "studio_curator"}),
    ("Tune enemy spawn wave pacing in arena mode", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a day and night cycle with sleeping villagers", {"autonomous_qa_engineer", "studio_curator"}),
    ("Create a card deckbuilder starter hand of ten cards", {"autonomous_qa_engineer", "studio_curator"}),
    ("Balance stamina drain when blocking heavy attacks", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a cooking system combining mushrooms and berries", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a bounty board with daily monster hunts", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add weather rainstorms that put out campfires", {"autonomous_qa_engineer", "studio_curator"}),
    ("Give the rival racer a cheeky dialogue line before the race", {"autonomous_qa_engineer", "studio_curator"}),
    ("Mix the footstep audio so it sounds better in headphones", {"policy_analyst", "voice_director"}),
    ("Brian wants the potion icons redrawn", {"policy_analyst", "autonomous_qa_engineer"}),
    ("Gabriela needs fresh inventory badges", {"policy_analyst", "autonomous_qa_engineer"}),
    ("Enemies are scraping their swords along the stone wall", {"policy_analyst", "studio_curator"}),
    ("Add warm sunset lighting over the wheat fields", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make the campfire sparks rise higher into the night sky", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add gentle wind sway to the tall grass", {"autonomous_qa_engineer", "studio_curator"}),
    ("Compose a calm flute melody for the hometown", {"voice_director", "studio_curator"}),
    ("Make potion bottles glow softly on dark shelves", {"cinematics_trailer_director", "autonomous_qa_engineer"}),
    ("Give the knight armor scratches and worn edges", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add footprints in fresh snow behind the hero", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make ice spells leave frost crystals on the ground", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add muffled underwater audio when diving", {"voice_director", "studio_curator"}),
    ("Paint a stylized watercolor skybox for the meadow", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add glowing fireflies hovering near the swamp", {"autonomous_qa_engineer", "studio_curator"}),
    ("Make wooden doors creak when slowly pushed open", {"voice_director", "studio_curator"}),
    ("Add a subtle screen vignette when health is low", {"cinematics_trailer_director", "autonomous_qa_engineer"}),
    ("Draw portraits for the four party members", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add lantern light flickering inside the mine shaft", {"autonomous_qa_engineer", "studio_curator"}),
    ("Add a smooth camera pan across the valley vista", {"audio_director", "autonomous_qa_engineer"}),
    ("A copper frying pan weapon for the chef class", {"audio_director", "studio_curator"}),
    ("Add a smooth transition between menu screens", {"technical_artist", "autonomous_qa_engineer"}),
    ("Make the compass icon pulse when near treasure", {"autonomous_qa_engineer", "studio_curator"}),
    ("Design a treasure chest opening animation with golden glow", {"technical_artist", "art_director"}),
    ("Prevent a softlock if the player drops the dungeon key", {"autonomous_qa_engineer"}),
    ("Create a postmortem quest where a detective inspects a haunted manor", {"systems_designer"}),
)

REGRESSION_RECALL_CORPUS: tuple[tuple[str, set[str]], ...] = (
    ("my framerate tanks in the forest", {"Frame Time Budget (e.g., 16.6ms for 60 FPS)", "GPU Instancing", "Occlusion Culling", "Level of Detail (LOD)"}),
    ("characters slide when they walk", {"Foot IK", "Root Motion vs. In-Place Animation", "Inverse Kinematics (IK)"}),
    ("music is too loud over dialogue", {"Sidechain Compression / Ducking"}),
    ("reflections disappear at the screen edge", {"SSR (Screen-Space Reflections)", "Reflection Probes"}),
    ("ragdolls explode", {"Ragdoll Physics", "Constraints & Joints (Hinge, Spring, Fixed, Ball-and-Socket)", "Fixed-Timestep Update (Physics Tick)"}),
    ("the game crashes on startup", {"Crash reporting", "Async / Threaded Asset Loading", "Memory Leaks"}),
    ("make enemies smarter", {"Behavior Trees (BT)", "Utility AI", "Vision Cone"}),
    ("memory leak after an hour of play", {"Memory Leaks"}),
    ("we need a colorblind mode for puzzles", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)"}),
    ("place a reflection probe inside the lobby", {"Reflection Probes"}),
    ("ragdoll behavior on defeated guards", {"Ragdoll Physics"}),
    ("sunlight is leaking through the dungeon walls", {"Lightmaps", "Baked GI", "Shadow Bias"}),
    ("posters on the wall keep flickering against the brick", {"Depth Buffer (Z-Buffer)", "Depth Pre-Pass (Z-Prepass)"}),
    ("the grass texture looks obviously tiled like a grid", {"Texture bombing / anti-tiling", "Detail Map", "Splat Map (Terrain Blending)"}),
    ("the screen is tearing horizontally when I turn fast", {"V-Sync", "G-Sync / FreeSync", "Frame Pacing"}),
    ("there is blurry smearing behind moving foliage", {"TAA (Temporal Anti-Aliasing)", "Velocity / Motion Vector Buffer"}),
    ("animations snap abruptly from run to idle", {"Blend Tree / Blend Space", "Inertialization Blend Transitions"}),
    ("the character is stuck in a T-pose", {"Armature / Rig", "Blend Tree / Blend Space"}),
    ("the game runs twice as fast on 144hz monitors", {"Fixed-Timestep Update (Physics Tick)", "Delta Time (dt)"}),
    ("ram usage keeps climbing the longer you play", {"Memory Leaks", "Object Pooling"}),
    ("stacked crates keep vibrating and flying apart", {"Rigid Body", "Fixed-Timestep Update (Physics Tick)", "Collision Layers & Masks"}),
    ("I keep getting hit behind cover online", {"Hitbox vs. Hurtbox", "Lag Compensation (Hitbox Rewind)"}),
    ("the cave sounds too dry with no echo", {"Reverb Zones"}),
    ("combat music cuts off abruptly when fights end", {"Adaptive / Dynamic Music", "Vertical Remixing (Stems)"}),
    ("UI buttons look stretched when resized", {"Nine-Slice (9-Slice) Scaling", "Responsive Anchoring"}),
    ("German translated text overflows the dialog buttons", {"Localization (i18n / l10n)", "Nine-Slice (9-Slice) Scaling"}),
    ("the boss has a brutal difficulty spike", {"Difficulty Curve", "Pacing (Sawtooth Wave: Tension & Release)"}),
    ("gold armor looks like dull grey plastic", {"Metallic Map", "Physically Based Rendering (PBR)", "Image-Based Lighting (IBL)"}),
    ("players are speedhacking in multiplayer", {"Anti-Cheat (Server-side validation, Kernel-level)", "Authoritative Server"}),
    ("guards keep getting stuck in narrow hallways", {"NavMesh (Navigation Mesh)", "Local Avoidance (RVO / ORCA)"}),
    ("my matte jacket turned shiny like wet latex", {"Smoothness / Glossiness Map", "Roughness Map"}),
    ("the camera sinks behind dungeon walls", {"Camera Collision / Spring Arm", "Camera Damping / Smooth Follow"}),
    ("my cloak keeps poking through my legs", {"Skinning / Weight Painting", "Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)"}),
    ("sound effects keep crackling and distorting", {"Audio Buses / Mixers", "Voice Limiting / Stealing"}),
    ("save data got wiped after a crash", {"Serialization / Deserialization (JSON, Binary, Protobuf)"}),
    ("dark caves are completely black and unreadable", {"Ambient Light", "Global Illumination (GI)", "Tone Mapping (ACES, Filmic, Reinhard, AgX)"}),
    ("subtitles are way too small on my TV", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)", "Visual Hierarchy"}),
    ("the inventory menu feels crowded and messy", {"Visual Hierarchy", "Affordance & Signifiers"}),
    ("players keep getting lost in the dungeon", {"Sightlines", "Onboarding / FTUE (First-Time User Experience)"}),
    ("my melee swings feel weak with no punch", {"Juice", "Hitstop / Impact Freeze", "Screen Shake / Trauma-Based Camera Shake"}),
)

NON_GAME_ZERO_FP_CONTROLS: tuple[str, ...] = (
    "Order AA batteries for the TV remote", "Apply UV sunscreen before the beach",
    "Doctor checked the GI tract scan", "Federal HUD housing voucher office",
    "A copper frying pan on the kitchen table", "Plant roses so flowers bloom in the spring garden",
    "Reconcile office payroll and mortgage tax forms", "Fix my checkout flow on the e-commerce website",
    "Explain company vision statement", "Calculate monthly mortgage amortization schedule",
    "Write an employee onboarding checklist for HR", "Prepare our quarterly tax return receipts",
    "Build a grocery list after running errands", "Please make this better",
    "Flight crew before landing safety briefing", "My car engine keeps stuttering on the highway",
    "My laptop keeps crashing on startup after Windows update", "The restaurant menu is too crowded and confusing",
    "Subtitles on Netflix are way too small on my TV",
    "The photographer used a shallow depth of field for the wedding portrait",
    "Our web browser tab memory usage keeps climbing all day",
    "My WiFi router keeps dropping packets during Zoom calls",
    "The hotel lobby mirror reflections look warped",
    "Our shipping warehouse boxes keep vibrating on the conveyor belt",
)


class Phase1Round2FixesTests(unittest.TestCase):
    def test_all_846_entries_self_reachable_first_and_embedded_siblings_exact(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        entries = idx["entries"]
        self.assertEqual(len(entries), 868)
        failures: list[str] = []
        embed_failures: list[str] = []
        for entry in entries:
            term = entry["term"]
            got = [e["term"] for e in vm.match_prompt(term, idx, limit=8)["entries"]]
            if not got or got[0] != term:
                failures.append(f"{term!r} -> {got[:3]}")
            if term not in {"Jitter", "Panning"}:
                egot = [e["term"] for e in vm.match_prompt(f"explain {term} in our game", idx, limit=8)["entries"]]
                if not egot or egot[0] != term:
                    embed_failures.append(f"{term!r} -> {egot[:3]}")
        self.assertEqual(failures, [], "\n".join(failures[:15]))
        self.assertEqual(embed_failures, [], "\n".join(embed_failures[:15]))

        for sub, want in (
            ("Depth Buffer", "Depth Buffer (Z-Buffer)"), ("Pixel Shader", "Fragment / Pixel Shader"),
            ("Cel Shader", "Toon / Cel Shader"), ("Blend Tree", "Blend Tree / Blend Space"),
            ("Inverse Kinematics", "Inverse Kinematics (IK)"), ("Forward Kinematics", "Forward Kinematics (FK)"),
            ("Morph Targets", "Blend Shapes / Morph Targets"), ("Weight Painting", "Skinning / Weight Painting"),
            ("Splat Map", "Splat Map (Terrain Blending)"), ("Collision Layer", "Collision Layers & Masks"),
            ("Audio Bus", "Audio Buses / Mixers"),
        ):
            got = [e["term"] for e in vm.match_prompt(f"fix {sub} in our game", idx, limit=5)["entries"]]
            self.assertIn(want, got, f"{sub!r}: got={got}")

        for q, expected_first, must_absent in (
            ("fix shadow acne on the terrain", "Shadow Acne", "Peter-Panning"),
            ("fix shadow bias on the terrain", "Shadow Bias", "Peter-Panning"),
            ("fix peter panning on the terrain", "Peter-Panning", "Shadow Acne"),
            ("add occlusion culling to the city", "Occlusion Culling", "Frustum Culling"),
            ("add volumetric fog to the forest", "Volumetric Fog", "Froxel Fog"),
            ("place reflection probes in the hall", "Reflection Probes", "Light Probes"),
        ):
            vt_terms = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
            self.assertEqual(vt_terms, hk_terms, q)
            self.assertEqual(vt_terms, lt_terms, q)
            self.assertTrue(vt_terms and vt_terms[0] == expected_first, f"{q!r}: got={vt_terms}")
            self.assertNotIn(must_absent, vt_terms, f"{q!r}: got={vt_terms}")

        by_term = {e["term"]: e for e in entries}
        by_norm = {vm.normalize(e["term"]): e for e in entries}
        by_ext = {vm.normalize(x): e for e in entries for x in vm.split_extends(e.get("extends_core_term", ""))}
        patterns = vt.load_symptom_patterns(ROOT / "studio/vocabulary/symptom_patterns.json")
        for bucket in ("symptom_rules", "context_rules"):
            for rule in patterns.get(bucket) or ():
                for tname in rule.get("terms") or ():
                    resolved = by_term.get(tname) or by_norm.get(vm.normalize(tname)) or by_ext.get(vm.normalize(tname))
                    self.assertIsNotNone(resolved, f"Unresolved term {tname!r} in {bucket}:{rule.get('id')}")

    def test_112_gameplay_prompts_zero_unintended_specialist_reassignments(self) -> None:
        self.assertGreaterEqual(len(GAMEPLAY_NO_HIJACK_CORPUS), 100)
        hijacks: list[str] = []
        for prompt, forbidden in GAMEPLAY_NO_HIJACK_CORPUS:
            roles = {a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]}
            if overlap := (roles & forbidden):
                hijacks.append(f"{prompt!r}: got={sorted(roles)} forbidden={sorted(overlap)}")
        self.assertEqual(hijacks, [], "\n".join(hijacks[:15]))

        for q, expected_role in (
            ("Verify HUD health bar fill ratio via computer vision OCR", "autonomous_qa_engineer"),
            ("Audit the Kiln 3D research paper license boundary in the ledger", "studio_curator"),
            ("Debug MMO server shard handoff and ping jitter", "netcode_backend_engineer"),
            ("Matte PBR material smoothness inversion in Unity", "technical_artist"),
            ("Run closed-loop autonomous playtesting on the build", "autonomous_qa_engineer"),
        ):
            roles = {a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]}
            self.assertIn(expected_role, roles, f"{q!r}: got={sorted(roles)}")

    def test_inflection_matching_regression_recall_floor_and_zero_non_game_fps(self) -> None:
        for singular, want in (
            ("memory leak", "Memory Leaks"),
            ("colorblind mode", "Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)"),
            ("reflection probe", "Reflection Probes"), ("ragdoll", "Ragdoll Physics"),
            ("fix shadow map artifacts in our game", "Shadow Mapping"),
            ("add occlusion cull pass in our game", "Occlusion Culling"),
            ("dithered gradient in our game", "Dithering"), ("skinned mesh in our game", "Skinning / Weight Painting"),
            ("streamed levels in our game", "Level Streaming"), ("desynced player in our game", "Desync"),
            ("instanced trees in our game", "GPU Instancing"), ("tessellated terrain in our game", "Tessellation Shader"),
            ("serialized save file in our game", "Serialization / Deserialization (JSON, Binary, Protobuf)"),
            ("localized menus in our game", "Localization (i18n / l10n)"), ("raytraced shadows in our game", "Ray Tracing"),
            ("lightmapped room in our game", "Lightmaps"), ("greyboxed level in our game", "Greybox / Whitebox"),
            ("baked lighting in our game", "Baked GI"), ("adjust bone weight in our game", "Skinning / Weight Painting"),
        ):
            got = [c["term"] for c in vt.translate(singular, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(want, got, f"{singular!r}: got={got}")

        misses = [q for q, want_any in REGRESSION_RECALL_CORPUS if not ({c["term"] for c in vt.translate(q, root=ROOT, limit=8)["detected_concepts"]} & want_any)]
        recall = (len(REGRESSION_RECALL_CORPUS) - len(misses)) / len(REGRESSION_RECALL_CORPUS)
        self.assertGreaterEqual(recall, 0.90, f"Regression recall {recall:.1%} below 90%: {misses}")
        for neg in NON_GAME_ZERO_FP_CONTROLS:
            self.assertEqual([c["term"] for c in vt.translate(neg, root=ROOT, limit=5)["detected_concepts"]], [], neg)

    def test_export_bundle_clean_importable_and_resolves_bundle_pack_paths(self) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            source = Path(td) / "source"
            for rel in ("studio/vocabulary", ".agents/skills/mm-terminology"):
                shutil.copytree(ROOT / rel, source / rel, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
            for rel in (
                ".agents/rules/non-coder-translation.md",
                "scripts/vocab_guards.py", "scripts/vocab_retrieval.py", "scripts/vocab_matcher.py", "scripts/vocab_hook.py",
            ):
                (source / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, source / rel)
            lookup = source / ".agents/skills/mm-terminology/scripts/lookup_term.py"
            cache = lookup.parent / "__pycache__/lookup_term.pyc"
            py_compile.compile(str(lookup), cfile=str(cache), doraise=True)
            self.assertTrue(cache.is_file())
            sync_terminology.export_bundle(source, bdir)
            self.assertTrue(cache.is_file())
            self.assertEqual(list(bdir.rglob("__pycache__")) + list(bdir.rglob("*.pyc")), [])
            self.assertFalse((bdir / "scripts/vocab_translator.py").exists())
            for py_file in sorted(bdir.rglob("*.py")):
                code = f"import importlib.util; s = importlib.util.spec_from_file_location('m', {str(py_file)!r}); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)"
                proc = subprocess.run([sys.executable, "-B", "-I", "-c", code], cwd=str(bdir), env=env, capture_output=True, check=False)
                self.assertEqual(proc.returncode, 0, f"{py_file}: {proc.stderr.decode('utf-8', 'replace')}")
            p_hook = subprocess.run([sys.executable, "-B", "-I", str(bdir / "scripts/vocab_hook.py")], input=json.dumps({"prompt": "fast bullets pass through thin walls"}).encode("utf-8"), cwd=str(bdir), env=env, capture_output=True, check=False)
            self.assertEqual(p_hook.returncode, 0, p_hook.stderr.decode("utf-8", "replace"))
            ctx = json.loads(p_hook.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
            load_lines = [ln for ln in ctx.splitlines() if ln.startswith("Load on demand:")]
            self.assertEqual(len(load_lines), 1)
            for rel in [p.strip() for p in load_lines[0].split(":", 1)[1].split(",")]:
                self.assertFalse(rel.startswith(".agents/"), rel)
                self.assertTrue((bdir / rel).is_file(), f"Missing bundle ref: {rel}")
            p_lt = subprocess.run([sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", "fast bullets pass through thin walls", "--format", "json"], cwd=str(bdir), env=env, capture_output=True, check=False)
            self.assertEqual(p_lt.returncode, 0, p_lt.stderr.decode("utf-8", "replace"))
            for item in json.loads(p_lt.stdout.decode("utf-8"))["entries"]:
                self.assertFalse(item["reference_pack"].startswith(".agents/"), item["reference_pack"])
                self.assertTrue((bdir / item["reference_pack"]).is_file(), item["reference_pack"])

    def test_concept_role_hygiene_and_research_ledger_date_bounds(self) -> None:
        with (ROOT / "studio/vocabulary/core_gamedev_ext.tsv").open(encoding="utf-8", newline="") as f:
            by_term = {r["term"]: r["roles"].split() for r in csv.DictReader(f, delimiter="\t")}
        self.assertNotIn("netcode_backend_engineer", by_term["Rubber-Banding"])
        for net_term in ("Ping / RTT (Round-Trip Time)", "Jitter", "Packet Loss", "Tick Rate", "Sharding / Instancing"):
            self.assertNotIn("account_engineer", by_term[net_term], net_term)
            self.assertNotIn("security_engineer", by_term[net_term], net_term)
        self.assertNotIn("netcode_backend_engineer", by_term["Save State / Checkpoints"])
        self.assertNotIn("voice_director", by_term["SFX (Sound Effects)"])
        self.assertNotIn("vfx_artist", by_term["Hitbox vs. Hurtbox"])
        self.assertNotIn("level_designer", by_term["Behavior Trees (BT)"])
        self.assertNotIn("release_engineer", by_term["Singleton"])

        idx_by_term = {e["term"]: e["group"] for e in vt.build_vocab_index(ROOT)["entries"]}
        self.assertEqual(idx_by_term["Rubber-banding (network)"], "G10")
        self.assertEqual(idx_by_term["Deadlock freedom"], "G09")
        self.assertEqual(idx_by_term["Crash reporting"], "G12")

        ui_terms = [c["term"] for c in vt.translate("Inventory UI is confusing", root=ROOT)["detected_concepts"]]
        self.assertNotIn("Sightlines", ui_terms)

        live_audit = rt.audit_research_ledger(ROOT)
        self.assertTrue(live_audit["valid"], live_audit["errors"])

        with tempfile.TemporaryDirectory() as td:
            fr = Path(td)
            (fr / "studio").mkdir()
            for mut, needle in (
                (lambda d: d["entries"][0].__setitem__("published_date", "2027-01-15"), "after audit date"),
                (lambda d: d["entries"][0].__setitem__("published_date", "2026-10-01"), "before research_window.start_date"),
                (lambda d: d.__setitem__("research_window", ["bad"]), "JSON object"),
                (lambda d: d.pop("research_window", None), "JSON object"),
                (lambda d: d["research_window"].__setitem__("last_audited_utc", "2027-05-01T00:00:00Z"), "last_audited_utc"),
                (lambda d: d["research_window"].__setitem__("last_audited_utc", "not-a-date"), "ISO-8601"),
            ):
                doc = json.loads((ROOT / "studio/research_ledger.json").read_text(encoding="utf-8"))
                mut(doc)
                (fr / "studio/research_ledger.json").write_text(json.dumps(doc), encoding="utf-8")
                rep = rt.audit_research_ledger(fr, today=dt.date(2026, 12, 21))
                self.assertFalse(rep["valid"], needle)
                self.assertTrue(any(needle in e for e in rep["errors"]), rep["errors"])

            rep_past_today = rt.audit_research_ledger(ROOT, today=dt.date(2026, 12, 5))
            self.assertFalse(rep_past_today["valid"])
            self.assertTrue(any("after audit date" in e for e in rep_past_today["errors"]), rep_past_today["errors"])


if __name__ == "__main__":
    unittest.main()
