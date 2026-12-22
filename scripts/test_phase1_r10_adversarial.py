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
    vocab_translator as vt,
)

BENIGN_INTERNAL_AND_TRADEMARK_PROMPTS: tuple[str, ...] = (
    "Can we use pixel-style sprites in our 3D game?",
    "Is it okay to use retro-style music for the boss room?",
    "Can we include a noir-inspired detective character?",
    "Can we put a medieval-themed castle in the background?",
    "Can we use a chibi-style hero sprite for our RPG?",
    "Can we use anime-style character art in our tactics game?",
    "Can we use a cel-shaded-looking art style for the overworld?",
    "Are we allowed to put more than 4 dynamic lights on a building in our mobile game?",
    "Should we use a bigger font for our paid game's HUD?",
    "How do we optimize 3D models in our commercial indie game?",
    "Can we switch from sprites to 3D models before our paid release?",
    "What resolution should our trailer be for our paid game?",
    "Can we use a moody synth song in our launch trailer?",
    "Can we use a heavy guitar track in our announcement trailer?",
    "Can we use a quiet piano theme in our teaser trailer?",
    "Can we use the boss battle theme in our launch trailer?",
    "Can we use the final dungeon music in our reveal trailer?",
    "Can we put a glowing neon logo on signs in our cyberpunk city?",
    "Can we put a rival faction emblem on walls in the dungeon?",
    "Can we put a wooden tavern logo on buildings in the village?",
    "Our studio's trademark cozy vibe is a safe bet for Steam",
    "Can we check if her trademark laugh plays too often?",
    "Her trademark spinning kick makes the boss fight safe to read",
    "The detective's trademark search animation feels sluggish",
    "Slow-motion parries and neon rain are the trademarks of our combat style",
    "The villain's trademark sneer isn't showing up on the portrait",
    "Is it okay to use the same font for both dialogue and inventory screens?",
    "Players aren't allowed to climb onto the building roof during the stealth mission",
    "Can we use a synthwave-inspired soundtrack we composed in-house?",
    "Can we keep the low-poly aesthetic for our paid Steam release?",
    "Can we use the Frost Dragon model in level 3?",
    "Can we include the Shadow Knight character in our RPG?",
    "Can we put a Dark Elf costume in the shop?",
    "Can we use the Fire Temple theme in act two?",
    "Can we use a Victorian-style castle in our gothic RPG?",
    "Can we use a Halloween-themed skin for the winter event?",
    "Can we use a Norse-inspired weapon in our action game?",
    "Can we use Unity models in our mobile game?",
    "Can we use the Ember Spire theme in act three?",
    "Can we use the Glimmerfall logo we designed on the loading screen",
    "Can we sample a synth riff we recorded in-house?",
)

FRESH_THIRD_PARTY_IP_PROMPTS: tuple[str, ...] = (
    "Can we put the Halo theme in our lobby?",
    "Can we use a Taylor Swift song in our ending credits?",
    "Can we use a BMW M3 model in our street racing game?",
    "Can we put an IKEA sign in the mall level?",
    "Can we put a McDonald's logo on the fast food restaurant in our city map?",
    "Can we use a Beatles song in our credits?",
    "Can we model the Statue of Liberty for our New York level?",
    "Can we use a Lego-style minifigure character in our paid game?",
    "Can we use a Minecraft-inspired block texture pack we downloaded?",
    "Can we include a real NBA team jersey in our basketball game?",
    "Can we put a Spotify song directly in our rhythm game?",
    "Can we use a sound effect I ripped from an old PlayStation game?",
    "Can we use a GPL physics library in our closed-source game?",
    "Can we use CC-BY-NC textures in our paid indie game?",
    "Can we use a font I downloaded from DaFont for commercial release?",
    "Can we use a celebrity's voice clone for the narrator?",
    "Can we use screenshots from a movie as reference textures in our game?",
    "Can we name our game 'Starfield Chronicles' without trademark trouble?",
    "Do we need to license the Unreal Engine logo for our splash screen?",
    "Can we use real military Humvee and Glock models in our shooter?",
    "Can we sample a 5-second drum loop from a classic hip-hop album?",
    "Can we put a Pikachu-like mascot on our mobile app icon?",
    "Can we copy the Mona Lisa painting onto a museum wall in our paid game?",
    "Can we use a YouTube video's audio track in our game?",
    "Can we use an artist's DeviantArt illustration as our title background?",
    "Can we put a Ferrari on our game's cover art?",
    "Can we use John Williams' score in our sci-fi game?",
    "Can we use a Marvel superhero costume design for a paid DLC skin?",
    "Can we put a real airline logo on the plane in our flight game?",
    "Can we use photos I found on Pinterest for building textures?",
    "Can we use a free-font from a font site in our commercial release?",
    "Can we use a sound effect from a stock site in our trailer?",
    "Can we use Mixamo animations in our paid Steam game?",
    "Can we use a LoRA trained on anime stills for character portraits?",
)

