---
name: 3d-rigging-animation
description: Optional MCP and headless bpy skeletal rigging, weight-hygiene, action-baking, retargeting, and glTF 2.0 / FBX engine integration workflow (Blender -> scripts/rig_pipeline.py -> Godot 4 / Unity 6 / UE5 CLEAR).
---

# Optional 3D Skeletal Rigging & Animation Workflow (Blender MCP / Headless `bpy` → `scripts/rig_pipeline.py` → Godot 4 / Unity 6 / Unreal Engine 5 `CLEAR`)

A rigged or animated 3D asset is **not done** when bones move in Blender's viewport—it is done only when clean deform-only skinning, baked visual keyframes, morph targets, retargeting/IK profiles, and physics/attachment sockets pass **`scripts/rig_pipeline.py validate`** + **`gltf-validator`** with zero errors and run cleanly inside **Godot 4, Unity 6, or Unreal Engine 5** (**`CLEAR`**).

Use this **optional workflow** alongside `.agents/skills/ai-pipeline-artist/references/option1-ai-3d-pipeline.md`, `.agents/skills/technical-animator/SKILL.md`, `.agents/skills/gameplay-animator/SKILL.md`, and `.agents/skills/character-artist/SKILL.md` whenever building armatures, binding/cleaning skin weights, baking procedural/IK/mocap animations, or exporting rigged characters, creatures, weapons, and interactive props via **local `$0` Blender (`bpy` CLI or `rust_blender` / `blender_cli` MCP)** + **`colab` CLI GPU burst**.

> **Open-Asset Base Meshes, VRM Avatars & CC0 Motion Reuse (`$0`):** Source `CC0-1.0` / vetted VRM base characters or humanoid animation libraries (`Quaternius` Universal Animation Library, `Kenney`, `KayKit`, `100Avatars`, `VRoid Studio`, Patch Public Asset Library `ai=false`) via `scripts/asset_pipeline.py` (`search --provider curated --rigged --animated --humanoid`, `fetch`, `ingest-local`, `inspect`, `copy --engine <godot|unity|unreal> --as <Variant>`), retarget CC0 humanoid motion libraries onto fetched NPC skeletons via `scripts/asset_pipeline.py retarget-anim <target_npc.glb> <anim_lib.glb> <out.glb> --engine <godot|unity|unreal> --execute` (explicitly refusing non-humanoid creatures and verifying foot-slide + `rig_pipeline.py`), preserve VRM `VRMC_springBone`/viseme bindings where present, adapt proportions/palette to `PRODUCTION.md`'s pinned reference frame, and run `scripts/asset_pipeline.py verify` so SPDX lineage stays intact.

## Character review stops

Before character work, follow every [mandatory review stop](references/character-review.md) in order.

## Raw Starting Material
- Start from a clean, manifold, un-weighted `30°–45°` A-pose character/creature mesh at world origin `(0, 0, 0)` with frozen identity scale `(1, 1, 1)` (`1 unit = 1 m`), locked modular split-plane vertex loops and raw sculpted `ARKit 52`/FACS shape keys, `systems_designer`'s `ms` combat/locomotion frame tables, and target engine bone/influence ceilings (`<= 4` influences, `<= 256` bones/primitive)—never rigging over unapplied scales, dirty modifiers, or non-manifold geometry.
- Refuse to export helper/control/pole bones (`CTRL-*`/`MCH-*`/`Pole-*`) or unnormalized skin weights into any runtime asset.

