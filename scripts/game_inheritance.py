import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

from scripts import game_bootstrap, game_catalog, game_guard


SOURCE = Path(__file__).resolve().parents[1]
ALLOWED_SKILL_SCRIPTS = {".agents/skills/mm-terminology/scripts/lookup_term.py"}
UNITY_DEFECT_RULE_SOURCE = "tools/rehab/rules/unity-mathf-cbrt.json"
UNITY_DEFECT_RULE_TARGET = ".rehab/rules/unity-mathf-cbrt.json"
REVIEW_MODULES = {
    f"scripts/character_studio/{name}.py"
    for name in ("corrections", "fidelity", "frames", "guided_rig", "review", "session", "skinning", "uv_metrics", "viewer", "views")
}
REVIEW_FILES = REVIEW_MODULES | {
    f"scripts/character_studio/{name}" for name in ("fidelity.txt", "poses.json", "rigging.txt", "workflow.txt")
}
KIT_SKILLS = {"planner", "gc-sweeper"}
CI = ".github/workflows/ci.yml"
KIT_FILES = {
    ".rehab-lint.json", ".rehab-baseline.json", ".rehab-kit-version", ".claude/settings.json",
    ".gemini/settings.json", ".pre-commit-config.yaml", ".github/workflows/verify-changes.yml",
    CI, "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", "t3.json", "tools/rehab/defect-manifest.json",
}
GUIDE = """
## Studio delegation
Read PRODUCTION.md before work. M0 remains open until all discovery gates have owner approval.
Start with production_orchestrator and .agents/skills/production-orchestrator/SKILL.md across Gemini, Claude, OpenAI, swarms, and boosts.
Route skill-matched work to the exact owning specialist via route/route-skill/build-brief; preserve model: inherit and independent review.
Route creative decisions to game_director. Assign one writer per contract and an independent reviewer.
Only production_orchestrator or qa_lead may grade, using studio/done_contract.json and Default-FAIL evidence.
Load selected .gemini/agents profiles and .agents/skills on demand. Follow .agents/rules/code-comments.md.
After cloning, set STUDIO_SOURCE to any local studio clone containing the commit in studio/inheritance.json.
Run python scripts/studio_orchestrator.py route --milestone M0 --prompt "Plan discovery".
Invoke pinned cross-game CLIs via python -B scripts/studio_orchestrator.py --entry <harness_adapter.py|postmortem_registry.py|asset_staging.py|...> (list with --list-entries).
Use the pinned checkout for additional specialist references and commands. Never ship authoring tools.
Run python -B scripts/game_guard.py to check inheritance.
"""


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _json(root: Path, name: str, value: dict) -> None:
    _write(root, name, json.dumps(value, indent=2, sort_keys=True) + "\n")


def wire_claude_vocab_hook(root: Path) -> None:
    config = game_guard.read(root, ".rehab-lint.json")
    for req in (game_guard.VOCAB_HOOK, game_guard.VOCAB_GUARDS, game_guard.VOCAB_RETRIEVAL, game_guard.VOCAB_MATCHER):
        if req not in config.get("protected_paths", []):
            config.setdefault("protected_paths", []).append(req)
    _json(root, ".rehab-lint.json", config)
    claude_settings = game_guard.read(root, ".claude/settings.json")
    hooks = claude_settings.setdefault("hooks", {})
    ups = hooks.setdefault("UserPromptSubmit", [])
    hook_cmd = "python -B scripts/vocab_hook.py"
    if not any(h.get("command") == hook_cmd for entry in ups for h in (entry.get("hooks") or [])):
        ups.append({"hooks": [{"type": "command", "command": hook_cmd, "timeout": 5}]})
    _json(root, ".claude/settings.json", claude_settings)


