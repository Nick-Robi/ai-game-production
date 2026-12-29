from __future__ import annotations

import contextlib
from contextvars import Context
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import extract_humanoit_cleanroom as extractor

EXPORT = "src/clothing/export.js"
ANCHOR = "import {MeshBVH} from 'three-mesh-bvh'\n"
SOLVER = "public/hair-solver"

def tree(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}

class CleanroomFixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source, self.dest = self.root / "source", self.root / "cleanroom"
        self.allowlist = self.root / "allowlist.json"
        self.catalog = {
            "mit_files": ["LICENSE", EXPORT],
            "apache_files": [],
            "dir_prefixes": [{"prefix": SOLVER, "package": "anyhair-wasm-solver", "spdx_license": "Apache-2.0"}],
        }
        self.allowlist.write_text(json.dumps(self.catalog), encoding="utf-8")
        (self.source / EXPORT).parent.mkdir(parents=True)
        (self.source / EXPORT).write_text(ANCHOR, encoding="utf-8")
        (self.source / "LICENSE").write_bytes(b"MIT\n")
        (self.source / SOLVER).mkdir(parents=True)
        (self.source / SOLVER / "module.js").write_bytes(b"export default 1")
        self.manifest, self.sbom = self.dest / extractor.MANIFEST_FILENAME, self.dest / extractor.SBOM_FILENAME

    def extract(self, dest=None):
        return extractor.extract_cleanroom(self.source, dest or self.dest, allowlist_path=self.allowlist, allow_any_commit=True)

    def pinned_custom(self):
        self.catalog = {"mit_files": ["LICENSE", "module.js"], "apache_files": [], "dir_prefixes": []}
        self.allowlist.write_text(json.dumps(self.catalog), encoding="utf-8")
        (self.source / "module.js").write_bytes(b"export default 1")
        with patch.object(extractor, "_read_git_head", return_value=extractor.PINNED_COMMIT):
            return extractor.extract_cleanroom(self.source, self.dest, allowlist_path=self.allowlist)


