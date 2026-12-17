---
trigger: always_on
---

# Colab Blackwell (`G4` 96 GB `sm_120`) vs. Local RTX 5080

Default to **local Windows RTX 5080 (`sm_120`, `16 GB` VRAM, `0 CU`)**; burst via `colab-operator` to **Colab `G4` Blackwell (`RTX PRO 6000 Blackwell`, `sm_120`, `~96 GB` VRAM, `~176 GB` RAM, Linux CUDA, `~8.8–9.0 CU/hr`)** for `>16 GB`, `bf16`/`NVFP4`/`FP8`, Linux CUDA wheels, or `5–20` asset batches:

1. **Local RTX 5080 (`<=16 GB`, `0 CU`)**: `pixal3d.cpp`/`INT8 ConvRot` `TRELLIS.2`/`Pixal3D`, `BiRefNet`, `Hunyuan3D-2mv` shape (`~5.7 GB`, non-worldwide R&D), `TripoSG`, `FLUX.2-klein-4B`/`FLUX.1-schnell` FP8, `Qwen-Image-Edit-2511` `Q4_K_M` GGUF, Blender 5.2+ Cycles OptiX, `QRemeshify`, `xatlas`, `libigl`, `vork`, engine QA.
2. **Colab `G4` Blackwell (`96 GB`, `~8.8–9.0 CU/hr`)**:
   - **High-Res/`bf16` 3D**: `TRELLIS.2 bf16 1536³` (`~24–32 GB`), `pixal3d_multiview_bf16`, `Step1X-3D`+SDXL LoRAs, `MV-Adapter`; `Hunyuan3D-2.1` (`3.3B`)+`Paint-v2-1` (`2B`, `21–29 GB`, **EU/UK/KR R&D guard only — ship `pixal3d.cpp`/Option 3 `hy-3d-3.6`**).
   - **`NVFP4`/`FP8`/`BF16` 2D & LoRA**: Full `Qwen-Image-Edit-2511` (`+Multiple-Angles`/`Studio-DeLight` LoRAs), `HiDream-I1-Full`/`FLUX.1-schnell` `1024+` batches, LoRA/3D adapter training.
   - **Linux CUDA & Rig/Motion**: Native `CuMesh`, `o_voxel`, `flash-attn`, TensorRT `10.13+` (`Audio2Face-3D`), `spconv`/`torch_scatter` for **MIT `SkinTokens`/`UniRig` (`.safetensors`)**, **MIT `Make-It-Animatable`**, **`Kimodo (SOMA)`** (`~17 GB`). *(Never ship NC `nvdiffrast`.)*
   - **Batches**: 5–20 asset Cycles/BlenderProc bakes, rigging, texturing, or `ACE-Step`/`Qwen3-TTS` audio.
3. **Fallbacks**: **`L4` (`24 GB`, `~1.7–4 CU/hr`)** for lightweight Linux jobs (`8–22 GB`); **`T4`/`cpu`** smoke tests; **`A100` (`40/80 GB`, `13–18 CU/hr`)** ONLY with user approval file when `G4` unavailable (prefer `G4`).
4. **Execution & Guards (`colab-operator`)**: Use `COLAB_SHARED_ROOT` if configured, otherwise `../_colab-shared/` relative to the primary checkout, not a worktree. Stop if the directory or wrapper is missing. Run from that workspace (`{inbox,outbox/<project>,scripts,logs}/`). Ephemeral `colab-safe-run -Gpu G4 -Timeout 1800 <script.py> [args]` (no `--keep`); warm batch `scp -r` to `colab-g4:/content/work/<project>/` then **`colab stop -s pool-g4` + verify `colab sessions` (`0` active) & `colab usage`**. Never bypass `colab_guard.py` (exit `42`, `80 CU/day`, `>=200 CU` floor, max 2 VMs, 10-min reaper), interactive `drivemount`/`auth`/`repl`, or tunnel bans; log `.safetensors`/GGUF/ONNX provenance + territory.