## Unprompted Expert Practices
- **Run a Calisthenics ROM Torture Clip on Every Exported Rig**: Exercise `180°` wrist/thigh twist, `120°+` shoulder elevation, deep squat, full `ARKit 52`/FACS scrub, and a `100 m` instant teleport cut before handing off so candy-wrapper collapse and spring-bone explosions surface immediately.
- **Inspect Bind & Animation Matrices for Negative Determinants & Scale Shear**: Check every joint's `4×4` world matrix for unintended mirroring flips or parent-scale shear before baking NLA tracks.
- **Verify Modifier-vs-Shape-Key Preservation After Every Blender Export**: Re-inspect the exported `.glb` with `scripts/rig_pipeline.py inspect` to prove `export_apply=False` preserved 100% of sparse morph targets and Slotted Actions merged without `.001` splits.
- **Measure Foot-Slide & Cloth Reset on Slopes and Hard Camera Cuts**: Test contact-phase stance lock (`<= 1 cm` slip) and `ResetDynamics` on `35°` slopes and instant cuts—not just flat idle loops.
- **Weld Seam Vertices, Quad-Retopo & Part-Tag Fused Shells Before Weighting**: Before binding any AI-generated or cloth-draped (`GarmentCode`) character, merge duplicate seam vertices (preventing UV-seam splits in motion), run seam/sharp-guided quad retopology (`tools/3d-pipeline/QRemeshify`) for clean shoulder/elbow/knee loops plus a `<= 3,000`-tri crowd LOD, tag body vs coat/sleeve/scarf regions by **both spatial position and color/material**, bind a voxel-remeshed proxy to transfer weights if holes break automatic heat weights, and **never smooth weights across tagged part boundaries** (smooth only within a single part at hinge joints).
- **Verify Orthographic Joint Dots, Dual Eye Look-At Bones & Target Rest Pose Clips**: Plot joint markers over front/side orthographic renders before placing bones (`3 cm` shoulder error ruins sleeves), wire dual `DEF-eye_L` / `DEF-eye_R` look-at aim bones (`TrackTo`/`LookAtModifier3D`) on characters for expressive eye contact rather than painted dead orbs, author every procedural/code-driven clip directly on the target armature's rest pose (preventing twisted knees), and include a `1 m` scale-probe check on first engine import.

---

## 1. Engine Skeletal & Animation Import Matrix

| Target Engine | Canonical Format & Path | Scale, Axis & Bone Convention | Retargeting, Root Motion & Runtime IK / Physics Notes |
|---|---|---|---|
| **Godot 4 (`4.6 / 4.7.2-stable`)** | `.glb` (**uncompressed**—stock `GLTFDocument` rejects `EXT_meshopt_compression` & `KHR_mesh_quantization`) or `.fbx` (`ufbx`) under `game/assets/characters/<snake_name>/` | `1 unit = 1 m`, `+Y` up; local bone `+Y` head-to-tail | Map `.import` `BoneMap` to **`SkeletonProfileHumanoid` (`56` bones)**; use **`RetargetModifier3D`** to preserve native bone rests; suffix looping DCC actions with **`-loop`** or **`-cycle`**; bind **`root_motion_track`** (`Skeleton3D:Root`) to `CharacterBody3D`; attach props via `BoneAttachment3D`. **Verified on `Godot 4.7.2-stable` (`ed1daf0bf`)**: ships `22` native `SkeletonModifier3D` classes including **`TwoBoneIK3D`**, **`FABRIK3D`**, **`CCDIK3D`**, **`JacobianIK3D`**, **`SplineIK3D`**, **`BoneTwistDisperser3D`** (native axial twist disperser), **`AimModifier3D`**, **`LookAtModifier3D`**, **`LimitAngularVelocityModifier3D`**, **`SpringBoneSimulator3D`** (`hips`/`chest` center node + uniform `(1,1,1)` scale), **`PhysicalBoneSimulator3D`**, and **`XRBodyModifier3D`/`XRHandModifier3D`** (only Godot `< 4.6` lacks native `IKModifier3D` subclasses). |
| **Unity 6 (`6000.3+`)** | `.fbx` for **`Humanoid`** Mecanim Avatars; `.glb` (`com.unity.cloud.gltfast`) for **`Generic`** rigs under `game/unity/Assets/Characters/<PascalName>/` | `1 unit = 1 m`; export FBX with `add_leaf_bones=False`, `apply_scale_options="FBX_SCALE_ALL"` | **`glTFast` caveat**: imports `.glb` animations strictly as **`Generic`/`Legacy`** (no out-of-the-box `Humanoid` Muscle-Space `Avatar`). Use `.fbx` `Humanoid` (`15` required / `<= 55` bones + `Bake Into Pose` on locked root axes) for cross-rig mocap sharing, **`com.unity.animation.rigging`** Burst C# jobs (`TwoBoneIKConstraint`, `MultiAimConstraint`, `TwistCorrection`) for runtime IK, and **`MagicaCloth 2`** Burst XPBD for hair/cloth. |
| **Unreal Engine 5 (`5.8` parity)** | `.glb` or `.fbx` via native **`Interchange`** (default for FBX in `5.5–5.8`) under `game/unreal/Content/Characters/SK_<PascalName>/` | UE `1 uu = 1 cm` (`100x` auto-converted from glTF meters by Interchange; left-handed `+Z` up) | Prefix `SK_`, `SKEL_`, `PA_`, `CR_`, `RTG_`, `AS_`, `ABP_`. Import FBX into a dedicated per-asset folder and import animation clips against the existing `SKEL_` skeleton; bridge Blender `+Y`-bone rigs via **`IK Rig` + `IK Retargeter` Op Stack** (`Speed Planting`, `Pin Bone Op`, `Scale Vertical`) or select the UE5 Mannequin preset on prototype auto-rigs to skip retargeting; author procedural rigs in **`Modular Control Rig` / `PBIK`** gated by `Animation Budget Allocator`; secondary motion via **`KawaiiPhysics`** or **`Chaos Cloth` USD panels**; enforce **`ACL` (`0.01 cm` virtual-vertex error)**. |

