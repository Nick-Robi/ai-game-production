#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import postmortem_registry as pr

CATALOG_PATH = ROOT / "studio" / "postmortems" / "catalog.json"


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = pr.main(argv)
    return code, buf.getvalue()


class PostmortemRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = pr.load_catalog(CATALOG_PATH)

    def test_live_catalog_passes_audit_with_4_industry_and_8_empirical_cases(self) -> None:
        res = pr.audit_catalog(self.catalog, repo_root=ROOT)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["entry_count"], 12)
        self.assertEqual(res["category_counts"]["industry_verified"], 4)
        self.assertEqual(res["category_counts"]["studio_empirical"], 8)
        self.assertGreaterEqual(res["template_count"], 13)
        raw_text = CATALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("—", raw_text)
        self.assertNotIn("\\u2014", raw_text)

    def test_concord_preserves_epistemic_boundary(self) -> None:
        concord = next(e for e in self.catalog["entries"] if e["id"] == "concord-commercial-withdrawal")
        self.assertEqual(concord["cause_classification"], "commercial_outcome_only")

        tampered = copy.deepcopy(self.catalog)
        bad_concord = next(e for e in tampered["entries"] if e["id"] == "concord-commercial-withdrawal")
        bad_concord["cause_classification"] = "single_design_defect"
        res = pr.audit_catalog(tampered, repo_root=ROOT)
        self.assertFalse(res["valid"])
        self.assertTrue(any("epistemic_boundary_violation:concord-commercial-withdrawal" in e for e in res["errors"]))

        tampered_valid_enum = copy.deepcopy(self.catalog)
        bad_concord2 = next(e for e in tampered_valid_enum["entries"] if e["id"] == "concord-commercial-withdrawal")
        bad_concord2["cause_classification"] = "verified_design_economy_defect"
        res2 = pr.audit_catalog(tampered_valid_enum, repo_root=ROOT)
        self.assertFalse(res2["valid"])
        self.assertTrue(any("epistemic_boundary_violation:concord-commercial-withdrawal" in e for e in res2["errors"]))

    def test_audit_rejects_unknown_role_missing_starter_missing_test_path_and_personal_path(self) -> None:
        bad_role = copy.deepcopy(self.catalog)
        bad_role["entries"][0]["studio_roles"].append("nonexistent_role")
        res_role = pr.audit_catalog(bad_role, repo_root=ROOT)
        self.assertFalse(res_role["valid"])
        self.assertTrue(any("unknown_studio_role" in e for e in res_role["errors"]))

        dropped = copy.deepcopy(self.catalog)
        dropped["entries"] = [e for e in dropped["entries"] if e["id"] != "factorio-gui-autosave-crash"]
        res_drop = pr.audit_catalog(dropped, repo_root=ROOT)
        self.assertFalse(res_drop["valid"])
        self.assertTrue(any("missing_starter_cases:factorio-gui-autosave-crash" in e for e in res_drop["errors"]))

        bad_link = copy.deepcopy(self.catalog)
        emp = next(e for e in bad_link["entries"] if e["origin_category"] == "studio_empirical")
        emp["linked_test_paths"] = ["scripts/does_not_exist_test.py"]
        res_link = pr.audit_catalog(bad_link, repo_root=ROOT)
        self.assertFalse(res_link["valid"])
        self.assertTrue(any("missing_linked_test_file" in e for e in res_link["errors"]))

        bad_path = copy.deepcopy(self.catalog)
        bad_path["entries"][4]["symptoms"].append(r"Failed under C:\Users\alice\game")
        res_leak = pr.audit_catalog(bad_path, repo_root=ROOT)
        self.assertFalse(res_leak["valid"])
        self.assertTrue(any("personal_path_leak" in e for e in res_leak["errors"]))

    def test_blind_isolated_roles_enforced_on_search_and_emit_regressions(self) -> None:
        s_blind = pr.search_catalog(self.catalog, query="autosave", caller_role="playtester_casual_newcomer")
        self.assertTrue(s_blind["isolated"])
        self.assertEqual(s_blind["count"], 0)
        self.assertEqual(s_blind["entries"], [])

        e_blind = pr.emit_regressions(self.catalog, role="qa_lead", caller_role="playtester_casual_newcomer")
        self.assertTrue(e_blind["isolated"])
        self.assertEqual(e_blind["count"], 0)
        self.assertEqual(e_blind["regressions"], [])

        c_b, o_b = _run_cli(["search", "--catalog", str(CATALOG_PATH), "--caller-role", "playtester_casual_newcomer"])
        self.assertEqual(c_b, 0)
        parsed = json.loads(o_b)
        self.assertTrue(parsed["isolated"])
        self.assertEqual(parsed["entries"], [])

    def test_search_and_emit_regressions(self) -> None:
        found = pr.search_catalog(self.catalog, failure_class="reward_loop_displacement")
        self.assertFalse(found["isolated"])
        self.assertEqual([e["id"] for e in found["entries"]], ["diablo-iii-ah-reward-displacement"])

        found_q = pr.search_catalog(self.catalog, query="autosave")
        self.assertEqual([e["id"] for e in found_q["entries"]], ["factorio-gui-autosave-crash"])

        found_emp = pr.search_catalog(self.catalog, origin_category="studio_empirical")
        self.assertEqual(found_emp["count"], 8)

        emitted = pr.emit_regressions(self.catalog, role="netcode_backend_engineer")
        self.assertEqual(emitted["count"], 1)
        self.assertEqual(emitted["regressions"][0]["postmortem_id"], "diablo-ii-resurrected-reconnect-outage")
        self.assertEqual(emitted["regressions"][0]["target_oracle"], "scripts/persistent_world_chaos.py")

    def test_cli_subcommands_json_and_markdown(self) -> None:
        cat = str(CATALOG_PATH)
        c1, o1 = _run_cli(["audit", "--catalog", cat, "--repo-root", str(ROOT)])
        self.assertEqual(c1, 0, o1)
        self.assertTrue(json.loads(o1)["valid"])

        c2, o2 = _run_cli(["search", "--catalog", cat, "--classification", "commercial_outcome_only", "--format", "markdown"])
        self.assertEqual(c2, 0)
        self.assertIn("concord-commercial-withdrawal", o2)

        c3, o3 = _run_cli(["emit-regressions", "--catalog", cat, "--id", "diablo-iii-ah-reward-displacement"])
        self.assertEqual(c3, 0)
        self.assertEqual(json.loads(o3)["count"], 1)


if __name__ == "__main__":
    unittest.main()
