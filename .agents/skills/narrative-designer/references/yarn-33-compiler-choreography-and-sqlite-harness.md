# Yarn 3.3 Compiler Hardening, Manuscript LIS Diffing, Choreography & SQLite Execution Harness

> Progressive-disclosure production reference for `narrative_designer`, `localization_lead`, `voice_director`, and `game_programmer`. All patterns are engine-agnostic/Unity-ready and paired with `scripts/yarn_manuscript_gate.py` and `scripts/narrative_l10n_pipeline.py`.

---

## 1. Three-Project `.yarnproject` Isolation Architecture

Keep narrative scripts split into strictly disjoint `.yarnproject` containers so optional, draft, and standalone campaign compilations can never collide or leak undeclared variables into shipping builds:

1. **Live runtime project**: Core shipping dialogue scripts + ambient runtime scripts (plus any standalone opening/tutorial script).
2. **Standalone campaign project**: Full-campaign scripts compiled and verified independently outside the engine editor.
3. **Optional branches project**: Disabled-by-default scripts tagged `optional_branch`, declaring explicit presence guards (`<<declare $present_* = false as bool>>`) so unmounted branches emit zero save keys.

**Mechanical Isolation Rules** (`python scripts/yarn_manuscript_gate.py audit-yarn-isolation <project_files...> --scan-dir <dir>` or via `scripts/narrative_l10n_pipeline.py audit-yarn-isolation`):
- Decode `.yarnproject` manifests with `utf-8-sig` (handles UTF-8 BOM safely) and assert **zero overlapping `sourceFiles`** across projects.
- **Zero `/` characters in `tags:` headers**: Official `ysc 3.3.0` rejects `/` in node tags; emit flat tokens (e.g., `optional_branch`) and resolve source paths from script filenames/catalogs.
- **Strict UTF-8 input verification**: Read raw `.yarn` bytes and reject invalid UTF-8 up front (`ysc` silently replaces bad UTF-8 bytes rather than failing).
- **Unity `act-*` `.meta` sibling trap**: Always filter `entry.is_dir()` before parsing numbered `act-*` directories so Unity `act-01.meta` siblings never crash directory scans; reject orphan `act-*.meta` files and reject `.meta` files matched by `sourceFiles`.
- **Non-shipping transcription banners**: Mark any review-only pseudo-Yarn dump with a top-level `"warning": "REVIEW ONLY..."` banner, separating selected vs excluded references and pinning per-file SHA-256 digests.

---

## 2. Zero-Trust `ysc 3.3.0` Staged Compiler Wrapper

Treat the compiler binary and its JSON bytecode output as untrusted boundaries:

1. **TOCTOU-Proof Staged Binary**: Read `YSC_EXECUTABLE` from the environment (never hardcode workstation paths). Read and SHA-256 pin the executable bytes **once** into an OS temp file and invoke *only* that staged copy for `--version` and every compile (defeats binary replacement between hash check and execution).
2. **UTF-8 Emoji Diagnostics & Warnings-as-Errors**: Decode `ysc` stdout/stderr as UTF-8 (`errors="replace"` for diagnostics; `ysc` emits emoji that crash Windows locale readers). Fail on **any** stderr or warning even when exit code is `0`.
3. **Single-File Snapshot Discipline**: Capture source bytes once before compiling temp copies; never allow live multi-file reads without an atomic snapshot contract.
4. **Strict JSON, Exact Decimal & Bytecode Verification** (`python scripts/yarn_manuscript_gate.py verify-ysc-output <primary.json> --second <second.json>`):
   - Parse with `object_pairs_hook` rejecting duplicate JSON keys, `parse_constant` rejecting `NaN`/`Infinity`, and catch CPython oversized-integer `ValueError` and `RecursionError`.
   - Re-parse with exact `Decimal` floats and typed `int` vs `bool` comparison (`True != 1`, `1 != 1.0`, `9007199254740992.0 != 9007199254740993.0`).
   - Require valid non-empty `[A-Za-z0-9_-]+` (or `line:[A-Za-z0-9_-]+`) `lineID` on every `runLine` and `addOption` instruction, present in `strings` when populated.
   - Verify **double-compile byte determinism** (`--second`) and derive explicit `#line:` sets directly from retained response bytes alongside an independent staged source probe.

---

## 3. Markdown-to-Yarn Escape, State & Sidecar Rules

