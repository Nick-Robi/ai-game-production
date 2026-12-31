---
name: gameplay-perception
description: Autonomous gameplay computer vision, semantic HUD-vs-authoritative-state parity, UI rest-state settlement verification, Action-History-Overrides-Vision detection, Nostos world-revisit consistency, and 6-point Health Potion save-reload verification (`scripts/gameplay_perception.py`, `scripts/closed_loop_playtester.py`). Use when verifying rendered HUD bars against engine state, guarding against mid-tween hitbox/HUD sampling, catching stale-observation drift, auditing world revisit continuity, or running UniGameBench / 3AGameFactory-GameBench autonomous playtests. Not for static asset silhouette checks (`visual-pipeline`) or creative game vision (`game-director`).
---

# Gameplay Perception & Closed-Loop Visual Verification

## Scope
- Shared studio workflow owned by `autonomous_qa_engineer`, co-owned by `engine_harness_engineer` and `qa_lead`, with independent review by `qa_lead` and `art_director`.
- Cross-checks live rendered PNG/PPM gameplay frames against authoritative engine state snapshots so broken UI bindings, stale HUD widgets, mid-animation sub-pixel measurement flakes, softlocks, and visual revisit drift are caught automatically even when internal gameplay math passes.
- Complements but does not replace static asset silhouette/albedo grading (`visual-pipeline`), creative direction (`game-director`), or human game-feel RITE studies (`ux-researcher`).

## Raw Starting Material
- Start from raw lossless rendered PNG or PPM P6 frame captures paired with exact frame-aligned authoritative state JSON snapshots (`hp`, `max_hp`, `inventory`, `room_id`, `persistent_flags`, `ui_settled`/`animations`), explicit safe-area HUD ROI rectangles `[x, y, w, h]` + target fill/background RGB triples, deterministic JSONL input tapes, and build-pinned `commit_sha` metadata.
- Tag every visual run with its execution backend (`software_rasterizer` vs `physical_gpu`) so NullRHI/SwiftShader checks validate layout and HUD parity only without falsely signing off final GPU shaders or lighting.
- Reject near-uniform blank, all-black, all-white, or missing-shader magenta captures and any un-settled entrance/tween UI frames before running semantic ROI or hitbox assertions.

## Unprompted Expert Practices
- **UI Rest-State Settlement Mandate (Anti-Sub-Pixel Flake Oracle)**: Never sample HUD bar fills or control hitboxes while entrance, slide, or scale animations are still running (`playState !== "finished"`). Pass `--require-settled` or emit `ui_settled` / `animations` metadata so `audit-hud-parity` fails closed whenever entrance/tween animations have not settled to rest state.
- **6-Point Health Potion Oracle (Never Trust Math Alone)**: Verify all six stages in sequence: (1) inventory potion count decreases, (2) authoritative HP increases, (3) rendered HUD health bar visibly increases and matches `hp / max_hp` within tolerance (`<= 0.05`), (4) animation/VFX/SFX feedback occurs within frame latency budget, (5) save and cold reload complete cleanly, and (6) reloaded HP, inventory, and rendered HUD bar persist intact.
- **Action-History-Overrides-Vision Guard (`arXiv:2612.05412`)**: Track frame-to-frame visual delta alongside chosen actions; fail closed whenever an autonomous playtester repeats an identical ineffective action across consecutive ticks after a significant visual state change, or acts on an outdated `observation_hash`.
- **Nostos World-Revisit Consistency (`arXiv:2612.04759`)**: Capture pre-departure landmark ROI frames and persistent object flags before streaming away, then verify upon return that landmark visuals stay within drift tolerance and opened doors, collected chests, or moved props never silently reset.
- **8-Step Closed-Loop Playtest Cycle & Decoupled Scoring**: Execute `objective -> observe(pixels + state) -> act -> record_receipt(agent_memory) -> visual_verify -> detect_faults -> delta_minimize(<= 10s tape) -> retest` and grade observable UniGameBench trajectories (`arXiv:2612.10323`) + decoupled 4-stage 3AGameFactory-GameBench scores (`arXiv:2612.01413`) independently.
- **Synthetic vs Human Playtest Separation**: Label automated closed-loop transcripts strictly as synthetic QA evidence and keep real human feel, accessibility, and onboarding sign-off explicitly open.

## CLI Workflow (`scripts/gameplay_perception.py` & `scripts/closed_loop_playtester.py`)

```bash
python scripts/gameplay_perception.py audit-hud-parity --frame frame.png --state state.json --spec hud_spec.json --require-settled
python scripts/gameplay_perception.py detect-stale-vision --trace trace.json
python scripts/gameplay_perception.py audit-revisit --before-frame before.png --after-frame after.png --before-state before.json --after-state after.json
python scripts/closed_loop_playtester.py self-test --format json
python scripts/closed_loop_playtester.py run-potion-oracle --spec potion_run.json
python scripts/closed_loop_playtester.py minimize-tape --tape failing_tape.json --target-fault softlock
python scripts/closed_loop_playtester.py score-stages --report stages.json
```

- `audit-hud-parity`: Decodes PNG/PPM frames, rejects blank/magenta captures and un-settled UI entrance/tween animations, measures ROI bar-fill ratios, and fails closed on divergence from authoritative state JSON.
- `detect-stale-vision`: Audits action-observation traces for Action-History-Overrides-Vision repetition loops and stale observation hashes.
- `audit-revisit`: Verifies visual landmark parity and persistent object state across area departure and return.
- `self-test`: Executes the deterministic golden baseline plus 6 deliberate fault injections (`softlock`, `stale_hud_health_bar`, `lost_save_progression`, `reward_displacement`, `broken_pcg_revisit_drift`, `action_history_overrides_vision`) and verifies 100% detection.

## Verify
- **External Ground-Truth Oracles**: `scripts/gameplay_perception.py` (`audit-hud-parity` failing closed on frozen HUD bars, blank captures, or un-settled animations; `detect-stale-vision`; `audit-revisit`), `scripts/closed_loop_playtester.py` (`self-test`, `run-potion-oracle`, `minimize-tape`, `score-stages`), `scripts/test_gameplay_perception.py`, `scripts/test_closed_loop_playtester.py`, and `scripts/check_repository.py`.
- Independent acceptance review by `qa_lead` (rest-state settlement, 6-point potion oracle, fault-injection coverage, and minimized repro determinism) and `art_director` (HUD contrast/legibility and visual landmark fidelity).
