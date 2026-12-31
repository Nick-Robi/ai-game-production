# Build, CI/CD, and release operations

## Directory map

All game code, scripts, assets, workspaces, and runtime artifacts live strictly inside `game/` as a self-contained root, keeping studio governance files cleanly isolated at the repository root:

| Path | Contents |
|---|---|
| `game/` | Self-contained game root (Godot 4.7 / Unity 6 / UE5 / Web [Three.js + TypeScript + Vite] / Custom Self-Made Engine project, simulation source, headless tests, and platform build configs). |
| `game/assets/` | Editable art, 2D/3D, audio, and engine assets (`game/assets/original/` for first-party studio art; `game/public/assets/` for Web/Vite; `game/unity/Assets/ThirdParty/` for Unity 6; `game/unreal/Content/ThirdParty/` for UE5; track large binaries via Git LFS or Perforce Helix Core). |
| `game/artifacts/` | Generated builds, local saves, profiling captures, and render test outputs (gitignored). |
| `scripts/` | Studio governance, production CLIs, the Node 24 comment linter and test suites. See `wiki/SCRIPTS_AND_FUNCTIONS.md` for the current inventory. |
| `studio/`, `.agents/`, `.gemini/` | Studio operational specs, roster, workboard, skills, agent profiles, and `.gemini/settings.json` local MCP configs at repository root. |
| `tools/` | Pinned authoring-only 3D DCC stack (`tools/3d-pipeline/manifest.json`) and game-dev ecosystem submodules (`tools/gamedev-ecosystem/manifest.json`), strictly outside `game/` and `product/`. |
| `GEMINI.md`, `PRODUCTION.md`, `handoff.md`, `.github/workflows/` | Studio invariants, production plan, active handoffs and GitHub Actions workflows. |

## Trunk-based development, pushes, and merges

- Submit short-lived feature branches by pull request to `staging`. Protect `staging`, `main` and `release/*`. Require passing checks before merging. Use cherry-picks for `release/x.y` stabilization branches. The project owner approves merges into `main`, release tags (`v*`), store submissions and public rollouts.
- `ci_expert` owns GitHub Actions in this repository. `engine_harness_engineer` owns headless engine builds and tests. `release_engineer` owns reproducible builds, delta patches, symbols, device profiling and rollback drills.
- `qa_lead` and `autonomous_qa_engineer` replay checks. `security_engineer` audits runners, provenance, secrets and model weights. Use audience-bound OIDC tokens for signing and cloud jobs. Keep release and publish jobs non-interruptible.
- `telemetry_analyst` monitors rollout health. `publishing_strategist` and `cinematics_trailer_director` coordinate demos, Next Fest and storefront windows. `game_director` routes failures.

## CI governance and local replay

GitHub Actions runs `.github/workflows/studio-ci.yml` on pushes to `main`, pull requests targeting `main` or `staging`, merge queue checks and manual dispatch. Each workflow cancels superseded runs for the same ref. Set `retention-days: 3` on any artifact upload.

| Job | Runner and gate | Timeout |
|---|---|---|
| `validate-linux` | `CI_LINUX_RUNNER` or `ubuntu-latest` for C++17, Node 24 and the full Python 3.12 suite | 60 min |
| `validate-windows` | `CI_WINDOWS_RUNNER` or `windows-latest`. Run only with the variable configured or on `main` or `release/**` refs, including manual dispatch. | 90 min |
| `verify-model-efficiency` and `studio-curator-audit` | `CI_LINUX_RUNNER` or `ubuntu-slim`, weekly and on demand | 10 and 15 min respectively |
| `verify-changes` | `CI_LINUX_RUNNER` or `ubuntu-slim` for pushes to `main`, PRs to `main` or `staging` and merge queue checks | 10 min |

Runner variables contain JSON labels or label arrays for `fromJSON`. Workflow permissions are read-only. Checkout retains credentials only for the Linux pull request job so the base branch can be fetched in private repositories. Keep action SHAs and release tags aligned with `scripts/test_studio_ci_contract.py`. Leave automatic dependency caching off. The rehab kit maintains `verify-changes.yml` separately.

The `agent-write-scope` pre-commit hook checks staged paths when a role is assigned. Metadata, vocabulary, CI and tool checks run for matching paths in `.pre-commit-config.yaml`. The lint and comment hooks check staged files.

