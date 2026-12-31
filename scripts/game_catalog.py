import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


MODULES = (
    "__init__", "studio_orchestrator", "skill_routing", "game_knowledge", "vocab_guards", "vocab_retrieval",
    "vocab_matcher", "vocab_translator", "routing_guards", "mobile_audit_helpers", "contract_reader",
    "repository_discovery", "repository_frontmatter", "grading_rubric", "model_efficiency", "colab_compute_guards",
    "option1_3d_guards", "extended_3d_guards", "ue58_guards", "ue_version_guards",
    "character_retopo_guards", "modular_character_guards", "transitive_license_audit",
)
VISUAL_MODULES = (
    "visual_pipeline", "reference_image_audit", "calibration_diff_oracle",
    "pipeline_color_metrics", "pipeline_cube_lut",
    "option1_3d_guards", "extended_3d_guards", "ue58_guards", "ue_version_guards",
    "character_retopo_guards", "transitive_license_audit",
)
PERCEPTION_MODULES = (
    "__init__", "perception_io", "gameplay_perception", "engine_qa_pipeline", "grading_rubric",
    "repository_discovery", "repository_frontmatter", "modular_character_guards",
    *VISUAL_MODULES,
)
VOCAB_FILES = (
    "studio/game_knowledge.tsv",
    "studio/vocabulary/core_gamedev_ext.tsv",
    "studio/vocabulary/production_engineering.tsv",
    "studio/vocabulary/symptom_patterns.json",
    "studio/vocabulary/vocab_index.json",
)
ENTRY_MODULES: dict[str, tuple[str, ...]] = {
    "studio_orchestrator.py": MODULES,
    "character_art.py": ("__init__", "character_art", *VISUAL_MODULES),
    "mobile_release_pipeline.py": (
        "__init__", "mobile_audit_helpers", "mobile_release_pipeline", "pipeline_mobile_soak", "engine_smoke_runner",
    ),
    "persistent_world_chaos.py": ("__init__", "persistent_world_sim", "persistent_world_chaos"),
    "harness_adapter.py": ("__init__", "repository_frontmatter", "harness_adapter"),
    "asset_staging.py": ("__init__", "asset_staging"),
    "check_test_independence.py": ("__init__", "check_test_independence"),
    "yarn_manuscript_gate.py": ("__init__", "yarn_manuscript_gate"),
    "agent_memory.py": ("__init__", "memory_tx_io", "memory_store_io", "agent_memory"),
    "postmortem_registry.py": ("__init__", "postmortem_registry"),
    "gameplay_perception.py": PERCEPTION_MODULES,
    "closed_loop_playtester.py": (
        *PERCEPTION_MODULES, "memory_tx_io", "memory_store_io", "agent_memory",
        "playtest_sim", "playtest_oracles", "postmortem_registry", "gameplay_benchmark_ext", "closed_loop_playtester",
    ),
    "locomotion_oracle.py": ("__init__", "locomotion_oracle"),
    "ui_unslop_audit.py": ("__init__", "ui_unslop_audit"),
    "engine_ci_helpers.py": ("__init__", "engine_ci_helpers"),
}
ENTRY_DATA_FILES: dict[str, tuple[str, ...]] = {
    "studio_orchestrator.py": VOCAB_FILES,
    "postmortem_registry.py": ("studio/postmortems/catalog.json",),
    "closed_loop_playtester.py": ("studio/postmortems/catalog.json",),
}


def snapshot(source: Path, revision: str, paths: list[str]) -> dict[str, bytes]:
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Invalid studio pin")
    if not Path(source).is_dir():
        raise ValueError(f"Configured STUDIO_SOURCE directory does not exist: {source}")
    result = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=zip", revision, "--", *paths],
        cwd=source, capture_output=True, timeout=60,
    )
    if result.returncode:
        raise ValueError(f"Cannot resolve studio pin {revision} in {source}: {result.stderr.decode(errors='replace')}")
    with ZipFile(io.BytesIO(result.stdout)) as archive:
        return {p.filename: archive.read(p) for p in archive.infolist() if not p.is_dir()}


def resolve_studio_source(root: Path) -> Path | None:
    env_source = os.environ.get("STUDIO_SOURCE", "").strip()
    if env_source:
        return Path(env_source)
    proc = subprocess.run(
        ["git", "config", "--local", "--get", "studio.source"], cwd=root, capture_output=True, text=True,
    )
    configured = proc.stdout.strip() if proc.returncode == 0 else ""
    return Path(configured) if configured else None


