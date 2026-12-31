# Zero-Server Dual-Engine Voice Casting v4, 8-Domain Review Hub, Mastering DSP & Runtime Audio

> Progressive-disclosure production reference for `voice_director`, `audio_director`, `ui_designer`, and `game_programmer`. Pairs with `scripts/voice_audio_pipeline.py` (including `scripts/pipeline_voice_qc.py` pure-stdlib acoustic QC).

---

## 1. Zero-Server `file:///` Static Dashboard & 8-Domain Review Hub Architecture

Eliminate localhost port conflicts, CORS errors, and leaked background servers for voice auditions and multi-discipline owner review hubs by shipping deterministic offline `file:///` HTML bundles:

- **Deterministic 5-File Bundle**: `index.html + styles.css + views.js + app.js + dashboard_data.js` (`sort_keys=True, ensure_ascii=False`, LF-normalized copies, `SOURCE_DATE_EPOCH` or commit timestamp fallback so two clean builds are byte-identical).
- **XSS-Free DOM & Inline JSON Safety**: Build all dynamic UI exclusively via `el()` / `document.createTextNode()` (zero `innerHTML` with untrusted strings); escape `<` as `\u003c` in inline `<script>` JSON payloads; rename copied runtime modules to `<stem>.generated.js` and prune stale files automatically.
- **Resilient Media & Single-Audio Coordinator**: Render crisp circular SVG monograms when portraits are absent; register every `<audio>` element with a shared coordinator (`stopAudio()` on tab switch or new playback) so simultaneous clips never collide.
- **8-Domain Review Hub Stratification (`<= 430 KB`)**: Pack 20k+ spoken lines under a strict `430 KB` bundle cap using enum-indexed columnar tuples (`[file, node, line, speaker_idx, emotion, contour, pace, dynamic, articulation, src, bucket, preview]`), guaranteeing `>= 3` lines per speaker and `>= 18` per narrative bucket before tail trimming. Maintain a cross-tab `<tab>:<item_id>` (`approve | iterate | hold`) decision ledger with Blob JSON export.
- **Mobile Asset-Bundle & RAM Estimator**: Parse engine `.wav.meta` import settings (`loadType`, `compressionFormat`, `quality`) into the Audio tab to estimate compressed iOS/Android package size and decompressed `DecompressOnLoad` RAM alongside before/after SFX mastering fidelity summaries.

---

## 2. Dual-Engine 10-Way Voice Casting v4 & Sharded Backfill Orchestration

- **10-Way Dual-Engine Comparison**: Pair commercial cloud API slots `1–5` (`P–T`) side-by-side against local open-weights `Qwen3-TTS-12Hz-1.7B-VoiceDesign` (`Apache-2.0`) slots `6–10` (`U–Y`, deterministic integer seeds). Track `ear_checked: false` explicitly so automated DSP passes never masquerade as human ear sign-off.
- **Owner Decision Surface**: Provide 4 view modes (`split`, `ranked`, `engine_a`, `local`), triage votes (`finalist | like | cut`), `#1–#10` ranking with `Compare Ranked / Top` playback queue (`350 ms` gap), `engine_verdict` (`prefer_engine_a | prefer_local | hybrid | redo`), polarity-tagged feedback chips, legacy `localStorage` migration, and both live + pre-baked cross-character `voice_id` collision audit badges.
- **Dry-Run-Default Applier**: Cross-validate `(voice_id, label, slot, round, engine)` on import, reject excluded aliases and cross-character duplicate `voice_id`s unless explicitly overridden, and default to `--dry-run`.
- **Sharded Generation & Micro-Backfill Rules**:
  - Partition large casts into file-disjoint shards (`10–11` characters per shard) and **lock one strict JSON Schema for shard QC before fan-out** (prevents `omissions` vs `missing` field drift).
  - Commit partial verified shards honestly with `verdict: "FAIL"` listing every blocked/omitted slot; keep rejected takes in diagnostics only.
  - **Never blindly retry an unconfirmed cloud `create_voice` save**: query the voice library first to avoid orphaned duplicates; recover missing slots on isolated `backfill/` branches.
  - For Colab `G4` local-TTS bursts, pin HuggingFace revision with `.safetensors`-only allowlist and stream 24-bit FLAC over sequential `FRAME|tag|offset|b64|` + `END|tag|sha256|` chunks verified against `fLaC` magic and SHA-256.

---

## 3. Adult-Safe `acoustic_youth_policy`, 6D Separation & Booth Controls

- **5-Tier Adult-Safe `acoustic_youth_policy`**: Fix AI TTS "too old / too slow" drift using physical acoustic correlates (`compact vocal tract`, `forward mask resonance`, `clean modal closure`, `4–11 kHz >= 3–4%` presence floor) with **zero moderation-banned age words**.
- **Strict Identity vs Delivery Prompt Split**: Keep voice identity (pitch band, resonance, accent, anatomy) strictly in `create_voice` descriptions and forbid bio/age/gender/accent leaks in delivery captions; enforce bidirectional gender prompt-poisoning checks.
- **Content-Keyed Booth Overrides & Provenance**:
  - Key booth reading overrides by `(node, speaker, exact_reading)` — never volatile physical script row numbers — and match stress phrases at word boundaries.
  - Bind recalled-choice pickup cues to saved `(menu, reply_number)` provenance rather than preceding sibling blocks; apply 4-axis prosody (`13 contours x 8 paces x 8 dynamics x 14 articulations`) and context-regex homograph + IPA lexicons.
