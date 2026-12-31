from __future__ import annotations

import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    routing_guards as rg, studio_orchestrator as so, sync_terminology,
    vocab_guards as vg, vocab_hook, vocab_matcher as vm, vocab_retrieval as vr, vocab_translator as vt,
)

D2_EXPLICIT_PROVENANCE_POS: tuple[str, ...] = (
    "can we sample a queen guitar solo", "Can our soundtrack cover a Taylor Swift song",
    "We composed the main theme, can we cover a Beyonce song for the credits",
    "Our trailer music was sampled from a Hans Zimmer track",
    "Our own title screen uses a riff sampled from a Led Zeppelin song",
    "We found this sword model online, can we ship it", "Can we use a font from a free-font website?",
    "Our artist drew the HUD icons, and the font came from a free-font site",
    "Can the race cars in our game show the Ferrari logo?",
    "Can we trace a drawing by a DeviantArt artist for our NPC portrait?",
    "Can we put a Times Square photo we found online on the menu?",
    "Can we put real Nike billboards along our highway track?", "can our level music sample a beatles riff",
    "Can we use photos of Wembley Stadium in our soccer game?",
    "Can we use Lord of the Rings names for our fantasy towns?",
    "Can we include a Pokemon-style creature named Pikachu?",
    "Our boss theme samples a melody from a famous anime soundtrack",
    "Our menu background uses a photo found online of the Golden Gate Bridge",
    "Textures were grabbed from Google Images by our intern", "The gun models are copied from Call of Duty",
    "the melody was borrowed from an Adele song", "a clip taken from a Star Wars movie",
    "The tavern band plays a cover of a Nirvana song",
    "Is a Coca-Cola machine allowed to appear in the convenience store?",
    "Would a Batman costume be okay for a secret skin?", "The cab displays the real Uber logo",
    "Can the runner wear a jacket with the Adidas stripes?", "The jingle was ripped from a YouTube video",
    "We lifted the dungeon music from a Nintendo game", "Do we need a license to play this song in our game?",
    "Do we have a license to include this font?", "Do we need a license to show real car logos?",
    "We need a licence to perform this song on our soundtrack",
    "Does our license to record this band cover the trailer?",
    "We have a license to feature the stadium, does it cover the sequel?",
    "Does the dialogue break copyright if it quotes a movie?",
    "A Rolex watch is visible on the villain's wrist", "The radio station plays a Taylor Swift song",
    "Our enemy looks just like Pikachu", "The font on the title screen belongs to Disney",
    "Can our own hero wear Adidas stripes?", "our own hero wears Adidas stripes",
    "We bought a logo from Fiverr, can we use it?", "Can we recreate Camp Nou stadium in our game?",
    "We pulled the UI icons off Pinterest", "Ripped the footstep sounds out of Skyrim",
    "Got the explosion sound from a random website, is that fine to release?",
    "The splash art was made from a photo I found on Instagram",
    "The textures were grabbed from another game", "The narrator voice was cloned from Morgan Freeman",
    "The city map was copied from Grand Theft Auto", "ripped the sword swoosh out of Dark Souls",
    "I downloaded the explosion effect from somebody's GitHub", "a recording I found on SoundCloud",
    "The shopkeeper drinks a can of Coca-Cola", "Our enemy looks like Yoda",
    "Can we put a FedEx truck in the city?", "The magic school looks just like Hogwarts",
    "The monster looks like a Xenomorph", "Can we put Cristiano Ronaldo in our soccer game?",
    "The terrain uses textures from Google Earth",
)

