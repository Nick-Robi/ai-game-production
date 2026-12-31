#!/usr/bin/env python3
from __future__ import annotations

import argparse, functools, json, os, re, subprocess, sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import contract_reader as dc
from scripts import repository_discovery as cr
from scripts.repository_frontmatter import normalize_write_glob, profile_errors
from scripts import grading_rubric as gr
from scripts import game_knowledge
from scripts import model_efficiency as me
from scripts import routing_guards as rg
from scripts import skill_routing as sr
from scripts import vocab_translator as vt
from scripts.colab_compute_guards import COLAB_BLACKWELL_CAPABILITY, colab_compute_for_pipeline, format_colab_compute_markdown_lines, get_colab_blackwell_directive
from scripts.mobile_audit_helpers import mobile_pipeline_stages
from scripts.option1_3d_guards import load_all_mcp_servers
from scripts.ue58_guards import append_engine_refs_markdown, apply_brief_guards, format_effort_and_refs, select_engine_references

SCHEMA_VERSION = "1.0.0"
TOOLKIT_CATALOG_RELPATH = ".agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json"
ORCH_CONTRACT_SCHEMA_VERSION = "2.0.0"

GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
VALID_VERDICTS = frozenset({"PASS", "FAIL", "HOLD"})
VALID_EFFORT_TIERS = ("Tier 0", "Tier 1", "Tier 2", "Tier 3")
HEAD_AGENT_ROLES = ("production_orchestrator", "game_director", "studio_curator")
CODE_WRITING_ROLES = frozenset({
    "game_programmer", "engine_harness_engineer", "netcode_backend_engineer", "gameplay_ai_pcg_engineer",
    "account_engineer", "technical_artist", "technical_animator", "vfx_artist", "autonomous_qa_engineer",
    "release_engineer", "ci_expert", "studio_curator", "ai_pipeline_artist",
})


def _is_code_writing_role(role_id: str, rec: AgentRecord, oracles: list[str]) -> bool:
    if rec.read_only:
        return False
    return role_id in CODE_WRITING_ROLES or any("comment_rules.ts" in cmd for cmd in oracles)


VISUAL_3D_UI_GRADING_ROLES = frozenset({
    "character_artist", "environment_artist", "technical_artist", "technical_animator", "gameplay_animator",
    "ai_pipeline_artist", "hunyuan3d_specialist", "2d_art_animation_specialist", "vfx_artist",
    "cinematics_trailer_director", "art_director", "ui_designer", "ux_researcher", "vork_specialist",
})
VALID_PIPELINES = (
    "3d-character", "3d-prop", "gameplay", "ui-web", "mobile-game",
    "audio-voice", "narrative-l10n", "security-release", "studio-maintenance",
)
PIPELINE_DESCRIPTIONS: dict[str, str] = {
    "3d-character": "Canonical non-redundant 6-stage 3D character production DAG from reference and legal gates through Blender QA and cross-family market grading.",
    "3d-prop": "Canonical 3D prop and modular kit authoring DAG with hardsurface/sculpt route selection, Blender QA, and market grading.",
    "gameplay": "Gameplay systems, engine implementation, deterministic replay/playtest verification, and grading DAG.",
    "ui-web": "Non-redundant UI/HUD/web authoring DAG separating surface direction, motion physics, static micro-craft, anti-slop scanning, and grading.",
    "mobile-game": "Full-stack iOS & Android mobile game architecture, 16 KB/Xcode 26 build packaging, store compliance, and 15-min sustained thermal soak DAG.",
    "audio-voice": "Commercial-safe audio and voice authoring, manifest validation, loudness/compliance verification, and grading DAG.",
    "narrative-l10n": "Narrative authoring, branching dialogue validation, localization/pseudo-l10n auditing, and grading DAG.",
    "security-release": "Zero-trust security audit, third-party legal compliance, release packaging, and CI verification DAG.",
    "studio-maintenance": "Studio ecosystem curation, pipeline/capability audit, wiki index synchronization, and strict benchmark verification DAG.",
}
CROSS_FAMILY_REVIEW_ROLES = frozenset({
    "security_engineer", "policy_analyst", "qa_lead", "art_director", "character_artist",
    "ui_designer", "game_director", "studio_curator", "telemetry_analyst",
})
EXCLUDED_HARNESS_GLOBAL_SKILLS = frozenset({
    "swarm", "swarm_monitor", "swarm_pane", "swarm_narrator", "conversations", "migrate-workflows",
    "plugin", "run-workflow", "ui-plugin-navigation", "agy-customizations", "antigravity-guide", "compact-window",
})
PERSONAL_PATH_SCRUB_RE = re.compile(
    r"(?:[A-Za-z]:\\(?:Users|T3Projects|T3Worktrees)[^\s\"'`]+|/(?:Users|home)/[^\s\"'`]+)"
)
LOCAL_PRECEDENCE_RULE = "Local .agents/skills/<name> always overrides same-named global skills"
GAME_CORE_GLOBAL_SKILLS = frozenset({
    "image-to-sculpt", "meshoptimizer", "geometry-script", "gamedev-pipeline-router", "deep-research", "gemini-frontend-design",
})
PRIORITY_GLOBAL_SKILLS = frozenset({
    "blender-asset-qa", "blender-workflow-recipes", "blender-character-rigging", "blender-retopology-uv",
    "blender-texture-baking", "blender-export-pipelines", "blender-hardsurface-modeling", "blender-sculpting",
    "blender-pbr-materials", "blender-texturing", "blender-game-optimization", "blender-stylized-npr",
    "blender-geometry-nodes", "image-to-sculpt", "meshoptimizer", "geometry-script",
    "gamedev-pipeline-router", "deep-research", "gemini-frontend-design",
})
ADVISORY_GLOBAL_TOOLKITS: tuple[dict[str, Any], ...] = (
    {"name": "blender-asset-qa", "category": "global_3d_qa", "description": "Mandatory Blender 5.3 geometry, normal, z-fighting, floating-part, UV, skinning, and multi-angle review sheet QA gate with Market-Calibrated Grading.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-workflow-recipes", "category": "global_3d_workflow", "description": "End-to-end Blender 5.3 playbooks chaining modeling, retopo, baking, rigging, and QA gates.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-character-rigging", "category": "global_3d_rigging", "description": "Blender 5.3 Rigify metarig fit/generate, skinning, deformation stress poses, and game export skeletons.", "domains": ["realistic_3d_humanoid", "stylized_3d_character"]},
    {"name": "blender-retopology-uv", "category": "global_3d_retopo_uv", "description": "Blender 5.3 quad retopology, seam unwrapping, pixel-margin UV packing, and texel density calibration.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-texture-baking", "category": "global_3d_baking", "description": "Blender 5.3 Cycles high-to-low normal, AO, curvature, base color, roughness, and ORM channel baking.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-export-pipelines", "category": "global_3d_export", "description": "Verified Blender 5.3 GLB/FBX/USD export presets for Godot 4, Unity 6, Unreal Engine 5, and Web Three.js.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-hardsurface-modeling", "category": "global_3d_modeling", "description": "Blender 5.3 hard-surface and prop modeling with non-destructive modifier stacks and weighted normals.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-sculpting", "category": "global_3d_sculpt", "description": "Blender 5.3 organic sculpting, voxel remesh, multires, and sculpt-to-game handoff.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-pbr-materials", "category": "global_3d_materials", "description": "Blender 5.3 PBR metal/roughness materials, ORM channel packing, and AgX/Khronos color management.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-texturing", "category": "global_3d_materials", "description": "Blender 5.3 smart-material wear/grime layers, decals, trim sheets, and game texture baking.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-game-optimization", "category": "global_3d_optimization", "description": "Real-time triangle/material/bone budgets, LOD chains, atlasing, and collision proxies in Blender 5.3.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-stylized-npr", "category": "global_3d_materials", "description": "Blender 5.3 cel/toon shading, custom anime face normals, and inverted-hull outlines.", "domains": ["stylized_3d_character", "3d_prop_environment"]},
    {"name": "blender-geometry-nodes", "category": "global_3d_procedural", "description": "Blender 5.3 Geometry Nodes fields, scattering, procedural assets, and modifier tools.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "image-to-sculpt", "category": "global_3d_sculpt", "description": "Single-image watertight 3D sculpt reconstruction measured against normals, depth, and silhouettes with Blender replay.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]},
    {"name": "meshoptimizer", "category": "global_3d_optimization", "description": "Native gltfpack CLI mesh simplification, vertex cache optimization, quantization, and KTX2/WebP compression.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "engineering_code"]},
    {"name": "deep-research", "category": "global_research", "description": "Evidence-backed primary-source research gate for validating novel pipelines and redesigning <5.0/10 DISCARD methods.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "web_app_ui", "engineering_code", "writing_narrative_spec"]},
    {"name": "gemini-frontend-design", "category": "global_ui_design", "description": "Custom SaaS/workspace web UI design system and typography craft.", "domains": ["web_app_ui"]},
    {"name": "gamedev-pipeline-router", "category": "global_gamedev_routing", "description": "Cross-engine game development skill routing across Godot, Unity, Unreal, Three.js, and Blender pipelines.", "domains": ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "engineering_code"]},
)
PORTABLE_GLOBAL_TOOLKITS = ADVISORY_GLOBAL_TOOLKITS

POD_DEFINITIONS: dict[str, dict[str, Any]] = {
    "direction_governance": {"label": "Pod 1 · Direction, Orchestration & Curation", "roles": ("production_orchestrator", "game_director", "studio_curator")},
    "engineering_harness": {"label": "Pod 2 · Core Engineering, Netcode, AI/PCG & Harness", "roles": ("game_programmer", "engine_harness_engineer", "netcode_backend_engineer", "gameplay_ai_pcg_engineer", "account_engineer", "telemetry_analyst")},
    "design_narrative": {"label": "Pod 3 · Systems, Level, Economy & Narrative Design", "roles": ("systems_designer", "level_designer", "economy_designer", "narrative_designer")},
    "art_audio_content": {
        "label": "Pod 4 · Visual Art, 2D/3D, Rig/Anim, VFX, Cinematics & Audio/VO",
        "roles": (
            "art_director",
            "ai_pipeline_artist",
            "hunyuan3d_specialist",
            "vork_specialist",
            "2d_art_animation_specialist",
            "technical_artist",
            "character_artist",
            "technical_animator",
            "gameplay_animator",
            "environment_artist",
            "vfx_artist",
            "cinematics_trailer_director",
            "asset_scraper",
            "audio_director",
            "voice_director",
        ),
    },
    "ux_compliance_qa_release": {
        "label": "Pod 5 · UX/UI, L10n, Security/Policy, Publishing, QA, Playtest & Release",
        "roles": (
            "ux_researcher",
            "ui_designer",
            "localization_lead",
            "security_engineer",
            "policy_analyst",
            "publishing_strategist",
            "autonomous_qa_engineer",
            "qa_lead",
            "playtester_genre_savant",
            "playtester_casual_newcomer",
            "playtester_chaos_breaker",
            "playtester_story_explorer",
            "playtester_accessibility_ergonomist",
            "release_engineer",
            "ci_expert",
        ),
    },
}

PLAYTESTER_ROLES: tuple[str, ...] = (
    "playtester_genre_savant",
    "playtester_casual_newcomer",
    "playtester_chaos_breaker",
    "playtester_story_explorer",
    "playtester_accessibility_ergonomist",
)

ROLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "production_orchestrator": ("orchestrate", "delegate", "wave", "triage", "routing", "workflow", "multi-agent"),
    "game_director": ("milestone", "greenlight", "design razor", "cut order", "scope", "pillar", "vision", "creative direction", "m0", "m4"),
    "studio_curator": ("studio-updates", "update studio", "refresh skills", "submodule", "model catalog", "mcp bridge", "curator", "stale"),
    "game_programmer": ("nedo", "gameplay", "simulation", "fixed-tick", "input", "save", "godot", "unity", "unreal", "three.js", "vite", "ecs", "player controller", "c++", "rust", "zig", "gdscript", "c#", "mobile", "touch", "safe area", "anr", "gameactivity", "capacitor"),
    "engine_harness_engineer": ("harness", "headless", "replay", "input tape", "render diff", "mcp bridge", "batchmode", "gut", "uat", "playwright", "adb", "bundletool", "xcodebuild", "maestro", "mobile harness"),
    "netcode_backend_engineer": ("multiplayer", "netcode", "rollback", "ggpo", "dedicated server", "relay", "lag compensation", "enet", "webrtc", "webtransport", "sync", "desync"),
    "gameplay_ai_pcg_engineer": ("enemy ai", "behavior tree", "goap", "htn", "statetree", "navmesh", "eqs", "pcg", "procedural generation", "wfc", "aggression token"),
    "account_engineer": ("account", "cloud save", "login", "identity", "entitlement", "ledger", "uuidv7", "conflict ui", "receipt", "iap", "storekit", "play billing", "sign in with apple", "restore purchases"),
    "telemetry_analyst": ("telemetry", "analytics", "funnel", "ftue", "heatmap", "duckdb", "parquet", "a/b test", "cuped", "msprt", "cohort", "retention"),
    "systems_designer": ("core loop", "3cs", "game feel", "coyote", "hitstop", "combat tuning", "state machine", "progression", "balance", "mechanics"),
    "level_designer": ("level", "metric gym", "greybox", "blockout", "sightline", "encounter", "map", "dungeon", "pacing", "ldtk", "trenchbroom", "forma", "sculta", "manifold3d"),
    "economy_designer": ("economy", "currency", "faucet", "sink", "drop rate", "pity", "markov", "pricing", "loot", "monetization", "crafting cost"),
    "narrative_designer": ("story", "narrative", "dialogue", "quest", "lore", "storylet", "bark", "ink", "yarn", "worldbuilding", "script"),
    "art_director": ("art direction", "reference frame", "palette", "color script", "value hierarchy", "lut", "ocio", "capsule", "key art", "visual style"),
    "ai_pipeline_artist": ("comfyui", "trellis", "pixal3d", "birefnet", "material maker", "matfuse", "lora", "ai asset", "rtx 5080", "hdri", "pbr generation", "xatlas", "colab", "blackwell", "g4", "colab-safe-run", "nano banana"),
    "hunyuan3d_specialist": ("hunyuan", "hunyuan3d", "hy-3d", "hy3d", "tokenhub", "anime 3d", "cel-shaded", "mtoon", "liltoon", "vrm", "qremeshify"),
    "vork_specialist": ("vork", "slang", "headless render", "std/previs", "std/draft", "std/final", "std/path", "openpbr", "motion graphics", "turntable", "chunk-export", "vork session"),
    "2d_art_animation_specialist": ("2d", "sprite", "pixel art", "tileset", "autotile", "aseprite", "spine", "live2d", "rive", "atlas", "svg"),
    "technical_artist": ("shader", "glsl", "hlsl", "material", "pso", "lod", "hlod", "frame budget", "gpu", "ktx2", "skinning", "deformer", "tbdr", "astc", "thermal", "mobile gpu", "mali", "adreno", "metal"),
    "character_artist": ("character", "model", "silhouette", "blendshape", "arkit", "facs", "hair", "groom", "armor", "modular gear"),
    "technical_animator": ("rig", "control rig", "skinning", "weight", "retarget", "ik", "ragdoll", "cloth", "acl", "unirig", "skeleton"),
    "gameplay_animator": ("animation", "locomotion", "animgraph", "motion matching", "inertialization", "root motion", "viseme", "combat clip", "cascadeur"),
    "environment_artist": ("environment", "modular kit", "trim sheet", "decal", "lighting", "gi", "lumen", "foliage", "biome", "vista", "prop", "forma", "sculta", "manifold3d"),
    "vfx_artist": ("vfx", "particle", "niagara", "embergen", "flipbook", "vat", "explosion", "hit flash", "pse", "photosensitivity"),
    "cinematics_trailer_director": ("cutscene", "cinematic", "trailer", "camera rail", "sequencer", "cinemachine", "ffmpeg", "store reel", "teaser"),
    "asset_scraper": ("scrape", "cc0", "poly haven", "ambientcg", "kenney", "open license", "third-party asset", "quarantine", "spdx"),
    "ux_researcher": ("ux", "usability", "gur", "rite", "onboarding", "assist mode", "ergonomics", "10-ft", "accessibility audit", "cognitive load"),
    "ui_designer": ("ui", "hud", "menu", "frontend", "web app", "launcher", "portal", "design token", "tailwind", "react", "css", "typography", "icon", "safe area", "notch", "dynamic island", "thumb zone"),
    "audio_director": ("audio", "music", "sfx", "sound", "mix", "loudness", "lkfs", "wwise", "fmod", "haptic", "spatial audio", "adaptive music"),
    "voice_director": ("voice", "vo", "voiceover", "dub", "casting", "tts", "elevenlabs", "kokoro", "qwen3-tts", "rhubarb", "lipsync"),
    "localization_lead": ("localization", "l10n", "i18n", "translation", "pseudo-l10n", "rtl", "cjk", "thai", "mf2", "icu", "font subset"),
    "security_engineer": ("security", "stride", "anti-cheat", "auth", "pkce", "passkey", "owasp", "pickle", "vulnerability", "secret", "threat model"),
    "policy_analyst": ("policy", "legal", "gdpr", "coppa", "eu ai act", "c2pa", "sbom", "license", "compliance", "privacy", "esrb", "pegi", "iarc", "dsa", "cpc", "privacyinfo", "att", "ump", "families policy", "age signals", "account deletion"),
    "publishing_strategist": ("steam", "storefront", "wishlist", "next fest", "marketing", "market sizing", "launch", "gtm", "presskit", "utm", "capsule ctr", "app store", "google play", "mobile store", "aso", "soft launch"),
    "autonomous_qa_engineer": ("soak", "fuzz", "autopilot bot", "visual regression", "ssim", "psnr", "crash triage", "bot test", "automated qa"),
    "qa_lead": ("qa", "test plan", "sign-off", "triage", "certification", "trc", "xr", "lotcheck", "steam deck verified", "bug", "regression", "android vitals", "jetsam", "thermal soak", "mobile cert"),
    "playtester_genre_savant": ("playtest", "genre mastery", "frame data", "meta", "skill ceiling", "benchmark comp"),
    "playtester_casual_newcomer": ("playtest", "newcomer", "casual", "blind ftue", "first 5 minutes", "jargon"),
    "playtester_chaos_breaker": ("playtest", "exploit", "sequence break", "oob", "dupe", "soft-lock", "glitch", "chaos"),
    "playtester_story_explorer": ("playtest", "story immersion", "backtracking", "dialogue flag", "lore check", "completionist"),
    "playtester_accessibility_ergonomist": ("playtest", "accessibility", "zero-mouse", "colorblind", "subtitles", "one-handed", "screen reader"),
    "release_engineer": ("release", "release build", "package", "packaging", "steampipe", "butler", "canary", "rollback", "symbol server", "elf alignment", "profile", "deploy", "mobile", "android", "ios", "aab", "apk", "ipa", "xcode", "testflight", "fastlane", "google play", "app store"),
    "ci_expert": ("ci", "cd", "github actions", "gitlab ci", "workflow", "pipeline", "actionlint", "cache", "oidc", "runner"),
}

