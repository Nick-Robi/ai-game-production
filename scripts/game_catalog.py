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
VOCAB_FILES = (
    "studio/game_knowledge.tsv",
    "studio/vocabulary/core_gamedev_ext.tsv",
    "studio/vocabulary/production_engineering.tsv",
    "studio/vocabulary/symptom_patterns.json",
    "studio/vocabulary/vocab_index.json",
)


def snapshot(source: Path, revision: str, paths: list[str]) -> dict[str, bytes]:
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Invalid studio pin")
    result = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=zip", revision, "--", *paths],
        cwd=source, capture_output=True, timeout=60,
    )
    if result.returncode:
        raise ValueError(f"Cannot resolve studio pin {revision} in {source}: {result.stderr.decode(errors='replace')}")
    with ZipFile(io.BytesIO(result.stdout)) as archive:
        return {p.filename: archive.read(p) for p in archive.infolist() if not p.is_dir()}


def main(entry: str = "studio_orchestrator.py") -> int:
    root = Path(__file__).resolve().parents[1]
    pin = json.loads((root / "studio/inheritance.json").read_text(encoding="utf-8"))["studio"]
    source = os.environ.get("STUDIO_SOURCE") or subprocess.run(
        ["git", "config", "--local", "--get", "studio.source"], cwd=root, capture_output=True, text=True,
    ).stdout.strip()
    if not source:
        raise SystemExit(f"Set STUDIO_SOURCE to a local clone of {pin['url']} containing {pin['sha']}")
    orchestrator = entry == "studio_orchestrator.py"
    modules = MODULES
    if entry == "character_art.py":
        modules += ("character_art", "visual_pipeline", "reference_image_audit", "calibration_diff_oracle")
    elif entry == "mobile_release_pipeline.py":
        modules = ("__init__", "mobile_audit_helpers", "mobile_release_pipeline", "engine_smoke_runner")
    files = [f"scripts/{name}.py" for name in modules]
    if orchestrator:
        files.extend(VOCAB_FILES)
    try:
        data = snapshot(Path(source), pin["sha"], files)
    except (ValueError, OSError) as error:
        raise SystemExit(f"Studio pin unavailable: {error}") from error
    args = sys.argv[1:]
    if not args or args == ["--help"]:
        args = ["--help"]
    elif orchestrator:
        args.extend(["--project-root", str(root)])
    with TemporaryDirectory() as directory:
        runtime = Path(directory) / "scripts"
        runtime.mkdir()
        for path in files:
            target = Path(directory) / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data[path])
        return subprocess.call([sys.executable, "-B", str(runtime / entry), *args], cwd=root)


if __name__ == "__main__":
    raise SystemExit(main())