def _bootstrap(root: Path, preset: str, skills: set[str]) -> set[str]:
    if not os.environ.get("REHAB_KIT_DIR"):
        raise ValueError("Set REHAB_KIT_DIR to a local rehab-kit checkout")
    kit = Path(os.environ["REHAB_KIT_DIR"]).resolve()
    script = kit / "scripts/project_start.py"
    command = [sys.executable, "-IB", str(script), ".", "--bootstrap", "--studio", "--engine", preset]
    result = subprocess.run(command, cwd=root, capture_output=True, timeout=120)
    if result.returncode:
        raise ValueError((result.stdout + result.stderr).decode(errors="replace"))
    paths = KIT_FILES | {f".agents/skills/{name}/SKILL.md" for name in KIT_SKILLS}
    continuity = runpy.run_path(str(kit / "scripts/continuity.py"))
    paths.update((continuity["LOCK"], continuity["WORKFLOW"]))
    runtime = continuity["runtime_files"]()
    paths.update(f"tools/rehab/{name}" for name in runtime)
    (root / continuity["LOCK"]).write_bytes(continuity["manifest"]("GEMINI.md", runtime, skills))
    config = game_guard.read(root, ".rehab-lint.json")
    config["game_prod"] = True
    config["protected_paths"].extend(["studio/done_contract.json", game_guard.MANIFEST, "scripts/game_guard.py"])
    config["layer_roots"].extend(["game/src", "game/Assets/Scripts", "game/Source"])
    _json(root, ".rehab-lint.json", config)
    wire_claude_vocab_hook(root)
    _write(root, "GEMINI.md", (root / "GEMINI.md").read_text(encoding="utf-8") + GUIDE)
    _write(root, CI, (root / CI).read_text(encoding="utf-8") + "      - run: python -B scripts/game_guard.py\n")
    return paths


def _protect_path(root: Path, rel: str) -> None:
    config = game_guard.read(root, ".rehab-lint.json")
    protected = config.setdefault("protected_paths", [])
    if rel not in protected:
        protected.append(rel)
        _json(root, ".rehab-lint.json", config)


def _optional_pinned_file(pin: str, rel: str) -> bytes | None:
    try:
        return game_catalog.snapshot(SOURCE, pin, [rel]).get(rel)
    except ValueError:
        return None


def _profile(text: str, skills: set[str]) -> str:
    def select(match: re.Match) -> str:
        lines = match.group().splitlines()
        return "\n".join([lines[0], *(line for line in lines[1:] if line.strip()[2:] in skills)]) + "\n"
    return re.sub(r"^skills:\n(?:  - [^\n]+\n)+", select, text, count=1, flags=re.M)


def _studio(root: Path, brief: dict, pin: str) -> set[str]:
    roles, skills = game_guard.selection(brief)
    paths = ["PRODUCTION.md", "studio/done_contract.json", "studio/ROSTER.md", "studio/model_catalog.json",
             ".gemini/commands/orchestrate.toml", ".agents/rules/code-comments.md", ".agents/rules/colab-blackwell-compute.md",
             game_guard.NON_CODER_RULE]
    if brief["engine"] == "unreal":
        paths.append(".agents/rules/unreal-mcp.md")
    if game_guard.is_mobile(brief):
        paths.append(game_guard.MOBILE_RULE)
    if brief["dimensions"] == "3d":
        paths.extend(sorted(REVIEW_FILES))
    paths.extend(f".gemini/agents/{role}.md" for role in sorted(roles))
    paths.extend(f".agents/skills/{name}" for name in sorted(skills - KIT_SKILLS))
    launchers = {
        "scripts/game_catalog.py": "scripts/studio_orchestrator.py",
        "scripts/game_guard.py": "scripts/game_guard.py",
        "scripts/vocab_hook.py": game_guard.VOCAB_HOOK,
        "scripts/vocab_guards.py": game_guard.VOCAB_GUARDS,
        "scripts/vocab_retrieval.py": game_guard.VOCAB_RETRIEVAL,
        "scripts/vocab_matcher.py": game_guard.VOCAB_MATCHER,
    }
    files = game_catalog.snapshot(SOURCE, pin, [*paths, *launchers])
    written = set()
    for name, content in files.items():
        if name not in REVIEW_MODULES and name not in ALLOWED_SKILL_SCRIPTS and Path(name).suffix not in (".md", ".txt", ".toml", ".json") and Path(name).name != "LICENSE":
            continue
        text = content.decode("utf-8").replace("\r\n", "\n")
        if name.startswith(".gemini/agents/"):
            text = _profile(text, skills)
        _write(root, name, text)
        written.add(name)
    for source, target in launchers.items():
        _write(root, target, files[source].decode("utf-8").replace("\r\n", "\n"))
        written.add(target)
    if brief["engine"] == "unity":
        rule_bytes = _optional_pinned_file(pin, UNITY_DEFECT_RULE_SOURCE)
        if rule_bytes is not None:
            _write(root, UNITY_DEFECT_RULE_TARGET, rule_bytes.decode("utf-8").replace("\r\n", "\n"))
            written.add(UNITY_DEFECT_RULE_TARGET)
    shims = []
    if brief["dimensions"] == "3d":
        shims.append("scripts/character_art.py")
    if game_guard.is_mobile(brief):
        shims.append(game_guard.MOBILE_SHIM)
    if "persistent_world" in (brief.get("features") or ()):
        shims.append(game_guard.PERSISTENT_WORLD_SHIM)
    shim = """from pathlib import Path
from runpy import run_path

if __name__ == "__main__":
    router = run_path(str(Path(__file__).with_name("studio_orchestrator.py")))
    raise SystemExit(router["main"](Path(__file__).name))
"""
    for target in shims:
        _write(root, target, shim)
        written.add(target)
    _write(root, "studio/WORKBOARD.md", "# M0 discovery\n\nOpen owner decisions in PRODUCTION.md.\n")
    _write(root, "handoff.md", "# Handoff\n\nDiscovery pending independent review.\n")
    _write(root, ".gitignore", ".env*\n*.pem\n*.key\n__pycache__/\n.rehab-tmp/\nAGENTS.local.md\n")
    return written | {"studio/WORKBOARD.md", "handoff.md", ".gitignore"}