ROLE_DEFAULT_ORACLES: dict[str, tuple[str, ...]] = {
    "production_orchestrator": ("python scripts/studio_orchestrator.py audit-roster --format json", "python scripts/check_repository.py"),
    "game_director": ("python scripts/check_repository.py", "python scripts/engine_qa_pipeline.py audit-playtest --require-full-panel"),
    "studio_curator": ("python scripts/studio_curator.py check --format markdown", "python scripts/model_efficiency.py audit", "python scripts/studio_benchmark.py --strict"),
    "game_programmer": ("python scripts/engine_qa_pipeline.py verify-replay", "node scripts/comment_rules.ts --staged"),
    "engine_harness_engineer": ("python scripts/engine_qa_pipeline.py verify-replay", "python scripts/check_repository.py"),
    "netcode_backend_engineer": ("python scripts/engine_qa_pipeline.py audit-netcode", "python scripts/engine_qa_pipeline.py verify-replay"),
    "gameplay_ai_pcg_engineer": ("python scripts/engine_qa_pipeline.py audit-pcg", "python scripts/economy_systems_harness.py audit-3cs"),
    "account_engineer": ("python scripts/release_compliance_pipeline.py verify-privacy", "node scripts/comment_rules.ts --staged"),
    "telemetry_analyst": ("python scripts/telemetry_pipeline.py validate", "python scripts/telemetry_pipeline.py srm"),
    "systems_designer": ("python scripts/economy_systems_harness.py audit-3cs", "python scripts/economy_systems_harness.py prd-constant"),
    "level_designer": ("python scripts/engine_qa_pipeline.py audit-pcg",),
    "economy_designer": ("python scripts/economy_systems_harness.py simulate", "python scripts/economy_systems_harness.py audit-economy"),
    "narrative_designer": ("python scripts/narrative_l10n_pipeline.py audit-dialogue",),
    "art_director": ("python scripts/visual_pipeline.py audit-palette", "python scripts/visual_pipeline.py audit-image"),
    "ai_pipeline_artist": ("python scripts/visual_pipeline.py verify --require-c2pa", "python scripts/asset_pipeline.py legal-brief --format markdown"),
    "hunyuan3d_specialist": ("python scripts/hunyuan3d_pipeline.py preflight --model hy-3d-3.6", "python scripts/asset_pipeline.py legal-brief --format markdown"),
    "vork_specialist": ("python scripts/vork_pipeline.py doctor", "python scripts/vork_pipeline.py license-check"),
    "2d_art_animation_specialist": ("python scripts/visual_pipeline.py audit-image --check-pot --check-alpha-coverage",),
    "technical_artist": ("python scripts/shader_vfx_pipeline.py toolkit-audit", "python scripts/visual_pipeline.py audit-image"),
    "character_artist": ("python scripts/visual_pipeline.py verify --require-c2pa", "python scripts/rig_pipeline.py validate"),
    "technical_animator": ("python scripts/rig_pipeline.py validate",),
    "gameplay_animator": ("python scripts/rig_pipeline.py validate",),
    "environment_artist": ("python scripts/visual_pipeline.py audit-image",),
    "vfx_artist": ("python scripts/shader_vfx_pipeline.py audit-pse", "python scripts/shader_vfx_pipeline.py audit-vfx-budget"),
    "cinematics_trailer_director": ("python scripts/shader_vfx_pipeline.py audit-pse", "python scripts/release_compliance_pipeline.py audit-storefront"),
    "asset_scraper": ("python scripts/asset_pipeline.py verify", "python scripts/asset_pipeline.py legal-brief --format markdown"),
    "ux_researcher": ("python scripts/engine_qa_pipeline.py audit-focus-graph",),
    "ui_designer": ("python scripts/visual_pipeline.py audit-palette", "python scripts/visual_pipeline.py audit-image"),
    "audio_director": ("python scripts/voice_audio_pipeline.py analyze-wav", "python scripts/voice_audio_pipeline.py check-model"),
    "voice_director": ("python scripts/voice_audio_pipeline.py validate-manifest", "python scripts/voice_audio_pipeline.py analyze-wav"),
    "localization_lead": ("python scripts/narrative_l10n_pipeline.py audit-l10n", "python scripts/narrative_l10n_pipeline.py pseudo-l10n"),
    "security_engineer": ("python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share",),
    "policy_analyst": ("python scripts/release_compliance_pipeline.py audit-ai-compliance", "python scripts/asset_pipeline.py legal-brief --format markdown"),
    "publishing_strategist": ("python scripts/release_compliance_pipeline.py audit-storefront",),
    "autonomous_qa_engineer": ("python scripts/engine_qa_pipeline.py diff-frames", "python scripts/engine_qa_pipeline.py verify-replay"),
    "qa_lead": ("python scripts/engine_qa_pipeline.py audit-playtest --require-full-panel", "python scripts/check_repository.py"),
    "playtester_genre_savant": ("python scripts/engine_qa_pipeline.py audit-playtest",),
    "playtester_casual_newcomer": ("python scripts/engine_qa_pipeline.py audit-playtest",),
    "playtester_chaos_breaker": ("python scripts/engine_qa_pipeline.py audit-playtest",),
    "playtester_story_explorer": ("python scripts/engine_qa_pipeline.py audit-playtest",),
    "playtester_accessibility_ergonomist": ("python scripts/engine_qa_pipeline.py audit-playtest",),
    "release_engineer": ("python scripts/release_compliance_pipeline.py audit-elf-alignment", "python scripts/release_compliance_pipeline.py audit-sbom"),
    "ci_expert": ("python scripts/check_repository.py", "python scripts/studio_benchmark.py --strict", "python scripts/studio_curator.py check"),
}

ASSET_LEGAL_TRIGGERS = ("asset", "scrape", "cc0", "poly haven", "ambientcg", "kenney", "hunyuan", "comfyui", "trellis", "ai art", "3d model", "elevenlabs", "synthetic voice", "third-party", "texture pack", "soundbank")
SECURITY_TRIGGERS = ("auth", "login", "account", "cloud save", "ledger", "payment", "iap", "netcode", "multiplayer", "server", "mcp", "secret", "pickle", "anti-cheat")
OWNER_ESCALATION_TRIGGERS = ("budget", "pricing", "monetization", "store launch", "public release", "age rating", "esrb", "pegi", "iarc", "commercial license", "enterprise license", "contract", "legal sign-off", "target market", "cut order")
DEEP_RESEARCH_TRIGGERS = ("orchestration prompt", "best prompt", "research", "benchmark", "new engine", "compare", "evaluate", "calibrate", "novel", "architecture", "state of the art", "2026")
STUDIO_META_TRIGGERS = ("studio-updates", "update studio", "refresh skills", "submodule", "model catalog", "curator", ".gemini/", ".agents/skills", "wiki/", "studio_benchmark")
PLAYTEST_PANEL_TRIGGERS = ("full playtest", "playtest panel", "all playtesters", "5 playtesters", "5-playtester", "five playtesters", "playtest the game")
M0_DISCOVERY_PRIORITY: dict[str, int] = {
    "game_director": 10,
    "systems_designer": 9,
    "game_programmer": 8,
    "economy_designer": 8,
    "art_director": 7,
    "policy_analyst": 7,
}


@dataclass(frozen=True)
class AgentRecord:
    role_id: str
    description: str
    pod_id: str
    pod_label: str
    model: str
    capability_tier: str
    fallback_model: str
    thinking_level: str
    swarm_alternatives: dict[str, str]
    read_only: bool
    skills: tuple[str, ...]
    tools: tuple[str, ...]
    write_globs: tuple[str, ...]
    mcp: tuple[str, ...]
    independent_reviewers: tuple[str, ...]
    tools_declared: bool = True


def pod_for_role(role_id: str) -> tuple[str, str]:
    for pod_id, info in POD_DEFINITIONS.items():
        if role_id in info["roles"]:
            return pod_id, str(info["label"])
    return "unassigned", "Unassigned Pod"


def parse_roster_reviewers(root: Path, valid_roles: set[str]) -> dict[str, tuple[str, ...]]:
    roster_path = root / "studio/ROSTER.md"
    if not roster_path.is_file():
        return {}
    mapping: dict[str, tuple[str, ...]] = {}
    for line in roster_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.startswith("| Role ID") or stripped.startswith("|---"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 5:
            continue
        m = re.match(r"\[([a-z0-9_]+)\]\([^)]+\)", cells[0])
        if not m:
            continue
        role_id = m.group(1)
        review_col = cells[4]
        found: list[str] = []
        for token in re.findall(r"`([a-z0-9_]+)`", review_col):
            if token in valid_roles and token != role_id and token not in found:
                found.append(token)
        mapping[role_id] = tuple(found)
    return mapping


@functools.lru_cache(maxsize=512)
def _parse_frontmatter_json(text: str) -> tuple[str, str] | None:
    parsed = cr.parse_frontmatter(text)
    return None if parsed is None else (json.dumps(parsed[0], ensure_ascii=False), parsed[1])


def _parse_frontmatter_cached(text: str) -> tuple[dict[str, Any], str] | None:
    cached = _parse_frontmatter_json(text)
    return None if cached is None else (json.loads(cached[0]), cached[1])


def load_studio_agents(root: Path, *, catalog: dict[str, Any] | None = None) -> dict[str, AgentRecord]:
    agents_dir = root / ".gemini/agents"
    profiles = sorted(agents_dir.glob("*.md")) if agents_dir.is_dir() else []
    valid_roles = {p.stem for p in profiles}
    reviewer_map = parse_roster_reviewers(root, valid_roles)
    role_routing: dict[str, dict[str, Any]] = {}
    try:
        role_routing = me.build_role_routing_map(catalog if catalog is not None else me.load_catalog(root))
    except (OSError, ValueError, json.JSONDecodeError):
        role_routing = {}
    records: dict[str, AgentRecord] = {}
    for prof in profiles:
        parsed = _parse_frontmatter_cached(prof.read_text(encoding="utf-8"))
        if parsed is None:
            raise ValueError(f"{prof.name}: invalid or missing frontmatter")
        data, _ = parsed
        role_id = prof.stem
        if errors := profile_errors(data, role_id, audit_globs=True):
            raise ValueError(f"{prof.name}: {', '.join(errors)}")
        pod_id, pod_label = pod_for_role(role_id)
        raw_alts = data.get("swarm_alternatives")
        alts = {str(k): str(v) for k, v in raw_alts.items()} if isinstance(raw_alts, dict) else {}
        reviewers = reviewer_map.get(role_id, ())
        if not reviewers:
            fallback_rev = "game_director" if role_id == "qa_lead" else "qa_lead"
            if fallback_rev in valid_roles and fallback_rev != role_id:
                reviewers = (fallback_rev,)
        cap_tier = str(data.get("capability_tier", "")).strip()
        if not cap_tier and role_id in role_routing:
            cap_tier = str(role_routing[role_id].get("capability_tier", "balanced_workhorse"))
        if not cap_tier:
            cap_tier = "balanced_workhorse"
        records[role_id] = AgentRecord(
            role_id=role_id,
            description=str(data.get("description", "")).strip(),
            pod_id=pod_id,
            pod_label=pod_label,
            model=str(data.get("model", "inherit")).strip(),
            capability_tier=cap_tier,
            fallback_model=str(data.get("fallback_model", "")).strip(),
            thinking_level=str(data.get("thinking_level", "medium")).strip(),
            swarm_alternatives=alts,
            read_only=not data.get("write_globs"),
            skills=tuple(str(s).strip() for s in (data.get("skills") or []) if str(s).strip()),
            tools=tuple(str(t).strip() for t in (data.get("tools") or []) if str(t).strip()),
            write_globs=tuple(normalize_write_glob(g) for g in data.get("write_globs", ())),
            mcp=tuple(str(m).strip() for m in (data.get("mcp") or []) if str(m).strip()),
            independent_reviewers=reviewers,
            tools_declared="tools" in data,
        )
    return records


def _overlap(left: list[str] | str, right: list[str] | str, many: str) -> bool:
    pending = [(0, 0)]
    seen = set()
    while pending:
        i, j = pending.pop()
        if (i, j) in seen:
            continue
        seen.add((i, j))
        if i == len(left) and j == len(right):
            return True
        a = left[i] if i < len(left) else None
        b = right[j] if j < len(right) else None
        if a == many:
            pending.append((i + 1, j))
        if b == many:
            pending.append((i, j + 1))
        if a is None or b is None:
            continue
        if a == many or b == many:
            pending.append((i + (a != many), j + (b != many)))
        elif a == b or (many == "*" and "?" in (a, b)) or (many == "**" and _overlap(a, b, "*")):
            pending.append((i + 1, j + 1))
    return False


def _glob_parts(pattern: str) -> list[str]:
    norm = pattern.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.casefold().split("/") if norm else []


def globs_overlap(glob_a: str, glob_b: str) -> bool:
    left, right = _glob_parts(glob_a), _glob_parts(glob_b)
    return bool(left and right) and _overlap(left, right, "**")


def find_write_conflicts(agents: dict[str, AgentRecord], roles: list[str]) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    writers = [r for r in roles if r in agents and not agents[r].read_only]
    for i, role_a in enumerate(writers):
        for role_b in writers[i + 1 :]:
            overlaps: list[dict[str, str]] = []
            for ga in agents[role_a].write_globs:
                for gb in agents[role_b].write_globs:
                    if globs_overlap(ga, gb):
                        overlaps.append({"glob_a": ga, "glob_b": gb})
            if overlaps:
                conflicts.append(
                    {
                        "role_a": role_a,
                        "role_b": role_b,
                        "overlapping_globs": overlaps,
                    }
                )
    return conflicts


def _require_dispatch_scope(record: AgentRecord) -> None:
    if record.write_globs and not record.tools and not record.tools_declared:
        raise ValueError(f"{record.role_id}.md: write_globs require a write tool")


def schedule_wave(root: Path, roles: list[str], *, agents: dict[str, AgentRecord] | None = None) -> dict[str, Any]:
    if agents is None:
        agents = load_studio_agents(root)
    unique_roles: list[str] = []
    for r in roles:
        cleaned = r.strip()
        if cleaned and cleaned not in unique_roles:
            unique_roles.append(cleaned)
    unknown = [r for r in unique_roles if r not in agents]
    valid_roles = [r for r in unique_roles if r in agents]
    for role in valid_roles:
        _require_dispatch_scope(agents[role])
    conflicts = find_write_conflicts(agents, valid_roles)
    adjacency: dict[str, set[str]] = {r: set() for r in valid_roles}
    for c in conflicts:
        adjacency[c["role_a"]].add(c["role_b"])
        adjacency[c["role_b"]].add(c["role_a"])

    writers = [r for r in valid_roles if not agents[r].read_only]
    readers = [r for r in valid_roles if agents[r].read_only]

    writer_waves: list[list[str]] = []
    for writer in writers:
        placed = False
        for wave in writer_waves:
            if all(existing not in adjacency[writer] for existing in wave):
                wave.append(writer)
                placed = True
                break
        if not placed:
            writer_waves.append([writer])

    scheduled_waves: list[dict[str, Any]] = []
    for idx, wave_roles in enumerate(writer_waves, 1):
        workspace_mode = "share" if len(wave_roles) > 1 else "inherit"
        scheduled_waves.append(
            {
                "wave_index": idx,
                "phase": "execution_writers",
                "workspace_isolation": workspace_mode,
                "roles": wave_roles,
            }
        )
    if readers:
        scheduled_waves.append(
            {
                "wave_index": len(scheduled_waves) + 1,
                "phase": "read_only_review_and_playtest",
                "workspace_isolation": "inherit",
                "roles": readers,
            }
        )

    writer_set = set(writers)
    reviewers = {role: rg.independent_reviewer(role, agents, writer_set) for role in valid_roles}

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": bool(unique_roles) and not unknown,
        "requested_roles": unique_roles,
        "unknown_roles": unknown,
        "has_writer_conflicts": len(conflicts) > 0,
        "conflicts": conflicts,
        "scheduled_waves": scheduled_waves,
        "reviewer_by_role": reviewers,
        "recommended_independent_reviewers": list(dict.fromkeys(reviewers[r] for r in writers)),
    }