Run these local checks from the repository root with Python 3.12 and Node 24. Each native command has its own step on Windows so an earlier failure cannot be masked by a later success.

```bash
actionlint -no-color
python -m unittest scripts.test_tool_references scripts.test_studio_ci_contract scripts.test_agent_scope.HookContracts -v
python scripts/check_repository.py
python scripts/sync_terminology.py --check
python scripts/done_contract.py ci-check
python scripts/wiki_sync.py index --check
python scripts/model_efficiency.py audit
python scripts/model_efficiency.py sync-agents --check
python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
python scripts/studio_orchestrator.py audit-roster --format json
python scripts/studio_orchestrator.py audit-pipelines --format json
python scripts/grading_rubric.py anchors --format json
python scripts/studio_curator.py check
python scripts/shader_vfx_pipeline.py toolkit-audit
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
python scripts/studio_benchmark.py --strict
python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json
node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs
node scripts/comment_rules.ts --strict .
node --test scripts/test_*.mjs
python -m unittest discover -s scripts -p "test_*.py" --durations 15
```

The Linux job also runs the C++17 telemetry harness embedded in `studio-ci.yml` with `g++ -std=c++17 -Wall -Wextra -Werror` and validates its event file with `scripts/telemetry_pipeline.py validate`. The Node glob includes both Humanoit bridges. Their four standalone cases run without a source checkout. Seven more cases use a local checkout when available.

To replay the pull request check, set `BASE_REF` to the target branch, then run both commands in a POSIX shell. A failed fetch or missing merge base stops the check.

```bash
sh scripts/ci_fetch_target_branch.sh "$BASE_REF"
node scripts/comment_rules.ts --diff "origin/$BASE_REF" --why-only
```

This checkout has no `.gitlab-ci.yml`. For projects that enable GitLab CI/CD, mirror the validation gates in the project's `.gitlab-ci.yml` and validate it with `glab ci lint --dry-run --include-jobs`. When a game is bootstrapped, add its headless simulation, bot, accessibility, compliance and packaging checks in the project pipeline.

## Immutable promotion tracks & post-engine release pipeline

Promote the **exact checksummed binary** across tracks (**`dev -> internal -> closed-beta -> cert/rc -> live [1% -> 5% -> 25% -> 100%]`**, plus dedicated `demo` / `Next Fest` depots) without recompiling between QA sign-off and live release:

| Stage | Runner boundary, toolchain, and acceptance gate |
|---|---|
| Validate & Test | Ephemeral autoscaled runners (`interruptible: true`, `needs: []`): repo governance (`check_repository.py`), SAST/SCA/secret scan, headless unit/property simulation tests, `rig_pipeline.py`, `asset_pipeline.py`, `visual_pipeline.py`, `voice_audio_pipeline.py`, `shader_vfx_pipeline.py`, `narrative_l10n_pipeline.py`, `economy_systems_harness.py`, `telemetry_pipeline.py`, `engine_qa_pipeline.py`, and autonomous bot self-tests on synthetic fixtures. |
| Package, Align & Symbolicate | Hermetic pinned toolchains (`/Brepro`, `-ffile-prefix-map`, `SOURCE_DATE_EPOCH`; Android NDK `r27/r28+` with **`16 KB` ELF `.so` page alignment** verified via `release_compliance_pipeline.py audit-elf-alignment` and `scripts/mobile_release_pipeline.py audit-android-bundle`, plus Apple Xcode 26 `PrivacyInfo.xcprivacy` verified via `scripts/mobile_release_pipeline.py audit-ios-privacy` and `audit-mobile-project`). Align archives for delta patching (**SteamPipe `1 MB` [`1,048,576 B`] uncompressed/unencrypted chunk boundaries** verified via **`release_compliance_pipeline.py audit-steampipe <config.json>`** + deterministic cook order, `butler` wharf deltas, Play Asset Delivery `.aab`, `.pkg`/`.msixvc`/`.nsp`), and run **`release_compliance_pipeline.py audit-sbom <sbom.json> --target console`** to hard-block un-exempted console **`LGPL` `STATIC_LINK`** / `GPL` copyleft dependencies before mastering. Strip and upload `.pdb`/`SymStore`, `.dSYM`, Breakpad `.sym`, and R8/IL2CPP mappings to **Sentry / Backtrace** with **SLSA Level 2/3** attestations. |
| Verify, Profile & Pre-Cert | `qa_lead`, `autonomous_qa_engineer`, `policy_analyst`, and `release_engineer` execute clean-install, `N-1 -> N` save migration, TRC/XR/Lotcheck/Steam Deck (`1280x800`) pre-cert sweeps, `8h+` bot soak, `release_compliance_pipeline.py` (SBOM + Steam Jan 2026 AI + EU AI Act Art. 50 + USCO ledger), `scripts/mobile_release_pipeline.py` (`audit-mobile-storefront`, `audit-mobile-soak`), and `15–30 min` physical min-spec `PresentMon` (`1%`/`0.1% low` FPS, `0` PSO hitches `> 33.3 ms`) and thermal traces. |
| Sign & Publish | Manual `interruptible: false` jobs on protected release tags running on isolated signing runners (`Fastlane`, `steamcmd`, `butler`, HSM/Cosign signing). Owner approves release + `policy_analyst`/IARC evidence before publication. |
| Canary, Guardrails & Rollback | Step staged rollouts (`1% -> 5% -> 25% -> 100%`) gated on crash-free sessions (`>= 99.5%`), **Android Vitals** (`< 1.09%` crash, `< 0.47%` ANR), and `telemetry_analyst` economy/gameplay circuit-breakers. Maintain remote feature flags, `min_supported_client_version` gates, and kill switches; rehearse rollout pause, server rollback, and **save-compatible `N -> N-1` client rollback drills** prior to launch. |

