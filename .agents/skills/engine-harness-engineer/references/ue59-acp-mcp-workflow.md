# Unreal Engine 5.9 ACP External Agents & Expanded Native MCP Playbook

Load on demand only when `--engine unreal` targets **UE 5.9 (released December 10, 2026)** alongside `ue58-live-workflow.md` (which remains valid for UE 5.8 LTS).

## 1. Version-Aware Capability Detection (`scripts/ue_version_guards.py`)
- Run `verify_unreal_project()` (delegating to `scripts/ue_version_guards.py`) before live automation:
  - **`5.8`** -> `SUPPORTED` (`ue58_lts` profile: native `ModelContextProtocol`, 3-plugin scoped toolsets, loopback-only).
  - **`5.9`** -> `SUPPORTED` (`ue59_acp_mcp` profile: opt-in ACP external agents, expanded native Editor MCP, Unreal Insights MCP, World Partition/Data Layers, Input/Navigation tools, Viewport screenshots, MCP Resources, Modular Test Framework).
  - **`< 5.8` or unknown association** -> explicit **`HOLD`** (`supported: false`); never silently fall back to unverified third-party bridges without an archived reliability scorecard.

## 2. ACP (Agent Client Protocol) vs. MCP (Model Context Protocol)
- **ACP** connects external coding agents (Claude Code, Codex, Gemini) into the Unreal Assistant Panel as **explicitly opt-in** interactive collaborators with human tool approvals enabled.
- **MCP** exposes structured Editor tools and read-only **MCP Resources** over `http://127.0.0.1:8000/mcp` (zero built-in auth — strictly `127.0.0.1` loopback-only; hard-fail `DefaultBindAddress=0.0.0.0`).
- **Native Precedence**: Prefer Epic first-party native MCP (`unreal_official`) on UE 5.8/5.9+; treat third-party bridges (`EngineWire`, `mcp-unreal`) as secondary fallbacks gated by comparative reliability scorecards.

## 3. UE 5.9 High-Value Studio Workflows
1. **Unreal Insights MCP Profiling**: Capture CPU/GPU frame-time traces directly during profiling sessions so optimization briefs cite real frame-budget numbers instead of estimates.
2. **World Partition & Data Layers Automation**: Inspect and toggle World Partition cells and Data Layers via scoped toolsets, then verify streaming boundaries and revisit consistency (`Nostos` check) with zero pop-in.
3. **Viewport Screenshots & Independent State Verification**: Capture live viewport images after layout or material mutations (rejecting blank/uniform frames) and verify asset hashes/Output Log (`0` new errors) rather than trusting HTTP 200 alone.
4. **Scoped Toolset Hygiene & MCP Resources**: Read structured MCP Resources for active selection/world context and keep toolsets scoped (`ModelContextProtocol` + `EditorToolset` + single task domain) to avoid ~250k schema bloat.
5. **Commandlet vs. Live Editor Startup**: Epic documents that headless commandlets (`UnrealEditor-Cmd.exe -run=...`) start with a reduced subsystem set compared to the full GUI Editor. Run bulk cooks, Modular Test Framework suites, and `RunUAT.bat` via commandlets/CLI; reserve live MCP/ACP for interactive look-dev and serialized layout edits.

## 4. Mandatory Safety & Recovery Invariants (Unchanged from UE 5.8)
- Commit or shelve VCS before every live session; wrap batch Python edits in `unreal.ScopedEditorTransaction`.
- Run a read-only MCP ping before the first write; serialize writes per asset; **Stop PIE** before structural mutations; never prompt during C++ Live Coding or shader compilation.
- Apply the **Two-Strike Rollback Rule** (revert dirty binary assets after 2 failed attempts) and ban silent workarounds.

## 5. Primary References
- [UE 5.9 Release Notes](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-9-release-notes?application_version=5.9)
- [Unreal MCP in Unreal Editor (5.9)](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor?application_version=5.9)
- [Run External AI Agents in the Unreal Assistant Panel (ACP, 5.9)](https://dev.epicgames.com/documentation/en-us/unreal-engine/run-external-ai-agents-in-the-unreal-assistant-panel-in-unreal-engine?application_version=5.9)