D2_BENIGN_LICENCE_AND_INTERNAL_NEGS: tuple[str, ...] = (
    "Players need a fishing licence item to fish in the lake",
    "The license plates on our fictional racing cars look blurry", "License plate texture is blurry",
    "The hunting license art looks low res", "The fishing license music is too loud",
    "The driving licence font is hard to read", "The pirate has a license to plunder",
    "She tells a copyright joke in her dialogue", "Players unlock a hunting license at level 5",
    "You earn a pilot licence in the tutorial",
    "The driver's license prop in the detective inventory is hard to read",
    "Can we use the Ember Spire theme in act three?",
    "Can we use the Glimmerfall logo we designed on the loading screen",
    "Can we use the Ice Queen track we composed for act three?",
    "Her trademark dagger flashes with crimson sparks during the combo",
    "Damage taken from fire is too high", "Values sampled from a noise texture look blocky",
    "The key was taken from Captain Vex", "The rogue took a map from Harbor Town",
    "The enemy model was copied from the old prefab",
    "The sword model was taken from the armory in chapter two",
    "The bard plays a cover of the village song", "The minstrel sings a cover of the harvest song",
    "The player bought a map from the travelling artist",
    "The knight bought armour from the marketplace in the city", "Mario from QA says the jump feels off",
)

D3_REAL_WORLD_MEDIA_TRAPS: tuple[str, ...] = (
    "My short film's color grading looks washed out on YouTube",
    "The final episode of the TV series had a muddy sound mix",
    "My documentary's audio levels clip when uploaded to Vimeo",
    "The podcast episode had too much reverb in the studio",
    "Our student film edit has jittery camera pans on YouTube",
    "The live stream of our church service keeps lagging",
    "The movie trailer I cut for film school feels too slow",
    "Our wedding livestream audio keeps cutting out", "My livestream on Twitch keeps dropping frames",
    "The Zoom recording of our meeting is out of sync",
    "The concert stream from last night had crackling sound", "My OBS stream looks blurry when I play fast games",
    "The recording of my band's gig sounds muddy", "The news broadcast cut to black last night",
    "The movie we saw on Friday had bad lighting", "The football match on TV kept stuttering",
)

TR_ROLES = {"technical_artist", "art_director", "cinematics_trailer_director"}
D3_GAME_MEDIA_COUNTERPARTS: tuple[tuple[str, set[str]], ...] = (
    ("Our game's launch trailer color grading looks washed out on YouTube", TR_ROLES),
    ("The cutscene sound mix in our RPG sounds muddy", {"audio_director"}),
    ("Our horror game's Steam trailer has washed out colors on YouTube", TR_ROLES),
    ("Our RPG reveal trailer feels too slow during the combat montage", {"cinematics_trailer_director"}),
)

D4_BARE_ALIAS_RECOVERIES: tuple[tuple[str, str], ...] = (
    ("light bloom", "Bloom"), ("glare", "Bloom"), ("pan law", "Panning"), ("jump cut", "Variable Jump Height"),
    ("walkable floor map", "NavMesh (Navigation Mesh)"), ("room browser", "Lobby Service"), ("browser udp", "WebRTC"),
    ("realtime browser socket", "WebSockets"), ("rubber band smoothing", "Server Reconciliation"),
    ("a star", "A* (A-Star) Pathfinding"), ("button feel", "Micro-interactions"),
    ("hard edges", "Hard vs. Soft Edges"),
    ("highlights wash out like an old webcam", "Tone Mapping (ACES, Filmic, Reinhard, AgX)"),
)

D4_SHORT_DEF_ALIASES: tuple[tuple[str, str], ...] = (
    ("gi", "Global Illumination (GI)"), ("ao", "Ambient Occlusion (AO) Map"), ("aa", "Anti-Aliasing (AA)"),
    ("rt", "Ray Tracing"), ("udp", "UDP vs. TCP"), ("tcp", "UDP vs. TCP"), ("rtt", "Ping / RTT (Round-Trip Time)"),
    ("p2p", "Peer-to-Peer (P2P)"), ("elo", "Matchmaking (SBMM, ELO, Glicko-2, TrueSkill)"),
    ("mmr", "Matchmaking (SBMM, ELO, Glicko-2, TrueSkill)"), ("fsr", "DLSS / FSR / XeSS (Temporal Upscaling)"),
    ("stp", "DLSS / FSR / XeSS (Temporal Upscaling)"), ("ggx", "GGX / microfacet model"),
    ("vrs", "Variable rate shading (VRS)"), ("p99", "Percentile frame times (p99 / 1 % lows)"),
    ("lpf", "Low-Pass / High-Pass Filter (e.g., underwater or muffled stress audio)"),
    ("hpf", "Low-Pass / High-Pass Filter (e.g., underwater or muffled stress audio)"),
    ("rtl", "Localization (i18n / l10n)"), ("los", "Line of Sight (LoS)"), ("dt", "Delta Time (dt)"),
    ("bt", "Behavior Trees (BT)"), ("before landing", "Jump Buffering"), ("after running off", "Coyote Time"),
)

