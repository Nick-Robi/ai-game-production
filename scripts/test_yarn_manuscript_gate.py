import json
from pathlib import Path
import tempfile
import unittest

from scripts import yarn_manuscript_gate as ymg


class YarnManuscriptGateTests(unittest.TestCase):
    def test_audit_yarn_isolation_disjoint_utf8_tags_escapes_and_act_meta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            act_dir = root / "act-01"
            act_dir.mkdir()
            (root / "act-01.meta").write_text("fileFormatVersion: 2\n", encoding="utf-8")
            (root / "opt").mkdir()

            main_yarn = act_dir / "intro.yarn"
            main_yarn.write_text(
                "title: Intro_Start\n"
                "tags: act_01 scene_open\n"
                "---\n"
                "<<stage Guide steps → north>>\n"
                "Guide: Ready when you are.\n"
                "-> \\[Stay quiet.\\]\n"
                "-> [select value={$tone} warm=\"Yes.\" /]\n"
                "===\n",
                encoding="utf-8",
            )
            opt_yarn = root / "opt" / "side.yarn"
            opt_yarn.write_text(
                "title: Opt_Side\n"
                "tags: optional_branch\n"
                "---\n"
                "<<declare $present_scout = false as bool>>\n"
                "Scout: Checking the ridge.\n"
                "===\n",
                encoding="utf-8",
            )

            p_main = root / "main.yarnproject"
            p_opt = root / "optional.yarnproject"
            p_main.write_bytes(json.dumps({"projectFileVersion": 3, "sourceFiles": ["act-01/*.yarn"]}).encode("utf-8-sig"))
            p_opt.write_bytes(json.dumps({"projectFileVersion": 3, "sourceFiles": ["opt/*.yarn"]}).encode("utf-8"))

            ok = ymg.audit_yarn_isolation([p_main, p_opt], scan_dir=root)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertEqual(ok["metrics"]["act_directories"], 1)
            self.assertEqual(ok["metrics"]["act_meta_siblings_ignored"], 1)
            self.assertEqual(ok["metrics"]["unique_yarn_files"], 2)

            p_overlap = root / "overlap.yarnproject"
            p_overlap.write_text(json.dumps({"sourceFiles": ["**/*.yarn"]}), encoding="utf-8")
            ov = ymg.audit_yarn_isolation([p_main, p_overlap])
            self.assertFalse(ov["valid"])
            self.assertIn("overlaps multiple .yarnproject", "\n".join(ov["errors"]))

            bad_dir = root / "bad"
            bad_dir.mkdir()
            (bad_dir / "bad_syntax.yarn").write_text(
                "title: Bad_Node\n"
                "tags: act/01 optional_branch\n"
                "---\n"
                "<<declare $present_ally = true as bool>>\n"
                "<<stage Guard walks -> gate>>\n"
                "<<action Lever pulls -> down>>\n"
                "-> [Wait silently.]\n"
                "===\n",
                encoding="utf-8",
            )
            (bad_dir / "bad_utf8.yarn").write_bytes(b"title: Broken\n---\nHello \xff\xfe world\n===\n")
            (bad_dir / "act-99.meta").write_text("orphan\n", encoding="utf-8")
            p_bad = bad_dir / "bad.yarnproject"
            p_bad.write_text(json.dumps({"sourceFiles": ["*.yarn"]}), encoding="utf-8")

            bad = ymg.audit_yarn_isolation([p_bad], scan_dir=bad_dir)
            self.assertFalse(bad["valid"])
            joined = "\n".join(bad["errors"])
            self.assertIn("'/' is forbidden", joined)
            self.assertIn("unescaped '->'", joined)
            self.assertIn("unescaped bracketed choice prompt", joined)
            self.assertIn("must default to false", joined)
            self.assertIn("invalid or unreadable UTF-8", joined)
            self.assertIn("orphan act-* .meta", joined)

    def test_diff_manuscript_reverse_lis_git_invariant_and_lf_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a_crlf = root / "a_crlf.txt"
            a_lf = root / "a_lf.txt"
            text = "Line A\n\nLine B\n\nLine C\n"
            a_crlf.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            a_lf.write_bytes(text.encode("utf-8"))

            same = ymg.diff_manuscript(a_crlf, a_lf)
            self.assertTrue(same["valid"], same["errors"])
            self.assertTrue(same["metrics"]["identical"])
            self.assertEqual(same["metrics"]["before_sha256"], same["metrics"]["after_sha256"])
            self.assertEqual(same["metrics"]["minimum_removals"], 0)

            before_p = root / "before.txt"
            after_p = root / "after.txt"
            before_p.write_text("A\n\nB\n\nC\nD\n", encoding="utf-8")
            after_p.write_text("A\nX\n\nB\n\nY\nD\n", encoding="utf-8")
            diff_ok = ymg.diff_manuscript(before_p, after_p, max_removals=1)
            self.assertTrue(diff_ok["valid"], diff_ok["errors"])
            self.assertEqual(diff_ok["metrics"]["matched_lines"], 5)
            self.assertEqual(diff_ok["metrics"]["minimum_removals"], 1)
            self.assertEqual(diff_ok["metrics"]["minimum_additions"], 2)

            diff_fail = ymg.diff_manuscript(before_p, after_p, max_removals=0)
            self.assertFalse(diff_fail["valid"])
            self.assertIn("exceeds --max-removals=0", "\n".join(diff_fail["errors"]))

    def test_verify_ysc_output_strict_json_decimal_line_ids_and_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_doc = {
                "initialValues": {"$flag": True, "$count": 1, "$ratio": 1.0, "$big": 9007199254740992.0},
                "strings": {"line:intro_01-a": "Hello.", "opt_01": "Proceed."},
                "nodes": {
                    "Start": {
                        "instructions": [
                            {"opcode": "runLine", "lineID": "line:intro_01-a"},
                            {"opcode": "addOption", "lineID": "opt_01"},
                        ]
                    }
                },
            }
            p1 = root / "out1.json"
            p2 = root / "out2.json"
            raw_json = json.dumps(valid_doc, indent=2)
            p1.write_text(raw_json, encoding="utf-8")
            p2.write_text(raw_json, encoding="utf-8")

            ok = ymg.verify_ysc_output(p1, second_path=p2)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertTrue(ok["metrics"]["byte_identical"])
            self.assertTrue(ok["metrics"]["strict_json_equal"])
            self.assertEqual(ok["metrics"]["line_ids_count"], 2)

            dup = root / "dup.json"
            dup.write_text('{"nodes": {}, "nodes": {}}', encoding="utf-8")
            self.assertFalse(ymg.verify_ysc_output(dup)["valid"])

            nan_p = root / "nan.json"
            nan_p.write_text('{"initialValues": {"$x": NaN}, "nodes": {}}', encoding="utf-8")
            self.assertFalse(ymg.verify_ysc_output(nan_p)["valid"])

            self.assertFalse(ymg.strict_json_equal(True, 1))
            self.assertFalse(ymg.strict_json_equal(1, ymg.Decimal("1.0")))
            self.assertFalse(ymg.strict_json_equal(ymg.Decimal("9007199254740992.0"), ymg.Decimal("9007199254740993.0")))

            p_type_diff = root / "type_diff.json"
            p_type_diff.write_text(raw_json.replace('"$count": 1', '"$count": 1.0'), encoding="utf-8")
            td = ymg.verify_ysc_output(p1, second_path=p_type_diff, allow_key_order_diff=True)
            self.assertFalse(td["valid"])
            self.assertIn("strict Decimal/type equality", "\n".join(td["errors"]))

            p_bool_diff = root / "bool_diff.json"
            p_bool_diff.write_text(raw_json.replace('"$flag": true', '"$flag": 1'), encoding="utf-8")
            self.assertFalse(ymg.verify_ysc_output(p1, second_path=p_bool_diff, allow_key_order_diff=True)["valid"])

            p_prec_diff = root / "prec_diff.json"
            p_prec_diff.write_text(raw_json.replace("9007199254740992.0", "9007199254740993.0"), encoding="utf-8")
            self.assertFalse(ymg.verify_ysc_output(p1, second_path=p_prec_diff, allow_key_order_diff=True)["valid"])

            reordered = root / "reordered.json"
            reordered.write_text(json.dumps({"nodes": valid_doc["nodes"], "strings": valid_doc["strings"], "initialValues": valid_doc["initialValues"]}), encoding="utf-8")
            self.assertFalse(ymg.verify_ysc_output(p1, second_path=reordered)["valid"])
            self.assertTrue(ymg.verify_ysc_output(p1, second_path=reordered, allow_key_order_diff=True)["valid"])

            bad_lid = root / "bad_lid.json"
            bad_lid.write_text(json.dumps({
                "strings": {"ok_1": "Hi"},
                "nodes": {"N": {"instructions": [
                    {"opcode": "runLine", "lineID": "bad/slash"},
                    {"opcode": "addOption", "lineID": "missing_from_strings"},
                    {"opcode": "runLine"},
                ]}},
            }), encoding="utf-8")
            bl = ymg.verify_ysc_output(bad_lid)
            self.assertFalse(bl["valid"])
            self.assertEqual(len(bl["errors"]), 3)

    def test_cli_main_dispatch_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.yarn").write_text("title: A\ntags: ok\n---\nHello.\n===\n", encoding="utf-8")
            proj = root / "p.yarnproject"
            proj.write_text(json.dumps({"sourceFiles": ["a.yarn"]}), encoding="utf-8")
            self.assertEqual(ymg.main(["audit-yarn-isolation", str(proj)]), 0)
            self.assertEqual(ymg.main(["diff-manuscript", str(root / "a.yarn"), str(root / "a.yarn")]), 0)
            ysc = root / "y.json"
            ysc.write_text(json.dumps({"instructions": [{"opcode": "runLine", "lineID": "line_01"}]}), encoding="utf-8")
            self.assertEqual(ymg.main(["verify-ysc-output", str(ysc), "--second", str(ysc)]), 0)


if __name__ == "__main__":
    unittest.main()
