import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ENGINES = {
    "web": ("threejs", ["web-threejs-vite-game", "webapp-testing"]),
    "godot": ("godot", ["godot-gdscript-headless-testing", "godot-export"]),
    "unity": ("unity", ["unity-csharp-scripting", "unity-build-pipeline"]),
    "unreal": ("unreal", ["unreal-cpp-gameplay", "unreal-packaging"]),
    "custom": ("general", []),
}
FEATURES = {
    "procedural": "gameplay_ai_pcg_engineer",
    "multiplayer": "netcode_backend_engineer",
    "narrative": "narrative_designer",
    "persistent_world": ("netcode_backend_engineer", "account_engineer"),
}
PERSISTENT_WORLD_SHIM = "scripts/persistent_world_chaos.py"
PERSISTENT_WORLD_SCRIPTS = ("scripts/persistent_world_sim.py", PERSISTENT_WORLD_SHIM)
MODES = {"ai_first_autonomous", "hybrid_ai", "human_only"}
MANIFEST = "studio/inheritance.json"
NON_CODER_RULE = ".agents/rules/non-coder-translation.md"
VOCAB_HOOK = "scripts/vocab_hook.py"
VOCAB_GUARDS = "scripts/vocab_guards.py"
VOCAB_RETRIEVAL = "scripts/vocab_retrieval.py"
VOCAB_MATCHER = "scripts/vocab_matcher.py"
MOBILE_RULE = ".agents/rules/mobile-game.md"
MOBILE_SHIM = "scripts/mobile_release_pipeline.py"
STOREFRONT = "game/compliance/mobile_storefront.json"
MOBILE_ROLES = {
    "release_engineer", "policy_analyst", "publishing_strategist", "account_engineer",
    "ci_expert", "technical_artist", "playtester_accessibility_ergonomist", "security_engineer",
}
MOBILE_PLATFORM = re.compile(r"(?<![^\W_])(?:ios|android|mobile|iphone|ipad)\d*(?![^\W_])", re.I)
REQUIRED = set("title slug seed genre engine mode platforms dimensions features scope art budget".split())


def is_mobile(brief: dict) -> bool:
    return any(MOBILE_PLATFORM.search(platform) for platform in brief["platforms"])


def selection(brief: dict) -> tuple[set[str], set[str]]:
    if not REQUIRED <= brief.keys() <= REQUIRED | {"owner"}:
        raise ValueError("Unexpected launch brief fields")
    if brief["mode"] not in MODES or brief["engine"] not in ENGINES or brief["dimensions"] not in ("2d", "3d"):
        raise ValueError("Invalid mode, engine or dimensions")
    if set(brief["features"]) - FEATURES.keys():
        raise ValueError("Invalid launch features")
    roles = {"production_orchestrator", "game_director", "game_programmer", "engine_harness_engineer", "qa_lead", "art_director"}
    roles.update(("systems_designer", "ui_designer", "ux_researcher", "audio_director"))
    for key in brief["features"]:
        mapped = FEATURES[key]
        if isinstance(mapped, str):
            roles.add(mapped)
        else:
            roles.update(mapped)
    skills = {"planner", "gc-sweeper", "gamedev-toolkit-router", "deep-research", "game-data-architecture", "skill-scout", "mm-terminology"}
    skills.update(ENGINES[brief["engine"]][1])
    if is_mobile(brief):
        roles.update(MOBILE_ROLES)
        skills.add("mobile-game-production")
    if brief["dimensions"] == "3d":
        roles.update(("character_artist", "technical_artist", "technical_animator", "gameplay_animator"))
        skills.update(("3d-model-design", "3d-rigging-animation"))
        if brief["engine"] == "web":
            skills.add("threejs-gltf-loading")
    else:
        roles.add("2d_art_animation_specialist")
    if "multiplayer" in brief["features"] and brief["engine"] == "godot":
        skills.add("godot-multiplayer")
    if "persistent_world" in brief["features"]:
        skills.add("persistent-world-engineer")
    return roles, skills | {role.replace("_", "-") for role in roles}


