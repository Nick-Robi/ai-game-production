#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

SCHEMA_VERSION = "1.0.0"
VORK_LICENSE_ID = "LicenseRef-vork-Preview"
VORK_UPSTREAM_REPO = "https://github.com/voyager-so/vork"
VORK_PROFILES = ("std/previs", "std/draft", "std/final", "std/path")
VORK_PRESETS = (
    "still-lookdev",
    "turntable",
    "vfx-compute",
    "trailer-shot",
    "2d-motion",
    "asset-inspect",
)
VORK_USE_CASES_PERMITTED = frozenset({
    "local_render",
    "commercial_game_media",
    "ai_agent_operation",
    "internal_modification",
    "client_delivery",
    "unmodified_share",
})
VORK_USE_CASES_PROHIBITED = frozenset({
    "hosted_render_service",
    "managed_render_service",
    "sell_vork",
    "redistribute_modified_vork",
    "sublicense_vork",
    "remove_license_notice",
})
KNOWN_EXPORT_LOSS_CODES = (
    "animation_resampling",
    "clearcoat_ior",
    "environment_lighting",
    "light_representation",
    "material_approximation",
    "unsupported_shader",
)
VERSION_LINE_RE = re.compile(r"vork\s+([0-9]+\.[0-9]+\.[0-9A-Za-z.-]+)")


def _default_install_candidates() -> list[Path]:
    candidates: list[Path] = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            candidates.append(Path(local_app) / "Programs" / "vork" / "vork.exe")
        candidates.append(Path.home() / "AppData" / "Local" / "Programs" / "vork" / "vork.exe")
    else:
        candidates.append(Path.home() / ".local" / "bin" / "vork")
        candidates.append(Path.home() / ".local" / "lib" / "vork" / "vork")
    return candidates


def resolve_vork_executable(explicit_bin: str | None = None) -> dict[str, Any]:
    checked: list[str] = []
    resolved: Path | None = None
    source = "missing"

    if explicit_bin:
        cand = Path(explicit_bin).expanduser()
        checked.append(str(cand))
        if cand.is_file():
            resolved = cand.resolve()
            source = "explicit"

    if resolved is None:
        env_bin = os.environ.get("VORK_BIN", "").strip()
        if env_bin:
            cand = Path(env_bin).expanduser()
            checked.append(str(cand))
            if cand.is_file():
                resolved = cand.resolve()
                source = "env:VORK_BIN"

    if resolved is None:
        which_bin = shutil.which("vork")
        if which_bin:
            checked.append(which_bin)
            resolved = Path(which_bin).resolve()
            source = "PATH"

    if resolved is None:
        for cand in _default_install_candidates():
            checked.append(str(cand))
            if cand.is_file():
                resolved = cand.resolve()
                source = "default_install"
                break

    install_dir: Path | None = None
    if resolved is not None:
        if (resolved.parent / "skills" / "vork" / "SKILL.md").is_file() or (resolved.parent / "python").is_dir():
            install_dir = resolved.parent
        elif (Path.home() / ".local" / "lib" / "vork").is_dir():
            install_dir = (Path.home() / ".local" / "lib" / "vork").resolve()
        else:
            install_dir = resolved.parent

    python_sdk = (install_dir / "python") if install_dir and (install_dir / "python").is_dir() else None
    ts_sdk = (install_dir / "sdk") if install_dir and (install_dir / "sdk").is_dir() else None
    skill_dir = (install_dir / "skills" / "vork") if install_dir and (install_dir / "skills" / "vork").is_dir() else None
    chunk_script = (
        skill_dir / "scripts" / "chunk-export.py"
        if skill_dir and (skill_dir / "scripts" / "chunk-export.py").is_file()
        else None
    )

    return {
        "found": resolved is not None,
        "executable": str(resolved) if resolved else None,
        "source": source,
        "install_dir": str(install_dir) if install_dir else None,
        "python_sdk_dir": str(python_sdk) if python_sdk else None,
        "ts_sdk_dir": str(ts_sdk) if ts_sdk else None,
        "bundled_skill_dir": str(skill_dir) if skill_dir else None,
        "chunk_export_script": str(chunk_script) if chunk_script else None,
        "checked_locations": checked,
    }


def check_vork_license(use_cases: list[str], *, include_blender_bridge: bool = False) -> dict[str, Any]:
    normalized = [u.strip().lower().replace("-", "_") for u in use_cases if u.strip()]
    if not normalized:
        normalized = ["local_render", "commercial_game_media", "ai_agent_operation"]

    permitted: list[str] = []
    prohibited: list[str] = []
    unknown: list[str] = []
    warnings: list[str] = []

    for uc in normalized:
        if uc in VORK_USE_CASES_PERMITTED:
            permitted.append(uc)
        elif uc in VORK_USE_CASES_PROHIBITED:
            prohibited.append(uc)
        else:
            unknown.append(uc)

    if include_blender_bridge:
        warnings.append(
            "vork integrations/blender is licensed under GPL-3.0-or-later: keep strictly in authoring tooling outside game/."
        )

    warnings.append(
        "vork Preview License (Nullframe, Inc.) applies only to the installed version; later versions may adopt different or paid terms."
    )
    warnings.append(
        "External 3D models, HDRIs, textures, and fonts imported into Vork scenes retain their own licenses and must be tracked in CREDITS.json and scripts/asset_pipeline.py."
    )

    verdict = "PASS"
    if prohibited or unknown:
        verdict = "FAIL"

    return {
        "schema_version": SCHEMA_VERSION,
        "license_id": VORK_LICENSE_ID,
        "licensor": "Nullframe, Inc.",
        "upstream": VORK_UPSTREAM_REPO,
        "outputs_owned_by_user": True,
        "commercial_media_permitted": True,
        "ai_agent_operation_permitted": True,
        "hosted_service_permitted": False,
        "modified_redistribution_permitted": False,
        "include_blender_bridge_gpl": include_blender_bridge,
        "permitted_use_cases": permitted,
        "prohibited_use_cases": prohibited,
        "unknown_use_cases": unknown,
        "warnings": warnings,
        "verdict": verdict,
    }


def _parse_setup_output(output: str) -> dict[str, Any]:
    parsed: dict[str, Any] = {
        "gpu": None,
        "ray_queries": None,
        "slang": None,
        "denoiser": None,
        "ffmpeg_status": None,
        "cache_dir": None,
        "pipeline_cache": None,
        "video_encoder": None,
    }
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith("GPU:"):
            parsed["gpu"] = line.split(":", 1)[1].strip()
        elif line.startswith("Ray queries:"):
            parsed["ray_queries"] = line.split(":", 1)[1].strip()
        elif line.startswith("Slang:"):
            parsed["slang"] = line.split(":", 1)[1].strip()
        elif line.startswith("Denoiser:"):
            parsed["denoiser"] = line.split(":", 1)[1].strip()
        elif line.startswith("FFmpeg:"):
            parsed["ffmpeg_status"] = line.split(":", 1)[1].strip()
        elif line.startswith("Cache:"):
            parsed["cache_dir"] = line.split(":", 1)[1].strip()
        elif line.startswith("Pipeline cache:"):
            parsed["pipeline_cache"] = line.split(":", 1)[1].strip()
        elif line.startswith("Video:"):
            parsed["video_encoder"] = line.split(":", 1)[1].strip()
    return parsed


