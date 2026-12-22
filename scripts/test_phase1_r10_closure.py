from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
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
    vocab_guards as vg,
    vocab_hook,
    vocab_matcher as vm,
    vocab_retrieval as vr,
    vocab_translator as vt,
)

R10_ZERO_BM25_LEAKS: tuple[str, ...] = (
    "In Safari, our hidden-object game's magnifying glass zooms the wrong spot",
    "Do we need permission to show a real car brand in our racing game",
    "Our match-3 webpage lags on older Chromebooks",
    "The TV picture looks washed out and gray after I changed the settings",
    "My old television flickers with horizontal lines when the vacuum is running",
    "The car radio crackles and cuts out whenever we drive under the bridge",
    "Our company intranet webpage lags in Firefox when the camera feed loads",
    "Write the opening line of the prophecy where the moon bleeds and the stars fall silent.",
    "I watched the torchlight flicker across the ancient walls as the drums echoed below.",
    "I listened as the cold rain poured over the quiet courtyard while distant bells tolled.",
    "Write the closing verse of the ballad where the shattered crown sinks beneath the waves.",
    "Our company webpage hero canvas animation is blurry",
    "The hiking map app on my phone lags when I zoom",
    "Tooltip: a potion that silences your footsteps for a minute.",
    "Lore entry - the frozen bell tolls once for every fallen king.",
    "Codex - the hollow lantern glows pale green whenever restless spirits draw near.",
    "My toaster burns one side of the bread while leaving the other pale",
    "The microwave turntable stops spinning halfway through heating soup",
    "Should the guild tavern serve spiced cider or honey mead in act two?",
    "Can players adopt a stray cat in the harbor village?",
)

R10_LICENSING_POS: tuple[str, ...] = (
    "Can we use our favorite band's song in our launch trailer?",
    "Can we use Pokemon-look creature art on our store page?",
    "Can we sell a game with a Disney-inspired art style?",
    "Can we include the Star Wars theme in our launch trailer?",
    "Can we put a Coca-Cola logo on vending machines in our game?",
    "Can we use a Google Images texture pack in our game?",
    "Can we use a sampled Daft Punk track in our game?",
    "Can we use real stadium photos in our sports game?",
    "Do we need permission to show a real car brand in our racing game",
    "Can we put a Red Bull logo on billboards in our racing game?",
    "Can we use a Nirvana song in our announcement trailer?",
    "Can we include the Empire State Building in our paid city game?",
)

R10_LICENSING_NEG: tuple[str, ...] = (
    "Is it okay to use the same song for both boss fights",
    "Is it okay to use the old song for the final boss fight",
    "Her catchphrase became the trademark of the whole series' fan community",
    "The barista's trademark latte art makes the cafe scene charming",
    "The studio's trademark visual polish makes their games stand out",
    "Is it fine to use a shorter song for the victory screen?",
)

