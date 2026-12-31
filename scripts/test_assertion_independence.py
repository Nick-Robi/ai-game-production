#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import check_test_independence as cti


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cti.main(argv)
    return rc, buf.getvalue()


class AssertionIndependenceTests(unittest.TestCase):
    def test_python_bound_clamping_tautology_and_neighbors(self) -> None:
        for op, method in (("max", "assertGreaterEqual"), ("min", "assertLessEqual")):
            bad = f"price = {op}(99, bundle - owned)\nself.{method}(price, 99)\n"
            self.assertEqual([line for line, _ in cti.scan_python_source(bad)], [2])
            tighter = "100)" if op == "max" else "98)"
            for good in (
                bad.replace("99)", tighter),
                bad.replace(op, "store.price"),
                f"from prices import {op}\n" + bad,
                bad.replace("99,", "target,"),
                bad.replace("\n", "\nprice = checkout(price)\n", 1),
            ):
                self.assertEqual(cti.scan_python_source(good), [])

    def test_python_lockstep_counters_and_neighbors(self) -> None:
        bad = (
            "a = 0\n"
            "b = 0\n"
            "for item in items:\n"
            "    a += 1\n"
            "    b += 1\n"
            "self.assertEqual(a, target)\n"
            "self.assertEqual(b, target)\n"
        )
        self.assertEqual([line for line, _ in cti.scan_python_source(bad)], [7])
        for good in (
            bad.replace("b += 1", "if item.valid: b += 1"),
            bad.replace("b += 1", "b += item.count"),
            bad.replace("b, target", "b, other"),
            bad.replace("b += 1", "b += 1\n    if item.free: b -= 1"),
        ):
            self.assertEqual(cti.scan_python_source(good), [])

    def test_csharp_fixed_array_length_tautology_and_neighbors(self) -> None:
        bad = (
            "int n = session.Size;\n"
            "var a = new Pixel[n * n];\n"
            "var b = new Pixel[n * n];\n"
            "session.Write(a);\n"
            "replay.Write(b);\n"
            "Assert.AreEqual(a.Length, b.Length);\n"
        )
        self.assertEqual([line for line, _ in cti.scan_csharp_source(bad)], [6])
        typed = bad.replace("var", "Pixel[]").replace("b.Length);", 'b.Length, "same size");')
        self.assertEqual([line for line, _ in cti.scan_csharp_source(typed)], [6])
        for good in (
            bad.replace("new Pixel[n * n]", "GetPixels()"),
            bad.replace("n * n", "ReadSize()"),
            bad.replace("n * n", "n * 2", 1),
            bad.replace("n * n", "session.Size"),
            bad.replace("var b", "n++; var b"),
            bad.replace("Write(b)", "Write(ref b)"),
            bad.replace("Write(b)", "Write(out b)"),
            bad.replace("Assert", "b = GetPixels(); Assert"),
            bad.replace("Assert", "// Assert"),
            'var fixture = @"' + bad + '";',
        ):
            self.assertEqual(cti.scan_csharp_source(good), [])

    def test_cli_scan_catches_bad_fixture_and_passes_clean_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad_py = root / "test_bad.py"
            bad_py.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                "        val = max(10, compute())\n        self.assertGreaterEqual(val, 10)\n",
                encoding="utf-8",
            )
            rc_bad, out_bad = _run_cli(["scan", "--repo-root", str(root)])
            self.assertEqual(rc_bad, 1)
            parsed = json.loads(out_bad)
            self.assertEqual(parsed["finding_count"], 1)
            self.assertEqual(parsed["findings"][0]["line"], 5)

            bad_py.write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                "        val = compute()\n        self.assertGreaterEqual(val, 10)\n",
                encoding="utf-8",
            )
            rc_ok, out_ok = _run_cli(["scan", "--repo-root", str(root)])
            self.assertEqual(rc_ok, 0)
            self.assertEqual(json.loads(out_ok)["verdict"], "PASS")

    def test_repository_scripts_tests_have_zero_false_positives(self) -> None:
        res = cti.scan_repository(REPO_ROOT, [REPO_ROOT / "scripts"])
        self.assertGreater(res["files_scanned"], 10)
        self.assertEqual(res["findings"], [], msg=f"Unexpected tautological assertions: {res['findings']}")


if __name__ == "__main__":
    unittest.main()
