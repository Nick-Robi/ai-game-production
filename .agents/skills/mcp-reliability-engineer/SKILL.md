---
name: mcp-reliability-engineer
description: Registry governance, 8-stage conformance scorecards, claim verification, and history tracking for studio MCP engine bridges (`studio/mcp_registry.json`, `scripts/mcp_reliability.py`). Use when auditing MCP server precedence, verifying live handshake/write/reconnect behavior, enforcing loopback and cooldown gates, or triaging upstream MCP upgrades. Not for authoring MCP servers (`mcp-builder`) or skill evals (`skill-creator`).
---

# MCP Reliability & Bridge Conformance Engineering

## Scope
- Shared studio workflow owned by `engine_harness_engineer`, co-owned by `ci_expert` and `studio_curator`, with independent review by `qa_lead` and `security_engineer`.
- Governs `studio/mcp_registry.json` as the single registry of all studio MCP server identities, vendor splits, fallback precedence, pinned versions, SPDX licenses, loopback rules, and conformance scorecard state across `.gemini/settings.json` and `.agents/plugins/*/mcp_config.json`.
- Keeps production bridges fail-closed: unverified, paid on-hold (`HOLD_M0_OWNER_APPROVAL`), or pre-redesign (`HOLD_PRE_REDESIGN`) servers cannot claim production readiness.

## Raw Starting Material
- Start from `.gemini/settings.json`, all `.agents/plugins/*/mcp_config.json` bundles, `studio/mcp_registry.json`, `studio/research_ledger.json`, `tools/gamedev-ecosystem/manifest.json`, and `tools/3d-pipeline/manifest.json` (recording exact upstream URL, SPDX license, pinned version or commit SHA, transport, endpoint, and required tool schemas).
- Treat every live check against disposable temporary fixtures rather than production `game/` scenes, and keep `last_verified_scorecard` as `null` until an actual 8-stage run produces recorded evidence.
- Never promote an unpinned release, non-loopback endpoint, cloud-relay default, or upstream tag inside its maturity cooldown to `ACTIVE` production status.

## Unprompted Expert Practices
- **8-Stage Conformance Scorecards**: Validate every bridge in order across `cold_handshake`, `tool_discovery`, `readonly_inspect`, `fixture_write`, `independent_verify`, `crash_reconnect`, `concurrent_isolation`, and `metrics_cost`. A server passes only when all 8 stages succeed with recorded artifacts and cost/latency telemetry.
- **Never Trust HTTP 200 Alone**: An HTTP 200 or open port only proves a socket replied. Always verify JSON-RPC protocol negotiation, advertised `required_tools` and `expected_params`, an observable fixture mutation, and an independent out-of-band readback confirming the persisted marker.
- **Explicit Unity Coplay vs IvanMurzak Split**: Track `unity` (`Coplay` / `CoplayDev/unity-mcp` via PyPI `mcpforunityserver`, stdio) and `unity_rql` (`IvanMurzak` / `IvanMurzak/Unity-MCP` via `com.ivanmurzak.unity.mcp` RQL and Roslyn) as separate identities with separate precedence. Enforce local-only Custom mode on `http://127.0.0.1:8080` with zero cloud relay (`ai-game.dev`) for `unity_rql`, and strip `UNITY_MCP_RUNTIME` from shipping builds.
- **Unreal Tier-1 Native vs Fallback Precedence**: Keep `unreal_official` (Epic Games UE 5.8/5.9 native `ModelContextProtocol` at `http://127.0.0.1:8000/mcp`) at precedence `1`, `unreal` (`ChiR24/Unreal_mcp` EngineWire) at precedence `2`, and `mcp_unreal` (`remiphilippe/mcp-unreal` Apache-2.0 Remote Control Go bridge) at precedence `3`. Never run writes during active PIE and serialize asset mutations per asset.
- **GameFactory-3A Pre-Redesign Hold**: Keep `gamefactory_3a` (`OpenDCAI/GameFactory-3A` v0.1.0) quarantined as `HOLD_PRE_REDESIGN` with `production_enabled: false` and `transport: "none"` until a post-redesign release clears license and optional CC-BY-NC wrapper checks in `studio/research_ledger.json`.
- **7-Day Maturity Cooldown**: Hold non-security upstream MCP upgrades for at least `7` calendar days after publication (`cooldown_until`), reserving `0`-day exceptions strictly for verified CVEs or crash fixes (for example, holding `@playwright/mcp` `0.0.88` until `2026-12-24T23:32:35Z` and holding `godot_ai` `4.6.2` under `PENDING_MIT_DIFF_AUDIT`).
- **Loopback-Only Binding (`127.0.0.1`)**: Every local production bridge must set `loopback_only: true` and bind exclusively to `127.0.0.1` (never `0.0.0.0` or external cloud relays). Only explicitly gated `HOLD_M0_OWNER_APPROVAL` remote APIs (`meshy`, `hi3d`) may set `loopback_only: false`, and they stay `production_enabled: false` without M0 owner sign-off.
- **Disposable Temp Fixtures**: Execute `fixture_write`, `crash_reconnect`, and `concurrent_isolation` exclusively inside isolated temporary project directories with synthetic markers (`project_root`, `marker`), cleaning up spawned processes on exit and never mutating live `game/` assets or secrets.
- **Two-Strike Rollback**: If an upgraded or newly promoted MCP server fails any scorecard stage or live claim verification twice in succession, immediately roll back to the previous pinned version/commit or drop down to the next precedence fallback and log the failure in scorecard history.