def _keyword_hits(prompt_lower: str, keywords: tuple[str, ...]) -> list[str]:
    hits: list[str] = []
    for kw in keywords:
        if " " in kw or "/" in kw or "-" in kw or "." in kw:
            if kw in prompt_lower:
                hits.append(kw)
        else:
            if re.search(rf"\b{re.escape(kw)}\b", prompt_lower):
                hits.append(kw)
    return hits


def _grading_domain_for_role(role_id: str) -> str:
    if role_id in {"character_artist", "hunyuan3d_specialist", "technical_animator", "gameplay_animator"}:
        return "stylized_3d_character"
    if role_id in {"environment_artist"}:
        return "3d_prop_environment"
    if role_id in {"art_director", "ai_pipeline_artist", "2d_art_animation_specialist", "vfx_artist", "cinematics_trailer_director", "vork_specialist"}:
        return "realistic_3d_humanoid"
    if role_id in {"ui_designer", "ux_researcher"}:
        return "web_app_ui"
    if role_id in {"narrative_designer", "localization_lead", "policy_analyst", "publishing_strategist"}:
        return "writing_narrative_spec"
    return "engineering_code"


def _resolve_role_summary(
    role_id: str,
    catalog: dict[str, Any],
    *,
    allow_any_model: bool = False,
    prompt: str = "",
    profile_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    effective_prompt = "use any model available" if allow_any_model else prompt
    res = me.resolve_role_model(
        role_id,
        catalog,
        prompt=effective_prompt,
        preferred_provider="gemini",
        profile_meta=profile_meta,
    )
    base_policy = str(catalog.get("default_provider_policy", "gemini_first_adaptive")).strip()
    if base_policy not in cr.VALID_PROVIDER_POLICIES:
        base_policy = "gemini_first_adaptive"
    cross_family_available = True if allow_any_model else me.prompt_allows_any_model(prompt, catalog)
    effective_policy = base_policy if cross_family_available else "gemini_only"
    return {
        "capability_tier": str(res.get("capability_tier", "balanced_workhorse")),
        "selected_model": str(res["selected_model"]),
        "advisory_gemini_model": str(res.get("advisory_gemini_model") or res.get("gemini_default") or ""),
        "fallback_model": str(res.get("fallback_gemini", "")),
        "thinking_level": str(res.get("thinking_level", "medium")),
        "escalation_thinking_level": str(res.get("escalation_thinking_level") or "high"),
        "provider_policy": effective_policy,
        "cross_family_allowed": cross_family_available,
        "swarm_alternatives_unlocked": dict(res.get("swarm_alternatives", {})) if cross_family_available else {},
    }


def _detect_git_head_sha(root: Path) -> str:
    try:
        proc = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=str(root), capture_output=True, text=True, timeout=5, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "HEAD"


def load_toolkit_catalog(root: Path) -> dict[str, Any] | None:
    catalog_path = root / TOOLKIT_CATALOG_RELPATH
    if not catalog_path.is_file():
        return None
    try:
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _toolkit_engine_matches(item_engine: str, target_engine: str | None) -> bool:
    if not target_engine:
        return True
    eng = target_engine.strip().lower()
    item = (item_engine or "all").strip().lower()
    if item == eng or item in ("all", "multi"):
        return True
    if item in ("blender", "dcc") and eng in ("godot", "unity", "unreal", "web", "custom"):
        return True
    return False


def _score_toolkit_item(item: dict[str, Any], target_engine: str | None, context_tokens: set[str]) -> tuple[int, str]:
    score = 0
    item_engine = str(item.get("engine", "all")).lower()
    if target_engine and item_engine == target_engine.strip().lower():
        score += 12
    elif item_engine in ("all", "multi"):
        score += 4
    if str(item.get("api_gate", "none")) == "none":
        score += 6
    mount = str(item.get("mount_status", ""))
    if mount == "mounted_via_skills_json":
        score += 5
    elif mount == "on_demand_reference":
        score += 3
    elif mount == "on_demand_reference_no_frontmatter":
        score += 2
    if item.get("cli_binary") == "gltfpack":
        score += 10
    haystack = " ".join(
        str(item.get(k, "")) for k in ("id", "name", "category", "when_to_use", "why_useful")
    ).lower()
    hay_tokens = set(re.findall(r"[a-z0-9][a-z0-9_-]{2,}", haystack))
    score += min(len(context_tokens & hay_tokens) * 3, 18)
    return (-score, str(item.get("id") or item.get("name") or ""))


def _matches_toolkit_item(
    item: Any,
    role_id: str,
    engine: str | None,
    allow_paid_api: bool,
    skip_dim: str,
    *,
    check_dim: bool = False,
) -> bool:
    if not isinstance(item, dict):
        return False
    if role_id not in (item.get("roles") or []) or not _toolkit_engine_matches(str(item.get("engine", "all")), engine):
        return False
    if not allow_paid_api and str(item.get("api_gate", "none")) != "none":
        return False
    if check_dim and skip_dim:
        tags = item.get("tags")
        tag_str = " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags or "")
        if skip_dim in f"{item.get('id', '')} {item.get('name', '')} {tag_str}".lower():
            return False
    return True


def select_toolkit_on_demand(
    catalog: dict[str, Any] | None,
    role_id: str,
    *,
    engine: str | None = None,
    context_text: str = "",
    max_skills: int = 8,
    max_global: int = 6,
) -> dict[str, Any]:
    if not isinstance(catalog, dict):
        return {
            "catalog_loaded": False, "catalog_path": TOOLKIT_CATALOG_RELPATH, "engine_filter": engine,
            "submodule_skills": [], "total_matching_submodule_skills": 0,
            "global_skills_and_clis": [], "total_matching_global_skills_and_clis": 0,
            "workspace_plugins": [], "engine_references": [],
        }

    context_lower = context_text.lower()
    context_tokens = set(re.findall(r"[a-z0-9][a-z0-9_-]{2,}", context_lower)) | set(
        re.findall(r"\b(?:2d|3d)\b", context_lower)
    )
    allow_paid_api = "scenario api" in context_lower or "paid scenario" in context_lower
    has_2d, has_3d = "2d" in context_tokens, "3d" in context_tokens
    skip_dim = "2d" if (has_3d and not has_2d) else ("3d" if (has_2d and not has_3d) else "")

    raw_skills = [x for x in (catalog.get("upstream_skills") or []) if _matches_toolkit_item(x, role_id, engine, allow_paid_api, skip_dim, check_dim=True)]
    raw_skills.sort(key=lambda item: _score_toolkit_item(item, engine, context_tokens))
    selected_skills = [
        {
            "id": str(item.get("id", "")), "name": str(item.get("name", "")),
            "relative_path": str(item.get("relative_path", "")), "when_to_use": str(item.get("when_to_use", "")),
            "api_gate": str(item.get("api_gate", "none")), "engine": str(item.get("engine", "all")),
            "mount_status": str(item.get("mount_status", "on_demand_reference")),
        }
        for item in raw_skills[: max(1, max_skills)]
    ]

    raw_globals = [x for x in (catalog.get("global_skills_and_clis") or []) if _matches_toolkit_item(x, role_id, engine, allow_paid_api, skip_dim)]
    raw_globals.sort(key=lambda item: _score_toolkit_item(item, engine, context_tokens))
    selected_globals: list[dict[str, Any]] = []
    for item in raw_globals[: max(1, max_global)]:
        entry: dict[str, Any] = {
            "id": str(item.get("id", "")), "name": str(item.get("name", "")),
            "kind": str(item.get("kind", "global_skill")), "when_to_use": str(item.get("when_to_use", "")),
            "api_gate": str(item.get("api_gate", "none")), "engine": str(item.get("engine", "all")),
        }
        if item.get("cli_binary"):
            entry["cli_binary"] = str(item["cli_binary"])
        selected_globals.append(entry)

    raw_plugins = [x for x in (catalog.get("workspace_plugins") or []) if _matches_toolkit_item(x, role_id, engine, allow_paid_api, skip_dim)]
    raw_plugins.sort(key=lambda item: (not bool(item.get("enabled_by_default", False)), str(item.get("id", ""))))
    selected_plugins = [
        {
            "id": str(item.get("id", "")), "relative_path": str(item.get("relative_path", "")),
            "enabled_by_default": bool(item.get("enabled_by_default", False)), "mcp_servers": list(item.get("mcp_servers") or []),
            "when_to_use": str(item.get("when_to_use", "")), "api_gate": str(item.get("api_gate", "none")),
            "engine": str(item.get("engine", "all")),
        }
        for item in raw_plugins
    ]

    selected_refs = select_engine_references(catalog, _matches_toolkit_item, role_id, engine, allow_paid_api, skip_dim)

    return {
        "catalog_loaded": True, "catalog_path": TOOLKIT_CATALOG_RELPATH, "engine_filter": engine,
        "submodule_skills": selected_skills, "total_matching_submodule_skills": len(raw_skills),
        "global_skills_and_clis": selected_globals, "total_matching_global_skills_and_clis": len(raw_globals),
        "workspace_plugins": selected_plugins, "engine_references": selected_refs,
    }


def route_prompt(
    root: Path,
    prompt: str,
    *,
    engine: str | None = None,
    milestone: str | None = None,
    allow_any_model: bool = False,
    max_roles: int = 6,
    skills: list[str] | None = None,
) -> dict[str, Any]:
    catalog = me.load_catalog(root)
    agents = load_studio_agents(root, catalog=catalog)
    toolkit_catalog = load_toolkit_catalog(root)
    prompt_clean = prompt.strip()
    prompt_lower = prompt_clean.lower()
    is_studio_meta = any(tok in prompt_lower for tok in STUDIO_META_TRIGGERS)
    wants_full_playtest = any(tok in prompt_lower for tok in PLAYTEST_PANEL_TRIGGERS)
    is_m0_discovery = milestone == "M0" and not is_studio_meta and not wants_full_playtest
    translation = vt.translate(prompt_clean, root=root)
    skill_match = sr.match_skills_for_prompt(root, prompt_clean, agents, toolkit_catalog=toolkit_catalog, engine=engine,
                                              explicit_skills=skills, translation=translation)
    scores: list[tuple[int, str, list[str]]] = []
    knowledge = game_knowledge.recommendations(prompt_clean)
    eff_keywords = rg.effective_role_keywords(ROLE_KEYWORDS, prompt_lower)
    for role_id in sorted(agents):
        if role_id == "production_orchestrator" and not any(
            m["source"] == "local_skill" and m["match_reason"] == "explicit_mention"
            for m in skill_match["matched_skills"] if m["skill"] in skill_match["role_matched_skills"].get(role_id, ())
        ):
            continue
        kw_hits = _keyword_hits(prompt_lower, eff_keywords.get(role_id, ()))
        score = len(kw_hits) * 4
        if role_id in prompt_lower or role_id.replace("_", " ") in prompt_lower:
            score += 12
            kw_hits.append(f"explicit:{role_id}")
        if skills or (not is_studio_meta and not is_m0_discovery and not wants_full_playtest):
            if sk_boost := skill_match["role_boosts"].get(role_id, 0):
                score += sk_boost
                kw_hits.extend(f"skill:{s}" for s in skill_match["role_signals"][role_id])
        if not is_studio_meta and not is_m0_discovery:
            if relevant := [item for item in knowledge if role_id in item["roles"]]:
                score += max(10 - item["roles"].index(role_id) * 2 for item in relevant)
                kw_hits.extend(item["term"] for item in relevant)
            v_boost, v_hits = rg.vocabulary_role_boost(role_id, translation, is_studio_meta=is_studio_meta, is_m0_discovery=is_m0_discovery, role_skill_boosts=skill_match["role_boosts"], known_roles=ROLE_KEYWORDS.keys())
            if v_boost:
                score += v_boost
                kw_hits.extend(v_hits)
        if is_studio_meta and role_id == "studio_curator":
            score += 15
        if is_studio_meta and role_id not in {"studio_curator", "security_engineer", "policy_analyst", "ci_expert", "qa_lead", "game_director"}:
            score = max(0, score - 6)
        if engine and role_id in {"game_programmer", "engine_harness_engineer"}:
            if engine.lower() in prompt_lower or milestone in {"M1", "M2"}:
                score += 2
        m0_boost = M0_DISCOVERY_PRIORITY.get(role_id, 0) if is_m0_discovery else 0
        if m0_boost:
            score += m0_boost
        if score > 0:
            scores.append((score, role_id, kw_hits or ["M0_discovery_gate"]))

    scores.sort(key=lambda item: (-item[0], item[1]))

    selected_roles: list[str] = []
    rationale_by_role: dict[str, list[str]] = {}
    if wants_full_playtest:
        for pt in PLAYTESTER_ROLES:
            if pt in agents:
                selected_roles.append(pt)
                rationale_by_role[pt] = ["full_playtester_panel"]
        if "qa_lead" in agents:
            selected_roles.append("qa_lead")
            rationale_by_role["qa_lead"] = ["panel_supervision_and_triage"]
    else:
        for _, role_id, hits in scores[: max(1, max_roles)]:
            selected_roles.append(role_id)
            rationale_by_role[role_id] = hits

    if not selected_roles:
        fallback = "studio_curator" if is_studio_meta else "game_director"
        if fallback in agents:
            selected_roles = [fallback]
            rationale_by_role[fallback] = ["default_discovery_or_triage_fallback"]

    if is_m0_discovery and "game_director" in agents and "game_director" not in selected_roles:
        selected_roles = (["game_director"] + selected_roles)[: max(1, max_roles)]
        rationale_by_role["game_director"] = ["M0_discovery_gate"]
    if not wants_full_playtest:
        if not rg.apply_non_game_role_fallback(selected_roles, rationale_by_role, agents, prompt_lower=prompt_lower, is_studio_meta=is_studio_meta, translation=translation, prompt_raw=prompt_clean):
            rg.reserve_policy_analyst_slot(selected_roles, rationale_by_role, scores, agents, prompt_lower=prompt_lower, is_studio_meta=is_studio_meta, max_roles=max_roles, prompt_raw=prompt_clean)

    matches = skill_match["matched_skills"]
    if skills or (matches and all(m["api_gate"] != "none" for m in matches)):
        selected_roles = list(skill_match["role_matched_skills"])
        rationale_by_role = {r: [f"skill:{s}" for s in names] for r, names in skill_match["role_matched_skills"].items()}

    tripwires: list[dict[str, str]] = []
    if rg.has_trigger_hit(prompt_lower, rg.all_asset_legal_triggers(ASSET_LEGAL_TRIGGERS)) and not is_studio_meta:
        tripwires.append(
            {
                "trigger": "external_or_ai_asset_legal_gate",
                "required_role": "policy_analyst",
                "action": "Run `python scripts/asset_pipeline.py legal-brief --format markdown` and attach policy_analyst review.",
            }
        )
    if any(tok in prompt_lower for tok in SECURITY_TRIGGERS):
        tripwires.append(
            {
                "trigger": "security_boundary_review",
                "required_role": "security_engineer",
                "action": "Pair independent read-only security_engineer audit (STRIDE / zero-trust / secret hygiene).",
            }
        )
    if rg.has_trigger_hit(prompt_lower, rg.all_owner_escalation_triggers(OWNER_ESCALATION_TRIGGERS)):
        tripwires.append(
            {
                "trigger": "owner_authority_escalation",
                "required_role": "game_director",
                "action": "Escalate budget, rights/licenses, monetization, target markets, age strategy, or launch approval to game_director and project owner.",
            }
        )

    recommend_deep_research = any(tok in prompt_lower for tok in DEEP_RESEARCH_TRIGGERS) or len(selected_roles) >= 4

    wave_plan = schedule_wave(root, selected_roles, agents=agents)
    writers = [r for r in selected_roles if r in agents and not agents[r].read_only]
    if len(selected_roles) == 1 and agents[selected_roles[0]].read_only:
        effort_tier = "Tier 0"
        topology = "direct_single_specialist"
    elif len(writers) <= 1 and len(selected_roles) <= 2 and not wants_full_playtest:
        effort_tier = "Tier 1"
        topology = "manager_writer_reviewer_pair"
    elif len(selected_roles) <= 4 and not wants_full_playtest:
        effort_tier = "Tier 2"
        topology = "manager_parallel_wave"
    else:
        effort_tier = "Tier 3"
        topology = "pod_batched_dag"

    base_policy = str(catalog.get("default_provider_policy", "gemini_first_adaptive")).strip()
    if base_policy not in cr.VALID_PROVIDER_POLICIES:
        base_policy = "gemini_first_adaptive"
    cross_family_allowed = True if allow_any_model else me.prompt_allows_any_model(prompt_clean, catalog)
    effective_policy = base_policy if cross_family_allowed else "gemini_only"
    cross_family_recommended = cross_family_allowed and (
        effort_tier in {"Tier 2", "Tier 3"}
        or any(r in CROSS_FAMILY_REVIEW_ROLES for r in selected_roles)
        or bool(tripwires)
    )
    assignments: list[dict[str, Any]] = []
    toolkit_by_role: dict[str, dict[str, Any]] = {}
    for role_id in selected_roles:
        rec = agents[role_id]
        resolved = _resolve_role_summary(
            role_id,
            catalog,
            allow_any_model=allow_any_model,
            prompt=prompt_clean,
            profile_meta={"model": rec.model, "capability_tier": rec.capability_tier, "thinking_level": rec.thinking_level},
        )
        role_toolkit = select_toolkit_on_demand(
            toolkit_catalog,
            role_id,
            engine=engine,
            context_text=prompt_clean,
        )
        toolkit_by_role[role_id] = role_toolkit
        assignments.append(
            {
                "role_id": role_id,
                "pod_id": rec.pod_id,
                "pod_label": rec.pod_label,
                "read_only": rec.read_only,
                "capability_tier": resolved["capability_tier"],
                "model": resolved["selected_model"],
                "advisory_gemini_model": resolved["advisory_gemini_model"],
                "fallback_model": resolved["fallback_model"],
                "thinking_level": resolved["thinking_level"],
                "provider_policy": resolved["provider_policy"],
                "cross_family_review_recommended": cross_family_allowed and ((role_id in CROSS_FAMILY_REVIEW_ROLES) or cross_family_recommended),
                "swarm_alternatives_unlocked": resolved.get("swarm_alternatives_unlocked", {}),
                "primary_skill": f".agents/skills/{role_id.replace('_', '-')}/SKILL.md",
                "skills": list(rec.skills),
                "mcp": list(rec.mcp),
                "write_globs": list(rec.write_globs),
                "independent_reviewer": wave_plan["reviewer_by_role"][role_id],
                "independent_reviewers": list(rec.independent_reviewers),
                "matched_signals": rationale_by_role.get(role_id, []),
                "activated_skills": skill_match["role_matched_skills"].get(role_id, []),
                "read_first": sr.read_first(role_id, [m for m in skill_match["matched_skills"]
                    if m["skill"] in skill_match["role_matched_skills"].get(role_id, ())]),
                "toolkit_on_demand": role_toolkit,
            }
        )

    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "orchestrator_role": "production_orchestrator",
        "prompt": prompt_clean,
        "matched_skills": skill_match["matched_skills"],
        "game_knowledge": knowledge,
        "vocabulary_translation": translation,
        "reference_packs_to_load": translation["reference_packs_to_load"],
        "engine": engine,
        "milestone": milestone,
        "orchestration_gear": "prototype_lean" if milestone in {"M0", "M1"} else "production_centralized",
        "effort_tier": effort_tier,
        "topology": topology,
        "provider_policy": effective_policy,
        "cross_family_review_recommended": cross_family_recommended,
        "recommend_deep_research_calibration": recommend_deep_research,
        "assignments": assignments,
        "toolkit_on_demand": {
            "catalog_loaded": toolkit_catalog is not None,
            "catalog_path": TOOLKIT_CATALOG_RELPATH,
            "engine_filter": engine,
            "by_role": toolkit_by_role,
        },
        "wave_plan": wave_plan,
        "tripwires": tripwires,
    }
    if not cross_family_allowed:
        out["review_policy_note"] = (
            "Explicit Gemini-only constraint active; use an independent same-family Gemini reviewer."
        )
    return out


