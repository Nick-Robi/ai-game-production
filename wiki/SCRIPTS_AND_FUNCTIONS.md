# Scripts, CLI Commands & Public Functions Reference

The studio uses Python 3.12+ for production tools and Node 24 for TypeScript checks. Run commands from the studio root unless indicated.

## Launch a game

Start with `New-Game.cmd` or [`scripts/new_game.py`](../scripts/new_game.py). See the launch walkthrough in `README.md` for the interview and offline rehearsal. Keep launch state outside the game. A changed brief needs a fresh review.

- [`scripts/game_inheritance.py`](../scripts/game_inheritance.py) installs the rehab kit, roles, skills, production brief and engine scaffold. It checks the result before publication.
- [`scripts/game_guard.py`](../scripts/game_guard.py) selects features and checks the inherited controls locally and in CI.
- [`scripts/game_catalog.py`](../scripts/game_catalog.py) loads the selected studio revision for routing and character reviews. In a fresh game clone set `STUDIO_SOURCE` to a studio checkout containing that revision. The original setup stores the path in local Git configuration.
- [`scripts/test_new_game.py`](../scripts/test_new_game.py) exercises launch, privacy and recovery. [`scripts/test_game_inheritance.py`](../scripts/test_game_inheritance.py) covers skill selection, portable routing, deliberate faults and real installations when `REHAB_KIT_DIR` is available.

[`scripts/test_mobile_launch.py`](../scripts/test_mobile_launch.py) checks mobile platform selection, desktop exclusions, setup prerequisites and release commands from a clean clone. With `REHAB_KIT_DIR` set it also checks a full kit install and deliberately damaged inheritance.

## Live and unattended Blender review

Use the `scripts/character_studio/workflow.txt` and the `scripts/character_studio/fidelity.txt` and `scripts/character_studio/rigging.txt` research notes. The viewer reads geometry snapshots in publication order. Guided work writes replayable revisions. The batch commands fail on invalid measurements and preserve the source file.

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

## Executive Summary