def run_doctor(*, explicit_bin: str | None = None, skip_gpu_probe: bool = False) -> dict[str, Any]:
    loc = resolve_vork_executable(explicit_bin)
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    python_sdk_installed = importlib.util.find_spec("vork") is not None

    version_text: str | None = None
    version_number: str | None = None
    setup_probe: dict[str, Any] | None = None
    setup_exit_code: int | None = None
    issues: list[str] = []
    warnings: list[str] = []
    recommendations: list[str] = []

    if not loc["found"] or not loc["executable"]:
        issues.append("vork executable not found via VORK_BIN, PATH, or default install directories.")
        recommendations.append(
            "Install vork on Windows via install.ps1 from https://github.com/voyager-so/vork/releases/latest or set VORK_BIN."
        )
    else:
        exe = str(loc["executable"])
        try:
            ver_proc = subprocess.run(
                [exe, "--version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            combined = (ver_proc.stdout + "\n" + ver_proc.stderr).strip()
            version_text = combined
            m = VERSION_LINE_RE.search(combined)
            if m:
                version_number = m.group(1)
            if ver_proc.returncode != 0:
                issues.append(f"vork --version exited with code {ver_proc.returncode}")
        except (OSError, subprocess.SubprocessError) as exc:
            issues.append(f"Failed executing vork --version: {exc}")

        if not skip_gpu_probe and not issues:
            try:
                setup_proc = subprocess.run(
                    [exe, "setup", "--skip-warmup"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                setup_exit_code = setup_proc.returncode
                setup_text = (setup_proc.stdout + "\n" + setup_proc.stderr).strip()
                setup_probe = _parse_setup_output(setup_text)
                if setup_proc.returncode != 0:
                    issues.append(f"vork setup --skip-warmup exited with code {setup_proc.returncode}")
            except (OSError, subprocess.SubprocessError) as exc:
                issues.append(f"Failed executing vork setup --skip-warmup: {exc}")

    if not python_sdk_installed:
        warnings.append("Python vork SDK is not importable in the active interpreter (vork.Session unavailable).")
        if loc["python_sdk_dir"]:
            recommendations.append(f"Install bundled Python SDK: python -m pip install \"{loc['python_sdk_dir']}\"")
        else:
            recommendations.append("Install Python SDK in a venv: python -m pip install vork")

    if not ffmpeg_bin or not ffprobe_bin:
        warnings.append("ffmpeg/ffprobe not found on PATH: MP4/MOV video muxing and parallel chunk stitching require FFmpeg; PNG/EXR/WAV/GLB work without it.")
        recommendations.append("Install FFmpeg (Windows: winget install Gyan.FFmpeg; Ubuntu: sudo apt install ffmpeg).")

    if loc["source"] == "default_install":
        warnings.append("vork was found in the default install directory but not in the current shell PATH; set VORK_BIN or open a new shell.")

    verdict = "FAIL" if issues else ("WARN" if warnings else "PASS")
    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": verdict,
        "executable_info": loc,
        "version": version_number,
        "version_raw": version_text,
        "python_sdk_importable": python_sdk_installed,
        "ffmpeg": ffmpeg_bin,
        "ffprobe": ffprobe_bin,
        "gpu_probe_skipped": skip_gpu_probe,
        "setup_exit_code": setup_exit_code,
        "hardware_probe": setup_probe,
        "issues": issues,
        "warnings": warnings,
        "recommendations": recommendations,
        "license": check_vork_license(["local_render", "commercial_game_media", "ai_agent_operation"]),
    }


def _openpbr_material(
    base_color: list[float],
    *,
    roughness: float = 0.35,
    metalness: float = 0.0,
    coat_weight: float = 0.0,
    emission_luminance: float = 0.0,
    emission_color: list[float] | None = None,
) -> dict[str, Any]:
    inputs: dict[str, Any] = {
        "base_color": base_color,
        "specular_roughness": roughness,
        "base_metalness": metalness,
    }
    if coat_weight > 0.0:
        inputs["coat_weight"] = coat_weight
        inputs["coat_ior"] = 1.5
    if emission_luminance > 0.0:
        inputs["emission_luminance"] = emission_luminance
        inputs["emission_color"] = emission_color or base_color
    return {"program": "std/openpbr", "inputs": inputs}


def build_preset_scene(
    preset: str,
    *,
    asset_file: str | None = None,
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
    duration: float = 4.0,
    seed: int = 42,
    title: str = "Studio Shot",
) -> dict[str, Any]:
    if preset not in VORK_PRESETS:
        raise ValueError(f"Unsupported preset '{preset}'. Choose one of: {', '.join(VORK_PRESETS)}")

    base_render: dict[str, Any] = {
        "resolution": [width, height],
        "fps": fps,
    }

    if preset == "2d-motion":
        bar_x = int(width * 0.1)
        bar_y = int(height * 0.44)
        bar_w = int(width * 0.22)
        bar_h = 10
        cx = int(width * 0.74)
        cy = int(height * 0.5)
        r = int(min(width, height) * 0.18)
        return {
            "version": 2,
            "composition": {
                "space": "2d",
                "color_space": "sRGB",
            },
            "nodes": [
                {
                    "name": "backdrop",
                    "type": "path",
                    "d": f"M 0 0 H {width} V {height} H 0 Z",
                    "fill": "#0f121a",
                },
                {
                    "name": "accent_bar",
                    "type": "path",
                    "d": f"M {bar_x} {bar_y} H {bar_x + bar_w} V {bar_y + bar_h} H {bar_x} Z",
                    "fill": "#f25c38",
                },
                {
                    "name": "accent_ring",
                    "type": "path",
                    "d": f"M {cx - r} {cy} A {r} {r} 0 1 0 {cx + r} {cy} A {r} {r} 0 1 0 {cx - r} {cy} Z",
                    "fill": "none",
                    "stroke": "#38c2eb",
                    "stroke-width": 6,
                },
            ],
            "render": {**base_render, "duration": duration},
        }

    studio_materials: dict[str, Any] = {
        "hero_paint": _openpbr_material([0.16, 0.42, 0.78], roughness=0.28, coat_weight=0.35),
        "accent_brass": _openpbr_material([0.86, 0.64, 0.26], roughness=0.22, metalness=1.0),
        "studio_floor": _openpbr_material([0.24, 0.25, 0.28], roughness=0.62),
    }

    studio_lights: list[dict[str, Any]] = [
        {
            "name": "sky_env",
            "type": "light",
            "shape": "environment",
            "material": {"program": "std/sky", "inputs": {"sun_elevation": 0.42, "sun_rotation": 0.85}},
            "energy": 0.45,
        },
        {
            "name": "key_light",
            "type": "light",
            "shape": "rectangle",
            "translation": [-3.6, 4.4, 3.2],
            "target": [0.0, 0.8, 0.0],
            "energy": 420.0,
            "color": [1.0, 0.96, 0.9],
            "size": 2.4,
        },
        {
            "name": "rim_light",
            "type": "light",
            "shape": "rectangle",
            "translation": [3.4, 3.0, -3.2],
            "target": [0.0, 0.8, 0.0],
            "energy": 260.0,
            "color": [0.76, 0.88, 1.0],
            "size": 1.8,
        },
    ]

    floor_node = {
        "name": "floor",
        "type": "mesh",
        "geometry": {"std": "grid", "size": [16.0, 16.0]},
        "materials": ["studio_floor"],
        "translation": [0.0, 0.0, 0.0],
    }

    if preset == "asset-inspect":
        model_rel = asset_file or "asset.glb"
        return {
            "version": 2,
            "materials": {"studio_floor": studio_materials["studio_floor"]},
            "nodes": [
                {
                    "name": "hero_asset",
                    "type": "asset",
                    "file": model_rel,
                    "translation": [0.0, 0.0, 0.0],
                },
                floor_node,
                *studio_lights,
                {
                    "name": "main_camera",
                    "type": "camera",
                    "translation": [2.8, 1.8, 3.8],
                    "target": [0.0, 0.85, 0.0],
                    "material": {"program": "std/camera", "inputs": {"lens": 50.0}},
                },
            ],
            "render": base_render,
        }

    if preset == "turntable":
        mid_t = round(duration * 0.5, 4)
        return {
            "version": 2,
            "materials": studio_materials,
            "nodes": [
                {
                    "name": "hero_rig",
                    "type": "node",
                    "translation": [0.0, 0.0, 0.0],
                    "children": [
                        {
                            "name": "hero_core",
                            "type": "mesh",
                            "geometry": {"std": "rounded_box", "size": [1.1, 1.4, 1.1], "radius": 0.14},
                            "materials": ["hero_paint"],
                            "translation": [0.0, 0.7, 0.0],
                        },
                        {
                            "name": "hero_crown",
                            "type": "mesh",
                            "geometry": {"std": "torus", "radius": 0.42, "tube": 0.09},
                            "materials": ["accent_brass"],
                            "translation": [0.0, 1.56, 0.0],
                        },
                    ],
                },
                floor_node,
                *studio_lights,
                {
                    "name": "main_camera",
                    "type": "camera",
                    "translation": [0.0, 2.0, 4.4],
                    "target": [0.0, 0.85, 0.0],
                    "material": {"program": "std/camera", "inputs": {"lens": 50.0}},
                },
            ],
            "animation": [
                {
                    "tracks": [
                        {
                            "path": ["nodes", "hero_rig", "rotation"],
                            "interpolation": "LINEAR",
                            "keys": [
                                [0.0, [0.0, 0.0, 0.0, 1.0]],
                                [mid_t, [0.0, 1.0, 0.0, 0.0]],
                                [duration, [0.0, 0.0, 0.0, -1.0]],
                            ],
                        }
                    ]
                }
            ],
            "render": {**base_render, "duration": duration},
        }

    if preset == "vfx-compute":
        particle_count = 64
        init_positions: list[list[float]] = []
        init_widths: list[float] = []
        for idx in range(particle_count):
            angle = (2.0 * math.pi * idx) / particle_count
            radius = 0.55 + 0.02 * idx
            init_positions.append([round(math.cos(angle) * radius, 4), 0.35 + 0.015 * idx, round(math.sin(angle) * radius, 4)])
            init_widths.append(0.045)
        slang_surface = (
            "import vork;\n"
            "struct Inputs { float3 glow = float3(0.25, 0.75, 1.0); float intensity = 3.5; };\n"
            "Closure surface(ShadingContext ctx, Inputs i) {\n"
            "  Closure c = {};\n"
            "  c.base_color = i.glow;\n"
            "  c.specular_roughness = 0.2;\n"
            "  c.emission_color = i.glow;\n"
            "  c.emission_luminance = i.intensity * (0.65 + 0.35 * sin(ctx.time * 4.0 + ctx.POSITION.y * 3.0));\n"
            "  return c;\n"
            "}\n"
        )
        return {
            "version": 2,
            "programs": {
                "energy_pulse": {
                    "source": slang_surface,
                }
            },
            "materials": {
                "studio_floor": studio_materials["studio_floor"],
                "vfx_emissive": {
                    "program": "energy_pulse",
                    "inputs": {"glow": [0.22, 0.78, 1.0], "intensity": 4.2},
                },
            },
            "buffers": {
                "spark_positions": {
                    "type": "vec3",
                    "data": init_positions,
                },
                "spark_widths": {
                    "type": "f32",
                    "data": init_widths,
                },
            },
            "nodes": [
                {
                    "name": "vfx_core",
                    "type": "mesh",
                    "geometry": {"std": "sphere", "radius": 0.45, "segments": 48, "rings": 24},
                    "materials": ["vfx_emissive"],
                    "translation": [0.0, 0.95, 0.0],
                },
                {
                    "name": "vfx_sparks",
                    "type": "mesh",
                    "geometry": {
                        "topology": "points",
                        "attributes": {"POSITION": "spark_positions"},
                        "widths": "spark_widths",
                    },
                    "materials": ["vfx_emissive"],
                    "translation": [0.0, 0.25, 0.0],
                },
                floor_node,
                *studio_lights,
                {
                    "name": "main_camera",
                    "type": "camera",
                    "translation": [3.2, 2.2, 4.2],
                    "target": [0.0, 0.85, 0.0],
                    "material": {"program": "std/camera", "inputs": {"lens": 38.0}},
                },
            ],
            "render": {**base_render, "duration": duration},
        }

    if preset == "trailer-shot":
        return {
            "version": 2,
            "materials": {
                **studio_materials,
                "beacon": _openpbr_material([0.95, 0.38, 0.16], roughness=0.18, emission_luminance=6.0),
            },
            "nodes": [
                {
                    "name": "hero_monolith",
                    "type": "mesh",
                    "geometry": {"std": "rounded_box", "size": [1.0, 2.2, 0.8], "radius": 0.08},
                    "materials": ["hero_paint"],
                    "translation": [0.0, 1.1, 0.0],
                },
                {
                    "name": "hero_beacon",
                    "type": "mesh",
                    "geometry": {"std": "sphere", "radius": 0.24, "segments": 48, "rings": 24},
                    "materials": ["beacon"],
                    "translation": [0.0, 2.55, 0.0],
                },
                floor_node,
                *studio_lights,
                {
                    "name": "main_camera",
                    "type": "camera",
                    "translation": [-4.2, 1.7, 5.2],
                    "target": [0.0, 1.25, 0.0],
                    "material": {"program": "std/camera", "inputs": {"lens": 35.0}},
                },
            ],
            "animation": [
                {
                    "tracks": [
                        {
                            "path": ["nodes", "main_camera", "translation"],
                            "interpolation": "LINEAR",
                            "keys": [
                                [0.0, [-4.2, 1.7, 5.2]],
                                [duration, [3.8, 2.1, 4.4]],
                            ],
                        }
                    ]
                }
            ],
            "render": {
                **base_render,
                "duration": duration,
                "motion_blur": {"shutter": 0.5},
            },
        }

    return {
        "version": 2,
        "materials": studio_materials,
        "nodes": [
            {
                "name": "hero_primary",
                "type": "mesh",
                "geometry": {"std": "sphere", "radius": 0.72, "segments": 64, "rings": 32},
                "materials": ["hero_paint"],
                "translation": [-0.65, 0.72, 0.0],
            },
            {
                "name": "hero_secondary",
                "type": "mesh",
                "geometry": {"std": "rounded_box", "size": [0.95, 1.25, 0.95], "radius": 0.12},
                "materials": ["accent_brass"],
                "translation": [0.75, 0.625, -0.2],
            },
            floor_node,
            *studio_lights,
            {
                "name": "main_camera",
                "type": "camera",
                "translation": [0.1, 2.0, 5.4],
                "target": [0.0, 0.72, 0.0],
                "material": {"program": "std/camera", "inputs": {"lens": 50.0}},
            },
        ],
        "render": base_render,
    }


def build_session_script(preset: str, *, scene_filename: str = "scene.json") -> str:
    return "\n".join([
        "#!/usr/bin/env python3",
        "from __future__ import annotations",
        "",
        "import json",
        "from pathlib import Path",
        "import sys",
        "",
        "from vork import Session, write_scene",
        "",
        "",
        "def run_lookdev(scene_path: Path, out_dir: Path) -> dict:",
        "    scene = json.loads(scene_path.read_text(encoding='utf-8'))",
        "    out_dir.mkdir(parents=True, exist_ok=True)",
        "    write_scene(scene, str(scene_path), base_dir=str(scene_path.parent))",
        "    report = {'preset': " + repr(preset) + ", 'passes': []}",
        "    with Session() as session:",
        "        opened = session.open(scene, base=str(scene_path.parent))",
        "        report['opened'] = opened",
        "        for profile, filename in (('std/previs', '01_previs.png'), ('std/draft', '02_draft.png'), ('std/final', '03_final.png')):",
        "            result = session.render(str(out_dir / filename), profile=profile)",
        "            report['passes'].append({'profile': profile, 'output': filename, 'warnings': result['warnings'], 'exposure': result['exposure']})",
        "    return report",
        "",
        "",
        "if __name__ == '__main__':",
        f"    base = Path(__file__).resolve().parent",
        f"    summary = run_lookdev(base / {scene_filename!r}, base / 'renders')",
        "    print(json.dumps(summary, indent=2))",
        "    sys.exit(0)",
        "",
    ])


def scaffold_project(
    target_dir: Path,
    *,
    preset: str = "still-lookdev",
    asset_file: str | None = None,
    language: str = "python",
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
    duration: float = 4.0,
    seed: int = 42,
    title: str = "Studio Shot",
    force: bool = False,
) -> dict[str, Any]:
    target_dir.mkdir(parents=True, exist_ok=True)
    scene_path = target_dir / "scene.json"
    credits_path = target_dir / "CREDITS.json"
    plan_path = target_dir / "vork_shot_plan.json"

    planned_files = [scene_path, credits_path, plan_path]
    script_path: Path | None = None
    if language == "python":
        script_path = target_dir / "scene.py"
        planned_files.append(script_path)
    elif language == "typescript":
        script_path = target_dir / "scene.ts"
        planned_files.append(script_path)

    if not force:
        existing = [str(p) for p in planned_files if p.exists()]
        if existing:
            raise FileExistsError(f"Refusing to overwrite existing files without --force: {', '.join(existing)}")

    scene_doc = build_preset_scene(
        preset,
        asset_file=asset_file,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        seed=seed,
        title=title,
    )
    scene_path.write_text(json.dumps(scene_doc, indent=2) + "\n", encoding="utf-8")

    credits_doc = {
        "schema_version": SCHEMA_VERSION,
        "engine": "vork",
        "engine_license": VORK_LICENSE_ID,
        "shot_title": title,
        "assets": (
            [
                {
                    "file": asset_file,
                    "source_url": "RECORD_SOURCE_URL_BEFORE_DELIVERY",
                    "author": "RECORD_AUTHOR",
                    "license": "VERIFY_SPDX_LICENSE",
                    "modifications": "none",
                }
            ]
            if asset_file
            else []
        ),
    }
    credits_path.write_text(json.dumps(credits_doc, indent=2) + "\n", encoding="utf-8")

    plan_doc = {
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "preset": preset,
        "shot_sentence": f"{title}: define subject, mood, and primary focal point before editing materials.",
        "profile_ladder": ["std/previs", "std/draft", "std/final"],
        "optional_path_profile": "std/path",
        "resolution": [width, height],
        "fps": fps,
        "duration_s": duration,
        "seed": seed,
        "acceptance_gates": {
            "max_clipped": 0.05,
            "max_near_black": 0.60,
            "invalid_pixel_count": 0,
            "warnings_allowed": 0,
            "min_subject_inside_frame": 0.95,
        },
        "commands": {
            "check": f"python scripts/vork_pipeline.py check {scene_path.as_posix()} --profile std/previs",
            "ask_bounds": f"python scripts/vork_pipeline.py ask-bounds {scene_path.as_posix()}",
            "previs": f"python scripts/vork_pipeline.py iterate {scene_path.as_posix()} --out {(target_dir / 'renders' / '01_previs.png').as_posix()} --profile std/previs",
            "draft": f"python scripts/vork_pipeline.py iterate {scene_path.as_posix()} --out {(target_dir / 'renders' / '02_draft.png').as_posix()} --profile std/draft",
            "final": f"python scripts/vork_pipeline.py iterate {scene_path.as_posix()} --out {(target_dir / 'renders' / '03_final.png').as_posix()} --profile std/final",
        },
    }
    plan_path.write_text(json.dumps(plan_doc, indent=2) + "\n", encoding="utf-8")

    if script_path is not None:
        if language == "python":
            script_path.write_text(build_session_script(preset), encoding="utf-8")
        else:
            ts_body = "\n".join([
                "import { readFileSync } from 'node:fs';",
                "import { Session } from '@voyager-so/vork';",
                "",
                "const scene = JSON.parse(readFileSync(new URL('./scene.json', import.meta.url), 'utf8'));",
                "const session = new Session();",
                "try {",
                "  await session.open(scene, { base: '.' });",
                "  const previs = await session.render('renders/01_previs.png', { profile: 'std/previs' });",
                "  const draft = await session.render('renders/02_draft.png', { profile: 'std/draft' });",
                "  const finalImg = await session.render('renders/03_final.png', { profile: 'std/final' });",
                "  console.log(JSON.stringify({ previs, draft, final: finalImg }, null, 2));",
                "} finally {",
                "  await session.close();",
                "}",
                "",
            ])
            script_path.write_text(ts_body, encoding="utf-8")

    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "PASS",
        "preset": preset,
        "language": language,
        "directory": str(target_dir),
        "files_written": [str(p) for p in planned_files],
    }


def _collect_scene_nodes_and_files(
    nodes: list[Any],
    *,
    named_nodes: list[str],
    subject_nodes: list[str],
    file_refs: list[str],
) -> None:
    for item in nodes:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        ntype = str(item.get("type") or "")
        if isinstance(name, str) and name.strip():
            named_nodes.append(name)
            if ntype in ("mesh", "asset", "node", "text", "path") and name != "floor":
                subject_nodes.append(name)
        if isinstance(item.get("file"), str) and item["file"].strip():
            file_refs.append(item["file"].strip())
        audio = item.get("audio")
        if isinstance(audio, dict) and isinstance(audio.get("file"), str) and audio["file"].strip():
            file_refs.append(audio["file"].strip())
        children = item.get("children")
        if isinstance(children, list):
            _collect_scene_nodes_and_files(
                children,
                named_nodes=named_nodes,
                subject_nodes=subject_nodes,
                file_refs=file_refs,
            )


def inspect_scene_static(scene_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    named_nodes: list[str] = []
    subject_nodes: list[str] = []
    file_refs: list[str] = []

    if not scene_path.is_file():
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": [f"Scene file not found: {scene_path}"],
            "warnings": [],
            "named_nodes": [],
            "subject_nodes": [],
            "missing_files": [],
        }

    try:
        doc = json.loads(scene_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": [f"Invalid JSON in {scene_path}: {exc}"],
            "warnings": [],
            "named_nodes": [],
            "subject_nodes": [],
            "missing_files": [],
        }

    if not isinstance(doc, dict):
        errors.append("Scene root must be a JSON object.")
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": errors,
            "warnings": warnings,
            "named_nodes": named_nodes,
            "subject_nodes": subject_nodes,
            "missing_files": [],
        }

    if doc.get("version") != 2:
        errors.append(f"Expected scene version 2, got {doc.get('version')!r}.")

    nodes = doc.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        errors.append("Scene must contain a non-empty 'nodes' array.")
    else:
        _collect_scene_nodes_and_files(
            nodes,
            named_nodes=named_nodes,
            subject_nodes=subject_nodes,
            file_refs=file_refs,
        )

    for table_key in ("images", "buffers"):
        table = doc.get(table_key)
        if isinstance(table, dict):
            for entry in table.values():
                if isinstance(entry, dict) and isinstance(entry.get("file"), str) and entry["file"].strip():
                    file_refs.append(entry["file"].strip())

    missing_files: list[str] = []
    base_dir = scene_path.parent
    for ref in file_refs:
        ref_path = (base_dir / ref)
        if not ref_path.is_file():
            missing_files.append(ref)
            errors.append(f"Missing referenced scene file: {ref}")

    if file_refs and not (base_dir / "CREDITS.json").is_file() and not (base_dir / "CREDITS").is_file():
        warnings.append("Scene references external file(s) without a companion CREDITS.json or CREDITS file.")

    render_cfg = doc.get("render")
    if isinstance(render_cfg, dict) and render_cfg.get("root"):
        warnings.append("render.root is set: remember std/path refuses subtree renders; use std/final without DOF/path-only effects.")

    return {
        "verdict": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "scene": str(scene_path),
        "version": doc.get("version"),
        "is_2d_canvas": isinstance(doc.get("composition"), dict) and doc["composition"].get("space") == "2d",
        "named_nodes": named_nodes,
        "subject_nodes": subject_nodes,
        "referenced_files": file_refs,
        "missing_files": missing_files,
        "errors": errors,
        "warnings": warnings,
    }


def check_scene(
    scene_path: Path,
    *,
    profile: str = "std/final",
    check_shaders: bool = False,
    explicit_bin: str | None = None,
) -> dict[str, Any]:
    static = inspect_scene_static(scene_path)
    loc = resolve_vork_executable(explicit_bin)

    cli_ran = False
    cli_exit_code: int | None = None
    cli_stdout = ""
    cli_stderr = ""
    errors = list(static["errors"])

    if not loc["found"] or not loc["executable"]:
        errors.append("vork executable not found; cannot run native vork check.")
    elif not scene_path.is_file():
        pass
    else:
        cmd = [str(loc["executable"]), "check", str(scene_path), "--profile", profile]
        if check_shaders:
            cmd.append("--shaders")
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300 if check_shaders else 60,
                check=False,
            )
            cli_ran = True
            cli_exit_code = proc.returncode
            cli_stdout = proc.stdout.strip()
            cli_stderr = proc.stderr.strip()
            if proc.returncode != 0:
                errors.append(f"vork check failed (exit {proc.returncode}): {cli_stderr or cli_stdout}")
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"Failed executing vork check: {exc}")

    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "FAIL" if errors else "PASS",
        "scene": str(scene_path),
        "profile": profile,
        "check_shaders": check_shaders,
        "static_inspection": static,
        "cli_ran": cli_ran,
        "cli_exit_code": cli_exit_code,
        "cli_stdout": cli_stdout,
        "cli_stderr": cli_stderr,
        "errors": errors,
        "warnings": static["warnings"],
    }