def build_delegation_brief(
    root: Path,
    role_id: str,
    objective: str,
    *,
    engine: str | None = None,
    reviewer: str | None = None,
    commit_sha: str | None = None,
    extra_constraints: str | None = None,
    locked_assets: list[str] | None = None,
    effort_tier: str = "Tier 1",
    allow_any_model: bool = False,
    done_node: str | None = None,
    skills: list[str] | None = None,
) -> dict[str, Any]:
    catalog = me.load_catalog(root)
    agents = load_studio_agents(root, catalog=catalog)
    if role_id not in agents:
        raise ValueError(f"Unknown studio role '{role_id}'")
    rec = agents[role_id]
    _require_dispatch_scope(rec)
    chosen_reviewer = (reviewer or "").strip()
    if not chosen_reviewer:
        chosen_reviewer = rg.independent_reviewer(role_id, agents, {role_id})
    if chosen_reviewer == role_id:
        raise ValueError(f"Self-certification blocked: reviewer cannot equal writer role '{role_id}'")
    if chosen_reviewer != "owner" and chosen_reviewer not in agents:
        raise ValueError(f"Unknown reviewer role '{chosen_reviewer}'")

    toolkit_catalog = load_toolkit_catalog(root)
    resolved = _resolve_role_summary(
        role_id,
        catalog,
        prompt=objective,
        allow_any_model=allow_any_model and not me.prompt_requests_gemini_only(objective),
        profile_meta={"model": rec.model, "capability_tier": rec.capability_tier, "thinking_level": rec.thinking_level},
    )
    sha = (commit_sha or "").strip() or _detect_git_head_sha(root)
    oracles = list(ROLE_DEFAULT_ORACLES.get(role_id, ("python scripts/check_repository.py",)))
    primary_skill = f".agents/skills/{role_id.replace('_', '-')}/SKILL.md"
    grading_domain = _grading_domain_for_role(role_id)
    cross_family_rec = (role_id in CROSS_FAMILY_REVIEW_ROLES) or (effort_tier in {"Tier 2", "Tier 3"})
    role_toolkit = select_toolkit_on_demand(toolkit_catalog, role_id, engine=engine, context_text=objective)
    vocabulary = rg.build_brief_vocabulary_fields(root, objective)
    activated_skills = sr.resolve_brief_skills(root, role_id, objective, agents, requested_skills=skills,
                                               toolkit_catalog=toolkit_catalog, engine=engine,
                                               translation=vocabulary.get("vocabulary_translation"))

    base_negative = [
        "Do NOT edit files outside your declared write_globs (or modify any file if read_only=true).",
        "Do NOT create ad-hoc prose .md documents outside GEMINI.md document policy.",
        "Do NOT self-certify or mark verdict PASS without raw command exit_code == 0 evidence.",
        "Use Gemini only for this task and its independent review."
        if resolved["provider_policy"] == "gemini_only" else
        "Prefer available Google/Gemini models for routine work; orchestrators and head agents may autonomously choose cross-family models (Claude/OpenAI/xAI) and tune thinking_level at delegation boundaries when task effectiveness or independent cross-family review warrants it.",
    ]
    cleaned_locks, negative_scope, part_6 = apply_brief_guards(
        base_negative, engine=engine, locked_assets=locked_assets, effort_tier=effort_tier, resolved=resolved, max_web_searches=10 if "search_web" in rec.tools else 0,
    )
    if extra_constraints and extra_constraints.strip():
        negative_scope.append(extra_constraints.strip())

    done_anchor = _done_anchor_for_brief(root, done_node)
    handoff_template = {
        "handoff_id": f"{role_id}-to-{chosen_reviewer}-001",
        "done_node_id": done_anchor.get("node_id"),
        "from_role": role_id,
        "to_role": chosen_reviewer,
        "commit_sha": sha if GIT_SHA_RE.match(sha) else "0000000",
        "artifacts": [],
        "checks_run": [{"command": cmd, "exit_code": 1} for cmd in oracles],
        "verdict": "FAIL",
    }

    part_4: dict[str, Any] = {
        "game_knowledge": game_knowledge.recommendations(objective),
        "deterministic_oracle_commands": oracles,
        "grading_contract": {
            "domain": grading_domain,
            "benchmark_10_anchor": gr.DOMAIN_ANCHORS[grading_domain]["benchmark_10"],
            "discard_below": gr.DISCARD_THRESHOLD,
            "grading_command": "python scripts/grading_rubric.py evaluate <grade.json>",
        },
        "done_contract": done_anchor,
        "deep_research_validation_trigger": (
            "Run $deep-research before locking a novel/high-stakes pipeline OR immediately after any <5.0/10 DISCARD failure"
        ),
    }
    if _is_code_writing_role(role_id, rec, oracles):
        part_4["code_comment_policy"] = (
            "No comments or docstrings except one-line WHY(<kind>): rationale anchored to an outside constraint "
            "(spec, platform, measured perf, or a real code/schema anchor); never write an excuse, shortcut, or deferral; "
            "never undo code under an existing WHY without proving it obsolete in a WHY-Removed: commit trailer; "
            "run node scripts/comment_rules.ts --staged on modified code."
        )
    if cb_dir := get_colab_blackwell_directive(role_id):
        part_4["colab_blackwell_compute"] = cb_dir
    part_4.update(vocabulary)

    return {
        "schema_version": SCHEMA_VERSION,
        "orchestrator_role": "production_orchestrator",
        "effort_tier": effort_tier,
        "part_1_role_and_load": {
            "role_id": role_id,
            "pod_label": rec.pod_label,
            "agent_profile": f".gemini/agents/{role_id}.md",
            "primary_skill": primary_skill,
            "secondary_skills": [s for s in rec.skills if s != role_id.replace("_", "-")],
            "activated_skills": activated_skills,
            "read_first": sr.read_first(role_id, activated_skills),
            "cross_harness_tools": sr.cross_harness_tool_map(rec.tools),
            "capability_tier": resolved["capability_tier"],
            "model": resolved["selected_model"],
            "advisory_gemini_model": resolved["advisory_gemini_model"],
            "fallback_model": resolved["fallback_model"],
            "thinking_level": resolved["thinking_level"],
            "escalation_thinking_level": resolved["escalation_thinking_level"],
            "provider_policy": resolved["provider_policy"],
            "cross_family_review_recommended": resolved["provider_policy"] != "gemini_only" and cross_family_rec,
            "mcp_servers": list(rec.mcp),
        },
        "part_2_objective_and_revision": {
            "objective": objective.strip(),
            "input_commit_sha": sha,
        },
        "part_3_write_scope_and_negative_boundaries": {
            "read_only": rec.read_only,
            "allowed_write_globs": list(rec.write_globs),
            "locked_assets": cleaned_locks,
            "negative_boundaries": negative_scope,
        },
        "part_4_acceptance_and_oracles": part_4,
        "part_5_context_quarantine_and_output": {
            "max_summary_tokens": 1500,
            "output_rules": [
                "Keep raw search/build trial-and-error isolated inside your worker context.",
                "Return only changed artifact paths, exact CLI exit codes, key metrics, unresolved risks, and the Default-FAIL JSON handoff below.",
            ],
            "default_fail_handoff_template": handoff_template,
        },
        "part_6_effort_budget_and_stop_rule": part_6,
        "part_7_review_and_escalation": {
            "independent_reviewer": chosen_reviewer,
            "escalate_operational_blockers_to": "production_orchestrator",
            "escalate_creative_or_scope_to": "game_director",
            "escalate_studio_tooling_to": "studio_curator",
        },
        "toolkit_on_demand": role_toolkit,
    }


def _done_anchor_for_brief(root: Path, done_node: str | None) -> dict[str, Any]:
    contract_path = root / dc.CONTRACT_RELPATH
    if not done_node:
        return {
            "node_id": None,
            "status": "unanchored",
            "required_action": "Anchor this task before work starts: python scripts/done_contract.py add-task --parent <node_id> --id <task_id> ... then rebuild the brief with --done-node <task_id>.",
        }
    if not contract_path.is_file():
        raise ValueError(f"--done-node given but {dc.CONTRACT_RELPATH} does not exist")
    contract = dc.load_contract(root)
    node = (contract.get("nodes") or {}).get(done_node)
    if node is None:
        raise ValueError(f"Unknown done node '{done_node}'")
    return {
        "node_id": done_node,
        "status": "anchored",
        "what_done_means": node["what_done_means"],
        "criteria": [{"id": c["id"], "type": c["type"], "describes": c["describes"]} for c in node["criteria"]],
        "ancestry": dc.ancestry(contract, done_node),
        "done_rule": f"DONE if and only if every criterion scores >= {dc.DONE_BAR}/10; done_score = min(criteria)",
        "grading_rule": (
            f"Grader identity is determined by the delegator ({sorted(dc.GRADER_ROLES)} or a dedicated grading subagent "
            f"they spawn via grader_spawned_by), independent of the worker; author_role must be '{node['owner']}' and never grades itself"
        ),
        "delegation_rule": (
            f"If '{node['owner']}' cannot pass the >= {dc.DONE_BAR}/10 grade check alone, delegate subtasks down via add-task "
            "rather than submitting sub-bar work"
        ),
        "commit_trailer": f"{dc.DONE_TRAILER}: {done_node}",
        "evaluate_command": f"python scripts/done_contract.py evaluate --node {done_node}",
    }