## CLI Workflow (`scripts/mcp_reliability.py`)

Use `scripts/mcp_reliability.py` to govern the registry, run disposable-fixture scorecards, verify capability claims, and inspect historical reliability trends:

```bash
python scripts/mcp_reliability.py audit-registry
python scripts/mcp_reliability.py run-scorecard
python scripts/mcp_reliability.py verify-claim
python scripts/mcp_reliability.py evaluate-scorecard
python scripts/mcp_reliability.py probe-stdio
python scripts/mcp_reliability.py history
```

- `audit-registry`: Checks `studio/mcp_registry.json` against `.gemini/settings.json` and `.agents/plugins/*/mcp_config.json`, verifying required schema keys, distinct Unity/Unreal identities, loopback binding, `@latest` npm tag bans, SPDX/quarantine boundaries, and 7-day cooldown holds.
- `run-scorecard`: Executes the 8 conformance stages against a server using disposable temp fixtures (`60s` default cold-start timeout; `0.5s` reserved for synthetic hang probes) and records latency/cost metrics plus pass/fail receipts without trusting HTTP 200 alone.
- `evaluate-scorecard`: Fails closed unless `independent_readback_verified` and `state_changed_as_expected` are literal booleans `true` and all `metrics_cost` observations are finite non-negative numbers.
- `probe-stdio`: Probes a stdio MCP command over binary pipes with a daemon reader supporting both `ndjson` and `content-length` framing so Windows `readline()` cannot deadlock.
- `verify-claim`: Confirms an advertised tool, parameter schema, or engine-integration claim against fresh independent readback rather than cached or self-reported status.
- `history`: Reads recorded scorecard runs so regressions trigger Two-Strike rollback before production promotion.
- **Shared-Cache Launchers & Window-Jailed GUI Guards**: Read [Shared-Cache MCP Launchers, Windows Stdio Hygiene & Window-Jailed GUI Guards (G1-G6)](references/launcher-and-window-jail-guards.md) and reuse the drop-in [shared_cache_mcp_launcher.mjs](resources/shared_cache_mcp_launcher.mjs) template (`node --test scripts/test_shared_cache_launcher.mjs`). Opt-in GUI/demo plugins `.agents/plugins/desktop-computer-use/` (`scripts/desktop_computer_use_mcp.py`, `python scripts/desktop_computer_use_mcp.py --allow-process blender.exe,Unity.exe,godot.exe --allow-title-regex "^(Blender|Unity|Godot).*" --list-tools`) and `.agents/plugins/open-capture/` stay `"disabled": true` by default in `studio/mcp_registry.json`.

## Verify
- **External Ground-Truth Oracles**: `scripts/mcp_reliability.py` (`audit-registry` and `verify-claim` exiting non-zero on missing plugin identities, non-loopback production endpoints, expired/violated cooldown gates, or failed scorecard stages), `scripts/test_mcp_reliability.py` (unit and fixture-contract suite covering all 8 stages, Unity/Unreal splits, and Two-Strike rollback), `scripts/test_desktop_computer_use_mcp.py` (G1-G6 window-jail, mixed-case OR sentinel regex, escape-chord, kill-switch, and audit-log regression suite), `scripts/test_shared_cache_launcher.mjs` (CRLF-invariant lockfile cache, AV retry, and self-heal tests), and `scripts/check_repository.py` (validating skill frontmatter, required headings, script references, and absence of templates or personal paths).
- Independent acceptance review by `qa_lead` (8-stage evidence completeness and independent readback) and `security_engineer` (loopback isolation, telemetry opt-out, zero cloud relay, cooldown, and quarantine compliance).