def _initialize(root: Path, brief: dict) -> set[str]:
    if brief["engine"] == "unity":
        (root / "game/Assets").mkdir(parents=True)
    values = {key: brief[key] for key in ("title", "mode", "engine", "seed", "genre")}
    result = game_bootstrap.init_game(root, mobile=game_guard.is_mobile(brief), **values)
    if "PRODUCTION.md" not in result["written"] or result["skipped"]:
        raise ValueError("Incomplete game bootstrap")
    production = (root / "PRODUCTION.md").read_text(encoding="utf-8")
    _write(root, "PRODUCTION.md", production + game_guard.approved(brief))
    return set(result["written"])


def _revision() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip()


def install(root: Path, brief: dict) -> list[str]:
    root = root.resolve()
    _, skills = game_guard.selection(brief)
    git_dir = root / ".git"
    if not git_dir.is_dir() or git_dir.resolve() != git_dir or any(path != git_dir for path in root.iterdir()):
        raise ValueError("Expected an empty Git project")
    top = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=root, text=True).strip()
    if Path(top).resolve() != root:
        raise ValueError("Expected Git root")
    subprocess.run(["git", "config", "--local", "studio.source", str(SOURCE)], cwd=root, check=True)
    pin = _revision()
    preset = game_guard.ENGINES[brief["engine"]][0]
    paths = _bootstrap(root, preset, skills)
    paths.update(_studio(root, brief, pin))
    paths.update(_initialize(root, brief))
    if UNITY_DEFECT_RULE_TARGET in paths:
        _protect_path(root, UNITY_DEFECT_RULE_TARGET)
    manifest = {
        "version": 1, "brief": brief, "preset": preset,
        "rehab": game_guard.read(root, ".rehab-kit-version"),
        "studio": {"url": "https://github.com/Nick-Robi/ai-game-production.git", "sha": pin},
        "files": {name: game_guard.digest(root / name) for name in paths},
    }
    _json(root, game_guard.MANIFEST, manifest)
    game_guard.check_install(root, setup=True)
    return sorted(paths | {game_guard.MANIFEST})


def verify(root: Path) -> None:
    root = root.resolve()
    game_guard.check_install(root, setup=True)
    game_guard.lint(root)
    manifest = game_guard.read(root, game_guard.MANIFEST)
    command = [sys.executable, "-B", "scripts/studio_orchestrator.py", "route", "--milestone", "M0",
               "--engine", manifest["brief"]["engine"], "--prompt", "Plan discovery"]
    env = dict(os.environ, STUDIO_SOURCE=os.environ.get("STUDIO_SOURCE", str(SOURCE)), PYTHONUTF8="1")
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=90)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace"))
    route = json.loads(result.stdout)
    if not route["assignments"] or not route["toolkit_on_demand"]["catalog_loaded"]:
        raise ValueError("Missing studio routing dependencies")
    for test in ("test_defects.py", "test_verify_changes.py"):
        result = subprocess.run([sys.executable, "-IB", f"tools/rehab/{test}"], cwd=root, capture_output=True, timeout=180)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace"))