def _allowed_grading_domains_for_handoff(role_id: str | None, artifacts: list[str]) -> set[str]:
    if role_id in {"ui_designer", "ux_researcher"}:
        return {"web_app_ui"}
    if role_id in {
        "character_artist", "hunyuan3d_specialist", "technical_animator", "gameplay_animator",
        "environment_artist", "art_director", "ai_pipeline_artist", "2d_art_animation_specialist",
        "vfx_artist", "cinematics_trailer_director", "vork_specialist",
    }:
        return {"realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"}
    if role_id == "technical_artist":
        if gr.has_visual_asset_artifacts(artifacts):
            return {"realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"}
        return {"realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "engineering_code"}
    if role_id in {"narrative_designer", "localization_lead", "policy_analyst", "publishing_strategist"}:
        return {"writing_narrative_spec"}
    if gr.has_visual_asset_artifacts(artifacts):
        return {"realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "web_app_ui"}
    return {"engineering_code", "writing_narrative_spec", "web_app_ui", "realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"}


def validate_handoff_payload(
    root: Path,
    payload: Any,
    *,
    require_pass: bool = False,
    require_grading: bool = False,
    pass_threshold: float | None = None,
    allow_single_family: bool = False,
    expected_reviewer_model: str | None = None,
    require_done_node: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    agents = load_studio_agents(root)
    valid_roles = set(agents.keys())

    if not isinstance(payload, dict):
        return {
            "schema_version": SCHEMA_VERSION,
            "valid": False,
            "verdict": None,
            "errors": ["Handoff payload must be a JSON object"],
        }

    required_keys = ("handoff_id", "from_role", "to_role", "commit_sha", "artifacts", "checks_run", "verdict")
    for key in required_keys:
        if key not in payload:
            errors.append(f"Missing required field '{key}'")

    handoff_id = payload.get("handoff_id")
    if not isinstance(handoff_id, str) or not handoff_id.strip():
        errors.append("handoff_id must be a non-empty string")

    from_role = payload.get("from_role")
    to_role = payload.get("to_role")
    if not isinstance(from_role, str) or from_role not in valid_roles:
        errors.append(f"from_role '{from_role}' is not a registered studio agent")
    if not isinstance(to_role, str) or (to_role not in valid_roles and to_role != "owner"):
        errors.append(f"to_role '{to_role}' is not a registered studio agent or 'owner'")
    if isinstance(from_role, str) and isinstance(to_role, str) and from_role == to_role:
        errors.append(f"Self-certification forbidden: from_role and to_role cannot both be '{from_role}'")

    commit_sha = payload.get("commit_sha")
    if not isinstance(commit_sha, str) or not GIT_SHA_RE.match(commit_sha.strip()):
        errors.append(f"commit_sha must be a 7-40 char hex Git SHA (got {commit_sha!r})")

    verdict = payload.get("verdict")
    if verdict == "PASS" and isinstance(commit_sha, str) and not commit_sha.strip().strip("0"):
        errors.append("commit_sha must identify a resolved revision for PASS")
    if not isinstance(verdict, str) or verdict not in VALID_VERDICTS:
        errors.append(f"verdict must be one of {sorted(VALID_VERDICTS)} (got {verdict!r})")

    artifacts = payload.get("artifacts")
    artifact_list: list[str] = []
    if not isinstance(artifacts, list) or not all(isinstance(a, str) and a.strip() for a in artifacts):
        errors.append("artifacts must be a list of non-empty path/artifact strings")
    else:
        artifact_list = [a.strip() for a in artifacts]
        if verdict == "PASS" and len(artifact_list) == 0:
            errors.append("verdict PASS requires at least one concrete artifact path")

    checks_run = payload.get("checks_run")
    if not isinstance(checks_run, list) or len(checks_run) == 0:
        errors.append("checks_run must be a non-empty list of executed checks")
    else:
        for idx, chk in enumerate(checks_run):
            if isinstance(chk, dict):
                cmd = chk.get("command")
                code = chk.get("exit_code")
                if not isinstance(cmd, str) or not cmd.strip():
                    errors.append(f"checks_run[{idx}].command must be a non-empty string")
                if not isinstance(code, int) or isinstance(code, bool):
                    errors.append(f"checks_run[{idx}].exit_code must be an integer")
                elif verdict == "PASS" and code != 0:
                    errors.append(f"verdict PASS rejected: checks_run[{idx}] exited with {code} ({cmd})")
            elif isinstance(chk, str) and chk.strip():
                if verdict == "PASS":
                    errors.append(f"verdict PASS requires structured checks_run[{idx}] with integer exit_code == 0")
            else:
                errors.append(f"checks_run[{idx}] must be an object {{command, exit_code}} or non-empty string")

    grading_evaluation: dict[str, Any] | None = None
    grading_payload: Any = payload.get("grading_report")
    grading_path_raw = payload.get("grading_report_path")
    if grading_payload is None and isinstance(grading_path_raw, str) and grading_path_raw.strip():
        gp = Path(grading_path_raw.strip())
        resolved_gp = gp if gp.is_absolute() else (root / gp)
        if not resolved_gp.is_file():
            errors.append(f"grading_report_path not found: '{grading_path_raw}'")
        else:
            try:
                grading_payload = json.loads(resolved_gp.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"grading_report_path invalid JSON: {exc}")

    has_visual_artifacts = gr.has_visual_asset_artifacts(artifact_list)
    grading_required_here = verdict == "PASS" and (
        require_grading
        or (isinstance(from_role, str) and from_role in VISUAL_3D_UI_GRADING_ROLES)
        or has_visual_artifacts
    )
    if grading_required_here and grading_payload is None:
        errors.append(
            f"verdict PASS rejected: grading_report (or grading_report_path) is mandatory for role '{from_role}' / visual assets"
        )

    if grading_payload is not None:
        allowed_domains = _allowed_grading_domains_for_handoff(
            from_role if isinstance(from_role, str) else None,
            artifact_list,
        )
        binding_errors = gr.validate_grading_binding(
            grading_payload,
            expected_author_role=from_role if isinstance(from_role, str) else None,
            expected_artifacts=artifact_list if artifact_list else None,
            expected_commit_sha=commit_sha if isinstance(commit_sha, str) else None,
            allowed_domains=allowed_domains,
            expected_reviewer_model=expected_reviewer_model,
        )
        for be in binding_errors:
            errors.append(f"grading_report binding: {be}")
        grading_evaluation = gr.evaluate_grading_report(
            grading_payload,
            pass_threshold=pass_threshold,
            require_cross_family=(verdict == "PASS"),
            allow_single_family=allow_single_family,
            expected_reviewer_model=expected_reviewer_model,
        )
        if not grading_evaluation["valid"]:
            for ge in grading_evaluation.get("errors") or []:
                errors.append(f"grading_report: {ge}")
        elif verdict == "PASS" and (
            grading_evaluation.get("action") in ("DISCARD", "ITERATE", "REJECT")
            or grading_evaluation.get("verdict") != "PASS"
        ):
            errors.append(
                f"verdict PASS rejected by grading_report: action={grading_evaluation.get('action')}, "
                f"final_score={grading_evaluation.get('final_score')}/10"
            )

    done_node_id = payload.get("done_node_id")
    if done_node_id is not None:
        contract_path = root / dc.CONTRACT_RELPATH
        if not isinstance(done_node_id, str) or not done_node_id.strip():
            errors.append("done_node_id must be a non-empty string or null")
        elif not contract_path.is_file():
            errors.append(f"done_node_id '{done_node_id}' given but {dc.CONTRACT_RELPATH} is missing")
        elif done_node_id not in (dc.load_contract(root).get("nodes") or {}):
            errors.append(f"done_node_id '{done_node_id}' is not a node in {dc.CONTRACT_RELPATH}")
    elif require_done_node:
        errors.append("--require-done-node failed: handoff has no done_node_id anchoring it to the done contract")

    if require_pass and verdict != "PASS":
        errors.append(f"--require-pass failed: handoff verdict is {verdict!r}")

    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "verdict": verdict if isinstance(verdict, str) else None,
        "from_role": from_role,
        "to_role": to_role,
        "errors": errors,
    }
    if grading_evaluation is not None:
        out["grading_evaluation"] = grading_evaluation
    return out


def audit_studio_roster(root: Path) -> dict[str, Any]:
    agents = load_studio_agents(root)
    catalog = me.load_catalog(root)
    errors: list[str] = []
    for role in HEAD_AGENT_ROLES:
        if role not in agents:
            errors.append(f"Missing required head role '{role}'")
    pod_counts: dict[str, int] = {pod_id: 0 for pod_id in POD_DEFINITIONS}
    unassigned_roles: list[str] = []
    missing_reviewers: list[str] = []

    for role_id, rec in sorted(agents.items()):
        if rec.pod_id in pod_counts:
            pod_counts[rec.pod_id] += 1
        else:
            unassigned_roles.append(role_id)
            errors.append(f"Role '{role_id}' is not assigned to an orchestration pod")
        if not rec.independent_reviewers:
            missing_reviewers.append(role_id)
            errors.append(f"Role '{role_id}' has no independent reviewer pairing")
        try:
            _resolve_role_summary(role_id, catalog, allow_any_model=False)
        except Exception as exc:
            errors.append(f"Model resolution failed for '{role_id}': {exc}")

    glob_owners: dict[str, list[str]] = {}
    for role_id, rec in sorted(agents.items()):
        if rec.read_only:
            continue
        for g in rec.write_globs:
            glob_owners.setdefault(g, []).append(role_id)
    shared_exact_globs = {g: owners for g, owners in sorted(glob_owners.items()) if len(owners) > 1}
    pairwise_conflicts = find_write_conflicts(agents, sorted(agents.keys()))

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "total_agents": len(agents),
        "writer_agents": sum(1 for r in agents.values() if not r.read_only),
        "read_only_agents": sum(1 for r in agents.values() if r.read_only),
        "pod_counts": pod_counts,
        "unassigned_roles": unassigned_roles,
        "missing_reviewers": missing_reviewers,
        "shared_exact_write_globs": shared_exact_globs,
        "overlapping_writer_pairs_count": len(pairwise_conflicts),
        "errors": errors,
    }


def _load_mcp_configs(root: Path) -> dict[str, dict[str, Any]]:
    loaded, _ = load_all_mcp_servers(root)
    return {
        name: {
            "name": name, "source": meta["source"], "command": meta["command"],
            "description": meta["description"], "opt_in_disabled": meta["opt_in_disabled"],
        }
        for name, meta in loaded.items()
    }


def _infer_global_skill_meta(skill_name: str) -> tuple[str, list[str]]:
    low = skill_name.lower()
    if low == "blender-asset-qa":
        return "global_3d_qa", ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]
    if low.startswith("blender-"):
        return "global_3d_blender", ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]
    if low in {"image-to-sculpt", "geometry-script"}:
        return "global_3d_sculpt", ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment"]
    if low == "meshoptimizer":
        return "global_3d_optimization", ["realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment", "engineering_code"]
    if low == "deep-research":
        return "global_research", list(gr.VALID_DOMAINS)
    if "frontend" in low or "ui" in low or "design" in low:
        return "global_ui_design", ["web_app_ui"]
    return "global_utility", ["engineering_code"]


def _discover_global_skills_dirs(global_skills_dir: Path | None) -> list[Path]:
    if global_skills_dir is not None:
        return [global_skills_dir] if global_skills_dir.is_dir() else []
    env_dir = os.environ.get("ANTIGRAVITY_SKILLS_DIR", "").strip()
    if env_dir:
        cand = Path(env_dir)
        if cand.is_dir():
            return [cand]
    home = Path.home()
    candidates: list[Path] = []
    for rel in (".agents/skills", ".gemini/skills"):
        cand = home / rel
        if cand.is_dir():
            candidates.append(cand)
    t3_root = home / ".t3/userdata/providers/antigravity"
    if t3_root.is_dir():
        for match in sorted(t3_root.glob("*/config/skills")):
            if match.is_dir():
                candidates.append(match)
        for match in sorted(t3_root.glob("*/config/plugins/*/skills")):
            if match.is_dir():
                candidates.append(match)
    return candidates


def _is_relevant_global_skill(skill_name: str, *, studio_kind: str = "game_studio") -> bool:
    low = skill_name.lower()
    if low.startswith("blender-") or low in GAME_CORE_GLOBAL_SKILLS:
        return True
    return False


def _scan_global_toolkits(
    global_skills_dir: Path | None,
    *,
    local_skill_names: set[str] | frozenset[str] = frozenset(),
    studio_kind: str = "game_studio",
    include_all: bool = False,
    verbose: bool = False,
    max_default_items: int = 35,
) -> dict[str, Any]:
    dirs = _discover_global_skills_dirs(global_skills_dir)
    by_name: dict[str, dict[str, Any]] = {}
    for target_dir in dirs:
        if "antigravity-acp" in target_dir.parts and "builtin" in target_dir.parts:
            continue
        try:
            entries = sorted(p for p in target_dir.iterdir() if p.is_dir())
        except OSError:
            continue
        for sdir in entries:
            if sdir.name in EXCLUDED_HARNESS_GLOBAL_SKILLS:
                continue
            skill_md = sdir / "SKILL.md"
            try:
                if not skill_md.is_file():
                    continue
                skill_text = skill_md.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            parsed = _parse_frontmatter_cached(skill_text)
            raw_desc = str(parsed[0].get("description", "")).strip() if parsed else ""
            desc = PERSONAL_PATH_SCRUB_RE.sub("<local-path>", raw_desc)
            cat, doms = _infer_global_skill_meta(sdir.name)
            by_name[sdir.name] = {
                "name": sdir.name,
                "category": cat,
                "description": desc,
                "domains": doms,
            }
    if by_name:
        source = "live_scan"
        raw_items = [by_name[k] for k in sorted(by_name.keys())]
    else:
        source = "advisory_fallback"
        raw_items = [
            {
                "name": str(item["name"]),
                "category": str(item["category"]),
                "description": str(item["description"]),
                "domains": list(item["domains"]),
            }
            for item in ADVISORY_GLOBAL_TOOLKITS
        ]

    total_before = len(raw_items)
    non_shadowed = [item for item in raw_items if item["name"] not in local_skill_names]
    shadowed_count = total_before - len(non_shadowed)

    if include_all:
        filtered = list(non_shadowed)
    else:
        filtered = [item for item in non_shadowed if _is_relevant_global_skill(item["name"], studio_kind=studio_kind)]

    filtered.sort(key=lambda item: (0 if item["name"] in PRIORITY_GLOBAL_SKILLS else 1, item["name"]))
    selected = filtered if include_all else filtered[:max_default_items]
    omitted_count = max(0, len(non_shadowed) - len(selected))

    formatted: list[dict[str, Any]] = []
    for item in selected:
        entry: dict[str, Any] = {
            "name": item["name"],
            "category": item["category"],
            "domains": list(item["domains"]),
        }
        if verbose:
            entry["description"] = item["description"]
        formatted.append(entry)

    return {
        "source": source,
        "toolkits": formatted,
        "total_discovered_before_filter": total_before,
        "shadowed_by_local_count": shadowed_count,
        "omitted_global_count": omitted_count,
        "truncated": omitted_count > 0,
        "local_precedence_rule": LOCAL_PRECEDENCE_RULE,
    }


