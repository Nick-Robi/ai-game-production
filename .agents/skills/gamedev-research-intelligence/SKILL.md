---
name: gamedev-research-intelligence
description: Rolling AI game-development research radar, adoption ledger, and license-boundary triage across recent papers, engine releases, MCP bridges, and open-source game-dev agents (`studio/research_ledger.json`, `scripts/research_tracker.py`). Use when auditing recent breakthroughs, tracking adoption status (`RESEARCH_ONLY`, `HOLD_PRE_REDESIGN`, `EVALUATE_LOCALLY`, `ADOPTED`), or validating research-to-production commercial license boundaries. Not for one-off web lookups (`deep-research`) or skills.sh discovery (`skill-scout`).
---

# Game-Dev Research Intelligence & Adoption Ledger

## Scope
- Shared studio workflow owned by `studio_curator` (with `production_orchestrator` and `game_director` co-ownership; independent review by `security_engineer` and `policy_analyst`).
- Maintains `studio/research_ledger.json` as the single auditable record of recent AI game-development breakthroughs, papers, engine releases (such as UE 5.9), and upstream agent frameworks so research findings never silently bypass commercial-license, safe-weight (`.safetensors`/GGUF only), or local reproduction gates.

## Raw Starting Material
- Start from primary-source announcements, release notes, arXiv papers, GitHub release tags, SPDX `LICENSE` files, and `studio/research_ledger.json` entries (including verified publication date, upstream URL, license/commercial-weight status, adoption verdict, and concrete studio follow-up action).
- Never promote a paper-only release, CC-BY-NC/NC-ND dataset/weight, `.pkl`/`.pt` checkpoint, or pre-redesign upstream tag directly to `ADOPTED` without verified commercial weights and local reproduction evidence.

## Unprompted Expert Practices
- **Strict Adoption Lifecycle (`RESEARCH_ONLY` -> `HOLD_PRE_REDESIGN` / `EVALUATE_LOCALLY` -> `ADOPTED`)**: Require explicit `commercial_weights_available: true`, zero NC/copyleft taint, safe weight formats (`.safetensors`/GGUF/ONNX only), and `>= 7`-day maturity cooldown (0-day for verified CVEs/crash fixes) before marking any external model or repo `ADOPTED`.
- **Fail-Closed License Triage**: Automatically block `ADOPTED` status whenever `license_boundary` indicates `paper_only`, `cc_by_nc_nd`, `non_commercial`, `nc_dependency`, or `geo_restricted` without commercial replacement weights.
- **Architectural Separation vs. Code Import**: Adopt clean architectural ideas (e.g., `QuadLoom` separated edge-flow planning vs independent critic, `ManyBody` foot-contact plausibility checks, `Nostos` revisit consistency, `Action-History-Overrides-Vision` regression checks) inside our own clean-room Python/engine tooling even while the paper's code or weights remain `RESEARCH_ONLY`.
- **Pre-Redesign Hold Discipline**: Track upstream repos whose maintainers explicitly flag an upcoming architectural rewrite (such as `GameFactory-3A` v0.1.0) as `HOLD_PRE_REDESIGN` rather than coupling production harnesses to deprecated layouts.

## CLI Workflow (`scripts/research_tracker.py`)

```bash
python scripts/research_tracker.py audit --format json
python scripts/research_tracker.py list --status RESEARCH_ONLY --format markdown
python scripts/research_tracker.py check-adoption --id kiln --format json
```

## Verify
- **External Ground-Truth Oracles**: `python scripts/research_tracker.py audit --format json` (exits non-zero if any `RESEARCH_ONLY` / NC-tainted / paper-only item is marked `ADOPTED` or lacks primary-source provenance), `python scripts/studio_curator.py check --scope all --format json`, `python -m unittest scripts/test_ue59_and_research.py -v`, and `python scripts/check_repository.py`.
- Independent review by `policy_analyst` (license/territorial boundaries) and `security_engineer` (weight safety and cooldown compliance).
