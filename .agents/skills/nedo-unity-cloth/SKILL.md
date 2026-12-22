---
name: nedo-unity-cloth
description: Use for NeDO Unity 6 cloth simulation, Dressmaker garment solver prototypes, NedoWeightsV1 validation, GPU compute shader tests, or FastSpringBone fallback evaluation.
---

# NeDO Unity cloth

Use this Apache-2.0 research prototype in a separate authoring workspace. Keep the game’s existing spring-bone baseline until target hardware, thermal budgets and fallback behavior have been tested. Never place this package or its tools in game, product or Unity Assets.

## Raw Starting Material

Start with the pinned Unity project, model weights and converter in [the archive](resources/nedo.zip). Record the garment, target GPU and frame budget before testing.

## Restore offline

From this skill directory, use Python 3.10+ with a new directory under an existing trusted parent. Prefer a short absolute path outside the studio checkout. For example, from PowerShell run

```powershell
$dest = Join-Path $env:TEMP "nedo-prototype"
python -B scripts/materialize.py "$dest"
if ($LASTEXITCODE -ne 0) { throw "NeDO verification or extraction failed" }
Push-Location $dest
try {
    python -B -m unittest discover -s tools/tests
    if ($LASTEXITCODE -ne 0) { throw "Converter tests failed" }
    python -B tools/convert_nedo_weights.py --verify unity/Assets/NedoCloth/Resources/nedo_weights_v1.bytes
    if ($LASTEXITCODE -ne 0) { throw "Invalid weights" }
} finally { Pop-Location }
```

Stop on a digest error. Restore the reviewed skill from version control. For an existing or partial destination, choose a fresh name. The materializer verifies the pinned manifest, ZIP, full inventory, individual file hashes and attribution before creating the directory. It never runs the converter or Unity.

## Unprompted Expert Practices

- Read the restored README for solver design. Its repository maintenance commands and original absolute paths refer to the source checkout. The restored shaders live in `unity/Assets/NedoCloth/Resources/Shaders/`.
- Expect 113,574 parameters, flags 1 and 454,360 bytes. For experiments use approved local safetensors and convert into a separate file. Never fetch or deserialize pickle checkpoints, copy GPL wrappers or overwrite the baseline weights.
- For offline CUDA-Graph NeDO authoring inspired by Humanoit v1.1 (`garment_cuda.py`), decouple completely from GPL-3.0 `nedo_sim` (`nedo-blender`): build CSR adjacency with `build_csr_adjacency_with_self_loops()` and gate every run via `validate_cleanroom_cuda_graph_config()` in `scripts/modular_cloth_motion.py` (enforcing FP32 `float32_matmul_precision == "highest"`, exact 3 graphs `("forces", "initial", "recording")`, Apache-2.0/MIT weights, and zero GPL tokens), and audit dynamic sequences with `swept_folds()`.
- Open the restored `unity` project in Unity 6000.3.29f1 with URP 17.3.0. Run EditMode tests with graphics enabled. Inspect compute shader compilation, garment collisions, teleport resets and low-tier fallback before proposing runtime changes. Unity requires separate editor and package availability. Offline Python checks do not test GPU execution.

## External Ground-Truth Oracles

The archive preserves 78 Git blobs from [nedo-unity-cloth](https://github.com/Nick-Robi/nedo-unity-cloth/tree/36dc16fef9c55b35ce5e59367e12b9b5c24fdfe0), including every tracked Unity file and all 28 metadata files. Retain [LICENSE](resources/LICENSE) and [NOTICE](resources/NOTICE) with copies. Repository automation, agent instructions and repository-only linters stay in the original checkout.

Run `python -B scripts/test_materialize.py -v` for offline integrity and converter tests. To reproduce the stored ZIP and [manifest](resources/manifest.json), run `python -B scripts/rebuild.py SOURCE_REPO FRESH_OUTPUT` against a local Git clone containing the pinned commit. Compare all four output files byte for byte with `resources/`. The rebuild reads Git objects directly, ignoring local edits and checkout line endings.