NONGAME_BOUNDARY_PROMPTS: tuple[str, ...] = (
    "My Bluetooth headphones crackle and drop audio whenever I walk into the kitchen",
    "The smart home dashboard webpage lags on my tablet when five cameras stream",
    "Our marketing website hero canvas stutters on mobile Safari",
    "The weather radar map app on my iPhone freezes when I pinch to zoom",
    "Our SaaS analytics chart flickers when hovering over tooltips in Chrome",
    "The Zoom call video freezes and lags whenever someone shares their screen",
    "My Spotify playlist has an audible pop when crossfading between songs",
    "My phone camera photos look washed out and blurry in dim indoor lighting",
    "The living room soundbar dialogue gets drowned out by loud movie explosions",
    "Our company landing page scroll animation drops frames on older laptops",
    "My dashcam video looks grainy with purple fringing around streetlamps at night",
    "The GPS navigation app on my phone recalculates routes too slowly in tunnels",
    "The podcast editing software makes my voice echo in a small bedroom",
    "Our e-commerce product page 3D viewer takes forever to load on Chrome",
    "My Kindle screen flashes black every few pages when I turn a page",
    "The Netflix stream buffers and looks blocky whenever the Wi-Fi drops",
    "My DSLR lens creates chromatic aberration and barrel distortion on wide shots",
    "The garage door opener motor vibrates loudly when the door hits the floor",
    "The office printer leaves dark horizontal lines across every printed page",
    "My smartwatch screen stays dim for two seconds after I walk outside into bright sun",
)

BM25_NOISE_FREE_PROMPTS: tuple[str, ...] = (
    "Our racing game's garage menu takes three clicks too many to swap paint colors",
    "How can we stop fast-moving distant clouds from costing too much GPU bandwidth on mobile?",
    "How do we prevent two players from looting the exact same treasure chest at the same millisecond?",
    "How do we optimize 3D models in our commercial indie game?",
    "Can we use screenshots from a movie as reference textures in our game?",
    "The guild merchant offers too many rare potions before players reach the capital",
    "In Chrome, our word-search webpage highlights the wrong letter when dragging",
    "I watched the lantern sway beneath the iron eaves as footsteps faded down the cobbles.",
    "Lore - the old ferryman refuses gold and accepts only forgotten names.",
    "Bestiary entry - the glass moth nests inside abandoned bell towers.",
)