> **2026 AI Auto-Rigging, Facial Visemes & Motion Stack (Mainlined Option 1 + `colab` CLI GPU Burst)**: Use MIT **`SkinTokens`** (`>=14 GB` VRAM — run locally on RTX 5080 or burst to `colab` CLI Linux GPU to bypass Windows `sm_120` `flash-attn`) or MIT **`UniRig`** (`8–14 GB` local) for initial skeleton + skin weight binding, open-source **NVIDIA Audio2Face-3D** for `ARKit 52` / FACS facial animation & lip-sync curves, and **`NVIDIA Kimodo (SOMA)`** (NVIDIA Open Model License — runs natively at `~17 GB` on `colab` CLI Linux GPU or locally with `TEXT_ENCODER_DEVICE=cpu`; hard-block NC `kimodo-smplx` and EU/UK/SK-excluded `HY-Motion 1.0` `24 GB` VRAM) + CC0 **Quaternius** + **Mixamo** (compiled-game bipeds) + Blender 5.2+/5.3 Slotted Actions for locomotion/combat clips. **Non-humanoid IK/Control-Rig gap**: Auto-riggers and humanoid motion models do not author creature/quadruped/multi-limbed Control Rigs, runtime IK pole vectors, or twist-bone chains—ALWAYS enforce Blender 5.2+/5.3 weight capping (`<= 4` influences, sibling twist bones), manual non-humanoid Control Rig/IK authoring, paired `NLA_TRACKS` (`strip.action_slot`), per-clip foot-contact Z-slip (`<= 1 cm`) & bone-stretch checks, and fail-closed **`scripts/rig_pipeline.py validate`** (which rejects `Pole-*` leaks, `.001` Slotted-Action splits, `EXT_texture_webp` on Godot/Unity/UE5, and unverified `EXT_meshopt_compression` buffers).
>
> **Authoring Rigging, Retopo & Headless Automation Stack (`tools/3d-pipeline/manifest.json`)**: Keep all authoring tools strictly outside `game/`:
> - **Primary & Headless MCP + API Introspection**: Use **`rust_blender`** (`EL4CTEO/rust-blender-mcp`, Apache-2.0, 21 typed tools + 200-op atomic undo `batch`, API `inspect`, verified live on **Blender 5.2.3 LTS**) for live rigging/diagnostics and **`blender_cli`** (`tools/3d-pipeline/blender-mcp`, `GPL-3.0-or-later`) `execute_blender_code_for_cli` for headless saved-file ops on disposable `.blend` copies; type-check headless rig scripts ahead of time with `tools/3d-pipeline/fake-bpy-module` (`MIT`), debug in VS Code via `tools/3d-pipeline/blender_vscode` (`MIT`), and pin exact Blender builds via `tools/3d-pipeline/Blender-Launcher-V2` (`GPL-3.0-only`).
> - **Pre-Bind Quad Retopo & Separate Cloth/Hair-to-Rig Handoff**: See [Cloth & Hair Physics Pipeline](../3d-model-design/references/cloth-and-hair-physics-pipeline.md). Keep garments and hair **modeled, draped, and skeletoned separately** from base character bodies (`>= 1.5 mm` outward BVH clearance, `Surface Deform`-baked body customization morphs, `Hidden_<garment>` body culling masks). Drape 2D patterns (`GarmentCode` `MIT` — never ship `assets/bodies/*smpl*.obj`, `ac9_cloth_sim` NVIDIA Newton VBD), stacked layers (`newton-blender` NVIDIA NeDO), or colliding pleats/braids (`ppf-contact-solver` CUDA FEM + Blender 5.2+ XPBD `Cloth Dynamics (Experimental)` / `Hair Dynamics` Cosserat rods), quad-retopo (`tools/3d-pipeline/QRemeshify`) for clean 3-loop joint spans, bind mirrored deform bones + explicit `*_Tip` secondary chains (`Skirt_*`/`Cape_*`/`Hair_*`), and drive runtime motion via engine `SpringBoneSimulator3D` / `UniVRM FastSpringBone` / `MagicaCloth 2` / `KawaiiPhysics` / `Chaos Cloth` rather than shipping high-poly offline `.pc2` caches or GPL authoring add-ons.
> - **Multi-Angle ROM & Silhouette Capture**: Render orthographic joint-overlay and extreme-ROM pose sweeps via headless `bpy` or `tools/3d-pipeline/BlenderProc` (`GPL-3.0-only`, pins Blender `4.2.1` unless `USE_EXTERNAL_BPY_MODULE=1`) and score rest-pose silhouette parity against concept orthos via `python scripts/visual_pipeline.py audit-silhouette <render.png> <concept.png> --min-iou 0.85 --align-bbox` (add `--fill-holes` for closed line-art concept sheets; paired with official C++ `tools/3d-pipeline/opencv` / optional `opencv-python-headless`).