def ask_scene_bounds(
    scene_path: Path,
    *,
    nodes: list[str] | None = None,
    at_times: list[float] | None = None,
    camera: str | None = None,
    min_inside: float = 0.95,
    explicit_bin: str | None = None,
) -> dict[str, Any]:
    static = inspect_scene_static(scene_path)
    if static["errors"]:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": static["errors"],
            "results": [],
        }

    target_nodes = list(nodes) if nodes else list(static["subject_nodes"])
    if not target_nodes:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": ["No named subject nodes found to query; pass --node <name>."],
            "results": [],
        }

    loc = resolve_vork_executable(explicit_bin)
    if not loc["found"] or not loc["executable"]:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": ["vork executable not found; cannot run vork ask."],
            "results": [],
        }

    questions: list[dict[str, Any]] = []
    meta_index: list[tuple[str, str]] = []
    for node_name in target_nodes:
        for read_kind in ("bounds", "screen"):
            q: dict[str, Any] = {"node": node_name, "read": read_kind}
            if at_times:
                q["at"] = at_times if len(at_times) > 1 else at_times[0]
            if camera and read_kind == "screen":
                q["camera"] = camera
            questions.append(q)
            meta_index.append((node_name, read_kind))

    proc = subprocess.run(
        [str(loc["executable"]), "ask", str(scene_path), "-"],
        input=json.dumps(questions),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": [f"vork ask failed (exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()}"],
            "results": [],
        }

    answers = json.loads(proc.stdout)
    grouped: dict[str, dict[str, Any]] = {n: {"node": n} for n in target_nodes}
    framing_issues: list[str] = []

    for (node_name, read_kind), answer in zip(meta_index, answers):
        grouped[node_name][read_kind] = answer
        if read_kind == "screen":
            samples = answer if isinstance(answer, list) else [answer]
            for idx, sample in enumerate(samples):
                if isinstance(sample, dict) and isinstance(sample.get("inside"), (int, float)):
                    inside_val = float(sample["inside"])
                    if inside_val < min_inside:
                        framing_issues.append(
                            f"Node '{node_name}' sample {idx} inside={inside_val:.3f} < min_inside={min_inside:.3f}"
                        )

    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "FAIL" if framing_issues else "PASS",
        "scene": str(scene_path),
        "min_inside": min_inside,
        "results": list(grouped.values()),
        "framing_issues": framing_issues,
        "errors": framing_issues,
    }


