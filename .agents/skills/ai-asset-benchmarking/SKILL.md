---
name: ai-asset-benchmarking
description: Comparative AI 3D, retopology, rigging, and motion benchmarking, 8-stage transitive commercial license audits (`nvdiffrast`/`nvdiffrec`), AtlasField/QuadLoom/ManyBody quality metrics, and retry-amplified cost-per-accepted-asset receipts (`studio/benchmarks/ai_3d_reference_suite.json`, `scripts/transitive_license_audit.py`, `scripts/ai_asset_benchmark.py`). Use when comparing model pipelines, auditing transitive weights or runtimes, or gating asset acceptance receipts. Not for authoring individual meshes (`3d-model-design`), skeletal rigging (`3d-rigging-animation`), running production asset recipes (`ai-pipeline-artist`), or drafting legal counsel packets (`policy-analyst`).
---

# AI Asset Benchmarking & Transitive License Auditing

## Scope
- Shared studio workflow owned by `ai_pipeline_artist`, co-owned by `technical_artist` and `character_artist`, with independent review by `qa_lead` and `policy_analyst` (security weight-format checks with `security_engineer`).
- Governs `studio/benchmarks/ai_3d_reference_suite.json` as the fixed 6-category reference suite (`hard_surface_prop`, `architectural_module`, `organic_object`, `humanoid_character`, `creature`, `clothing_accessories`) covering all 12 `scripts/character_art.py` receipt stages.
- Complements but does not replace `3d-model-design` (mesh authoring), `3d-rigging-animation` (rig/action authoring), `ai-pipeline-artist` (single-asset execution), or `policy-analyst` (formal legal briefs and SPDX SBOM packets).

## Raw Starting Material
- Start from `studio/benchmarks/ai_3d_reference_suite.json`, pinned run outputs with exact commit/model IDs and weight suffixes, `scripts/character_art.py` review packets, and hardware telemetry from local RTX 5080 (`16 GB` VRAM, `0 CU`) or Colab `G4` (`96 GB` VRAM, `~8.8-9.0 CU/hr`).
- Require every candidate run to declare all 8 transitive pipeline stages: `preprocessing`, `encoder`, `backbone_weights`, `differentiable_renderer`, `texturing_bake`, `retopo`, `rigging`, and `export`.
- Record total attempts, failures, retries, wall-clock seconds, peak VRAM, and compute units before grading any single hero output.

## Unprompted Expert Practices
- **8-Stage Transitive License Chain**: Commercial clearance of the headline model is insufficient. Audit every upstream and downstream stage (`preprocessing`, `encoder`, `backbone_weights`, `differentiable_renderer`, `texturing_bake`, `retopo`, `rigging`, `export`) and fail closed on `nvdiffrast`, `nvdiffrec`, `briaai/RMBG-2.0` (and `1.4`), `PartField`, `PartUV`, unsafe pickle checkpoints (`.pkl`, `.pickle`, `.pt`, `.pth`, `.ckpt`, `.bin`), EU/UK/KR-excluded `Hunyuan3D-2.x`/`HY-Motion 1.0`, and Meta DINOv3 `§1(b)(v)` firearms/military assets.
- **Hardware Profile Reality Check (`16 GB` vs `96 GB`)**: Keep everyday benchmarks on local Windows RTX 5080 (`sm_120`, `16 GB` VRAM, `0 CU`), where measured `pixal3d.cpp` uses `10-16 GB` (`--webp off`, MIT BiRefNet + MIT xatlas). Never assume stock Python `TRELLIS.2` (`>= 24 GB` VRAM, OOM risk) fits locally; route `>= 24 GB` `bf16` high-res runs, Linux CUDA wheels (`CuMesh`, `o_voxel`, `flash-attn`), and 5-20 asset batches to Colab `G4` (`96 GB` VRAM, `~8.8-9.0 CU/hr`) under `colab_guard.py`.
- **10 Mandatory Metric Families**: Evaluate every run across `geometry_topology`, `atlasfield_surface_uv` (false bridges, detached shells, UV seam continuity), `quadloom_retopo` (separated planner/constructor/critic edge-flow, valence, flexion loops, fine-feature loss, token cost), `pbr_relighting`, `rigging_deformation`, `manybody_motion` (foot slide `<= 1.0 cm`, ground contact locking, penetration, root drift, force plausibility), `engine_export_compat`, `character_art_receipts`, `cost_latency_retries`, and `transitive_license_safety`.
- **Retry-Amplified Economics**: Never compare best-of-N cherry-picks. Report `cost_per_accepted_asset` and `time_per_accepted_asset_s` across every attempt including rejected retries, OOMs, and cleanup reruns.
- **Separated Topology & Motion Critics**: Mirror QuadLoom's split between edge-flow planning, mesh construction, and an independent deterministic geometry critic, and enforce ManyBody's `<= 1.0 cm` foot-slide ceiling plus ground-contact plausibility rather than subjective turntable ratings.
- **Chained 12-Stage Evidence Receipts**: Reuse `scripts/character_art.py` SHA-256 hash-chained receipts (`sketches` -> `design` -> `turnaround` -> `clay` -> `sculpt` -> `retopo` -> `uv` -> `bake` -> `texture` -> `skin` -> `animation` -> `engine`) with independent reviewers and `<= 2%` turnaround landmark drift.
- **Worldwide Commercial Suite Hygiene**: Keep all 6 reference category prompts original and non-military so Meta DINOv3 `§1(b)(v)` and copyright boundaries stay cleanly verifiable across runs.

## CLI Workflow (`scripts/transitive_license_audit.py` & `scripts/ai_asset_benchmark.py`)

Use these CLIs to audit transitive dependency chains, score candidate runs against the suite, compare pipelines apples-to-apples, and verify hash-chained acceptance receipts:

```bash
python scripts/transitive_license_audit.py audit-chain
python scripts/transitive_license_audit.py check-dependency
python scripts/ai_asset_benchmark.py evaluate-run
python scripts/ai_asset_benchmark.py compare
python scripts/ai_asset_benchmark.py verify-receipt
```

- `audit-chain`: Walks all 8 transitive stages of a pipeline manifest and fails closed on blocked licenses, territorial exclusions, AUP violations, or unsafe checkpoint suffixes.
- `check-dependency`: Checks a single runtime, encoder, weight file, or renderer dependency against blocked and flagged commercial rules.
- `evaluate-run`: Scores a benchmark run across the 10 metric families and computes retry-amplified `cost_per_accepted_asset` and `time_per_accepted_asset_s`.
- `compare`: Compares two or more evaluated runs on the same category and hardware profile without mixing `16 GB` local and `96 GB` Colab `G4` baselines.
- `verify-receipt`: Re-validates chained `scripts/character_art.py` receipts and benchmark pass decisions against raw evidence digests.

## Verify
- **External Ground-Truth Oracles**: `scripts/transitive_license_audit.py` (`audit-chain` and `check-dependency` exiting non-zero on blocked deps, unsafe weight formats, or missing stage declarations), `scripts/ai_asset_benchmark.py` (`evaluate-run`, `compare`, and `verify-receipt` exiting non-zero on breached thresholds, mismatched hardware profiles, or tampered receipt hashes), `scripts/character_art.py` (12-stage independent-reviewer digest chain), and `scripts/check_repository.py` (validating skill frontmatter, headings, script references, and absence of templates or personal paths).
- Independent acceptance review by `qa_lead` (metric thresholds, retry-amplified economics, and receipt integrity) and `policy_analyst` (8-stage transitive SPDX, territorial, AUP, and zero-pickle compliance).
