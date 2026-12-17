# NVIDIA Node Cloth, Realistic Clothing & Current Hair Physics Pipeline (Blender 5.2+ -> Engines)

> **Boundary Policy (`never_ship_in_game: true`)**: Every Blender physics add-on (`ac9_cloth_sim`, `newton-blender` GPL client, `ppf-contact-solver` GPL client, and optional paid tools) executes strictly offline outside `game/`. Export clean retopologized meshes, baked textures/normal maps, and deform-only rigs with engine-native secondary physics.

---

## 1. Architectural Rule: Separate Base Characters, Garments & Hair

Keep base character bodies (`30°–45°` A-pose manifold body, `ARKit 52`/FACS face topology, canonical deform skeleton) **strictly decoupled** from modular clothing and hairstyles:
1. Never merge garment or hair topology into the base character mesh or mutate base character bone transforms for an outfit.
2. Simulate and drape garments/hair against a read-only body collider copy (`Deforming=True` on `Collider` modifiers or closed collider shells).
3. Retopologize draped high-res meshes (`QRemeshify` / `blender-retopology-uv`) to target quad budgets with 3-loop joint spans (`>= 1.5 mm` outward BVH clearance), propagate body customization shape keys (`Surface Deform` baked to shape keys, then removed), define body-culling masks (`Hidden_<garment>`), and skin onto a separate garment/hair armature matching the canonical deform hierarchy + secondary spring bones (`Skirt_*`, `Cape_*`, `Ribbon_*`, `Hair_*`, with explicit `*_Tip` leaf transforms — never `*_end`).

---

## 2. Solver Decision Matrix (When & How to Use Each)

| Scenario | Recommended Tool / Submodule | Core Solver & Backend | Key Strengths & Known Limits |
|---|---|---|---|
| **2D Pattern Sewing -> 3D Garment Draping** | **`AC9 Cloth Sim`** (`tools/3d-pipeline/ac9_cloth_sim`, `GPL-3.0-or-later`) | **NVIDIA Newton (VBD)** + **NVIDIA Warp** (`newton-1.6.0`, `warp_lang-1.17.0`) | Blender 5.2+ Win64 NVIDIA RTX extension (`blender --command extension install-file -r user_default -e ac9_cloth_sim-0.6.0-full.zip`). Imports `BOM.xml`, `DXF` (`GarmentCode` outputs), or UV-seamed meshes; drapes seams onto avatars on RTX GPUs. Alpha UI/schema caveats: always export clean retopologized meshes rather than pinning `.blend` add-on data long-term. |
| **Stacked Multi-Layer Garments & Pose Drapes** | **`newton-blender`** (`tools/3d-pipeline/newton-blender`, `Apache-2.0` worker / `GPL-3.0-or-later` add-on) | **NVIDIA NeDO** (`zhojyu/nedo`, learned implicit Euler) + **Newton VBD** | Runs CUDA (`triton-windows` or WSL2) or Apple Metal (`NeDO-Metal`) in an external worker and writes non-destructive `.pc2` Mesh Cache modifiers (`Solidify`/`Subdivision` preserved). Best for stacked multi-layer coats, aprons, and dresses without layer clipping. Requires closed colliders (`Make Collider` for rigid props). |
| **Strain-Limited Couture & Colliding Braids/Rods** | **ZOZO `ppf-contact-solver`** (`tools/3d-pipeline/ppf-contact-solver`, `Apache-2.0` core / `GPL-3.0-or-later` add-on + MCP) | **SIGGRAPH Asia 2024 GPU FEM Contact Solver** (CUDA 12.8 / ROCm / Metal / CPU) | Guarantees 100% penetration-free, strictly strain-limited (non-rubbery) contact across cloth shells, **elastic hair/braid rods**, solids, and deformable armature colliders, with built-in MCP server endpoints. |
| **Procedural Node Cloth & Hair Motion** | **Blender 5.2+ Native `Cloth Dynamics (Experimental)` & `Hair Dynamics`** (`geometry_nodes_dynamics_assets.blend`) | **XPBD Solver** & **Cosserat Elastic Rods** (`Rod Stretch/Shear`, `Rod Bend/Twist`) | Bundled natively in Blender 5.2+. `sim_setup.py --gn-cloth` / `--gn-hair` wires `Effectors Collection`, `Collider` (`Deforming=True`), `Pin Group`, `Bendiness`, `Root Bendiness`, `Surface Collision`, `Tearing`, and `Custom Force`. **5.2.3 Limit**: lacks native self-collision and built-in wind (build a `Custom Force` node). |
| **Optional Commercial Upgrades** *(Owner Approval Only)* | `Flo-Dynamics` (NVIDIA Warp unified node graph), `Newtons Lab` (Newton 1.6 + Warp 1.16, 19 fabrics, 7 tags), `HairFlow`, `BGEN Hair` | Commercial CUDA / Warp / Sim-Node extensions | Documented options only — never purchase, enable, or vendor without explicit M0 owner budget and license approval. |

---

## 3. Current Hair Physics Authoring -> Engine Runtime

1. **Authoring in Blender 5.2+**:
   - Groom curves with `procedural_hair_node_assets.blend` (`Generate`, `Interpolate`, `Clump`, `Curl`, `Braid Hair Curves`, `Displace`, `Shrinkwrap`, `Noise`, `Set Hair Curve Profile`) and attach Blender 5.2+ **`Hair Dynamics`** (`sim_setup.py --gn-hair Hair --colliders Head Torso --set Bendiness=0.5 Root\ Bendiness=0.2 --bake`).
   - Enable `Surface Collision=True` and `Deforming=True` on both `Hair Dynamics` and collider `Collider` modifiers so animated heads/shoulders push hair strands cleanly.
   - Because Blender 5.2.3 `Hair Dynamics` lacks curve-to-curve self-collision, simulate thick interlocking braids or ribbon bundles in **`ppf-contact-solver`** Rods (and consult NVIDIA's ADMM Discrete Elastic Rods [DER] GPU methods for dense strand friction).
   - For quick stylized bone-chain spring previews in Blender, MIT `Wiggle 2` can preview motion before baking or stripping helper constraints.
2. **Engine Runtime Handoff**:
   - **Unity 6**: Drive separate garment/hair chains via **UniVRM `v0.131.4` Burst `FastSpringBone`** (`VRMC_springBone-1.0`, `1/60s` fixed substep, `ResetDynamics()` on camera cuts) or M0-licensed **`MagicaCloth 2`**.
   - **Unreal Engine 5.8**: Export `.abc`/USD curves for **UE5 Groom + Niagara Hair**, export 2D/3D cloth assets into **`Chaos Cloth` Dataflow Panel Cloth Editor** (`ML Cloth`), or drive stylized bone chains with **`KawaiiPhysics`**.
   - **Godot 4.7+**: Drive bone chains via native **`SpringBoneSimulator3D`** (`hips`/`chest` center) and **`PhysicalBoneSimulator3D`** on uncompressed `.glb` exports.
   - **Web / Three.js**: Bake resting/looped cloth drapes and hair cards into clean `.glb` optimized via `gltfpack -cc -kn -km -ke`.
