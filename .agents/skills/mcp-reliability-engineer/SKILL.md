---
name: mcp-reliability-engineer
description: Audit MCP bridge precedence, loopback restrictions and upgrade cooldowns. Run eight-stage mock scorecards and interpret archived results. Use for registry reviews and planning separate live checks of discovery, writes and reconnects. Fixture results cannot establish live readiness. For server authoring use mcp-builder and for skill evaluations use skill-creator.
---

# MCP Reliability & Bridge Conformance Engineering

## Scope
- Shared studio workflow owned by `engine_harness_engineer`, co-owned by `ci_expert` and `studio_curator`, with independent review by `qa_lead` and `security_engineer`.
- Governs `studio/mcp_registry.json` as the single registry of all studio MCP server identities, vendor splits, fallback precedence, pinned versions, SPDX licenses, loopback rules, and conformance scorecard state across `.gemini/settings.json` and `.agents/plugins/*/mcp_config.json`.
- Keeps production bridges fail-closed: unverified, paid on-hold (`HOLD_M0_OWNER_APPROVAL`), or pre-redesign (`HOLD_PRE_REDESIGN`) servers cannot claim production readiness.

## Raw Starting Material
- Start from `.gemini/settings.json`, all `.agents/plugins/*/mcp_config.json` bundles, `studio/mcp_registry.json`, `studio/research_ledger.json`, `tools/gamedev-ecosystem/manifest.json`, and `tools/3d-pipeline/manifest.json` (recording exact upstream URL, SPDX license, pinned version or commit SHA, transport, endpoint, and required tool schemas).
- Keep `last_verified_scorecard` at `null` until a separately authorized live run against the pinned bridge records all eight stages. Use a disposable project outside `game/`. Never populate that field from a mock scorecard or a claim result.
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

The CLI works offline. Every JSON report includes `evidence_scope` and `live_verified=false`. Markdown shows the same limits. In this example, `unity` selects the registry entry whose tool definitions the mock uses. The commands never launch Unity.

```bash
python scripts/mcp_reliability.py audit-registry --repo-root .
python scripts/mcp_reliability.py run-scorecard --server unity --mode healthy
python scripts/mcp_reliability.py verify-claim --server unity --claim scene_rw
python scripts/mcp_reliability.py evaluate-scorecard --scorecard <card.json>
python scripts/mcp_reliability.py probe-stdio --command <argv...>
python scripts/mcp_reliability.py history --server unity --format markdown
```

- `audit-registry` checks required fields, bridge identities, precedence, loopback, `@latest` npm tag bans, and hold rules. With `--repo-root .` it also reads the local configuration files. A `configuration_only` pass can include cooldown warnings. Review those warnings before changing pins.
- `run-scorecard` starts only local mock servers (`60s` default cold-start timeout; `0.5s` reserved for synthetic hang probes). They expose synthetic `inspect_scene` and `write_fixture_marker` operations. The independent readback checks a temporary file. A `mock_fixture` pass covers the harness and simulated operations (`evidence_kind: "mock"`).
- `evaluate-scorecard` fails closed unless `independent_readback_verified` and `state_changed_as_expected` are literal booleans `true` and all `metrics_cost` observations are finite non-negative numbers.
- `probe-stdio` probes a stdio MCP command over binary pipes with a daemon reader supporting both `ndjson` and `content-length` framing so Windows `readline()` cannot deadlock.
- `verify-claim` uses the newest matching archive and requires live production evidence (`evidence_kind: "live"`, matching pinned `server_version`, explicit `verified_capabilities`, and all eight stages passing) while still tagging offline responses with `evidence_scope` and `live_verified=false` because the command cannot cryptographically authenticate an archive offline.
- `history` lists records without changing them. Recognized mock modes retain fixture scope. Missing, mixed or unrecognized evidence and records claiming live verification yield `unverified_archive`. Review consecutive failures before applying the rollback rule.
- **Shared-Cache Launchers & Window-Jailed GUI Guards**: Read [Shared-Cache MCP Launchers, Windows Stdio Hygiene & Window-Jailed GUI Guards (G1-G6)](references/launcher-and-window-jail-guards.md) and reuse the drop-in [shared_cache_mcp_launcher.mjs](resources/shared_cache_mcp_launcher.mjs) template (`node --test scripts/test_shared_cache_launcher.mjs`). Opt-in GUI/demo plugins `.agents/plugins/desktop-computer-use/` (`scripts/desktop_computer_use_mcp.py`, `python scripts/desktop_computer_use_mcp.py --allow-process blender.exe,Unity.exe,godot.exe --allow-title-regex "^(Blender|Unity|Godot).*" --list-tools`) and `.agents/plugins/open-capture/` stay `"disabled": true` by default in `studio/mcp_registry.json`.

## Verify
- **External Ground-Truth Oracles**. Run `python -B -m unittest scripts.test_mcp_evidence_scope scripts.test_mcp_reliability scripts.test_desktop_computer_use_mcp -v` and `node --test scripts/test_shared_cache_launcher.mjs` for fixture stages, registry gates, report scope, G1-G6 window-jail guards, and shared-cache launchers. Run `python scripts/check_repository.py` to check skill metadata, references and wiki coverage.
- Before claiming readiness, obtain independent evidence from the authorized live bridge. Record its pinned version, the `initialize` exchange and the actual `tools/list` response. Compare tool names and parameter schemas with the registry. Use the advertised operations in a disposable project. Verify the saved change independently on disk or through the engine, then record reconnect, session isolation, latency and cost. Leave readiness open if any required check lacks evidence.
- Ask `qa_lead` to review all eight stages and the independent readback. Ask `security_engineer` to review loopback isolation, telemetry opt-out, cloud relay restrictions, cooldowns and quarantine.