R10_BLIND_78: dict[str, tuple[tuple[str, set[str]], ...]] = {
    "G01": (
        ("The sky changes color instantly between dusk and midnight instead of blending gradually", {"Sky Atmosphere / Rayleigh & Mie Scattering", "Dynamic GI", "Directional Light", "HDRI Skybox"}),
        ("Sunbeams streaming through the dusty cathedral windows don't show up at all", {"God Rays / Crepuscular Rays", "Volumetric Lighting", "Light Shafts"}),
        ("Torchlight inside the dungeon casts razor-sharp shadows that never soften with distance", {"Percentage-Closer Soft Shadows (PCSS)", "Percentage-Closer Filtering (PCF)", "Penumbra"}),
        ("Bright sunlight leaks straight through the closed stone roof into the cellar", {"Lightmaps", "Baked GI", "Shadow Bias"}),
        ("Standing in a lit courtyard feels dark on the shaded side because light doesn't bounce off the walls", {"Global Illumination (GI)", "Bounce Light", "Indirect Lighting"}),
        ("Underwater ruins lack those bright shimmering caustic patterns dancing on the sand", {"Caustics", "Underwater scattering / absorption"}),
    ),
    "G02": (
        ("Every streetlamp we add to the night city makes the game run slower", {"Deferred Rendering", "Forward+ (Tiled Forward)", "Clustered Shading"}),
        ("The image splits with a jagged horizontal tear line whenever I pan the camera rapidly", {"V-Sync", "G-Sync / FreeSync", "Frame Pacing"}),
        ("We want the engine to automatically scale down internal resolution during boss fights to hold 60 fps", {"DLSS / FSR / XeSS (Temporal Upscaling)", "Variable rate shading (VRS)", "Bandwidth-bound / fill-rate-bound"}),
        ("The game hitches for half a second the very first time a new particle explosion spawns", {"Shader precompilation / pipeline cache", "Micro-stutter"}),
        ("Stained glass windows and semi-transparent smoke draw in the wrong order over each other", {"Transparent Pass", "Order-Independent Transparency (OIT)", "Alpha Blending"}),
        ("Rendering ten thousand identical pine trees individually is choking the CPU", {"GPU Instancing", "Draw Calls", "Static Batching"}),
    ),
    "G03": (
        ("The finely tiled marble floor creates weird shimmering wavy rings when walking down the corridor", {"Mipmapping", "Anisotropic Filtering", "Specular aliasing", "Bilinear / Trilinear Filtering"}),
        ("Our retro 2D pixel sprites look smudged and blurry instead of crisp sharp pixels when scaled up", {"Nearest-Neighbor (Point) Filtering", "Pixel Art (Sub-pixel animation, Pixel-perfect scaling)"}),
        ("Rain-soaked cobblestones look dry and chalky instead of wet and reflective", {"Wetness / puddles", "Roughness Map", "Smoothness / Glossiness Map", "SSR (Screen-Space Reflections)"}),
        ("Steep canyon cliffs have horribly stretched and smeared rock textures", {"Triplanar Mapping"}),
        ("We want an animated magic burn effect that disintegrates defeated enemies from the feet up", {"Dissolve Shader", "Opacity / Alpha Mask"}),
        ("Can we pack roughness, metallic, and ambient occlusion into RGB channels of one texture", {"Channel Packing (ORM / RMA)"}),
    ),
    "G04": (
        ("Looking toward the blazing afternoon sun should cast subtle optical rings and streaks across the lens", {"Lens Flare", "Anamorphic Flare"}),
        ("Turning up post-process sharpening creates ugly white ringing halos around dark edges", {"Sharpening (CAS)"}),
        ("The outer corners of the viewport warp outward like a fisheye lens with red-blue fringes", {"Lens distortion", "Chromatic Aberration"}),
        ("Walking out of a dark tunnel into noon sunlight blinds the screen without my eyes adapting", {"Auto-Exposure (Eye Adaptation)", "Exposure"}),
        ("Fast-moving swords leave ghostly blurry trails smeared across the background", {"TAA (Temporal Anti-Aliasing)", "Ghosting", "Motion Blur (Per-Object & Camera)"}),
        ("Dialogue close-ups need the background blurred softly into creamy circular light disks", {"Depth of Field (DoF)", "Bokeh"}),
    ),
    "G05": (
        ("Our main character's face can't smile, frown, or blink smoothly during conversations", {"Blend Shapes / Morph Targets", "Facial FACS / ARKit 52 Rig Contract"}),
        ("When the knight bends his elbow past ninety degrees the arm pinches flat like a crushed straw", {"Skinning / Weight Painting", "Corrective Blendshapes (PSD / RBF)", "Edge Loops"}),
        ("We need the ranger to draw her bow with her upper body while her legs keep sprinting", {"Layered Animation / Avatar Masks", "Additive Animation"}),
        ("Characters' boots slide across stone floors like ice skates while jogging", {"Foot IK", "Foot Skating / Sliding Threshold (<= 1 cm)", "Root Motion vs. In-Place Animation"}),
        ("The wizard's cloak hangs stiff like a wooden plank instead of billowing in the wind", {"Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)"}),
        ("How do we bake crisp bevels from our high-poly sculpt onto a low-poly game barrel", {"High-Poly to Low-Poly Baking", "Cage-Based Normal/AO Baking"}),
    ),
    "G06": (
        ("Jumping right after stepping off a cliff edge feels punishing and drops my input", {"Coyote Time", "Ledge Forgiveness"}),
        ("Melee sword strikes feel weightless with zero freeze frame or impact punch", {"Hitstop / Impact Freeze", "Juice", "Screen Shake / Trauma-Based Camera Shake"}),
        ("The third-person camera passes straight through narrow corridor walls and hides the hero", {"Camera Collision / Spring Arm", "Camera Damping / Smooth Follow"}),
        ("My gamepad analog thumbstick drifts slightly to the left even when I let go", {"Input Deadzone"}),
        ("Pressing jump a fraction of a second before touching the ground gets ignored", {"Jump Buffering", "Input Buffering"}),
        ("The character starts and stops instantly like a stiff robot instead of easing into speed", {"Acceleration / Deceleration Curves"}),
    ),
    "G07": (
        ("Wooden barrels sink straight to the bottom of the river instead of floating on the surface", {"Buoyancy", "Rigid Body"}),
        ("The truck bounces wildly and flips whenever a wheel touches a small rock", {"Rigid Body", "Restitution (Bounciness)", "Torque", "Constraints & Joints (Hinge, Spring, Fixed, Ball-and-Socket)"}),
        ("The school bus in our racing game flips over on the city map", {"Rigid Body", "Restitution (Bounciness)", "Torque", "Constraints & Joints (Hinge, Spring, Fixed, Ball-and-Socket)"}),
        ("Walking into an invisible zone near the gate should automatically trigger the cutscene", {"Trigger Volume", "Overlap Query"}),
        ("A stack of wooden crates keeps vibrating and exploding apart on its own", {"Rigid Body", "Fixed-Timestep Update (Physics Tick)"}),
        ("Stone walls should shatter into realistic fractured chunks when hit by a cannonball", {"Destructible Meshes / Voronoi Fracture"}),
    ),
    "G08": (
        ("Patrolling guards refuse to jump across small gaps or climb ladders to chase the player", {"Off-Mesh Links (Jump/Climb links)", "NavMesh (Navigation Mesh)"}),
        ("AI race cars make stiff jagged turns instead of curving smoothly along racing lines", {"Steering Behaviors (Seek, Flee, Arrive, Wander, Pursue, Evade)", "Obstacle Avoidance"}),
        ("Five hundred RTS zombies pathfinding individually to the base melts the CPU", {"Flow Fields / Vector Fields", "A* (A-Star) Pathfinding"}),
        ("All six bandits rush and strike simultaneously instead of taking turns", {"Token / Slot System (Attack Tokens so enemies don't attack simultaneously)"}),
        ("Guards completely ignore loud sprinting footsteps right behind them", {"Hearing Radius / Spatial Noise Emitter"}),
        ("Enemies keep spotting and shooting me right through solid brick walls", {"Line of Sight (LoS)", "Vision Cone"}),
    ),
    "G09": (
        ("Changing one inventory script breaks four unrelated systems because everything is tightly coupled", {"Event Bus / Pub-Sub", "Observer Pattern", "Dependency Injection"}),
        ("Old player save files break every time we add a new quest field in a patch", {"Forward (v1->vN) & Rollback (N->N-1) Migration", "Serialization / Deserialization (JSON, Binary, Protobuf)"}),
        ("The game takes three minutes to boot up before reaching the main title menu", {"Async / Threaded Asset Loading", "Level Streaming", "Shader precompilation / pipeline cache"}),
        ("Memory usage climbs steadily the longer you play until the game crashes", {"Memory Leaks", "Garbage Collection (GC) Spikes"}),
        ("Game speed runs twice as fast on 144 Hz monitors compared to 60 Hz screens", {"Fixed-Timestep Update (Physics Tick)", "Delta Time (dt)"}),
        ("Spawning and destroying dozens of bullets every second causes regular frame freezes", {"Object Pooling", "Garbage Collection (GC) Spikes"}),
    ),
    "G10": (
        ("Players found a dupe exploit to duplicate rare swords by trading right as they disconnect", {"Duplicate Transaction / Reconnect Idempotency", "Idempotency", "Authoritative Server", "Anti-Cheat (Server-side validation, Kernel-level)"}),
        ("When a player's Wi-Fi drops for five seconds they can't rejoin their ongoing co-op session", {"State Synchronization", "Session Continuity", "Reconnect Storm & Login Queue Throttling"}),
        ("Friends behind strict home routers and firewalls can't connect directly to our peer-to-peer lobby", {"NAT Punchthrough", "Relay Server", "Peer-to-Peer (P2P)"}),
        ("Other players teleport and rubber-band backwards across the arena when ping spikes", {"Client-Side Prediction", "Server Reconciliation", "Snapshot Interpolation", "Rubber-banding (network)"}),
        ("I clearly shot the enemy on my screen behind cover but the server didn't count the hit", {"Lag Compensation (Hitbox Rewind)", "Server Reconciliation"}),
        ("When the player hosting our listen server lobby disconnects everyone else gets kicked out", {"Listen Server", "Dedicated Server"}),
    ),
    "G11": (
        ("Footsteps sound identical whether the player is walking on grass, wood, metal, or gravel", {"Foley", "SFX (Sound Effects)", "Audio Middleware (FMOD, Wwise)"}),
        ("Our looping rain and wind ambience makes an audible click every time the track restarts", {"Ambience / Soundscape", "Audio Middleware (FMOD, Wwise)", "Adaptive / Dynamic Music"}),
        ("We want a smooth forest-to-cave music crossfade when transitioning into dungeons", {"Adaptive / Dynamic Music", "Horizontal Re-sequencing", "Vertical Remixing (Stems)"}),
        ("Loud combat music drowns out character dialogue during dramatic cutscenes", {"Sidechain Compression / Ducking"}),
        ("Gunshots behind thick concrete walls sound just as loud and clear as shots right next to me", {"Audio Occlusion & Obstruction", "Spatial / 3D Audio"}),
        ("Racing cars and sirens need a realistic pitch shift as they whiz past the camera", {"Doppler Effect", "Spatial / 3D Audio"}),
    ),
    "G12": (
        ("The difficulty ramps way too slowly in chapter one then hits an unfair brick wall in chapter three", {"Difficulty Curve", "Pacing (Sawtooth Wave: Tension & Release)", "Risk-Reward Curve"}),
        ("We need a rough black and white sketch of the inventory screen", {"Greybox / Whitebox", "Prototype", "Visual Hierarchy"}),
        ("What certification requirements do Sony, Xbox, and Nintendo check during console submission", {"Pre-Alpha / Alpha / Beta / Gold Master", "Focus states / controller navigation", "Safe Area / Overscan"}),
        ("HUD counters get cropped off under the phone notch and along living room TV edges", {"Safe Area / Overscan", "Responsive Anchoring"}),
        ("Colorblind players can't distinguish red enemy icons from green ally markers on the minimap", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)"}),
        ("Navigating the pause menu with a gamepad D-pad loses focus and gets trapped on empty slots", {"Focus states / controller navigation", "UI Focus-Graph BFS Reachability & Trap Check"}),
    ),
    "G13": (
        ("Our Git repository ballooned to 90 GB and takes forever to clone because of raw 3D models", {"CI Runner & Artifact Retention Economics", "Recovery Checkpoint (VCS/Transaction)", "Asset compression (texture, mesh)"}),
        ("We want nightly automated playtest runs in CI to catch crashes and softlocks automatically", {"Softlock & Progression-Stall Detection", "Endurance Soak Memory/Handle Leak Slope", "Closed-Loop Perception-Action-Verify Cycle"}),
        ("Every code push should automatically diff rendered screenshots to catch visual regressions", {"Perceptual SSIM / PSNR Regression Diff", "Regression gates", "Visual regression testing"}),
        ("Our AI-generated 3D character mesh has fused fingers and welded sleeves", {"False Surface Bridge / Welding Defect"}),
        ("The MCP tool returned 200 OK even though the level changes were never saved to disk", {"Post-Write Independent State Verification", "Action Receipt"}),
        ("Replaying the exact same recorded input tape produces different outcomes across two runs", {"Deterministic Input Tape Replay", "Dual-Run Nondeterminism Flake Separation"}),
    ),
}