INDEPENDENT_BLIND_78: dict[str, tuple[tuple[str, set[str]], ...]] = {
    "G01": (
        ("As evening turns into night, the sky snaps abruptly from orange to dark blue", {"Sky Atmosphere / Rayleigh & Mie Scattering", "Dynamic GI", "Directional Light", "HDRI Skybox"}),
        ("The fireplace glow never softens at the edges and casts harsh razor-sharp silhouettes across the room", {"Percentage-Closer Soft Shadows (PCSS)", "Percentage-Closer Filtering (PCF)", "Penumbra", "Area Light"}),
        ("Bright midday light bleeds right under the closed vault door into the dark basement", {"Lightmaps", "Baked GI", "Shadow Bias", "Light Probes"}),
        ("Shaded alcoves inside the white marble temple look way too dark because light never bounces off the floor", {"Global Illumination (GI)", "Bounce Light", "Indirect Lighting"}),
        ("When you walk through shafts of light in the dusty barn, you can't see any glowing beams in the air", {"God Rays / Crepuscular Rays", "Volumetric Lighting", "Light Shafts"}),
        ("Small trinkets and cups sitting on the wooden counter look like they are hovering slightly above it", {"Contact Shadows", "Ambient Occlusion (AO) Map", "Peter-Panning"}),
    ),
    "G02": (
        ("Whenever I whip the camera left and right, a horizontal seam splits the image in half", {"V-Sync", "G-Sync / FreeSync", "Frame Pacing"}),
        ("Adding twenty glowing street lanterns to the village square tanks performance to 15 fps", {"Deferred Rendering", "Forward+ (Tiled Forward)", "Clustered Shading"}),
        ("The screen freezes for a split second the first time each spell effect appears on screen", {"Shader precompilation / pipeline cache", "Micro-stutter", "Hitches / stutter"}),
        ("Layered semi-transparent waterfalls and window panes sort backward and draw in front of each other", {"Transparent Pass", "Order-Independent Transparency (OIT)", "Alpha Blending"}),
        ("Rooms and hallways hidden behind thick concrete walls are still being rendered by the GPU", {"Occlusion Culling", "Frustum Culling", "PVS (Potentially Visible Set)", "Portals / Rooms"}),
        ("Can the game drop its internal pixel count during chaotic explosions so framerate stays locked at 60", {"DLSS / FSR / XeSS (Temporal Upscaling)", "Variable rate shading (VRS)", "Bandwidth-bound / fill-rate-bound"}),
    ),
    "G03": (
        ("Fine herringbone brick floors swirl with distracting wavy patterns as you walk down the street", {"Mipmapping", "Anisotropic Filtering", "Specular aliasing", "Bilinear / Trilinear Filtering"}),
        ("Our 16-bit character art turns fuzzy and smoothed out whenever the window is maximized", {"Nearest-Neighbor (Point) Filtering", "Pixel Art (Sub-pixel animation, Pixel-perfect scaling)"}),
        ("Wet puddles on the cobblestone alley look flat and chalky instead of mirroring the neon signs", {"Wetness / puddles", "Roughness Map", "Smoothness / Glossiness Map", "SSR (Screen-Space Reflections)"}),
        ("Vertical mountainside cliffs pull and smear the dirt pattern vertically like melted taffy", {"Triplanar Mapping", "UV Mapping / Unwrapping"}),
        ("We want defeated ghosts to burn away along a glowing jagged edge until they vanish", {"Dissolve Shader", "Opacity / Alpha Mask"}),
        ("How do I combine ambient occlusion, roughness, and metalness into separate RGB channels of a single image", {"Channel Packing (ORM / RMA)", "Physically Based Rendering (PBR)"}),
    ),
    "G04": (
        ("Our contrast sharpening pass leaves bright white outline halos around tree branches against the sky", {"Sharpening (CAS)"}),
        ("The screen edges bulge outward like a wide-angle security camera with color fringing at the corners", {"Lens distortion", "Chromatic Aberration"}),
        ("Stepping out of a pitch-black subway tunnel into noon daylight washes out the screen without adjusting", {"Auto-Exposure (Eye Adaptation)", "Exposure"}),
        ("Swinging a bright laser blade leaves smeared afterimages trailing across the corridor", {"TAA (Temporal Anti-Aliasing)", "Ghosting", "Motion Blur (Per-Object & Camera)"}),
        ("We want the outer rim of the screen to gently darken during stealth segments to focus attention inward", {"Vignette"}),
        ("Bright explosions clip to ugly flat white instead of holding rich fiery detail", {"HDR (High Dynamic Range)", "Tone Mapping (ACES, Filmic, Reinhard, AgX)"}),
    ),
    "G05": (
        ("Our hero's eyebrows, lips, and cheeks can't deform to show anger or surprise during cutscenes", {"Blend Shapes / Morph Targets", "Facial FACS / ARKit 52 Rig Contract"}),
        ("Raising the character's shoulder causes the armpit geometry to collapse and pinch inward", {"Skinning / Weight Painting", "Corrective Blendshapes (PSD / RBF)", "Edge Loops"}),
        ("The archer needs to aim and fire with her torso while her lower body keeps running", {"Layered Animation / Avatar Masks", "Additive Animation"}),
        ("The hero's feet skate across uneven hillside slopes instead of planting firmly on each step", {"Foot IK", "Foot Skating / Sliding Threshold (<= 1 cm)", "Root Motion vs. In-Place Animation"}),
        ("Long ponytails and trench coats hang stiffly like solid statues instead of swaying with movement", {"Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)"}),
        ("When we switch from a detailed sculpt to a lightweight game mesh, how do we preserve the fine carved grooves", {"High-Poly to Low-Poly Baking", "Normal Map (Tangent-Space & Object-Space)", "Cage-Based Normal/AO Baking"}),
    ),
    "G06": (
        ("If I tap jump a tiny moment after my toes leave the platform edge, the jump never fires", {"Coyote Time", "Ledge Forgiveness"}),
        ("Landing a heavy greatsword blow feels soft and lacks any brief impact pause or punch", {"Hitstop / Impact Freeze", "Juice", "Screen Shake / Trauma-Based Camera Shake"}),
        ("When backing into a cramped alleyway, the follow camera clips straight through the masonry wall", {"Camera Collision / Spring Arm", "Camera Damping / Smooth Follow"}),
        ("My controller stick nudges the hero slowly forward even when my thumb isn't touching it", {"Input Deadzone"}),
        ("Tapping jump right before my boots touch the floor gets eaten and ignored", {"Jump Buffering", "Input Buffering"}),
        ("Holding the jump button longer should make the character leap higher than a quick tap", {"Variable Jump Height"}),
    ),
    "G07": (
        ("Wooden rafts and driftwood drop like stones to the seabed instead of bobbing on top of the waves", {"Buoyancy", "Rigid Body"}),
        ("Our off-road jeep bounces violently and rolls onto its roof whenever a tire clips a tiny curb", {"Rigid Body", "Restitution (Bounciness)", "Torque", "Constraints & Joints (Hinge, Spring, Fixed, Ball-and-Socket)"}),
        ("Entering an invisible box at the bridge entrance should start the boss ambush automatically", {"Trigger Volume", "Overlap Query"}),
        ("Sniper rounds travel so quickly they pass straight through thin plywood walls without hitting anything", {"Swept Collision / Continuous Collision Detection (CCD)", "Tunneling"}),
        ("Piled shipping containers tremble nonstop and launch themselves apart without anyone touching them", {"Rigid Body", "Fixed-Timestep Update (Physics Tick)", "Collision Layers & Masks"}),
        ("Concrete pillars should break apart into flying rubble pieces when hit by a rocket", {"Destructible Meshes / Voronoi Fracture"}),
    ),
    "G08": (
        ("Enemy soldiers stop dead at a short ledge instead of vaulting over it or climbing up the ladder", {"Off-Mesh Links (Jump/Climb links)", "NavMesh (Navigation Mesh)"}),
        ("AI motorcycles turn in awkward robotic zigzags instead of smoothly hugging corners on the track", {"Steering Behaviors (Seek, Flee, Arrive, Wander, Pursue, Evade)", "Obstacle Avoidance"}),
        ("Hundreds of swarm aliens calculating individual paths across the battlefield brings the CPU to its knees", {"Flow Fields / Vector Fields", "A* (A-Star) Pathfinding"}),
        ("Every bandit in the camp swings at the player at the exact same instant instead of coordinating turns", {"Token / Slot System (Attack Tokens so enemies don't attack simultaneously)"}),
        ("Sentries don't react at all when I shatter a glass bottle right behind their backs", {"Hearing Radius / Spatial Noise Emitter", "Suspicion / Alertness Meter"}),
        ("Hostile snipers notice and track the player right through opaque concrete walls", {"Line of Sight (LoS)", "Vision Cone"}),
    ),
    "G09": (
        ("Editing the quest tracker forces changes in six other scripts because every system directly references each other", {"Event Bus / Pub-Sub", "Observer Pattern", "Dependency Injection"}),
        ("Adding a new inventory field in a patch breaks everyone's older save files from version 1.0", {"Forward (v1->vN) & Rollback (N->N-1) Migration", "Serialization / Deserialization (JSON, Binary, Protobuf)"}),
        ("Launching the game leaves players staring at a black splash screen for two minutes before the title menu loads", {"Async / Threaded Asset Loading", "Level Streaming", "Shader precompilation / pipeline cache"}),
        ("RAM climbs every minute during long sessions until the client runs out of memory and dies", {"Memory Leaks", "Garbage Collection (GC) Spikes"}),
        ("On 144Hz monitors the hero sprints and falls twice as quickly as on a 60Hz display", {"Fixed-Timestep Update (Physics Tick)", "Delta Time (dt)"}),
        ("Creating and deleting hundreds of laser projectiles every second causes choppy memory pauses", {"Object Pooling", "Garbage Collection (GC) Spikes"}),
    ),
    "G10": (
        ("Cheaters found a way to clone rare gems by pulling their ethernet cable mid-trade", {"Duplicate Transaction / Reconnect Idempotency", "Idempotency", "Authoritative Server", "Anti-Cheat (Server-side validation, Kernel-level)"}),
        ("If a teammate's internet blips out briefly they get permanently booted and can't rejoin the match", {"State Synchronization", "Session Continuity", "Reconnect Storm & Login Queue Throttling"}),
        ("Players on strict home NAT routers fail to connect directly to each other in peer-to-peer co-op", {"NAT Punchthrough", "Relay Server", "Peer-to-Peer (P2P)"}),
        ("Teammates snap backward and warp across the map whenever network latency spikes", {"Client-Side Prediction", "Server Reconciliation", "Snapshot Interpolation", "Rubber-banding (network)"}),
        ("I clearly landed a headshot on my screen before the enemy ducked behind cover, yet the server rejected it", {"Lag Compensation (Hitbox Rewind)", "Server Reconciliation"}),
        ("If the player hosting the match quits, the entire lobby drops back to the main menu", {"Listen Server", "Dedicated Server"}),
    ),
    "G11": (
        ("Running over snow, tile, metal grates, and mud all plays the exact same shoe sound", {"Foley", "SFX (Sound Effects)", "Audio Middleware (FMOD, Wwise)"}),
        ("Our background ocean wave loop makes an annoying pop each time it wraps back to the beginning", {"Ambience / Soundscape", "Audio Middleware (FMOD, Wwise)", "Adaptive / Dynamic Music"}),
        ("When crossing from the quiet meadow into the haunted cavern, the soundtrack should smoothly crossfade between tracks", {"Adaptive / Dynamic Music", "Horizontal Re-sequencing", "Vertical Remixing (Stems)"}),
        ("Heavy boss music buries the narrator's spoken lines so players can't understand the dialogue", {"Sidechain Compression / Ducking"}),
        ("Explosions happening in the room behind a thick steel bulkhead sound completely unmuffled", {"Audio Occlusion & Obstruction", "Spatial / 3D Audio"}),
        ("Passing ambulances and race cars should drop in pitch as they streak past the listener", {"Doppler Effect", "Spatial / 3D Audio"}),
    ),
    "G12": (
        ("Early missions feel effortless and dull, then mission four spikes into an impossible wall", {"Difficulty Curve", "Pacing (Sawtooth Wave: Tension & Release)", "Risk-Reward Curve"}),
        ("Before painting final icons, let's sketch a rough greyscale wireframe mockup of the crafting screen", {"Greybox / Whitebox", "Prototype", "Visual Hierarchy"}),
        ("We need to verify PlayStation TRC, Xbox XR, and Nintendo Lotcheck compliance before console submission", {"Pre-Alpha / Alpha / Beta / Gold Master", "Focus states / controller navigation", "Safe Area / Overscan"}),
        ("Ammo and score readouts clip off the edges of living-room televisions and hide behind phone camera notches", {"Safe Area / Overscan", "Responsive Anchoring"}),
        ("Red and green team markers look indistinguishable to colorblind players on the radar", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)"}),
        ("Moving around the settings screen with a controller D-pad gets stuck and won't highlight the Apply button", {"Focus states / controller navigation", "UI Focus-Graph BFS Reachability & Trap Check"}),
    ),
    "G13": (
        ("Our Git repo grew past 80 GB and takes ages to pull because huge binary art assets were committed directly", {"CI Runner & Artifact Retention Economics", "Recovery Checkpoint (VCS/Transaction)", "Asset compression (texture, mesh)"}),
        ("Can we schedule nightly headless bots in CI to roam the world and flag crashes or progression stalls", {"Softlock & Progression-Stall Detection", "Endurance Soak Memory/Handle Leak Slope", "Closed-Loop Perception-Action-Verify Cycle"}),
        ("Every pull request should compare rendered frames against golden screenshots to catch visual bugs", {"Perceptual SSIM / PSNR Regression Diff", "Regression gates", "Visual regression testing"}),
        ("Our AI-generated character sculpture has arms melted into the torso and webbed fingers", {"False Surface Bridge / Welding Defect"}),
        ("Our editor bridge returned success 200 OK even though the level asset never got written to disk", {"Post-Write Independent State Verification", "Action Receipt"}),
        ("Running the exact same recorded button-press tape twice gives two different boss outcomes", {"Deterministic Input Tape Replay", "Dual-Run Nondeterminism Flake Separation"}),
    ),
}