## Per-project manual tooling & license acquisition gates

> **Template rule:** No commercial, proprietary SDK, or gated-model licenses are pre-acquired in this template repository. Acquire licenses and run the manual steps below **only for an individual game project that opts into that tool**, and log sign-off at `M0` in `PRODUCTION.md` (`policy_analyst` + `release_engineer`). Machine-readable checklist also lives in `tools/gamedev-ecosystem/manifest.json` (`manual_setup_and_license_actions`).

| Tool / integration | When a project needs it | Required manual setup / per-project license acquisition |
|---|---|---|
| **Git submodules (`tools/*`)** | Every fresh clone or linked worktree using local pinned tools | `.gitmodules` sets `update = none` across all 73 entries (`20` in `tools/3d-pipeline/` + `53` in `tools/gamedev-ecosystem/`) so linked worktrees stay fast by default. Hydrate explicitly with `$env:GIT_LFS_SKIP_SMUDGE='1'` (or `GIT_LFS_SKIP_SMUDGE=1`) and `git -c core.longpaths=true submodule update --init --checkout --depth 1 --jobs 8` (see `wiki/TOOLS_AND_MCP.md` for Windows `MAX_PATH`, LFS, and worktree caveats). |
| **Option 1 AI authoring** | Local 3D work, approved AI Studio calls and optional `colab` jobs | Install `@el4cteo/rust-blender-mcp@0.6.0` in an isolated authoring environment. Put its executable first on `PATH`, run `rust-blender-mcp install` and `rust-blender-mcp doctor`, then launch `rust-blender-mcp --exec guarded`. Keep `pixal3d.cpp` SV (`TRELLIS.2-4B`) and MV (`Pixal3D`) weights in separate GGUF folders. Use `--webp off` and respect the Meta `DINOv3 §1(b)(v)` firearms/military bar. For approved AI Studio calls use only the dedicated project's restricted `GEMINI_API_KEY`. Stop if unavailable. Never switch credentials, use Vertex AI or change billing. Verify `colab` CLI (`colab-operator`) separately for Linux CUDA jobs. |
| **Option 3 ON-HOLD Paid 3D APIs (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub)** | Only after owner M0 budget sign-off & browser ToS check | **Remain `"disabled": true` / unconfigured by default:** (1) **Hi3D v3.0** (`.agents/plugins/hi3d-mcp`) requires reading `hi3d.ai/terms` §4.3 + API key; (2) **Meshy 7.5 Pro** (`.agents/plugins/meshy-mcp`) requires paid Pro/API ownership (`meshy.ai/terms-of-use`; free tier CC-BY-4.0 blocked) + `MESHY_API_KEY`; (3) **Tencent Hunyuan3D 3.6 (`hy-3d-3.6`)** requires Tencent Cloud International TokenHub ToS & DPSA, `TENCENT_TOKENHUB_API_KEY`, and `python scripts/hunyuan3d_pipeline.py preflight --model hy-3d-3.6`. *(Removed legacy `Hunyuan3D-2` submodule.)* |
| **Unreal Engine official MCP** | UE 5.8 and 5.9 projects opting into `.agents/plugins/unreal-mcp` | Install the engine under the Unreal Engine EULA. Enable `Unreal MCP` (`ModelContextProtocol`), `Editor Toolset` and only the task's domain toolsets. Restart the editor and use `ModelContextProtocol.StartServer` or enable **Auto Start Server**. Keep `unreal_official` on `http://127.0.0.1:8000/mcp`. Generate the client configuration with `ModelContextProtocol.GenerateClientConfig Gemini`. |
| **EngineWire (`ChiR24/Unreal_mcp`)** (`tools/gamedev-ecosystem/Unreal_mcp`) | UE 5.5–5.7 projects opting into the `.agents/plugins/unreal-mcp` fallback | `unreal` uses `unreal-engine-mcp-server@0.6.0` (MIT). Install the companion **EngineWire** Editor plugin from Fab (`https://www.fab.com/listings/9407137f-14b3-44a8-af0e-e9c6a9c9f6fc`) or GitHub Releases, enable **Native MCP Server** in **Edit > Project Settings > Plugins > EngineWire > Native MCP**, and export `UE_PROJECT_PATH` in the shell environment. |
| **GodotSteam** (`tools/gamedev-ecosystem/godotsteam`) | Godot 4 projects shipping on Steam | Wrapper is MIT (Codeberg). Sign in to the **Steamworks Partner Portal**, accept Valve's Steamworks SDK Access Agreement for the specific project, and manually download the proprietary Steamworks SDK zip. Never commit Valve SDK redistributables into a public repo. |
| **Unity CI (`game-ci/unity-builder`)** (`tools/gamedev-ecosystem/unity-builder`) | Unity 6 projects building headless in CI | For v6.0.1, pin the MIT action by commit and set `containerRegistryImageVersion` or a pinned `customImage` to avoid CLI defaults. Unity Editor in CI requires a per-project Unity license (Personal/Pro/Enterprise). Activate the license and store `UNITY_LICENSE` (or `UNITY_SERIAL`, `UNITY_EMAIL`, `UNITY_PASSWORD`) exclusively in encrypted CI secrets. |
| **AltTester (`AltTester-Unity-SDK`)** (`tools/gamedev-ecosystem/AltTester-Unity-SDK`) | Unity projects adding UI object-tree automation | **AltTester Lite** is free `GPL-3.0` (1 connection): strictly guard instrumentation behind `#if ALT_TESTER && DEVELOPMENT_BUILD` and verify Release builds strip all AltTester DLLs/symbols so GPL never contaminates shipping binaries. Acquire **AltTester Pro** (`https://alttester.com/`) per project only if multi-connection CI, Unreal SDK, or non-GPL terms are required. |
| **Playwright MCP & Web Testing** (`tools/gamedev-ecosystem/playwright-mcp`) | Three.js/WebGL2/WebGPU builds or web portal QA | For `@playwright/mcp@0.0.88` (Apache-2.0), run `npx playwright@1.67.0-alpha-2026-12-17 install chromium` once per workstation or runner image. This matches the bridge's Playwright dependency. |
| **QRemeshify** (`tools/3d-pipeline/QRemeshify`) | Blender 5.2 projects running local QuadWild remeshing | Authoring-only `GPL-3.0`. Install platform native QuadWild Bi-MDF binaries (`lib_quadwild.dll/.so/.dylib`) from official GitHub Releases (not bundled in the source submodule). |
| **Godot AI (`hi-godot/godot-ai`)** (`tools/gamedev-ecosystem/godot-ai`) | Godot 4.7+ projects using opt-in `.agents/plugins/godot-mcp` `godot_ai` live editor MCP | MIT. Install `addons/godot_ai/` from AssetLib or GitHub Releases, connect via `uvx --from tools/gamedev-ecosystem/godot-ai godot-ai attach --disable-telemetry` (`GODOT_AI_DISABLE_TELEMETRY=true`), keep vision routing disabled for unreleased art, and exclude `addons/godot_ai` from shipping exports. |
| **Unity-MCP (`IvanMurzak/Unity-MCP`)** (`tools/gamedev-ecosystem/Unity-MCP`) | Unity 2022.3 / Unity 6 projects opting into RQL & Roslyn MCP alongside `.agents/plugins/unity-mcp` (`mcpforunityserver==10.3.0`, `DISABLE_TELEMETRY=true`) | Apache-2.0. Install `com.ivanmurzak.unity.mcp` from the pinned Unity-MCP checkout via Package Manager, switch from Cloud (`https://ai-game.dev/mcp`) to **Local (`Custom`)** mode on `127.0.0.1` (`.agents/plugins/unity-rql-local`) for proprietary projects, and strip `UNITY_MCP_RUNTIME` from shipping builds. |
| **Scenario Agent Skills (`scenario-labs/skills`)** (`tools/gamedev-ecosystem/scenario-labs-skills`) | Projects invoking Scenario cloud MCP asset workflows (`skills/dcc/` & `skills/game-engines/` work offline) | Scenario MCP (`https://mcp.scenario.com`) requires M0 owner budget and model license approval with a per-project paid account. Enable `gamedev-scenario-api` only with `--confirm-m0-paid-api` after approval. The skills are MIT. Audit per-model commercial licensing against `GEMINI.md` red-lists, log provenance, and never commit API keys or signed URLs. |
| **GameFactory-3A (`OpenDCAI/GameFactory-3A`)** (`tools/gamedev-ecosystem/GameFactory-3A`) | `HOLD_PRE_REDESIGN`. Keep isolated from production harnesses. | Apache-2.0 framework (zero committed weights). Restrict shipping generation strictly to commercial-safe `.safetensors` weights (e.g. MIT `TRELLIS.2`, Apache-2.0 `Qwen3-TTS`) or approved indemnified APIs; hard-block non-commercial/restricted upstream wrappers (`WooshDFlowModel` CC-BY-NC, `RMBGModel` BRIA RMBG-1.4 / `trust_remote_code=True`, `SDXLTurboModel`, `WorldPlayModel`). |
| **Terrain3D (`TokisanGames/Terrain3D`)** (`tools/gamedev-ecosystem/Terrain3D`) | Godot 4 projects needing 3D terrain sculpting, foliage LODs, and heightmap imports | MIT C++ GDExtension. Install prebuilt release binaries into `game/addons/terrain_3d/` (outside the submodule) and retain the MIT notice in `THIRD_PARTY_NOTICES`. |
| **Mobile SDKs, Signing & Device QA (`Android` / `iOS`)** | Mobile projects initialized with `python scripts/game_bootstrap.py init-game --mobile` | Not pre-installed in this template repo. Per project/CI runner install: **Android** (`JDK 17`, Android SDK `API 36+`, NDK `r28+`, `adb`, `apksigner`, `bundletool`, `apkanalyzer`, `llvm-readelf`, `gradle`; release keystores via CI secrets only), **iOS** on macOS (`Xcode 26+` / iOS 26 SDK, `xcodebuild`, `xcrun`, Fastlane `match`/`gym`/`pilot`/`supply`, Apple Developer account/provisioning), and optional `cap` (Capacitor) / `maestro` / Firebase Test Lab. Verify host readiness with `python scripts/mobile_release_pipeline.py doctor`; before shipping, provision App Store Connect & Google Play Console accounts (sandbox IAP/restore), run `15–30 min` physical min-spec thermal/frame soaks (`python scripts/mobile_release_pipeline.py audit-mobile-soak`), and confirm engine mobile hotfix deltas (`Godot 4.7`, `UE 5.8`, `Capacitor 8` plugins) and regional store fee tiers (EU DMA / Japan MSCA) at `M0`/`M6`. |
| **Optional paid alternatives** | Only if a project owner explicitly prefers them | Not required (`Pixelorama` MIT replaces Aseprite; UE 5.8 Official MCP + MIT `Unreal_mcp` replace Flopperam/Aura `tryaura.dev`). Acquire individual seats/subscriptions per project only if explicitly chosen. |