def audit_render_meta(
    meta_path: Path,
    *,
    max_clipped: float = 0.05,
    max_near_black: float = 0.60,
    min_mean: float = 0.08,
    max_mean: float = 0.88,
    min_coverage: float = 0.01,
    max_dropped_light_samples: int = 0,
    max_dropped_path_samples: int = 0,
    allow_warnings: bool = False,
    require_final: bool = False,
    artifact_path: Path | None = None,
) -> dict[str, Any]:
    failures: list[str] = []
    warnings_out: list[str] = []

    if not meta_path.is_file():
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "meta_path": str(meta_path),
            "failures": [f"Sidecar metadata file not found: {meta_path}"],
            "warnings": [],
        }

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "meta_path": str(meta_path),
            "failures": [f"Invalid JSON in {meta_path}: {exc}"],
            "warnings": [],
        }

    version = meta.get("version")
    if not isinstance(version, int) or version < 3:
        failures.append(f"Expected meta.json version >= 3, got {version!r}")

    if artifact_path is not None:
        if not artifact_path.exists():
            failures.append(f"Rendered artifact not found: {artifact_path}")
        else:
            if meta_path.stat().st_mtime + 2.0 < artifact_path.stat().st_mtime:
                failures.append(f"Stale meta.json: {meta_path.name} is older than {artifact_path.name}")

    if require_final and meta.get("provisional") is True:
        failures.append("Output is marked provisional=true; render final pass before delivery.")

    meta_warnings = meta.get("warnings")
    if not isinstance(meta_warnings, list):
        failures.append("meta.json missing 'warnings' list.")
        meta_warnings = []

    for w in meta_warnings:
        w_text = json.dumps(w) if not isinstance(w, str) else w
        if "REQUESTED EFFECT DROPPED" in w_text.upper():
            failures.append(f"Hard-blocked effect drop warning: {w_text}")
        elif not allow_warnings:
            failures.append(f"Render warning present (pass --allow-warnings only after explicit review): {w_text}")
        else:
            warnings_out.append(w_text)

    frames = meta.get("frames")
    if not isinstance(frames, list) or not frames:
        failures.append("meta.json contains no frame entries.")
        frames = []

    total_invalid_pixels = 0
    total_dropped_light = 0
    total_dropped_path = 0
    for fr in frames:
        if not isinstance(fr, dict):
            continue
        f_idx = fr.get("index", "?")
        inv = int(fr.get("invalid_pixel_count") or 0)
        d_light = int(fr.get("dropped_light_samples") or 0)
        d_path = int(fr.get("dropped_path_samples") or 0)
        total_invalid_pixels += inv
        total_dropped_light += d_light
        total_dropped_path += d_path
        if inv > 0:
            failures.append(f"Frame {f_idx} has {inv} invalid (NaN/Inf magenta) pixels.")
        if d_light > max_dropped_light_samples:
            failures.append(f"Frame {f_idx} dropped_light_samples={d_light} > {max_dropped_light_samples}.")
        if d_path > max_dropped_path_samples:
            failures.append(f"Frame {f_idx} dropped_path_samples={d_path} > {max_dropped_path_samples}.")

    exposure = meta.get("exposure")
    exposure_summary: dict[str, Any] | None = None
    if isinstance(exposure, dict):
        clipped = float(exposure.get("clipped", 0.0))
        near_black = float(exposure.get("near_black", 0.0))
        mean_luma = float(exposure.get("mean", 0.0))
        coverage = float(exposure.get("coverage", 1.0))
        exposure_summary = {
            "clipped": clipped,
            "near_black": near_black,
            "mean": mean_luma,
            "coverage": coverage,
        }
        if clipped > max_clipped:
            failures.append(f"Exposure clipped share {clipped:.4f} exceeds max_clipped={max_clipped:.4f}.")
        if near_black > max_near_black:
            failures.append(f"Exposure near_black share {near_black:.4f} exceeds max_near_black={max_near_black:.4f}.")
        if mean_luma < min_mean or mean_luma > max_mean:
            failures.append(f"Exposure mean luma {mean_luma:.4f} outside [{min_mean:.4f}, {max_mean:.4f}].")
        if coverage < min_coverage:
            failures.append(f"Alpha coverage {coverage:.4f} below min_coverage={min_coverage:.4f}.")

    profile_info = meta.get("profile")
    profile_name = profile_info.get("name") if isinstance(profile_info, dict) else profile_info

    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "FAIL" if failures else "PASS",
        "meta_path": str(meta_path),
        "meta_version": version,
        "profile": profile_name,
        "output_display": meta.get("output_display"),
        "output_png_depth": meta.get("output_png_depth"),
        "frame_count": len(frames),
        "invalid_pixel_count": total_invalid_pixels,
        "dropped_light_samples": total_dropped_light,
        "dropped_path_samples": total_dropped_path,
        "warning_count": len(meta_warnings),
        "exposure": exposure_summary,
        "failures": failures,
        "warnings": warnings_out,
    }