def build_capability_map(
    root: Path,
    *,
    include_global: bool = False,
    global_skills_dir: Path | None = None,
    include_all_global: bool = False,
    verbose: bool = False,
) -> dict[str, Any]:
    agents = load_studio_agents(root)
    role_ids = set(agents.keys())
    role_skill_names = {r.replace("_", "-") for r in role_ids}
    core_set = set(cr.CORE_SHARED_STUDIO_SKILLS)
    vendored_set = set(cr.VENDORED_STUDIO_SKILLS)

    body_skill_refs: dict[str, set[str]] = {}
    agents_dir = root / ".gemini/agents"
    if agents_dir.is_dir():
        for prof in sorted(agents_dir.glob("*.md")):
            parsed = _parse_frontmatter_cached(prof.read_text(encoding="utf-8"))
            if parsed:
                body_skill_refs[prof.stem] = set(re.findall(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md", parsed[1]))
    skills_root = root / ".agents/skills"
    skills_list: list[dict[str, Any]] = []
    if skills_root.is_dir():
        for sdir in sorted(p for p in skills_root.iterdir() if p.is_dir()):
            skill_md = sdir / "SKILL.md"
            desc = ""
            if skill_md.is_file():
                try:
                    parsed = _parse_frontmatter_cached(skill_md.read_text(encoding="utf-8"))
                except OSError:
                    parsed = None
                if parsed:
                    desc = str(parsed[0].get("description", "")).strip()
            sname = sdir.name
            if sname in role_skill_names:
                cat = "role"
            elif sname in core_set:
                cat = "core"
            elif sname in vendored_set:
                cat = "vendored"
            else:
                cat = "other"
            bundled_scripts: list[str] = []
            s_scripts_dir = sdir / "scripts"
            if s_scripts_dir.is_dir():
                bundled_scripts = sorted(p.name for p in s_scripts_dir.iterdir() if p.is_file())
            bound_roles = sorted(
                rid
                for rid, rec in agents.items()
                if sname in rec.skills or sname in body_skill_refs.get(rid, set())
            )
            skills_list.append(
                {
                    "name": sname,
                    "category": cat,
                    "description": desc,
                    "bundled_scripts": bundled_scripts,
                    "bound_roles": bound_roles,
                }
            )

    mcp_configs = _load_mcp_configs(root)
    mcp_servers: list[dict[str, Any]] = []
    for mname, mcfg in sorted(mcp_configs.items()):
        bound = sorted(rid for rid, rec in agents.items() if mname in rec.mcp)
        mcp_servers.append(
            {
                "name": mname,
                "command": mcfg["command"],
                "description": mcfg["description"],
                "opt_in_disabled": bool(mcfg.get("opt_in_disabled", False)),
                "bound_roles": bound,
            }
        )

    scripts_dir = root / "scripts"
    cli_specs = cr._discover_script_cli_specs(scripts_dir) if scripts_dir.is_dir() else {}
    scripts_list: list[dict[str, Any]] = []
    if scripts_dir.is_dir():
        for sp in sorted(scripts_dir.iterdir()):
            if not sp.is_file() or sp.name.startswith("test_") or sp.name == "__init__.py":
                continue
            if sp.suffix not in (".py", ".ts"):
                continue
            subcmds, top_flags = cli_specs.get(sp.name, ({}, set()))
            scripts_list.append(
                {
                    "path": f"scripts/{sp.name}",
                    "language": "python" if sp.suffix == ".py" else "typescript",
                    "subcommands": sorted(subcmds.keys()),
                    "top_flags": sorted(f for f in top_flags if f not in ("-h", "--help")),
                }
            )

    roles_list: list[dict[str, Any]] = []
    for rid, rec in sorted(agents.items()):
        roles_list.append(
            {
                "role_id": rid,
                "pod_id": rec.pod_id,
                "capability_tier": rec.capability_tier,
                "thinking_level": rec.thinking_level,
                "read_only": rec.read_only,
                "skills": list(rec.skills),
                "tools": list(rec.tools),
                "write_globs": list(rec.write_globs),
                "mcp": list(rec.mcp),
                "independent_reviewers": list(rec.independent_reviewers),
            }
        )

    specialist_affinity: dict[str, dict[str, Any]] = {
        "3d_character_and_assets": {
            "writers": ["character_artist", "environment_artist", "technical_artist", "technical_animator", "gameplay_animator", "ai_pipeline_artist", "hunyuan3d_specialist", "vork_specialist", "vfx_artist", "cinematics_trailer_director"],
            "reviewers": ["art_director", "qa_lead", "policy_analyst"],
            "skills": ["3d-model-design", "3d-rigging-animation", "character-artist", "environment-artist", "vork-specialist", "blender-asset-qa", "blender-workflow-recipes", "image-to-sculpt"],
            "mcps": ["rust_blender", "blender_cli"],
            "oracles": ["python scripts/rig_pipeline.py validate", "python scripts/visual_pipeline.py verify --require-c2pa", "python scripts/grading_rubric.py evaluate"],
        },
        "gameplay_and_engine": {
            "writers": ["game_programmer", "engine_harness_engineer", "netcode_backend_engineer", "gameplay_ai_pcg_engineer", "systems_designer", "level_designer", "economy_designer"],
            "reviewers": ["qa_lead", "autonomous_qa_engineer", "security_engineer"],
            "skills": ["game-programmer", "web-threejs-vite-game", "godot-gdscript-headless-testing", "unity-csharp-scripting", "unreal-cpp-gameplay"],
            "mcps": ["godot", "godot_ai", "unity", "unreal", "playwright"],
            "oracles": ["python scripts/engine_qa_pipeline.py verify-replay", "python scripts/economy_systems_harness.py audit-3cs"],
        },
        "ui_and_web_craft": {
            "writers": ["ui_designer", "game_programmer"],
            "reviewers": ["ux_researcher", "art_director", "qa_lead"],
            "skills": ["ui-designer", "gemini-frontend-design", "design-taste-frontend", "emil-design-eng", "make-interfaces-feel-better", "unslop-anything", "web-design-guidelines", "impeccable"],
            "mcps": ["playwright"],
            "oracles": ["python scripts/visual_pipeline.py audit-palette", "python scripts/grading_rubric.py evaluate"],
        },
        "audio_and_voice": {
            "writers": ["audio_director", "voice_director"],
            "reviewers": ["qa_lead", "policy_analyst", "narrative_designer"],
            "skills": ["audio-director", "voice-director"],
            "mcps": [],
            "oracles": ["python scripts/voice_audio_pipeline.py analyze-wav", "python scripts/voice_audio_pipeline.py validate-manifest"],
        },
        "narrative_and_l10n": {
            "writers": ["narrative_designer", "localization_lead"],
            "reviewers": ["qa_lead", "ux_researcher", "policy_analyst"],
            "skills": ["narrative-designer", "localization-lead"],
            "mcps": [],
            "oracles": ["python scripts/narrative_l10n_pipeline.py audit-dialogue", "python scripts/narrative_l10n_pipeline.py audit-l10n"],
        },
        "security_policy_release": {
            "writers": ["release_engineer", "ci_expert", "account_engineer"],
            "reviewers": ["security_engineer", "policy_analyst", "qa_lead"],
            "skills": ["security-engineer", "policy-analyst", "release-engineer", "ci-expert", "steam-publish"],
            "mcps": [],
            "oracles": ["python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share", "python scripts/check_repository.py"],
        },
        "studio_maintenance": {
            "writers": ["studio_curator", "production_orchestrator", "game_director"],
            "reviewers": ["security_engineer", "policy_analyst", "ci_expert", "qa_lead"],
            "skills": ["studio-curator", "production-orchestrator", "planner", "gc-sweeper", "deep-research", "skill-scout", "skill-creator"],
            "mcps": [],
            "oracles": ["python scripts/studio_curator.py check", "python scripts/studio_benchmark.py --strict", "python scripts/studio_orchestrator.py audit-pipelines --format json"],
        },
    }

    local_skill_names = {s["name"] for s in skills_list}
    if include_global or global_skills_dir is not None:
        global_scan = _scan_global_toolkits(
            global_skills_dir,
            local_skill_names=local_skill_names,
            studio_kind="game_studio",
            include_all=include_all_global,
            verbose=verbose,
        )
        global_source = global_scan["source"]
        global_toolkits = global_scan["toolkits"]
        global_meta = {
            "total_discovered_before_filter": global_scan["total_discovered_before_filter"],
            "shadowed_by_local_count": global_scan["shadowed_by_local_count"],
            "omitted_global_count": global_scan["omitted_global_count"],
            "truncated": global_scan["truncated"],
            "local_precedence_rule": global_scan["local_precedence_rule"],
        }
    else:
        global_source = "disabled"
        global_toolkits = []
        global_meta = {
            "total_discovered_before_filter": 0,
            "shadowed_by_local_count": 0,
            "omitted_global_count": 0,
            "truncated": False,
            "local_precedence_rule": LOCAL_PRECEDENCE_RULE,
        }
    return {
        "schema_version": ORCH_CONTRACT_SCHEMA_VERSION,
        "studio_kind": "game_studio",
        "global_toolkits_source": global_source,
        "global_toolkits_meta": global_meta,
        "summary": {
            "roles_count": len(roles_list),
            "skills_count": len(skills_list),
            "mcp_servers_count": len(mcp_servers),
            "scripts_count": len(scripts_list),
            "global_toolkits_count": len(global_toolkits),
        },
        "roles": roles_list,
        "skills": skills_list,
        "mcp_servers": mcp_servers,
        "scripts": scripts_list,
        "specialist_affinity": specialist_affinity,
        "colab_blackwell_compute": COLAB_BLACKWELL_CAPABILITY,
        "global_toolkits": global_toolkits,
    }


def audit_pipelines(root: Path, *, strict: bool = False) -> dict[str, Any]:
    cap = build_capability_map(root, include_global=True)
    agents = load_studio_agents(root)
    errors: list[str] = []
    warnings: list[str] = []

    unmapped_skills = sorted(s["name"] for s in cap["skills"] if not s["bound_roles"])
    for sk in unmapped_skills:
        errors.append(f"Unmapped skill '.agents/skills/{sk}' is referenced by 0 studio agents")

    unreferenced_mcps = sorted(
        m["name"] for m in cap["mcp_servers"] if not m["bound_roles"] and not m.get("opt_in_disabled", False)
    )
    for mname in unreferenced_mcps:
        warnings.append(f"Configured MCP server '{mname}' is bound by 0 studio agents")

    missing_reviewers: list[str] = []
    for rid, rec in sorted(agents.items()):
        if not rec.independent_reviewers or rid in rec.independent_reviewers:
            missing_reviewers.append(rid)
            errors.append(f"Role '{rid}' has missing or self-referencing independent_reviewers")

    head_agents_missing_deep_research: list[str] = []
    for head_role in HEAD_AGENT_ROLES:
        rec = agents.get(head_role)
        if rec is None:
            continue
        if "deep-research" not in rec.skills or "search_web" not in rec.tools:
            head_agents_missing_deep_research.append(head_role)
            errors.append(
                f"Head agent '{head_role}' must declare both skill 'deep-research' and tool 'search_web'"
            )

    skill_names = {s["name"] for s in cap["skills"]}
    mcp_names = {m["name"] for m in cap["mcp_servers"]}
    overlap_defs: tuple[tuple[str, set[str], str, str], ...] = (
        (
            "frontend_direction_overlap",
            {"design-taste-frontend", "gemini-frontend-design"},
            "skills",
            "Pick strictly by surface: marketing/storefront -> design-taste-frontend; SaaS/workspace/custom UI -> gemini-frontend-design + impeccable (shape/operate/craft-floor). Never run both on the same screen.",
        ),
        (
            "motion_microcraft_overlap",
            {"emil-design-eng", "make-interfaces-feel-better"},
            "skills",
            "Split by concern: emil-design-eng owns motion physics/frequency/springs/break-ui; make-interfaces-feel-better owns static surface micro-craft (radii, shadows, optical alignment, tabular-nums). Standardize button :active press scale at scale(0.96) (band 0.96-0.97).",
        ),
        (
            "web_critique_overlap",
            {"impeccable", "unslop-anything", "web-design-guidelines"},
            "skills",
            "Stage 4 precedence: unslop-anything (scripts/detect.js) for single static anti-slop scan + web-design-guidelines for HTML/CSS/a11y code rules; invoke impeccable refinement verbs only on specific diagnosed defects; grade via scripts/grading_rubric.py.",
        ),
        (
            "3d_generation_overlap",
            {"3d-model-design", "ai-pipeline-artist", "hunyuan3d-specialist", "character-artist"},
            "skills",
            "Stage 1 route selector (pick ONE): Route A ruler-measurable props -> 3d-model-design + blender-hardsurface-modeling; Route B single-image watertight sculpt -> global image-to-sculpt (offline --import); Route C hero characters -> Mainlined Option 1 pixal3d-cpp (MIT TRELLIS.2/Pixal3D, local or colab CLI Linux GPU burst) or On-Hold Option 3 (Hi3D v3.0 / Meshy 7.5 / Hy3D 3.6 with M0 sign-off). Never run overlapping generators.",
        ),
        (
            "blender_mcp_overlap",
            {"rust_blender", "blender_cli"},
            "mcps",
            "Prefer rust_blender (rust-blender-mcp --exec guarded, 21 typed tools + 200-op atomic batch) for interactive/scene ops; use blender_cli for headless saved-file batch ops and bpy introspection.",
        ),
    )

    overlap_clusters: list[dict[str, Any]] = []
    for cid, members, kind, rule in overlap_defs:
        present = sorted(members & (skill_names if kind == "skills" else mcp_names))
        if len(present) >= 2:
            overlap_clusters.append(
                {
                    "cluster_id": cid,
                    "present_skills": present,
                    "canonical_precedence": rule,
                }
            )

    valid = (len(errors) == 0 and len(warnings) == 0) if strict else (len(errors) == 0)
    return {
        "schema_version": ORCH_CONTRACT_SCHEMA_VERSION,
        "studio_kind": "game_studio",
        "valid": valid,
        "strict": strict,
        "unmapped_skills": unmapped_skills,
        "unreferenced_mcps": unreferenced_mcps,
        "overlap_clusters": overlap_clusters,
        "missing_reviewers": missing_reviewers,
        "head_agents_missing_deep_research": head_agents_missing_deep_research,
        "errors": errors,
        "warnings": warnings,
    }


def route_pipeline(root: Path, pipeline_name: str) -> dict[str, Any]:
    if pipeline_name not in VALID_PIPELINES:
        raise ValueError(f"Unsupported pipeline '{pipeline_name}'; expected one of {VALID_PIPELINES}")
    agents = load_studio_agents(root)

    def _stage(
        stage_id: str,
        owner_role: str,
        primary_skills: list[str],
        on_demand_skills: list[str],
        excluded_redundant_skills: list[str],
        mcp_servers: list[str],
        oracle_commands: list[str],
        independent_reviewer: str,
        grading_domain: str,
        deep_research_triggers: list[str],
    ) -> dict[str, Any]:
        anchor = gr.DOMAIN_ANCHORS[grading_domain]
        return {
            "stage_id": stage_id,
            "owner_role": owner_role,
            "capability_tier": agents[owner_role].capability_tier if owner_role in agents else "balanced_workhorse",
            "thinking_level": agents[owner_role].thinking_level if owner_role in agents else "medium",
            "primary_skills": primary_skills,
            "on_demand_skills": on_demand_skills,
            "excluded_redundant_skills": excluded_redundant_skills,
            "mcp_servers": mcp_servers,
            "oracle_commands": oracle_commands,
            "independent_reviewer": independent_reviewer,
            "done_contract_grader": "qa_lead" if owner_role != "qa_lead" else "production_orchestrator",
            "grading_domain": grading_domain,
            "benchmark_10_anchor": anchor["benchmark_10"],
            "hard_cap_defects": list(anchor["critical_cap_flags"]) + list(anchor["other_cap_flags"]),
            "deep_research_gate_triggers": deep_research_triggers,
        }

    pipelines: dict[str, list[dict[str, Any]]] = {
        "3d-character": [
            _stage(
                "stage_0_reference_metrics_legal",
                "art_director",
                ["art-director"],
                ["ai-pipeline-artist", "deep-research", "policy-analyst"],
                ["hunyuan3d-specialist"],
                [],
                [
                    "python scripts/visual_pipeline.py audit-palette",
                    "python scripts/visual_pipeline.py audit-reference",
                    "python scripts/asset_pipeline.py legal-brief --format markdown",
                ] + [f"python scripts/character_art.py character.json --through {gate}" for gate in ("sketches", "design", "turnaround")],
                "game_director",
                "stylized_3d_character",
                ["New visual style or novel character pipeline before Stage 1 lock"],
            ),
            _stage(
                "stage_1_geometry_route_selector",
                "character_artist",
                ["character-artist", "3d-model-design"],
                ["ai-pipeline-artist", "hunyuan3d-specialist", "image-to-sculpt"],
                ["environment-artist"],
                ["rust_blender", "blender_cli"],
                ["python scripts/visual_pipeline.py verify --require-c2pa", "python scripts/visual_pipeline.py audit-silhouette --emit-grading-flags"]
                + [f"python scripts/character_art.py character.json --through {gate}" for gate in ("clay", "sculpt")],
                "art_director",
                "realistic_3d_humanoid",
                ["Any <5.0/10 DISCARD on silhouette/anatomy or evaluating new 3D generation models"],
            ),
            _stage(
                "stage_2_retopo_uv_bake",
                "technical_artist",
                ["technical-artist", "blender-retopology-uv", "blender-texture-baking"],
                ["blender-workflow-recipes"],
                ["hunyuan3d-specialist", "ai-pipeline-artist"],
                ["rust_blender", "blender_cli"],
                [f"python scripts/character_art.py character.json --through {gate}" for gate in ("retopo", "uv", "bake", "texture")]
                + ["python scripts/visual_pipeline.py audit-image --check-pbr-albedo --emit-grading-flags"],
                "art_director",
                "realistic_3d_humanoid",
                ["Any <3.0/10 UV stretch/overlap or improper texture mapping cap"],
            ),
            _stage(
                "stage_3_rigging_and_deformation",
                "technical_animator",
                ["technical-animator", "3d-rigging-animation", "blender-character-rigging"],
                ["gameplay-animator"],
                ["character-artist"],
                ["rust_blender", "blender_cli"],
                ["python scripts/rig_pipeline.py validate"]
                + [f"python scripts/character_art.py character.json --through {gate}" for gate in ("skin", "animation")],
                "gameplay_animator",
                "stylized_3d_character",
                ["Extreme-pose deformation failures or <5.0/10 DISCARD on rig skinning"],
            ),
            _stage(
                "stage_4_blender_asset_qa_and_export",
                "technical_artist",
                ["blender-asset-qa", "blender-export-pipelines"],
                ["3d-model-design", "vork-specialist"],
                ["ai-pipeline-artist"],
                ["rust_blender", "blender_cli"],
                ["python scripts/grading_rubric.py audit-qa-json <qa.json> --domain realistic_3d_humanoid", "python scripts/asset_pipeline.py verify", "python scripts/studio_orchestrator.py validate-handoff <handoff.json> --require-pass --require-grading", "python scripts/character_art.py character.json --through engine"],
                "qa_lead",
                "realistic_3d_humanoid",
                ["Any blender-asset-qa hard-cap defect triggering DISCARD"],
            ),
            _stage(
                "stage_5_independent_market_grading",
                "qa_lead",
                ["qa-lead", "art-director"],
                ["deep-research"],
                ["character-artist"],
                [],
                ["python scripts/grading_rubric.py evaluate <grade.json> --require-cross-family", "python scripts/engine_qa_pipeline.py audit-gate <gate.json> --require-grading", "python scripts/character_art.py character.json"],
                "game_director",
                "realistic_3d_humanoid",
                ["Mandatory on any <5.0/10 DISCARD verdict before re-attempting generation"],
            ),
        ],
        "3d-prop": [
            _stage(
                "stage_0_metrics_and_reference",
                "environment_artist",
                ["environment-artist", "art-director"],
                ["level-designer", "ai-pipeline-artist"],
                ["hunyuan3d-specialist"],
                [],
                ["python scripts/visual_pipeline.py audit-palette", "python scripts/visual_pipeline.py audit-reference"],
                "art_director",
                "3d_prop_environment",
                ["New modular kit metrics or shader look-dev standard"],
            ),
            _stage(
                "stage_1_hardsurface_or_sculpt_authoring",
                "environment_artist",
                ["3d-model-design", "blender-hardsurface-modeling"],
                ["ai-pipeline-artist", "image-to-sculpt", "blender-workflow-recipes"],
                ["hunyuan3d-specialist"],
                ["rust_blender", "blender_cli"],
                ["python scripts/visual_pipeline.py audit-image --check-pbr-albedo --emit-grading-flags"],
                "technical_artist",
                "3d_prop_environment",
                ["Any <5.0/10 DISCARD on prop silhouette or texel density"],
            ),
            _stage(
                "stage_2_qa_export_and_grading",
                "technical_artist",
                ["blender-asset-qa", "blender-export-pipelines"],
                ["deep-research", "vork-specialist"],
                ["ai-pipeline-artist"],
                ["rust_blender", "blender_cli"],
                ["python scripts/grading_rubric.py audit-qa-json <qa.json> --domain 3d_prop_environment", "python scripts/grading_rubric.py evaluate <grade.json>"],
                "qa_lead",
                "3d_prop_environment",
                ["Mandatory on <5.0/10 DISCARD or recurring UV/bake failures"],
            ),
        ],
        "gameplay": [
            _stage(
                "stage_1_systems_and_metrics",
                "systems_designer",
                ["systems-designer"],
                ["level-designer", "economy-designer"],
                [],
                [],
                ["python scripts/economy_systems_harness.py audit-3cs"],
                "game_director",
                "engineering_code",
                ["Novel core loop or competitive tuning calibration"],
            ),
            _stage(
                "stage_2_engine_implementation",
                "game_programmer",
                ["game-programmer"],
                ["web-threejs-vite-game", "godot-gdscript-headless-testing", "unity-csharp-scripting", "unreal-cpp-gameplay"],
                [],
                ["godot", "godot_ai", "unity", "unreal"],
                ["python scripts/engine_qa_pipeline.py verify-replay", "node scripts/comment_rules.ts --staged"],
                "engine_harness_engineer",
                "engineering_code",
                ["Recurring desync/physics failures or <5.0/10 DISCARD"],
            ),
            _stage(
                "stage_3_automated_qa_and_grading",
                "qa_lead",
                ["qa-lead", "autonomous-qa-engineer"],
                ["deep-research"],
                ["game-programmer"],
                ["playwright"],
                ["python scripts/engine_qa_pipeline.py audit-playtest <panel.json> --require-full-panel --require-grading", "python scripts/grading_rubric.py evaluate <grade.json> --require-cross-family"],
                "game_director",
                "engineering_code",
                ["Mandatory on <5.0/10 DISCARD or systemic test failures"],
            ),
        ],
        "ui-web": [
            _stage(
                "stage_1_direction_and_ia",
                "ui_designer",
                ["ui-designer", "gemini-frontend-design"],
                ["design-taste-frontend", "impeccable"],
                ["unslop-anything"],
                [],
                ["python scripts/visual_pipeline.py audit-palette"],
                "art_director",
                "web_app_ui",
                ["Pick ONE direction skill by surface: design-taste-frontend for marketing/storefront OR gemini-frontend-design + impeccable for SaaS/HUD/workspace"],
            ),
            _stage(
                "stage_2_engineering_build",
                "game_programmer",
                ["game-programmer", "web-threejs-vite-game"],
                ["ui-designer"],
                ["design-taste-frontend", "impeccable"],
                [],
                ["node scripts/comment_rules.ts --staged"],
                "ui_designer",
                "engineering_code",
                ["Complex canvas/HUD integration architecture"],
            ),
            _stage(
                "stage_3_motion_and_tactile_craft",
                "ui_designer",
                ["emil-design-eng", "make-interfaces-feel-better"],
                [],
                ["design-taste-frontend"],
                [],
                ["python scripts/engine_qa_pipeline.py audit-focus-graph"],
                "ux_researcher",
                "web_app_ui",
                ["Standardize button :active press scale at scale(0.96) (band 0.96-0.97)"],
            ),
            _stage(
                "stage_4_anti_slop_and_guidelines",
                "ui_designer",
                ["unslop-anything", "web-design-guidelines"],
                ["impeccable"],
                ["design-taste-frontend"],
                ["playwright"],
                ["node .agents/skills/unslop-anything/scripts/detect.js --json"],
                "qa_lead",
                "web_app_ui",
                ["Invoke impeccable refinement verbs only on diagnosed defects"],
            ),
            _stage(
                "stage_5_independent_adversarial_grading",
                "qa_lead",
                ["qa-lead", "webapp-testing"],
                ["deep-research"],
                ["ui-designer"],
                ["playwright"],
                ["python scripts/grading_rubric.py evaluate <grade.json> --require-cross-family", "python scripts/studio_orchestrator.py validate-handoff <handoff.json> --require-pass --require-grading"],
                "art_director",
                "web_app_ui",
                ["Mandatory on <5.0/10 DISCARD or layout/a11y hard-cap triggers"],
            ),
        ],
        "audio-voice": [
            _stage(
                "stage_1_audio_voice_authoring",
                "audio_director",
                ["audio-director", "voice-director"],
                ["policy-analyst"],
                [],
                [],
                ["python scripts/voice_audio_pipeline.py check-model", "python scripts/voice_audio_pipeline.py analyze-wav"],
                "qa_lead",
                "engineering_code",
                ["Evaluating new commercial-safe local TTS models or middleware specs"],
            ),
            _stage(
                "stage_2_compliance_and_grading",
                "voice_director",
                ["voice-director"],
                ["policy-analyst", "narrative-designer"],
                [],
                [],
                ["python scripts/voice_audio_pipeline.py validate-manifest", "python scripts/grading_rubric.py evaluate <grade.json>"],
                "policy_analyst",
                "writing_narrative_spec",
                ["Mandatory on <5.0/10 DISCARD or loudness/lip-sync failures"],
            ),
        ],
        "narrative-l10n": [
            _stage(
                "stage_1_narrative_authoring",
                "narrative_designer",
                ["narrative-designer"],
                ["deep-research"],
                [],
                [],
                ["python scripts/narrative_l10n_pipeline.py audit-dialogue"],
                "game_director",
                "writing_narrative_spec",
                ["Major worldbuilding or branching dialogue schema changes"],
            ),
            _stage(
                "stage_2_localization_and_grading",
                "localization_lead",
                ["localization-lead"],
                ["ux-researcher"],
                [],
                [],
                ["python scripts/narrative_l10n_pipeline.py audit-l10n", "python scripts/narrative_l10n_pipeline.py pseudo-l10n", "python scripts/grading_rubric.py evaluate <grade.json>"],
                "qa_lead",
                "writing_narrative_spec",
                ["Mandatory on <5.0/10 DISCARD or RTL/CJK/ICU truncation failures"],
            ),
        ],
        "security-release": [
            _stage(
                "stage_1_security_and_policy_audit",
                "security_engineer",
                ["security-engineer", "policy-analyst"],
                ["deep-research"],
                [],
                [],
                ["python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share", "python scripts/asset_pipeline.py legal-brief --format markdown"],
                "qa_lead",
                "engineering_code",
                ["New platform policy, store compliance statute, or zero-trust architecture change"],
            ),
            _stage(
                "stage_2_release_packaging_and_ci",
                "release_engineer",
                ["release-engineer", "ci-expert", "steam-publish"],
                [],
                [],
                [],
                ["python scripts/check_repository.py", "python scripts/studio_benchmark.py --strict", "python scripts/grading_rubric.py evaluate <grade.json>"],
                "security_engineer",
                "engineering_code",
                ["Mandatory on <5.0/10 DISCARD or release certification failure"],
            ),
        ],
        "studio-maintenance": [
            _stage(
                "stage_1_research_and_audit",
                "studio_curator",
                ["studio-curator", "deep-research"],
                ["skill-scout", "skill-creator", "planner", "gc-sweeper"],
                [],
                [],
                ["python scripts/studio_curator.py check", "python scripts/studio_orchestrator.py audit-pipelines --format json"],
                "security_engineer",
                "engineering_code",
                ["Mandatory before locking major studio workflow/model-routing changes or after <5.0/10 DISCARD"],
            ),
            _stage(
                "stage_2_verification_and_wiki_sync",
                "ci_expert",
                ["ci-expert"],
                ["studio-curator"],
                [],
                [],
                ["python scripts/check_repository.py", "python scripts/wiki_sync.py index --check", "python scripts/studio_benchmark.py --strict", "node scripts/comment_rules.ts --strict ."],
                "qa_lead",
                "engineering_code",
                ["Mandatory on <5.0/10 DISCARD or CI governance regression"],
            ),
        ],
        "mobile-game": mobile_pipeline_stages(_stage),
    }

    stages = pipelines[pipeline_name]
    out: dict[str, Any] = {
        "schema_version": ORCH_CONTRACT_SCHEMA_VERSION, "studio_kind": "game_studio", "pipeline": pipeline_name,
        "description": PIPELINE_DESCRIPTIONS[pipeline_name], "stage_count": len(stages), "policy_warnings": [], "stages": stages,
    }
    if cb_pipe := colab_compute_for_pipeline(pipeline_name):
        out["colab_blackwell_compute"] = cb_pipe
    return out


def format_capability_map_markdown(cap: dict[str, Any]) -> str:
    s = cap["summary"]
    lines = [
        "# Studio Dynamic Capability Map",
        "",
        f"- **Studio Kind**: `{cap['studio_kind']}` · **Roles**: `{s['roles_count']}` · **Skills**: `{s['skills_count']}` · **MCP Servers**: `{s['mcp_servers_count']}` · **Scripts**: `{s['scripts_count']}` · **Global Toolkits**: `{s['global_toolkits_count']}`",
        "",
        "## Specialist Affinity by Domain",
        "",
        "| Domain | Writers | Independent Reviewers | Primary Skills | MCPs |",
        "|---|---|---|---|---|",
    ]
    for dom, info in cap["specialist_affinity"].items():
        w = ", ".join(f"`{r}`" for r in info["writers"][:4])
        r = ", ".join(f"`{rv}`" for rv in info["reviewers"][:3])
        sk = ", ".join(f"`{x}`" for x in info["skills"][:4])
        mc = ", ".join(f"`{m}`" for m in info["mcps"]) or "—"
        lines.append(f"| `{dom}` | {w} | {r} | {sk} | {mc} |")
    if cap["global_toolkits"]:
        gmeta = cap.get("global_toolkits_meta") or {}
        lines.extend([
            "",
            f"## Portable Global Toolkits (`{cap.get('global_toolkits_source', 'unknown')}` · shadowed by local: `{gmeta.get('shadowed_by_local_count', 0)}` · omitted: `{gmeta.get('omitted_global_count', 0)}`)",
            "",
            f"- **Precedence**: {gmeta.get('local_precedence_rule', LOCAL_PRECEDENCE_RULE)}",
        ])
        for gt in cap["global_toolkits"]:
            doms = ", ".join(gt.get("domains") or [])
            desc = gt.get("description")
            if desc:
                lines.append(f"- **`{gt['name']}`** (`{gt['category']}` · {doms}): {desc}")
            else:
                lines.append(f"- **`{gt['name']}`** (`{gt['category']}` · {doms})")
    lines.extend(format_colab_compute_markdown_lines(cap["colab_blackwell_compute"]))
    return "\n".join(lines)


def format_audit_pipelines_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Studio Pipeline & Capability Audit",
        "",
        f"- **Valid**: `{report['valid']}` · **Strict**: `{report['strict']}`",
        f"- **Unmapped Skills**: `{len(report['unmapped_skills'])}` · **Unreferenced MCPs**: `{len(report['unreferenced_mcps'])}` · **Missing Reviewers**: `{len(report['missing_reviewers'])}` · **Head Agents Missing `deep-research`**: `{len(report['head_agents_missing_deep_research'])}`",
        "",
        "## Resolved Overlap Clusters & Stage Precedence",
        "",
    ]
    for cl in report["overlap_clusters"]:
        members = ", ".join(f"`{m}`" for m in cl["present_skills"])
        lines.append(f"- **`{cl['cluster_id']}`** ({members}): {cl['canonical_precedence']}")
    if report["errors"]:
        lines.extend(["", "## Errors", ""])
        for e in report["errors"]:
            lines.append(f"- {e}")
    if report["warnings"]:
        lines.extend(["", "## Warnings", ""])
        for w in report["warnings"]:
            lines.append(f"- {w}")
    return "\n".join(lines)


def format_route_pipeline_markdown(plan: dict[str, Any]) -> str:
    lines = [
        f"# Canonical Non-Redundant Pipeline — `{plan['pipeline']}`",
        "",
        "| Stage | Owner (`tier`) | Primary Skills | Excluded Redundant | Independent Reviewer | Grading Domain |",
        "|---|---|---|---|---|---|",
    ]
    for st in plan["stages"]:
        ps = ", ".join(f"`{x}`" for x in st["primary_skills"])
        ex = ", ".join(f"`{x}`" for x in st["excluded_redundant_skills"]) or "—"
        lines.append(
            f"| `{st['stage_id']}` | `{st['owner_role']}` (`{st['capability_tier']}`) | {ps} | {ex} | `{st['independent_reviewer']}` | `{st['grading_domain']}` |"
        )
    if plan.get("colab_blackwell_compute"):
        lines.extend(format_colab_compute_markdown_lines(plan["colab_blackwell_compute"]))
    return "\n".join(lines)


def format_route_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# Production Orchestrator Routing Plan",
        "",
        f"- **Effort Tier**: `{result['effort_tier']}` · **Gear**: `{result.get('orchestration_gear', 'production_centralized')}` · **Topology**: `{result['topology']}` · **Provider Policy**: `{result['provider_policy']}`",
        f"- **`$deep-research` Prompt Calibration Recommended**: `{result['recommend_deep_research_calibration']}`",
        "",
        "## Assigned Specialists",
        "",
        "| Role | Pod | Mode | Gemini Model (`thinking`) | Independent Reviewer(s) | Matched Signals |",
        "|---|---|---|---|---|---|",
    ]
    for item in result["assignments"]:
        mode = "read-only" if item["read_only"] else "writer"
        revs = f"`{item['independent_reviewer']}`"
        sigs = ", ".join(f"`{s}`" for s in item["matched_signals"][:4]) or "—"
        lines.append(
            f"| `{item['role_id']}` | {item['pod_label']} | {mode} | `{item['model']}` (`{item['thinking_level']}`) | {revs} | {sigs} |"
        )
    if result.get("matched_skills"):
        for match in result["matched_skills"]:
            choice = match["primary_owner"] or "unassigned"
            if match["api_gate"] != "none":
                choice = f"advisory only ({match['api_gate']})"
            lines.append(f"- `{match['skill']}` -> {choice}")
    lines.extend(game_knowledge.markdown(result.get("game_knowledge", [])))
    lines.extend(["", "## Scheduled Execution Waves", ""])
    for wave in result["wave_plan"]["scheduled_waves"]:
        roles_str = ", ".join(f"`{r}`" for r in wave["roles"])
        lines.append(
            f"- **Wave {wave['wave_index']}** (`{wave['phase']}` · workspace `{wave['workspace_isolation']}`): {roles_str}"
        )
    if result["wave_plan"]["conflicts"]:
        lines.extend(["", "## Serialized `write_globs` Conflicts", ""])
        for c in result["wave_plan"]["conflicts"]:
            globs = ", ".join(f"`{g['glob_a']}` <-> `{g['glob_b']}`" for g in c["overlapping_globs"][:3])
            lines.append(f"- `{c['role_a']}` vs `{c['role_b']}`: {globs}")
    if result["tripwires"]:
        lines.extend(["", "## Mandatory Cross-Cutting Tripwires", ""])
        for tw in result["tripwires"]:
            lines.append(f"- **`{tw['trigger']}`** (`{tw['required_role']}`): {tw['action']}")
    tk_block = result.get("toolkit_on_demand") or {}
    if tk_block.get("catalog_loaded"):
        lines.extend(["", "## Toolkit On-Demand", ""])
        by_role = tk_block.get("by_role") or {}
        for item in result["assignments"]:
            rid = item["role_id"]
            rtk = by_role.get(rid) or item.get("toolkit_on_demand") or {}
            sk_str = ", ".join(
                f"`{s['relative_path']}` (`api_gate={s['api_gate']}`)"
                for s in (rtk.get("submodule_skills") or [])[:4]
            ) or "none"
            gl_str = ", ".join(
                f"`{g.get('cli_binary') or g['name']}`"
                for g in (rtk.get("global_skills_and_clis") or [])[:4]
            ) or "none"
            pl_str = ", ".join(
                f"`{p['relative_path']}` ({'enabled' if p.get('enabled_by_default') else 'opt-in'})"
                for p in (rtk.get("workspace_plugins") or [])
            ) or "none"
            lines.append(f"- **`{rid}`**: skills={sk_str}; global={gl_str}; plugins={pl_str}")
    return "\n".join(lines)