class CleanroomTests(CleanroomFixture):
    def test_self_declared_catalog_cannot_drop_license(self):
        doc = self.pinned_custom()
        (self.dest / "LICENSE").unlink()
        files = [row for row in doc["files"] if row["path"] != "LICENSE"]
        doc.update(custom_allowlist=dict(self.catalog, mit_files=["module.js"]), files=files,
                   file_count=len(files), total_bytes=sum(row["bytes"] for row in files))
        self.sbom.write_text(json.dumps(extractor.build_spdx3_sbom(doc)), encoding="utf-8")
        out = self.root / "rejected.json"
        with patch.object(extractor, "_default_allowlist_path", return_value=self.allowlist):
            for embedded in (True, False):
                if not embedded:
                    del doc["custom_allowlist"]
                self.manifest.write_text(json.dumps(doc), encoding="utf-8")
                with self.subTest(embedded=embedded):
                    self.assertFalse(extractor.verify_cleanroom(self.dest)["valid"])
                    with self.assertRaises((ValueError, FileNotFoundError)):
                        extractor.emit_sbom(self.dest, out)
                    self.assertFalse(out.exists())

    def test_legacy_and_current_custom_catalogs(self):
        doc = self.pinned_custom()
        sbom = json.loads(self.sbom.read_text(encoding="utf-8"))
        studio = self.root / "studio.json"
        studio.write_text(json.dumps(dict(self.catalog, mit_files=["LICENSE", "module.js", "required.js"])), encoding="utf-8")
        args = ["--dest", str(self.dest), "--allowlist", str(self.allowlist)]
        with patch.object(extractor, "_default_allowlist_path", return_value=studio):
            for embedded in (False, True):
                if embedded:
                    doc["custom_allowlist"] = self.catalog
                else:
                    del doc["custom_allowlist"]
                self.manifest.write_text(json.dumps(doc), encoding="utf-8")
                before = tree(self.dest)
                with self.subTest(embedded=embedded):
                    self.assertFalse(extractor.verify_cleanroom(self.dest)["valid"])
                    self.assertFalse(extractor.verify_cleanroom(self.dest, allowlist_path=studio)["valid"])
                    verdict = extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)
                    self.assertTrue(verdict["valid"], verdict["errors"])
                    self.assertEqual(verdict["summary"]["upstream_commit"], extractor.PINNED_COMMIT)
                    self.assertEqual(extractor.emit_sbom(self.dest, allowlist_path=self.allowlist), sbom)
                    out = self.root / f"approved-{embedded}.json"
                    for argv in (["verify", *args], ["sbom", *args, "--out", str(out)]):
                        with contextlib.redirect_stdout(io.StringIO()) as output:
                            self.assertEqual(extractor.main(argv), 0)
                            self.assertTrue(json.loads(output.getvalue())["valid"])
                    self.assertEqual(json.loads(out.read_text(encoding="utf-8")), sbom)
                    self.assertEqual(tree(self.dest), before)

    def test_output_cannot_supply_its_own_external_catalog(self):
        self.catalog["mit_files"].append("catalog.json")
        self.allowlist.write_text(json.dumps(self.catalog), encoding="utf-8")
        (self.source / "catalog.json").write_bytes(self.allowlist.read_bytes())
        self.extract()
        alias = self.root / "alias"
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(self.dest), str(alias))
        else:
            alias.symlink_to(self.dest, target_is_directory=True)
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        for path in (self.dest / "catalog.json", alias / "catalog.json"):
            with self.subTest(path=path):
                self.assertFalse(extractor.verify_cleanroom(self.dest, allowlist_path=path)["valid"])
                with self.assertRaises(ValueError):
                    extractor.emit_sbom(self.dest, allowlist_path=path)
        remote = Path("//example.invalid/share/catalog.json")
        with patch.object(Path, "resolve", side_effect=AssertionError("network lookup")), self.assertRaises(ValueError):
            extractor.load_allowlist(remote, dest=self.dest)

    def test_stage_cannot_replace_approved_catalog(self):
        make_manifest = extractor._manifest
        def substitute(root, commit, catalog, custom, stage=None):
            if stage is not None:
                catalog = dict(catalog, mit_files=[EXPORT])
            return make_manifest(root, commit, catalog, custom, stage)
        with patch.object(extractor, "_manifest", substitute), self.assertRaises(ValueError):
            self.extract()
        self.assertFalse(self.dest.exists())
        self.extract()
        self.assertTrue(extractor.verify_cleanroom(self.dest)["valid"])

    def test_archive_approval_is_bound_to_published_manifest(self):
        doc = self.extract()
        self.assertTrue(extractor.verify_cleanroom(self.dest)["valid"])
        self.assertFalse(Context().run(extractor.verify_cleanroom, self.dest)["valid"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(extractor.main(["verify", "--dest", str(self.dest)]), 1)
        with self.assertRaises(ValueError):
            Context().run(extractor.emit_sbom, self.dest)
        doc["custom_allowlist"]["schema_version"] = extractor.SCHEMA_VERSION
        self.manifest.write_text(json.dumps(doc), encoding="utf-8")
        self.allowlist.write_text(json.dumps(doc["custom_allowlist"]), encoding="utf-8")
        self.assertFalse(extractor.verify_cleanroom(self.dest)["valid"])
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])

    def test_pinned_requires_observed_head(self):
        for head in (None, "f" * 40):
            with self.subTest(head=head), patch.object(extractor, "_read_git_head", return_value=head):
                with self.assertRaisesRegex(ValueError, "commit"):
                    extractor.extract_cleanroom(self.source, self.dest, allowlist_path=self.allowlist)
                self.assertFalse(self.dest.exists())
        with patch.object(extractor, "_read_git_head", return_value=extractor.PINNED_COMMIT):
            doc = extractor.extract_cleanroom(self.source, self.dest, allowlist_path=self.allowlist)
        self.assertEqual(doc["upstream_commit"], extractor.PINNED_COMMIT)
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])

    def test_archive_does_not_claim_a_pin(self):
        self.dest.mkdir()
        doc = self.extract()
        self.assertIsNone(doc["upstream_commit"])
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        self.assertNotIn(extractor.PINNED_COMMIT[:12], self.sbom.read_text(encoding="utf-8"))
        out = self.root / "copy.json"
        extractor.emit_sbom(self.dest, out, allowlist_path=self.allowlist)
        self.assertEqual(out.read_bytes(), self.sbom.read_bytes())
        sibling = self.dest / "spdx3.sbom.json"
        extractor.emit_sbom(self.dest, sibling, allowlist_path=self.allowlist)
        self.assertEqual(sibling.read_bytes(), self.sbom.read_bytes())
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        actual = "a" * 40
        with patch.object(extractor, "_read_git_head", return_value=actual):
            self.assertEqual(self.extract()["upstream_commit"], actual)

    def test_unmanaged_and_overlapping_outputs_are_untouched(self):
        self.dest.mkdir()
        (self.dest / "unrelated").write_bytes(b"keep")
        before = tree(self.root)
        for path in (self.dest, self.source / "nested", self.source, self.root):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    self.extract(path)
                self.assertEqual(tree(self.root), before)

    def test_rejects_escaping_and_colliding_catalog_paths(self):
        outside = self.root / "outside"
        outside.write_bytes(b"keep")
        for rel in ("../outside", str(outside), "..\\outside", "LICENSE", extractor.MANIFEST_FILENAME,
                    extractor.SBOM_FILENAME, "src/hair-studio/export-terms.js"):
            with self.subTest(rel=rel):
                bad = dict(self.catalog, mit_files=["LICENSE", rel])
                self.allowlist.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.extract()
                self.assertEqual(outside.read_bytes(), b"keep")
                self.assertFalse(self.dest.exists())

    def test_replacement_checks_all_content_before_publish(self):
        self.extract()
        before = tree(self.dest)
        for bad in ("missing anchor", ANCHOR + "import '../epic/a.js'"):
            (self.source / EXPORT).write_text(bad, encoding="utf-8")
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.extract()
                self.assertEqual(tree(self.dest), before)
        (self.source / EXPORT).write_text(ANCHOR, encoding="utf-8")
        self.catalog["dir_prefixes"][0]["spdx_license"] = "GPL-3.0"
        self.allowlist.write_text(json.dumps(self.catalog), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.extract()
        self.assertEqual(tree(self.dest), before)

    def test_publish_failure_rolls_back_and_retry_replaces(self):
        self.extract()
        before = tree(self.dest)
        (self.source / "LICENSE").write_bytes(b"new")
        rename = Path.rename
        attempted = []
        def fail_install(path, target):
            if target == self.dest and not attempted:
                attempted.append(path)
                raise OSError("failed install")
            return rename(path, target)
        with patch.object(Path, "rename", fail_install), self.assertRaisesRegex(OSError, "failed install"):
            self.extract()
        self.assertTrue(attempted)
        self.assertEqual(tree(self.dest), before)
        self.extract()
        self.assertEqual((self.dest / "LICENSE").read_bytes(), b"new")
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])

    def test_replacement_rejects_unmanaged_additions(self):
        self.extract()
        for addition in ("sentinel", "empty"):
            extra = self.dest / addition
            if addition == "empty":
                extra.mkdir()
            else:
                extra.write_bytes(b"keep")
            before = tree(self.dest)
            with self.subTest(addition=addition):
                with self.assertRaises(ValueError):
                    self.extract()
                self.assertEqual(tree(self.dest), before)
            if extra.is_file():
                extra.unlink()

    def test_linked_output_cannot_replace_shared_files(self):
        self.extract()
        before = tree(self.dest)
        alias = self.root / "alias"
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(self.dest), str(alias))
        else:
            alias.symlink_to(self.dest, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.extract(alias)
        self.assertEqual(tree(self.dest), before)
        shared = self.root / "shared"
        shared.hardlink_to(self.dest / "LICENSE")
        with self.assertRaises(ValueError):
            self.extract()
        self.assertEqual(shared.read_bytes(), b"MIT\n")
        self.assertEqual(tree(self.dest), before)

    def test_arrival_during_staging_survives(self):
        self.extract()
        before = tree(self.dest)
        rename = Path.rename
        def add_file(path, target):
            if path == self.dest:
                (self.dest / "arrival").write_bytes(b"concurrent change")
            return rename(path, target)
        with patch.object(Path, "rename", add_file), self.assertRaises(ValueError):
            self.extract()
        self.assertEqual(tree(self.dest), {**before, Path("arrival"): b"concurrent change"})

    def test_invalid_stage_is_never_published(self):
        broken = {"@context": extractor.SPDX3_CONTEXT, "@graph": []}
        with patch.object(extractor, "build_spdx3_sbom", return_value=broken), self.assertRaises(ValueError):
            self.extract()
        self.assertFalse(self.dest.exists())
        self.extract()
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])

    def test_empty_and_malformed_metadata_fail_closed(self):
        self.dest.mkdir()
        self.sbom.write_text(json.dumps({"@context": extractor.SPDX3_CONTEXT, "@graph": []}), encoding="utf-8")
        for text in ("{}", '{"files":[]}', '{"files":[null]}', "null", "invalid"):
            self.manifest.write_text(text, encoding="utf-8")
            with self.subTest(text=text), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(extractor.main(["verify", "--dest", str(self.dest)]), 1)
                self.assertTrue(json.loads(output.getvalue())["errors"])

    def test_manifest_and_spdx_must_match_payload(self):
        doc = self.extract()
        graph = json.loads(self.sbom.read_text(encoding="utf-8"))
        before = tree(self.dest)
        for bad in (dict(doc, file_count=0), dict(doc, total_bytes=0), dict(doc, files=doc["files"] * 2),
                    dict(doc, upstream_commit="bad"), dict(doc, schema_version="invalid")):
            self.manifest.write_text(json.dumps(bad), encoding="utf-8")
            self.assertFalse(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        self.manifest.write_bytes(before[Path(self.manifest.name)])
        for bad in ([], graph["@graph"][:-1], [None]):
            self.sbom.write_text(json.dumps(dict(graph, **{"@graph": bad})), encoding="utf-8")
            self.assertFalse(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        self.sbom.write_bytes(before[Path(self.sbom.name)])
        self.assertTrue(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        (self.dest / "LICENSE").write_bytes(b"BAD\n")
        self.assertFalse(extractor.verify_cleanroom(self.dest, allowlist_path=self.allowlist)["valid"])
        with self.assertRaises(ValueError):
            self.extract()

    def test_rejects_rehashed_omissions_in_default_catalog(self):
        catalog = extractor.load_allowlist()
        for rel in [*catalog["mit_files"], *(item["path"] for item in catalog["apache_files"])]:
            path = self.source / rel
            path.parent.mkdir(exist_ok=True, parents=True)
            if not path.exists():
                path.write_bytes(b"payload")
        for item in catalog["dir_prefixes"]:
            path = self.source / item["prefix"] / "synthetic"
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b"fixture")
        with patch.object(extractor, "_read_git_head", return_value=extractor.PINNED_COMMIT):
            doc = extractor.extract_cleanroom(self.source, self.dest)
        self.assertTrue(extractor.verify_cleanroom(self.dest)["valid"])
        for rel in ("LICENSE", "src/hair-studio/export-terms.js", "humanoit-bridge/package.json"):
            path = self.dest / rel
            data = path.read_bytes()
            path.unlink()
            files = [item for item in doc["files"] if item["path"] != rel]
            bad = dict(doc, files=files, file_count=len(files), total_bytes=sum(item["bytes"] for item in files))
            self.manifest.write_text(json.dumps(bad), encoding="utf-8")
            self.sbom.write_text(json.dumps(extractor.build_spdx3_sbom(bad)), encoding="utf-8")
            with self.subTest(rel=rel):
                self.assertFalse(extractor.verify_cleanroom(self.dest)["valid"])
            path.write_bytes(data)

    def test_sbom_cannot_overwrite_another_file(self):
        self.extract()
        out = self.root / "unrelated"
        out.write_bytes(b"keep")
        for target in (out, self.manifest, self.dest / "LICENSE", self.dest / "other" / "payload"):
            before = tree(self.root)
            with self.subTest(target=target):
                with self.assertRaises((ValueError, FileExistsError)):
                    extractor.emit_sbom(self.dest, target, allowlist_path=self.allowlist)
                self.assertEqual(tree(self.root), before)

if __name__ == "__main__":
    unittest.main()