- **6D Acoustic Separation Gate** (`python scripts/voice_audio_pipeline.py audit-cast-separation <profiles.json> --min-distance 0.78`): Z-score normalize `(f0_min, f0_modal_mean, f0_expressive_max, breathiness_h1_h2_db, consonant_onset_ms, wpm)` and reject any non-alias pair with Euclidean distance `< 0.78`.
- **Word-Anchored Picture-Cut Cues** (`python scripts/voice_audio_pipeline.py eval-picture-cut <cues.json> --wpm 150`): Eliminate false `strict_sync` holds when lines exceed camera rig durations by classifying `carry_across_cut` (`estimate_ms > 1.1 * budget_ms`, advancing the cut anchor past weak function words), `hold_reaction_tail` (`< 0.9 * budget_ms`), or `land_on_cut`.
- **Vocal-Safety Booth Clock** (`python scripts/voice_audio_pipeline.py clock-check <schedule.json>`): Enforce strict Block `A -> B -> C -> D -> E` ordering, isolate high-strain cues (`crying`, `shout`, `scream`, `death`) strictly to Block `D`, cap Block `D` sessions at **`120 min`** (`240 min` standard) with `stress_notice_required=true`, and enforce a mandatory **`>= 600 s` hydration break** after at most **`3000 s` (`50 min`)** continuous vocal work.

---

## 4. Mastering DSP, Automated WAV QC & Runtime Audio Invariants

| Stream | Format | Loudness Target | True Peak | Key DSP / QA Gates |
|---|---|---|---|---|
| **Auditions** | 48 kHz mono PCM16 | `-20.0 LUFS` (`-23.0` whisper) `±0.5 LU` | `<= -1.5 dBTP` | `75 Hz` HPF, gentle `2.2:1` comp, `18 ms` half-sine fades, closed-loop `ebur128` trim |
| **Dry VO Masters** | 48 kHz mono PCM24 | `-24.0 LKFS` (`ASWG-R001A`) `±1.5 LKFS` | `<= -2.0 dBTP` | `150 ms` `-68 dBFS` AR(1) room-tone handles (`<= -60 dBFS`, zero digital silence), `15 ms` cosine fades |
| **Stereo SFX / Ambience** | 48 kHz stereo PCM24 | `-16.0 LUFS` `±0.45 LU` | `<= -2.0 dBTP` | Periodic DFT RBJ biquad EQ (zero IIR loop click), `0.635` M/S width cap, mono `r >= 0.35`, `12 ms` seam crossfade |

- **Automated WAV Acoustic & Git LFS QC** (`python scripts/voice_audio_pipeline.py analyze-wav <clip.wav> --check-f0-band <male|contralto|female> --check-loop-seam`):
  - **CMNDF/YIN Median F0**: `80–185 Hz` (`male`), `155–240 Hz` (`contralto`), `175–335 Hz` (`female`), with `voiced_ratio < 0.08` sotto-voce whisper bypass.
  - **Spectral & Seam Hygiene**: Warmth `< 300 Hz >= 3.0%`, air `> 4 kHz >= 0.4%`, DC offset `<= 0.005`, optional word-count duration window (`--word-count`), and 2nd-derivative loop-seam click detection (`max(0.03, 2.5 * p85(interior_d2))`).
  - **Git LFS v1 Pointer-Aware CI**: Detect `version https://git-lfs.github.com/spec/v1` pointers, validate `oid sha256:<64-hex>` and `44 + frames * ch * sw` PCM byte alignment (`--expected-frames`), skipping sample-level DSP only when unhydrated.
- **Runtime Mixing, Music, Reveals & Accessibility**:
  - **5-Bus Anti-Double-Attenuation**: Exclude `Master` from child bus linear gain when a native `AudioMixerGroup` is bound (native mixer already routes child -> `Master`); apply dialogue ducking (`Music -6.0 dB`, `Ambience -4.5 dB`) cleanly in unbound fallback.
  - **4D Dynamic Music & Spatial Hysteresis**: Require a **`4 m` spatial switch margin** along zone borders, bind async track loads to `(owner, requestToken)` checked across *both* asset load and `LoadAudioData()` steps, and invalidate cached tracks when returning from interior/cutaway scenes.
  - **Anti-Spoiler Reveal Audio & Click-Free Skip**: Emit identical buildup cues across rarity tiers up to `Hero.Bloom - 0.18 s`, ramp skipped voices to zero via a **`120 ms` thread-safe `OnAudioFilterRead` envelope**, and clamp reveal step `dt <= 1/30 s` so long frame hitches never skip paid reveals.
  - **Misophonia Relief & Coupled Acoustic Volumes**: Under misophonia relief, hard-cap contact-audio LPF at **`2100 Hz`**, engage a **`-14 dB`** harsh-band notch, cap pitch `<= 1.04`, and scale gain `0.86x`. Stream lighting/reverb volume catalogs via bounded `JsonTextReader` (`<= 4 MB`, `depth <= 16`), locking neutral key light (`#FFF5EA`) during precision-color tasks while keeping a **single audio owner per mechanic**.