| Script | Language | CLI Subcommands | Public Classes | Public Functions | Companion Test Suite |
|---|---|---:|---:|---:|---|
| [`scripts/asset_kit_retarget.py`](../scripts/asset_kit_retarget.py) | Python 3.12+ *(library)* | 0 | 0 | 8 | [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py) |
| [`scripts/asset_pipeline.py`](../scripts/asset_pipeline.py) | Python 3.12+ | 13 | 2 | 48 | [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py) |
| [`scripts/blender_character_worker.py`](../scripts/blender_character_worker.py) | Python 3.12+ *(library / bpy)* | 0 | 0 | 6 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/character_face_wrap.py`](../scripts/character_face_wrap.py) | Python 3.12+ *(library)* | 0 | 0 | 10 | [`scripts/test_character_face_wrap.py`](../scripts/test_character_face_wrap.py) |
| [`scripts/character_mesh_segment.py`](../scripts/character_mesh_segment.py) | Python 3.12+ *(library)* | 0 | 0 | 5 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/character_retopo_guards.py`](../scripts/character_retopo_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/character_retopo_pipeline.py`](../scripts/character_retopo_pipeline.py) | Python 3.12+ | 7 | 0 | 5 | [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py) |
| [`scripts/check_repository.py`](../scripts/check_repository.py) | Python 3.12+ | 0 | 0 | 14 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) |
| [`scripts/colab_compute_guards.py`](../scripts/colab_compute_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 3 | [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) |
| [`scripts/contract_reader.py`](../scripts/contract_reader.py) | Python 3.12+ *(library)* | 0 | 0 | 2 | [`scripts/test_done_contract.py`](../scripts/test_done_contract.py) |
| [`scripts/done_contract.py`](../scripts/done_contract.py) | Python 3.12+ | 9 | 0 | 28 | [`scripts/test_done_contract.py`](../scripts/test_done_contract.py) |
| [`scripts/economy_systems_harness.py`](../scripts/economy_systems_harness.py) | Python 3.12+ | 4 | 0 | 7 | [`scripts/test_economy_systems_harness.py`](../scripts/test_economy_systems_harness.py) |
| [`scripts/engine_qa_pipeline.py`](../scripts/engine_qa_pipeline.py) | Python 3.12+ | 14 | 0 | 18 | [`scripts/test_engine_qa_pipeline.py`](../scripts/test_engine_qa_pipeline.py) |
| [`scripts/engine_smoke_runner.py`](../scripts/engine_smoke_runner.py) | Python 3.12+ | 3 | 0 | 7 | [`scripts/test_engine_smoke_runner.py`](../scripts/test_engine_smoke_runner.py) |
| [`scripts/game_bootstrap.py`](../scripts/game_bootstrap.py) | Python 3.12+ | 3 | 0 | 5 | [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py) |
| [`scripts/grading_rubric.py`](../scripts/grading_rubric.py) | Python 3.12+ | 4 | 0 | 9 | [`scripts/test_grading_rubric.py`](../scripts/test_grading_rubric.py) |
| [`scripts/hunyuan3d_pipeline.py`](../scripts/hunyuan3d_pipeline.py) | Python 3.12+ | 8 | 0 | 10 | [`scripts/test_hunyuan3d_pipeline.py`](../scripts/test_hunyuan3d_pipeline.py) |
| [`scripts/mobile_audit_helpers.py`](../scripts/mobile_audit_helpers.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py) |
| [`scripts/mobile_release_pipeline.py`](../scripts/mobile_release_pipeline.py) | Python 3.12+ | 6 | 0 | 5 | [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py) |
| [`scripts/model_efficiency.py`](../scripts/model_efficiency.py) | Python 3.12+ | 5 | 0 | 22 | [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py) |
| [`scripts/narrative_l10n_pipeline.py`](../scripts/narrative_l10n_pipeline.py) | Python 3.12+ | 5 | 0 | 7 | [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py) |
| [`scripts/option1_3d_guards.py`](../scripts/option1_3d_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py) |
| [`scripts/reference_image_audit.py`](../scripts/reference_image_audit.py) | Python 3.12+ *(library)* | 0 | 0 | 2 | [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py) |
| [`scripts/release_compliance_pipeline.py`](../scripts/release_compliance_pipeline.py) | Python 3.12+ | 7 | 0 | 9 | [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py) |
| [`scripts/repository_discovery.py`](../scripts/repository_discovery.py) | Python 3.12+ *(library)* | 0 | 0 | 0 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) |
| [`scripts/repository_frontmatter.py`](../scripts/repository_frontmatter.py) | Python 3.12+ *(library)* | 0 | 0 | 1 | [`scripts/test_check_repository.py`](../scripts/test_check_repository.py) |
| [`scripts/rig_pipeline.py`](../scripts/rig_pipeline.py) | Python 3.12+ | 2 | 0 | 5 | [`scripts/test_rig_pipeline.py`](../scripts/test_rig_pipeline.py) |
| [`scripts/shader_vfx_pipeline.py`](../scripts/shader_vfx_pipeline.py) | Python 3.12+ | 6 | 0 | 10 | [`scripts/test_shader_vfx_pipeline.py`](../scripts/test_shader_vfx_pipeline.py) |
| [`scripts/skill_routing.py`](../scripts/skill_routing.py) | Python 3.12+ *(library)* | 0 | 0 | 7 | [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py) |
| [`scripts/skill_scout.py`](../scripts/skill_scout.py) | Python 3.12+ | 4 | 0 | 25 | [`scripts/test_skill_scout.py`](../scripts/test_skill_scout.py) |
| [`scripts/studio_benchmark.py`](../scripts/studio_benchmark.py) | Python 3.12+ | 0 | 2 | 17 | [`scripts/test_studio_benchmark.py`](../scripts/test_studio_benchmark.py) |
| [`scripts/studio_curator.py`](../scripts/studio_curator.py) | Python 3.12+ | 5 | 0 | 21 | [`scripts/test_studio_curator.py`](../scripts/test_studio_curator.py) |
| [`scripts/studio_orchestrator.py`](../scripts/studio_orchestrator.py) | Python 3.12+ | 9 | 1 | 24 | [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) · [`scripts/test_skill_routing.py`](../scripts/test_skill_routing.py) |
| [`scripts/telemetry_pipeline.py`](../scripts/telemetry_pipeline.py) | Python 3.12+ | 7 | 2 | 26 | [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py) |
| [`scripts/ue58_guards.py`](../scripts/ue58_guards.py) | Python 3.12+ *(library)* | 0 | 0 | 6 | [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py) |
| [`scripts/visual_pipeline.py`](../scripts/visual_pipeline.py) | Python 3.12+ | 10 | 1 | 20 | [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py) |
| [`scripts/voice_audio_pipeline.py`](../scripts/voice_audio_pipeline.py) | Python 3.12+ | 8 | 1 | 13 | [`scripts/test_voice_audio_pipeline.py`](../scripts/test_voice_audio_pipeline.py) |
| [`scripts/vork_pipeline.py`](../scripts/vork_pipeline.py) | Python 3.12+ | 9 | 0 | 15 | [`scripts/test_vork_pipeline.py`](../scripts/test_vork_pipeline.py) |
| [`scripts/wiki_sync.py`](../scripts/wiki_sync.py) | Python 3.12+ | 5 | 0 | 25 | [`scripts/test_wiki_sync.py`](../scripts/test_wiki_sync.py) |
| [`scripts/comment_rules.ts`](../scripts/comment_rules.ts) | Node 24 TypeScript | 0 (flags) | 0 | 4 exports | [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs) |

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

## `scripts/blender_character_worker.py`

- **File**: [`scripts/blender_character_worker.py`](../scripts/blender_character_worker.py) · **Tests**: [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- **Purpose**: Headless Blender `5.2+/5.3` execution worker running mandatory `bmesh` sanitization, semantic `.sculpt_face_set` tagging, `QRemeshify` (`Quadwild` Bi-MDF ctypes) with `quadriflow_remesh` (`use_mesh_symmetry`) + QEM decimation routing, `SHRINKWRAP` + `DATA_TRANSFER` custom normals, locked `TRIANGULATE`, and engine-safe PNG GLB export.
- **Public Functions**: `resolve_qremeshify_dir()`, `build_quadriflow_kwargs()`, `build_export_kwargs()`, `execute_blender_job()`, `main()`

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

## `scripts/ci_local.py`

Runs the pull-request CI jobs from `.github/workflows` on the local machine by reading the workflow files directly, so local runs match GitHub. GitHub skips these jobs for the repository owner, who runs them here instead (Linux jobs from Linux/WSL/macOS, Windows jobs from PowerShell). Usage: `python scripts/ci_local.py [--list] [--job ID] [--base BRANCH] [--keep-going]`.

Public API: `parse_jobs`, `gating_workflows`, `expand`, `main`

## `scripts/colab_compute_guards.py`

- **File**: [`scripts/colab_compute_guards.py`](../scripts/colab_compute_guards.py) · **Tests**: [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py) · **Rule**: [`.agents/rules/colab-blackwell-compute.md`](../.agents/rules/colab-blackwell-compute.md)
- **Purpose**: Shared Google Colab `G4` Blackwell (`96 GB sm_120`, `~8.8–9.0 CU/hr`) vs local Windows RTX 5080 (`16 GB`, `0 CU`) vs `L4` (`24 GB`) compute capability metadata, `colab-safe-run -Gpu G4` / `colab-operator` credit-guard directives, and `build_capability_map` / `route_pipeline` / `build_delegation_brief` injectors across all 14 visual/rig/anim/audio compute roles.
- **Public Functions**: `get_colab_blackwell_directive()`, `colab_compute_for_pipeline()`, `format_colab_compute_markdown_lines()`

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

## `scripts/game_bootstrap.py`

- **File**: [`scripts/game_bootstrap.py`](../scripts/game_bootstrap.py) · **Tests**: [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py)
- **Purpose**: Initializes a fresh `game/` workspace layout (`game/src`, `game/assets/provenance`, `game/data`, `game/evidence/cards`, `game/tests`, Default-FAIL `game/feature_ledger.json`, `PRODUCTION.md` vision fields, and Metric Gym + smoke scripts for `godot`, `web`, `unity`, `unreal`, or `custom`), scaffolds Default-FAIL `handoff.json`/`grade.json` skeletons for `studio/done_contract.json` nodes with non-owner reviewers, and deterministically merges per-role `game/assets/provenance/**/*.provenance.json` shards into `game/assets/visual_provenance.json` and `game/compliance/human_authorship_ledger.json`.
- **Public Functions**: `init_game()`, `scaffold_evidence()`, `merge_provenance()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `init-game` | `--dry-run`, `--engine`, `--force`, `--genre`, `--mobile`, `--mode`, `--project-root`, `--seed`, `--tick-hz`, `--title` |
| `merge-provenance` | `--dry-run`, `--mode`, `--project-root`, `--require-c2pa` |
| `scaffold-evidence` | `--commit-sha`, `--domain`, `--node`, `--overwrite`, `--project-root`, `--reviewer` |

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

## `scripts/mobile_audit_helpers.py`

- **File**: [`scripts/mobile_audit_helpers.py`](../scripts/mobile_audit_helpers.py) · **Tests**: [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py)
- **Purpose**: Pure-stdlib mobile compliance and bootstrap helpers checking 16 KB ELF + uncompressed ZIP `.so` offsets (`arm64-v8a` / `x86_64`), Android manifest/Gradle secret gates, Apple `PrivacyInfo.xcprivacy` Required Reason API codes + `Info.plist` ATT/version parity, Godot/Unity/Unreal/Web/Custom mobile preflight checks, the 4-stage `mobile-game` orchestrator DAG, and `--mobile` `game_bootstrap.py` defaults.
- **Public Functions**: `check_elf_bytes_16kb()`, `audit_android_bundle()`, `audit_ios_privacy()`, `audit_mobile_project()`, `mobile_pipeline_stages()`, `apply_mobile_bootstrap()`

## `scripts/mobile_release_pipeline.py`

- **File**: [`scripts/mobile_release_pipeline.py`](../scripts/mobile_release_pipeline.py) · **Tests**: [`scripts/test_mobile_release_pipeline.py`](../scripts/test_mobile_release_pipeline.py)
- **Public Functions**: `probe_mobile_doctor()`, `audit_mobile_storefront()`, `audit_mobile_soak()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-android-bundle` | `--max-base-mb`, `--max-install-pack-mb` |
| `audit-ios-privacy` | `--info-plist` |
| `audit-mobile-project` | `--engine` |
| `audit-mobile-soak` | `--max-ram-mb`, `--max-thermal-drift-pct`, `--min-minutes`, `--sustained-ratio`, `--target-fps` |
| `audit-mobile-storefront` | `--help` |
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

## `scripts/narrative_l10n_pipeline.py`

- **File**: [`scripts/narrative_l10n_pipeline.py`](../scripts/narrative_l10n_pipeline.py) · **Tests**: [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py)
- **Public Functions**: `audit_dialogue_graph()`, `audit_l10n_catalogs()`, `audit_font_rfn()`, `audit_kinsoku()`, `generate_pseudo_locale()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-dialogue` | `--max-cpl`, `--max-cps` |
| `audit-font-rfn` | `--reserved-name` |
| `audit-kinsoku` | `--duration-ms`, `--max-cjk-cps` |
| `audit-l10n` | `--help` |
| `pseudo-l10n` | `--expansion-pct`, `--mode`, `--output` |

## `scripts/option1_3d_guards.py`

- **File**: [`scripts/option1_3d_guards.py`](../scripts/option1_3d_guards.py) · **Tests**: [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- **Purpose**: Shared Mainlined Option 1 (`pixal3d.cpp`, `SkinTokens`, `Kimodo SOMA`, `FLUX.2-klein-4B`) + Option 3 ON-HOLD (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6`) model catalogs, blocked NC/geo-restricted rules (`nvdiffrast`, `PartField`/`PartUV`, `FLUX.2-klein-9B`, `Qwen-Image-2.1`, `IC-Light-v2`, `Kimodo SMPL-X`, `HY-Motion-1.0`, `Hunyuan3D-2.x`), unified `.gemini/settings.json` + `.agents/plugins/*` MCP loader, glTF `EXT_texture_webp`/`meshopt` engine extension guards, `3d_prop_environment` grading anchor, Meta `DINOv3 §1(b)(v)` weapon AUP check, and `stage0_canonical` ComfyUI workflow builder.
- **Public Functions**: `build_stage0_canonical_workflow()`, `load_all_mcp_servers()`, `check_gltf_engine_extensions()`, `check_dinov3_weapon_advisory()`, `collect_provenance_records()`

## `scripts/reference_image_audit.py`

- **File**: [`scripts/reference_image_audit.py`](../scripts/reference_image_audit.py) · **Tests**: [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- **Purpose**: Pure-stdlib Stage 0 reference-image quality & canon auditor checking resolution (`>=1024px`), pre-matted RGBA transparency (`pixal3d-sv`/`pixal3d-mv`), uniform border stddev, framing margins (`>=6%`), interior hole integrity (`<=0.5%`), foreground-masked `[30-240 sRGB]` delight legality, and flat-cel `TRELLIS.2` risk.
- **Public Functions**: `extract_reference_grading_flags()`, `audit_reference_impl()`

## `scripts/release_compliance_pipeline.py`

- **File**: [`scripts/release_compliance_pipeline.py`](../scripts/release_compliance_pipeline.py) · **Tests**: [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py)
- **Public Functions**: `audit_sbom()`, `audit_ai_compliance()`, `audit_compliance_bundle()`, `audit_steampipe_config()`, `audit_elf_16kb_alignment()`, `audit_storefront_manifest()`, `audit_third_party_compliance()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-ai-compliance` | `--mode`, `--no-eu-art50`, `--no-usco-ledger`, `--project-root` |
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
| `inspect` | `--allow-helper-bones`, `--allow-split-actions`, `--allow-unverified-meshopt`, `--check-arkit52`, `--deform-only`, `--engine`, `--max-bones`, `--max-influences`, `--require-skin` |
| `validate` | `--allow-helper-bones`, `--allow-split-actions`, `--allow-unverified-meshopt`, `--check-arkit52`, `--deform-only`, `--engine`, `--max-bones`, `--max-influences`, `--require-skin` |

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
- **Registry endpoints** (public, unauthenticated): `https://skills.sh/api/search?q=&limit=` and `https://skills.sh/api/v1/skills/audit/<owner>/<repo>/<skill>`. Exit codes: `0` PASS, `3` HOLD, `4` FAIL, `2` error.
- **Public Functions**: `tokenize()`, `http_get_json()`, `parse_skill_ref()`, `load_local_skills()`, `load_linked_skill_repos()`, `match_local_skills()`, `classify_local_coverage()`, `search_registry()`, `annotate_candidates()`, `summarize_audits()`, `fetch_audit()`, `discover()`, `fetch_quarantine()`, `locate_skill_dir()`, `detect_license_text()`, `detect_license()`, `scan_skill_dir()`, `decide_verdict()`, `inspect_skill()`, `build_notice_md()`, `vendor_skill()`, `format_discover_markdown()`, `format_inspect_markdown()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit` | `--timeout` |
| `discover` | `--audit-top`, `--format`, `--limit`, `--offline`, `--root`, `--timeout` |
| `inspect` | `--dest`, `--format`, `--offline-audit`, `--ref`, `--timeout`, `--today` |
| `vendor` | `--accept-hold`, `--apply`, `--commit`, `--format`, `--rename`, `--root`, `--timeout`, `--today` |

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
| `validate-handoff` | `--allow-single-family`, `--expected-reviewer-model`, `--format`, `--pass-threshold`, `--project-root`, `--require-done-node`, `--require-grading`, `--require-pass` |

## `scripts/telemetry_pipeline.py`

- **File**: [`scripts/telemetry_pipeline.py`](../scripts/telemetry_pipeline.py) · **Tests**: [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py)
- **Public Classes**: `CollectorState`, `TelemetryCollectorServer`
- **Public Functions**: `skill_resources_dir()`, `hmac_sha256_hex()`, `pseudonymize_player()`, `mint_platform_ticket()`, `verify_platform_ticket()`, `mint_session_token()`, `verify_session_token()`, `reconstruct_server_timestamp()`, `validate_event()`, `decompress_bounded_gzip()`, `check_srm()`, `cuped_adjust()`, `msprt_test()`, `benjamini_hochberg()`, `kaplan_meier()`, `gini_coefficient()`, `iter_jsonl_events()`, `analyze_events()`, `generate_duckdb_sql()`, `load_tombstones()`, `apply_tombstone_and_compact()`, `verify_privacy_manifest()`, `scaffold_workspace()`, `generate_synthetic_fixture()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `analyze` | `--cell-size-m`, `--emit-duckdb-sql`, `--enforce-guardrails` |
| `init` | `--engine`, `--no-cloudflare-worker`, `--project-root` |
| `serve` | `--data-dir`, `--host`, `--jwt-secret`, `--kms-pepper`, `--port`, `--require-signed-tickets`, `--ticket-secret` |
| `simulate` | `--output`, `--players`, `--seed` |
| `tombstone` | `--data-dir`, `--player-hash`, `--prune-older-than-days`, `--reason` |
| `validate` | `--allow-c2s-economy` |
| `verify-privacy` | `--manifest` |

## `scripts/ue58_guards.py`

- **File**: [`scripts/ue58_guards.py`](../scripts/ue58_guards.py) · **Tests**: [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py)
- **Public Functions**: `next_thinking_level()`, `select_engine_references()`, `apply_brief_guards()`, `format_effort_and_refs()`, `append_engine_refs_markdown()`, `audit_unreal_ue58_extensions()`

## `scripts/visual_pipeline.py`

- **File**: [`scripts/visual_pipeline.py`](../scripts/visual_pipeline.py) · **Tests**: [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py)
- **Public Classes**: `ModelCheckResult`
- **Public Functions**: `canonical_model_id()`, `check_visual_model()`, `sha256_file()`, `decode_png()`, `relative_luminance()`, `wcag_contrast_ratio()`, `apca_lc()`, `audit_svg()`, `audit_image()`, `audit_sprite()`, `audit_silhouette()`, `audit_cube_lut()`, `audit_palette()`, `audit_reference()`, `emit_comfy_workflow()`, `record_visual_provenance()`, `verify_visual_provenance()`, `extract_grading_defect_flags()`, `build_parser()`, `main()`

| Subcommand | Accepted Flags |
|---|---|
| `audit-image` | `--capsule-slot`, `--check-alpha-coverage`, `--check-contrast`, `--check-pbr-albedo`, `--check-pot`, `--emit-grading-flags`, `--min-alpha-coverage` |
| `audit-lut` | `--help` |
| `audit-palette` | `--help` |
| `audit-reference` | `--emit-grading-flags`, `--generator`, `--max-bg-stddev`, `--max-fg-clipped-pct`, `--max-fg-crushed-pct`, `--max-fg-coverage`, `--max-interior-hole-pct`, `--min-fg-coverage`, `--min-margin-pct`, `--min-res`, `--require-alpha` |
| `audit-silhouette` | `--align-bbox`, `--alpha-threshold`, `--bg-tolerance`, `--emit-grading-flags`, `--fill-holes`, `--grid-size`, `--mask-mode`, `--min-iou` |
| `audit-sprite` | `--allow-soft-alpha`, `--max-colors`, `--pixel-scale`, `--tile-size`, `--wang-edges` |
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
| `analyze-wav` | `--check-vo-handles`, `--pre-lossy`, `--require-24bit`, `--require-mono`, `--target-lkfs`, `--tolerance` |
| `audit-loop` | `--beats-per-bar`, `--bpm`, `--max-seam-delta`, `--tolerance-ms` |
| `audit-viseme` | `--help` |
| `check-model` | `--weight-file` |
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

## `scripts/comment_rules.ts`

- **File**: [`scripts/comment_rules.ts`](../scripts/comment_rules.ts) · **Tests**: [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs)
- **CLI Flags**: `--strict`, `--staged`, `--diff <ref>`, `--why-only` (with `--staged`/`--diff`: check only added/removed WHY lines), `--json`, `--context <code|commit|issue|mr>`, `<paths...>`
- **CI Helper**: `scripts/ci_fetch_target_branch.sh` `<target> [remote]` unshallows a CI clone and fetches the target branch with `--filter=blob:none` so `--diff origin/<target>` has a merge base.
- **Exported Symbols**: `AuditContext`, `AnchorResolver`, `checkSource(filePath, source, strict?, context?, resolveAnchor?)`, `isCommitIssueOrMrPath`
- **Enforced Rules**: `no-line-comment`, `no-block-comment`, `no-jsdoc`, `no-docstring`, `no-lint-suppression`, `no-ticket-comment`, plus typed-rationale rules `no-untyped-why`, `no-long-why`, `no-excuse-comment`, `no-hedged-why`, `no-unanchored-why`, `no-unresolved-why-anchor`, and (`--diff` only) `no-unjustified-why-removal` (with exemptions for shebangs including after a UTF-8 BOM, type directives, narrative signals, generated-file banners, `.gitignore`, and legal notices; skips vendored skills and generated files).
- **WHY Review Output**: `--staged`/`--diff` print every added and removed `WHY(<kind>):` line (JSON: `why_added`, `why_removed`, `why_removal_trailers`).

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
| `steam-publish` | [`.agents/skills/steam-publish/scripts/check_steam_build.py`](../.agents/skills/steam-publish/scripts/check_steam_build.py) | Pre-upload SteamPipe depot/VDF/build sanity checks |
| `unity-csharp-scripting` | [`.agents/skills/unity-csharp-scripting/scripts/check_unity_project.py`](../.agents/skills/unity-csharp-scripting/scripts/check_unity_project.py) | Unity `.cs` / `.meta` / GUID parity validator |
| `webapp-testing` | [`.agents/skills/webapp-testing/scripts/with_server.py`](../.agents/skills/webapp-testing/scripts/with_server.py) | Managed dev-server lifecycle wrapper for Playwright tests |
| `mcp-builder` | [`.agents/skills/mcp-builder/scripts/`](../.agents/skills/mcp-builder/scripts/) | MCP server transport (`connections.py`) and automated XML evaluation harness (`evaluation.py`, `example_evaluation.xml`) |
| `skill-creator` | [`.agents/skills/skill-creator/scripts/`](../.agents/skills/skill-creator/scripts/) | Skill eval runner, benchmark aggregator, and description optimizer |
| `design-taste-frontend` | [`.agents/skills/design-taste-frontend/scripts/`](../.agents/skills/design-taste-frontend/scripts/) | `start.mjs`, `copy-lint.mjs`, `layout/deal.mjs`, and Chromium visual-consistency checker |
| `unslop-anything` | [`.agents/skills/unslop-anything/scripts/detect.js`](../.agents/skills/unslop-anything/scripts/detect.js) | Zero-dependency offline 33-rule mobile & web anti-slop static detector (`rules`, `scan`, `scanSource`, `blankComments`, `isSlopHue`, `main`; `--json`, `--platform`, `--fail-on`, `--list-rules`) |
| `telemetry-analyst` | [`.agents/skills/telemetry-analyst/resources/`](../.agents/skills/telemetry-analyst/resources/) | Engine clients (`godot_telemetry_client.gd`, `unity_telemetry_client.cs`, `custom_telemetry_client.h`, `web_telemetry_client.mjs`), `cloudflare_worker.mjs`, `telemetry_envelope.schema.json`, `privacy_manifest.template.json` |
| `qa-lead` | [`.agents/skills/qa-lead/resources/playtest_report.schema.json`](../.agents/skills/qa-lead/resources/playtest_report.schema.json) | Canonical JSON Schema for all 5 read-only playtester persona reports |
| `autonomous-qa-engineer` | [`.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json`](../.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json) | Canonical JSON Schema for Default-FAIL milestone gate artifacts |

## Automated Test Suites

### Python Unit Test Suites (`python -m unittest discover -s scripts -p "test_*.py" -v`)

- [`scripts/test_asset_pipeline.py`](../scripts/test_asset_pipeline.py)
- [`scripts/test_character_face_wrap.py`](../scripts/test_character_face_wrap.py)
- [`scripts/test_character_retopo_pipeline.py`](../scripts/test_character_retopo_pipeline.py)
- [`scripts/test_check_repository.py`](../scripts/test_check_repository.py)
- [`scripts/test_done_contract.py`](../scripts/test_done_contract.py)
- [`scripts/test_economy_systems_harness.py`](../scripts/test_economy_systems_harness.py)
- [`scripts/test_engine_qa_pipeline.py`](../scripts/test_engine_qa_pipeline.py)
- [`scripts/test_engine_smoke_runner.py`](../scripts/test_engine_smoke_runner.py)
- [`scripts/test_game_bootstrap.py`](../scripts/test_game_bootstrap.py)
- [`scripts/test_grading_rubric.py`](../scripts/test_grading_rubric.py)
- [`scripts/test_hunyuan3d_pipeline.py`](../scripts/test_hunyuan3d_pipeline.py)
- [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py)
- [`scripts/test_narrative_l10n_pipeline.py`](../scripts/test_narrative_l10n_pipeline.py)
- [`scripts/test_option1_3d_guards.py`](../scripts/test_option1_3d_guards.py)
- [`scripts/test_release_compliance_pipeline.py`](../scripts/test_release_compliance_pipeline.py)
- [`scripts/test_rig_pipeline.py`](../scripts/test_rig_pipeline.py)
- [`scripts/test_shader_vfx_pipeline.py`](../scripts/test_shader_vfx_pipeline.py)
- [`scripts/test_skill_scout.py`](../scripts/test_skill_scout.py)
- [`scripts/test_studio_benchmark.py`](../scripts/test_studio_benchmark.py)
- [`scripts/test_studio_curator.py`](../scripts/test_studio_curator.py)
- [`scripts/test_studio_orchestrator.py`](../scripts/test_studio_orchestrator.py)
- [`scripts/test_telemetry_pipeline.py`](../scripts/test_telemetry_pipeline.py)
- [`scripts/test_ue58_guards.py`](../scripts/test_ue58_guards.py)
- [`scripts/test_visual_pipeline.py`](../scripts/test_visual_pipeline.py)
- [`scripts/test_voice_audio_pipeline.py`](../scripts/test_voice_audio_pipeline.py)
- [`scripts/test_vork_pipeline.py`](../scripts/test_vork_pipeline.py)
- [`scripts/test_wiki_sync.py`](../scripts/test_wiki_sync.py)

### Node 24 Test Suites (`node --test scripts/test_*.mjs`)

- [`scripts/test_comment_rules.mjs`](../scripts/test_comment_rules.mjs)
- [`scripts/test_design_taste_frontend.mjs`](../scripts/test_design_taste_frontend.mjs)
- [`scripts/test_telemetry_web_worker.mjs`](../scripts/test_telemetry_web_worker.mjs)
- [`scripts/test_unslop_anything.mjs`](../scripts/test_unslop_anything.mjs)