def run_iteration(
    scene_path: Path,
    out_path: Path,
    *,
    profile: str = "std/previs",
    at: str | None = None,
    frame_start: int | None = None,
    frame_end: int | None = None,
    resolution: str | None = None,
    samples: int | None = None,
    seed: int | None = None,
    denoise: bool | None = None,
    channels: list[str] | None = None,
    diagnostics: bool = False,
    explicit_bin: str | None = None,
    max_clipped: float = 0.05,
    max_near_black: float = 0.60,
    min_mean: float = 0.08,
    max_mean: float = 0.88,
    allow_warnings: bool = False,
    require_final: bool = False,
) -> dict[str, Any]:
    loc = resolve_vork_executable(explicit_bin)
    if not loc["found"] or not loc["executable"]:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "errors": ["vork executable not found; cannot run vork render."],
        }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(loc["executable"]), "render", str(scene_path), "--out", str(out_path), "--profile", profile]
    if at is not None:
        cmd.extend(["--at", str(at)])
    if frame_start is not None:
        cmd.extend(["--frame-start", str(frame_start)])
    if frame_end is not None:
        cmd.extend(["--frame-end", str(frame_end)])
    if resolution is not None:
        cmd.extend(["--set", f"resolution={resolution}"])
    if samples is not None:
        cmd.extend(["--set", f"samples={samples}"])
    if seed is not None:
        cmd.extend(["--set", f"seed={seed}"])
    if denoise is not None:
        cmd.extend(["--set", f"denoise={'true' if denoise else 'false'}"])
    if channels:
        cmd.extend(["--channels", ",".join(channels)])
    if diagnostics:
        cmd.append("--diagnostics")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "command": cmd,
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "errors": [f"vork render failed with exit code {proc.returncode}"],
        }

    meta_candidate = out_path.with_name(out_path.name + ".meta.json")
    if out_path.is_dir():
        meta_candidate = out_path / "meta.json"

    audit = audit_render_meta(
        meta_candidate,
        max_clipped=max_clipped,
        max_near_black=max_near_black,
        min_mean=min_mean,
        max_mean=max_mean,
        allow_warnings=allow_warnings,
        require_final=require_final,
        artifact_path=out_path,
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": audit["verdict"],
        "command": cmd,
        "exit_code": proc.returncode,
        "output": str(out_path),
        "meta_path": str(meta_candidate),
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "audit": audit,
    }


