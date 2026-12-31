---
name: gameplay-perception
description: Semantic HUD state-to-pixel parity, Action-History-Overrides-Vision stale-loop checks (`arXiv:2612.05412`), and Nostos world-revisit consistency audits (`arXiv:2612.04759`) via `scripts/gameplay_perception.py` for autonomous visual QA. Use when checking HUD health/resource bars, HUD bar visual mismatch, or numeric readouts against state, catching blind action-history replay after screen changes, or verifying revisit landmarks, world objects, and frame diffs. Not for static palette QA (`art-director`), engine harness setup (`engine-harness-engineer`), or headless soak bots (`autonomous-qa-engineer`).
---

# Gameplay Perception & Semantic Vision Auditing

## Scope
- Shared studio workflow owned by `autonomous_qa_engineer`, co-owned by `engine_harness_engineer` and `ui_designer`, with independent review by `qa_lead` (plus `gameplay_ai_pcg_engineer` and `level_designer` on revisit-consistency findings).
- Governs deterministic semantic-vision oracles in `scripts/gameplay_perception.py` over strict pure-Python PNG (CRC-32 verified) and PPM (`P6`/`P3`) gameplay frames (via `scripts/perception_io.py`) paired with authoritative simulation state and interaction traces.
- Complements pixel-diff regression (`diff-frames`) by catching semantic failures where pixels remain crisp while HUD readouts go stale, autonomous bots ignore new visual screens, or revisited world regions silently reset.

## Raw Starting Material
- Start from commit-pinned gameplay frame captures (`.png` or `.ppm` in `P6`/`P3`), synchronized authoritative state JSON (`hp_ratio` or target metric field, `hud_roi`, `fill_rgb`, optional `digit_expectation`), step-level interaction traces (`step`, `action`, `frame_path`/`frame_hash`/`visual_delta`, `progress_made`), and multi-visit region traces (`region_id`, `visit_index`, `frame_path`, `landmarks`, `persistent_objects`).
- Validate every frame path, ROI rectangle, finite tolerance, and trace schema before scoring; fail closed on missing files, null-byte paths, out-of-bounds ROIs, NaN/Inf fields, or dimension mismatches rather than skipping checks.
- Keep synthetic perception tests deterministic with fixed RGBA/PPM fixtures and never treat single-frame visual polish as proof of live state-to-pixel binding.

## Unprompted Expert Practices
- **Semantic HUD State-to-Pixel Parity**: Never trust raw engine memory values or static screenshot SSIM alone—a stuck HUD binding still renders a sharp frame. Measure horizontal column fill ratio across the HUD bar ROI (a column counts as filled when `>= 50%` of its vertical pixels match `fill_rgb` within `color_tol` and alpha `>= 128`), which stays robust to top/bottom borders and overlays, and pair it with optional `digit_expectation` ink-ratio verification so frozen numeric counters fail immediately under the default `0.12` parity tolerance.
- **When Action History Overrides Vision (`arXiv:2612.05412`)**: Vision-language and closed-loop playtest agents routinely over-condition on their recent action sequence and keep replaying prior inputs after a door closes, hazard spawns, or menu intercepts input. Compare consecutive frames via normalized pixel MAE (falling back to `visual_delta` or `frame_hash`) against the `0.05` change threshold, and flag `action_history_overrides_vision` whenever an agent repeats its pre-change action without `progress_made` for `>= 3` consecutive steps after a visual screen change.
- **Nostos World-Revisit Consistency (`arXiv:2612.04759`)**: Procedural and streaming worlds frequently suffer silent amnesia on backtracking—landmarks drift, broken walls respawn, or opened chests revert to closed. Group multi-visit traces by `region_id` in visit order and fail closed with `revisit_inconsistency` if any baseline landmark vanishes or exceeds `0.10` Euclidean drift, any previously recorded `persistent_objects` mutation disappears or reverts, or revisit pixel similarity (`1.0 - normalized_mae`) drops below `0.88`.
- **Format-Invariant Pure-Python Perception**: Decode both lossless PNG (strict chunk/CRC-32/IEND/filter `0..4` verification via `scripts/perception_io.py`) and zero-dependency `P6`/`P3` PPM captures into normalized RGBA buffers so headless CI and closed-loop synthetic renderers execute without native image-library drift.
- **Closed-Loop Feedback Separation**: Keep perception oracles strictly read-only and separate from bot policy or engine state mutation; emit structured Default-FAIL JSON/Markdown receipts (`PASS`/`FAIL`, `defect_flags`, exact deltas, trigger steps, and errors) for independent `qa_lead` triage.