---

## 2. Five Non-Negotiable Rig & glTF 2.0 Invariants

1. **Identity Transform on Skinned Mesh Nodes (`Khronos glTF 2.0 §3.7.3.2`)**:
   - Normative glTF 2.0 ignores local transforms on skinned mesh nodes. Before binding or exporting, both the `ARMATURE` object and every skinned `MESH` object MUST sit at world origin `(0, 0, 0)` with rotation `(0, 0, 0)` and scale `(1, 1, 1)` (`NODE_SKINNED_MESH_LOCAL_TRANSFORMS` hard-fail).
2. **Single Root, Zero Scale Shear & Parallel Twist Bones**:
   - Root hierarchy at an unscaled world-origin `root` bone `(0, 0, 0)` parented above `pelvis`/`hips`. Keep structural chain bones at unit scale `(1, 1, 1)` (routing squash/stretch onto sibling leaf volume bones so `S_parent * R_child` never injects matrix shear). Parent twist bones (`upperarm_twist_01_l`, `lowerarm_twist_01_l`, `thigh_twist_01_l`) as **siblings** to the child limb segment, never inline.
3. **Normalized `<= 4`-Bone Weights (`JOINTS_0` / `WEIGHTS_0`)**:
   - Standard/mobile/crowd meshes MUST cap influences at `<= 4` deform bones per vertex (`sum(weights) == 1.0 ± 2e-3`, `<= 256` bones per mesh primitive for `uint8` joint indices). `JOINTS_1`/`WEIGHTS_1` (`8` influences) is restricted exclusively to budgeted `LOD0` heroes.