def read(root: Path, path: str) -> dict:
    return json.loads((root / path).read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check_mobile_files(root: Path, files: dict) -> None:
    required = {MOBILE_RULE, MOBILE_SHIM, STOREFRONT, "game/feature_ledger.json", ".agents/skills/mobile-game-production/SKILL.md"}
    required.update(f".gemini/agents/{role}.md" for role in MOBILE_ROLES)
    required.update(f".agents/skills/{role.replace('_', '-')}/SKILL.md" for role in MOBILE_ROLES)
    references = ("godot-mobile", "unity-mobile", "unreal-mobile", "web-capacitor-mobile",
                  "mobile-qa-and-profiling", "store-publishing-and-compliance")
    required.update(f".agents/skills/mobile-game-production/references/{name}.md" for name in references)
    for name in required:
        path = root / name
        if name not in files or not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing mobile inheritance file {name}")


def check_mobile_setup(root: Path, ledger: dict) -> None:
    from scripts.mobile_audit_helpers import MOBILE_SETUP_PREREQUISITES

    targets = ["ios", "android"]
    storefront = read(root, STOREFRONT)
    if storefront.get("platforms") != targets or ledger.get("targets") != targets:
        raise ValueError("Incorrect mobile storefront or ledger targets")
    if storefront.get("setup_prerequisites") != list(MOBILE_SETUP_PREREQUISITES):
        raise ValueError("Incorrect mobile setup_prerequisites")
    features = [item for item in ledger["features"] if item["id"] == "F004_mobile_safe_area_and_thermal"]
    if len(features) != 1 or features[0].get("passes") is not False or features[0].get("evidence") != []:
        raise ValueError("Expected one open F004_mobile_safe_area_and_thermal")


def check_brief(root: Path, brief: dict) -> None:
    ledger = read(root, "game/feature_ledger.json")
    production = (root / "PRODUCTION.md").read_text(encoding="utf-8")
    fields = {"title": "Title / working codename", "mode": "Studio Autonomy & AI-Provenance Mode",
              "seed": "Owner Creative Seed / Writing Brief", "genre": "Genre, 30-second loop & experience model (`MDA + DDE`)",
              "engine": "Engine, fixed-tick rate & primary language"}
    for key, label in fields.items():
        value = brief[key]
        if ledger["studio_mode" if key == "mode" else key] != value:
            raise ValueError(f"Ledger mismatch for {key}")
        display = f"`{value}`" if key in ("title", "mode", "engine") else value
        if f"- **{label}:** {display}" not in production:
            raise ValueError(f"Missing {key} in PRODUCTION.md")
    if not production.endswith(approved(brief)) or "- **Design Razor:** `<TBD" not in production:
        raise ValueError("Incorrect approved brief or M0 gates")
    if is_mobile(brief):
        check_mobile_setup(root, ledger)


def approved(brief: dict) -> str:
    return "\n## Approved launch brief\n\n" + "".join(
        f"- **{key.capitalize()}:** {json.dumps(value, ensure_ascii=False)}\n" for key, value in sorted(brief.items())
    )


def check_install(root: Path, setup: bool = False) -> None:
    manifest = read(root, MANIFEST)
    brief = manifest["brief"]
    roles, skills = selection(brief)
    if is_mobile(brief):
        check_mobile_files(root, manifest["files"])
    if "persistent_world" not in brief["features"]:
        for rel in (".agents/skills/persistent-world-engineer/SKILL.md", *PERSISTENT_WORLD_SCRIPTS):
            if (root / rel).exists():
                raise ValueError(f"Persistent-world overhead {rel} requires features: ['persistent_world']")
    if setup:
        check_brief(root, brief)
        for req in (NON_CODER_RULE, VOCAB_HOOK, VOCAB_GUARDS, VOCAB_RETRIEVAL, VOCAB_MATCHER):
            if req not in manifest["files"] or not (root / req).is_file():
                raise ValueError(f"Missing required translation file {req}")
        if {p.parent.name for p in root.glob(".agents/skills/*/SKILL.md")} != skills:
            raise ValueError("Incorrect skill selection")
        if {p.stem for p in root.glob(".gemini/agents/*.md")} != roles:
            raise ValueError("Incorrect agent selection")
        for name, expected in manifest["files"].items():
            path = root / name
            if not path.is_file() or path.resolve() != path or digest(path) != expected:
                raise ValueError(f"Missing or changed inheritance file {name}")
    available_skills = skills if setup else (skills | {p.parent.name for p in root.glob(".agents/skills/*/SKILL.md")})
    active_roles = roles if setup else (roles | {p.stem for p in root.glob(".gemini/agents/*.md")})
    for role in sorted(active_roles):
        text = (root / f".gemini/agents/{role}.md").read_text(encoding="utf-8")
        dependencies = re.findall(r"^  - ([a-z0-9-]+)$", text.split("skills:\n", 1)[1].split("tools:", 1)[0], re.M)
        missing_primary = role in roles and role.replace("_", "-") not in dependencies
        if missing_primary or (not setup and not dependencies) or (set(dependencies) - available_skills):
            raise ValueError(f"Unresolved skills for {role}")
    for skill in available_skills:
        if not (root / ".agents/skills" / skill / "SKILL.md").is_file():
            raise ValueError(f"Missing skill {skill}")
    config = read(root, ".rehab-lint.json")
    preset = ENGINES[brief["engine"]][0]
    allowed = {"auto", "general"} if preset == "general" else {preset}
    if manifest["preset"] != preset or config["engine"] not in allowed:
        raise ValueError("Engine preset mismatch")
    if manifest["rehab"] != read(root, ".rehab-kit-version") or not re.fullmatch("[0-9a-f]{40}", manifest["rehab"]["kit_sha"]):
        raise ValueError("Invalid rehab-kit revision")
    if not re.fullmatch("[0-9a-f]{40}", manifest["studio"]["sha"]):
        raise ValueError("Invalid studio pin")
    if config["game_prod"] is not True or config["canonical_context_file"] != "GEMINI.md" or config["disabled_rules"]:
        raise ValueError("Missing game protections")
    protected = {"GEMINI.md", ".rehab-lint.json", ".rehab-baseline.json", "tools/rehab", ".gemini/settings.json",
                 ".claude/settings.json", ".pre-commit-config.yaml", "studio/done_contract.json", MANIFEST}
    if protected - set(config["protected_paths"]) or config["allow_paid_scenario_api"]:
        raise ValueError("Incomplete guardrails")
    for path in ("tools/rehab/guard_protected_paths.py", "tools/rehab/verify_changes.py", ".gemini/settings.json", ".claude/settings.json"):
        if digest(root / path) != manifest["files"][path]:
            raise ValueError(f"Check inherited guard {path}")


def lint(root: Path) -> None:
    command = [sys.executable, "-B", "tools/rehab/anti_slop_lint.py", "--repo", ".", "--baseline", ".rehab-baseline.json"]
    result = subprocess.run(command, cwd=root, capture_output=True, timeout=90)
    if result.returncode:
        raise ValueError((result.stdout + result.stderr).decode(errors="replace"))


if __name__ == "__main__":
    check_install(Path(__file__).resolve().parents[1])
