from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.ai_asset_benchmark import (
    CHARACTER_ART_STAGE_ORDER,
    HARDWARE_PROFILES,
    compare_runs,
    compute_receipt_digest,
    evaluate_run,
    main,
    verify_receipt,
)
from scripts.ai_asset_metrics import (
    MAX_FOOT_SLIDE_CM,
    MAX_LBS_INFLUENCES,
    METRIC_FAMILIES,
    REFERENCE_CATEGORIES,
    evaluate_all_metrics,
    evaluate_atlasfield_topology,
    evaluate_chamfer_normal,
    evaluate_cost_per_accepted_asset,
    evaluate_engine_import,
    evaluate_manybody_motion,
    evaluate_quadloom_retopo,
    evaluate_relighting_delta,
    evaluate_rig_lbs_weights,
    evaluate_silhouette_iou,
    evaluate_uv_packing,
)
from scripts.character_art import GATES as CHARACTER_ART_GATES, LANDMARKS, VIEWS, fingerprint, identity
from scripts.transitive_license_audit import TRANSITIVE_STAGES

SUITE_PATH = ROOT / "studio" / "benchmarks" / "ai_3d_reference_suite.json"


def _make_metrics(
    *, primary_gpu: float = 120.0, retry_gpu: float = 240.0, manual_s: float = 60.0,
    attempts: int = 3, accepted: int = 1, gpu_rate: float = 9.0, op_rate: float = 60.0, iou: float = 0.92,
) -> dict[str, Any]:
    return {
        "silhouette_iou": {"iou": iou},
        "chamfer_normal": {"chamfer_distance": 0.01, "normal_cosine": 0.93},
        "atlasfield_topology": {"false_bridge_count": 0, "detached_shell_count": 0, "uv_seam_continuity_ratio": 0.98},
        "quadloom_retopo": {
            "roles_separated": True,
            "roles": {
                "planner": {"agent_id": "plan-01", "score": 0.88},
                "constructor": {"agent_id": "build-01", "score": 0.86},
                "critic": {"agent_id": "critic-01", "score": 0.91},
            },
            "edge_flow_score": 0.90, "irregular_valence_ratio": 0.06, "flexion_loop_coverage": 0.96,
        },
        "uv_packing": {
            "uv_overlap_ratio": 0.001, "geodesic_distortion": 0.08, "texel_density_cv": 0.10,
            "texel_density_min": 512.0, "texel_density_max": 768.0,
        },
        "relighting_delta": {"albedo_max_delta": 0.04, "normal_max_delta": 0.05, "rig_count": 3},
        "rig_lbs_weights": {"joint_count": 68, "max_influences_per_vertex": 4, "unnormalized_vertex_ratio": 0.0},
        "manybody_motion": {"foot_slide_cm": 0.6, "interpenetration_ratio": 0.002, "root_drift_cm": 1.2, "contact_locking_ratio": 0.98},
        "engine_import": {"engine": "godot", "import_errors": 0, "import_warnings": 1, "draw_calls": 18, "material_count": 4},
        "cost_per_accepted_asset": {
            "attempts": attempts, "accepted_count": accepted,
            "primary_gpu_seconds": primary_gpu, "retry_gpu_seconds": retry_gpu,
            "manual_correction_seconds": manual_s,
            "gpu_rate_usd_per_hr": gpu_rate, "operator_rate_usd_per_hr": op_rate,
        },
    }


def _make_receipt(character: str = "surveyor_01", stage_names: tuple[str, ...] = CHARACTER_ART_STAGE_ORDER) -> dict[str, Any]:
    prev = fingerprint(identity(character))
    rows: list[dict[str, Any]] = []
    for idx, name in enumerate(stage_names):
        owner, reviewer_role, files, criteria = CHARACTER_ART_GATES[name]
        file_keys = files.split()
        submission: dict[str, Any] = {
            "stage": name, "owner_role": owner, "author": f"{owner}_alice",
            "recipe": f"deterministic {name} synthesis pass version one",
            "files": {key: f"{name}/{key}.png" for key in file_keys},
        }
        if name == "design":
            submission["selected"] = "a"
        if name == "turnaround":
            submission["mode"] = "orthos"
            submission["heights"] = {view: dict(zip(LANDMARKS, (0.90, 0.78, 0.52, 0.27))) for view in VIEWS}
        hashes = {key: fingerprint([character, name, key]) for key in file_keys}
        stage_digest = fingerprint([prev, submission, hashes])
        review = {
            "role": reviewer_role, "reviewer": f"{reviewer_role}_bob", "decision": "PASS", "digest": stage_digest,
            "observations": {crit: f"verified {crit} across {file_keys[0]} cleanly" for crit in criteria.split()},
        }
        rows.append({**submission, "index": idx, "previous_digest": prev, "hashes": hashes, "digest": stage_digest, "review": review})
        prev = fingerprint([stage_digest, review])
    body = {"status": "PASS", "through": stage_names[-1], "character": character, "stages": rows, "receipt": prev}
    return {**body, "receipt_digest": compute_receipt_digest(body)}