def load_studio_snapshot(root: Path, paths: list[str], *, require_source: bool = False) -> dict[str, bytes] | None:
    source = resolve_studio_source(root)
    if source is None:
        if require_source:
            raise ValueError("STUDIO_SOURCE is not configured")
        return None
    inheritance_path = root / "studio/inheritance.json"
    if not inheritance_path.is_file():
        raise ValueError(f"Configured STUDIO_SOURCE {source} requires {inheritance_path} with a valid studio pin")
    raw = json.loads(inheritance_path.read_text(encoding="utf-8"))
    pin = raw.get("studio") if isinstance(raw, dict) else None
    sha = pin.get("sha") if isinstance(pin, dict) else None
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(f"Configured STUDIO_SOURCE {source} has missing or invalid commit pin in {inheritance_path}")
    return snapshot(source, sha, paths)


def resolve_entry_files(entry: str) -> list[str]:
    modules = ENTRY_MODULES.get(entry)
    if modules is None:
        raise ValueError(f"Unsupported studio entry: {entry}")
    files = [f"scripts/{name}.py" for name in dict.fromkeys(modules)]
    files.extend(ENTRY_DATA_FILES.get(entry, ()))
    return files


def _has_flag(args: list[str], *flags: str) -> bool:
    return any(arg == flag or arg.startswith(f"{flag}=") for arg in args for flag in flags)


def _parse_dispatch(entry: str, raw_args: list[str]) -> tuple[str, list[str]]:
    if entry != "studio_orchestrator.py" or not raw_args:
        return entry, list(raw_args)
    first = raw_args[0]
    if first == "--entry":
        if len(raw_args) < 2:
            raise SystemExit("Missing entry name after --entry")
        target = raw_args[1] if raw_args[1].endswith(".py") else f"{raw_args[1]}.py"
        return target, list(raw_args[2:])
    if first in ENTRY_MODULES:
        return first, list(raw_args[1:])
    return entry, list(raw_args)


def _default_entry_args(entry: str, args: list[str], root: Path, runtime_root: Path) -> list[str]:
    if not args or args in (["--help"], ["-h"]):
        return ["--help"]
    if "-h" in args or "--help" in args:
        return list(args)
    out = list(args)
    if entry == "studio_orchestrator.py" and not _has_flag(out, "--project-root"):
        out.extend(["--project-root", str(root)])
    elif entry == "harness_adapter.py" and not _has_flag(out, "--root", "--project-root"):
        out.extend(["--root", str(root)])
    elif entry == "check_test_independence.py" and out[0] == "scan" and not _has_flag(out, "--repo-root"):
        out.extend(["--repo-root", str(root)])
    elif entry == "asset_staging.py":
        if out[0] == "audit-gitignore-dvc" and not _has_flag(out, "--repo-root"):
            out.extend(["--repo-root", str(root)])
        elif out[0] == "stage-asset" and not _has_flag(out, "--project-root"):
            out.extend(["--project-root", str(root)])
    elif entry == "postmortem_registry.py":
        if not _has_flag(out, "--catalog") and not (root / "studio/postmortems/catalog.json").is_file():
            out.extend(["--catalog", str(runtime_root / "studio/postmortems/catalog.json")])
        if out[0] == "audit" and not _has_flag(out, "--project-root", "--repo-root"):
            out.extend(["--project-root", str(root)])
    return out


def main(entry: str = "studio_orchestrator.py", argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if entry == "studio_orchestrator.py" and raw_args == ["--list-entries"]:
        print(json.dumps(sorted(ENTRY_MODULES)))
        return 0
    selected, entry_args = _parse_dispatch(entry, raw_args)
    try:
        files = resolve_entry_files(selected)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    root = Path(__file__).resolve().parents[1]
    pin = json.loads((root / "studio/inheritance.json").read_text(encoding="utf-8"))["studio"]
    source = resolve_studio_source(root)
    if source is None:
        raise SystemExit(f"Set STUDIO_SOURCE to a local clone of {pin['url']} containing {pin['sha']}")
    try:
        data = snapshot(source, pin["sha"], files)
    except (ValueError, OSError) as error:
        raise SystemExit(f"Studio pin unavailable: {error}") from error
    with TemporaryDirectory() as directory:
        runtime_root = Path(directory)
        runtime = runtime_root / "scripts"
        runtime.mkdir()
        for path in files:
            target = runtime_root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data[path])
        args = _default_entry_args(selected, entry_args, root, runtime_root)
        return subprocess.call([sys.executable, "-B", str(runtime / selected), *args], cwd=root)


if __name__ == "__main__":
    raise SystemExit(main())