LIC_TERMS = {"Full-Chain Transitive Licensing Audit", "Commercial Output Ownership & ToS Rights",
             "Steam AI Disclosure Compliance (Jan 2026)"}
STEAM_AI = {"Steam AI Disclosure Compliance (Jan 2026)"}
SMOKE_BAD = {"Hard vs. Soft Edges", "Splat Map (Terrain Blending)", "Vertex Painting"}
MID_MATCH_BAD = {"Regression gates", "Bisecting regressions", "LiveOps Rollback & Patch-Regression Cascade",
                 "NAT Punchthrough", "Relay Server", "Matchmaking (SBMM, ELO, Glicko-2, TrueSkill)"}
JUICE_TERMS = {"Juice", "Hitstop / Impact Freeze", "Screen Shake / Trauma-Based Camera Shake"}
WEAK_HOMONYMS = (
    "A weak enemy should die in one hit", "The boss is weak to fire hits", "The weak bridge breaks when you hit it",
    "The punch line of the joke is weak", "The kick drum in the music sounds weak", "The hit marker sound is weak",
)
STEER_TERM = {"Steering Behaviors (Seek, Flee, Arrive, Wander, Pursue, Evade)"}
RAIN_SPLASH = {"Rain / rain streaks / splashes"}
ASYNC_MT = {"Multithreading / Job System", "Async / Threaded Asset Loading"}
BAAS_CLOUD = {"Cloud Saves", "BaaS (Backend-as-a-Service: PlayFab, Nakama, Supabase)"}