def plan_parallel_chunks(
    scene_path: Path,
    output_mp4: Path,
    *,
    total_frames: int,
    workers: int = 4,
    fps: int = 24,
    profile: str = "std/final",
    with_audio: bool = False,
    work_dir: Path | None = None,
    explicit_bin: str | None = None,
) -> dict[str, Any]:
    if total_frames < 1:
        raise ValueError("total_frames must be >= 1")
    if workers < 1:
        raise ValueError("workers must be >= 1")

    effective_workers = min(workers, total_frames)
    chunk_root = work_dir or (output_mp4.parent / f".{output_mp4.stem}_chunks")
    loc = resolve_vork_executable(explicit_bin)
    vork_cmd = loc["executable"] or "vork"
    stitch_script = loc["chunk_export_script"] or ".agents/skills/vork/scripts/chunk-export.py"
    ffmpeg_ready = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

    base_size, rem = divmod(total_frames, effective_workers)
    chunks: list[dict[str, Any]] = []
    cursor = 0
    chunk_paths: list[str] = []

    for idx in range(effective_workers):
        length = base_size + (1 if idx < rem else 0)
        start = cursor
        end = cursor + length - 1
        cursor = end + 1
        worker_dir = chunk_root / f"worker_{idx:02d}"
        chunk_mp4 = worker_dir / f"chunk_{idx:02d}.mp4"
        chunk_paths.append(chunk_mp4.as_posix())
        chunks.append({
            "worker": idx,
            "frame_start": start,
            "frame_end": end,
            "frame_count": length,
            "worker_dir": worker_dir.as_posix(),
            "output_mp4": chunk_mp4.as_posix(),
            "command": (
                f"\"{vork_cmd}\" render \"{scene_path.as_posix()}\" --profile {profile} "
                f"--set fps={fps} --no-audio --export-identity "
                f"--frame-start {start} --frame-end {end} --out \"{chunk_mp4.as_posix()}\""
            ),
        })

    audio_wav = (chunk_root / "mix.wav").as_posix() if with_audio else None
    audio_cmd = (
        f"\"{vork_cmd}\" render \"{scene_path.as_posix()}\" --set fps={fps} --export-identity --out \"{audio_wav}\""
        if with_audio and audio_wav
        else None
    )

    stitch_args = [
        "python",
        f"\"{stitch_script}\"",
        "--frames",
        str(total_frames),
        "--out",
        f"\"{output_mp4.as_posix()}\"",
    ]
    if audio_wav:
        stitch_args.extend(["--audio", f"\"{audio_wav}\""])
    stitch_args.extend(f"\"{p}\"" for p in chunk_paths)

    warnings: list[str] = []
    if not ffmpeg_ready:
        warnings.append("ffmpeg and ffprobe are required on PATH before executing MP4 renders or chunk-export.py.")

    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "PASS" if ffmpeg_ready else "WARN",
        "scene": scene_path.as_posix(),
        "output_mp4": output_mp4.as_posix(),
        "profile": profile,
        "fps": fps,
        "total_frames": total_frames,
        "workers": effective_workers,
        "ffmpeg_ready": ffmpeg_ready,
        "chunks": chunks,
        "audio_command": audio_cmd,
        "stitch_command": " ".join(stitch_args),
        "warnings": warnings,
    }


