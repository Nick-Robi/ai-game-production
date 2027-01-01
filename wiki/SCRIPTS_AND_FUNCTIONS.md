# Scripts, CLI Commands & Public Functions Reference

The studio uses Python 3.12+ for production tools and Node 24 for TypeScript checks. Run commands from the studio root unless indicated.

## Launch a game

Start with `New-Game.cmd` or [`scripts/new_game.py`](../scripts/new_game.py). See the launch walkthrough in `README.md` for the interview and offline rehearsal. Keep launch state outside the game. A changed brief needs a fresh review.

- [`scripts/game_inheritance.py`](../scripts/game_inheritance.py) installs the rehab kit, roles, skills, production brief and engine scaffold. It checks the result before publication.
- [`scripts/game_guard.py`](../scripts/game_guard.py) selects features and checks the inherited controls locally and in CI.
- [`scripts/game_catalog.py`](../scripts/game_catalog.py) loads the selected studio revision for routing and character reviews. In a fresh game clone set `STUDIO_SOURCE` to a studio checkout containing that revision. The original setup stores the path in local Git configuration.
- [`scripts/test_new_game.py`](../scripts/test_new_game.py) exercises launch, privacy and recovery. [`scripts/test_game_inheritance.py`](../scripts/test_game_inheritance.py) covers skill selection, portable routing, deliberate faults and real installations when `REHAB_KIT_DIR` is available.

[`scripts/test_mobile_launch.py`](../scripts/test_mobile_launch.py) checks mobile platform selection, desktop exclusions, setup prerequisites and release commands from a clean clone. With `REHAB_KIT_DIR` set it also checks a full kit install and deliberately damaged inheritance.

## Automatic vocabulary context

Open the trusted Git root as the T3 project. Each supported provider runs the same local matcher on stdin and adds matching concepts and reference paths. The hook does not save prompts. A model instruction to translate requests is a fallback and cannot guarantee execution.