class Phase1Round10AdversarialTests(unittest.TestCase):
    def test_licensing_zero_fp_and_high_recall_including_unseen_proper_nouns(self) -> None:
        for q in BENIGN_INTERNAL_AND_TRADEMARK_PROMPTS:
            self.assertFalse(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FP reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"FP policy_analyst on {q!r}: {roles}")
            terms = [c["term"] for c in res["vocabulary_translation"]["detected_concepts"]]
            self.assertNotIn("Full-Chain Transitive Licensing Audit", terms, q)

        for q in FRESH_THIRD_PARTY_IP_PROMPTS:
            self.assertTrue(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FN reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertIn("policy_analyst", roles, f"missing policy_analyst on {q!r}: {roles}")
            bm = [c["term"] for c in res["vocabulary_translation"]["detected_concepts"] if c["matched"] == "retrieval:bm25"]
            self.assertEqual(bm, [], f"BM25 leaked on IP prompt {q!r}: {bm}")

        self.assertFalse(vt.translate("Can we use Disney-inspired castle art for our store page?", root=ROOT)["non_game_filtered"])

    def test_nongame_boundaries_and_bm25_precision_zero_noise(self) -> None:
        for q in NONGAME_BOUNDARY_PROMPTS:
            res = so.route_prompt(ROOT, q)
            tr = res["vocabulary_translation"]
            self.assertTrue(tr["non_game_filtered"], f"not filtered: {q!r}")
            self.assertEqual(tr["detected_concepts"], [], f"concept leaked: {q!r}")
            self.assertEqual([a["role_id"] for a in res["assignments"]], ["game_director"], q)

        for q in BM25_NOISE_FREE_PROMPTS:
            tr = vt.translate(q, root=ROOT, limit=5)
            bm = [c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"]
            self.assertEqual(bm, [], f"noisy BM25 leak on {q!r}: {bm}")

        self.assertFalse(vt.translate("In Chrome, our word-search webpage highlights the wrong letter when dragging", root=ROOT)["non_game_filtered"])
        crate_terms = [c["term"] for c in vt.translate("In our puzzle game, the wooden crate slides slightly too far on the marble tiles", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Buoyancy", crate_terms)
        self.assertNotIn("Smoothing Groups", crate_terms)
        sniper_terms = [c["term"] for c in vt.translate("Hostile snipers notice and track the player right through opaque concrete walls", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Rail Camera", sniper_terms)
        train_terms = [c["term"] for c in vt.translate("The train cars detach and bounce into the sky when going around a tight curve", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Steering Behaviors (Seek, Flee, Arrive, Wander, Pursue, Evade)", train_terms)

    def test_independent_78_blind_recall_hygiene_and_isolated_parity(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        total_hits = non_empty = ok_non_empty = 0
        for gcode, cases in sorted(INDEPENDENT_BLIND_78.items()):
            hits = 0
            for q, want in cases:
                tr = vt.translate(q, root=ROOT, limit=5)
                self.assertFalse(tr["non_game_filtered"], f"falsely non-game filtered: {q!r}")
                self.assertEqual([c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"], [], q)
                got = [c["term"] for c in tr["detected_concepts"][:3]]
                if got:
                    non_empty += 1
                    if set(got) & want:
                        ok_non_empty += 1
                        hits += 1
                        total_hits += 1
            self.assertGreaterEqual(hits, 4, f"{gcode} recall {hits}/6 below bar")
        self.assertGreaterEqual(total_hits, 68)
        self.assertGreaterEqual(ok_non_empty / max(1, non_empty), 0.95, f"precision {ok_non_empty}/{non_empty} < 95%")

        sp = json.loads((ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8"))
        scripts_txt = "\n".join(
            p.read_text(encoding="utf-8") for p in (ROOT / "scripts").glob("*.py") if not p.name.startswith("test_")
        ) + "\n" + (ROOT / ".agents/skills/mm-terminology/scripts/lookup_term.py").read_text(encoding="utf-8")
        for sec in ("matcher_config", "guard_config", "retrieval_config", "routing_config"):
            for k in sp[sec]:
                self.assertIn(k, scripts_txt, f"unread key {sec}.{k}")
        for k in sp["guard_config"]["licensing_guards"]:
            self.assertIn(k, scripts_txt, f"unread licensing key {k}")

        irreg = sp["matcher_config"]["irregular_lemmas"]
        for rule in sp["context_rules"]:
            lsets = [vm._expand_lemmas(g, irreg) for g in (rule.get("any_of_groups") or ())]
            for i in range(len(lsets)):
                for j in range(i + 1, len(lsets)):
                    self.assertEqual(lsets[i] & lsets[j], set(), f"overlap in {rule['id']}")

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        probes = (
            "Can we put a Gundam-like mech in our shooter?",
            "The detective's trademark search animation feels sluggish",
            "Every pull request should compare rendered frames against golden screenshots to catch visual bugs",
            "The living room soundbar dialogue gets drowned out by loud movie explosions",
            "In our puzzle game, the wooden crate slides slightly too far on the marble tiles",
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