## CLI Workflow

Use `scripts/gameplay_perception.py` to audit HUD parity, detect stale-vision action repetition, and verify world-revisit consistency, and `scripts/closed_loop_playtester.py` to execute the 8-step closed-loop cycle, delta-minimize failing tapes, and run the 6-fault-injection benchmark suite:

```bash
python scripts/gameplay_perception.py audit-hud-parity --frame frame.png --state state.json
python scripts/gameplay_perception.py detect-stale-vision --trace trace.json
python scripts/gameplay_perception.py audit-revisit --trace visits.json
python scripts/closed_loop_playtester.py run-scenario --scenario scenario.json --format json
python scripts/closed_loop_playtester.py minimize-tape --trace trace.json --format json
python scripts/closed_loop_playtester.py self-test --format json
```

- `scripts/gameplay_perception.py`:
  - `audit-hud-parity`: Measures HUD bar horizontal column fill (and optional `digit_expectation` ink ratio) against the target `--field` (`hp_ratio` default) using `--roi`, `--fill-rgb`, `--color-tol`, and `--tolerance` (`0.12` default), exiting `1` with `stale_hud_visual_mismatch` on drift.
  - `detect-stale-vision`: Detects post-change non-progress repetition of pre-change actions across frame MAE, `visual_delta`, or `frame_hash` transitions using `--frame-change-threshold` (`0.05` default) and `--min-repeat-streak` (`3` default), exiting `1` with `action_history_overrides_vision`.
  - `audit-revisit`: Audits revisited regions for landmark presence/drift (`--max-landmark-drift`, `0.10` default), `persistent_objects` retention, and frame similarity (`--min-similarity`, `0.88` default), exiting `1` with `revisit_inconsistency`.
- `scripts/closed_loop_playtester.py`:
  - `run-scenario`: Runs the 8-step closed-loop cycle on `--scenario` with optional `--memory-store`, `--commit-sha`, `--build-id`, `--now`, and `--format`.
  - `minimize-tape`: Delta-minimizes a failing action tape (`--trace`, optional `--target-defect`, `--format`) into a minimal reproducing sequence.
  - `self-test`: Runs the 6-fault-injection closed-loop gameplay benchmark suite (`--format`).

## Verify
- **External Ground-Truth Oracles**: `scripts/gameplay_perception.py` (`audit-hud-parity`, `detect-stale-vision`, and `audit-revisit` exiting non-zero on stale HUD bars or frozen digits, post-transition blind action replay, missing/drifted landmarks, reset persistent objects, low revisit similarity, zero revisited regions, or malformed inputs), `scripts/closed_loop_playtester.py` (`run-scenario`, `minimize-tape`, and `self-test` verifying closed-loop perception-action-verify receipts, tape reduction, and 6-fault detection), `scripts/perception_io.py` (strict CRC-32 PNG and PPM `P6`/`P3` RGBA decoding), and `scripts/check_repository.py` (validating skill frontmatter, required headings, CLI subcommand/flag parity, and absence of unrendered templates or personal paths).
- Independent acceptance review by `qa_lead` (closed-loop evidence completeness, non-zero failure proofs, and zero false-pass thresholds) with domain review from `ui_designer` on HUD tolerances and `gameplay_ai_pcg_engineer`/`level_designer` on revisit thresholds.