| Provider | Project event | Activation |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/hooks/) | `.codex/hooks.json` → `UserPromptSubmit` | Trust the project, then review and approve this command in `/hooks` using the same Codex home as T3. Review changed definitions again. Linked worktrees need the registration in the primary checkout and the runtime in the active tree. |
| [Claude Code](https://code.claude.com/docs/en/hooks) | `.claude/settings.json` → `UserPromptSubmit` | Start at the root with project settings enabled. |
| [Gemini CLI](https://geminicli.com/docs/hooks/reference/) | `.gemini/settings.json` → `BeforeAgent` | Start at the trusted root with project hooks enabled. This requires a client that actually runs Gemini CLI. |
| [Antigravity](https://antigravity.google/docs/hooks/) | `.agents/hooks.json` → `PreInvocation` | Trust the workspace and inspect `/hooks`. Only invocation zero injects a step. |
| [OpenCode 1.19.6](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/plugin/src/index.ts) | `.opencode/plugins/studio-vocabulary.ts` ? `chat.message` | Review the project plugin and start with local plugins enabled. The adapter appends context to the turn?s system instructions. |
| [Pi](https://github.com/badlogic/pi-mono/blob/main/packages/coding-agent/docs/extensions.md) | `.pi/extensions/studio-vocabulary.ts` ? `before_agent_start` | Review the extension and use `/trust` in Pi for the worktree with the same agent directory as T3. Start a fresh thread with extensions enabled. |
| [Kiro CLI v3](https://kiro.dev/docs/hooks/) | `.kiro/hooks/studio-vocabulary.json` → `UserPromptSubmit` | Enable workspace hooks. The CLI consumes plain stdout. |

T3 0.1.18 has no shared project pre-prompt script. [Cursor](https://cursor.com/docs/agent/hooks), [GitHub Copilot](https://docs.github.com/en/copilot/reference/hooks-reference) and [Grok](https://docs.grok.com/build/features/hooks) do not document model context injection from prompt-submit commands. Grok also reads Claude settings, so do not register the same command twice. Muse, FX and arbitrary ACP agents have no verified automatic integration here. A T3 adapter must provide a trusted pre-send context callback for remaining drivers and skip it when a native hook already handles the turn.

For an existing game such as Forged Star, run `python -IB scripts/vocab_install.py "<game-root>"` from the updated studio checkout. Review the preview, then repeat with `--apply` on a clean game branch. Review the diff and run `python -B scripts/game_guard.py` from the game root. The installer [`scripts/vocab_install.py`](../scripts/vocab_install.py) checks managed file hashes, preserves the studio pin and rejects conflicts. Resolve drift before retrying. Commit the reviewed game changes together, then reopen the provider. Revert that game commit to roll back.

## Live and unattended Blender review

Use the `scripts/character_studio/workflow.txt` and the `scripts/character_studio/fidelity.txt` and `scripts/character_studio/rigging.txt` research notes. The viewer reads geometry snapshots in publication order. Guided work writes replayable revisions. The batch commands fail on invalid measurements and preserve the source file. Modular character studio helpers include `scripts/character_studio/canonical_base_fixture.py` (`build_cull_atlas_metadata`, `build_bone_specs`, `build_collision_capsules`, `build_canonical_base`), `scripts/character_studio/canonical_rig_preset.py` (`build_canonical_bone_layout`, `build_canonical_armature_in_blender`, `reset_pose`, `apply_rom_pose`), `scripts/character_studio/modular_rom_audit.py` (`audit_fit_envelope`, `audit_joint_volume`, `evaluate_multi_lod_rom`, `evaluate_dynamic_120_frames`, `run_blender_multi_lod_rom_audit`), `scripts/character_studio/rig_solvers.py` (`best_four_qp`, `reduce_vertex_weights_pose_aware`, `factor_skin_ldlt`, `solve_joint_translation_residuals`, `decompose_swing_twist`, `solve_swing_rbf_weights`, `drive_twist_swing_helper`, `solve_two_bone_limb_ik`, `mirror_quat_x`, `solve_foot_lock_lift`, `repair_degenerate_tangents`), and `scripts/character_studio/adversarial_visual_oracles.py` (`audit_zebra_curvature_flow`, `audit_16_angle_turntable`, `audit_material_and_ao_hygiene`, `build_swapped_vlm_grading_packet`, `aggregate_swapped_vlm_votes`, `render_adversarial_oracle_strips_in_blender`).

[`scripts/test_character_review.py`](../scripts/test_character_review.py) covers launch modes, snapshots and source protection. [`scripts/test_character_fidelity.py`](../scripts/test_character_fidelity.py) and [`scripts/test_guided_rig.py`](../scripts/test_guided_rig.py) exercise Blender fixtures and destructive controls.

## Character art reviews

Use [`scripts/character_art.py`](../scripts/character_art.py) with the [character workflow](../.agents/skills/character-artist/SKILL.md). Save the template as UTF-8 and keep all evidence alongside it outside shipping directories.

```sh
python scripts/character_art.py --template
python scripts/character_art.py character.json --through sketches --prepare
python scripts/character_art.py character.json --through sketches
```

Preparation returns HOLD and the submission digest. The assigned reviewer inspects the work and records the digest, observations and decision. Only PASS exits successfully. Repeat for design, turnaround, clay, sculpt, retopo, uv, bake, texture, skin, animation and engine in order. Orbit review requires FFprobe on PATH. The final check without `--through` verifies the entire chain. See [`scripts/test_character_art.py`](../scripts/test_character_art.py).

## Game knowledge

[`scripts/game_knowledge.py`](../scripts/game_knowledge.py) reads `studio/game_knowledge.tsv` from the same studio revision. Its `normalize`, `catalogue`, `recommendations` and `markdown` functions supply up to five contextual recommendations to routing and delegation briefs. For example, try `python scripts/studio_orchestrator.py route --prompt "My character gets stuck on the corners of platforms" --format markdown`. Review the suggested trade-offs and test them in the target game. [`scripts/test_game_knowledge.py`](../scripts/test_game_knowledge.py) checks coverage and [`scripts/test_player_language.py`](../scripts/test_player_language.py) covers paraphrases and unrelated meanings.

## Headless Rust renderer (`scripts/studio_render/`)

`scripts/studio_render/` provides a self-contained Rust headless renderer crate (`scripts/studio_render/Cargo.toml`, `scripts/studio_render/Cargo.lock`, `scripts/studio_render/src/*.rs`, and Rust integration tests under `scripts/studio_render/tests/*.rs`) paired with Python parity, benchmarking, preview, surface, world, and motion harnesses (`alpine.py`, `atelier.py`, `atelier_maps.py`, `bench.py`, `blend_capture.py`, `blend_geometry.py`, `blend_images.py`, `blend_materials.py`, `blender_reference.py`, `fixture.py`, `inventory.py`, `motion_bake.py`, `motion_check.py`, `motion_fixture.py`, `observatory.py`, `parity.py`, `preview.py`, `preview_check.py`, `preview_metrics.py`, `probe.py`, `surface_check.py`, `surface_metrics.py`, `world_check.py`, `world_metrics.py`, `world_reference.py`, `world_scene.py`) and recorded evidence manifests (`capabilities.json`, `measurements.json`, `preview_evidence.json`, `surface_evidence.json`, `world_evidence.json`, `motion_evidence.json`). Verify its Python harnesses, capability matrix, parity guards, recorded samples, and native stdio protocol via [`scripts/test_studio_render.py`](../scripts/test_studio_render.py) and package-local `scripts/studio_render/test_*.py` suites.

## Executive Summary

Python counts include top-level classes and functions whose names do not start with an underscore. Run `python -B -m unittest scripts.test_wiki_inventory -v` to verify them.

| Script | Language | CLI Subcommands | Public Classes | Public Functions | Companion Test Suite |
|---|---|---:|---:|---:|---|
| [`scripts/agent_memory.py`](../scripts/agent_memory.py) | Python 3.12+ | 4 | 0 | 9 | [`scripts/test_agent_memory.py`](../scripts/test_agent_memory.py) |
| [`scripts/agent_scope.py`](../scripts/agent_scope.py) | Python 3.12+ | 0 | 0 | 10 | [`scripts/test_agent_scope.py`](../scripts/test_agent_scope.py) |
| [`scripts/ai_asset_benchmark.py`](../scripts/ai_asset_benchmark.py) | Python 3.12+ | 3 | 0 | 6 | [`scripts/test_ai_asset_benchmark.py`](../scripts/test_ai_asset_benchmark.py) |
| [`scripts/ai_asset_metrics.py`](../scripts/ai_asset_metrics.py) | Python 3.12+ *(library)* | 0 | 0 | 11 | [`scripts/test_ai_asset_benchmark.py`](../scripts/test_ai_asset_benchmark.py) |
| [`scripts/asset_kit_retarget.py`](../scripts/asset_kit_retarget.py) | Python 3.12+ *(library)* | 0 | 0 | 8 | [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py) |
| [`scripts/asset_pipeline.py`](../scripts/asset_pipeline.py) | Python 3.12+ | 13 | 2 | 48 | [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py) |
| [`scripts/asset_staging.py`](../scripts/asset_staging.py) | Python 3.12+ | 3 | 0 | 8 | [`scripts/test_asset_staging.py`](../scripts/test_asset_staging.py) |
| [`scripts/blender_character_worker.py`](../scripts/blender_character_worker.py) | Python 3.12+ *(library / bpy)* | 0 | 0 | 5 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/blender_cv_hillclimb.py`](../scripts/blender_cv_hillclimb.py) | Python 3.12+ | 2 | 2 | 11 | [`scripts/test_blender_cv_hillclimb.py`](../scripts/test_blender_cv_hillclimb.py) |
| [`scripts/calibration_diff_oracle.py`](../scripts/calibration_diff_oracle.py) | Python 3.12+ *(library)* | 0 | 0 | 10 | [`scripts/test_calibration_diff_oracle.py`](../scripts/test_calibration_diff_oracle.py) |
| [`scripts/character_face_wrap.py`](../scripts/character_face_wrap.py) | Python 3.12+ *(library)* | 0 | 0 | 10 | [`scripts/test_character_face_wrap.py`](../scripts/test_character_face_wrap.py) |
| [`scripts/character_mesh_segment.py`](../scripts/character_mesh_segment.py) | Python 3.12+ *(library)* | 0 | 0 | 5 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/character_retopo_guards.py`](../scripts/character_retopo_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/character_retopo_pipeline.py`](../scripts/character_retopo_pipeline.py) | Python 3.12+ | 7 | 0 | 7 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/check_repository.py`](../scripts/check_repository.py) | Python 3.12+ | 0 | 0 | 14 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) · [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py) |
| [`scripts/check_test_independence.py`](../scripts/check_test_independence.py) | Python 3.12+ | 1 | 0 | 6 | [`scripts/test_assertion_independence.py`](../scripts/test_assertion_independence.py) |
| [`scripts/closed_loop_3d_driver.py`](../scripts/closed_loop_3d_driver.py) | Python 3.12+ | 2 | 1 | 4 | [`scripts/test_closed_loop_3d_driver.py`](../scripts/test_closed_loop_3d_driver.py) |
| [`scripts/closed_loop_playtester.py`](../scripts/closed_loop_playtester.py) | Python 3.12+ | 3 | 0 | 3 | [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py) |
| [`scripts/colab_compute_guards.py`](../scripts/colab_compute_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) |
| [`scripts/contract_reader.py`](../scripts/contract_reader.py) | Python 3.12+ *(library)* | 0 | 0 | 2 | [`scripts/test_done_contract.py`](../scripts/test_done_contract.py) |
| [`scripts/cv_depth_oracle.py`](../scripts/cv_depth_oracle.py) | Python 3.12+ | 3 | 0 | 12 | [`scripts/test_cv_depth_oracle.py`](../scripts/test_cv_depth_oracle.py) |
| [`scripts/desktop_computer_use_guards.py`](../scripts/desktop_computer_use_guards.py) | Python 3.12+ *(library)* | 0 | 1 | 11 | [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py) |
| [`scripts/desktop_computer_use_mcp.py`](../scripts/desktop_computer_use_mcp.py) | Python 3.12+ | 0 (flags) | 1 | 2 | [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py) |
| [`scripts/desktop_computer_use_win32.py`](../scripts/desktop_computer_use_win32.py) | Python 3.12+ *(library)* | 0 | 11 | 1 | [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py) |
| [`scripts/done_contract.py`](../scripts/done_contract.py) | Python 3.12+ | 9 | 0 | 22 | [`scripts/test_done_contract.py`](../scripts/test_done_contract.py) |
| [`scripts/economy_systems_harness.py`](../scripts/economy_systems_harness.py) | Python 3.12+ | 4 | 0 | 7 | [`scripts/test_economy_systems_harness.py`](../scripts/test_economy_systems_harness.py) |
| [`scripts/engine_ci_helpers.py`](../scripts/engine_ci_helpers.py) | Python 3.12+ | 4 | 0 | 10 | [`scripts/test_engine_ci_helpers.py`](../scripts/test_engine_ci_helpers.py) |
| [`scripts/engine_qa_pipeline.py`](../scripts/engine_qa_pipeline.py) | Python 3.12+ | 14 | 0 | 18 | [`scripts/test_engine_qa_pipeline.py`](../scripts/test_engine_qa_pipeline.py) |
| [`scripts/engine_smoke_runner.py`](../scripts/engine_smoke_runner.py) | Python 3.12+ | 3 | 0 | 7 | [`scripts/test_engine_smoke_runner.py`](../scripts/test_engine_smoke_runner.py) |
| [`scripts/extended_3d_guards.py`](../scripts/extended_3d_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 1 | [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py) |
| [`scripts/extract_humanoit_cleanroom.py`](../scripts/extract_humanoit_cleanroom.py) | Python 3.12+ | 3 | 0 | 7 | [`scripts/test_modular_character_guards.py`](../scripts/test_modular_character_guards.py) |
| [`scripts/ffmpeg_capture.py`](../scripts/ffmpeg_capture.py) | Python 3.12+ | 2 | 0 | 9 | [`scripts/test_ffmpeg_capture.py`](../scripts/test_ffmpeg_capture.py) |
| [`scripts/game_bootstrap.py`](../scripts/game_bootstrap.py) | Python 3.12+ | 3 | 0 | 7 | [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py) · [`scripts/test_game_bootstrap_env.py`](../scripts/test_game_bootstrap_env.py) |
| [`scripts/gameplay_benchmark_ext.py`](../scripts/gameplay_benchmark_ext.py) | Python 3.12+ *(library)* | 0 | 0 | 9 | [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py) |
| [`scripts/gameplay_perception.py`](../scripts/gameplay_perception.py) | Python 3.12+ | 3 | 0 | 5 | [`scripts/test_gameplay_perception.py`](../scripts/test_gameplay_perception.py) |
| [`scripts/grading_rubric.py`](../scripts/grading_rubric.py) | Python 3.12+ | 4 | 0 | 14 | [`scripts/test_grading_rubric.py`](../scripts/test_grading_rubric.py) |
| [`scripts/harness_adapter.py`](../scripts/harness_adapter.py) | Python 3.12+ | 2 | 0 | 8 | [`scripts/test_harness_adapter.py`](../scripts/test_harness_adapter.py) |
| [`scripts/hunyuan3d_pipeline.py`](../scripts/hunyuan3d_pipeline.py) | Python 3.12+ | 8 | 0 | 10 | [`scripts/test_hunyuan3d_pipeline.py`](../scripts/test_hunyuan3d_pipeline.py) |
| [`scripts/locomotion_oracle.py`](../scripts/locomotion_oracle.py) | Python 3.12+ | 2 | 0 | 6 | [`scripts/test_locomotion_oracle.py`](../scripts/test_locomotion_oracle.py) |
| [`scripts/mcp_fixtures.py`](../scripts/mcp_fixtures.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_mcp_reliability.py`](../scripts/test_mcp_reliability.py) |
| [`scripts/mcp_reliability.py`](../scripts/mcp_reliability.py) | Python 3.12+ | 6 | 0 | 8 | [`scripts/test_mcp_reliability.py`](../scripts/test_mcp_reliability.py) |
| [`scripts/memory_store_io.py`](../scripts/memory_store_io.py) | Python 3.12+ *(library)* | 0 | 0 | 14 | [`scripts/test_agent_memory.py`](../scripts/test_agent_memory.py) |
| [`scripts/memory_tx_io.py`](../scripts/memory_tx_io.py) | Python 3.12+ *(library)* | 0 | 0 | 0 | [`scripts/test_agent_memory.py`](../scripts/test_agent_memory.py) |
| [`scripts/migrate_garments_to_base.py`](../scripts/migrate_garments_to_base.py) | Python 3.12+ | 1 | 0 | 5 | [`scripts/test_modular_garment_and_migration.py`](../scripts/test_modular_garment_and_migration.py) |
| [`scripts/mobile_audit_helpers.py`](../scripts/mobile_audit_helpers.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py) |
| [`scripts/mobile_release_pipeline.py`](../scripts/mobile_release_pipeline.py) | Python 3.12+ | 8 | 0 | 5 | [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py) |
| [`scripts/model_efficiency.py`](../scripts/model_efficiency.py) | Python 3.12+ | 5 | 0 | 23 | [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py) |
| [`scripts/modular_character_guards.py`](../scripts/modular_character_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 1 | [`scripts/test_modular_character_guards.py`](../scripts/test_modular_character_guards.py) |
| [`scripts/modular_cloth_motion.py`](../scripts/modular_cloth_motion.py) | Python 3.12+ *(library)* | 0 | 0 | 7 | [`scripts/test_modular_cloth_motion.py`](../scripts/test_modular_cloth_motion.py) |
| [`scripts/modular_garment_worker.py`](../scripts/modular_garment_worker.py) | Python 3.12+ *(library / bpy)* | 0 | 0 | 21 | [`scripts/test_modular_garment_and_migration.py`](../scripts/test_modular_garment_and_migration.py) |
| [`scripts/modular_hair_worker.py`](../scripts/modular_hair_worker.py) | Python 3.12+ *(library / bpy)* | 0 | 0 | 12 | [`scripts/test_modular_hair_and_outline.py`](../scripts/test_modular_hair_and_outline.py) |
| [`scripts/narrative_l10n_pipeline.py`](../scripts/narrative_l10n_pipeline.py) | Python 3.12+ | 8 | 0 | 7 | [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py) |
| [`scripts/option1_3d_guards.py`](../scripts/option1_3d_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 5 | [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py) |
| [`scripts/outline_and_material_baker.py`](../scripts/outline_and_material_baker.py) | Python 3.12+ *(library / bpy)* | 0 | 0 | 12 | [`scripts/test_modular_hair_and_outline.py`](../scripts/test_modular_hair_and_outline.py) |
| [`scripts/parametric_3d_dsl.py`](../scripts/parametric_3d_dsl.py) | Python 3.12+ *(library)* | 0 | 0 | 9 | [`scripts/test_closed_loop_3d_driver.py`](../scripts/test_closed_loop_3d_driver.py) |
| [`scripts/partcrafter_clean_wrapper.py`](../scripts/partcrafter_clean_wrapper.py) | Python 3.12+ | 3 | 0 | 14 | [`scripts/test_partcrafter_clean_wrapper.py`](../scripts/test_partcrafter_clean_wrapper.py) |
| [`scripts/perception_io.py`](../scripts/perception_io.py) | Python 3.12+ *(library)* | 0 | 0 | 22 | [`scripts/test_gameplay_perception.py`](../scripts/test_gameplay_perception.py) |
| [`scripts/persistent_world_chaos.py`](../scripts/persistent_world_chaos.py) | Python 3.12+ | 2 | 0 | 4 | [`scripts/test_persistent_world.py`](../scripts/test_persistent_world.py) |
| [`scripts/persistent_world_sim.py`](../scripts/persistent_world_sim.py) | Python 3.12+ *(library)* | 1 | 1 | 3 | [`scripts/test_persistent_world.py`](../scripts/test_persistent_world.py) |
| [`scripts/pipeline_dag_cache.py`](../scripts/pipeline_dag_cache.py) | Python 3.12+ | 2 | 1 | 8 | [`scripts/test_canonical_base_and_cache.py`](../scripts/test_canonical_base_and_cache.py) |
| [`scripts/playtest_oracles.py`](../scripts/playtest_oracles.py) | Python 3.12+ *(library)* | 0 | 0 | 29 | [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py) |
| [`scripts/playtest_sim.py`](../scripts/playtest_sim.py) | Python 3.12+ *(library)* | 0 | 1 | 13 | [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py) |
| [`scripts/postmortem_registry.py`](../scripts/postmortem_registry.py) | Python 3.12+ | 3 | 1 | 8 | [`scripts/test_postmortem_registry.py`](../scripts/test_postmortem_registry.py) |
| [`scripts/reference_image_audit.py`](../scripts/reference_image_audit.py) | Python 3.12+ *(library)* | 0 | 0 | 2 | [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py) |
| [`scripts/release_compliance_pipeline.py`](../scripts/release_compliance_pipeline.py) | Python 3.12+ | 7 | 0 | 8 | [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py) |
| [`scripts/repository_discovery.py`](../scripts/repository_discovery.py) | Python 3.12+ *(library)* | 0 | 0 | 0 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) · [`scripts/test_discovery_performance.py`](../scripts/test_discovery_performance.py) |
| [`scripts/repository_frontmatter.py`](../scripts/repository_frontmatter.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) · [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py) |
| [`scripts/research_tracker.py`](../scripts/research_tracker.py) | Python 3.12+ | 3 | 0 | 6 | [`scripts/test_ue59_and_research.py`](../scripts/test_ue59_and_research.py) · [`scripts/test_phase1_hardening.py`](../scripts/test_phase1_hardening.py) · [`scripts/test_phase1_r2_fixes.py`](../scripts/test_phase1_r2_fixes.py) |
| [`scripts/rig_pipeline.py`](../scripts/rig_pipeline.py) | Python 3.12+ | 2 | 0 | 4 | [`scripts/test_rig_pipeline.py`](../scripts/test_rig_pipeline.py) |
| [`scripts/routing_guards.py`](../scripts/routing_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 14 | [`scripts/test_vocab_translator.py`](../scripts/test_vocab_translator.py) · [`scripts/test_phase1_hardening.py`](../scripts/test_phase1_hardening.py) · [`scripts/test_phase1_r2_fixes.py`](../scripts/test_phase1_r2_fixes.py) · [`scripts/test_phase1_r3_fixes.py`](../scripts/test_phase1_r3_fixes.py) · [`scripts/test_phase1_r6_audit_closure.py`](../scripts/test_phase1_r6_audit_closure.py) · [`scripts/test_phase1_r7_review_hardening.py`](../scripts/test_phase1_r7_review_hardening.py) · [`scripts/test_phase1_r8_closure.py`](../scripts/test_phase1_r8_closure.py) · [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py) |
| [`scripts/shader_vfx_pipeline.py`](../scripts/shader_vfx_pipeline.py) | Python 3.12+ | 6 | 0 | 10 | [`scripts/test_shader_vfx_pipeline.py`](../scripts/test_shader_vfx_pipeline.py) |
| [`scripts/skeleton_canonical_56.py`](../scripts/skeleton_canonical_56.py) | Python 3.12+ *(library)* | 0 | 0 | 5 | [`scripts/test_skeleton_canonical_56.py`](../scripts/test_skeleton_canonical_56.py) |
| [`scripts/skill_routing.py`](../scripts/skill_routing.py) | Python 3.12+ *(library)* | 0 | 0 | 8 | [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py) · [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py) |
| [`scripts/skill_scout.py`](../scripts/skill_scout.py) | Python 3.12+ | 4 | 0 | 20 | [`scripts/test_skill_scout.py`](../scripts/test_skill_scout.py) |
| [`scripts/studio_benchmark.py`](../scripts/studio_benchmark.py) | Python 3.12+ | 0 | 2 | 11 | [`scripts/test_studio_benchmark.py`](../scripts/test_studio_benchmark.py) |
| [`scripts/studio_curator.py`](../scripts/studio_curator.py) | Python 3.12+ | 5 | 0 | 21 | [`scripts/test_studio_curator.py`](../scripts/test_studio_curator.py) |
| [`scripts/studio_orchestrator.py`](../scripts/studio_orchestrator.py) | Python 3.12+ | 10 | 1 | 24 | [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) · [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py) · [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py) · [`scripts/test_gameplay_language.py`](../scripts/test_gameplay_language.py) |
| [`scripts/sync_terminology.py`](../scripts/sync_terminology.py) | Python 3.12+ | 0 | 0 | 5 | [`scripts/test_vocab_translator.py`](../scripts/test_vocab_translator.py) · [`scripts/test_phase1_r2_fixes.py`](../scripts/test_phase1_r2_fixes.py) · [`scripts/test_phase1_r3_fixes.py`](../scripts/test_phase1_r3_fixes.py) · [`scripts/test_phase1_r4_precision.py`](../scripts/test_phase1_r4_precision.py) · [`scripts/test_phase1_r5_closure.py`](../scripts/test_phase1_r5_closure.py) · [`scripts/test_phase1_r6_audit_closure.py`](../scripts/test_phase1_r6_audit_closure.py) |
| [`scripts/telemetry_pipeline.py`](../scripts/telemetry_pipeline.py) | Python 3.12+ | 8 | 2 | 26 | [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py) |
| [`scripts/tool_references.py`](../scripts/tool_references.py) | Python 3.12+ *(library)* | 0 | 0 | 2 | [`scripts/test_tool_references.py`](../scripts/test_tool_references.py) |
| [`scripts/transitive_license_audit.py`](../scripts/transitive_license_audit.py) | Python 3.12+ | 2 | 0 | 4 | [`scripts/test_transitive_license_audit.py`](../scripts/test_transitive_license_audit.py) |
| [`scripts/ue58_guards.py`](../scripts/ue58_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py) |
| [`scripts/ue_version_guards.py`](../scripts/ue_version_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_ue59_and_research.py`](../scripts/test_ue59_and_research.py) · [`scripts/test_phase1_hardening.py`](../scripts/test_phase1_hardening.py) |
| [`scripts/ui_unslop_audit.py`](../scripts/ui_unslop_audit.py) | Python 3.12+ | 1 | 0 | 4 | [`scripts/test_ui_unslop_audit.py`](../scripts/test_ui_unslop_audit.py) |
| [`scripts/visual_pipeline.py`](../scripts/visual_pipeline.py) | Python 3.12+ | 14 | 1 | 20 | [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py) |
| [`scripts/vocab_guards.py`](../scripts/vocab_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 12 | [`scripts/test_phase1_r8_closure.py`](../scripts/test_phase1_r8_closure.py) · [`scripts/test_phase1_r8_adversarial.py`](../scripts/test_phase1_r8_adversarial.py) · [`scripts/test_phase1_r7_review_hardening.py`](../scripts/test_phase1_r7_review_hardening.py) · [`scripts/test_phase1_r6_audit_closure.py`](../scripts/test_phase1_r6_audit_closure.py) |
| [`scripts/vocab_hook.py`](../scripts/vocab_hook.py) | Python 3.12+ *(library)* | 0 | 0 | 4 | [`scripts/test_vocab_translator.py`](../scripts/test_vocab_translator.py) · [`scripts/test_vocab_parity_and_quality.py`](../scripts/test_vocab_parity_and_quality.py) · [`scripts/test_vocab_hook_preinvocation.py`](../scripts/test_vocab_hook_preinvocation.py) · [`scripts/test_hook_reuse.py`](../scripts/test_hook_reuse.py) · [`scripts/test_hook_startup.py`](../scripts/test_hook_startup.py) · [`scripts/test_phase1_r12_polish.py`](../scripts/test_phase1_r12_polish.py) · [`scripts/test_gameplay_language.py`](../scripts/test_gameplay_language.py) |
| [`scripts/vocab_matcher.py`](../scripts/vocab_matcher.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_vocab_parity_and_quality.py`](../scripts/test_vocab_parity_and_quality.py) · [`scripts/test_vocabulary_performance.py`](../scripts/test_vocabulary_performance.py) · [`scripts/test_phase1_r12_polish.py`](../scripts/test_phase1_r12_polish.py) |
| [`scripts/vocab_retrieval.py`](../scripts/vocab_retrieval.py) | Python 3.12+ *(library)* | 0 | 0 | 9 | [`scripts/test_phase1_r9_closure.py`](../scripts/test_phase1_r9_closure.py) · [`scripts/test_phase1_r11_high_precision.py`](../scripts/test_phase1_r11_high_precision.py) · [`scripts/test_vocabulary_prefilters.py`](../scripts/test_vocabulary_prefilters.py) |
| [`scripts/vocab_translator.py`](../scripts/vocab_translator.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_vocab_translator.py`](../scripts/test_vocab_translator.py) · [`scripts/test_vocab_parity_and_quality.py`](../scripts/test_vocab_parity_and_quality.py) · [`scripts/test_phase1_hardening.py`](../scripts/test_phase1_hardening.py) · [`scripts/test_phase1_r2_fixes.py`](../scripts/test_phase1_r2_fixes.py) · [`scripts/test_phase1_r3_fixes.py`](../scripts/test_phase1_r3_fixes.py) · [`scripts/test_phase1_r4_precision.py`](../scripts/test_phase1_r4_precision.py) · [`scripts/test_phase1_r5_closure.py`](../scripts/test_phase1_r5_closure.py) · [`scripts/test_phase1_r6_audit_closure.py`](../scripts/test_phase1_r6_audit_closure.py) · [`scripts/test_phase1_r7_review_hardening.py`](../scripts/test_phase1_r7_review_hardening.py) |
| [`scripts/voice_audio_pipeline.py`](../scripts/voice_audio_pipeline.py) | Python 3.12+ | 11 | 1 | 11 | [`scripts/test_voice_audio_pipeline.py`](../scripts/test_voice_audio_pipeline.py) |
| [`scripts/vork_pipeline.py`](../scripts/vork_pipeline.py) | Python 3.12+ | 9 | 0 | 14 | [`scripts/test_vork_pipeline.py`](../scripts/test_vork_pipeline.py) |
| [`scripts/vrm1_rig_guards.py`](../scripts/vrm1_rig_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 4 | [`scripts/test_vrm1_rig_guards.py`](../scripts/test_vrm1_rig_guards.py) |
| [`scripts/wiki_sync.py`](../scripts/wiki_sync.py) | Python 3.12+ | 5 | 0 | 25 | [`scripts/test_wiki_sync.py`](../scripts/test_wiki_sync.py) |
| [`scripts/yarn_manuscript_gate.py`](../scripts/yarn_manuscript_gate.py) | Python 3.12+ | 3 | 1 | 13 | [`scripts/test_yarn_manuscript_gate.py`](../scripts/test_yarn_manuscript_gate.py) |
| [`scripts/comment_rules.ts`](../scripts/comment_rules.ts) | Node 24 TypeScript | 0 (flags) | 0 | 4 exports | [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs) |
| [`scripts/humanoit_cleanroom_bridge.mjs`](../scripts/humanoit_cleanroom_bridge.mjs) | Node 24 ESM | 6 | 0 | 10 exports | [`scripts/test_humanoit_cleanroom_bridge.mjs`](../scripts/test_humanoit_cleanroom_bridge.mjs) |
| [`scripts/humanoit_rig_physics_bridge.mjs`](../scripts/humanoit_rig_physics_bridge.mjs) | Node 24 ESM | 8 | 0 | 7 exports | [`scripts/test_humanoit_rig_physics_bridge.mjs`](../scripts/test_humanoit_rig_physics_bridge.mjs) |


## Shared libraries and test fixtures

Use these links to trace a calculation, inspect file handling or find the inputs behind a test. The modules below support other scripts.

### Assets and scene data

- [`scripts/asset_kit_transforms.py`](../scripts/asset_kit_transforms.py) composes glTF node transforms and interpolates quaternion rotations for kit retargeting.
- [`scripts/pipeline_asset_capabilities.py`](../scripts/pipeline_asset_capabilities.py) infers asset category, rigging, animation and humanoid support from candidate descriptions and capability tags.
- [`scripts/pipeline_gltf_container.py`](../scripts/pipeline_gltf_container.py) reads glTF and GLB containers and returns the JSON document with its buffers.
- [`scripts/pipeline_mesh_checks.py`](../scripts/pipeline_mesh_checks.py) checks `gltfpack` 14-bit quantization weld risks (`check_gltfpack_quantization_weld`) and closed-shell winding orientation (`check_shell_winding_consistency`).
- [`scripts/pipeline_mesh_order.py`](../scripts/pipeline_mesh_order.py) uses quantized positions and mesh connectivity to order coincident vertices for reproducible comparisons.
- [`scripts/vrm_neck_vertices.py`](../scripts/vrm_neck_vertices.py) checks inline neck vertices for finite position and normal components before seam analysis.
- [`scripts/pipeline_vork_scene.py`](../scripts/pipeline_vork_scene.py) follows nested Vork scene nodes and reports missing file references without launching a renderer.
- [`scripts/humanoit_cleanroom_paths.py`](../scripts/humanoit_cleanroom_paths.py) checks extraction boundaries and retries directory moves when Windows briefly locks the source.
- [`scripts/humanoit_io.mjs`](../scripts/humanoit_io.mjs) walks cleanroom files and reads accessor values using the buffer view and byte stride.

### Media and release checks

- [`scripts/pipeline_color_metrics.py`](../scripts/pipeline_color_metrics.py) implements Sharma-Wu-Dalal CIEDE2000 color difference (`srgb_to_lab`, `ciede2000_lab`, `ciede2000_rgb`), `O(W*H)` `7x7` integral-image windowed SSIM (`integral_windowed_ssim`, `audit_integral_ssim`), and pale-vs-deep complexion contrast parity (`audit_complexion_contrast_parity`).
- [`scripts/pipeline_cube_lut.py`](../scripts/pipeline_cube_lut.py) inspects a color lookup table?s dimensions, numeric entries and domain.
- [`scripts/pipeline_flash_duration.py`](../scripts/pipeline_flash_duration.py) measures sustained flashing from transition frames, frame rate and the duration threshold.
- [`scripts/pipeline_mobile_soak.py`](../scripts/pipeline_mobile_soak.py) classifies mobile GPU renderers (`classify_gpu_renderer`), checks Android JNI entrypoints (`check_android_jni_entry`), and audits device soak traces (`audit_device_soak`, always setting `origin_verified: false`).
- [`scripts/pipeline_pcm_wav.py`](../scripts/pipeline_pcm_wav.py) reads and writes PCM WAV samples and handles both 16-bit and 24-bit input.
- [`scripts/pipeline_shader_checks.py`](../scripts/pipeline_shader_checks.py) checks HLSL `line` identifier, negative-base `pow(sin(...))`, and `[patchconstantfunc]` early-return hazards (`check_hlsl_and_pow_hazards`, `audit_shader_batch`) plus 8-byte header sniffing (`sniff_frame_format`) and streaming `<= 2`-live-frame PSE auditing (`stream_pse_directory`).
- [`scripts/pipeline_voice_qc.py`](../scripts/pipeline_voice_qc.py) checks Git LFS pointers, YIN median F0 vocal bands, warmth/air spectral ratios, loop seam clicks, 6D cast separation, picture-cut WPM cues, and booth clock drift.
- [`scripts/pipeline_message_syntax.py`](../scripts/pipeline_message_syntax.py) matches nested braces and separates MessageFormat arguments without splitting nested patterns.
- [`scripts/pipeline_hunyuan_regions.py`](../scripts/pipeline_hunyuan_regions.py) normalizes release regions for Hunyuan preflight, including aliases for South Korea.
- [`scripts/pipeline_release_packaging.py`](../scripts/pipeline_release_packaging.py) checks SteamPipe packaging settings and 16 KiB alignment of ELF load segments.

### Simulation and studio tooling

- [`scripts/jump_physics.py`](../scripts/jump_physics.py) simulates a jump at fixed or variable time steps to compare peak height across frame rates.
- [`scripts/pipeline_experiment_stats.py`](../scripts/pipeline_experiment_stats.py) checks experiment allocation ratios, adjusts outcomes with CUPED and evaluates sequential evidence.
- [`scripts/optimizer_identity.py`](../scripts/optimizer_identity.py) identifies the builder behind an optimization result using a supplied version or the function and its captured values.
- [`scripts/done_delivery_gates.py`](../scripts/done_delivery_gates.py) validates delivery records, checks completion scores and formats the owner review.
- [`scripts/comment_rules_paths.ts`](../scripts/comment_rules_paths.ts) resolves changed Git paths from the repository root and filters out ignored files.
- [`scripts/desktop_computer_use_guards.py`](../scripts/desktop_computer_use_guards.py) enforces pure-stdlib G1–G6 desktop computer-use guardrails (process allowlists, mixed-case OR sentinel title-regex checks, escape-chord and control/surrogate filtering, rate budgets, cursor kill-switches, and `AuditLogger` outside `game/`).
- [`scripts/desktop_computer_use_win32.py`](../scripts/desktop_computer_use_win32.py) wraps Win32 `ctypes` window inspection and synthetic input (`INPUT` struct size checks, Per-Monitor DPI v2, `WindowFromPoint` occlusion, cursor-landing verification, and UTF-16-LE surrogate encoding).
- [`scripts/studio_shell_commands.py`](../scripts/studio_shell_commands.py) splits quoted shell commands into segments to identify which script a command invokes.

### Reusable test inputs

- [`scripts/gameplay_benchmark_ext.py`](../scripts/gameplay_benchmark_ext.py) scores 4-stage 3AGameFactory-GameBench pipelines (`score_four_stage_benchmark`), evaluates UniGameBench trajectory checkpoints (`evaluate_trajectory_checkpoints`), and runs the 6-fault closed-loop injection suite (`run_fault_injection_suite`).
- [`scripts/memory_store_io.py`](../scripts/memory_store_io.py) and [`scripts/memory_tx_io.py`](../scripts/memory_tx_io.py) handle atomic store persistence, evidence SHA-256 verification, and transactional journal recovery for `scripts/agent_memory.py`.
- [`scripts/perception_io.py`](../scripts/perception_io.py) provides strict CRC-32 PNG and PPM `P6`/`P3` RGBA decoding, frame caching, and safe JSON/path I/O for `scripts/gameplay_perception.py` and `scripts/closed_loop_playtester.py`.
- [`scripts/playtest_sim.py`](../scripts/playtest_sim.py) and [`scripts/playtest_oracles.py`](../scripts/playtest_oracles.py) provide the deterministic `PlaytestSim` environment, 6-point Health Potion save-reload oracle, and delta-minimization helpers for `scripts/closed_loop_playtester.py`.
- [`scripts/studio_benchmark_fixtures.py`](../scripts/studio_benchmark_fixtures.py) builds small images, audio samples, fonts, lookup tables and packaging examples for studio benchmarks.
- [`scripts/studio_bridge_fixture.mjs`](../scripts/studio_bridge_fixture.mjs) creates temporary cleanroom inputs and a file manifest for the Node bridge tests.
- [`scripts/test_vocab_support.py`](../scripts/test_vocab_support.py) shares staging route comparisons, vocabulary parity checks and bundle timing assertions.
## `scripts/agent_memory.py`

- **File**: [`scripts/agent_memory.py`](../scripts/agent_memory.py) · **Tests**: [`scripts/test_agent_memory.py`](../scripts/test_agent_memory.py)
- **Purpose**: Evidence-backed episodic agent memory and RSIGames-Play / Lumine 2 action receipt CLI with atomic store persistence (`memory_store_io.py`, `memory_tx_io.py`), SHA-256 evidence digest verification, commit-SHA invalidation, TTL expiry, and receipt-conflict audits.
- **Public Functions**: `load_store()`, `save_store()`, `validate_entry()`, `record_entry()`, `query_entries()`, `invalidate_entries()`, `audit_store()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--current-commit-sha`, `--format`, `--now`, `--store`, `--strict` |
| `invalidate` | `--entry-id`, `--format`, `--keep-commit-sha`, `--now`, `--old-commit-sha`, `--reason`, `--scope`, `--store` |
| `query` | `--commit-sha`, `--format`, `--include-invalidated`, `--kind`, `--now`, `--scope`, `--store` |
| `record` | `--authoritative-receipt`, `--build-id`, `--commit-sha`, `--entry`, `--evidence-path`, `--evidence-sha256`, `--expires-at`, `--format`, `--id`, `--kind`, `--now`, `--scope`, `--source-role`, `--store`, `--subject-key`, `--summary`, `--tags`, `--verified-outcome` |

## `scripts/agent_scope.py`

Run `python -IB scripts/agent_scope.py --role game_programmer --base HEAD` to audit staged, unstaged and nonignored untracked paths against the role's write globs and protected paths from the base commit. Use `--staged` instead of `--base HEAD` to check only staged changes against HEAD. Hooks use `--if-assigned` in place of `--role` and skip the audit when `STUDIO_ROLE` is unset.

Public functions include `git()`, `unique_keys()`, `authority()`, `diff_paths()`, `changed_paths()`, `matches()`, `violation()`, `audit()`, `build_parser()` and `main()`.

## `scripts/ai_asset_benchmark.py`

- **File**: [`scripts/ai_asset_benchmark.py`](../scripts/ai_asset_benchmark.py) · **Tests**: [`scripts/test_ai_asset_benchmark.py`](../scripts/test_ai_asset_benchmark.py)
- **Purpose**: AI 3D, retopology, rigging, and motion benchmark CLI evaluating single runs and baseline/candidate comparisons against `studio/benchmarks/ai_3d_reference_suite.json`, hardware VRAM profiles (`local_rtx5080_16gb` vs `colab_g4_96gb`), 10 metric families, and SHA-256 hash-chained 12-stage `scripts/character_art.py` acceptance receipts.
- **Public Functions**: `compute_receipt_digest()`, `verify_receipt()`, `evaluate_run()`, `compare_runs()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `compare` | `--baseline`, `--candidate`, `--format`, `--output`, `--suite` |
| `evaluate-run` | `--format`, `--input`, `--output`, `--suite` |
| `verify-receipt` | `--expected-stages`, `--format`, `--input` |

## `scripts/ai_asset_metrics.py`

- **File**: [`scripts/ai_asset_metrics.py`](../scripts/ai_asset_metrics.py) · **Tests**: [`scripts/test_ai_asset_benchmark.py`](../scripts/test_ai_asset_benchmark.py)
- **Purpose**: Pure-stdlib evaluators for the 10 mandatory AI asset benchmark metric families (`silhouette_iou`, `chamfer_normal`, `atlasfield_topology`, `quadloom_retopo`, `uv_packing`, `relighting_delta`, `rig_lbs_weights`, `manybody_motion`, `engine_import`, `cost_per_accepted_asset`).
- **Public Functions**: `evaluate_silhouette_iou()`, `evaluate_chamfer_normal()`, `evaluate_atlasfield_topology()`, `evaluate_quadloom_retopo()`, `evaluate_uv_packing()`, `evaluate_relighting_delta()`, `evaluate_rig_lbs_weights()`, `evaluate_manybody_motion()`, `evaluate_engine_import()`, `evaluate_cost_per_accepted_asset()`, `evaluate_all_metrics()`

## `scripts/asset_kit_retarget.py`

- **File**: [`scripts/asset_kit_retarget.py`](../scripts/asset_kit_retarget.py) · **Tests**: [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py)
- **Public Functions**: `audit_vrm_meta()`, `inspect_3d_asset()`, `validate_foot_slide_and_root_motion()`, `retarget_animation_library()`, `normalize_modular_kit()`, `normalize_style_to_m0()`, `build_local_asset_catalog()`, `query_local_asset_catalog()`

## `scripts/asset_pipeline.py`

- **File**: [`scripts/asset_pipeline.py`](../scripts/asset_pipeline.py) · **Tests**: [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py)
- **Public Classes**: `LicenseDecision`, `AssetCandidate`
- **Public Functions**: `normalize_spdx()`, `classify_license()`, `check_ripped_or_fan_only_ip()`, `validate_license_terms_sidecar()`, `check_unsafe_pickle_files()`, `slugify_snake()`, `slugify_pascal()`, `format_asset_name()`, `sha256_file()`, `sha256_text()`, `compute_license_snapshot_sha256()`, `is_blocked_ai_generator()`, `md5_file()`, `check_robots_allowed()`, `http_request_bytes()`, `http_get_json()`, `download_file()`, `search_patch()`, `search_polyhaven()`, `search_ambientcg()`, `search_curated_packs()`, `search_kenney_github()`, `search_polypizza()`, `search_smithsonian()`, `search_sketchfab()`, `filter_candidates()`, `manifest_paths()`, `load_manifest()`, `save_manifest_and_notices()`, `build_director_legal_flag()`, `format_director_legal_alert_stderr()`, `generate_director_legal_brief()`, `upsert_manifest_entry()`, `stage_dir_for()`, `write_engine_sidecar()`, `copy_quarantined_to_engine()`, `fetch_patch_asset()`, `fetch_polyhaven_asset()`, `fetch_ambientcg_asset()`, `fetch_kenney_github_asset()`, `fetch_polypizza_asset()`, `fetch_smithsonian_asset()`, `ingest_local_asset()`, `copy_asset()`, `convert_model_local_blender()`, `verify_manifest()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `catalog` | `--animated`, `--category`, `--engine`, `--humanoid`, `--max-tier`, `--max-tris`, `--modular-kit`, `--project-root`, `--query`, `--rigged`, `--tag` |
| `convert` | `--asset-id`, `--blender-bin`, `--engine`, `--ground-pivot`, `--project-root` |
| `copy` | `--as`, `--console-safe`, `--engine`, `--project-root`, `--unmodified` |
| `fetch` | `--all-lods`, `--allow-ai`, `--api-key`, `--as`, `--attribute`, `--console-safe`, `--engine`, `--format`, `--project-root`, `--provider`, `--res`, `--variant` |
| `ingest-local` | `--ai-generated`, `--ai-seed`, `--as`, `--author`, `--c2pa`, `--c2pa-manifest`, `--category`, `--console-safe`, `--engine`, `--entity-type`, `--generator-model`, `--id`, `--kit-grid-m`, `--license`, `--license-snapshot-file`, `--license-terms`, `--lora-provenance`, `--modular-kit`, `--project-has-political`, `--project-has-sexual`, `--project-has-violence`, `--project-root`, `--seed`, `--source-url`, `--strict-rig`, `--tag`, `--trademark-notes`, `--type` |
| `inspect` | `--engine`, `--entity-type`, `--project-has-political`, `--project-has-sexual`, `--project-has-violence` |
| `legal-brief` | `--fail-on-review-required`, `--format`, `--output`, `--project-root` |
| `normalize-kit` | `--blender-bin`, `--emit-script`, `--engine`, `--execute`, `--grid-m`, `--kit-name`, `--output-catalog`, `--project-root` |
| `normalize-style` | `--m0-ref`, `--strength`, `--surface-extent-m` |
| `profiles` | `--help` |
| `retarget-anim` | `--blender-bin`, `--emit-script`, `--engine`, `--execute` |
| `search` | `--allow-ai`, `--animated`, `--api-key`, `--category`, `--console-safe`, `--humanoid`, `--json`, `--license`, `--limit`, `--max-tris`, `--modular-kit`, `--provider`, `--rigged`, `--source`, `--type` |
| `verify` | `--allow-ai`, `--console-safe`, `--mode`, `--project-root` |

## `scripts/asset_staging.py`

- **File**: [`scripts/asset_staging.py`](../scripts/asset_staging.py) · **Tests**: [`scripts/test_asset_staging.py`](../scripts/test_asset_staging.py)
- **Purpose**: Screens staging directories against scratch/unsafe extensions, oversized JSON, and bulk 4K PNGs, audits DVC 3.67 `folder/?*` vs `folder/*` `.gitignore` patterns, and performs sibling-temp atomic ZIP/file publication with traversal/symlink/casefold guards and rollback on manifest failure.
- **Public Functions**: `sha256_file()`, `zip_relative_path()`, `assert_distinct_casefold_paths()`, `screen_staging()`, `audit_gitignore_dvc()`, `stage_atomic_publish()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-gitignore-dvc` | `--format`, `--gitignore`, `--repo-root` |
| `screen-staging` | `--allow-locked-4k-refs`, `--format`, `--max-json-bytes`, `--max-total-gib` |
| `stage-atomic` | `--asset-id`, `--dest-dir`, `--engine`, `--format`, `--manifest`, `--max-bytes`, `--project-root`, `--provider`, `--source` |

## `scripts/blender_character_worker.py`

- **File**: [`scripts/blender_character_worker.py`](../scripts/blender_character_worker.py) · **Tests**: [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- **Purpose**: Headless Blender `5.2+/5.3` execution worker running mandatory `bmesh` sanitization, semantic `.sculpt_face_set` tagging, `QRemeshify` (`Quadwild` Bi-MDF ctypes) with `quadriflow_remesh` (`use_mesh_symmetry`) + QEM decimation routing, `SHRINKWRAP` + `DATA_TRANSFER` custom normals, locked `TRIANGULATE`, and engine-safe PNG GLB export.
- **Public Functions**: `resolve_qremeshify_dir()`, `build_quadriflow_kwargs()`, `build_export_kwargs()`, `execute_blender_job()`, `main()`

## `scripts/blender_cv_hillclimb.py`

- **File**: [`scripts/blender_cv_hillclimb.py`](../scripts/blender_cv_hillclimb.py) · **Tests**: [`scripts/test_blender_cv_hillclimb.py`](../scripts/test_blender_cv_hillclimb.py)
- **Purpose**: Out-of-process Blender 5.3 -> host Python CV depth/normal hill-climb runner and Default-FAIL anti-tamper gate delegating `.npy`/PNG depth, normal, and symmetry-dent evaluation to `scripts/cv_depth_oracle.py` (`validate_outside_game`, `PREFLIGHT_BLOCKED` circuit breaker, atomic `os.replace` on `KEEP`, rollback on `REVERT`, damping + taboo cooldown).
- **Public Classes**: `IterationOutcome`, `HillClimbRunner`
- **Public Functions**: `load_depth_npy()`, `validate_outside_game()`, `validate_directive_key()`, `parse_command_template()`, `render_command_argv()`, `atomic_copy_file()`, `create_fresh_evidence_dir()`, `evaluate_preflight_qa()`, `hill_climb_gate()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `run-step` | `--best-blend`, `--curr-depth-npy`, `--curr-normal`, `--damp-factor`, `--depth-tol-mm`, `--emit-directives`, `--error-threshold`, `--evidence-root`, `--initial-error`, `--max-asym-px`, `--max-iters`, `--min-qa-score`, `--min-step-scale`, `--normal-tol-deg`, `--out-json`, `--patience`, `--qa-cmd`, `--qa-json`, `--step-cmd`, `--taboo-cooldown`, `--target-depth-npy`, `--target-normal`, `--work-blend` |
| `verify-gate` | `--compare-json`, `--curr-depth-npy`, `--curr-json`, `--curr-normal`, `--depth-tol-mm`, `--emit-directives`, `--gap-json`, `--max-asym-px`, `--max-clip-pct`, `--normal-p95-deg`, `--normal-tol-deg`, `--out-json`, `--prev-json`, `--target-depth-npy`, `--target-normal` |

## `scripts/calibration_diff_oracle.py`

- **File**: [`scripts/calibration_diff_oracle.py`](../scripts/calibration_diff_oracle.py) · **Tests**: [`scripts/test_calibration_diff_oracle.py`](../scripts/test_calibration_diff_oracle.py)
- **Purpose**: Pure-stdlib 8-view turnaround camera calibration, signed silhouette diff PNG emission, vertical-band IoU/chamfer metrics, and multimodal Sobel/depth/normal diff oracle wired into `scripts/visual_pipeline.py`.
- **Public Functions**: `encode_png()`, `decode_png_rgba()`, `emit_signed_diff_map()`, `compute_band_metrics()`, `compute_chamfer_mm()`, `audit_multimodal_diff()`, `calibrate_eight_views()`, `enrich_silhouette_result()`, `register_oracle_subparsers()`, `run_oracle_command()`

## `scripts/character_face_wrap.py`

- **File**: [`scripts/character_face_wrap.py`](../scripts/character_face_wrap.py) · **Tests**: [`scripts/test_character_face_wrap.py`](../scripts/test_character_face_wrap.py)
- **Purpose**: Model-first facial normal smoothing (tilted-ellipsoid custom normals), 2D/3D landmark socket anchor emission (layered eye/brow/mouth cards without destructive full-head Shrinkwrap cages), and non-destructive pure-stdlib Thin-Plate Spline `TEXCOORD_1` binary GLB remapping preserving `POSITION` and `TEXCOORD_0` byte-identical.
- **Public Functions**: `compute_ellipsoid_face_normals()`, `estimate_geometric_face_landmarks()`, `map_2d_keypoints_to_3d()`, `build_facial_socket_anchors()`, `fit_tps()`, `remap_uv1_coords()`, `load_contract_landmarks()`, `read_glb()`, `write_glb()`, `remap_glb_uv1()`

## `scripts/character_mesh_segment.py`

- **File**: [`scripts/character_mesh_segment.py`](../scripts/character_mesh_segment.py) · **Tests**: [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- **Purpose**: Clean-room pure-stdlib pose/scale normalization, anatomical profile Z-bands (`stylized_humanoid`, `realistic_humanoid`, `chibi`, `custom`), multi-view mask voting, dihedral/albedo-gradient MRF smoothing, `.sculpt_face_set` ID tagging, and protected `eyes` UV mask invariance.
- **Public Functions**: `normalize_positions()`, `compute_face_geometry()`, `classify_face_priors()`, `smooth_labels_mrf()`, `build_segmentation_plan()`

## `scripts/character_retopo_guards.py`

- **File**: [`scripts/character_retopo_guards.py`](../scripts/character_retopo_guards.py) · **Tests**: [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- **Purpose**: Approved `.safetensors` segmentation/landmark catalog (`florence-2-large`, `grounding-dino-base`, `sam-2.1`, `hysts-anime-face-detector`, `holopart`, `qremeshify-quadwild-bimdf`, `instant-meshes`), hard-blocked NC/geo-restricted/pickle retopo traps (`p3-sam`, `partpacker`, `samesh`, `segformer-b2-clothes`, `schp`, `insightface`, `edgerunner`, `bpt`, `exoside-quad-remesher-headless`), and engine glTF extension audits.
- **Public Functions**: `canonicalize_model_name()`, `check_weight_path_safety()`, `audit_character_retopo_config()`

## `scripts/character_retopo_pipeline.py`

- **File**: [`scripts/character_retopo_pipeline.py`](../scripts/character_retopo_pipeline.py) · **Tests**: [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- **Purpose**: Engine-agnostic (`godot|unity|unreal|web|custom`) CLI orchestrating headless Blender `5.2+` semantic part segmentation, part-class hybrid retopology (`QRemeshify` / `quadriflow_remesh` / `QEM`), model-first facial polish, non-destructive `TEXCOORD_1` TPS remap, and `rig_pipeline.py` validation.
- **Public Functions**: `resolve_blender_binary()`, `build_pipeline_plan()`, `run_blender_worker_job()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--engine`, `--model`, `--weight` |
| `face-polish` | `--allow-web-webp`, `--blender-bin`, `--contract`, `--engine`, `--landmark-space`, `--landmarks`, `--landmarks-out`, `--no-qremeshify`, `--profile`, `--report-out`, `--skip-rig-validate`, `--target-tris` |
| `plan` | `--allow-web-webp`, `--blender-bin`, `--engine`, `--no-qremeshify`, `--profile`, `--target-tris` |
| `remap-uv1` | `--contract`, `--landmark-space`, `--landmarks`, `--no-flip-v` |
| `retopo` | `--allow-web-webp`, `--blender-bin`, `--contract`, `--engine`, `--landmark-space`, `--landmarks`, `--landmarks-out`, `--no-qremeshify`, `--profile`, `--report-out`, `--skip-rig-validate`, `--target-tris` |
| `run-all` | `--allow-web-webp`, `--blender-bin`, `--contract`, `--engine`, `--landmark-space`, `--landmarks`, `--landmarks-out`, `--no-qremeshify`, `--profile`, `--report-out`, `--skip-rig-validate`, `--target-tris` |
| `segment` | `--allow-web-webp`, `--blender-bin`, `--contract`, `--engine`, `--landmark-space`, `--landmarks`, `--landmarks-out`, `--no-qremeshify`, `--profile`, `--report-out`, `--skip-rig-validate`, `--target-tris` |

## `scripts/check_repository.py`

Shared modules: `scripts/repository_discovery.py` extracts CLI specifications from the syntax tree, `scripts/repository_frontmatter.py` parses profiles, and `scripts/contract_reader.py` loads contract data and resolves ancestry without importing the orchestrator. [`scripts/test_rehab_discovery.py`](../scripts/test_rehab_discovery.py) checks for import cycles and verifies discovery when skill files are unreadable.

- **File**: [`scripts/check_repository.py`](../scripts/check_repository.py) · **Tests**: [`scripts/test_check_repository.py`](../scripts/test_check_repository.py)
- **Public Functions**: `strip_fenced_code()`, `has_unrendered_template()`, `parse_markdown_sections_detailed()`, `parse_markdown_sections()`, `parse_frontmatter()`, `roster_entries()`, `validate_versions()`, `validate_3d_pipeline_manifest()`, `validate_gamedev_ecosystem_manifest()`, `validate_settings_json()`, `validate_commands_toml()`, `validate_model_catalog()`, `validate_wiki_docs()`, `validate()`

## `scripts/check_test_independence.py`

- **File**: [`scripts/check_test_independence.py`](../scripts/check_test_independence.py) · **Tests**: [`scripts/test_assertion_independence.py`](../scripts/test_assertion_independence.py)
- **Purpose**: Static AST/source scanner detecting circular bound-clamps (`max`/`min`), lockstep assertion counters in Python tests, and fixed-array length self-comparisons in C# tests.
- **Public Functions**: `scan_python_source()`, `scan_csharp_source()`, `discover_test_files()`, `scan_repository()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `scan` | `--format`, `--paths`, `--repo-root` |

## `scripts/ci_local.py`

Runs the pull-request CI jobs from `.github/workflows` on the local machine by reading the workflow files directly, so local runs match GitHub. GitHub skips these jobs for the repository owner, who runs them here instead (Linux jobs from Linux/WSL/macOS, Windows jobs from PowerShell). Usage: `python scripts/ci_local.py [--list] [--job ID] [--base BRANCH] [--keep-going]`.

Public API: `parse_jobs`, `gating_workflows`, `expand`, `main`

## `scripts/closed_loop_3d_driver.py`

- **File**: [`scripts/closed_loop_3d_driver.py`](../scripts/closed_loop_3d_driver.py) · **Tests**: [`scripts/test_closed_loop_3d_driver.py`](../scripts/test_closed_loop_3d_driver.py)
- **Purpose**: Deterministic batched CMA-ES closed-loop 3D parameter optimizer and DSL linter pairing `scripts/parametric_3d_dsl.py` with multi-view ortho/oblique silhouette diff scoring and DAG cache lookup.
- **Public Classes**: `BatchedCMAES`
- **Public Functions**: `render_mesh_view()`, `render_mesh_ortho_and_oblique()`, `optimize_component()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `lint-dsl` | `<recipe_path>` |
| `optimize` | `--cache-dir`, `--out`, `--spec` |

## `scripts/closed_loop_playtester.py`

- **File**: [`scripts/closed_loop_playtester.py`](../scripts/closed_loop_playtester.py) · **Tests**: [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py)
- **Purpose**: Closed-loop autonomous gameplay verification CLI running deterministic `PlaytestSim` perception-action-verify cycles (`playtest_sim.py`, `playtest_oracles.py`), 6-point Health Potion save-reload and 6-fault self-test suites (`gameplay_benchmark_ext.py`), input-tape minimization (`minimize-tape`), and evidence-backed memory logging (`agent_memory.py`).
- **Public Functions**: `run_closed_loop_cycle()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `minimize-tape` | `--format`, `--now`, `--target-defect`, `--trace` |
| `run-scenario` | `--build-id`, `--commit-sha`, `--format`, `--memory-store`, `--now`, `--scenario` |
| `self-test` | `--format` |

## `scripts/colab_compute_guards.py`

- **File**: [`scripts/colab_compute_guards.py`](../scripts/colab_compute_guards.py) · **Tests**: [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) · **Rule**: [`.agents/rules/colab-blackwell-compute.md`](../.agents/rules/colab-blackwell-compute.md)
- **Purpose**: Shared Google Colab `G4` Blackwell (`96 GB sm_120`, `~8.8–9.0 CU/hr`) vs local Windows RTX 5080 (`16 GB`, `0 CU`) vs `L4` (`24 GB`) compute capability metadata, `colab-safe-run -Gpu G4` / `colab-operator` credit-guard directives, and `build_capability_map` / `route_pipeline` / `build_delegation_brief` injectors across all 14 visual/rig/anim/audio compute roles.
- **Public Functions**: `get_colab_blackwell_directive()`, `colab_compute_for_pipeline()`, `format_colab_compute_markdown_lines()`

## `scripts/cv_depth_oracle.py`

- **File**: [`scripts/cv_depth_oracle.py`](../scripts/cv_depth_oracle.py) · **Tests**: [`scripts/test_cv_depth_oracle.py`](../scripts/test_cv_depth_oracle.py)
- **Purpose**: Multi-view float32 `.npy` (`allow_pickle=False`) and PNG depth/normal residual evaluator (`depth <= 0.35 mm`, `normal <= 4.5°`), bilateral symmetry dent detector (`<= 4.0 px`), and ranked regional sculpt-directive emitter with optional `cv2`/`numpy` acceleration and pure-stdlib fallback.
- **Public Functions**: `resolve_cv_backend()`, `save_depth_npy()`, `save_normal_npy()`, `load_npy()`, `load_depth_npy()`, `load_normal_grid()`, `evaluate_depth_residual()`, `evaluate_normal_residual()`, `evaluate_symmetry_dent()`, `emit_edit_directives()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `compare-depth` | `--backend`, `--depth-tol-mm`, `--mask`, `--min-coverage`, `--out-json`, `--unit-scale-mm` |
| `compare-normals` | `--backend`, `--mask`, `--min-coverage`, `--normal-tol-deg`, `--out-json` |
| `emit-directives` | `--backend`, `--curr-depth-npy`, `--curr-normal`, `--depth-tol-mm`, `--max-asym-px`, `--min-area-px`, `--normal-tol-deg`, `--out-json`, `--part-id-map`, `--part-labels`, `--target-depth-npy`, `--target-normal`, `--top-k`, `--unit-scale-mm` |

## `scripts/desktop_computer_use_guards.py`

- **File**: [`scripts/desktop_computer_use_guards.py`](../scripts/desktop_computer_use_guards.py) · **Tests**: [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py)
- **Purpose**: Pure-stdlib G1–G6 desktop computer-use guardrails enforcing `--allow-process`, mixed-case OR sentinel `--allow-title-regex` rejection, strict 5-tool surface, escape-chord and control/surrogate filtering, action-rate budgets, cursor kill-switches, and append-only `AuditLogger` outside `game/`.
- **Public Classes**: `AuditLogger`
- **Public Functions**: `validate_allow_processes()`, `validate_title_regex()`, `reject_unscoped_target()`, `validate_rate_budget()`, `normalize_key_token()`, `validate_key_chord()`, `validate_text_input()`, `validate_wait_seconds()`, `check_cursor_safety()`, `clamp_client_coords()`, `validate_audit_path()`

## `scripts/desktop_computer_use_mcp.py`

- **File**: [`scripts/desktop_computer_use_mcp.py`](../scripts/desktop_computer_use_mcp.py) · **Tests**: [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py)
- **Purpose**: Opt-in hardened Win32 window-jailed desktop computer-use MCP server (wired disabled-by-default in `.agents/plugins/desktop-computer-use/mcp_config.json`) exposing a strict 5-tool surface (`snapshot_window`, `click`, `type_text`, `press_keys`, `wait`) with G1–G6 guardrails and append-only JSONL audit logging outside `game/`.
- **Public Classes**: `JailedComputerUseServer`
- **Public Functions**: `build_parser()`, `main()`
- **CLI Flags**: `--allow-process`, `--allow-title-regex`, `--audit-dir`, `--audit-log`, `--list-tools`, `--max-actions`, `--min-action-interval-s`

## `scripts/desktop_computer_use_win32.py`

- **File**: [`scripts/desktop_computer_use_win32.py`](../scripts/desktop_computer_use_win32.py) · **Tests**: [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py)
- **Purpose**: Win32 `ctypes` window inspection and `SendInput` wrapper with `INPUT` struct size verification, Per-Monitor DPI v2 coordinates, `WindowFromPoint` occlusion checks, cursor-landing validation, and UTF-16-LE surrogate encoding.
- **Public Classes**: `GuardrailViolation`, `WindowInfo`, `Win32Provider`, `POINT`, `RECT`, `MOUSEINPUT`, `KEYBDINPUT`, `HARDWAREINPUT`, `INPUT_UNION`, `INPUT`, `LiveWin32Provider`
- **Public Functions**: `encode_utf16_code_units()`

## `scripts/done_contract.py`

- **File**: [`scripts/done_contract.py`](../scripts/done_contract.py) · **Tests**: [`scripts/test_done_contract.py`](../scripts/test_done_contract.py) · **Data**: `studio/done_contract.json`
- **Purpose**: Recursive "What Done Means" tree (product → milestone → card → task). Every node is scored by one formula: `done_score = min(criterion scores)`; a node is `DONE` if and only if `done_score >= 9.0`. Grade criteria use `grading_rubric.py` final scores and count only when `author_role` is the node owner and the reviewer is `production_orchestrator`, `qa_lead`, or a grading subagent they spawned (`grader_spawned_by`); handoff criteria require a graded `PASS` under the same rule; artifact/command criteria are pass/fail gates. `deliver` latches a DONE node into `game/evidence/deliverables/<id>.deliverable.json` with every tracked file (evidence, artifact lists, `Done-Node: <id>` commit trailers) for owner `review`; editing the node's definition or an owner rejection reopens it. The product root also needs the owner's signature over the product/milestone definition.
- **Public Functions**: `load_contract()`, `write_contract()`, `validate_contract()`, `definition_sha256()`, `owner_approval_status()`, `grader_errors()`, `node_sha256()`, `deliverable_relpath()`, `load_delivery()`, `evaluate_node()`, `evaluate_contract()`, `tracked_files()`, `deliver()`, `owner_review()`, `list_deliveries()`, `format_deliverable_markdown()`, `ancestry()`, `add_task()`, `render_view()`, `sync_docs()`, `check_done_headings()`, `check_workboard_cards()`, `check_grade_setup_writers()`, `check_deliveries()`, `audit_repository()`, `format_evaluation_markdown()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `add-task` | `--artifact`, `--by`, `--check`, `--dry-run`, `--grade`, `--handoff`, `--id`, `--owner`, `--parent`, `--reviewer`, `--title`, `--weight`, `--what` |
| `approve` | `--confirm-owner` |
| `deliver` | `--by`, `--format`, `--node` |
| `evaluate` | `--depth`, `--format`, `--node`, `--run-commands` |
| `report` | `--format`, `--node` |
| `review` | `--accept`, `--confirm-owner`, `--node`, `--note`, `--reject` |
| `show` | `--node` |
| `sync-docs` | `--check` |
| `validate` | *(global `--project-root`, `--contract`)* |

## `scripts/economy_systems_harness.py`

- **File**: [`scripts/economy_systems_harness.py`](../scripts/economy_systems_harness.py) · **Tests**: [`scripts/test_economy_systems_harness.py`](../scripts/test_economy_systems_harness.py)
- **Public Functions**: `pity_prob_at_pull()`, `solve_markov_pity()`, `compute_prd_constant()`, `audit_economy_ruleset()`, `audit_3cs_spec()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-3cs` | `--help` |
| `audit-economy` | `--help` |
| `markov-pity` | `--base-rate`, `--hard-pity`, `--seed`, `--soft-pity`, `--soft-pity-step`, `--trials` |
| `prd-constant` | `--prob` |

## `scripts/engine_ci_helpers.py`

- **File**: [`scripts/engine_ci_helpers.py`](../scripts/engine_ci_helpers.py) · **Tests**: [`scripts/test_engine_ci_helpers.py`](../scripts/test_engine_ci_helpers.py)
- **Purpose**: Cross-OS engine CI helper CLI providing diff-aware Unity EditMode/PlayMode test routing (`route-unity`), deterministic Blender 5.x discovery (`find-blender`), Unity Roslyn `csc.dll` headless compile command assembly (`build-roslyn-cmd`), and Unity batchmode argument hygiene auditing (`audit-unity-args`).
- **Public Functions**: `parse_version_tuple()`, `parse_changed_paths_bytes()`, `collect_git_changed_paths()`, `route_unity_tests()`, `find_blender()`, `locate_unity_roslyn_csc()`, `build_roslyn_command()`, `audit_unity_args()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-unity-args` | `--allow-nographics`, `--args`, `--cmd-json`, `--out-json`, `--workspace-root` |
| `build-roslyn-cmd` | `--csc-dll`, `--define`, `--dotnet-exe`, `--extra-refs`, `--host-os`, `--lang-version`, `--out-dll`, `--out-json`, `--runtime-dir`, `--runtime-version`, `--search-roots`, `--sources`, `--target`, `--unity-editor`, `--write-runtimeconfig` |
| `find-blender` | `--blender-path`, `--host-os`, `--min-version`, `--out-json`, `--search-roots` |
| `route-unity` | `--config-json`, `--git-diff-base`, `--out-json`, `--paths`, `--paths-file`, `--repo-root` |

## `scripts/engine_qa_pipeline.py`

- **File**: [`scripts/engine_qa_pipeline.py`](../scripts/engine_qa_pipeline.py) · **Tests**: [`scripts/test_engine_qa_pipeline.py`](../scripts/test_engine_qa_pipeline.py)
- **Public Functions**: `verify_godot_project()`, `verify_unity_project()`, `verify_unreal_project()`, `verify_web_project()`, `verify_custom_project()`, `decode_ppm_p6()`, `decode_frame()`, `diff_frames()`, `audit_frame_sequence()`, `audit_frametimes()`, `verify_replay_determinism()`, `audit_milestone_gate()`, `audit_focus_graph()`, `audit_pcg_level()`, `audit_netcode_trace()`, `audit_playtest_report()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-focus-graph` | `--help` |
| `audit-frametimes` | `--max-hitches`, `--max-thermal-drift-pct`, `--target-fps` |
| `audit-gate` | `--base-dir` |
| `audit-netcode` | `--help` |
| `audit-pcg` | `--help` |
| `audit-playtest` | `--require-full-panel`, `--require-pass` |
| `audit-sequence` | `--max-chroma-jump`, `--min-luma`, `--min-ssim` |
| `diff-frames` | `--max-changed-pct`, `--min-psnr`, `--min-ssim` |
| `verify-custom` | `--help` |
| `verify-godot` | `--help` |
| `verify-replay` | `--help` |
| `verify-unity` | `--help` |
| `verify-unreal` | `--help` |
| `verify-web` | `--help` |

## `scripts/engine_smoke_runner.py`

- **File**: [`scripts/engine_smoke_runner.py`](../scripts/engine_smoke_runner.py) · **Tests**: [`scripts/test_engine_smoke_runner.py`](../scripts/test_engine_smoke_runner.py)
- **Purpose**: Headless engine smoke runner, local toolchain `doctor` probe (`godot`, `blender`, `rust-blender-mcp`, `gltfpack`, `vork`, `colab`, `forma`, `node`, `npx`, `python` — redacting personal workstation paths), and fail-closed `gltfpack` wrapper enforcing `GAME-001` (`.vrm` excluded) and `GAME-002` (Unity `glTFast 6.2` forbids `-cz`, `-tw`, `-ce khr`). Detects `SCRIPT ERROR:` and `Parse Error:` in Godot output even on exit code `0`.
- **Public Functions**: `redact_personal_paths()`, `probe_doctor()`, `build_smoke_argv()`, `run_smoke()`, `normalize_glb()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `doctor` | `--timeout` |
| `normalize-glb` | `--dry-run`, `--engine`, `--extra-flag`, `--input`, `--output`, `--timeout` |
| `run-smoke` | `--cmd`, `--dry-run`, `--engine`, `--out-report`, `--project-dir`, `--screenshot-out`, `--script`, `--state-out`, `--timeout` |

## `scripts/extended_3d_guards.py`

- **File**: [`scripts/extended_3d_guards.py`](../scripts/extended_3d_guards.py) · **Tests**: [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- **Purpose**: Commercial-safe allowlist (`EXTENDED_3D_COMMERCIAL_MODELS`: manifest-ID parity entries `pixal3d.cpp`/`rust-blender-mcp`/`humanoit-cleanroom`, MIT `partcrafter`, Apache-2.0 `cadquery`, MIT `text-to-cad`, LGPL-2.1 `freecad`, Apache-2.0 `oidn`, MIT `material-maker`, Zlib `armorpaint`/`armortools`/`armory`, Apache-2.0 `materialx`, MIT `three-gpu-pathtracer`, BSD-3 `colmap`, Apache-2.0 `brush`/`brush-3dgs`, MIT `supersplat`, Apache-2.0 `model-viewer`, GPL-3.0/CC0-1.0 `mpfb2`), fail-closed red-list (`EXTENDED_3D_BLOCKED_MODELS`: NC/pickle `rmbg-1.4`/`bria-rmbg-1.4`/`briaai/rmbg-1.4`/`briarmbg`/`inference-partcrafter`/`partcrafter-rmbg`/`partcrafter-bria-rmbg`, 3D-FRONT `partcrafter-scene`, NC/pickle `ml-sharp`/`apple-sharp`/`sharp-3d`, and pickle-only `sam-3d-body`/`sam3d-body`), and `apply_extended_3d_guards()` merged into `scripts/option1_3d_guards.py` and `scripts/visual_pipeline.py`.

## `scripts/extract_humanoit_cleanroom.py`

- **File**: [`scripts/extract_humanoit_cleanroom.py`](../scripts/extract_humanoit_cleanroom.py) · **Tests**: [`scripts/test_modular_character_guards.py`](../scripts/test_modular_character_guards.py)
- **Purpose**: Extracts and SHA-256 verifies the allowlisted MIT/Apache-2.0 `v1.1.0` subset of `azakhary/humanoit` (commit `29ef3b4d429ff6211194d36fe369158e784d0e1c`, including Apache-2.0 GroomLab curl math `lock-curl.js`, MIT eye/iris/lip/anime generators, CUDA-graph NeDO `garment_cuda.py`, and sanitized `src/clothing/export.js`) into `tools/3d-pipeline/humanoit-cleanroom/`, blocking Epic/MetaHuman, NC `SAFE-Hair`/`USC-HairSalon`/`face-parsing`, CC-BY `BodyParts3D`/`LipScan`, restricted addons/library (`Footsie 2`, `Lexi v1`, `public/thumbs/`), and GPL `nedo-blender` payloads, and emits an SPDX 3.0 SBOM.
- **Public Functions**: `build_spdx3_sbom()`, `extract_cleanroom()`, `verify_cleanroom()`, `emit_sbom()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `extract` | `--allow-any-commit`, `--allowlist`, `--dest`, `--expected-commit`, `--source` |
| `sbom` | `--dest`, `--out` |
| `verify` | `--dest` |

## `scripts/ffmpeg_capture.py`

- **File**: [`scripts/ffmpeg_capture.py`](../scripts/ffmpeg_capture.py) · **Tests**: [`scripts/test_ffmpeg_capture.py`](../scripts/test_ffmpeg_capture.py)
- **Purpose**: Deterministic FFmpeg capture builder and runner (`lossless-rgb`, `demo-nvenc`, `window-print`) enforcing `-filter_hw_device gpu` before `hwdownload` and rejecting unsafe binaries, leading-dash flags, URIs, and output paths inside `game/`.
- **Public Functions**: `validate_ffmpeg_bin()`, `validate_output_path()`, `build_lossless_rgb_command()`, `build_demo_nvenc_command()`, `build_window_print_command()`, `build_capture_spec()`, `run_capture()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `build-cmd` | `--crf`, `--draw-mouse`, `--duration`, `--ffmpeg-bin`, `--fps`, `--height`, `--lossless`, `--mode`, `--no-mouse`, `--offset-x`, `--offset-y`, `--output`, `--output-idx`, `--qp`, `--repo-root`, `--width` |
| `capture` | `--crf`, `--draw-mouse`, `--dry-run`, `--duration`, `--ffmpeg-bin`, `--fps`, `--height`, `--lossless`, `--mode`, `--no-mouse`, `--offset-x`, `--offset-y`, `--output`, `--output-idx`, `--qp`, `--repo-root`, `--width` |

## `scripts/game_bootstrap.py`

- **File**: [`scripts/game_bootstrap.py`](../scripts/game_bootstrap.py) · **Tests**: [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py) · [`scripts/test_game_bootstrap_env.py`](../scripts/test_game_bootstrap_env.py)
- **Purpose**: Initializes a fresh `game/` workspace layout (`game/src`, `game/assets/provenance`, `game/data`, `game/evidence/cards`, `game/tests`, Default-FAIL `game/feature_ledger.json`, `PRODUCTION.md` vision fields, optional off-`C:` `--env-root` / `--spannercg` scaffold, and Metric Gym + smoke scripts for `godot`, `web`, `unity`, `unreal`, or `custom`), scaffolds Default-FAIL `handoff.json`/`grade.json` skeletons for `studio/done_contract.json` nodes with non-owner reviewers, and deterministically merges per-role `game/assets/provenance/**/*.provenance.json` shards into `game/assets/visual_provenance.json` and `game/compliance/human_authorship_ledger.json`.
- **Public Functions**: `init_game()`, `scaffold_evidence()`, `merge_provenance()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `init-game` | `--dry-run`, `--engine`, `--env-root`, `--force`, `--genre`, `--mobile`, `--mode`, `--project-root`, `--seed`, `--spannercg`, `--tick-hz`, `--title` |
| `merge-provenance` | `--dry-run`, `--mode`, `--project-root`, `--require-c2pa` |
| `scaffold-evidence` | `--commit-sha`, `--domain`, `--node`, `--overwrite`, `--project-root`, `--reviewer` |

## `scripts/gameplay_perception.py`

- **File**: [`scripts/gameplay_perception.py`](../scripts/gameplay_perception.py) · **Tests**: [`scripts/test_gameplay_perception.py`](../scripts/test_gameplay_perception.py)
- **Purpose**: Semantic HUD-vs-authoritative-state parity auditor (supporting optional `--spec` and `--require-settled` UI rest-state settlement checks, digit readouts, and strict CRC-32 PNG/PPM decoding via `perception_io.py`), Action-History-Overrides-Vision stale-observation detector, and Nostos world-revisit consistency auditor.
- **Public Functions**: `audit_hud_parity()`, `detect_stale_vision()`, `audit_revisit()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-hud-parity` | `--color-tol`, `--field`, `--fill-rgb`, `--format`, `--frame`, `--require-settled`, `--roi`, `--spec`, `--state`, `--tolerance` |
| `audit-revisit` | `--format`, `--max-landmark-drift`, `--min-similarity`, `--trace` |
| `detect-stale-vision` | `--format`, `--frame-change-threshold`, `--min-repeat-streak`, `--trace` |

## `scripts/grading_rubric.py`

- **File**: [`scripts/grading_rubric.py`](../scripts/grading_rubric.py) · **Tests**: [`scripts/test_grading_rubric.py`](../scripts/test_grading_rubric.py)
- **Domains**: `realistic_3d_humanoid`, `stylized_3d_character`, `3d_prop_environment`, `web_app_ui`, `engineering_code`, `writing_narrative_spec`
- **Public Functions**: `detect_model_family()`, `evaluate_grading_report()`, `map_blender_qa_to_defect_flags()`, `audit_blender_qa_json()`, `scaffold_grading_report()`, `format_evaluation_markdown()`, `format_anchors_markdown()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `anchors` | `--domain`, `--format` |
| `audit-qa-json` | `--domain`, `--format` |
| `evaluate` | `--format`, `--pass-threshold`, `--require-cross-family` |
| `scaffold` | `--author`, `--domain`, `--output`, `--reviewer` |

## `scripts/harness_adapter.py`

- **File**: [`scripts/harness_adapter.py`](../scripts/harness_adapter.py) · **Tests**: [`scripts/test_harness_adapter.py`](../scripts/test_harness_adapter.py)
- **Purpose**: Projects canonical `.gemini/{agents,commands,settings.json}` and `.agents/skills/*/SKILL.md` into `.claude/`, `.codex/` (TOML-validated), and `.mcp.json` with strict generated-file markers while refusing to overwrite handwritten or symlinked files.
- **Public Functions**: `scan_agents()`, `scan_skills()`, `build_expected_adapters()`, `is_generated_file()`, `sync_adapters()`, `check_adapters()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `check` | `--format`, `--project-root`, `--root` |
| `sync` | `--dry-run`, `--format`, `--project-root`, `--root` |

## `scripts/hunyuan3d_pipeline.py`

- **File**: [`scripts/hunyuan3d_pipeline.py`](../scripts/hunyuan3d_pipeline.py) · **Tests**: [`scripts/test_hunyuan3d_pipeline.py`](../scripts/test_hunyuan3d_pipeline.py)
- **Public Functions**: `resolve_hunyuan_model()`, `run_preflight()`, `estimate_cost()`, `build_generation_request()`, `execute_tokenhub_request()`, `emit_blender_cleanup_script()`, `register_hunyuan_asset()`, `get_free_local_guide()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `build-request` | `--addon`, `--api-style`, `--execute`, `--export-format`, `--image`, `--image-url`, `--max-faces`, `--model`, `--no-pbr`, `--output`, `--preset`, `--prompt`, `--region-endpoint` |
| `emit-blender-cleanup` | `--add-collision-hull`, `--engine`, `--output`, `--preset`, `--target-tris` |
| `engine-guide` | `--engine` |
| `estimate-cost` | `--addon`, `--count`, `--no-trial`, `--task` |
| `local-guide` | `--no-turbo`, `--variant` |
| `preflight` | `--enterprise-license-id`, `--expected-mau`, `--mode`, `--model`, `--region-endpoint`, `--regions` |
| `register-asset` | `--as`, `--c2pa`, `--c2pa-signed`, `--category`, `--engine`, `--human-action`, `--id`, `--mode`, `--model`, `--project-root`, `--prompt`, `--seed` |
| `versions` | `--help` |

## `scripts/locomotion_oracle.py`

- **File**: [`scripts/locomotion_oracle.py`](../scripts/locomotion_oracle.py) · **Tests**: [`scripts/test_locomotion_oracle.py`](../scripts/test_locomotion_oracle.py)
- **Purpose**: Zero-shared-code pure-stdlib locomotion biomechanical oracle auditing stance foot-slide (`<= 1.0 cm`), ground sink/float (`<= 2.0 mm` including half-step densification and planted-claim checks), Fukuchi 2017 + 25% knee bend-speed ceilings (`walk`/`jog`/`stairs`), optional GRF non-pull (`>= -0.03` BW), and integer/half-frame transition seam continuity (`<= 1.0 mm`, `<= 0.5°`).
- **Public Functions**: `fukuchi_knee_ceiling_deg()`, `ground_height_at()`, `audit_clip()`, `audit_transition()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-clip` | `--fps`, `--knee-ceil-deg`, `--max-float-mm`, `--max-sink-mm`, `--max-slide-cm`, `--move`, `--out-json` |
| `audit-transition` | `--max-pos-mm`, `--max-rot-deg`, `--out-json`, `--source-frame`, `--target-frame` |

## `scripts/mcp_fixtures.py`

- **File**: [`scripts/mcp_fixtures.py`](../scripts/mcp_fixtures.py) · **Tests**: [`scripts/test_mcp_reliability.py`](../scripts/test_mcp_reliability.py)
- **Purpose**: Disposable per-engine project fixtures (`blender`, `web`, `godot`, `unity`, `unreal`), loopback-only mock MCP JSON-RPC subprocess fixtures (`healthy`, `fake_ok`, `stale_schema`, `cross_leak`, `timeout`, `bad_protocol`), and independent disk-state verification with symlink/reparse traversal guards.
- **Public Functions**: `create_disposable_fixture()`, `verify_fixture_disk_state()`, `rpc_call()`, `start_mock_server_process()`, `stop_mock_server_process()`

## `scripts/mcp_reliability.py`

- **File**: [`scripts/mcp_reliability.py`](../scripts/mcp_reliability.py) · **Tests**: [`scripts/test_mcp_reliability.py`](../scripts/test_mcp_reliability.py)
- **Purpose**: MCP registry auditor (`studio/mcp_registry.json` invariants, live config parity, `unity`/`unity_rql` split, `unreal_official` loopback precedence, hold gates), 8-stage reliability scorecard runner, scorecard history viewer, and capability claim verifier.
- **Public Functions**: `load_registry()`, `audit_registry()`, `run_scorecard()`, `list_history()`, `verify_claim()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-registry` | `--format`, `--registry`, `--repo-root`, `--today` |
| `evaluate-scorecard` | `--format`, `--registry`, `--scorecard` |
| `history` | `--format`, `--history-dir`, `--server` |
| `probe-stdio` | `--command`, `--format`, `--framing`, `--timeout` |
| `run-scorecard` | `--format`, `--history-dir`, `--mode`, `--registry`, `--server`, `--timeout`, `--today` |
| `verify-claim` | `--claim`, `--format`, `--history-dir`, `--max-age-days`, `--registry`, `--server`, `--today` |

## `scripts/migrate_garments_to_base.py`

- **File**: [`scripts/migrate_garments_to_base.py`](../scripts/migrate_garments_to_base.py) · **Tests**: [`scripts/test_modular_garment_and_migration.py`](../scripts/test_modular_garment_and_migration.py)
- **Purpose**: Non-destructively migrates modular garment meshes between base-body versions via Green-coordinate / biharmonic RBF cage deformation, minimum clearance enforcement (`>= 1.5 mm`), barycentric weight transfer, and eroded body-cull mask rebaking.
- **Public Functions**: `compute_surface_clearance_mm()`, `enforce_min_clearance()`, `migrate_garment_to_base_version()`, `migrate_garment_between_blends()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `migrate` | `--base-v0`, `--base-v1`, `--blender-bin`, `--erode-px`, `--garment`, `--out-dir`, `--target-clearance-mm` |

## `scripts/mobile_audit_helpers.py`

- **File**: [`scripts/mobile_audit_helpers.py`](../scripts/mobile_audit_helpers.py) · **Tests**: [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py)
- **Purpose**: Pure-stdlib mobile compliance and bootstrap helpers checking 16 KB ELF + uncompressed ZIP `.so` offsets (`arm64-v8a` / `x86_64`), Android manifest/Gradle secret gates, Apple `PrivacyInfo.xcprivacy` Required Reason API codes + `Info.plist` ATT/version parity, Godot/Unity/Unreal/Web/Custom mobile preflight checks, the 4-stage `mobile-game` orchestrator DAG, and `--mobile` `game_bootstrap.py` defaults.
- **Public Functions**: `check_elf_bytes_16kb()`, `audit_android_bundle()`, `audit_ios_privacy()`, `audit_mobile_project()`, `mobile_pipeline_stages()`, `apply_mobile_bootstrap()`

## `scripts/mobile_release_pipeline.py`

- **File**: [`scripts/mobile_release_pipeline.py`](../scripts/mobile_release_pipeline.py) · **Tests**: [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py)
- **Public Functions**: `probe_mobile_doctor()`, `audit_mobile_storefront()`, `audit_mobile_soak()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-android-bundle` | `--check-jni-entry`, `--max-base-mb`, `--max-install-pack-mb` |
| `audit-device-soak` | `--max-p95-ms`, `--max-p99-ms`, `--max-ram-mb`, `--max-thermal-drift-pct`, `--max-work-p95-ms`, `--min-1pct-low-fps`, `--min-minutes`, `--scene-load-max-ms`, `--target-fps`, `--thin-shell-max-mb` |
| `audit-ios-privacy` | `--info-plist` |
| `audit-mobile-project` | `--engine` |
| `audit-mobile-soak` | `--max-ram-mb`, `--max-thermal-drift-pct`, `--min-minutes`, `--sustained-ratio`, `--target-fps` |
| `audit-mobile-storefront` | `--help` |
| `check-gpu-renderer` | `--command-issue-ns`, `--gpu-ns`, `--renderer`, `--vendor` |
| `doctor` | `--timeout` |

## `scripts/model_efficiency.py`

- **File**: [`scripts/model_efficiency.py`](../scripts/model_efficiency.py) · **Tests**: [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py)
- **Public Functions**: `estimate_tokens()`, `load_catalog()`, `build_role_routing_map()`, `parse_available_models()`, `normalize_gemini_model_name()`, `prompt_allows_any_model()`, `clamp_thinking_level()`, `select_available_gemini_model()`, `resolve_role_model()`, `extract_generate_content_gemini_models()`, `fetch_gemini_models_live()`, `render_updated_profile_text()`, `sync_agents_from_catalog()`, `audit_model_efficiency()`, `build_token_report()`, `cmd_audit()`, `cmd_resolve()`, `cmd_sync_gemini()`, `cmd_sync_agents()`, `cmd_token_report()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--available-models`, `--available-models-file`, `--catalog`, `--fail-on-stale`, `--json`, `--max-age-days`, `--root`, `--today` |
| `resolve` | `--all`, `--available-models`, `--available-models-file`, `--catalog`, `--model`, `--prompt`, `--provider`, `--role`, `--root`, `--tier` |
| `sync-agents` | `--apply`, `--available-models`, `--available-models-file`, `--catalog`, `--check`, `--pin-models`, `--root` |
| `sync-gemini` | `--apply`, `--catalog`, `--mock-response`, `--output`, `--pin-models`, `--root` |
| `token-report` | `--catalog`, `--json`, `--max-agent-tokens`, `--max-gemini-md-tokens`, `--root` |

## `scripts/modular_character_guards.py`

- **File**: [`scripts/modular_character_guards.py`](../scripts/modular_character_guards.py) · **Tests**: [`scripts/test_modular_character_guards.py`](../scripts/test_modular_character_guards.py)
- **Purpose**: License and quarantine guard scanning modular character trees and `humanoit-cleanroom` artifacts against blocked Epic/MetaHuman (`src/epic/*`, `face.bin`, `MetaHumanSpeech2Face`, `DataDefs.h`, `solver-data.js`), NC `SAFE-Hair`/`USC-HairSalon`/`face-parsing`, CC-BY `BodyParts3D`/`LipScan`, restricted addons/library (`Sora 05`, `Shadow Blonde`, `Footsie 2`, `Lexi v1`, `Starter v5`, `public/thumbs/`), AGPL-3.0 `qinglong-CPP3Dmodeling-skills`, and GPL-3.0 `nedo-blender`/`nedo_sim` paths/tokens.
- **Public Functions**: `check_quarantine()`

## `scripts/modular_cloth_motion.py`

- **File**: [`scripts/modular_cloth_motion.py`](../scripts/modular_cloth_motion.py) · **Tests**: [`scripts/test_modular_cloth_motion.py`](../scripts/test_modular_cloth_motion.py)
- **Purpose**: Pure-stdlib dynamic cloth and soft-tissue physics primitives: exact quartic Bernstein `swept_folds()` inter-frame cloth inversion detection (wired into `modular_rom_audit.py`), topology-index union-find `weld_index_seams()`, moving-frame inertial loop baking (`bake_moving_frame_inertia()`), MIT soft-tissue cuff indentation (`compute_cuff_band_indentation()`), CSR adjacency builder (`build_csr_adjacency_with_self_loops()`), and GPL-free CUDA-Graph NeDO config validation (`validate_cleanroom_cuda_graph_config()`).
- **Public Functions**: `swept_folds()`, `audit_swept_folds_sequence()`, `weld_index_seams()`, `bake_moving_frame_inertia()`, `compute_cuff_band_indentation()`, `build_csr_adjacency_with_self_loops()`, `validate_cleanroom_cuda_graph_config()`

## `scripts/modular_garment_worker.py`

- **File**: [`scripts/modular_garment_worker.py`](../scripts/modular_garment_worker.py) · **Tests**: [`scripts/test_modular_garment_and_migration.py`](../scripts/test_modular_garment_and_migration.py)
- **Purpose**: Modular garment draping, rim solidification validation, LOD clearance inflation, rigid-rivet accessory transforms, Green-coordinate / biharmonic RBF base transfer, barycentric skin-weight transfer, interaction-state resolution, and eroded body-cull mask baking.
- **Public Functions**: `select_cloth_drape_backend()`, `validate_rim_solidify_mm()`, `find_boundary_rim_vertices()`, `compute_vertex_normals()`, `inflate_lod_clearance()`, `compute_rigid_rivet_transform()`, `apply_rigid_rivet_morph()`, `measure_dihedral_angles_deg()`, `measure_rigid_isometry()`, `compute_green_coordinates()`, `deform_with_green_coordinates()`, `deform_biharmonic_rbf()`, `closest_point_on_triangle()`, `transfer_skin_weights_barycentric()`, `resolve_interaction_states()`, `bake_eroded_body_cull_mask()`, `drape_garment_in_blender()`

## `scripts/modular_hair_worker.py`

- **File**: [`scripts/modular_hair_worker.py`](../scripts/modular_hair_worker.py) · **Tests**: [`scripts/test_modular_hair_and_outline.py`](../scripts/test_modular_hair_and_outline.py)
- **Purpose**: Modular scalp-zone assignment, archetype hair profiles, hat-cavity SDF crown crush with side-volume preservation, rectified strip-UV validation, hair spring-bone metadata generation, `neck_seam_v1.json` boundary parity verification, and Blender hat-suppression packaging.
- **Public Functions**: `load_neck_seam_contract()`, `get_archetype_hair_profile()`, `make_hat_cavity_sdf()`, `assign_scalp_zones()`, `build_cut_variant_indices()`, `apply_hat_cavity_sdf_crush()`, `compute_side_volume_preservation()`, `validate_rectified_strip_uvs()`, `build_hair_spring_metadata()`, `validate_neck_seam_parity()`, `package_hair_slots()`, `apply_hat_suppression_in_blender()`

## `scripts/narrative_l10n_pipeline.py`

- **File**: [`scripts/narrative_l10n_pipeline.py`](../scripts/narrative_l10n_pipeline.py) · **Tests**: [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py)
- **Public Functions**: `audit_dialogue_graph()`, `audit_l10n_catalogs()`, `audit_font_rfn()`, `audit_kinsoku()`, `generate_pseudo_locale()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-dialogue` | `--max-cpl`, `--max-cps` |
| `audit-font-rfn` | `--reserved-name` |
| `audit-kinsoku` | `--duration-ms`, `--max-cjk-cps` |
| `audit-l10n` | `--help` |
| `audit-yarn-isolation` | `--scan-dir` |
| `diff-manuscript` | `--max-removals` |
| `pseudo-l10n` | `--expansion-pct`, `--mode`, `--output` |
| `verify-ysc-output` | `--allow-key-order-diff`, `--second` |

## `scripts/option1_3d_guards.py`

- **File**: [`scripts/option1_3d_guards.py`](../scripts/option1_3d_guards.py) · **Tests**: [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- **Purpose**: Shared Mainlined Option 1 (`pixal3d.cpp`, `SkinTokens`, `Kimodo SOMA`, `FLUX.2-klein-4B`) + Option 3 ON-HOLD (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6`) model catalogs, blocked NC/geo-restricted rules (`nvdiffrast`, `PartField`/`PartUV`, `FLUX.2-klein-9B`, `Qwen-Image-2.1`, `IC-Light-v2`, `Kimodo SMPL-X`, `HY-Motion-1.0`, `Hunyuan3D-2.x`), unified `.gemini/settings.json` + `.agents/plugins/*` MCP loader, glTF `EXT_texture_webp`/`meshopt` engine extension guards, `3d_prop_environment` grading anchor, Meta `DINOv3 §1(b)(v)` weapon AUP check, and `stage0_canonical` ComfyUI workflow builder.
- **Public Functions**: `build_stage0_canonical_workflow()`, `load_all_mcp_servers()`, `check_gltf_engine_extensions()`, `check_dinov3_weapon_advisory()`, `collect_provenance_records()`

## `scripts/outline_and_material_baker.py`

- **File**: [`scripts/outline_and_material_baker.py`](../scripts/outline_and_material_baker.py) · **Tests**: [`scripts/test_modular_hair_and_outline.py`](../scripts/test_modular_hair_and_outline.py)
- **Purpose**: Welded smooth-normal computation for VRM/cel inverted-hull outlines, octahedral `TEXCOORD_2` outline-normal encoding/decoding with skinning-aware tangent transport, OKLCH MToon palette derivation, face SDF shadow map generation, and headless Blender outline-channel baking.
- **Public Functions**: `compute_welded_smooth_normals()`, `bake_vrm_smooth_normals()`, `oct_encode()`, `oct_decode()`, `encode_texcoord2_octahedral_outlines()`, `decode_skinned_outline_normal()`, `skin_normal_and_tangent()`, `srgb_to_oklch()`, `oklch_to_srgb()`, `derive_mtoon_palette_oklch()`, `generate_face_sdf_map()`, `bake_outline_channel_in_blender()`

## `scripts/parametric_3d_dsl.py`

- **File**: [`scripts/parametric_3d_dsl.py`](../scripts/parametric_3d_dsl.py) · **Tests**: [`scripts/test_closed_loop_3d_driver.py`](../scripts/test_closed_loop_3d_driver.py)
- **Purpose**: Safe AST-linted parametric 3D recipe DSL and manifold mesh primitive builders (`hair_lock`, `beret`, `eyelash_ribbon`, `strap_ribbon`, `accessory_box`) with manifold verification and optional Blender `bpy` export.
- **Public Functions**: `lint_recipe_source()`, `validate_recipe_dict()`, `verify_manifold_mesh()`, `build_hair_lock()`, `build_beret()`, `build_eyelash_ribbon()`, `build_strap_ribbon()`, `build_accessory_box()`, `build_primitive()`, `export_mesh_to_bpy()`

## `scripts/persistent_world_chaos.py`

- **File**: [`scripts/persistent_world_chaos.py`](../scripts/persistent_world_chaos.py) · **Tests**: [`scripts/test_persistent_world.py`](../scripts/test_persistent_world.py)
- **Purpose**: Opt-in multi-zone persistent-world chaos drill (`zone-a -> zone-b` 2-phase handoff, mid-handoff crash recovery, monotonic fencing-token zombie rejection, hash-chained WAL + snapshot recovery, reconnect-storm throttling, `409` idempotency conflict rejection, regional active-passive failover) and post-outage double-entry economic conservation auditor (`features: ["persistent_world"]`).
- **Public Functions**: `run_chaos_drill()`, `reconcile_from_path()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `reconcile` | `--format`, `--ledger-json`, `--self-test`, `--state-dir` |
| `run-drill` | `--format`, `--max-ccu-per-zone`, `--out`, `--reconnect-burst`, `--state-dir` |

## `scripts/persistent_world_sim.py`

- **File**: [`scripts/persistent_world_sim.py`](../scripts/persistent_world_sim.py) · **Tests**: [`scripts/test_persistent_world.py`](../scripts/test_persistent_world.py)
- **Purpose**: Pure-stdlib multi-zone persistent-world simulator (`PersistentWorldSim`) implementing spatial AoI zone ownership, 2-phase handoffs, monotonic fencing tokens, hash-chained WAL + checksummed snapshots, token-bucket reconnect throttling, idempotent double-entry ledger transfers, party-intact shard balancing, and fenced regional active-passive failover.
- **Public Classes**: `PersistentWorldSim`
- **Public Functions**: `reconcile_snapshot_payload()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `inspect` | `--format` |

## `scripts/pipeline_dag_cache.py`

- **File**: [`scripts/pipeline_dag_cache.py`](../scripts/pipeline_dag_cache.py) · **Tests**: [`scripts/test_canonical_base_and_cache.py`](../scripts/test_canonical_base_and_cache.py)
- **Purpose**: Content-addressed 3D pipeline DAG cache keys and Morton-ordered canonical mesh hashing for bit-stable determinism verification across `.glb` and JSON mesh artifacts.
- **Public Classes**: `CanonicalMesh`
- **Public Functions**: `compute_stage_key()`, `cache_lookup()`, `cache_store()`, `quantize_coords()`, `morton3d()`, `canonicalize_mesh_order()`, `hash_canonical_mesh()`, `extract_glb_geometry()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `key` | `--input`, `--params-json`, `--schema-semver`, `--stage`, `--tool-semver` |
| `verify-determinism` | `--mesh-a`, `--mesh-b`, `--step` |

## `scripts/postmortem_registry.py`

- **File**: [`scripts/postmortem_registry.py`](../scripts/postmortem_registry.py) · **Tests**: [`scripts/test_postmortem_registry.py`](../scripts/test_postmortem_registry.py)
- **Purpose**: Audits `studio/postmortems/catalog.json` (primary HTTPS sources, valid studio roles, strict `verified_system_defect` vs `commercial_outcome_only` epistemic boundary policies on Factorio, Diablo III, Diablo II:R, and Concord), searches cases by query/role/classification, and emits normalized preventative regression scenarios.
- **Public Classes**: `CatalogValidationError`
- **Public Functions**: `load_catalog()`, `audit_catalog()`, `load_validated_catalog_with_audit()`, `load_validated_catalog()`, `search_cases()`, `emit_regressions()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--catalog`, `--format`, `--project-root` |
| `emit-regressions` | `--case-id`, `--catalog`, `--format`, `--role` |
| `search` | `--catalog`, `--classification`, `--format`, `--query`, `--role` |

## `scripts/reference_image_audit.py`

- **File**: [`scripts/reference_image_audit.py`](../scripts/reference_image_audit.py) · **Tests**: [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- **Purpose**: Pure-stdlib Stage 0 reference-image quality & canon auditor checking resolution (`>=1024px`), pre-matted RGBA transparency (`pixal3d-sv`/`pixal3d-mv`), uniform border stddev, framing margins (`>=6%`), interior hole integrity (`<=0.5%`), foreground-masked `[30-240 sRGB]` delight legality, and flat-cel `TRELLIS.2` risk.
- **Public Functions**: `extract_reference_grading_flags()`, `audit_reference_impl()`

## `scripts/release_compliance_pipeline.py`

- **File**: [`scripts/release_compliance_pipeline.py`](../scripts/release_compliance_pipeline.py) · **Tests**: [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py)
- **Public Functions**: `audit_sbom()`, `audit_ai_compliance()`, `audit_compliance_bundle()`, `audit_steampipe_config()`, `audit_elf_16kb_alignment()`, `audit_storefront_manifest()`, `audit_third_party_compliance()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-ai-compliance` | `--mode`, `--no-eu-art50`, `--no-usco-ledger`, `--project-root`, `--target-regions` |
| `audit-compliance` | `--help` |
| `audit-elf-alignment` | `--help` |
| `audit-sbom` | `--target` |
| `audit-steampipe` | `--help` |
| `audit-storefront` | `--help` |
| `audit-third-party-compliance` | `--project-root`, `--public-share`, `--strict-game-notices`, `--target` |

## `scripts/rig_pipeline.py`

- **File**: [`scripts/rig_pipeline.py`](../scripts/rig_pipeline.py) · **Tests**: [`scripts/test_rig_pipeline.py`](../scripts/test_rig_pipeline.py)
- **Purpose**: Validates skeletal glTF/GLB topology, identity TRS, `<=4` normalized skin influences, `ARKit 52` morph targets, single-slot NLA actions, and engine extension compatibility (blocking `EXT_texture_webp` on Godot/Unity/UE5, `EXT_meshopt_compression` on Godot/stock UE5, `KHR_meshopt_compression` on Unity `glTFast 6.2`).
- **Public Functions**: `load_gltf_container()`, `read_accessor()`, `inspect_rig()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `inspect` | `--allow-helper-bones`, `--allow-split-actions`, `--allow-unverified-meshopt`, `--check-arkit52`, `--check-outline-normals`, `--check-spring-scale`, `--check-tangents`, `--deform-only`, `--engine`, `--max-bones`, `--max-influences`, `--require-skin`, `--vrm1` |
| `validate` | `--allow-helper-bones`, `--allow-split-actions`, `--allow-unverified-meshopt`, `--check-arkit52`, `--check-outline-normals`, `--check-spring-scale`, `--check-tangents`, `--deform-only`, `--engine`, `--max-bones`, `--max-influences`, `--require-skin`, `--vrm1` |

## `scripts/shader_vfx_pipeline.py`

- **File**: [`scripts/shader_vfx_pipeline.py`](../scripts/shader_vfx_pipeline.py) · **Tests**: [`scripts/test_shader_vfx_pipeline.py`](../scripts/test_shader_vfx_pipeline.py)
- **Public Functions**: `audit_shader_text()`, `audit_shader()`, `audit_pse_sequence()`, `audit_pse_input()`, `audit_vfx_budget()`, `toolkit_search()`, `toolkit_assemble()`, `toolkit_audit()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-pse` | `--fps` |
| `audit-shader` | `--desktop-only` |
| `audit-vfx-budget` | `--help` |
| `toolkit-assemble` | `--check`, `--compile`, `--define`, `--glslang-compat`, `--output`, `--pass`, `--print-source`, `--strip-version`, `--toolkit-root`, `--with-example` |
| `toolkit-audit` | `--toolkit-root` |
| `toolkit-search` | `--collection`, `--kind`, `--limit`, `--toolkit-root` |

## `scripts/skeleton_canonical_56.py`

- **File**: [`scripts/skeleton_canonical_56.py`](../scripts/skeleton_canonical_56.py) · **Tests**: [`scripts/test_skeleton_canonical_56.py`](../scripts/test_skeleton_canonical_56.py)
- **Purpose**: Canonical 56-bone humanoid skeleton profile (`Godot SkeletonProfileHumanoid`, `Unity Humanoid`, `UE5`, `VRM 1.0`) with bijective `humanoit` 28-joint CAD mapping and secondary spring-bone chain classification.
- **Public Functions**: `get_profile_bones()`, `get_humanoit_cad_28_mapping()`, `remap_bone_name()`, `validate_bijective_mapping()`, `classify_spring_bones()`

## `scripts/studio_benchmark.py`

- **File**: [`scripts/studio_benchmark.py`](../scripts/studio_benchmark.py) · **Tests**: [`scripts/test_studio_benchmark.py`](../scripts/test_studio_benchmark.py)
- **Public Classes**: `ProbeResult`, `DimensionResult`
- **Public Functions**: `parse_structured_frontmatter()`, `build_rigged_glb()`, `build_solid_png()`, `build_ppm()`, `build_wav_sine()`, `build_elf64_so()`, `build_sfnt_name_font()`, `build_cube_lut()`, `evaluate_d1()`, `evaluate_d2()`, `evaluate_d3()`, `evaluate_d4()`, `evaluate_d5()`, `run_benchmark()`, `format_human_scorecard()`, `build_parser()`, `main()`
- **CLI Flags**: `--help`, `--json`, `--min-score`, `--output`, `--root`, `--strict`, `-h`

## `scripts/skill_routing.py`

- **File**: [`scripts/skill_routing.py`](../scripts/skill_routing.py) · **Tests**: [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py)
- **Purpose**: Dynamic disk/catalog skill scanner (`local_skill`, `.agents/skills.json`, and `toolkit_catalog.json`), negative-clause (`Not for ...`) stripper, skill-to-owning-agent matcher, conflict-free wave planner integration, and multi-provider (`Gemini` / `Claude` / `OpenAI` / `/swarm` / `/boost` / `run_workflow`) dispatch brief resolver.
- **Public Functions**: `strip_negative_clauses()`, `load_skill_index()`, `match_skills_for_prompt()`, `cross_harness_tool_map()`, `resolve_skill_owners()`, `resolve_brief_skills()`, `format_route_skill_markdown()`

## `scripts/skill_scout.py`

- **File**: [`scripts/skill_scout.py`](../scripts/skill_scout.py) · **Tests**: [`scripts/test_skill_scout.py`](../scripts/test_skill_scout.py) · **Skill**: [`skill-scout`](../.agents/skills/skill-scout/SKILL.md)
- **Registry status**: External `skills.sh` registry API calls and `surge.sh` URLs are permanently disabled and blocked; `inspect` and `vendor` accept direct GitHub `owner/repo/skill` identifiers only. Exit codes: `0` PASS, `3` HOLD, `4` FAIL, `2` error.
- **Public Functions**: `tokenize()`, `parse_skill_ref()`, `load_local_skills()`, `load_linked_skill_repos()`, `match_local_skills()`, `classify_local_coverage()`, `discover()`, `fetch_quarantine()`, `locate_skill_dir()`, `detect_license_text()`, `detect_license()`, `scan_skill_dir()`, `decide_verdict()`, `inspect_skill()`, `build_notice_md()`, `vendor_skill()`, `format_discover_markdown()`, `format_inspect_markdown()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `discover` | `--format`, `--limit`, `--offline`, `--root` |
| `inspect` | `--dest`, `--format`, `--ref`, `--today` |
| `vendor` | `--accept-hold`, `--apply`, `--commit`, `--format`, `--rename`, `--root`, `--today` |

## `scripts/studio_curator.py`

- **File**: [`scripts/studio_curator.py`](../scripts/studio_curator.py) · **Tests**: [`scripts/test_studio_curator.py`](../scripts/test_studio_curator.py)
- **Public Functions**: `normalize_repo_url()`, `validate_https_repo_url()`, `parse_semver_tuple()`, `compare_semver_strings()`, `compare_version_strings()`, `git_head_sha()`, `parse_ls_remote_output()`, `query_git_remote()`, `query_git_remotes_parallel()`, `query_npm_latest()`, `query_pypi_latest()`, `classify_license_risk()`, `audit_agents()`, `audit_skills()`, `audit_linked_repos()`, `audit_mcp_and_ci()`, `run_curator_audit()`, `format_markdown_report()`, `build_curator_briefing()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `briefing` | `--fail-on-stale`, `--fail-on-updates`, `--format`, `--max-age-days`, `--mock-remotes`, `--online`, `--output`, `--root`, `--scope`, `--timeout`, `--today`, `--workers` |
| `check` | `--fail-on-stale`, `--fail-on-updates`, `--format`, `--max-age-days`, `--mock-remotes`, `--online`, `--output`, `--root`, `--scope`, `--timeout`, `--today`, `--workers` |
| `check-agents` | `--fail-on-stale`, `--fail-on-updates`, `--format`, `--max-age-days`, `--mock-remotes`, `--online`, `--output`, `--root`, `--timeout`, `--today`, `--workers` |
| `check-repos` | `--fail-on-stale`, `--fail-on-updates`, `--format`, `--max-age-days`, `--mock-remotes`, `--online`, `--output`, `--root`, `--timeout`, `--today`, `--workers` |
| `check-skills` | `--fail-on-stale`, `--fail-on-updates`, `--format`, `--max-age-days`, `--mock-remotes`, `--online`, `--output`, `--root`, `--timeout`, `--today`, `--workers` |

## `scripts/studio_orchestrator.py`

- **File**: [`scripts/studio_orchestrator.py`](../scripts/studio_orchestrator.py) · **Tests**: [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) · [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py)
- **Public Classes**: `AgentRecord`
- **Public Functions**: `pod_for_role()`, `parse_roster_reviewers()`, `load_studio_agents()`, `globs_overlap()`, `find_write_conflicts()`, `schedule_wave()`, `load_toolkit_catalog()`, `select_toolkit_on_demand()`, `route_prompt()`, `build_delegation_brief()`, `validate_handoff_payload()`, `audit_studio_roster()`, `build_capability_map()`, `audit_pipelines()`, `route_pipeline()`, `format_capability_map_markdown()`, `format_audit_pipelines_markdown()`, `format_route_pipeline_markdown()`, `format_route_markdown()`, `format_wave_markdown()`, `format_brief_markdown()`, `format_audit_markdown()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-pipelines` | `--format`, `--project-root`, `--strict` |
| `audit-roster` | `--format`, `--project-root` |
| `build-brief` | `--allow-any-model`, `--commit-sha`, `--done-node`, `--effort-tier`, `--engine`, `--extra-constraints`, `--format`, `--locked-assets`, `--objective`, `--project-root`, `--reviewer`, `--role`, `--skills` |
| `capability-map` | `--all`, `--format`, `--global-skills-dir`, `--include-global`, `--project-root`, `--verbose` |
| `check-wave` | `--fail-on-conflict`, `--format`, `--project-root`, `--roles` |
| `route` | `--allow-any-model`, `--engine`, `--format`, `--max-roles`, `--milestone`, `--project-root`, `--prompt`, `--prompt-file`, `--skills` |
| `route-pipeline` | `--format`, `--pipeline`, `--project-root` |
| `route-skill` | `--engine`, `--format`, `--project-root`, `--query`, `--skill` |
| `translate` | `--audience`, `--format`, `--max-items`, `--project-root`, `--prompt`, `--prompt-file` |
| `validate-handoff` | `--allow-single-family`, `--expected-reviewer-model`, `--format`, `--pass-threshold`, `--project-root`, `--require-done-node`, `--require-grading`, `--require-pass` |

## `scripts/telemetry_pipeline.py`

- **File**: [`scripts/telemetry_pipeline.py`](../scripts/telemetry_pipeline.py) · **Tests**: [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py)
- **Public Classes**: `CollectorState`, `TelemetryCollectorServer`
- **Public Functions**: `skill_resources_dir()`, `hmac_sha256_hex()`, `pseudonymize_player()`, `mint_platform_ticket()`, `verify_platform_ticket()`, `mint_session_token()`, `verify_session_token()`, `reconstruct_server_timestamp()`, `validate_event()`, `decompress_bounded_gzip()`, `check_srm()`, `cuped_adjust()`, `msprt_test()`, `benjamini_hochberg()`, `kaplan_meier()`, `gini_coefficient()`, `iter_jsonl_events()`, `analyze_events()`, `generate_duckdb_sql()`, `load_tombstones()`, `apply_tombstone_and_compact()`, `verify_privacy_manifest()`, `scaffold_workspace()`, `generate_synthetic_fixture()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `analyze` | `--cell-size-m`, `--emit-duckdb-sql`, `--enforce-guardrails` |
| `init` | `--engine`, `--no-cloudflare-worker`, `--project-root` |
| `purge-spool` | `--active-player-hash`, `--consent`, `--spool-dir` |
| `serve` | `--data-dir`, `--host`, `--jwt-secret`, `--kms-pepper`, `--port`, `--require-signed-tickets`, `--sinks-bound`, `--ticket-secret` |
| `simulate` | `--output`, `--players`, `--seed` |
| `tombstone` | `--data-dir`, `--player-hash`, `--prune-older-than-days`, `--reason` |
| `validate` | `--allow-c2s-economy` |
| `verify-privacy` | `--manifest` |

## `scripts/tool_references.py`

`parse_mcp_server_package()` identifies the package and version in a launch command. `audit_mcp_launches()` compares MCP launch settings across `.gemini/settings.json`, plugin configurations and `studio/mcp_registry.json`.

## `scripts/transitive_license_audit.py`

- **File**: [`scripts/transitive_license_audit.py`](../scripts/transitive_license_audit.py) · **Tests**: [`scripts/test_transitive_license_audit.py`](../scripts/test_transitive_license_audit.py)
- **Purpose**: Fail-closed transitive commercial license, zero-pickle weight format (`.pkl`/`.pickle`/`.pt`/`.pth`/`.ckpt` blocked; `.bin` ambiguous `HOLD`/`FLAG`), EU/UK/KR territorial guard, and Meta DINOv3 `§1(b)(v)` AUP auditor across all 8 3D asset pipeline stages.
- **Public Functions**: `check_dependency()`, `audit_chain()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-chain` | `--domain`, `--format`, `--input`, `--non-commercial`, `--territories` |
| `check-dependency` | `--artifact`, `--domain`, `--format`, `--license`, `--name`, `--non-commercial`, `--territories` |

## `scripts/ue58_guards.py`

- **File**: [`scripts/ue58_guards.py`](../scripts/ue58_guards.py) · **Tests**: [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py)
- **Public Functions**: `next_thinking_level()`, `select_engine_references()`, `apply_brief_guards()`, `format_effort_and_refs()`, `append_engine_refs_markdown()`, `audit_unreal_ue58_extensions()`

## `scripts/ui_unslop_audit.py`

- **File**: [`scripts/ui_unslop_audit.py`](../scripts/ui_unslop_audit.py) · **Tests**: [`scripts/test_ui_unslop_audit.py`](../scripts/test_ui_unslop_audit.py)
- **Purpose**: Engine-agnostic and Unity C#/USS/JSON/UXML/PNG static UI quality auditor checking sRGB bounds `[0.11, 0.95]`, Unity 6 `AddUIVertexQuad`, CLR `??`/`??=` on `UnityEngine.Object`, hardcoded shortcut glyphs (`(M)`, `(E)`, `[Esc]`), leaked dev tokens (`[OPEN]`, `CIELAB`, `TODO`), `< 44 pt` touch targets, `< 0.95` press scale, and pure-stdlib PNG sRGB outlier scans.
- **Public Functions**: `collect_target_files()`, `audit_ui()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--captures`, `--fail-on`, `--min-press-scale`, `--min-touch-pt`, `--out-json`, `--srgb-max`, `--srgb-min` |

## `scripts/visual_pipeline.py`

- **File**: [`scripts/visual_pipeline.py`](../scripts/visual_pipeline.py) · **Tests**: [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py)
- **Public Classes**: `ModelCheckResult`
- **Public Functions**: `canonical_model_id()`, `check_visual_model()`, `sha256_file()`, `decode_png()`, `relative_luminance()`, `wcag_contrast_ratio()`, `apca_lc()`, `audit_svg()`, `audit_image()`, `audit_sprite()`, `audit_silhouette()`, `audit_cube_lut()`, `audit_palette()`, `audit_reference()`, `emit_comfy_workflow()`, `record_visual_provenance()`, `verify_visual_provenance()`, `extract_grading_defect_flags()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-color-parity` | `--min-closeup-de00`, `--min-world-de00`, `--mode` |
| `audit-image` | `--capsule-slot`, `--check-alpha-coverage`, `--check-contrast`, `--check-pbr-albedo`, `--check-pot`, `--emit-grading-flags`, `--min-alpha-coverage`, `--min-integral-ssim`, `--min-window-ssim`, `--ssim-reference` |
| `audit-integral-ssim` | `--min-ssim`, `--min-window-ssim`, `--window` |
| `audit-lut` | `--help` |
| `audit-multimodal-diff` | `--alpha-threshold`, `--bg-tolerance`, `--emit-diff-map`, `--landmarks-json`, `--mask-mode`, `--max-normal-error-deg`, `--max-weighted-loss`, `--mm-per-px`, `--ref-depth`, `--ref-normal`, `--ren-depth`, `--ren-normal`, `--sobel-threshold`, `--vertical-bands` |
| `audit-palette` | `--help` |
| `audit-reference` | `--emit-grading-flags`, `--generator`, `--max-bg-stddev`, `--max-fg-clipped-pct`, `--max-fg-crushed-pct`, `--max-fg-coverage`, `--max-interior-hole-pct`, `--min-fg-coverage`, `--min-margin-pct`, `--min-res`, `--require-alpha` |
| `audit-silhouette` | `--align-bbox`, `--alpha-threshold`, `--bg-tolerance`, `--contour-chamfer-mm`, `--emit-diff-map`, `--emit-grading-flags`, `--fill-holes`, `--grid-size`, `--mask-mode`, `--min-iou`, `--vertical-bands` |
| `audit-sprite` | `--allow-soft-alpha`, `--max-colors`, `--pixel-scale`, `--tile-size`, `--wang-edges` |
| `calibrate-views` | `--out`, `--strict-schema` |
| `check-model` | `--local-vram-gb`, `--weight-file` |
| `emit-comfy-workflow` | `--height`, `--preset`, `--prompt`, `--seed`, `--width` *(presets: `concept`, `pbr_tile`, `sprite`, `stage0_canonical`)* |
| `record-provenance` | `--asset-id`, `--asset-path`, `--c2pa-signed`, `--generator-model`, `--human-action`, `--mode`, `--project-root`, `--prompt`, `--seed`, `--shard-role`, `--weight-file` |
| `verify` | `--mode`, `--project-root`, `--require-c2pa` |

## `scripts/voice_audio_pipeline.py`

- **File**: [`scripts/voice_audio_pipeline.py`](../scripts/voice_audio_pipeline.py) · **Tests**: [`scripts/test_voice_audio_pipeline.py`](../scripts/test_voice_audio_pipeline.py)
- **Public Classes**: `AudioModelDecision`
- **Public Functions**: `canonical_audio_model_id()`, `check_audio_model()`, `read_pcm_wav()`, `write_pcm_wav()`, `analyze_wav()`, `normalize_wav()`, `audit_viseme_sidecar()`, `audit_music_loop()`, `validate_voice_manifest()`, `generate_godot_randomizer_tres()`, `generate_wwise_waapi_payload()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `analyze-wav` | `--check-f0-band`, `--check-loop-seam`, `--check-vo-handles`, `--expected-frames`, `--max-seam-delta`, `--pre-lossy`, `--require-24bit`, `--require-mono`, `--target-lkfs`, `--tolerance`, `--word-count` |
| `audit-cast-separation` | `--min-distance` |
| `audit-loop` | `--beats-per-bar`, `--bpm`, `--max-seam-delta`, `--tolerance-ms` |
| `audit-viseme` | `--help` |
| `check-model` | `--weight-file` |
| `clock-check` | `--help` |
| `eval-picture-cut` | `--wpm` |
| `generate-godot-tres` | `--cue-id`, `--output`, `--stream` |
| `generate-wwise-waapi` | `--help` |
| `normalize-wav` | `--add-room-tone-ms`, `--max-dbtp`, `--target-lkfs` |
| `validate-manifest` | `--audio-root`, `--mode`, `--no-require-c2pa` |

## `scripts/vork_pipeline.py`

- **File**: [`scripts/vork_pipeline.py`](../scripts/vork_pipeline.py) · **Tests**: [`scripts/test_vork_pipeline.py`](../scripts/test_vork_pipeline.py)
- **Public Functions**: `resolve_vork_executable()`, `check_vork_license()`, `run_doctor()`, `build_preset_scene()`, `build_session_script()`, `scaffold_project()`, `inspect_scene_static()`, `check_scene()`, `ask_scene_bounds()`, `audit_render_meta()`, `run_iteration()`, `plan_parallel_chunks()`, `export_scene_glb()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `ask-bounds` | `--at`, `--camera`, `--format`, `--min-inside`, `--node`, `--vork-bin` |
| `audit-meta` | `--allow-warnings`, `--artifact`, `--format`, `--max-clipped`, `--max-dropped-light-samples`, `--max-dropped-path-samples`, `--max-mean`, `--max-near-black`, `--min-coverage`, `--min-mean`, `--require-final` |
| `check` | `--format`, `--profile`, `--shaders`, `--vork-bin` |
| `doctor` | `--format`, `--skip-gpu-probe`, `--vork-bin` |
| `export-glb` | `--allow-loss`, `--at`, `--format`, `--frame-end`, `--frame-start`, `--out`, `--root`, `--vork-bin` |
| `iterate` | `--allow-warnings`, `--at`, `--channel`, `--denoise`, `--diagnostics`, `--format`, `--frame-end`, `--frame-start`, `--max-clipped`, `--max-mean`, `--max-near-black`, `--min-mean`, `--no-denoise`, `--out`, `--profile`, `--require-final`, `--resolution`, `--samples`, `--seed`, `--vork-bin` |
| `license-check` | `--format`, `--include-blender-bridge`, `--use-case` |
| `plan-chunks` | `--format`, `--fps`, `--frames`, `--out`, `--profile`, `--vork-bin`, `--with-audio`, `--work-dir`, `--workers` |
| `scaffold` | `--asset-file`, `--duration`, `--force`, `--format`, `--fps`, `--height`, `--language`, `--preset`, `--seed`, `--title`, `--width` |

## `scripts/vrm1_rig_guards.py`

- **File**: [`scripts/vrm1_rig_guards.py`](../scripts/vrm1_rig_guards.py) · **Tests**: [`scripts/test_vrm1_rig_guards.py`](../scripts/test_vrm1_rig_guards.py)
- **Purpose**: VRM 1.0 (`VRMC_vrm`, `VRMC_springBone`, `VRMC_materials_mtoon`), octahedral `TEXCOORD_2` outline-normal, and `neck_seam_v1.json` glTF validation guards integrated with `scripts/rig_pipeline.py` (`--vrm1`, `--check-outline-normals`).
- **Public Functions**: `validate_outline_normals()`, `validate_neck_seam_in_gltf()`, `validate_vrm1_extensions()`, `apply_vrm1_rig_guards()`

## `scripts/wiki_sync.py`

- **File**: [`scripts/wiki_sync.py`](../scripts/wiki_sync.py) · **Tests**: [`scripts/test_wiki_sync.py`](../scripts/test_wiki_sync.py) · **Generates**: [Commands & Skill Calls Index](COMMANDS_AND_SKILL_CALLS.md)
- **Index sources**: `.gemini/commands/*.toml`, `.gemini/agents/*.md` and `.agents/skills/*/SKILL.md` frontmatter, every script's argparse `help=` text, `.github/workflows/*.yml`, and `.gitlab-ci.yml`. Only the `<!-- BEGIN GENERATED:<block> -->` regions are rewritten.
- **GitHub & GitLab rendering**: `README.md` becomes `Home` (`_Sidebar.md`) on GitHub or `home` (`_sidebar.md`) on GitLab, sibling `X.md` links become wiki page links, `../path` links become `<project>/<kind>/<branch>/path` (or `/<kind>/` under `/-/` for GitLab) URLs, the sidebar follows the navigation table, and each page gets a sync footer. Publishing never handles credentials; CI maps `WIKI_PUSH_TOKEN` through `git config url.<base>.insteadOf`.
- **Public Functions**: `summarize()`, `load_agents()`, `load_commands()`, `load_skills()`, `skill_category()`, `load_cli_commands()`, `load_ci_entry_points()`, `build_index_blocks()`, `render_index()`, `update_index()`, `build_agent_catalog_block()`, `page_name_for()`, `rewrite_link()`, `rewrite_markdown_links()`, `build_sidebar()`, `render_gitlab_pages()`, `render_github_pages()`, `normalize_project_url()`, `detect_project_url()`, `detect_commit()`, `commit_label()`, `publish_gitlab()`, `publish_github()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `build-github` | `--branch`, `--out`, `--project-url`, `--root` |
| `build-gitlab` | `--branch`, `--out`, `--project-url`, `--root` |
| `index` | `--check`, `--root` |
| `publish-github` | `--branch`, `--fail-on-drift`, `--message`, `--project-url`, `--prune`, `--push`, `--root`, `--wiki-url` |
| `publish-gitlab` | `--branch`, `--fail-on-drift`, `--message`, `--project-url`, `--prune`, `--push`, `--root`, `--wiki-url` |

## `scripts/yarn_manuscript_gate.py`

- **File**: [`scripts/yarn_manuscript_gate.py`](../scripts/yarn_manuscript_gate.py) · **Tests**: [`scripts/test_yarn_manuscript_gate.py`](../scripts/test_yarn_manuscript_gate.py)
- **Purpose**: Yarn Spinner 3.3 manuscript and compiler gate verifying per-act directory isolation (`audit-yarn-isolation`), bounded manuscript removals (`diff-manuscript`), and deterministic `.ysc` strict-JSON output equivalence (`verify-ysc-output`).
- **Public Classes**: `StrictJsonError`
- **Public Functions**: `normalize_lf_bytes()`, `sha256_lf_text()`, `parse_strict_json()`, `strict_json_equal()`, `discover_act_directories()`, `audit_yarn_isolation()`, `compute_minimum_removals()`, `diff_manuscript()`, `verify_ysc_output()`, `register_yarn_subparsers()`, `dispatch_yarn_command()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-yarn-isolation` | `--scan-dir` |
| `diff-manuscript` | `--max-removals` |
| `verify-ysc-output` | `--allow-key-order-diff`, `--second` |

## `scripts/comment_rules.ts`

- **File**: [`scripts/comment_rules.ts`](../scripts/comment_rules.ts) · **Tests**: [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs)
- **CLI Flags**: `--strict`, `--staged`, `--diff <ref>`, `--why-only` (with `--staged`/`--diff`: check only added/removed WHY lines), `--json`, `--context <code|commit|issue|mr>`, `<paths...>`
- **CI Helper**: `scripts/ci_fetch_target_branch.sh` `<target> [remote]` unshallows a CI clone and fetches the target branch with `--filter=blob:none` so `--diff origin/<target>` has a merge base.
- **Exported Symbols**: `AuditContext`, `AnchorResolver`, `checkSource(filePath, source, strict?, context?, resolveAnchor?)`, `isCommitIssueOrMrPath`
- **Enforced Rules**: `no-line-comment`, `no-block-comment`, `no-jsdoc`, `no-docstring`, `no-lint-suppression`, `no-ticket-comment`, plus typed-rationale rules `no-untyped-why`, `no-long-why`, `no-excuse-comment`, `no-hedged-why`, `no-unanchored-why`, `no-unresolved-why-anchor`, and (`--diff` only) `no-unjustified-why-removal` (with exemptions for shebangs including after a UTF-8 BOM, type directives, narrative signals, generated-file banners, `.gitignore`, and legal notices; skips vendored skills and generated files).
- **WHY Review Output**: `--staged`/`--diff` print every added and removed `WHY(<kind>):` line (JSON: `why_added`, `why_removed`, `why_removal_trailers`).

## `scripts/humanoit_cleanroom_bridge.mjs`

- **File**: [`scripts/humanoit_cleanroom_bridge.mjs`](../scripts/humanoit_cleanroom_bridge.mjs) · **Tests**: [`scripts/test_humanoit_cleanroom_bridge.mjs`](../scripts/test_humanoit_cleanroom_bridge.mjs)
- **Purpose**: Node 24 ESM clean-room bridge over `tools/3d-pipeline/humanoit-cleanroom/` verifying SHA-256 manifest/quarantine invariants, adapting canonical 28-joint bodies (`GAUGES_VERTEX_OFFSET = 24049`), running clothing CAD `fit-pattern` / `transfer-weights`, probing the Apache-2.0 AnyHair WASM `solve-hair` solver, and running deterministic `sample-face-motion` eye/iris/lip sampling.
- **Exported Functions**: `verifyCleanroomTree()`, `probeCleanroomDeps()`, `inspectCleanroom()`, `adaptCanonicalBody()`, `fitPattern()`, `transferWeights()`, `solveHair()`, `sampleFaceMotion()`, `parseArgs()`, `runCli()`
- **CLI Subcommands**: `inspect-cleanroom` (`--cleanroom-dir`, `--no-wasm-probe`), `adapt-body` (`--input`, `--out`), `fit-pattern` (`--cleanroom-dir`, `--body`, `--pattern`, `--out`), `transfer-weights` (`--cleanroom-dir`, `--body`, `--garment`, `--out`), `solve-hair` (`--cleanroom-dir`, `--mesh`, `--out-dir`).

## `scripts/humanoit_rig_physics_bridge.mjs`

- **File**: [`scripts/humanoit_rig_physics_bridge.mjs`](../scripts/humanoit_rig_physics_bridge.mjs) · **Tests**: [`scripts/test_humanoit_rig_physics_bridge.mjs`](../scripts/test_humanoit_rig_physics_bridge.mjs)
- **Purpose**: Node 24 ESM clean-room bridge for Humanoit v1.1 rigging and physics (`src/rig/sparse.js` glTF sparse morph compaction, `src/rig/game.js` LOD bone collapse for `canonical_56_plus_8`, `src/posing/{ik,legs,translate}.js` two-link limb IK and mirroring, `src/dynamics/{plantar,toe-spring,traction}.js` soft-tissue/foot dynamics, and `src/hair-studio/{balance-pins,lock-curl,locks/motion}.js` hair secondary-motion chains).
- **Exported Functions**: `inspectV11()`, `compactGlb()`, `reduceRig()`, `solveIk()`, `evalSoftTissue()`, `bakeHairGame()`, `runCli()`
- **CLI Subcommands**: `inspect-v11`, `compact-glb`, `reduce-rig` / `collapse-lod-rig`, `solve-ik`, `eval-soft-tissue` / `solve-dynamics`, `bake-hair-game`.

## `.agents/skills/unslop-anything/scripts/detect.js`

- **File**: [`.agents/skills/unslop-anything/scripts/detect.js`](../.agents/skills/unslop-anything/scripts/detect.js) · **Tests**: [`scripts/test_unslop_anything.mjs`](../scripts/test_unslop_anything.mjs) · **License**: `MIT` (`erkamyaman/unslop-anything v3.3.1`)
- **Purpose**: Zero-dependency, model-free, offline read-only Node static UI/UX slop detector for mobile apps (SwiftUI, UIKit, Jetpack Compose, Android XML, React Native, Expo, Flutter, Ionic, Capacitor, NativeScript) and web apps/sites (React, Next.js, Vue, Nuxt, Svelte, Astro, Angular, HTML/CSS/SCSS/Less, Tailwind).
- **CLI Flags**: `<paths...>`, `--json`, `--platform <mobile|web|universal>`, `--fail-on <critical|noticeable|minor>`, `--ignore <rule,rule>`, `--include-tests`, `--list-rules`, `--help`, `-h` (exit codes: `0` clean, `2` findings at or above `--fail-on`, `1` error or zero supported source files scanned; supports `.unslop-anything/config.json` and inline `unslop-anything-ignore <rule-id>`).
- **Exported Functions & Symbols**:
  - `rules` — Array of all 33 deterministic rule definitions (`id`, `family`, `severity`, `stacks`, `platforms`, `message`, `fix`, `find()`).
  - `scan(targets, opts)` — Walks target files/directories (skipping build/vendor/test folders and symlinks), auto-detects `mobile`/`web`/`universal` from the nearest `package.json`, applies `.unslop-anything/config.json`, and returns `{ version, filesScanned, unreadable, findings }`.
  - `scanSource(text, file, options)` — Runs all matching stack/platform rules against a single source string with inline ignore-comment filtering.
  - `blankComments(text, stack)` — Strips single-line, block, and XML/HTML comments while preserving string literals, Swift raw strings, JS regexes, line numbers, and character offsets.
  - `isSlopHue(hex)` — Checks whether a hex color falls inside the saturated default AI purple/indigo/violet/hot-pink hue band (`H 235–340`, `S >= 0.4`, `L 0.2–0.85`).
  - `main(argv)` — CLI entry point parsing flags, printing text or JSON reports, and returning exit code `0`, `1`, or `2`.
- **33 Detector Rules by Family**:
  - `accessibility` (6): `fixed-text-size`, `clickable-div`, `focus-removed`, `img-no-alt`, `placeholder-label`, `zoom-disabled`
  - `copy` (4): `oops-error`, `buzzword-copy`, `welcome-back`, `vague-button`
  - `interaction` (1): `keyboard-cover`
  - `looks-generated` (11): `slop-gradient`, `gradient-text`, `template-theme`, `glow-shadow`, `status-dot`, `nested-cards`, `glass-everywhere`, `sparkle-icon`, `emoji-icon`, `tracked-caps-label`, `icon-tile`
  - `motion` (4): `transition-all`, `hover-scale`, `decorative-pulse`, `reduced-motion`
  - `native-fit` (4): `back-gesture`, `drawer-nav`, `hover-only`, `safe-area-off`
  - `performance` (1): `unvirtualized-list`
  - `truthfulness` (2): `unverified-claim`, `invented-stat`
- **Security Boundary**: Pure Node stdlib (`fs`/`path` read-only only; zero network, zero `child_process`, zero `eval`, zero file writes, zero symlink traversal — verified in CI by `scripts/test_unslop_anything.mjs`).

## Skill-Local Helper Scripts & Runtime Templates

| Skill | Path | Purpose |
|---|---|---|
| `mm-terminology` | [`.agents/skills/mm-terminology/scripts/lookup_term.py`](../.agents/skills/mm-terminology/scripts/lookup_term.py) | Read-only deterministic concept & symptom lookup over `references/vocab_index.json` |
| `steam-publish` | [`.agents/skills/steam-publish/scripts/check_steam_build.py`](../.agents/skills/steam-publish/scripts/check_steam_build.py) | Pre-upload SteamPipe depot/VDF/build sanity checks |
| `unity-csharp-scripting` | [`.agents/skills/unity-csharp-scripting/scripts/check_unity_project.py`](../.agents/skills/unity-csharp-scripting/scripts/check_unity_project.py) | Unity `.cs` / `.meta` / GUID parity validator |
| `webapp-testing` | [`.agents/skills/webapp-testing/scripts/with_server.py`](../.agents/skills/webapp-testing/scripts/with_server.py) | Managed dev-server lifecycle wrapper for Playwright tests |
| `mcp-builder` | [`.agents/skills/mcp-builder/scripts/`](../.agents/skills/mcp-builder/scripts/) | MCP server transport (`connections.py`) and automated XML evaluation harness (`evaluation.py`, `example_evaluation.xml`) |
| `mcp-reliability-engineer` | [`.agents/skills/mcp-reliability-engineer/resources/shared_cache_mcp_launcher.mjs`](../.agents/skills/mcp-reliability-engineer/resources/shared_cache_mcp_launcher.mjs) | Generalized content-addressed `sha256(CRLF-normalized package-lock.json)` shared-cache MCP launcher with 40x250ms AV publish retry, detached `--prepare`, ESM `registerHooks`, and `ERR_MODULE_NOT_FOUND` self-heal (tested by [`scripts/test_shared_cache_launcher.mjs`](../scripts/test_shared_cache_launcher.mjs)) |
| `skill-creator` | [`.agents/skills/skill-creator/scripts/`](../.agents/skills/skill-creator/scripts/) | Skill eval runner, benchmark aggregator, and description optimizer |
| `design-taste-frontend` | [`.agents/skills/design-taste-frontend/scripts/`](../.agents/skills/design-taste-frontend/scripts/) | `start.mjs`, `copy-lint.mjs`, `layout/deal.mjs`, and Chromium visual-consistency checker |
| `unslop-anything` | [`.agents/skills/unslop-anything/scripts/detect.js`](../.agents/skills/unslop-anything/scripts/detect.js) | Zero-dependency offline 33-rule mobile & web anti-slop static detector (`rules`, `scan`, `scanSource`, `blankComments`, `isSlopHue`, `main`; `--json`, `--platform`, `--fail-on`, `--list-rules`) |
| `hd2d-world-builder` | [`.agents/skills/hd2d-world-builder/scripts/`](../.agents/skills/hd2d-world-builder/scripts/) | Offline HD-2D blockout, layout, GLB, UV, and Blender clearance tools (`check-world.mjs`, `blockout.mjs`, `check-modeling.mjs`, `check-stage.mjs`, `audit-art.mjs`, `geometry.mjs`, `model.mjs`, `world.mjs`, `check-clearance.py`) plus `templates/{web,godot}/` |
| `telemetry-analyst` | [`.agents/skills/telemetry-analyst/resources/`](../.agents/skills/telemetry-analyst/resources/) | Engine clients (`godot_telemetry_client.gd`, `unity_telemetry_client.cs`, `custom_telemetry_client.h`, `web_telemetry_client.mjs`), `cloudflare_worker.mjs`, `telemetry_envelope.schema.json`, `privacy_manifest.template.json` |
| `qa-lead` | [`.agents/skills/qa-lead/resources/playtest_report.schema.json`](../.agents/skills/qa-lead/resources/playtest_report.schema.json) | Canonical JSON Schema for all 5 read-only playtester persona reports |
| `autonomous-qa-engineer` | [`.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json`](../.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json) | Canonical JSON Schema for Default-FAIL milestone gate artifacts |
| `character-artist` | [`.agents/skills/character-artist/resources/`](../.agents/skills/character-artist/resources/) | Modular character schemas (`modular_character.schema.json`, `eight_view_calibration.schema.json`, `neck_seam_v1.json`), Humanoit v1.1 clean-room allowlist (`humanoit_v11_allowlist.json`), and cross-engine runtime assemblers (`runtime/godot_modular_assembler.gd`, `runtime/UnityModularCharacterAssembler.cs`, `runtime/unreal_mutable_spec.json`, `runtime/web_modular_vrm_assembler.ts`) |

## Automated Test Suites

### Focused regression tests

Find the behavior you want to reproduce, then follow the link to its inputs and expected result.

#### Delivery and review

- [`scripts/test_studio_browser.py`](../scripts/test_studio_browser.py) Check form isolation, screenshot retention and browser profile ownership.
- [`scripts/test_studio_gate.py`](../scripts/test_studio_gate.py) Verify selected pages, fresh reports, viewport coverage and cache invalidation.
- [`scripts/test_studio_history.py`](../scripts/test_studio_history.py) Preserve picker history and outputs after malformed input or publication failure.
- [`scripts/test_studio_servers.py`](../scripts/test_studio_servers.py) Exercise server readiness, output handling and shutdown on both process models.
- [`scripts/test_studio_tiles.py`](../scripts/test_studio_tiles.py) Protect existing photos during repeated and failed section captures.
- [`scripts/test_studio_skill_io.py`](../scripts/test_studio_skill_io.py) Check review startup, report rendering and skill archive integrity.
- [`scripts/test_audit_gates.py`](../scripts/test_audit_gates.py) tests score precision, missing evidence, failed handoffs and owner decisions independently.
- [`scripts/test_audit_gates_contract.py`](../scripts/test_audit_gates_contract.py) checks when a contract alias should detect stale documentation or update a milestone.
- [`scripts/test_audit_studio_benchmark.py`](../scripts/test_audit_studio_benchmark.py) exercises benchmark evidence, reviewer scope, platform selection and deliberately damaged inputs.
- [`scripts/test_audit_studio_capability_claim.py`](../scripts/test_audit_studio_capability_claim.py) checks that an MCP capability claim matches the requested operation and fresh evidence from every required stage.
- [`scripts/test_audit_studio_receipt.py`](../scripts/test_audit_studio_receipt.py) checks that a benchmark receipt binds each stage to its review and recorded digest.

#### Project setup and automation

- [`scripts/test_audit_studio_launch_resume.py`](../scripts/test_audit_studio_launch_resume.py) exercises project publication retries when GitHub tooling is missing or returns an unexpected response.
- [`scripts/test_audit_studio_launchers.py`](../scripts/test_audit_studio_launchers.py) checks that inherited launchers come from the selected studio revision.
- [`scripts/test_audit_studio_curator.py`](../scripts/test_audit_studio_curator.py) covers curator fixtures, model catalog errors, submodule status and action versions.
- [`scripts/test_audit_studio_model.py`](../scripts/test_audit_studio_model.py) tests model discovery across paginated responses, key selection and invalid routing inputs.
- [`scripts/test_audit_studio_orchestration.py`](../scripts/test_audit_studio_orchestration.py) checks overlapping file assignments, missing studio leads, review policy and empty work waves.
- [`scripts/test_audit_studio_parser_roles.py`](../scripts/test_audit_studio_parser_roles.py) distinguishes root options from subcommand options when a parser omits automatic help.
- [`scripts/test_audit_studio_plugin_metadata.py`](../scripts/test_audit_studio_plugin_metadata.py) checks plugin metadata and verifies that opt-in MCP servers start disabled.
- [`scripts/test_audit_studio_repository.py`](../scripts/test_audit_studio_repository.py) tests tool isolation, submodule revisions, wiki links and package version checks.
- [`scripts/test_audit_studio_comments.mjs`](../scripts/test_audit_studio_comments.mjs) exercises comment checks across repository paths, revisions, repeated references and PowerShell input.
- [`scripts/test_audit_studio_wiki.py`](../scripts/test_audit_studio_wiki.py) checks incomplete generated blocks, workflow triggers, code fences and displayed repository URLs.
- [`scripts/test_audit_studio_unreal_endpoint.py`](../scripts/test_audit_studio_unreal_endpoint.py) checks Unreal endpoint syntax and identifies the configuration file that needs correction.

#### Skills, vocabulary and research

- [`scripts/test_audit_studio_research.py`](../scripts/test_audit_studio_research.py) tests research adoption decisions and date boundaries when timestamps cross midnight in UTC.
- [`scripts/test_audit_studio_routing_constraints.py`](../scripts/test_audit_studio_routing_constraints.py) ensures local skill descriptions and engine restrictions survive catalog loading.
- [`scripts/test_audit_studio_scout.py`](../scripts/test_audit_studio_scout.py) checks how the scout reads license declarations from skill files and licenses.
- [`scripts/test_audit_studio_stable_synonyms.py`](../scripts/test_audit_studio_stable_synonyms.py) tests whether synonym iteration order changes vocabulary search scores.
- [`scripts/test_audit_studio_bundle.py`](../scripts/test_audit_studio_bundle.py) verifies that terminology exports cannot overwrite their input and that check mode leaves the bundle alone.

#### Asset import and publication

- [`scripts/test_pipeline_audit_asset.py`](../scripts/test_pipeline_audit_asset.py) checks licenses, import destinations, notices and repeat imports against source file digests.
- [`scripts/test_pipeline_audit_cache_publication.py`](../scripts/test_pipeline_audit_cache_publication.py) tests interrupted cache replacement, invalid sizes and artifact paths that point to the same file.
- [`scripts/test_pipeline_audit_dag_cache.py`](../scripts/test_pipeline_audit_dag_cache.py) checks cache manifests, empty stores and mesh comparisons across seams and coincident layers.
- [`scripts/test_extract_humanoit_cleanroom.py`](../scripts/test_extract_humanoit_cleanroom.py) tests archive approval and keeps the trusted cleanroom catalog separate from extracted content.
- [`scripts/test_extract_humanoit_publication.py`](../scripts/test_extract_humanoit_publication.py) checks output path aliases, temporary locks and recovery after interrupted cleanroom publication.
- [`scripts/test_audit_studio_provenance.py`](../scripts/test_audit_studio_provenance.py) checks asset authorship and signature claims when provenance records are merged.
- [`scripts/test_audit_studio_kit.py`](../scripts/test_audit_studio_kit.py) tests kit permissions, triangle counts, root animation and collisions between exported pieces.
- [`scripts/test_pipeline_audit_hunyuan3d.py`](../scripts/test_pipeline_audit_hunyuan3d.py) checks Hunyuan registration, exported triangle counts and unresolved inputs before transport.
- [`scripts/test_pipeline_audit_vork.py`](../scripts/test_pipeline_audit_vork.py) covers Vork license reporting, nested scenes, exposure checks and setup paths containing spaces.
- [`scripts/test_audit_studio_parts.py`](../scripts/test_audit_studio_parts.py) rejects empty part geometry before export and checks how transparent source images are prepared.
- [`scripts/test_audit_studio_smoke.py`](../scripts/test_audit_studio_smoke.py) tests colliding smoke test outputs and verifies the normalized GLB result.

#### Character geometry and rigging

- [`scripts/test_audit_studio_bridge.mjs`](../scripts/test_audit_studio_bridge.mjs) checks accessor stride, distinguishes a present lock file from a verified one and rejects invalid animation timing.
- [`scripts/test_audit_studio_rig_bridge.mjs`](../scripts/test_audit_studio_rig_bridge.mjs) tests manifest mismatches and distinguishes synthetic hair results from baked geometry.
- [`scripts/test_audit_studio_face_inputs.py`](../scripts/test_audit_studio_face_inputs.py) covers selected vertex bounds, accessor units and the coordinate space used for facial landmarks.
- [`scripts/test_audit_studio_mesh_prior.py`](../scripts/test_audit_studio_mesh_prior.py) checks how the chosen body profile separates hand regions from facial landmarks.
- [`scripts/test_pipeline_audit_character_retopo.py`](../scripts/test_pipeline_audit_character_retopo.py) checks landmark inputs and model weights before retopology or UV remapping.
- [`scripts/test_audit_studio_weight_formats.py`](../scripts/test_audit_studio_weight_formats.py) verifies the accepted model weight formats and rejects unsafe file extensions.
- [`scripts/test_audit_studio_canonical_outputs.py`](../scripts/test_audit_studio_canonical_outputs.py) checks that a cancelled canonical export leaves no completed output record.
- [`scripts/test_audit_studio_primitive_contracts.py`](../scripts/test_audit_studio_primitive_contracts.py) checks primitive selection and measures the area occupied by UV charts.
- [`scripts/test_audit_studio_normal_outcome.py`](../scripts/test_audit_studio_normal_outcome.py) verifies that face polishing actually applies the requested normals.
- [`scripts/test_audit_studio_reflected_outline.py`](../scripts/test_audit_studio_reflected_outline.py) checks bitangent orientation when an outline normal is transformed through a reflection.
- [`scripts/test_audit_studio_tangents.py`](../scripts/test_audit_studio_tangents.py) checks that repaired tangents are normalized and preserve handedness.
- [`scripts/test_audit_studio_spring_coverage.py`](../scripts/test_audit_studio_spring_coverage.py) exercises cyclic spring chains without a root during bone classification and Unity mapping.
- [`scripts/test_audit_studio_vrm_checks.py`](../scripts/test_audit_studio_vrm_checks.py) checks VRM outline references, spring joints, bone budgets and inline neck rings.
- [`scripts/test_audit_studio_rom.py`](../scripts/test_audit_studio_rom.py) tests range-of-motion measurements, joint volume evidence and vertex group ownership.

#### Clothing, hair and visual comparisons

- [`scripts/test_audit_studio_cloth_policy.py`](../scripts/test_audit_studio_cloth_policy.py) checks dependency names in the cloth simulation?s CUDA graph configuration.
- [`scripts/test_audit_studio_garment.py`](../scripts/test_audit_studio_garment.py) tests garment coverage, solver selection, rigid shape preservation and the reported draping backend.
- [`scripts/test_audit_studio_mixed_bases.py`](../scripts/test_audit_studio_mixed_bases.py) checks migration when one body base comes from JSON and the other from a Blender file.
- [`scripts/test_audit_studio_hair.py`](../scripts/test_audit_studio_hair.py) measures hair volume and checks when a neck seam comparison has enough shading evidence.
- [`scripts/test_audit_studio_optimizer.py`](../scripts/test_audit_studio_optimizer.py) checks optimizer cache inputs and the choice of best candidate across trials.
- [`scripts/test_audit_studio_calibration.py`](../scripts/test_audit_studio_calibration.py) tests eight-view calibration input types and rejects non-finite comparison limits.
- [`scripts/test_audit_studio_oracle_outputs.py`](../scripts/test_audit_studio_oracle_outputs.py) checks that captured review images have corresponding render evidence.
- [`scripts/test_audit_studio_reference_precision.py`](../scripts/test_audit_studio_reference_precision.py) exercises reference image decisions at exact measurement thresholds.
- [`scripts/test_audit_studio_views.py`](../scripts/test_audit_studio_views.py) checks turntable coverage and compares votes after the order of the images is swapped.
- [`scripts/test_pipeline_audit_rig.py`](../scripts/test_pipeline_audit_rig.py) tests cyclic rig hierarchies, accessor bounds, data streams and duplicate entries.
- [`scripts/test_pipeline_audit_visual.py`](../scripts/test_pipeline_audit_visual.py) checks transparency, palette decoding, tile edges, lookup tables and image publication.
- [`scripts/test_pipeline_audit_shader_vfx.py`](../scripts/test_pipeline_audit_shader_vfx.py) covers visual effects budgets, frame ordering, flash reduction and experiment inputs.

#### Gameplay, engines and release

- [`scripts/test_audit_studio_economy.py`](../scripts/test_audit_studio_economy.py) tests currency spendability, pity trials, jump inputs and guaranteed hits.
- [`scripts/test_engine_qa_replay.py`](../scripts/test_engine_qa_replay.py) compares replay ticks, captures, hashes and timing, including recovery from malformed evidence.
- [`scripts/test_engine_qa_tsconfig.py`](../scripts/test_engine_qa_tsconfig.py) follows TypeScript configuration inheritance and checks package lookup, cycles and boundary escapes.
- [`scripts/test_audit_studio_mobile.py`](../scripts/test_audit_studio_mobile.py) checks Android bundle manifests and Godot export presets.
- [`scripts/test_pipeline_audit_mobile_release.py`](../scripts/test_pipeline_audit_mobile_release.py) tests memory peaks, thermal samples and mobile release flags.
- [`scripts/test_pipeline_audit_release_compliance.py`](../scripts/test_pipeline_audit_release_compliance.py) checks release evidence across licenses, shipping settings, store metadata and third-party notices.
- [`scripts/test_pipeline_audit_narrative_l10n.py`](../scripts/test_pipeline_audit_narrative_l10n.py) tests localization catalog names, text breaks, reading speed, font metadata and encoding.
- [`scripts/test_pipeline_audit_voice_audio.py`](../scripts/test_pipeline_audit_voice_audio.py) checks audio layout, declared voice efforts, timing drift, offsets and stereo limits.

#### Telemetry and runtime templates

- [`scripts/check_telemetry_schema.py`](../scripts/check_telemetry_schema.py) checks the six registered event payloads against the telemetry schema and rejects missing required fields.
- [`scripts/test_pipeline_audit_telemetry.py`](../scripts/test_pipeline_audit_telemetry.py) covers rejected records, retention, UTF-8 input, measurement precision and ledger identifiers.
- [`scripts/test_telemetry_delivery.mjs`](../scripts/test_telemetry_delivery.mjs) tests browser consent changes during delivery, session timers, batch timing and worker storage.
- [`scripts/test_telemetry_godot.py`](../scripts/test_telemetry_godot.py) checks Godot consent changes, deferred uploads and recovery when local queue writes fail.
- [`scripts/test_telemetry_native.py`](../scripts/test_telemetry_native.py) exercises Unity and Unreal delivery, including retries and replay of saved events.
- [`scripts/test_template_assembler.mjs`](../scripts/test_template_assembler.mjs) checks texture uploads, zone changes and joint settings across levels of detail.
- [`scripts/test_template_contracts.py`](../scripts/test_template_contracts.py) checks playtest grading and requires a single texture binding consistent with the index layout.
- [`scripts/test_template_pose.py`](../scripts/test_template_pose.py) checks facial pose changes in Godot and Unity, plus spring movement limits and reset behavior in Unity.

### Python Unit Test Suites (`python -m unittest discover -s scripts -p "test_*.py" -v`)

- [`scripts/test_agent_memory.py`](../scripts/test_agent_memory.py)
- [`scripts/test_agent_scope.py`](../scripts/test_agent_scope.py)
- [`scripts/test_ai_asset_benchmark.py`](../scripts/test_ai_asset_benchmark.py)
- [`scripts/test_assertion_independence.py`](../scripts/test_assertion_independence.py)
- [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py)
- [`scripts/test_asset_staging.py`](../scripts/test_asset_staging.py)
- [`scripts/test_benchmark_integrity.py`](../scripts/test_benchmark_integrity.py)
- [`scripts/test_benchmark_schedule.py`](../scripts/test_benchmark_schedule.py)
- [`scripts/test_blender_cv_hillclimb.py`](../scripts/test_blender_cv_hillclimb.py)
- [`scripts/test_brief_context.py`](../scripts/test_brief_context.py)
- [`scripts/test_calibration_diff_oracle.py`](../scripts/test_calibration_diff_oracle.py)
- [`scripts/test_canonical_base_and_cache.py`](../scripts/test_canonical_base_and_cache.py)
- [`scripts/test_catalog_owners.py`](../scripts/test_catalog_owners.py)
- [`scripts/test_character_face_wrap.py`](../scripts/test_character_face_wrap.py)
- [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- [`scripts/test_check_repository.py`](../scripts/test_check_repository.py)
- [`scripts/test_closed_loop_3d_driver.py`](../scripts/test_closed_loop_3d_driver.py)
- [`scripts/test_closed_loop_playtester.py`](../scripts/test_closed_loop_playtester.py)
- [`scripts/test_current_models.py`](../scripts/test_current_models.py)
- [`scripts/test_cv_depth_oracle.py`](../scripts/test_cv_depth_oracle.py)
- [`scripts/test_desktop_computer_use_mcp.py`](../scripts/test_desktop_computer_use_mcp.py)
- [`scripts/test_discovery_performance.py`](../scripts/test_discovery_performance.py)
- [`scripts/test_dispatch_contract.py`](../scripts/test_dispatch_contract.py)
- [`scripts/test_done_contract.py`](../scripts/test_done_contract.py)
- [`scripts/test_economy_systems_harness.py`](../scripts/test_economy_systems_harness.py)
- [`scripts/test_engine_ci_helpers.py`](../scripts/test_engine_ci_helpers.py)
- [`scripts/test_engine_qa_pipeline.py`](../scripts/test_engine_qa_pipeline.py)
- [`scripts/test_engine_smoke_runner.py`](../scripts/test_engine_smoke_runner.py)
- [`scripts/test_ffmpeg_capture.py`](../scripts/test_ffmpeg_capture.py)
- [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py)
- [`scripts/test_game_bootstrap_env.py`](../scripts/test_game_bootstrap_env.py)
- [`scripts/test_gameplay_language.py`](../scripts/test_gameplay_language.py)
- [`scripts/test_gameplay_perception.py`](../scripts/test_gameplay_perception.py)
- [`scripts/test_grading_rubric.py`](../scripts/test_grading_rubric.py)
- [`scripts/test_harness_adapter.py`](../scripts/test_harness_adapter.py)
- [`scripts/test_hook_reuse.py`](../scripts/test_hook_reuse.py)
- [`scripts/test_hook_startup.py`](../scripts/test_hook_startup.py)
- [`scripts/test_hunyuan3d_pipeline.py`](../scripts/test_hunyuan3d_pipeline.py)
- [`scripts/test_locomotion_oracle.py`](../scripts/test_locomotion_oracle.py)
- [`scripts/test_mcp_evidence_scope.py`](../scripts/test_mcp_evidence_scope.py)
- [`scripts/test_mcp_pins.py`](../scripts/test_mcp_pins.py)
- [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py)
- [`scripts/test_modular_character_guards.py`](../scripts/test_modular_character_guards.py)
- [`scripts/test_modular_character_schemas.py`](../scripts/test_modular_character_schemas.py)
- [`scripts/test_modular_cloth_motion.py`](../scripts/test_modular_cloth_motion.py)
- [`scripts/test_modular_garment_and_migration.py`](../scripts/test_modular_garment_and_migration.py)
- [`scripts/test_modular_hair_and_outline.py`](../scripts/test_modular_hair_and_outline.py)
- [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py)
- [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- [`scripts/test_oracle_adversarial.py`](../scripts/test_oracle_adversarial.py)
- [`scripts/test_persistent_world.py`](../scripts/test_persistent_world.py)
- [`scripts/test_phase1_hardening.py`](../scripts/test_phase1_hardening.py)
- [`scripts/test_phase1_r2_fixes.py`](../scripts/test_phase1_r2_fixes.py)
- [`scripts/test_phase1_r3_fixes.py`](../scripts/test_phase1_r3_fixes.py)
- [`scripts/test_phase1_r4_precision.py`](../scripts/test_phase1_r4_precision.py)
- [`scripts/test_phase1_r5_closure.py`](../scripts/test_phase1_r5_closure.py)
- [`scripts/test_phase1_r6_audit_closure.py`](../scripts/test_phase1_r6_audit_closure.py)
- [`scripts/test_phase1_r7_review_hardening.py`](../scripts/test_phase1_r7_review_hardening.py)
- [`scripts/test_phase1_r8_adversarial.py`](../scripts/test_phase1_r8_adversarial.py)
- [`scripts/test_phase1_r8_closure.py`](../scripts/test_phase1_r8_closure.py)
- [`scripts/test_phase1_r9_adversarial.py`](../scripts/test_phase1_r9_adversarial.py)
- [`scripts/test_phase1_r9_closure.py`](../scripts/test_phase1_r9_closure.py)
- [`scripts/test_phase1_r10_adversarial.py`](../scripts/test_phase1_r10_adversarial.py)
- [`scripts/test_phase1_r10_closure.py`](../scripts/test_phase1_r10_closure.py)
- [`scripts/test_phase1_r11_high_precision.py`](../scripts/test_phase1_r11_high_precision.py)
- [`scripts/test_phase1_r12_polish.py`](../scripts/test_phase1_r12_polish.py)
- [`scripts/test_postmortem_registry.py`](../scripts/test_postmortem_registry.py)
- [`scripts/test_prompt_owners.py`](../scripts/test_prompt_owners.py)
- [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py)
- [`scripts/test_release_tags.py`](../scripts/test_release_tags.py)
- [`scripts/test_rig_pipeline.py`](../scripts/test_rig_pipeline.py)
- [`scripts/test_rig_solvers.py`](../scripts/test_rig_solvers.py)
- [`scripts/test_runtime_templates.py`](../scripts/test_runtime_templates.py)
- [`scripts/test_scoped_objectives.py`](../scripts/test_scoped_objectives.py)
- [`scripts/test_sculta_reference.py`](../scripts/test_sculta_reference.py)
- [`scripts/test_shader_vfx_pipeline.py`](../scripts/test_shader_vfx_pipeline.py)
- [`scripts/test_skeleton_canonical_56.py`](../scripts/test_skeleton_canonical_56.py)
- [`scripts/test_skill_descriptors.py`](../scripts/test_skill_descriptors.py)
- [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py)
- [`scripts/test_skill_scout.py`](../scripts/test_skill_scout.py)
- [`scripts/test_studio_benchmark.py`](../scripts/test_studio_benchmark.py)
- [`scripts/test_studio_ci_contract.py`](../scripts/test_studio_ci_contract.py)
- [`scripts/test_studio_curator.py`](../scripts/test_studio_curator.py)
- [`scripts/test_studio_inventory.py`](../scripts/test_studio_inventory.py)
- [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py)
- [`scripts/test_studio_render.py`](../scripts/test_studio_render.py)
- [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py)
- [`scripts/test_tool_references.py`](../scripts/test_tool_references.py)
- [`scripts/test_transitive_license_audit.py`](../scripts/test_transitive_license_audit.py)
- [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py)
- [`scripts/test_ue59_and_research.py`](../scripts/test_ue59_and_research.py)
- [`scripts/test_ui_unslop_audit.py`](../scripts/test_ui_unslop_audit.py)
- [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py)
- [`scripts/test_vocab_hook_preinvocation.py`](../scripts/test_vocab_hook_preinvocation.py)
- [`scripts/test_vocab_install.py`](../scripts/test_vocab_install.py)
- [`scripts/test_vocab_parity_and_quality.py`](../scripts/test_vocab_parity_and_quality.py)
- [`scripts/test_vocab_translator.py`](../scripts/test_vocab_translator.py)
- [`scripts/test_vocabulary_performance.py`](../scripts/test_vocabulary_performance.py)
- [`scripts/test_vocabulary_prefilters.py`](../scripts/test_vocabulary_prefilters.py)
- [`scripts/test_voice_audio_pipeline.py`](../scripts/test_voice_audio_pipeline.py)
- [`scripts/test_vork_pipeline.py`](../scripts/test_vork_pipeline.py)
- [`scripts/test_vrm1_rig_guards.py`](../scripts/test_vrm1_rig_guards.py)
- [`scripts/test_wiki_inventory.py`](../scripts/test_wiki_inventory.py)
- [`scripts/test_wiki_sync.py`](../scripts/test_wiki_sync.py)
- [`scripts/test_yarn_manuscript_gate.py`](../scripts/test_yarn_manuscript_gate.py)

### Node 24 Test Suites (`node --test scripts/test_*.mjs`)

- [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs)
- [`scripts/test_design_taste_frontend.mjs`](../scripts/test_design_taste_frontend.mjs)
- [`scripts/test_hd2d_world_builder.mjs`](../scripts/test_hd2d_world_builder.mjs) — offline `hd2d-world-builder` integrity, syntax/safety, blockout, GLB modeling/stage/UV audit, and negative-route regression tests.
- [`scripts/test_humanoit_cleanroom_bridge.mjs`](../scripts/test_humanoit_cleanroom_bridge.mjs)
- [`scripts/test_humanoit_rig_physics_bridge.mjs`](../scripts/test_humanoit_rig_physics_bridge.mjs)
- [`scripts/test_shared_cache_launcher.mjs`](../scripts/test_shared_cache_launcher.mjs) — content-addressed shared-cache MCP launcher CRLF-invariant lockfile hashing, staging verification, AV publish retry, ESM resolution/self-heal, and manifest/workspace guards.
- [`scripts/test_telemetry_web_worker.mjs`](../scripts/test_telemetry_web_worker.mjs)
- [`scripts/test_unslop_anything.mjs`](../scripts/test_unslop_anything.mjs)