def format_wave_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# Wave Concurrency & Write-Glob Lock Check",
        "",
        f"- **Valid**: `{result['valid']}` · **Has Writer Conflicts**: `{result['has_writer_conflicts']}`",
        "",
        "## Conflict-Free Waves",
        "",
    ]
    for wave in result["scheduled_waves"]:
        roles_str = ", ".join(f"`{r}`" for r in wave["roles"])
        lines.append(
            f"- **Wave {wave['wave_index']}** (`{wave['phase']}` · workspace `{wave['workspace_isolation']}`): {roles_str}"
        )
    if result["conflicts"]:
        lines.extend(["", "## Detected Write-Glob Overlaps", ""])
        for c in result["conflicts"]:
            globs = ", ".join(f"`{g['glob_a']}` <-> `{g['glob_b']}`" for g in c["overlapping_globs"][:4])
            lines.append(f"- `{c['role_a']}` vs `{c['role_b']}`: {globs}")
    if result["recommended_independent_reviewers"]:
        revs = ", ".join(f"`{r}`" for r in result["recommended_independent_reviewers"])
        lines.extend(["", f"- **Recommended Independent Reviewers**: {revs}"])
    return "\n".join(lines)


def format_brief_markdown(brief: dict[str, Any]) -> str:
    p1 = brief["part_1_role_and_load"]
    p2 = brief["part_2_objective_and_revision"]
    p3 = brief["part_3_write_scope_and_negative_boundaries"]
    p4 = brief["part_4_acceptance_and_oracles"]
    p5 = brief["part_5_context_quarantine_and_output"]
    p6 = brief["part_6_effort_budget_and_stop_rule"]
    p7 = brief["part_7_review_and_escalation"]
    write_scope = "READ-ONLY (no file edits)" if p3["read_only"] else ", ".join(f"`{g}`" for g in p3["allowed_write_globs"])
    load = ", ".join(f"`{path}`" for path in p1["read_first"])
    lines = [
        f"# Delegation Brief — `{p1['role_id']}` ({brief['effort_tier']})",
        "",
        f"1. **Role & Progressive Disclosure Load** Read first {load}. Model: `{p1['model']}` (fallback `{p1['fallback_model']}`, thinking `{p1['thinking_level']}`, policy `{p1['provider_policy']}`). MCPs: {', '.join(f'`{m}`' for m in p1['mcp_servers']) or 'none'}.",
        f"2. **Bounded Objective & Input Revision**: {p2['objective']} (pinned revision: `{p2['input_commit_sha']}`).",
        f"3. **Write Scope & Negative Boundaries**: Allowed scope: {write_scope}.",
    ]
    for boundary in p3["negative_boundaries"]:
        lines.append(f"   - {boundary}")
    lines.append("4. **Quantitative Acceptance & Deterministic Oracles**:")
    for cmd in p4["deterministic_oracle_commands"]:
        lines.append(f"   - `{cmd}`")
    if p4.get("code_comment_policy"):
        lines.append(f"   - {p4['code_comment_policy']}")
    if p4.get("colab_blackwell_compute"):
        lines.append(f"   - {p4['colab_blackwell_compute']}")
    done = p4.get("done_contract") or {}
    if done.get("status") == "anchored":
        lines.append(f"   - **What Done Means (`{done['node_id']}`)**: {done['what_done_means']} {done['done_rule']}; check with `{done['evaluate_command']}`.")
        lines.append(f"     - grading: {done['grading_rule']}; end every commit for this goal with `{done['commit_trailer']}` so its files are tracked.")
        if done.get("delegation_rule"):
            lines.append(f"     - delegation: {done['delegation_rule']}.")
        for anc in done.get("ancestry") or []:
            lines.append(f"     - rolls up into `{anc['node_id']}` ({anc['level']}): {anc['what_done_means']}")
    else:
        lines.append(f"   - **What Done Means**: unanchored. {done.get('required_action', '')}")
    lines.append(f"5. **Context Quarantine & Output Contract**: Keep summary `<= {p5['max_summary_tokens']}` tokens and return a Default-FAIL typed JSON handoff:")
    lines.append("```json")
    lines.append(json.dumps(p5["default_fail_handoff_template"], indent=2))
    lines.append("```")
    lines.append(format_effort_and_refs(p1, p6))
    lines.append(
        f"7. **Independent Reviewer & Escalation**: Route completed handoff to `{p7['independent_reviewer']}`. Escalate operational blockers to `{p7['escalate_operational_blockers_to']}`, creative/scope decisions to `{p7['escalate_creative_or_scope_to']}`, and studio tooling updates to `{p7['escalate_studio_tooling_to']}`."
    )
    lines.extend(game_knowledge.markdown(p4.get("game_knowledge", [])))
    tk = brief.get("toolkit_on_demand") or {}
    if tk.get("catalog_loaded"):
        lines.extend(["", "## Toolkit On-Demand", ""])
        lines.append(
            f"- **Catalog**: `{tk['catalog_path']}` (engine filter: `{tk.get('engine_filter') or 'all'}` · matching submodule skills: `{tk.get('total_matching_submodule_skills', 0)}`)"
        )
        sub_skills = tk.get("submodule_skills") or []
        if sub_skills:
            lines.append("- **Submodule Skills**:")
            for sk in sub_skills:
                lines.append(
                    f"  - `{sk['relative_path']}` (`api_gate={sk['api_gate']}`): {sk['when_to_use']}"
                )
        append_engine_refs_markdown(lines, tk)
        globals_list = tk.get("global_skills_and_clis") or []
        if globals_list:
            g_str = ", ".join(
                f"`{g['name']}`" + (f" (`{g['cli_binary']}`)" if g.get("cli_binary") else "")
                for g in globals_list
            )
            lines.append(f"- **Global Skills & CLIs**: {g_str}")
        plugins_list = tk.get("workspace_plugins") or []
        if plugins_list:
            p_str = ", ".join(
                f"`{p['relative_path']}` ({'enabled' if p.get('enabled_by_default') else 'opt-in'}; MCPs: {', '.join(p.get('mcp_servers') or [])})"
                for p in plugins_list
            )
            lines.append(f"- **Workspace `.agents/plugins/*` MCPs**: {p_str}")
    return "\n".join(lines)