- **Escape arrows inside commands**: Replace literal ` -> ` with ` → ` inside `<<stage>>` and `<<action>>` arguments so Yarn parsers never confuse command text with choice arrows.
- **Strip Markdown blockquotes**: Convert `> ` lines cleanly before Yarn emission.
- **Escape bracketed private choice prompts**: Emit `-> \[Wait.\]` instead of `-> [Wait.]` (otherwise `ysc 3.3` parses `[...]` as markup attributes); unescape in the runtime option renderer.
- **Yarn 3.3 markup syntax**: Emit `[select value={$var} ... /]` rather than legacy `[select $var ...]`.
- **Choice conditions vs voice directions**: Strip indented standalone beat/direction lines (e.g., `[voice_break]`) before parsing choice conditions/tags, while forwarding full text to the speech/prosody pipeline.
- **Shared numeric facts over paired booleans**: Never represent mutually exclusive qualifications with two independent booleans; derive paired branches from a single shared numeric or enum state fact.
- **Explicit refusal & permission scope**: Never group `declined` with positive replies; require an explicit `revisit_consent_known` state to separate an active decline from unknown/unasked history, and compile distinct spoken replies for decline, noncommittal, and accept.
- **Atomic sidecar writes**: Stage generated sidecar files to a unique temp file in the destination directory, replace atomically, preserve original exceptions, and clean up on failure.

---

## 4. Git-Version-Invariant Manuscript Revision Diffing

Raw `git diff` removal counts drift across Git versions (e.g., Linux Git 2.43 vs Windows Git 2.56 pair repeated blank lines differently even with `--minimal`).

- **Exact Reverse-Order LIS (`minimum_removals`)**: Map each line in `after` to its indices in reverse descending order and run Longest Increasing Subsequence via `bisect_left` over `before` lines to obtain the exact LCS length (`minimum_removals = len(before) - matched`), invariant across OSes and Git versions:
  - `python scripts/yarn_manuscript_gate.py diff-manuscript <before.yarn> <after.yarn> --max-removals 0`
  - Also delegated via `python scripts/narrative_l10n_pipeline.py diff-manuscript <before.yarn> <after.yarn> --max-removals 0`
- **LF-Normalized SHA-256 Digests**: Normalize `\r\n` and `\r` to `\n` before hashing manuscripts, catalogs, and index mirrors so Windows and Linux checkouts always agree.
- **Merge-Base Baseline**: Always diff against `git merge-base <target_ref> HEAD` rather than a moving `origin/staging` ref so upstream commits never appear as false baseline deletions.
- **Lossless Slot Verification**: Validate slot edits by preserving speaker, choice type, emotion/tag counts, and relationship effect deltas rather than treating every modified line as a deleted row.

---

## 5. Stable Shot IDs, Camera Cues & Contact-Strip QA

- **Append-Only `shot_id`s**: Never derive `shot_id` from playback order when inserting scenes (re-indexing scrambles motion/voice references across hundreds of lines). Append new IDs after existing originals while maintaining chronological `order_index`.
- **Punctuation-Tolerant Cue Parsing**: Accept both `;` and `.` separators in cutscene camera/lighting/blocking directions and fail loudly with `path:line` on incomplete cues.
- **Negation-Stripped Move Classification**: Strip negated moves (`without panning`), temporal follows (`following a cut`), and prop rails (`along the deck rail`) before regex camera-move classification.
- **Contact-Strip Preflight**: Generate `4x4` contact sheets flagging focal whiplash (`|delta_mm| > 35` across `< 2` spoken lines), reverse-angle jumps after `>= 50 mm` without 180-degree axis preservation, unbridged 180-degree flips lacking a `<= 35 mm` bridge shot, and missing physics `ResetDynamics`.
- **Runtime Camera & Portrait Safety**:
  - Pair `SphereCast` with `Raycast` (sphere casts skip colliders already overlapping the ray origin).
  - Walk loaded Yarn source (including branch lines and `<<jump>>` targets) *before page 1* to reserve the player's portrait side so a silent-until-choice player never displaces an NPC mid-scene.
  - Load Android/mobile dialogue catalogs from a prebuilt JSON index (`StreamingAssets` cannot directory-scan inside APKs), enforcing bounded JSON parsing (`<= 2 MB`, `depth <= 16`, rejecting symlinks/`ReparsePoint`).

---

## 6. Full-Graph SQLite Execution Harness & Cross-Catalog Parity

- **Compiled-Option Execution**: Execute every compiled Yarn option against an in-process SQLite `BEGIN IMMEDIATE` (`PRAGMA synchronous=FULL`) host enforcing `operation_id` + SHA-256 idempotent retry, monotonic state revisions, presence-gated one-shot deltas (`rel_once`), and fail-closed empty-host checks.
- **Multi-Season & Negative-Control Simulation**: Run multi-season calendar/pacing simulations paired with single-fault negative-control mutations proving every relationship, scheduling, and privacy gate fails closed when intentionally broken.
- **Cross-Catalog Consistency**: Mechanically verify pronoun, vocal tessitura, and modal-F0 alignment across visual manifests, character sheets, Yarn scripts, relationship catalogs, and voice profiles, and keep replay flows strictly isolated from player creator saves (verified via save-file byte diffs).