def _make_run(
    *, run_id: str = "run-01", category: str = "humanoid_character", hw: str = "local_rtx5080_16gb",
    model: str = "pixal3d.cpp", runtime: str = "pixal3d.cpp INT8 ConvRot", quantization: str = "int8",
    metrics: dict[str, Any] | None = None, receipt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "run_id": run_id, "category": category, "hardware_profile": hw, "model": model,
        "runtime": runtime, "quantization": quantization,
        "metrics": metrics if metrics is not None else _make_metrics(),
        "receipt": receipt if receipt is not None else _make_receipt(),
    }


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        code = main(argv)
    return code, out_buf.getvalue(), err_buf.getvalue()


class AiAssetBenchmarkTests(unittest.TestCase):
    def test_cost_includes_retry_gpu_seconds_mutation_guard(self) -> None:
        payload = {
            "attempts": 3, "accepted_count": 1, "primary_gpu_seconds": 120.0,
            "retry_gpu_seconds": 240.0, "manual_correction_seconds": 60.0,
            "gpu_rate_usd_per_hr": 9.0, "operator_rate_usd_per_hr": 60.0, "total_gpu_seconds": 360.0,
            "attempt_records": [
                {"gpu_seconds": 120.0, "is_retry": False, "accepted": True, "manual_correction_seconds": 60.0},
                {"gpu_seconds": 100.0, "is_retry": True, "accepted": False, "manual_correction_seconds": 0.0},
                {"gpu_seconds": 140.0, "kind": "retry", "status": "failed"},
            ],
        }
        res = evaluate_cost_per_accepted_asset(payload)
        self.assertTrue(res["passed"], res)
        m = res["metrics"]
        self.assertAlmostEqual(m["total_gpu_seconds"], 360.0, places=6)
        self.assertAlmostEqual(m["gpu_seconds_per_accepted"], 360.0, places=6)
        self.assertAlmostEqual(m["time_per_accepted_asset_s"], 420.0, places=6)
        self.assertAlmostEqual(m["cost_per_accepted_asset_usd"], 1.9, places=6)
        self.assertAlmostEqual(m["retry_amplification"], 3.0, places=6)

        self.assertIn("total_gpu_seconds_mismatch", evaluate_cost_per_accepted_asset({**payload, "total_gpu_seconds": 120.0})["errors"])
        under_retry = {**payload, "primary_gpu_seconds": 220.0, "retry_gpu_seconds": 140.0, "total_gpu_seconds": 360.0}
        self.assertIn("under_reported_retry_gpu_seconds", evaluate_cost_per_accepted_asset(under_retry)["errors"])

        bad_cases = (
            ({"accepted_count": 0}, "out_of_range:accepted_count"),
            ({"accepted_count": -1}, "out_of_range:accepted_count"),
            ({"retry_gpu_seconds": -0.5, "total_gpu_seconds": 119.5}, "out_of_range:retry_gpu_seconds"),
            ({"attempts": 1, "accepted_count": 2}, "attempts_less_than_accepted"),
        )
        base_no_records = {k: v for k, v in payload.items() if k != "attempt_records"}
        for patch, exp_err in bad_cases:
            with self.subTest(error=exp_err):
                out = evaluate_cost_per_accepted_asset({**base_no_records, **patch})
                self.assertFalse(out["passed"])
                self.assertIn(exp_err, out["errors"])

    def test_all_ten_metric_families_and_non_finite_bool_rejection(self) -> None:
        self.assertEqual(len(METRIC_FAMILIES), 10)
        report = evaluate_all_metrics({"metrics": _make_metrics()})
        self.assertTrue(report["overall_pass"], report["failed_families"])
        self.assertEqual(report["summary"]["passed_count"], 10)

        self.assertTrue(evaluate_silhouette_iou({"intersection": 9.0, "union": 10.0})["passed"])
        self.assertFalse(evaluate_silhouette_iou({"intersection": 11.0, "union": 10.0})["passed"])
        self.assertFalse(evaluate_chamfer_normal({"chamfer_distance": 0.05, "normal_cosine": 0.80})["passed"])
        self.assertFalse(evaluate_atlasfield_topology({"false_bridge_count": 1, "detached_shell_count": 0, "uv_seam_continuity_ratio": 0.99})["passed"])
        self.assertFalse(evaluate_uv_packing({"uv_overlap_ratio": 0.0, "geodesic_distortion": 0.05, "texel_density_cv": 0.05, "texel_density_min": 100.0, "texel_density_max": 300.0})["passed"])
        self.assertFalse(evaluate_relighting_delta({"albedo_max_delta": 0.2, "normal_max_delta": 0.05})["passed"])
        self.assertFalse(evaluate_engine_import({"engine": "godot", "import_errors": 1, "import_warnings": 0, "draw_calls": 10, "material_count": 2})["passed"])
        self.assertFalse(evaluate_engine_import({"engine": "cryengine", "import_errors": 0, "import_warnings": 0, "draw_calls": 10, "material_count": 2})["passed"])

        for bad_val in (float("nan"), float("inf"), float("-inf"), True, False):
            with self.subTest(bad_val=bad_val):
                self.assertFalse(evaluate_silhouette_iou({"iou": bad_val})["passed"])
                self.assertFalse(evaluate_chamfer_normal({"chamfer_distance": bad_val, "normal_cosine": 0.9})["passed"])
                self.assertFalse(evaluate_rig_lbs_weights({"joint_count": 20, "max_influences_per_vertex": bad_val, "unnormalized_vertex_ratio": 0.0})["passed"])

    def test_quadloom_manybody_and_rig_hard_invariants(self) -> None:
        ql_ok = _make_metrics()["quadloom_retopo"]
        res_ok = evaluate_quadloom_retopo(ql_ok)
        self.assertTrue(res_ok["passed"])
        self.assertTrue(res_ok["metrics"]["roles_distinct"])

        ql_missing = copy.deepcopy(ql_ok)
        del ql_missing["roles"]["critic"]
        self.assertIn("missing_role:critic", evaluate_quadloom_retopo(ql_missing)["errors"])

        ql_no_id = copy.deepcopy(ql_ok)
        del ql_no_id["roles"]["planner"]["agent_id"]
        self.assertIn("missing_role_id:planner", evaluate_quadloom_retopo(ql_no_id)["errors"])

        ql_dup = copy.deepcopy(ql_ok)
        ql_dup["roles"]["critic"]["agent_id"] = "PLAN-01"
        self.assertIn("quadloom_roles_collapsed", evaluate_quadloom_retopo(ql_dup)["errors"])

        mb_ok = _make_metrics()["manybody_motion"]
        self.assertTrue(evaluate_manybody_motion({**mb_ok, "foot_slide_cm": MAX_FOOT_SLIDE_CM})["passed"])
        self.assertIn("above_threshold:foot_slide_cm", evaluate_manybody_motion({**mb_ok, "foot_slide_cm": 1.01})["errors"])
        self.assertIn("invalid_threshold:max_foot_slide_cm", evaluate_manybody_motion(mb_ok, {"max_foot_slide_cm": 1.5})["errors"])

        rig_ok = _make_metrics()["rig_lbs_weights"]
        self.assertTrue(evaluate_rig_lbs_weights({**rig_ok, "max_influences_per_vertex": MAX_LBS_INFLUENCES})["passed"])
        self.assertIn("above_threshold:max_influences_per_vertex", evaluate_rig_lbs_weights({**rig_ok, "max_influences_per_vertex": 5})["errors"])
        self.assertIn("invalid_threshold:max_influences", evaluate_rig_lbs_weights(rig_ok, {"max_influences": 6})["errors"])

    def test_verify_receipt_authentic_12_stage_and_tamper_cases(self) -> None:
        receipt = _make_receipt()
        ok = verify_receipt(receipt)
        self.assertTrue(ok["valid"], ok)
        self.assertTrue(ok["chain_verified"])
        self.assertEqual(ok["stage_count"], 12)
        self.assertEqual(ok["errors"], [])

        tampered = copy.deepcopy(receipt)
        tampered["stages"][3]["recipe"] = "tampered silent edit after reviewer approval"
        tampered["receipt_digest"] = compute_receipt_digest({k: v for k, v in tampered.items() if k != "receipt_digest"})
        res_t = verify_receipt(tampered)
        self.assertFalse(res_t["valid"])
        self.assertIn("stage_hash_tampered:clay", res_t["errors"])

        missing = copy.deepcopy(receipt)
        missing["stages"] = missing["stages"][:-1]
        self.assertIn("stage_count_mismatch", verify_receipt(missing)["errors"])

        swapped = copy.deepcopy(receipt)
        swapped["stages"][3], swapped["stages"][4] = swapped["stages"][4], swapped["stages"][3]
        self.assertTrue(any(e.startswith("stage_order_mismatch:") for e in verify_receipt(swapped)["errors"]))

        bad_hex = copy.deepcopy(receipt)
        bad_hex["stages"][0]["digest"] = "not-a-sha256"
        self.assertIn("invalid_stage_digest:sketches", verify_receipt(bad_hex)["errors"])

        self_rev = copy.deepcopy(receipt)
        self_rev["stages"][0]["review"]["reviewer"] = self_rev["stages"][0]["author"].upper()
        self.assertIn("self_review_forbidden:sketches", verify_receipt(self_rev)["errors"])

    def test_evaluate_run_and_compare_runs(self) -> None:
        self.assertTrue(evaluate_run(_make_run(run_id="local-pixal", hw="local_rtx5080_16gb", model="pixal3d.cpp", runtime="pixal3d.cpp"))["passed"])
        self.assertTrue(evaluate_run(_make_run(run_id="g4-trellis", hw="colab_g4_96gb", model="TRELLIS.2", runtime="python bf16", quantization="bf16"))["passed"])

        res_oom = evaluate_run(_make_run(run_id="local-trellis", hw="local_rtx5080_16gb", model="TRELLIS.2", runtime="python bf16", quantization="bf16"))
        self.assertFalse(res_oom["passed"])
        self.assertIn("stock_trellis2_without_pixal3d_cpp", res_oom["flags"])
        self.assertIn("stock_trellis2_without_pixal3d_cpp", res_oom["errors"])

        base_run = _make_run(run_id="base", metrics=_make_metrics(primary_gpu=120.0, retry_gpu=240.0, manual_s=60.0))
        cmp_cost = compare_runs(base_run, _make_run(run_id="cheaper", metrics=_make_metrics(primary_gpu=120.0, retry_gpu=60.0, manual_s=60.0)))
        self.assertEqual(cmp_cost["status"], "PASS", cmp_cost)
        self.assertEqual(cmp_cost["winner"], "candidate")
        self.assertLess(cmp_cost["economics"]["cost_delta_usd"], 0.0)

        cmp_time = compare_runs(base_run, _make_run(run_id="faster", metrics=_make_metrics(primary_gpu=120.0, retry_gpu=120.0, manual_s=30.0, gpu_rate=21.0, op_rate=60.0)))
        self.assertEqual(cmp_time["winner"], "candidate")
        self.assertAlmostEqual(cmp_time["economics"]["cost_delta_usd"], 0.0, places=6)
        self.assertLess(cmp_time["economics"]["time_delta_s"], 0.0)

        mismatch = compare_runs(base_run, _make_run(run_id="other", category="hard_surface_prop"))
        self.assertEqual(mismatch["status"], "FAIL")
        self.assertFalse(mismatch["valid_comparison"])
        self.assertIn("category_mismatch", mismatch["refusal_errors"])
        self.assertIsNone(mismatch["winner"])
        hw_mismatch = compare_runs(base_run, _make_run(run_id="g4", hw="colab_g4_96gb", model="trellis.2", runtime="pytorch-bf16"))
        self.assertEqual(hw_mismatch["status"], "FAIL")
        self.assertIn("hardware_profile_mismatch", hw_mismatch["refusal_errors"])
        ql_str = {**_make_metrics()["quadloom_retopo"], "roles_separated": "false"}
        self.assertIn("quadloom_roles_collapsed", evaluate_quadloom_retopo(ql_str)["errors"])

    def test_reference_suite_json_structure_and_bindings(self) -> None:
        suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(tuple(c["id"] for c in suite["categories"]), REFERENCE_CATEGORIES)
        self.assertEqual(len(suite["categories"]), 6)
        self.assertEqual(set(suite["hardware_profiles"].keys()), set(HARDWARE_PROFILES.keys()))
        self.assertEqual(suite["hardware_profiles"]["local_rtx5080_16gb"]["vram_gb"], 16)
        self.assertEqual(suite["hardware_profiles"]["colab_g4_96gb"]["vram_gb"], 96)
        self.assertEqual(tuple(s["id"] for s in suite["transitive_pipeline_stages"]), TRANSITIVE_STAGES)
        self.assertEqual(len(suite["metric_families"]), 10)
        self.assertEqual(len(suite["character_art_receipt_stages"]), 12)
        self.assertEqual(suite["thresholds"]["quadloom_retopo"]["min_edge_flow"], suite["metric_families"]["quadloom_retopo"]["thresholds"]["edge_flow_alignment_min"])
        self.assertEqual(suite["thresholds"]["quadloom_retopo"]["max_irregular_valence_ratio"], suite["metric_families"]["quadloom_retopo"]["thresholds"]["high_valence_pole_ratio_max"])
        self.assertEqual(suite["thresholds"]["quadloom_retopo"]["min_flexion_loop_coverage"], suite["metric_families"]["quadloom_retopo"]["thresholds"]["flexion_loop_coverage_min"])
        for entry, (name, (owner, reviewer, files, criteria)) in zip(suite["character_art_receipt_stages"], CHARACTER_ART_GATES.items()):
            self.assertEqual((entry["stage"], entry["owner_role"], entry["reviewer_role"], entry["required_files"], entry["criteria"]), (name, owner, reviewer, files.split(), criteria.split()))
        self.assertIn("nvdiffrec", {d["id"] for d in suite["blocked_dependencies"]})

    def test_cli_exit_codes_output_markdown_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ok_path, cheap_path, oom_path = base / "ok.json", base / "cheap.json", base / "oom.json"
            receipt_path, nan_path, out_md = base / "receipt.json", base / "nan.json", base / "report.md"
            ok_path.write_text(json.dumps(_make_run(run_id="base")), encoding="utf-8")
            cheap_path.write_text(json.dumps(_make_run(run_id="cheap", metrics=_make_metrics(retry_gpu=60.0))), encoding="utf-8")
            oom_path.write_text(json.dumps(_make_run(run_id="oom", model="TRELLIS.2", runtime="python bf16")), encoding="utf-8")
            receipt_path.write_text(json.dumps(_make_receipt()), encoding="utf-8")
            nan_path.write_text('{"run_id": "bad", "x": NaN}', encoding="utf-8")

            code, out, err = _run_cli(["evaluate-run", "--input", str(ok_path), "--format", "markdown", "--output", str(out_md)])
            self.assertEqual(code, 0, err)
            self.assertIn("# AI Asset Benchmark Run: PASS", out)
            self.assertEqual(out_md.read_text(encoding="utf-8").strip(), out.strip())

            code, out, _ = _run_cli(["evaluate-run", "--input", str(oom_path)])
            self.assertEqual(code, 1)
            self.assertIn("stock_trellis2_without_pixal3d_cpp", json.loads(out)["flags"])

            code, out, _ = _run_cli(["compare", "--baseline", str(ok_path), "--candidate", str(cheap_path), "--format", "markdown"])
            self.assertEqual(code, 0)
            self.assertIn("# AI Asset Benchmark Comparison: PASS", out)

            code, out, _ = _run_cli(["verify-receipt", "--input", str(receipt_path), "--format", "markdown"])
            self.assertEqual(code, 0)
            self.assertIn("# Receipt Verification: PASS", out)

            for bad_input in (nan_path, base / "missing.json"):
                code, _, err = _run_cli(["evaluate-run", "--input", str(bad_input)])
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(err)["status"], "ERROR")

            with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda self: self == ok_path):
                code, _, err = _run_cli(["evaluate-run", "--input", str(ok_path)])
            self.assertEqual(code, 2)
            self.assertIn("symlink_forbidden", json.loads(err)["error"])

            with mock.patch.object(Path, "is_symlink", autospec=True, side_effect=lambda self: self == out_md):
                code, _, err = _run_cli(["evaluate-run", "--input", str(ok_path), "--output", str(out_md)])
            self.assertEqual(code, 2)
            self.assertIn("symlink_forbidden:output", json.loads(err)["error"])


if __name__ == "__main__":
    unittest.main()