def export_scene_glb(
    scene_path: Path,
    out_glb: Path,
    *,
    root_node: str | None = None,
    at: str | None = None,
    frame_start: int | None = None,
    frame_end: int | None = None,
    allow_loss: list[str] | None = None,
    explicit_bin: str | None = None,
) -> dict[str, Any]:
    loc = resolve_vork_executable(explicit_bin)
    if not loc["found"] or not loc["executable"]:
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "FAIL",
            "errors": ["vork executable not found; cannot run vork export."],
        }

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(loc["executable"]), "export", str(scene_path), "--out", str(out_glb)]
    if root_node:
        cmd.extend(["--root", root_node])
    if at is not None:
        cmd.extend(["--at", str(at)])
    if frame_start is not None:
        cmd.extend(["--frame-start", str(frame_start)])
    if frame_end is not None:
        cmd.extend(["--frame-end", str(frame_end)])
    for code in allow_loss or []:
        cmd.extend(["--allow-loss", code])

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    report_path = out_glb.with_suffix(".export.json")
    export_report: dict[str, Any] | None = None
    if report_path.is_file():
        try:
            export_report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            export_report = None

    verdict = "PASS" if proc.returncode == 0 and out_glb.is_file() else "FAIL"
    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": verdict,
        "command": cmd,
        "exit_code": proc.returncode,
        "output_glb": str(out_glb),
        "bytes": out_glb.stat().st_size if out_glb.is_file() else 0,
        "export_report_path": str(report_path) if report_path.is_file() else None,
        "export_report": export_report,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "next_steps": [
            f"npx @gltf-transform/cli validate \"{out_glb.as_posix()}\"",
            f"python scripts/rig_pipeline.py validate \"{out_glb.as_posix()}\"",
            "python scripts/asset_pipeline.py legal-brief --format markdown",
        ],
    }


