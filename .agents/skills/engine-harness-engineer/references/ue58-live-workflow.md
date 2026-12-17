# Unreal Engine 5.8 Live MCP & Zero-Bloat Production Playbook

Load on demand only when `--engine unreal` is active. Zero default-context overhead on non-UE targets.

## 1. Epic UE 5.8 MCP Setup & Concurrency (3-Plugin Scoped Standard)
- **Plugins (Edit > Plugins)**: Enable **`Unreal MCP` (`ModelContextProtocol`)** + **`Editor Toolset`** + only the **task-domain toolsets** required (or `All Toolsets` strictly paired with lazy Tool Search: `list_toolsets` -> single-domain `describe_toolset`). Never bulk-describe Niagara (~250k schema) or Materials (2k–26k) outside VFX/Material tasks.
- **Connection & Localhost Security**: Enable **Auto Start Server** (`Edit > Editor Preferences > General > Model Context Protocol`), generate `.mcp.json` at the `.uproject` root via **`ModelContextProtocol.GenerateClientConfig Gemini`** (supports `Gemini`, `ClaudeCode`, `Cursor`, `VSCode`, `Codex`, `All`), or start manually via `ModelContextProtocol.StartServer [port]`. Keep `127.0.0.1` loopback-only (server has zero auth; never set `DefaultBindAddress=0.0.0.0`) and keep opt-in `.agents/plugins/unreal-mcp` `"disabled": true` when the UE Editor is closed (`EngineWire :3000` remains available as UE 5.5–5.7 fallback).
- **Custom Macros (`create-toolset`)**: Wrap multi-step repetitive editor work into coarse-grained project macros following Epic's MIT `EpicGames/unreal-engine-skills-for-claude-code-plugin` (`create-toolset` pattern; note Windows startup hook requires Git Bash/WSL for automatic `.uproject` context note, though MCP tools work either way) and reload via `ModelContextProtocol.RefreshTools`.
- **Concurrency Rule**: Allow parallel read-only queries; **strictly serialize all asset, level, and Blueprint writes per asset**, **Stop PIE before any structural edit**, and never prompt MCP during active C++ Live Coding or background shader compilation.

## 2. Micro Vertical-Slice Ladder (One Subsystem Per Prompt)
Build and commit at every gate in strict order—never mix terrain, lighting, character, and rules in one prompt:
1. **Greybox Level**: Start from Third Person template / Metric Gym (`1.8 m` mannequin height check early), plain materials, wide clear route, visible landmark, PlayerStart verified read-only first -> human playtest walk -> commit.
2. **Rules & State**: Minimal triggers/win/loss/restart (`R`) -> compile Blueprints and read compile results -> test out-of-order & mid-run restart -> commit.
3. **Enemy & Combat (Incremental)**:
   - Enemy AI (`Behavior Tree` + `NavMeshBoundsVolume`) -> patrol/detect/chase/swing -> commit.
   - Health & death/fail state -> HUD + death screen + restart -> commit.
   - Player attack combo + lock-on/dodge (lock-on targets enemy **chest socket/bone**, never head, so camera stays level) -> commit.
4. **Look-Dev & PCG Dressing**: Query project-registered UE agent skills (e.g., City Sample PCG) or have a human seed an empty PCG graph for the agent to extend; **forbid silent workarounds** (never silently spawn hand-placed static meshes if PCG fails); swap greybox in small area batches while capping Nanite density, dynamic lights, and VSM page pressure -> commit.

## 3. Puget Controls-Break & NeoStack Parity Guards
- **Puget Controls-Break Fix (C++ Enhanced Input + Automated Smoke Gate)**:
  - Keep core input bindings in text-diffable C++ (`SetupPlayerInputComponent`, `UEnhancedInputLocalPlayerSubsystem::AddMappingContext`, `"EnhancedInput"` in `*.Build.cs`) and validated `IA_*`/`IMC_*` DataAssets instead of blind Blueprint graph rewiring.
  - Pre-edit: commit VCS + read-only inspect `IMC_*`, `IA_*`, `PlayerController`, `Pawn`, `AutoPossessPlayer`.
  - Post-edit: execute a headless/PIE Input Smoke Test (`IMPLEMENT_SIMPLE_AUTOMATION_TEST` / Functional Test asserting active `IMC_`, bound `IA_*`, valid possession, and non-zero character displacement). After 2 failed attempts, revert to the last clean commit.
