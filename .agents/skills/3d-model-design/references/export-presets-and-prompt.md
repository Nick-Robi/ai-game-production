# Export Presets & Gemini Dispatch Template

Companion reference for [3d-model-design](../SKILL.md). Keep engine-specific `gltfpack` v1.3 flags and reusable prompt templates here so `SKILL.md` stays within the 24,000-byte new-project inheritance budget.

## Per-Engine `gltfpack` v1.3 Presets

Run `gltfpack` (`zeux/meshoptimizer`, MIT, statically compiling Basis Universal KTX2 `-tc`/`-tu` and `libwebp` `-tw`) only after decoding Draco inputs via `npx @gltf-transform/cli copy`, passing `-kn -km -ke` on rigged/scripted/metadata assets, splitting texture compression with `-tu normal,attrib -tc color`, building LODs with `-si R -se 0.02 -slb` (or `-sp`), and emitting QA telemetry with `-r report.json`:

- **Three.js r187 / Web**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib -tl 2048` (`-cz` works in r187; prefer KTX2 over `-tw` WebP for WebGPU/WebGL2 VRAM; requires `GLTFLoader.setMeshoptDecoder(MeshoptDecoder)` + `KTX2Loader`).
- **Unity 6 + `com.unity.cloud.gltfast` (6.2.0)**: `EXT_meshopt_compression` ONLY (**NEVER** `-cz` / `-ce khr`, **NO** `-tw` WebP); requires `com.unity.meshopt.decompress` (`MESHOPT`) for `-c`/`-cc` and `com.unity.cloud.ktx` (`KTX_UNITY`) for `-tc`/`-tu` (otherwise `-kn -km -ke` quantization-only or `-noq -kn -km -ke`). **NEVER run `gltfpack` on `.vrm` / UniVRM avatars** (strips `VRM`/`VRMC_vrm` extensions).
- **Godot 4**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (core `GLTFDocument` lacks native meshopt and required quantization, and rejects `EXT_texture_webp`).
- **Unreal Engine 5 (5.3+)**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (max compatibility; omit `-c`/`-cc` for quantization only since native Interchange lacks meshopt unless third-party glTFRuntime is installed, and rejects `EXT_texture_webp`).
- **Custom (`C++/Rust/wgpu/SDL3`)**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib` when linking `meshoptimizer`/`libktx`, or `-noq -kn -km -ke` with `ozz-animation` / `ACL` + `JoltPhysics` convex hulls.

## Reusable Gemini Dispatch Prompt Template

```text
SPEEDRUN CLEAR — Blender -> Godot. Echo this brief before modeling.

Prop: <Asset_ID, e.g., Crate_SciFi_01> for <Godot 4 / target engine> (<gameplay role + collision need>).
Size <W x D x H> m; <= <N> tris; <PBR [30-240 sRGB] / ORM & subject-derived palette anchored to reference frame>.
Origin <bottom center / hinge>; apply loc/rot/scale; no lights/cameras in export set.
Export SELECTION as GLB (+Y up) to game/assets/models/<Asset_ID>.glb and pass npx @gltf-transform/cli validate with 0 errors.

Capture multi-angle solid+wireframe in Blender; report exact tris and meter bounds.
In Godot: confirm import, instance into the active gameplay scene,
attach <Box/primitive/convex or -convcolonly> collision as appropriate, run the project, read debug output,
and fix any import/runtime errors. Record provenance in THIRD_PARTY_NOTICES if external assets were used.

Do not stop at Blender. CLEAR = validated GLB + instanced node + collision + quiet run.
```
