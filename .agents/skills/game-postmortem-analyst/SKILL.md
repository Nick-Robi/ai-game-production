---
name: game-postmortem-analyst
description: "Curated game postmortem catalog (Factorio, Diablo III, Diablo II:R, Concord), epistemic cause tags (`verified_system_defect` vs `commercial_outcome_only`), milestone design-gate checks, and regression templates (`studio/postmortems/catalog.json`, `scripts/postmortem_registry.py`). Use when reviewing UI, economy, backend, or early-uptake failure modes or emitting regression gates from primary-source postmortems. Not for general web research (`deep-research`), rolling AI paper tracking (`gamedev-research-intelligence`), or live crash triage (`autonomous-qa-engineer`)."
---

# Game Postmortem Analysis & Regression Synthesis

## Scope
- Shared studio workflow co-owned by `systems_designer`, `qa_lead`, and `game_director`, with domain routing to `autonomous_qa_engineer`, `game_programmer`, `ui_designer`, `economy_designer`, `netcode_backend_engineer`, `account_engineer`, `release_engineer`, `publishing_strategist`, and `ux_researcher`.
- Governs `studio/postmortems/catalog.json` as the primary-source postmortem catalog mapping documented industry failures and commercial outcomes to concrete milestone design-gate questions and executable regression templates.
- Enforces strict epistemic boundaries so commercial withdrawal notices are never fabricated into single-cause design diagnoses.

## Raw Starting Material
- Start from primary-source engineering logs, official developer statements, outage explanations, and publisher notices recorded with HTTPS URLs and explicit `source_type` values in `studio/postmortems/catalog.json`.
- Seeded starter cases cover four distinct failure classes: `factorio-gui-autosave-invalidation` (GUI object invalidation during autosaves), `diablo-iii-auction-house-reward-displacement` (secondary market displacing core gameplay rewards), `diablo-ii-resurrected-reconnect-outages` (session churn, centralized bottlenecks, and reconnect rollbacks), and `concord-commercial-withdrawal` (early commercial withdrawal and studio closure without engineering root-cause disclosure).
- Never ingest unverified forum rumors, single-creator opinion essays, or secondary summaries as primary root-cause evidence.

## Unprompted Expert Practices
- **Strict Epistemic Cause Classification**: Classify every entry exclusively under `verified_system_defect`, `commercial_outcome_only`, or `mixed_verified_and_market`. Reject fabricated labels such as `single_design_defect`.
- **Publisher-Notice Containment (`commercial_outcome_only`)**: When primary sources consist solely of publisher withdrawal or studio-closure notices (such as `concord-commercial-withdrawal`), require `cause_classification: "commercial_outcome_only"` and a non-empty `epistemic_boundary` explicitly stating that public sources do not establish a single definitive root design defect.
- **Turn Lessons Into Executable Gates**: Translate every postmortem into both concrete milestone `design_gate_questions` and structured `regression_templates` carrying `scenario_id`, `injected_fault`, measurable `oracle_assertions`, and verified `target_roles`.
- **Concurrent Fault Injection for System Defects**: Pair UI invalidation with autosave/reload cycles (Factorio), benchmark secondary trading/crafting faucets against core-loop progression (Diablo III), and simulate rapid session recreation plus thundering-herd reconnect storms against persistence atomicity (Diablo II: Resurrected).
- **Early Market-Signal Gates Without Overclaiming**: Use `commercial_outcome_only` entries at M0 and M2 to gate differentiation clarity, pricing positioning, and blind repeat-play motivation without claiming deterministic post-hoc causality.
- **Role-Grounded Ownership**: Bind every `owning_roles` and `target_roles` entry to an active studio profile under `.gemini/agents/<role>.md` so findings route directly into specialist briefs and QA regression suites.

## CLI Workflow

Use `scripts/postmortem_registry.py` to validate catalog integrity, search cases by symptom or role, and emit normalized regression scenarios:

```bash
python -B scripts/postmortem_registry.py audit --format json
python -B scripts/postmortem_registry.py search --query "auction house reward" --format json
python -B scripts/postmortem_registry.py emit-regressions --format json
```

- `audit`: Validates `studio/postmortems/catalog.json` schema, unique case and scenario IDs, HTTPS primary sources, `.gemini/agents/` role existence, allowed classifications, and `commercial_outcome_only` epistemic boundaries (`--catalog`, `--project-root`, `--format`).
- `search`: Scores tokenized symptom and system queries across case IDs, games, summaries, symptoms, design-gate questions, and regression templates with optional `--role`, `--classification`, `--catalog`, and `--format` filters.
- `emit-regressions`: Emits normalized regression scenario objects (`scenario_id`, `source_case_id`, `game`, `cause_classification`, `epistemic_boundary`, `injected_fault`, `oracle_assertions`, `target_roles`) with optional `--case-id`, `--role`, `--catalog`, and `--format` filters, exiting non-zero if a requested `--case-id` is missing.

## Verify
- **External Ground-Truth Oracles**: `scripts/postmortem_registry.py` (`audit` exiting non-zero on invalid or forbidden classifications like `single_design_defect`, broken epistemic boundaries on `concord-commercial-withdrawal`, missing HTTPS sources, or unknown agent roles; `emit-regressions` exiting non-zero on missing `--case-id`) and `scripts/check_repository.py` (validating skill frontmatter, required headings, script and CLI flag references, and absence of unrendered templates or personal paths).
- Independent acceptance review by `qa_lead` (regression oracle falsifiability and role routing) and `systems_designer` or `game_director` (epistemic fidelity and milestone gate coverage).
