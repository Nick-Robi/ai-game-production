---
name: game-postmortem-analyst
description: Evidence-disciplined game failure postmortem catalog and preventative regression generator (`studio/postmortems/catalog.json`, `scripts/postmortem_registry.py`). Use when auditing recurring failure patterns (Factorio GUI autosave crashes, Diablo III auction-house reward displacement, Diablo II: Resurrected reconnect-storm outages, Concord market/retention boundaries, and studio empirical regressions) and turning verified postmortems into automated studio regression gates. Not for live crash minidump debugging (`qa-lead`) or marketing launch beats (`publishing-strategist`).
---

# Game Postmortem Analysis & Preventative Regression Engineering

## Scope
- Shared studio workflow owned by `systems_designer`, co-owned by `game_director`, `economy_designer`, `qa_lead`, `publishing_strategist`, and `autonomous_qa_engineer`, with independent review by `qa_lead` and `game_director`.
- Governs `studio/postmortems/catalog.json` and `scripts/postmortem_registry.py` to link primary-source industry postmortems (`industry_verified`) and sanitized cross-project studio failure lessons (`studio_empirical`) to concrete design-gate questions and executable regression tests.
- Complements but does not replace live crash minidump triage (`qa-lead`) or storefront launch marketing execution (`publishing-strategist`).

## Raw Starting Material
- Start from verified primary-source developer postmortems and official operational disclosures (Wube Software Factorio Friday Facts `#288`/`#372`, Blizzard Diablo III Auction House shutdown notes, Blizzard Diablo II: Resurrected October 2021 outage postmortem, and Sony Interactive Entertainment / Firewalk public Concord withdrawal notices) plus sanitized, IP-free `studio_empirical` audit entries backed by verified on-disk `linked_test_paths` and deterministic studio oracles.
- Never conflate publicly observed commercial outcomes with unproven internal engineering root causes; stamp every entry with an explicit `cause_classification`, `origin_category`, and `epistemic_boundary`.
- Enforce `blind_isolated_roles: ["playtester_casual_newcomer"]` on catalog queries and regression emission so blind FTUE playtesters are never spoiled by studio failure catalogs.

## Unprompted Expert Practices
- **Strict Epistemic Classification**: Separate `verified_system_defect`, `verified_design_economy_defect`, and `verified_infrastructure_defect` from `commercial_outcome_only`. For `concord-commercial-withdrawal`, enforce `cause_classification: "commercial_outcome_only"` so hypotheses about internal development are never misrepresented as proven single design defects.
- **Sanitized Studio Empirical Regressions**: Encode verified studio-wide failure patterns (mean-score grade inflation, cloud auto-retopo facial collapse, IL2CPP scene load stalls & missing `MathF.Cbrt` icalls, Android WebView software-GL ANRs, pre-settlement UI sub-pixel false fails, offline IAP crash windows, `gltfpack` 14-bit quantization welds & zero-UV tangents, and DVC `.gitignore` parent blindness) with zero game-IP names, zero personal paths, and real `linked_test_paths`.
- **Reward-Loop Displacement & GUI Autosave Fuzzing**: Audit progression economies (`core_loop_upgrade_share >= 0.65`) and concurrently fuzz UI modal/inventory transitions with autosaves and world mutations.
- **Reconnect-Storm Backpressure & Postmortem-to-Regression Linkage**: Require jittered backoff, fencing tokens, and idempotent WAL recovery (`scripts/persistent_world_chaos.py`), and emit structured regression blueprints (`emit-regressions`) targeting existing studio oracles.

## CLI Workflow (`scripts/postmortem_registry.py`)

```bash
python scripts/postmortem_registry.py audit --format json
python scripts/postmortem_registry.py search --failure-class reward_loop_displacement --caller-role systems_designer
python scripts/postmortem_registry.py emit-regressions --role systems_designer --caller-role qa_lead
```

- `audit`: Validates `studio/postmortems/catalog.json` schema integrity, primary sources, `linked_test_paths`, IP/personal-path sanitization, valid studio roles, epistemic boundary rules (including Concord `commercial_outcome_only`), and executable regression templates.
- `search`: Queries catalog cases by keyword, failure class, owning studio role, origin category, or classification (returning `isolated: true` and `entries: []` for roles in `blind_isolated_roles`).
- `emit-regressions`: Outputs machine-readable preventative regression checklists and fault-injection probes for milestone gates.

## Verify
- **External Ground-Truth Oracles**: `scripts/postmortem_registry.py` (`audit` exiting non-zero on missing primary sources, missing `linked_test_paths`, unknown roles, IP/personal-path leaks, or epistemic-boundary violations such as misclassifying Concord away from `commercial_outcome_only`; `search` and `emit-regressions` isolating `playtester_casual_newcomer` and emitting deterministic Unicode-safe JSON/Markdown), `scripts/test_postmortem_registry.py`, and `scripts/check_repository.py`.
- Independent acceptance review by `qa_lead` (regression oracle testability and blind-role isolation) and `game_director` (design-gate relevance and epistemic honesty).