- **NeoStack Control & Efficiency Parity**:
  - Replace flat `AllToolsets` context dumps with scoped toolsets + `create-toolset` project macros + progressive `SKILL.md` disclosure.
  - Separate **Stopped-PIE Authoring** from **Read-Only PIE Verification** (Functional Test / C++ Automation input probe + fixed-camera screenshot + Output Log diff + mandatory human PIE feel test), using `unreal.ScopedEditorTransaction` for clean undo and health re-checks if an editor crash triggers HTTP 502.

## 4. Interactive 4-Layer Loop & Final Playthrough Gate
1. **Tool Payload & Compile**: Inspect raw JSON errors (MCP HTTP 200 can embed tool failures) + Blueprint graph/orphan check + compile status.
2. **Viewport & Output Log**: Capture editor viewport screenshot (reject blank/all-white frames) + inspect Output Log (`0` new errors/warnings).
3. **PIE Verification**: Run automated PIE Functional/Automation probes, then **mandatory hands-on human PIE test** (MCP PIE hooks inspect/trigger checks—they cannot feel 3Cs weight, dodge timing, or camera responsiveness).
4. **Headless CLI Regression**: `UnrealEditor-Cmd.exe "<Project>.uproject" -run=Automation RunTests <Suite> -unattended -nop4 -NullRHI`, `-run=pythonscript`, `RunUAT.bat`, and Gauntlet soak runs.
- **Final Playthrough Checklist**: SpringArm camera never clips walls/props; zero foot sliding; zero OOB exits or prop wedges; **strict end-of-loop order (`HP<=0 -> double-death guard -> disable input -> ragdoll -> AI halt -> clean R restart`) works in every win/lose sequence**; busy-spot FPS & VSM pool hold budget; Output Log stays clean.

## 5. UE Asset Sourcing Matrix & Ingestion Gate (Free Tripo Only)

| Source Route | Best For | Studio Policy, Workflow & Shipping Gate |
|---|---|---|
| **Fab Asset Packs** | Modular environments, architecture, fast look-dev | **Tier-3 compiled-game-only (`LicenseRef-Fab-Standard`)**; never scrape Fab or redistribute raw assets. Verify mannequin scale & material slots before batch swaps. |
| **Tripo Free Tier ONLY (`$0`)** | Greybox/prototype character & prop stand-ins | Paid Tripo API (`tripo-3.0`/`tripo-paid`) is **blocked**; use **Free Tripo ONLY**: multi-view input -> `Smart UV` (`<=80,000` tris) *before* texturing -> **`Remove Lighting: On`** -> **`UE5 Mannequin`** humanoid skeleton preset (bypasses retargeting) -> FBX export into a dedicated asset folder, then animation-only FBX import against the existing `SKEL_`. **Legal gate:** Tripo retains IP on Free tier (`ToS §5.2.1` / public models / CC BY 4.0 tension) — prototype/greybox only unless `policy_analyst` clears attribution/legal terms, or swap out before shipping. |
| **Mainlined Option 1 (`pixal3d.cpp` / Blender) or ON-HOLD Option 3** | Shipping-grade stylized/hero props & DCC cleanup | Use `rust_blender` (`rust-blender-mcp --exec guarded`), mainlined Option 1 MIT `pixal3d.cpp` (`TRELLIS.2`/`Pixal3D`, `--webp off`, local or `colab` CLI GPU) + Blender delighting, or M0-approved Option 3 (`Hi3D v3.0`, `Meshy 7.5`, `hy-3d-3.6`). Before placing any imported mesh in a level, inspect **`+X` forward facing**, `1.8 m` mannequin scale, manifold edges, normals, materials, and joints. |

## 6. Windows UE 5.8 CLI & On-Demand Upstream Index
- **Windows Equivalents for macOS `scenario-unreal-*` Refs**: Swap `UnrealEditor.app` -> `UnrealEditor-Cmd.exe` and `RunUAT.sh` -> `RunUAT.bat`.
- **On-Demand External/Upstream References**: `EpicGames/unreal-engine-skills-for-claude-code-plugin` (MIT), plus unvendored Apache-2.0 skills in `tools/gamedev-ecosystem/awesome-gamedev-agent-skills/skills/unreal/` (`unreal-blueprints`, `unreal-behavior-trees`, `unreal-enhanced-input`).