4. **Modifier Application vs Shape Keys (`ARKit 52` / FACS) Trap**:
   - Setting `export_apply=True` in Blender's glTF exporter destroys Shape Keys (`mesh.shape_keys`) or crashes modifier evaluation. Pre-apply constructive modifiers (`Mirror`, `Subdivision`) *before* authoring Shape Keys (or per-shape via `join_shapes`), leave `ARMATURE` as the sole live modifier, and export morph-bearing characters with `export_apply=False`.
5. **Safe `@gltf-transform/cli` Optimization & Engine Extension Gate**:
   - **Verified on `Godot 4.7.2-stable`**: Stock Godot `GLTFDocument` (`gltf_document.cpp:7378`) **hard-rejects `EXT_meshopt_compression` and `KHR_mesh_quantization`** in both Editor `--import` and runtime `append_from_file` unless a custom `GLTFDocumentExtension` is installed—export **uncompressed `.glb`** for Godot 4 and UE5 `Interchange`, reserving **`prune -> weld -> resample -> quantize -> meshopt`** strictly for WebGL/Unity `glTFast` runtime bundles. Avoid `SNORM` normal quantization on wide morph deltas (`[-2.0, 2.0]` clips) and run CLI schema validation via **`npx @gltf-transform/cli validate <asset.glb>`** (on Windows PowerShell, invoke `npx.cmd`; note npm `gltf-validator` is a library without a `bin` entry).

---

## 3. Canonical Headless `bpy` Rigging, Weighting & Action-Baking Recipe (`Blender 4.x & 5.2+ LTS`)

Execute deterministically via `blender --background --factory-startup --python-exit-code 1 --python <script.py>`, `rust_blender` (`--exec guarded`), or `blender_cli` `execute_blender_code_for_cli`:

```python
import bpy

def enforce_game_skin_hygiene(arm_obj: bpy.types.Object, mesh_objs: list[bpy.types.Object], max_influences: int = 4) -> None:
    """Freeze transforms, align bone rolls, and enforce <=4 normalized deform weights."""
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    for m in mesh_objs:
        m.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Deterministic hinge roll alignment on edit bones before binding/export
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.armature.select_all(action="SELECT")
    bpy.ops.armature.calculate_roll(type="GLOBAL_POS_Z")
    bpy.ops.object.mode_set(mode="OBJECT")

    # Clean, cap to <=4 deform bones, and normalize weights to sum == 1.0
    for mesh_obj in mesh_objs:
        bpy.ops.object.select_all(action="DESELECT")
        mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = mesh_obj
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        bpy.ops.object.vertex_group_clean(group_select_mode="BONE_DEFORM", limit=0.001)
        bpy.ops.object.vertex_group_limit_total(group_select_mode="BONE_DEFORM", limit=max_influences)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="BONE_DEFORM", lock_active=False)
        bpy.ops.object.mode_set(mode="OBJECT")


def bake_and_pair_nla_clip(
    arm_obj: bpy.types.Object, mesh_obj: bpy.types.Object | None, clip_name: str, frame_start: int, frame_end: int
) -> None:
    """Bake deform bones (Blender 4.x/5.2+ PoseBone.select) and pair Slotted NLA tracks."""
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm_obj.pose.bones:
        setattr(pb if hasattr(pb, "select") else pb.bone, "select", pb.bone.use_deform)
    bpy.ops.nla.bake(
        frame_start=frame_start, frame_end=frame_end, step=1, only_selected=True,
        visual_keying=True, clear_constraints=True, clear_parents=False,
        use_current_action=True, clean_curves=False, bake_types={"POSE"},
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    sk_anim = mesh_obj.data.shape_keys.animation_data if (mesh_obj and mesh_obj.data.shape_keys) else None
    for anim_holder in (arm_obj.animation_data, sk_anim):
        if anim_holder and anim_holder.action:
            act = anim_holder.action
            trk = anim_holder.nla_tracks.new()
            trk.name = clip_name
            strip = trk.strips.new(clip_name, frame_start, act)
            if hasattr(act, "slots") and len(act.slots) > 0 and hasattr(strip, "action_slot"):
                strip.action_slot = act.slots[0]
            anim_holder.action = None


def export_game_rig_glb(filepath: str, has_shape_keys: bool) -> None:
    """Export clean deform-only .glb with sampled animations and preserved morphs."""
    bpy.ops.export_scene.gltf(
        filepath=filepath, export_format="GLB", use_selection=True, export_yup=True,
        export_apply=not has_shape_keys, export_def_bones=True, export_skins=True,
        export_all_influences=False, export_morph=True, export_morph_normal=True,
        export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
    )


def export_game_rig_fbx(filepath: str, unreal_cm_scale: bool = False) -> None:
    """Export leaf-bone-free .fbx (keep bake_space_transform=False; transforms pre-applied)."""
    bpy.ops.export_scene.fbx(
        filepath=filepath, use_selection=True, object_types={"ARMATURE", "MESH"},
        global_scale=100.0 if unreal_cm_scale else 1.0, apply_scale_options="FBX_SCALE_ALL",
        bake_space_transform=False, axis_forward="-Z", axis_up="Y",
        use_armature_deform_only=True, add_leaf_bones=False, bake_anim=True,
        bake_anim_use_nla_strips=True, bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=True, mesh_smooth_type="FACE",
    )
```

---

## 4. Six-Gate Skeletal `CLEAR` Checklist

- **External Ground-Truth Oracles (Neither AI Nor Owner)**: Deterministic binary glTF/skinning/morph/viseme parsers (**`python scripts/rig_pipeline.py validate <asset.glb> --engine <godot|unity|unreal> --max-influences 4 --max-bones <budget> --deform-only`** + **`inspect`**, **`npx @gltf-transform/cli validate <asset.glb>`**, **`python scripts/visual_pipeline.py audit-silhouette <render.png> <concept.png> --min-iou 0.85 --align-bbox`** for rest-pose silhouette parity, **`python scripts/voice_audio_pipeline.py audit-viseme`** for facial lip-sync `+45/-125 ms`, **`python scripts/asset_pipeline.py verify`** for open-base/AI provenance, and **`python scripts/engine_qa_pipeline.py verify-godot`** / **`verify-unity`** headless engine import), mathematical `ACL` (`<= 0.01 cm`) & contact foot-slide (`<= 1 cm`) metrics, and physical target-hardware CPU/GPU worker-thread micro-benchmarks (open until profiled on target silicon).

