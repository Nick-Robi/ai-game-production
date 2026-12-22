# Humanoit v1.1 Clean-Room Rigging & Physics Reference

Use the allowlisted MIT/Apache-2.0 subset of [`azakhary/humanoit`](https://github.com/azakhary/humanoit) pinned to commit `29ef3b4d429ff6211194d36fe369158e784d0e1c` (`v1.1.0`) for headless character rigging solvers, glTF sparse morph compaction, LOD bone reduction, soft-tissue/foot dynamics, swept-fold cloth verification, hair secondary-motion chains, and GPL-free CUDA-Graph NeDO cloth patterns.

Studio authority remains with `canonical_56_plus_8` (`scripts/skeleton_canonical_56.py`), `scripts/rig_pipeline.py`, `scripts/vrm1_rig_guards.py`, `ppf-contact-solver` (Apache-2.0 FEM), and `ac9_cloth_sim` (Newton+Warp). Never adopt Humanoit's Mixamo-52 defaults or Epic-coupled assets in shipping builds.

## 1. Clean-Room Extraction & License Quarantine

Extract and verify the `119`-file allowlisted subset (`0` Epic/MetaHuman bytes) via [`.agents/skills/character-artist/resources/humanoit_v11_allowlist.json`](../../character-artist/resources/humanoit_v11_allowlist.json):

```powershell
python scripts/extract_humanoit_cleanroom.py extract --source <humanoit-clone> --dest tools/3d-pipeline/humanoit-cleanroom
python scripts/extract_humanoit_cleanroom.py verify --dest tools/3d-pipeline/humanoit-cleanroom
python scripts/extract_humanoit_cleanroom.py sbom --dest tools/3d-pipeline/humanoit-cleanroom --out tools/3d-pipeline/humanoit-cleanroom/spdx3.sbom.json
```

**Hard-Blocked Quarantines** (enforced by `scripts/modular_character_guards.py`):
- **Epic / MetaHuman EULA**: `src/epic/*`, `face.bin`, `MetaHumanSpeech2Face`, `DataDefs.h`, `solver-data.js`, `src/dynamics/bake.js` (excluded due to transitive import `../motion/frame.js` -> `src/epic/soft-body.js`). Shipping Epic MetaHuman content outside Unreal Engine (e.g., Unity) triggers UE EULA 5% gross-revenue royalties over $1M lifetime revenue.
- **Non-Commercial / CC-BY(-SA) / Restricted Assets**: `SAFE-Hair`, `USC-HairSalon`, `face-parsing`, `BodyParts3D` (CC-BY-SA-2.1-JP share-alike — keep strictly offline, never ship derivatives), `LipScan`, `Footsie 2`, `Lexi v1`, `Starter v5`, `public/thumbs/(features|faces|bodies)/*`.
- **GPL-3.0 / AGPL-3.0 Isolation**: `nedo_sim` / `nedo-blender` (GPL-3.0) and `qinglong-CPP3Dmodeling-skills` (AGPL-3.0) are strictly forbidden from shipping code, `game/`, and clean-room extracts.

## 2. Detailed Character Rigging Solvers

### Pure-Stdlib Python Solvers (`scripts/character_studio/rig_solvers.py`)
- **Pose-Aware 4-Bone QP Weight Reduction**: `best_four_qp()` + `reduce_vertex_weights_pose_aware()` (exact Schur-complement active-set QP over 1/2/3/4-bone simplices) replaces naive top-4 weight truncation, cutting joint-bend RMSE under `1e-4` while protecting modular neck-seam weights (`neck_seam_penalty`).
- **Regularized Sparse $LDL^T$ Joint-Translation Residuals**: `factor_skin_ldlt()` + `solve_joint_translation_residuals()` solves corrective joint translations clamped to `<= 8 mm` (`max_delta_m=0.008`) for clean garment/proportion transfer.
- **Swing-Only Geodesic RBF & Sibling Twist Helpers**: `decompose_swing_twist()`, `solve_swing_rbf_weights()`, and `drive_twist_swing_helper()` drive all 8 parallel sibling twist bones (`CANONICAL_TWIST_BONE_PARENTS`) without Euler gimbal flips or candy-wrapper collapse.
- **Analytic 2-Bone IK, Foot-Lock & Mirroring**: `solve_two_bone_limb_ik()`, `solve_foot_lock_lift()`, and `mirror_quat_x()` provide deterministic limb solving and pose symmetry.
- **Degenerate Tangent Repair**: `repair_degenerate_tangents()` fixes non-unit or NaN `TANGENT` vectors before normal-map/outline baking while preserving handedness `T.w = +/-1`.

### Headless Node 24 Rig & Physics Bridge (`scripts/humanoit_rig_physics_bridge.mjs`)
- **`inspect-v11`**: Audits extracted v1.1 tree integrity and fails closed on poisoned files.
- **`compact-glb`**: Runs MIT `src/rig/sparse.js` to pack dense morph targets into glTF 2.0 sparse accessors.
- **`reduce-rig` / `collapse-lod-rig`**: Runs MIT `src/rig/game.js` adapted to `canonical_56_plus_8`, collapsing `LOD1 -> 32`, `LOD2 -> 20`, and `LOD3 -> 12` bones with 4-weight consolidation and rigid attachment reparenting.
- **`solve-ik`**: Executes verified `src/posing/{ik,legs,translate}.js` two-link limb IK with reach clamping and paired-joint mirroring.
- **MHR Body Evaluation**: Uses Apache-2.0 MHR v1.2.2 (`src/body/rig.js`, 127-joint evaluator) for `realistic_mhr` proportions alongside `scripts/humanoit_cleanroom_bridge.mjs`.

## 3. Dynamic Cloth, Soft-Tissue & Hair Physics

### Swept-Fold Cloth Verification & Loop Baking (`scripts/modular_cloth_motion.py`)
- **Exact Quartic Bernstein Swept-Fold Gate**: `swept_folds()` + `audit_swept_folds_sequence()` (wired directly into `evaluate_dynamic_120_frames()` in `scripts/character_studio/modular_rom_audit.py`) catches inter-frame cloth triangle inversions (`t* in (0, 1)`) even when endpoints `t=0` and `t=1` have positive signed area.
- **Topology-Index Seam Welding**: `weld_index_seams()` uses union-find over explicit seam index pairs to prevent spatial arm-to-torso false welds.
- **Moving-Frame Loop Inertia**: `bake_moving_frame_inertia()` applies inertial root-acceleration transport (`v -= dt * a`) with cosine overlap blending (`max_delta(frame[0], frame[-1]) <= 1e-6`) for seamless cyclic cloth clips.

### Soft-Tissue & Foot Dynamics
- **Cuff-Band Indentation**: `compute_cuff_band_indentation()` implements exponential compliance saturation (`limit * (1 - exp(-12 * load * softness))`) with flat bed + lateral return bulge capped to limb radius and band half-width.
- **Plantar Fat-Pad & 240 Hz Toe-Spring**: `node scripts/humanoit_rig_physics_bridge.mjs eval-soft-tissue` executes clean-room MIT `src/dynamics/{plantar,toe-spring,traction}.js` and pressure-band evaluation headlessly in Node 24.

### Modular Hair Secondary Motion
- `node scripts/humanoit_rig_physics_bridge.mjs bake-hair-game` executes MIT `src/hair-studio/{balance-pins,locks/motion}.js` + Apache-2.0 GroomLab `lock-curl.js` to emit LOD hair secondary chains (`near`: `5 x 3 = 15`, `mid`: `2 x 2 = 4`, `crowd`: `0` dynamic bones) with explicit `*_Tip` compatibility for `VRM 1.0 SpringBone`, `KawaiiPhysics`, `SpringBoneSimulator3D`, and `MagicaCloth 2`.

### GPL-Free CUDA-Graph NeDO Cloth Pattern (`garment_cuda.py`)
Humanoit v1.1 PR #20 (`scripts/cloth-bake/garment_cuda.py`) captures both Warp physics and the FP32 PyTorch NeDO GNN/MLP inside three CUDA Graphs (`forces`, `initial`, `recording`). Although upstream inherits from `garment_portable.py` (which imports GPL-3.0 `nedo_sim` in `__init__`), zero `nedo_sim` code runs during `CudaSolver.advance()`. To run a **100% GPL-free** CUDA-Graph NeDO authoring pass on local RTX 5080 (`sm_120`, PyTorch `cu128`) or Colab `G4` Blackwell (`96 GB`):
1. Replace `nedo_sim.MeshGraph.build` with `build_csr_adjacency_with_self_loops()` from `scripts/modular_cloth_motion.py`.
2. Load Apache-2.0 `NeDO-Metal` weights directly (`.safetensors` / `nedo_weights_v1.bytes`, never `.pkl`) and omit the unused `get_native_backend()` call.
3. Gate every run with `validate_cleanroom_cuda_graph_config()` enforcing `float32_matmul_precision == "highest"` (no TF32 drift), exact graph names `("forces", "initial", "recording")`, Apache-2.0/MIT weights, and zero `nedo_sim`/`GPL` tokens.

## 4. Interactive 51-Tool MCP Boundary

Humanoit v1.1 expands its interactive MCP to 51 tools (`--profile=<uuid>` pairing, `inspect|control|capture|files` permissions). Because it requires an interactive Chrome/Edge browser session and local Companion server (`127.0.0.1:5868`), treat it strictly as an optional interactive artist workstation—never register it as a headless CI dependency.