def _format_markdown(payload: dict[str, Any], title: str) -> str:
    lines = [f"# {title}", "", f"- **Verdict**: `{payload.get('verdict', 'UNKNOWN')}`"]
    for key in ("version", "license_id", "scene", "profile", "output", "meta_path", "total_frames", "workers"):
        if key in payload and payload[key] is not None:
            lines.append(f"- **{key}**: `{payload[key]}`")
    for list_key in ("issues", "errors", "failures", "warnings", "recommendations"):
        items = payload.get(list_key)
        if isinstance(items, list) and items:
            lines.append("")
            lines.append(f"## {list_key.title()}")
            for item in items:
                lines.append(f"- {item}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vork_pipeline.py",
        description="Deterministic Vork 3D/VFX/motion-graphics workflow CLI for doctor checks, scaffolding, CPU validation, framing queries, exposure audits, parallel MP4 planning, glTF export, and Preview License compliance.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Verify local vork binary, GPU/Slang/OIDN/FFmpeg tools, SDKs, and license status.")
    p_doc.add_argument("--vork-bin", default=None)
    p_doc.add_argument("--skip-gpu-probe", action="store_true")
    p_doc.add_argument("--format", choices=("json", "markdown"), default="json")

    p_scaf = sub.add_parser("scaffold", help="Scaffold a governed Vork shot/asset workspace with scene.json, SDK script, CREDITS.json, and shot plan.")
    p_scaf.add_argument("directory", type=Path)
    p_scaf.add_argument("--preset", choices=VORK_PRESETS, default="still-lookdev")
    p_scaf.add_argument("--asset-file", default=None)
    p_scaf.add_argument("--language", choices=("python", "typescript", "json"), default="python")
    p_scaf.add_argument("--width", type=int, default=1280)
    p_scaf.add_argument("--height", type=int, default=720)
    p_scaf.add_argument("--fps", type=int, default=24)
    p_scaf.add_argument("--duration", type=float, default=4.0)
    p_scaf.add_argument("--seed", type=int, default=42)
    p_scaf.add_argument("--title", default="Studio Shot")
    p_scaf.add_argument("--force", action="store_true")
    p_scaf.add_argument("--format", choices=("json", "markdown"), default="json")

    p_chk = sub.add_parser("check", help="Run static scene hygiene checks plus CPU-only vork check validation.")
    p_chk.add_argument("scene", type=Path)
    p_chk.add_argument("--profile", choices=VORK_PROFILES, default="std/final")
    p_chk.add_argument("--shaders", action="store_true")
    p_chk.add_argument("--vork-bin", default=None)
    p_chk.add_argument("--format", choices=("json", "markdown"), default="json")

    p_ask = sub.add_parser("ask-bounds", help="Query world bounds and projected screen framing via vork ask without GPU rendering.")
    p_ask.add_argument("scene", type=Path)
    p_ask.add_argument("--node", action="append", dest="nodes", default=None)
    p_ask.add_argument("--at", action="append", type=float, dest="at_times", default=None)
    p_ask.add_argument("--camera", default=None)
    p_ask.add_argument("--min-inside", type=float, default=0.95)
    p_ask.add_argument("--vork-bin", default=None)
    p_ask.add_argument("--format", choices=("json", "markdown"), default="json")

    p_it = sub.add_parser("iterate", help="Render one profile-ladder pass via vork render and fail-close audit its v3 .meta.json sidecar.")
    p_it.add_argument("scene", type=Path)
    p_it.add_argument("--out", type=Path, required=True)
    p_it.add_argument("--profile", choices=VORK_PROFILES, default="std/previs")
    p_it.add_argument("--at", default=None)
    p_it.add_argument("--frame-start", type=int, default=None)
    p_it.add_argument("--frame-end", type=int, default=None)
    p_it.add_argument("--resolution", default=None)
    p_it.add_argument("--samples", type=int, default=None)
    p_it.add_argument("--seed", type=int, default=None)
    p_it.add_argument("--denoise", action=argparse.BooleanOptionalAction, default=None)
    p_it.add_argument("--channel", action="append", dest="channels", default=None)
    p_it.add_argument("--diagnostics", action="store_true")
    p_it.add_argument("--max-clipped", type=float, default=0.05)
    p_it.add_argument("--max-near-black", type=float, default=0.60)
    p_it.add_argument("--min-mean", type=float, default=0.08)
    p_it.add_argument("--max-mean", type=float, default=0.88)
    p_it.add_argument("--allow-warnings", action="store_true")
    p_it.add_argument("--require-final", action="store_true")
    p_it.add_argument("--vork-bin", default=None)
    p_it.add_argument("--format", choices=("json", "markdown"), default="json")

    p_aud = sub.add_parser("audit-meta", help="Fail-closed oracle auditing a Vork v3 .meta.json sidecar for warnings, NaN/Inf pixels, dropped samples, and exposure.")
    p_aud.add_argument("meta", type=Path)
    p_aud.add_argument("--artifact", type=Path, default=None)
    p_aud.add_argument("--max-clipped", type=float, default=0.05)
    p_aud.add_argument("--max-near-black", type=float, default=0.60)
    p_aud.add_argument("--min-mean", type=float, default=0.08)
    p_aud.add_argument("--max-mean", type=float, default=0.88)
    p_aud.add_argument("--min-coverage", type=float, default=0.01)
    p_aud.add_argument("--max-dropped-light-samples", type=int, default=0)
    p_aud.add_argument("--max-dropped-path-samples", type=int, default=0)
    p_aud.add_argument("--allow-warnings", action="store_true")
    p_aud.add_argument("--require-final", action="store_true")
    p_aud.add_argument("--format", choices=("json", "markdown"), default="json")

    p_plan = sub.add_parser("plan-chunks", help="Generate a deterministic parallel-MP4 render + chunk-export.py stitch plan.")
    p_plan.add_argument("scene", type=Path)
    p_plan.add_argument("--out", type=Path, required=True)
    p_plan.add_argument("--frames", type=int, required=True)
    p_plan.add_argument("--workers", type=int, default=4)
    p_plan.add_argument("--fps", type=int, default=24)
    p_plan.add_argument("--profile", choices=VORK_PROFILES, default="std/final")
    p_plan.add_argument("--with-audio", action="store_true")
    p_plan.add_argument("--work-dir", type=Path, default=None)
    p_plan.add_argument("--vork-bin", default=None)
    p_plan.add_argument("--format", choices=("json", "markdown"), default="json")

    p_exp = sub.add_parser("export-glb", help="Export evaluated glTF 2.0 .glb asset/subtree via vork export and inspect its export report.")
    p_exp.add_argument("scene", type=Path)
    p_exp.add_argument("--out", type=Path, required=True)
    p_exp.add_argument("--root", dest="root_node", default=None)
    p_exp.add_argument("--at", default=None)
    p_exp.add_argument("--frame-start", type=int, default=None)
    p_exp.add_argument("--frame-end", type=int, default=None)
    p_exp.add_argument("--allow-loss", action="append", default=None)
    p_exp.add_argument("--vork-bin", default=None)
    p_exp.add_argument("--format", choices=("json", "markdown"), default="json")

    p_lic = sub.add_parser("license-check", help="Evaluate intended Vork usage against LicenseRef-vork-Preview and GPL Blender bridge boundaries.")
    p_lic.add_argument("--use-case", action="append", dest="use_cases", default=None)
    p_lic.add_argument("--include-blender-bridge", action="store_true")
    p_lic.add_argument("--format", choices=("json", "markdown"), default="json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        result = run_doctor(explicit_bin=args.vork_bin, skip_gpu_probe=args.skip_gpu_probe)
        title = "Vork Doctor Report"
    elif args.command == "scaffold":
        try:
            result = scaffold_project(
                args.directory,
                preset=args.preset,
                asset_file=args.asset_file,
                language=args.language,
                width=args.width,
                height=args.height,
                fps=args.fps,
                duration=args.duration,
                seed=args.seed,
                title=args.title,
                force=args.force,
            )
        except (ValueError, FileExistsError, OSError) as exc:
            result = {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "errors": [str(exc)]}
        title = "Vork Scaffold Report"
    elif args.command == "check":
        result = check_scene(
            args.scene,
            profile=args.profile,
            check_shaders=args.shaders,
            explicit_bin=args.vork_bin,
        )
        title = "Vork Scene Check"
    elif args.command == "ask-bounds":
        result = ask_scene_bounds(
            args.scene,
            nodes=args.nodes,
            at_times=args.at_times,
            camera=args.camera,
            min_inside=args.min_inside,
            explicit_bin=args.vork_bin,
        )
        title = "Vork Framing & Bounds Query"
    elif args.command == "iterate":
        result = run_iteration(
            args.scene,
            args.out,
            profile=args.profile,
            at=args.at,
            frame_start=args.frame_start,
            frame_end=args.frame_end,
            resolution=args.resolution,
            samples=args.samples,
            seed=args.seed,
            denoise=args.denoise,
            channels=args.channels,
            diagnostics=args.diagnostics,
            explicit_bin=args.vork_bin,
            max_clipped=args.max_clipped,
            max_near_black=args.max_near_black,
            min_mean=args.min_mean,
            max_mean=args.max_mean,
            allow_warnings=args.allow_warnings,
            require_final=args.require_final,
        )
        title = "Vork Render Iteration"
    elif args.command == "audit-meta":
        result = audit_render_meta(
            args.meta,
            max_clipped=args.max_clipped,
            max_near_black=args.max_near_black,
            min_mean=args.min_mean,
            max_mean=args.max_mean,
            min_coverage=args.min_coverage,
            max_dropped_light_samples=args.max_dropped_light_samples,
            max_dropped_path_samples=args.max_dropped_path_samples,
            allow_warnings=args.allow_warnings,
            require_final=args.require_final,
            artifact_path=args.artifact,
        )
        title = "Vork Metadata Audit"
    elif args.command == "plan-chunks":
        try:
            result = plan_parallel_chunks(
                args.scene,
                args.out,
                total_frames=args.frames,
                workers=args.workers,
                fps=args.fps,
                profile=args.profile,
                with_audio=args.with_audio,
                work_dir=args.work_dir,
                explicit_bin=args.vork_bin,
            )
        except ValueError as exc:
            result = {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "errors": [str(exc)]}
        title = "Vork Parallel MP4 Chunk Plan"
    elif args.command == "export-glb":
        result = export_scene_glb(
            args.scene,
            args.out,
            root_node=args.root_node,
            at=args.at,
            frame_start=args.frame_start,
            frame_end=args.frame_end,
            allow_loss=args.allow_loss,
            explicit_bin=args.vork_bin,
        )
        title = "Vork glTF Export Report"
    elif args.command == "license-check":
        result = check_vork_license(
            args.use_cases or [],
            include_blender_bridge=args.include_blender_bridge,
        )
        title = "Vork License Compliance Check"
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    if args.format == "markdown":
        print(_format_markdown(result, title))
    else:
        print(json.dumps(result, indent=2))
    return 1 if result.get("verdict") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