Mark a rigged or animated deliverable **`CLEAR`** only when all six gates pass:
- [ ] **1. `rig_pipeline.py` & `@gltf-transform/cli validate` Zero-Error Gate**: `python scripts/rig_pipeline.py validate <asset.glb> --engine <godot|unity|unreal|web|custom> --max-influences 4 --max-bones <budget> --deform-only` and `npx @gltf-transform/cli validate <asset.glb>` (`npx.cmd` on Windows PowerShell) report `0` errors (identity skinned-mesh TRS, normalized `<= 4` weights, sparse morph decoding, unit quaternions, single root, zero `*_end`/`CTRL-*`/`MCH-*`/`Pole-*` leaks, zero `.001` Slotted-Action splits, zero `EXT_texture_webp` on Godot/Unity/UE5, zero `EXT_meshopt_compression` on stock UE5, and zero `KHR_meshopt_compression` on Unity `glTFast 6.2`).
- [ ] **2. Extreme ROM & Seam Stress Gate**: Multi-angle renders across `30°–45°` A-pose bind, `180°` wrist/thigh twist, `120°` shoulder raise, deep squat, and `ARKit 52`/FACS extremes confirm zero candy-wrapper collapse, zero modular split-plane cracks, and `[30–240 sRGB]` / linear `ORM` legality.
- [ ] **3. Engine Import & Retarget/Avatar Gate**: Imported cleanly into Godot 4 (`SkeletonProfileHumanoid` + `RetargetModifier3D`), Unity 6 (`.fbx` `Humanoid` Avatar green T-pose or `glTFast` `Generic`), or UE 5.8 (`Interchange` `SK_` at `100x` cm scale + `IK Retargeter` chain parity / Mannequin preset) with zero bone-axis flips.
- [ ] **4. Timing, Root Motion & Foot-Lock Gate**: Clip durations match `systems_designer` `ms` / fixed-tick tables (`hitbox_open`, `hitbox_close`, `cancel_open`), loop clips (`-loop`) seam cleanly, and contact-phase foot-slide stays `<= 1 cm` under `ACL` (`0.01 cm` error).
- [ ] **5. Secondary Physics & Ragdoll Teleport Gate**: Spring-bone/cloth chains (`KawaiiPhysics`/`SpringBone`/`Chaos Cloth`/`MagicaCloth 2`) hold volume during sprints, reset cleanly on camera cuts (`ResetDynamics`), and recover from ragdoll via Pose-Snapshot + `Inertialization` with `0` T-pose flashes or capsule desync.
- [ ] **6. Quiet Runtime & Provenance Gate**: Active test scene runs with zero import/shader/script warnings, worker-thread CPU/GPU skinning stays inside `technical_artist` frame budgets, and any external base mesh/mocap passes `python scripts/asset_pipeline.py verify`.
- [ ] **7. Pre-Handoff Blender QA & Market-Calibrated Grading Gate**: Run global **`blender-asset-qa`** (`qa_check.py --json`) and pipe output into **`python scripts/grading_rubric.py audit-qa-json <qa.json> --domain realistic_3d_humanoid`** (or `stylized_3d_character`) plus independent cross-family **`python scripts/grading_rubric.py evaluate <grade.json> --require-cross-family`**. Any `< 3.0/10` broken-skin-weights/UV/normal cap or `< 5.0/10` score triggers mandatory **`DISCARD`** + **`$deep-research`** redesign.

- **Modular Character Rigging, VRM 1.0 & Oracles**: `.agents/skills/character-artist/resources/{modular_character.schema.json, eight_view_calibration.schema.json, neck_seam_v1.json, runtime/*}` · `scripts/extract_humanoit_cleanroom.py` + `scripts/humanoit_cleanroom_bridge.mjs` + `scripts/modular_character_guards.py` · `scripts/calibration_diff_oracle.py` + `scripts/parametric_3d_dsl.py` + `scripts/closed_loop_3d_driver.py` · `scripts/skeleton_canonical_56.py` + `scripts/modular_garment_worker.py` + `scripts/modular_hair_worker.py` + `scripts/outline_and_material_baker.py` + `scripts/migrate_garments_to_base.py` · `scripts/vrm1_rig_guards.py` + `scripts/character_studio/{canonical_base_fixture.py, canonical_rig_preset.py, modular_rom_audit.py, adversarial_visual_oracles.py}`.
- **Humanoit v1.1 Rigging & Physics**: [Humanoit v1.1 Clean-Room Rigging & Physics](references/humanoit-v11-cleanroom-rigging.md).
- **Pinned Ecosystem Extensions (`tools/gamedev-ecosystem/manifest.json`)**: `acl` (MIT), `ozz-animation` (MIT), `glTF-Validator` (Apache-2.0), `GameFactory-3A` (Apache-2.0; commercial-safe weights only), `rhubarb-lip-sync` (MIT).