class Phase1Round12PolishTests(unittest.TestCase):
    def test_d1_homonym_guards_rule_splitting_and_owner_preservation(self) -> None:
        e: set[str] = set()
        forbidden_cases: tuple[tuple[str, set[str], set[str], set[str]], ...] = (
            ("NPCs all walk in perfect lockstep", {"Lockstep (Deterministic)"},
             {"netcode_backend_engineer"}, {"game_director"}),
            ("Can we use our own logo on the splash screen?", RAIN_SPLASH, e, {"game_director"}),
            ("Our ocean game's title splash screen flickers", RAIN_SPLASH, e, {"game_director"}),
            ("Can we put real Nike billboards in our racing game?", {"Impostors / Billboards"}, e, {"policy_analyst"}),
            ("The music cuts abruptly when combat starts",
             {"Reverb Zones", "Ambience / Soundscape"}, e, {"audio_director"}),
            ("The cathedral hallway sounds too dry with no echo",
             {"Adaptive / Dynamic Music", "Vertical Remixing (Stems)"}, e, {"audio_director"}),
            ("The game crashes when someone joins mid-match", MID_MATCH_BAD, e, {"netcode_backend_engineer"}),
            ("Can we use Google Images as loading screen backgrounds?", ASYNC_MT, e, {"policy_analyst"}),
            ("Our vehicle rolls over too easily on sharp turns", {"Restitution (Bounciness)"}, e, {"game_programmer"}),
            ("Old saves broke after our latest patch", {"Deletion Tombstone Anti-Resurrection"},
             {"policy_analyst"}, {"account_engineer", "game_programmer"}),
            ("Distant trees pop in suddenly as you drive closer", {"Aerial perspective"}, e, {"technical_artist"}),
            ("The floor textures flicker and z-fight where two planes overlap",
             {"Depth Pre-Pass (Z-Prepass)"}, e, {"technical_artist"}),
            ("Players keep farming the same chest for infinite gold", {"Power Creep"}, e, {"economy_designer"}),
            ("The hologram scan lines on the character model shimmer", {"UV Seams"}, e, {"technical_artist"}),
            ("The same sound plays for opening chests and wooden doors",
             {"Audio Occlusion & Obstruction"}, e, {"audio_director"}),
            ("When the host has bad internet everyone in the match lags too much",
             {"Delta Compression"}, e, {"netcode_backend_engineer"}),
            ("In our online racing game other cars jump around instead of moving smoothly",
             STEER_TERM, e, {"netcode_backend_engineer"}),
            ("Give the player a star for finishing the level early",
             {"A* (A-Star) Pathfinding"}, {"gameplay_ai_pcg_engineer"}, {"level_designer"}),
            ("We used a clip taken from a Star Wars movie",
             {"A* (A-Star) Pathfinding"}, {"gameplay_ai_pcg_engineer"}, {"policy_analyst"}),
            ("The bow feels weak compared to every other weapon", JUICE_TERMS, e, {"systems_designer"}),
            ("There is a visible seam between terrain tiles",
             {"Texture bombing / anti-tiling"}, e, {"technical_artist"}),
            ("Entering a new area freezes for ten seconds", {"Object Pooling"}, e, {"game_programmer"}),
            ("The gun loop clicks every time it repeats",
             {"Adaptive / Dynamic Music", "Horizontal Re-sequencing"}, e, {"audio_director"}),
            ("The shadows have ugly stripes",
             {"HDR (High Dynamic Range)", "Dithering", "Posterization"}, e, {"technical_artist"}),
            ("The jump button feels stiff and misses presses right before landing",
             {"Micro-interactions"}, e, {"game_programmer", "systems_designer"}),
            ("The fishing license music is too loud", LIC_TERMS, {"policy_analyst"}, {"audio_director"}),
            ("The driving licence font is hard to read", LIC_TERMS, {"policy_analyst"}, {"ui_designer"}),
            ("She tells a copyright joke in her dialogue", LIC_TERMS, {"policy_analyst"}, {"narrative_designer"}),
            ("My save disappeared when the console crashed", BAAS_CLOUD, e, {"game_programmer", "account_engineer"}),
            ("The box stack slides across the floor and never stops",
             {"Acceleration / Deceleration Curves"}, e, {"game_programmer"}),
            ("Smoke shows hard edges where it meets the floor", SMOKE_BAD, e, {"technical_artist", "vfx_artist"}),
            ("The smoke has hard edges where it meets the floor", SMOKE_BAD, e, {"technical_artist", "vfx_artist"}),
            ("smoke cut off in a hard line at the ground", SMOKE_BAD, e, {"technical_artist", "vfx_artist"}),
            ("The night sky has ugly color bands instead of a smooth fade",
             {"Directional Light", "Dynamic GI"}, e, {"technical_artist"}),
            ("Do we have a license to include this font?", STEAM_AI, e, {"policy_analyst"}),
            ("Is this sound pack license valid for a commercial game?", STEAM_AI, e, {"policy_analyst"}),
            ("The controller has stick drift and the camera keeps slowly moving",
             {"Camera Damping / Smooth Follow"}, e, {"game_programmer"}),
            ("Feet hover above the steps on stairs", {"Ambient Occlusion (AO) Map"}, e, {"technical_animator"}),
        )
        for q, bad_terms, bad_roles, req_roles in forbidden_cases:
            res = so.route_prompt(ROOT, q)
            tr = res["vocabulary_translation"]
            self.assertEqual([c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"], [], q)
            got_terms = {c["term"] for c in tr["detected_concepts"]}
            got_roles = {a["role_id"] for a in res["assignments"]}
            self.assertFalse(got_terms & bad_terms, f"{q!r}: unwanted terms {got_terms & bad_terms}")
            self.assertFalse(got_roles & bad_roles, f"{q!r}: unwanted roles {got_roles & bad_roles}")
            self.assertTrue(req_roles <= got_roles, f"{q!r}: missing owners {req_roles - got_roles} in {got_roles}")
        for q in WEAK_HOMONYMS:
            self.assertEqual(vt.translate(q, root=ROOT)["detected_concepts"], [], f"weak homonym FP: {q!r}")

        positive_cases: tuple[tuple[str, str], ...] = (
            ("The music cuts abruptly when combat starts", "Adaptive / Dynamic Music"),
            ("The cathedral hallway sounds too dry with no echo", "Reverb Zones"),
            ("Our RTS uses deterministic lockstep sync across peers", "Lockstep (Deterministic)"),
            ("Raindrops leave splashes on wet puddles during storms", "Rain / rain streaks / splashes"),
            ("Distant trees use flat billboards that rotate toward the camera", "Impostors / Billboards"),
            ("Our vehicle rolls over too easily on sharp turns", "Rigid Body"),
            ("Old saves broke after our latest patch", "Forward (v1->vN) & Rollback (N->N-1) Migration"),
            ("Updating our game patch broke old save files and brought back deleted items",
             "Deletion Tombstone Anti-Resurrection"),
            ("Distant trees pop in suddenly as you drive closer", "Level of Detail (LOD)"),
            ("The floor textures flicker and z-fight where two planes overlap", "Depth Buffer (Z-Buffer)"),
            ("Players keep farming the same chest for infinite gold", "Economy Sinks & Faucets"),
            ("Early starter gear becomes completely useless in endgame", "Power Creep"),
            ("The build broke after someone merged their changes", "Regression gates"),
            ("Friends can't connect to my hosted lobby behind their router firewall", "NAT Punchthrough"),
            ("When the host has bad internet everyone in the match lags too much", "Ping / RTT (Round-Trip Time)"),
            ("The game crashes when someone joins mid-match", "State Synchronization"),
            ("There is a visible seam between terrain tiles", "UV Seams"),
            ("Entering a new area freezes for ten seconds", "Level Streaming"),
            ("The gun loop clicks every time it repeats", "SFX (Sound Effects)"),
            ("The shadows have ugly stripes", "Shadow Acne"),
            ("Use a star pathfinding on the navigation grid", "A* (A-Star) Pathfinding"),
            ("The sword swing looks weak and has no punch when it connects", "Juice"),
            ("My punches feel weak", "Hitstop / Impact Freeze"),
            ("The sunset sky shows ugly stripes instead of a smooth gradient", "Dithering"),
            ("Distant water sparkles with jagged pixels when I move", "Anti-Aliasing (AA)"),
            ("The rock texture repeats along the cliff edge", "Texture bombing / anti-tiling"),
            ("The box stack slides across the floor and never stops", "Static & Dynamic Friction"),
            ("My save disappeared when the console crashed", "Atomic fsync Save-Swap & .bak Fallback"),
            ("The smoke has hard edges where it meets the floor", "Alpha Blending"),
            ("smoke cut off in a hard line at the ground", "Alpha Blending"),
            ("Do we need Steam AI disclosure for AI generated textures?", "Steam AI Disclosure Compliance (Jan 2026)"),
            ("My saves are missing on the console", "Cloud Saves"),
        )
        for q, want in positive_cases:
            terms = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(want, terms, f"{q!r} missed {want!r}: {terms}")

        for q, want_top1 in (
            ("The music cuts abruptly when combat starts", "Adaptive / Dynamic Music"),
            ("There is a visible seam between terrain tiles", "UV Seams"),
        ):
            got = [c["term"] for c in vt.translate(q, root=ROOT)["detected_concepts"]]
            self.assertEqual(got[0], want_top1, f"{q!r}: got {got}")

    def test_d2_explicit_provenance_recall_and_in_game_licence_precision(self) -> None:
        for q in D2_EXPLICIT_PROVENANCE_POS:
            self.assertTrue(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FN policy reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            self.assertFalse(res["vocabulary_translation"]["non_game_filtered"], f"falsely non-game filtered: {q!r}")
            self.assertIn("policy_analyst", [a["role_id"] for a in res["assignments"]], f"FN policy_analyst: {q!r}")
        for q in D2_BENIGN_LICENCE_AND_INTERNAL_NEGS:
            self.assertFalse(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FP policy reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            self.assertNotIn("policy_analyst", [a["role_id"] for a in res["assignments"]], f"FP policy_analyst: {q!r}")
            terms = {c["term"] for c in res["vocabulary_translation"]["detected_concepts"]}
            self.assertFalse(terms & LIC_TERMS, f"FP licensing concepts on {q!r}: {terms & LIC_TERMS}")
        for q in ("Is this asset store licence valid for a paid console release?",
                  "Check MIT license compliance for our third-party SDK"):
            self.assertIn("policy_analyst", [a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]], q)
        brand_q = "Can the player wear a Lakers jersey in streetball mode?"
        self.assertTrue(vg.is_licensing_clearance_prompt(brand_q.lower(), raw_prompt=brand_q))
        self.assertFalse(vg.is_licensing_clearance_prompt(brand_q.lower(), raw_prompt=""))

    def test_d3_real_world_film_tv_media_filter_preserves_game_context(self) -> None:
        for q in D3_REAL_WORLD_MEDIA_TRAPS:
            res = so.route_prompt(ROOT, q)
            tr = res["vocabulary_translation"]
            self.assertTrue(tr["non_game_filtered"], f"media trap not filtered: {q!r}")
            self.assertEqual((tr["non_game_confidence"], tr["detected_concepts"]), ("high", []), q)
            self.assertEqual([a["role_id"] for a in res["assignments"]], ["game_director"], q)
        for q, expected_any in D3_GAME_MEDIA_COUNTERPARTS:
            res = so.route_prompt(ROOT, q)
            self.assertFalse(res["vocabulary_translation"]["non_game_filtered"], q)
            self.assertTrue({a["role_id"] for a in res["assignments"]} & expected_any, q)
        for q in ("The merchant's eyebrows twitch", "The credits video is blurry on the big TV",
                  "My game drops frames when OBS is recording"):
            self.assertFalse(vt.translate(q, root=ROOT)["non_game_filtered"], q)

    def test_d4_alias_resolution_and_qualified_definitional_rank1(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        mt = lambda s: [e["term"] for e in vm.match_prompt(s, idx, limit=5)["entries"]]
        for alias, owner in D4_BARE_ALIAS_RECOVERIES:
            self.assertIn(owner, mt(alias), alias)
            self.assertIn(owner, mt(f"what is {alias}"), alias)
        for alias, owner in D4_SHORT_DEF_ALIASES:
            self.assertIn(owner, mt(f"what is {alias}"), alias)
        for q, want_top1 in (
            ("what is foot skating in animation", "Foot Skating / Sliding Threshold (<= 1 cm)"),
            ("what is bloom in post processing", "Bloom"), ("what is culling in rendering", "Frustum Culling"),
            ("what is depth of field in camera", "Depth of Field (DoF)"),
            ("what is lockstep in multiplayer", "Lockstep (Deterministic)"),
            ("what is a star in pathfinding", "A* (A-Star) Pathfinding"),
        ):
            got = mt(q)
            self.assertTrue(got and got[0] == want_top1, f"{q!r}: expected #1 {want_top1!r}, got {got}")
        self.assertFalse(set(mt("An early jump cut between two shots")) & {"Jump Buffering", "Variable Jump Height"})

    def test_d5_owner_non_regression_config_caps_and_five_entrypoint_parity(self) -> None:
        owner_gate: tuple[tuple[str, set[str]], ...] = (
            ("Do we need a license to play this song in our game?", {"policy_analyst"}),
            ("Does the dialogue break copyright if it quotes a movie?", {"policy_analyst"}),
            ("The sword swing looks weak and has no punch when it connects", {"systems_designer"}),
            ("My punches feel weak", {"systems_designer"}),
            ("The bow feels weak compared to every other weapon", {"systems_designer"}),
            ("The sunset sky shows ugly stripes instead of a smooth gradient", {"technical_artist"}),
            ("Distant water sparkles with jagged pixels when I move", {"technical_artist"}),
            ("The rock texture repeats along the cliff edge", {"technical_artist"}),
            ("The screen freezes for a split second the first time each spell effect appears on screen",
             {"game_programmer", "technical_artist"}),
            ("When the host has bad internet everyone in the match lags too much", {"netcode_backend_engineer"}),
            ("The game crashes when someone joins mid-match", {"netcode_backend_engineer"}),
            ("The gun loop clicks every time it repeats", {"audio_director"}),
            ("Our game's launch trailer color grading looks washed out on YouTube", {"technical_artist"}),
            ("Our internet usage is too high with 60 players in a match", {"netcode_backend_engineer"}),
            ("The queue takes forever and then the match crashes", {"netcode_backend_engineer", "account_engineer"}),
            ("This gun feels weak because it needs ten shots to kill anything", {"systems_designer"}),
            ("My saves are missing on the console", {"account_engineer"}),
        )
        for q, req_roles in owner_gate:
            got_roles = {a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]}
            self.assertTrue(req_roles <= got_roles, f"owner regression on {q!r}: missing {req_roles - got_roles}")

        self.assertFalse(hasattr(vr, "SPLASH_UI_RE"))
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for key in ("splash_screen", "billboard", "hard_soft_edges"):
            self.assertIn(key, idx["disambiguation_guards"])
        for rel, cap_lines in (
            ("scripts/vocab_guards.py", 350), ("scripts/vocab_matcher.py", 400),
            ("scripts/vocab_retrieval.py", 400), ("scripts/vocab_translator.py", 400),
            ("scripts/routing_guards.py", 250), ("scripts/test_phase1_r12_polish.py", 395),
        ):
            lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), cap_lines, f"{rel}: {len(lines)} > {cap_lines}")
            self.assertLessEqual(max(len(ln) for ln in lines), 120, f"{rel}: line > 120")

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        probes = (
            "NPCs all walk in perfect lockstep", "The music cuts abruptly when combat starts",
            "The sword swing looks weak and has no punch when it connects",
            "The sunset sky shows ugly stripes instead of a smooth gradient",
            "My livestream on Twitch keeps dropping frames",
            "Got the explosion sound from a random website, is that fine to release?", "what is a star",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])
            for q in probes:
                vt_t = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
                hk_t = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
                lt_t = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
                p_lt = subprocess.run(
                    [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"),
                     "--symptom", q, "--limit", "5", "--format", "json"],
                    cwd=str(bdir), env=env, capture_output=True, check=False,
                )
                self.assertEqual(p_lt.returncode, 0, p_lt.stderr.decode("utf-8", "replace"))
                b_lt = [e["term"] for e in json.loads(p_lt.stdout.decode("utf-8"))["entries"]]
                p_hk = subprocess.run(
                    [sys.executable, "-B", "-I", str(bdir / "scripts/vocab_hook.py")],
                    input=json.dumps({"prompt": q}), text=True,
                    cwd=str(bdir), env=env, capture_output=True, check=False,
                )
                self.assertEqual(p_hk.returncode, 0, p_hk.stderr)
                ctx_txt = json.loads(p_hk.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")
                b_hk = [ln[2:].split(" [", 1)[0] for ln in ctx_txt.splitlines() if ln.startswith("- ")]
                self.assertEqual((vt_t, vt_t, vt_t, vt_t), (hk_t, lt_t, b_lt, b_hk), q)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])


if __name__ == "__main__":
    unittest.main()