def format_audit_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Studio Orchestration Roster Audit",
        "",
        f"- **Valid**: `{report['valid']}` · **Total Agents**: `{report['total_agents']}` (`{report['writer_agents']}` writers / `{report['read_only_agents']}` read-only)",
        f"- **Overlapping Writer Pairs Requiring Serialization**: `{report['overlapping_writer_pairs_count']}`",
        "",
        "## Pod Coverage",
        "",
        "| Pod | Roles |",
        "|---|---:|",
    ]
    for pod_id, count in report["pod_counts"].items():
        lines.append(f"| {POD_DEFINITIONS[pod_id]['label']} | {count} |")
    if report["shared_exact_write_globs"]:
        lines.extend(["", "## Shared Exact `write_globs` Hotspots", ""])
        for glob_pat, owners in report["shared_exact_write_globs"].items():
            lines.append(f"- `{glob_pat}`: {', '.join(f'`{o}`' for o in owners)}")
    if report["errors"]:
        lines.extend(["", "## Errors", ""])
        for err in report["errors"]:
            lines.append(f"- {err}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="studio_orchestrator.py",
        description="Deterministic multi-agent routing, wave write-glob lock checking, delegation brief generation, and Default-FAIL handoff validation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_route = sub.add_parser("route", help="Route a user prompt to owning studio specialists, effort tier, waves, and tripwires.")
    p_route.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_route.add_argument("--prompt", type=str, default="")
    p_route.add_argument("--prompt-file", type=Path, default=None)
    p_route.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default=None)
    p_route.add_argument("--milestone", choices=("M0", "M1", "M2", "M3", "M4", "M5", "M6", "M7"), default=None)
    p_route.add_argument("--allow-any-model", action="store_true")
    p_route.add_argument("--max-roles", type=int, default=6)
    p_route.add_argument("--skills", default=None)
    p_route.add_argument("--format", choices=("json", "markdown"), default="json")

    p_trans = sub.add_parser("translate", help="Translate plain-English non-coder gameplay/production symptoms into canonical studio concepts and reference packs.")
    p_trans.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_trans.add_argument("--prompt", type=str, default="")
    p_trans.add_argument("--prompt-file", type=Path, default=None)
    p_trans.add_argument("--audience", choices=("non_coder", "cannot_read_code", "technical"), default="cannot_read_code")
    p_trans.add_argument("--limit", type=int, default=8)
    p_trans.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_rskill = sub.add_parser("route-skill", help="Resolve specific skill(s) or a task query to owning studio agent(s), waves, and multi-provider dispatch hints.")
    p_rskill.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_rskill.add_argument("--skill", default="")
    p_rskill.add_argument("--query", default="")
    p_rskill.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default=None)
    p_rskill.add_argument("--format", choices=("json", "markdown"), default="json")

    p_wave = sub.add_parser("check-wave", help="Check write_globs overlaps and compute conflict-free execution waves.")
    p_wave.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_wave.add_argument("--roles", required=True, help="Comma-separated studio role IDs.")
    p_wave.add_argument("--fail-on-conflict", action="store_true")
    p_wave.add_argument("--format", choices=("json", "markdown"), default="json")

    p_brief = sub.add_parser("build-brief", help="Generate a 7-part empirical delegation brief for a target studio role.")
    p_brief.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_brief.add_argument("--role", required=True)
    p_brief.add_argument("--objective", required=True)
    p_brief.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default=None)
    p_brief.add_argument("--reviewer", default=None)
    p_brief.add_argument("--commit-sha", default=None)
    p_brief.add_argument("--extra-constraints", default=None)
    p_brief.add_argument("--locked-assets", default=None, help="Comma-separated immutable UE actors, Blueprints, or GameplayTags.")
    p_brief.add_argument("--effort-tier", choices=VALID_EFFORT_TIERS, default="Tier 1")
    p_brief.add_argument("--allow-any-model", action="store_true")
    p_brief.add_argument("--done-node", default=None)
    p_brief.add_argument("--skills", default=None)
    p_brief.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_handoff = sub.add_parser("validate-handoff", help="Validate a Default-FAIL typed JSON handoff payload.")
    p_handoff.add_argument("handoff_path", type=Path)
    p_handoff.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_handoff.add_argument("--require-pass", action="store_true")
    p_handoff.add_argument("--require-grading", action="store_true")
    p_handoff.add_argument("--pass-threshold", type=float, default=None)
    p_handoff.add_argument("--allow-single-family", action="store_true")
    p_handoff.add_argument("--expected-reviewer-model", default=None)
    p_handoff.add_argument("--require-done-node", action="store_true")
    p_handoff.add_argument("--format", choices=("json", "markdown"), default="json")

    p_audit = sub.add_parser("audit-roster", help="Audit all studio roles for pod coverage, model resolution, reviewer pairing, and shared write_globs.")
    p_audit.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_audit.add_argument("--format", choices=("json", "markdown"), default="json")

    p_cap = sub.add_parser("capability-map", help="Dynamically scan live studio agents, skills, MCP servers, scripts, and optional global toolkits.")
    p_cap.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_cap.add_argument("--include-global", action="store_true")
    p_cap.add_argument("--global-skills-dir", type=Path, default=None)
    p_cap.add_argument("--all", dest="include_all_global", action="store_true", help="Include all non-shadowed global skills without studio-relevance filtering or cap.")
    p_cap.add_argument("--verbose", action="store_true", help="Include full skill description text in global_toolkits output.")
    p_cap.add_argument("--format", choices=("json", "markdown"), default="json")

    p_ap = sub.add_parser("audit-pipelines", help="Audit skill/MCP mapping, resolved overlap clusters, reviewer pairing, and head-agent deep-research access.")
    p_ap.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_ap.add_argument("--strict", action="store_true")
    p_ap.add_argument("--format", choices=("json", "markdown"), default="json")

    p_rp = sub.add_parser("route-pipeline", help="Emit a canonical non-redundant stage DAG for a studio production pipeline.")
    p_rp.add_argument("--pipeline", choices=VALID_PIPELINES, required=True)
    p_rp.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_rp.add_argument("--format", choices=("json", "markdown"), default="json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run_command(args, args.project_root.resolve())
    except (ValueError, OSError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


def _run_command(args: argparse.Namespace, root: Path) -> int:

    if args.command == "route":
        prompt_text = args.prompt
        if args.prompt_file is not None:
            prompt_text = args.prompt_file.read_text(encoding="utf-8")
        elif not prompt_text and not sys.stdin.isatty():
            prompt_text = sys.stdin.read()
        result = route_prompt(
            root,
            prompt_text,
            engine=args.engine,
            milestone=args.milestone,
            allow_any_model=args.allow_any_model,
            max_roles=args.max_roles,
            skills=[x.strip() for x in args.skills.split(",") if x.strip()] if args.skills else None,
        )
        print(format_route_markdown(result) if args.format == "markdown" else json.dumps(result, indent=2))
        return 0

    if args.command == "translate":
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        prompt_text = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file is not None else (args.prompt or ("" if sys.stdin.isatty() else sys.stdin.read()))
        aud = "cannot_read_code" if args.audience in ("non_coder", "cannot_read_code") else "technical"
        res = vt.translate(prompt_text, root=root, audience=aud, limit=args.limit)
        print(vt.format_translation_markdown(res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "route-skill":
        skills_arg = [x.strip() for x in args.skill.split(",") if x.strip()] if args.skill else None
        if not skills_arg and not args.query.strip():
            print(json.dumps({"valid": False, "error": "Provide --skill or --query"}, indent=2), file=sys.stderr)
            return 1
        result = sr.resolve_skill_owners(root, load_studio_agents(root), schedule_wave, skills=skills_arg, query=args.query, toolkit_catalog=load_toolkit_catalog(root), engine=args.engine)
        print(sr.format_route_skill_markdown(result) if args.format == "markdown" else json.dumps(result, indent=2))
        return 1 if result["unknown_skills"] else 0

    if args.command == "check-wave":
        roles = [r.strip() for r in args.roles.split(",") if r.strip()]
        result = schedule_wave(root, roles)
        print(format_wave_markdown(result) if args.format == "markdown" else json.dumps(result, indent=2))
        if not result["valid"]:
            return 1
        if args.fail_on_conflict and result["has_writer_conflicts"]:
            return 1
        return 0

    if args.command == "build-brief":
        try:
            brief = build_delegation_brief(
                root,
                args.role,
                args.objective,
                engine=args.engine,
                reviewer=args.reviewer,
                commit_sha=args.commit_sha,
                extra_constraints=args.extra_constraints,
                locked_assets=[x.strip() for x in args.locked_assets.split(",") if x.strip()] if args.locked_assets else None,
                effort_tier=args.effort_tier,
                allow_any_model=args.allow_any_model,
                done_node=args.done_node,
                skills=[x.strip() for x in args.skills.split(",") if x.strip()] if args.skills else None,
            )
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(json.dumps({"valid": False, "error": str(exc)}, indent=2), file=sys.stderr)
            return 1
        print(format_brief_markdown(brief) if args.format == "markdown" else json.dumps(brief, indent=2))
        return 0

    if args.command == "validate-handoff":
        try:
            payload = json.loads(args.handoff_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            err = {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Failed to read JSON: {exc}"]}
            print(json.dumps(err, indent=2))
            return 1
        result = validate_handoff_payload(
            root,
            payload,
            require_pass=args.require_pass,
            require_grading=bool(args.require_grading),
            pass_threshold=args.pass_threshold,
            allow_single_family=bool(args.allow_single_family),
            expected_reviewer_model=args.expected_reviewer_model,
            require_done_node=bool(args.require_done_node),
        )
        if args.format == "markdown":
            status = "PASS" if result["valid"] else "FAIL"
            lines = [f"# Handoff Validation ({status})", "", f"- **Verdict**: `{result.get('verdict')}` · **Valid**: `{result['valid']}`"]
            for e in result["errors"]:
                lines.append(f"- Error: {e}")
            print("\n".join(lines))
        else:
            print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 1

    if args.command == "audit-roster":
        report = audit_studio_roster(root)
        print(format_audit_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
        return 0 if report["valid"] else 1

    if args.command == "capability-map":
        cap = build_capability_map(
            root,
            include_global=bool(args.include_global),
            global_skills_dir=args.global_skills_dir,
            include_all_global=bool(args.include_all_global),
            verbose=bool(args.verbose),
        )
        print(format_capability_map_markdown(cap) if args.format == "markdown" else json.dumps(cap, indent=2))
        return 0

    if args.command == "audit-pipelines":
        report = audit_pipelines(root, strict=bool(args.strict))
        print(format_audit_pipelines_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
        return 0 if report["valid"] else 1

    if args.command == "route-pipeline":
        plan = route_pipeline(root, args.pipeline)
        print(format_route_pipeline_markdown(plan) if args.format == "markdown" else json.dumps(plan, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