class Phase1Round10ClosureTests(unittest.TestCase):
    def test_d1_bm25_precision_and_zero_story_household_licensing_leaks(self) -> None:
        for q in R10_ZERO_BM25_LEAKS:
            tr = vt.translate(q, root=ROOT, limit=5)
            bm = [c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"]
            self.assertEqual(bm, [], f"BM25 leaked on {q!r}: {bm}")

        self.assertFalse(hasattr(vr, "score_entries"))
        self.assertFalse(hasattr(vr, "_domain_coherent"))
        self.assertNotIn("Roughness Map", [c["term"] for c in vt.translate("We need a rough black and white sketch of the inventory screen", root=ROOT, limit=5)["detected_concepts"]])
        self.assertNotIn("Dedicated Server Fleet Autoscaling (Agones)", [c["term"] for c in vt.translate("Every streetlamp we add to the night city makes the game run slower", root=ROOT, limit=5)["detected_concepts"]])
        self.assertNotIn("Amodal Occluded Part Completion", [c["term"] for c in vt.translate("In Safari, our hidden-object game's magnifying glass zooms the wrong spot", root=ROOT, limit=5)["detected_concepts"]])

        for q in (
            "The TV picture looks washed out and gray after I changed the settings",
            "My old television flickers with horizontal lines when the vacuum is running",
            "The car radio crackles and cuts out whenever we drive under the bridge",
            "Our company intranet webpage lags in Firefox when the camera feed loads",
            "Our company webpage hero canvas animation is blurry",
            "The hiking map app on my phone lags when I zoom",
        ):
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertTrue(tr["non_game_filtered"], f"not filtered: {q!r}")
            self.assertEqual(tr["detected_concepts"], [], q)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]], ["game_director"], q)

        for q in (
            "Write the opening line of the prophecy where the moon bleeds and the stars fall silent.",
            "I watched the torchlight flicker across the ancient walls as the drums echoed below.",
            "Tooltip: a potion that silences your footsteps for a minute.",
            "Lore entry - the frozen bell tolls once for every fallen king.",
        ):
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], q)
            self.assertEqual(tr["detected_concepts"], [], f"prose/lore leaked: {q!r}")

    def test_d2_held_out_13_group_recall_and_no_cross_domain_hijacks(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        bm_total = bm_ok = 0
        for gcode, cases in sorted(R10_BLIND_78.items()):
            hits = 0
            for q, want in cases:
                tr = vt.translate(q, root=ROOT, limit=5)
                top3 = tr["detected_concepts"][:3]
                terms = [c["term"] for c in top3]
                self.assertEqual(
                    [c["term"] for c in tr["detected_concepts"]],
                    [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]],
                    q,
                )
                ok = bool(set(terms) & want)
                if any(c["matched"] == "retrieval:bm25" for c in top3):
                    bm_total += 1
                    bm_ok += int(ok)
                hits += int(ok)
            self.assertGreaterEqual(hits, 5, f"{gcode} recall {hits}/6 below bar")
        if bm_total:
            self.assertGreaterEqual(bm_ok / bm_total, 0.90, f"BM25 precision {bm_ok}/{bm_total} < 90%")

        bus_terms = [c["term"] for c in vt.translate("The school bus in our racing game flips over on the city map", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Sprite Sheets", bus_terms)
        self.assertNotIn("Radial Menu", [c["term"] for c in vt.translate("The truck bounces wildly and flips whenever a wheel touches a small rock", root=ROOT, limit=5)["detected_concepts"]])
        self.assertNotIn("Lerp (Linear Interpolation)", [c["term"] for c in vt.translate("We want a smooth forest-to-cave music crossfade when entering dungeons", root=ROOT, limit=5)["detected_concepts"]])

    def test_d3_commercial_ip_recall_and_zero_design_or_trademark_idiom_fps(self) -> None:
        for q in R10_LICENSING_POS:
            self.assertTrue(rg.needs_policy_reserve(q.lower()), f"missed reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertIn("policy_analyst", roles, f"missing policy_analyst on {q!r}: {roles}")
            bm = [c["term"] for c in res["vocabulary_translation"]["detected_concepts"] if c["matched"] == "retrieval:bm25"]
            self.assertEqual(bm, [], f"BM25 leaked on licensing prompt {q!r}: {bm}")

        for q in R10_LICENSING_NEG:
            self.assertFalse(rg.needs_policy_reserve(q.lower()), f"FP reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"FP policy_analyst on {q!r}: {roles}")
            terms = [c["term"] for c in res["vocabulary_translation"]["detected_concepts"]]
            self.assertNotIn("Full-Chain Transitive Licensing Audit", terms, f"ctx_ai_commercial_rights_plain FP on {q!r}")

    def test_d5_detective_story_laundromat_and_n1_code_hygiene_and_parity(self) -> None:
        for q in (
            "The laundromat in the detective story has a washing machine you can walk through",
            "The laundromat area in the detective story has broken lighting",
        ):
            res = so.route_prompt(ROOT, q)
            self.assertFalse(res["vocabulary_translation"]["non_game_filtered"], q)
            self.assertIn("narrative_designer", [a["role_id"] for a in res["assignments"]], q)

        sp = json.loads((ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8"))
        self.assertNotIn("owner_audience_default", sp)
        comm_rule = next(r for r in sp["context_rules"] if r["id"] == "ctx_ai_commercial_rights_plain")
        for adhoc in ("printer", "imperial", "flopped"):
            self.assertNotIn(adhoc, comm_rule.get("exclude_any") or ())
        self.assertIs(vm._plural_stem, vr.plural_stem)
        self.assertIs(vm._verb_stem, vr.verb_stem)
        matcher_src = (ROOT / "scripts/vocab_matcher.py").read_text(encoding="utf-8")
        for dup in ("NO_LEMMA_STRIP", "KEEP_S_ENDINGS", "ES_ENDINGS", "DOUBLE_CONS"):
            self.assertNotIn(dup, matcher_src)

        for rel, cap_lines in (
            ("scripts/vocab_guards.py", 350),
            ("scripts/vocab_retrieval.py", 400),
            ("scripts/vocab_matcher.py", 400),
            ("scripts/routing_guards.py", 250),
        ):
            lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), cap_lines, f"{rel}: {len(lines)} > {cap_lines}")
            self.assertLessEqual(max(len(ln) for ln in lines), 120, f"{rel} exceeded 120 chars")

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        probes = (
            "The truck bounces wildly and flips whenever a wheel touches a small rock",
            "We need a rough black and white sketch of the inventory screen",
            "The barista's trademark latte art makes the cafe scene charming",
            "Lore entry - the frozen bell tolls once for every fallen king.",
            "Our company webpage hero canvas animation is blurry",
            "The laundromat in the detective story has a washing machine you can walk through",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])
            for q in probes:
                vt_t = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
                hk_t = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
                lt_t = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
                so_t = [c["term"] for c in so.route_prompt(ROOT, q)["vocabulary_translation"]["detected_concepts"][:5]]
                proc = subprocess.run(
                    [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", q, "--limit", "5", "--format", "json"],
                    cwd=str(bdir), env=env, capture_output=True, check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
                b_t = [e["term"] for e in json.loads(proc.stdout.decode("utf-8"))["entries"]]
                self.assertEqual(vt_t, hk_t, q)
                self.assertEqual(vt_t, lt_t, q)
                self.assertEqual(vt_t, so_t, q)
                self.assertEqual(vt_t, b_t, q)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])

        prompt = "Every streetlamp we add to the night city makes the game run slower"
        cpu0 = time.process_time()
        for _ in range(11):
            hits, _ = vocab_hook.match_prompt_fast(prompt, idx)
            self.assertIn("Deferred Rendering", [h["term"] for h in hits])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 30.0)
        build_ms: list[float] = []
        cpu0 = time.process_time()
        for _ in range(11):
            t0 = time.perf_counter()
            out = vocab_hook.build_hook_output(prompt, root=ROOT)
            build_ms.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Deferred Rendering", out["hookSpecificOutput"]["additionalContext"])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 75.0)
        self.assertLess(sorted(build_ms)[len(build_ms) // 2], 150.0, sorted(build_ms))
        latencies: list[float] = []
        payload = json.dumps({"prompt": prompt})
        for _ in range(11):
            t0 = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/vocab_hook.py")],
                input=payload, text=True, cwd=str(ROOT), capture_output=True, check=True,
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Deferred Rendering", proc.stdout)
        latencies.sort()
        # WHY(platform): Windows CreateProcess and Defender scans spike cold Python subprocess spawns under CI load.
        sub_limit = 450.0 if sys.platform == "win32" else 150.0
        self.assertLess(latencies[len(latencies) // 2], sub_limit, latencies)


if __name__ == "__main__":
    unittest.main()
