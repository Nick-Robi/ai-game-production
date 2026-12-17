from __future__ import annotations

from typing import Any

COLAB_BLACKWELL_COMPUTE_ROLES: frozenset[str] = frozenset({
    "art_director",
    "ai_pipeline_artist",
    "character_artist",
    "environment_artist",
    "technical_artist",
    "technical_animator",
    "gameplay_animator",
    "vfx_artist",
    "audio_director",
    "voice_director",
    "hunyuan3d_specialist",
    "2d_art_animation_specialist",
    "vork_specialist",
    "cinematics_trailer_director",
})

COLAB_BLACKWELL_PIPELINES: frozenset[str] = frozenset({"3d-character", "3d-prop", "audio-voice"})

COLAB_BLACKWELL_CAPABILITY: dict[str, Any] = {
    "rule_path": ".agents/rules/colab-blackwell-compute.md",
    "skill": "colab-operator",
    "shared_workspace": "../_colab-shared/{inbox,outbox/<project>,scripts,logs}",
    "one_off_command": "colab-safe-run -Gpu G4 -Timeout 1800 <script.py> [args...]",
    "batch_shutdown_commands": ["colab stop -s pool-g4", "colab sessions", "colab usage"],
    "tiers": {
        "local_rtx5080": "16 GB sm_120 (0 CU): single-asset drafts (pixal3d.cpp INT8/GGUF, BiRefNet, FLUX.2-klein-4B, Qwen-Image-Edit-2511 Q4_K_M, TripoSG, Blender 5.2+ Cycles OptiX, QRemeshify, xatlas, vork, live engine QA)",
        "colab_g4_blackwell": "96 GB sm_120 (~176 GB RAM, Linux CUDA, ~8.8-9.0 CU/hr): bf16 TRELLIS.2 1536^3 (~24-32 GB), pixal3d_multiview_bf16, Step1X-3D, MV-Adapter, territory-guarded Hunyuan3D-2.1 (21-29 GB, non-worldwide R&D only), bf16/FP8/NVFP4 2D & LoRA training, Linux wheels (CuMesh, o_voxel, flash-attn, TensorRT 10.13+ Audio2Face-3D, SkinTokens/UniRig, Make-It-Animatable, Kimodo SOMA), 5-20 asset batches",
        "colab_l4": "24 GB (~1.7-4 CU/hr): lightweight Linux-only jobs (8-22 GB, standalone UniRig/BiRefNet/Kimodo) not needing sm_120 or >24 GB",
        "colab_t4": "16 GB (~1.5 CU/hr): CUDA smoke tests and small prep",
        "colab_a100_fallback": "40-80 GB (13-18 CU/hr): fallback ONLY with user approval file when G4 unavailable and sm_120 not required (prefer G4)",
    },
    "eligible_roles": sorted(COLAB_BLACKWELL_COMPUTE_ROLES),
    "hard_guards": [
        "never --keep",
        "never interactive colab drivemount/auth/repl",
        "never public tunnels/services",
        ".safetensors/GGUF/ONNX + provenance/territory logging mandatory",
        "always colab stop + verify colab sessions (0 active) & colab usage",
    ],
}

WORKSPACE_RULE = (
    "Use `COLAB_SHARED_ROOT` if configured, otherwise `../_colab-shared/` relative to the primary checkout, not a worktree. "
    "Stop if the directory or wrapper is missing."
)

COLAB_BLACKWELL_BRIEF_DIRECTIVE: str = (
    "COLAB BLACKWELL COMPUTE (.agents/rules/colab-blackwell-compute.md · `colab-operator`): "
    "Default local RTX 5080 (<=16 GB sm_120, 0 CU); escalate to Colab `G4` Blackwell (`96 GB sm_120`, ~8.8-9.0 CU/hr) for "
    "`bf16` TRELLIS.2 1536^3 / Pixal3D MV / Step1X-3D / MV-Adapter / Qwen-Image-Edit-2511 / LoRA training, Linux CUDA "
    "`SkinTokens`/`UniRig`/`Make-It-Animatable`/`Audio2Face-3D`/`Kimodo SOMA`, or 5-20 asset batches (or `L4` 24 GB for lightweight Linux jobs; "
    "`Hunyuan3D-2.1` 21-29 GB non-worldwide R&D only under EU/UK/KR guard; never ship NC `nvdiffrast`). "
    f"{WORKSPACE_RULE} Run `colab-safe-run -Gpu G4 -Timeout 1800 <script.py> [args...]` there "
    "(no `--keep`, no interactive `drivemount`/`auth`/`repl`, no tunnels), "
    "then run `colab stop -s pool-g4` (or `colab stop --all`) + verify `colab sessions` (0 active) & `colab usage` + enforce `.safetensors`/GGUF/provenance/territory logs."
)


def get_colab_blackwell_directive(role_id: str) -> str | None:
    if role_id in COLAB_BLACKWELL_COMPUTE_ROLES:
        return COLAB_BLACKWELL_BRIEF_DIRECTIVE
    return None


def colab_compute_for_pipeline(pipeline_name: str) -> dict[str, Any] | None:
    if pipeline_name not in COLAB_BLACKWELL_PIPELINES:
        return None
    return {
        "rule_path": COLAB_BLACKWELL_CAPABILITY["rule_path"],
        "skill": COLAB_BLACKWELL_CAPABILITY["skill"],
        "shared_workspace": COLAB_BLACKWELL_CAPABILITY["shared_workspace"],
        "one_off_command": COLAB_BLACKWELL_CAPABILITY["one_off_command"],
        "batch_shutdown_commands": list(COLAB_BLACKWELL_CAPABILITY["batch_shutdown_commands"]),
        "default_tier": "local_rtx5080_16gb",
        "burst_tier": "colab_g4_blackwell_96gb_sm120",
        "lightweight_linux_fallback": "colab_l4_24gb",
    }


def format_colab_compute_markdown_lines(compute: dict[str, Any]) -> list[str]:
    shutdown = " && ".join(compute.get("batch_shutdown_commands") or [])
    return [
        "",
        "## Colab Blackwell (`G4` 96 GB `sm_120`) Compute Routing",
        "",
        f"- **Rule & Skill**: `{compute['rule_path']}` · `{compute['skill']}` · Shared `{compute['shared_workspace']}`",
        f"- {WORKSPACE_RULE}",
        f"- **One-Off & Warm Shutdown**: `{compute['one_off_command']}` -> then `{shutdown}`",
    ]
