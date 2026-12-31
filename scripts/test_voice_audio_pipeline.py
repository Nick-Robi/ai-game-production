import json
import math
from pathlib import Path
import random
import tempfile
import unittest

from scripts import voice_audio_pipeline as vap


def _sine_wave(freq_hz: float, dur_s: float, *, sr: int = 48000, amp: float = 0.1) -> list[float]:
    n = int(sr * dur_s)
    return [amp * math.sin(2.0 * math.pi * freq_hz * i / sr) for i in range(n)]


def _voice_wave(f0_hz: float, dur_s: float, *, sr: int = 48000, amp: float = 0.12, air_amp: float = 0.025, dc: float = 0.0) -> list[float]:
    n = int(sr * dur_s)
    return [
        dc + amp * math.sin(2.0 * math.pi * f0_hz * i / sr)
        + (0.35 * amp) * math.sin(2.0 * math.pi * (2.0 * f0_hz) * i / sr)
        + air_amp * math.sin(2.0 * math.pi * 5200.0 * i / sr)
        for i in range(n)
    ]


class VoiceAudioPipelineTests(unittest.TestCase):
    def test_commercial_audio_model_gate(self) -> None:
        for ok in ("ElevenLabs-v4", "IndexTTS2", "Qwen3-TTS", "CosyVoice-3", "Chatterbox", "Dia", "Kokoro-82M", "ACE-Step-1.5", "Audio2Face-3D"):
            self.assertTrue(vap.check_audio_model(ok).allowed, f"Expected {ok} allowed")
        for bad in ("F5-TTS", "Fish Speech", "MMAudio", "Suno", "Udio", "Hume Octave", "OpenAI tts-1"):
            self.assertFalse(vap.check_audio_model(bad).allowed, f"Expected {bad} blocked")
        self.assertFalse(vap.check_audio_model("IndexTTS2", weight_file="voice.pkl").allowed)

    def test_wav_normalize_loudness_phase_and_room_tone_handles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_wav = root / "raw_vo.wav"
            master_wav = root / "master_vo.wav"
            vap.write_pcm_wav(raw_wav, [_sine_wave(440.0, 0.8, amp=0.5)], sample_rate=48000, bit_depth=24)

            raw_rep = vap.analyze_wav(raw_wav, target_lkfs=-24.0, check_vo_handles=True, require_24bit=True, require_mono=True)
            self.assertFalse(raw_rep["valid"])

            norm_rep = vap.normalize_wav(raw_wav, master_wav, target_lkfs=-24.0, max_dbtp=-2.0, add_room_tone_ms=150)
            self.assertTrue(norm_rep["valid"], norm_rep["errors"])
            self.assertAlmostEqual(norm_rep["metrics"]["loudness_lkfs"], -24.0, delta=0.5)
            self.assertLessEqual(norm_rep["metrics"]["true_peak_dbtp"], -1.95)
            self.assertLess(norm_rep["metrics"]["head_handle_dbfs"], -60.0)

            inv_wav = root / "inverted_stereo.wav"
            left = _sine_wave(300.0, 0.5, amp=0.08)
            right = [-s for s in left]
            vap.write_pcm_wav(inv_wav, [left, right], sample_rate=48000, bit_depth=16)
            inv_rep = vap.analyze_wav(inv_wav, target_lkfs=-24.0, lkfs_tolerance=10.0)
            self.assertFalse(inv_rep["valid"])
            self.assertLess(inv_rep["metrics"]["stereo_phase_correlation"], 0.0)
            self.assertIn("phase cancellation", "\n".join(inv_rep["errors"]))

    def test_voice_manifest_autonomy_modes_dub_sync_and_efforts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio_dir = root / "wavs"
            audio_dir.mkdir()
            for name in ("hero_01_en.wav", "hero_01_de.wav", "e1.wav", "e2.wav", "e3.wav", "e4.wav"):
                (audio_dir / name).write_bytes(b"RIFF")

            manifest = {
                "lines": [
                    {"character_id": "char_01", "line_id": "dlg.001", "script_rev": "r1", "locale": "en-US", "sync_mode": "strict_sync", "rights_id": "lic_el_001", "status": "approved_synthetic", "generator_model": "ElevenLabs-v4", "c2pa_signed": True, "unauthorized_likeness": False, "duration_ms": 2000, "loudness_lkfs": -24.0, "viseme_offset_ms": -30.0, "filename": "hero_01_en.wav"},
                    {"character_id": "char_01", "line_id": "dlg.001", "script_rev": "r1", "locale": "de-DE", "sync_mode": "strict_sync", "rights_id": "lic_el_001", "status": "approved_synthetic", "generator_model": "ElevenLabs-v4", "c2pa_signed": True, "duration_ms": 2150, "loudness_lkfs": -23.8, "viseme_offset_ms": 10.0, "filename": "hero_01_de.wav"},
                ] + [
                    {"character_id": "char_01", "line_id": f"eff.light.{i}", "script_rev": "r1", "locale": "en-US", "sync_mode": "wild_sync", "rights_id": "lic_it2_001", "status": "approved_synthetic", "generator_model": "IndexTTS2", "c2pa_signed": True, "duration_ms": 400, "loudness_lkfs": -24.2, "effort_cell": "melee_light", "filename": f"e{i}.wav"}
                    for i in range(1, 5)
                ]
            }
            mpath = root / "voice_manifest.json"
            mpath.write_text(json.dumps(manifest), encoding="utf-8")

            self.assertEqual(vap.validate_voice_manifest(mpath, studio_mode="ai_first_autonomous", audio_root=audio_dir), [])
            human_errs = vap.validate_voice_manifest(mpath, studio_mode="human_only", audio_root=audio_dir)
            self.assertTrue(any("human_only" in e for e in human_errs))

            manifest["lines"][1]["duration_ms"] = 2500
            manifest["lines"][0]["viseme_offset_ms"] = 80.0
            manifest["lines"][2]["status"] = "scratch"
            mpath.write_text(json.dumps(manifest), encoding="utf-8")
            errs = vap.validate_voice_manifest(mpath, studio_mode="ai_first_autonomous", audio_root=audio_dir)
            joined = "\n".join(errs)
            self.assertIn("strict_sync dub duration", joined)
            self.assertIn("ITU-R BT.1359-1", joined)
            self.assertIn("hard-blocked at release", joined)

    def test_godot_tres_and_wwise_waapi_generation(self) -> None:
        tres = vap.generate_godot_randomizer_tres(
            "footstep_stone",
            ["res://assets/audio/fs_01.wav", "res://assets/audio/fs_02.wav"],
        )
        self.assertIn('type="AudioStreamRandomizer"', tres)
        self.assertIn("playback_mode = 1", tres)
        self.assertIn("streams_count = 2", tres)

        waapi = vap.generate_wwise_waapi_payload([
            {"cue_id": "impact_heavy", "priority": 80, "bus": "SFX_Combat", "loop": False, "files": ["a.wav", "b.wav"]},
            {"cue_id": "wind_loop", "priority": 20, "bus": "Ambience", "loop": True, "files": ["w.wav"]},
        ])
        objs = waapi["args"]["objects"]
        self.assertEqual(objs[0]["@BelowThresholdBehavior"], 0)
        self.assertEqual(objs[1]["@BelowThresholdBehavior"], 2)

    def test_bs1770_k_weighting_and_malformed_manifest_no_crash(self) -> None:
        sub30 = _sine_wave(30.0, 1.0, sr=48000, amp=0.1)
        mid1k = _sine_wave(1000.0, 1.0, sr=48000, amp=0.1)
        hi4k = _sine_wave(4000.0, 1.0, sr=48000, amp=0.1)
        l_30 = vap._gated_lkfs_estimate([sub30], 48000)
        l_1k = vap._gated_lkfs_estimate([mid1k], 48000)
        l_4k = vap._gated_lkfs_estimate([hi4k], 48000)
        self.assertLess(l_30, l_1k - 4.0)
        self.assertGreater(l_4k, l_1k + 2.5)
        self.assertFalse(vap.check_audio_model("F5_TTS").allowed)
        self.assertFalse(vap.check_audio_model("Hume_Octave").allowed)

        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "bad_manifest.json"
            mpath.write_text(json.dumps({
                "lines": [{
                    "character_id": "c1",
                    "line_id": "dlg.bad",
                    "script_rev": "r1",
                    "locale": "en-US",
                    "sync_mode": "strict_sync",
                    "rights_id": "lic1",
                    "status": "approved_human",
                    "duration_ms": "",
                    "viseme_offset_ms": "not_a_number",
                    "loudness_lkfs": "bad",
                }]
            }), encoding="utf-8")
            errs = vap.validate_voice_manifest(mpath)
            joined = "\n".join(errs)
            self.assertIn("duration_ms", joined)
            self.assertIn("viseme_offset_ms", joined)
            self.assertIn("loudness_lkfs", joined)

    def test_audit_viseme_sidecar_json_a2f_jsonl_and_rhubarb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_sidecar = root / "dlg_001.viseme.json"
            good_sidecar.write_text(json.dumps({
                "line_id": "dlg.001",
                "offset_ms": -40.0,
                "source_duration_ms": 2000.0,
                "dub_duration_ms": 2120.0,
                "frames": [
                    {"t_ms": 0.0, "weights": {"jawOpen": 0.0, "mouthFunnel": 0.1}},
                    {"t_ms": 16.67, "weights": {"jawOpen": 0.45, "mouthFunnel": 0.2}},
                    {"t_ms": 33.33, "weights": {"jawOpen": 0.2, "mouthFunnel": 0.0}},
                ],
            }), encoding="utf-8")
            rep = vap.audit_viseme_sidecar(good_sidecar)
            self.assertTrue(rep["valid"], rep["errors"])

            bad_sidecar = root / "dlg_bad.viseme.json"
            bad_sidecar.write_text(json.dumps({
                "line_id": "dlg.bad",
                "offset_ms": 90.0,
                "source_duration_ms": 2000.0,
                "dub_duration_ms": 2400.0,
                "frames": [
                    {"t_ms": 0.0, "weights": {"jawOpen": 0.2}},
                    {"t_ms": 33.0, "weights": {"jawOpen": 1.35}},
                    {"t_ms": 20.0, "weights": {"jawOpen": -0.1}},
                ],
            }), encoding="utf-8")
            bad_rep = vap.audit_viseme_sidecar(bad_sidecar)
            self.assertFalse(bad_rep["valid"])
            joined = "\n".join(bad_rep["errors"])
            self.assertIn("ITU-R BT.1359-1", joined)
            self.assertIn("±10%", joined)
            self.assertIn("non-monotonic", joined)
            self.assertIn("outside [0.0, 1.0]", joined)

            a2f_ok = root / "a2f.jsonl"
            a2f_ok.write_text(
                "\n".join([
                    json.dumps({"time_ms": 0.0, "blendshapes": {"jawOpen": 0.0, "eyeBlinkLeft": 0.0}}),
                    json.dumps({"time_ms": 33.3, "blendshapes": {"jawOpen": 0.6, "eyeBlinkLeft": 0.1}}),
                ]) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(vap.audit_viseme_sidecar(a2f_ok)["valid"])

            a2f_bad = root / "a2f_bad.jsonl"
            a2f_bad.write_text(
                '{"time_ms": 0.0, "blendshapes": {"jawOpen": "NaN"}}\n',
                encoding="utf-8",
            )
            self.assertFalse(vap.audit_viseme_sidecar(a2f_bad)["valid"])

            rhub_ok = root / "rhubarb.json"
            rhub_ok.write_text(json.dumps({
                "metadata": {"soundFile": "line.wav", "duration": 0.6},
                "mouthCues": [
                    {"start": 0.0, "end": 0.2, "value": "X"},
                    {"start": 0.2, "end": 0.45, "value": "D"},
                    {"start": 0.45, "end": 0.6, "value": "A"},
                ],
            }), encoding="utf-8")
            self.assertTrue(vap.audit_viseme_sidecar(rhub_ok)["valid"])

            rhub_bad = root / "rhubarb_bad.json"
            rhub_bad.write_text(json.dumps({
                "mouthCues": [
                    {"start": 0.0, "end": 0.3, "value": "Z"},
                    {"start": 0.2, "end": 0.5, "value": "A"},
                ],
            }), encoding="utf-8")
            rb_rep = vap.audit_viseme_sidecar(rhub_bad)
            self.assertFalse(rb_rep["valid"])
            self.assertIn("invalid Rhubarb shape", "\n".join(rb_rep["errors"]))
            self.assertIn("overlapping", "\n".join(rb_rep["errors"]))

            no_ts = root / "no_ts.json"
            no_ts.write_text(json.dumps({
                "line_id": "dlg.nots",
                "frames": [
                    {"t_ms": None, "weights": {"jawOpen": 0.2}},
                    {"weights": {"jawOpen": 0.4}},
                ],
            }), encoding="utf-8")
            nots_rep = vap.audit_viseme_sidecar(no_ts)
            self.assertFalse(nots_rep["valid"])
            self.assertEqual(len(nots_rep["errors"]), 2)

    def test_audit_music_loop_bpm_quantization_and_seam_click(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_wav = root / "loop_clean.wav"
            vap.write_pcm_wav(clean_wav, [_sine_wave(220.0, 4.0, sr=48000, amp=0.2)], sample_rate=48000, bit_depth=16)
            ok = vap.audit_music_loop(clean_wav, bpm=120.0, beats_per_bar=4, tolerance_ms=25.0)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertEqual(ok["metrics"]["nearest_bars"], 2)
            self.assertAlmostEqual(ok["metrics"]["drift_ms"], 0.0, delta=0.1)

            drift_wav = root / "loop_drift.wav"
            vap.write_pcm_wav(drift_wav, [_sine_wave(220.0, 4.317, sr=48000, amp=0.2)], sample_rate=48000, bit_depth=16)
            dr = vap.audit_music_loop(drift_wav, bpm=120.0, beats_per_bar=4, tolerance_ms=25.0)
            self.assertFalse(dr["valid"])
            self.assertIn("drifts +317", "\n".join(dr["errors"]))

            click_samples = _sine_wave(220.0, 4.0, sr=48000, amp=0.2)
            click_samples[-1] = 0.45
            click_samples[-2] = 0.45
            click_wav = root / "loop_click.wav"
            vap.write_pcm_wav(click_wav, [click_samples], sample_rate=48000, bit_depth=16)
            cl = vap.audit_music_loop(click_wav, bpm=120.0, beats_per_bar=4, tolerance_ms=25.0)
            self.assertFalse(cl["valid"])
            self.assertIn("Loop-seam click", "\n".join(cl["errors"]))

            hi_wav = root / "loop_3500hz.wav"
            vap.write_pcm_wav(hi_wav, [_sine_wave(3500.0, 2.0, sr=48000, amp=0.6)], sample_rate=48000, bit_depth=16)
            hi_res = vap.audit_music_loop(hi_wav, bpm=120.0, beats_per_bar=4, tolerance_ms=25.0)
            self.assertTrue(hi_res["valid"], hi_res["errors"])

    def test_manifest_hardening_whisperx_inline_source_and_nested_ai_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mpath = root / "hardened.json"
            base_row = {
                "character_id": "char_01",
                "line_id": "dlg.100",
                "script_rev": "r2",
                "locale": "fr-FR",
                "sync_mode": "strict_sync",
                "rights_id": "lic_01",
                "status": "approved_synthetic",
                "duration_ms": 2080,
                "source_duration_ms": 2000,
                "wer": 0.02,
                "speaker_sim": 0.88,
                "ai_provenance": {
                    "generator_model": "ElevenLabs-v4",
                    "c2pa_signed": True,
                },
            }
            mpath.write_text(json.dumps({"lines": [base_row]}), encoding="utf-8")
            self.assertEqual(vap.validate_voice_manifest(mpath), [])

            bad_row = dict(base_row)
            bad_row["duration_ms"] = 2400
            bad_row["wer"] = 0.12
            bad_row["speaker_sim"] = 0.65
            bad_row["ai_provenance"] = {"generator_model": "F5-TTS", "c2pa_signed": True}
            mpath.write_text(json.dumps({"lines": [bad_row]}), encoding="utf-8")
            errs = "\n".join(vap.validate_voice_manifest(mpath))
            self.assertIn("WER", errs)
            self.assertIn("speaker_sim", errs)
            self.assertIn("strict_sync dub duration", errs)
            self.assertIn("CC-BY-NC-4.0", errs)

    def test_yin_f0_warmth_air_dc_seam_and_git_lfs_pointer_qc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            male_wav = root / "male.wav"
            vap.write_pcm_wav(male_wav, [_voice_wave(130.0, 0.5)], sample_rate=48000, bit_depth=16)
            m_ok = vap.analyze_wav(male_wav, target_lkfs=-20.0, lkfs_tolerance=12.0, check_f0_band="male")
            self.assertTrue(m_ok["valid"], m_ok["errors"])
            self.assertAlmostEqual(m_ok["metrics"]["yin_median_f0_hz"], 130.0, delta=6.0)
            self.assertFalse(vap.analyze_wav(male_wav, target_lkfs=-20.0, lkfs_tolerance=12.0, check_f0_band="female")["valid"])

            rng = random.Random(7)
            whisper = [0.05 * rng.uniform(-1.0, 1.0) + 0.03 * math.sin(2.0 * math.pi * 180.0 * i / 48000) for i in range(24000)]
            wh_wav = root / "whisper.wav"
            vap.write_pcm_wav(wh_wav, [whisper], sample_rate=48000, bit_depth=16)
            wh_rep = vap.analyze_wav(wh_wav, target_lkfs=-20.0, lkfs_tolerance=18.0, check_f0_band="female")
            self.assertTrue(wh_rep["metrics"]["sotto_voce_bypass"])

            dc_wav = root / "dc_click.wav"
            bad_sig = _voice_wave(220.0, 0.4, air_amp=0.0, dc=0.03)
            bad_sig[-1] = 0.6
            vap.write_pcm_wav(dc_wav, [bad_sig], sample_rate=48000, bit_depth=16)
            dc_rep = vap.analyze_wav(dc_wav, target_lkfs=-20.0, lkfs_tolerance=15.0, check_f0_band="contralto", check_loop_seam=True)
            self.assertFalse(dc_rep["valid"])
            joined = "\n".join(dc_rep["errors"])
            self.assertIn("DC offset", joined)
            self.assertIn("Spectral air", joined)
            self.assertIn("Loop-seam click", joined)

            lfs_ok = root / "lfs_ok.wav"
            lfs_ok.write_text(f"version https://git-lfs.github.com/spec/v1\noid sha256:{'a' * 64}\nsize 96044\n", encoding="utf-8")
            l_res = vap.analyze_wav(lfs_ok, require_mono=True, expected_frames=48000)
            self.assertTrue(l_res["valid"], l_res["errors"])
            self.assertTrue(l_res["metrics"]["git_lfs_pointer"])

            lfs_bad = root / "lfs_bad.wav"
            lfs_bad.write_text(f"version https://git-lfs.github.com/spec/v1\noid sha256:{'b' * 64}\nsize 96045\n", encoding="utf-8")
            self.assertFalse(vap.analyze_wav(lfs_bad, require_mono=True)["valid"])

    def test_cast_separation_picture_cut_cues_and_booth_clock_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profiles = {"profiles": [
                {"character_id": "c1", "f0_min": 90, "f0_modal_mean": 115, "f0_expressive_max": 165, "breathiness_h1_h2_db": 1.2, "consonant_onset_ms": 18, "wpm": 135},
                {"character_id": "c2", "f0_min": 185, "f0_modal_mean": 230, "f0_expressive_max": 310, "breathiness_h1_h2_db": 4.5, "consonant_onset_ms": 11, "wpm": 168},
                {"character_id": "c2_alias", "alias_of": "c2", "f0_min": 186, "f0_modal_mean": 231, "f0_expressive_max": 311, "breathiness_h1_h2_db": 4.5, "consonant_onset_ms": 11, "wpm": 168},
            ]}
            prof_p = root / "cast.json"
            prof_p.write_text(json.dumps(profiles), encoding="utf-8")
            self.assertEqual(vap.main(["audit-cast-separation", str(prof_p)]), 0)
            profiles["profiles"][2].pop("alias_of")
            prof_p.write_text(json.dumps(profiles), encoding="utf-8")
            self.assertEqual(vap.main(["audit-cast-separation", str(prof_p)]), 1)

            c1 = vap.evaluate_picture_cut_cue("Hold the lantern near the bridge gate", budget_ms=1000.0, estimate_ms=2600.0)
            self.assertEqual(c1["cue"]["mode"], "carry_across_cut")
            self.assertNotIn(c1["cue"]["anchor_word"].lower(), {"the", "a", "an", "to", "in"})
            self.assertEqual(vap.evaluate_picture_cut_cue("Ready.", budget_ms=2000.0, estimate_ms=800.0)["cue"]["mode"], "hold_reaction_tail")
            self.assertEqual(vap.evaluate_picture_cut_cue("Watch the ridge.", budget_ms=1500.0, estimate_ms=1520.0)["cue"]["mode"], "land_on_cut")

            sched_ok = {"stress_notice_required": True, "blocks": [
                {"block": "A", "duration_s": 1200}, {"block": "B", "duration_s": 1800, "hydration_break_s": 600},
                {"block": "D", "duration_s": 2400, "cues": ["crying"], "hydration_break_s": 600}, {"block": "E", "duration_s": 1200},
            ]}
            sched_p = root / "sched.json"
            sched_p.write_text(json.dumps(sched_ok), encoding="utf-8")
            self.assertEqual(vap.main(["clock-check", str(sched_p)]), 0)

            sched_bad = {"stress_notice_required": False, "blocks": [
                {"block": "D", "duration_s": 3600, "cues": ["shout"]}, {"block": "B", "duration_s": 4200, "cues": ["crying"]},
            ]}
            bad_res = vap.audit_booth_clock(sched_bad)
            self.assertFalse(bad_res["valid"])
            b_join = "\n".join(bad_res["errors"])
            self.assertIn("out of vocal-safety order", b_join)
            self.assertIn("isolated to Block D", b_join)
            self.assertIn("exceeds 3000s", b_join)
            self.assertIn("exceeds 120 min cap", b_join)
            self.assertIn("stress_notice_required=true", b_join)


if __name__ == "__main__":
    unittest.main()
