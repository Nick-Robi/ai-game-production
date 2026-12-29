from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import asset_pipeline as api


import hashlib
import zipfile


class AssetAudit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.options = dict(project_root=self.root, engine="godot", asset_type="model", asset_id="tree")
        self.local = dict(self.options, spdx_license="CC0-1.0", author="Tester", source_url="local://tree")

    def test_license(self):
        repos = [{"name": "a", "license": None}, {"name": "b", "license": {"spdx_id": "CC0-1.0"}}]
        with patch.object(api, "http_get_json", side_effect=[repos, repos[0]]), patch.object(api, "download_file") as get:
            self.assertEqual([r.spdx_license for r in api.search_kenney_github("")], ["UNKNOWN", "CC0-1.0"])
            with self.assertRaises(ValueError):
                api.fetch_kenney_github_asset("a", project_root=self.root, engine="godot")
            get.assert_not_called()

    def test_destinations(self):
        archive = self.root / "pack.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("red/a.png", b"red")
            zf.writestr("blue/a.png", b"blue")
        files = [self.root / "a.glb", self.root / "b.glb"]
        for f in files:
            f.write_bytes(f.name.encode())
        stage, rows = api.copy_quarantined_to_engine([archive, *files], provider="local", rename_primary=True, **self.options)
        self.assertEqual(len({r["path"] for r in rows}), 4)
        self.assertEqual((stage / "red/a.png").read_bytes(), b"red")
        for row in rows:
            self.assertEqual(hashlib.sha256((self.root / row["path"]).read_bytes()).hexdigest(), row["sha256"])
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("first.png", b"first")
            zf.writestr("../escape.png", b"bad")
        with self.assertRaises(ValueError):
            api.copy_quarantined_to_engine([archive], provider="local", **self.options)
        self.assertFalse((stage / "first.png").exists())

    def test_strict_rig(self):
        pack = self.root / "source"
        pack.mkdir()
        for name in ("a.glb", "b.glb"):
            (pack / name).write_bytes(b"fake")
        good = {"is_gltf": True, "rig_validation": {"valid": True}}
        bad = {"is_gltf": True, "rig_validation": {"valid": False, "errors": ["joint"]}}
        archive = self.root / "models.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for path in sorted(pack.iterdir()):
                zf.writestr(path.name, path.read_bytes())
        for source in (pack, archive):
            with self.subTest(source=source.name), patch.object(api.akr, "inspect_3d_asset", side_effect=[good, bad, good]):
                with patch.object(api, "copy_quarantined_to_engine", side_effect=AssertionError("staged invalid pack")):
                    with self.assertRaisesRegex(ValueError, "Strict rig validation"):
                        api.ingest_local_asset(source, strict_rig=True, **self.local)
            self.assertFalse((self.root / "game").exists())
            self.assertFalse((self.root / "assets_quarantine").exists())

    def test_reimport(self):
        f = self.root / "sample.png"
        f.write_bytes(b"old")
        api.ingest_local_asset(f, **self.local)
        api.copy_asset("tree", project_root=self.root, engine="unity")
        f.write_bytes(b"new")
        entry = api.ingest_local_asset(f, **self.local)
        self.assertEqual(len(entry["derived_outputs"]), 2)
        self.assertFalse(api.verify_manifest(self.root))
        api.copy_asset("tree", project_root=self.root, engine="unity")
        self.assertFalse(api.verify_manifest(self.root))

    def test_digests(self):
        f = self.root / "sample.png"
        f.write_bytes(b"file")
        entry = api.ingest_local_asset(f, **self.local)
        self.assertFalse(api.verify_manifest(self.root))
        entry["raw_sha256"] = entry["license_snapshot_sha256"] = "x"
        del entry["derived_outputs"][0]["sha256"]
        api.save_manifest_and_notices(self.root, {"assets": [entry]})
        self.assertGreaterEqual(len(api.verify_manifest(self.root)), 3)

    def test_notices(self):
        f = self.root / "sample.png"
        f.write_bytes(b"file")
        api.ingest_local_asset(f, **dict(self.local, spdx_license="CC-BY-4.0"))
        self.assertFalse(api.verify_manifest(self.root))
        notices = api.manifest_paths(self.root)[1]
        notices.write_text(notices.read_text().replace("(tree)", "(tree_large)"))
        self.assertTrue(any("attribution block" in e for e in api.verify_manifest(self.root)))

    def test_copy_root(self):
        f = self.root / "assets_quarantine/polyhaven/chair/textures/a.png"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"file")
        entry = dict(asset_id="polyhaven:chair", provider="polyhaven", spdx_license="CC0-1.0",
                     quarantine_files=[f.relative_to(self.root).as_posix()], raw_sha256=api.sha256_file(f))
        api.save_manifest_and_notices(self.root, {"assets": [entry]})
        api.copy_asset(entry["asset_id"], project_root=self.root, engine="unity")
        self.assertEqual(len(list(self.root.glob("game/**/textures/a.png"))), 1)

    def test_prefix(self):
        with patch.object(api, "http_get_json", side_effect=RuntimeError) as fetch:
            for value in ("chair", "polyhaven:chair"):
                with self.assertRaises(RuntimeError):
                    api.fetch_polyhaven_asset(value, project_root=self.root, engine="godot")
                self.assertTrue(fetch.call_args.args[0].endswith("/info/chair"))

    def test_helpers(self):
        self.assertFalse(api.is_blocked_ai_generator(None))
        self.assertTrue(api.is_blocked_ai_generator("F5-TTS"))
        for size in (0, 1, 1048577):
            data = b"x" * size
            f = self.root / "chunk"
            f.write_bytes(data)
            self.assertEqual(api.sha256_file(f), hashlib.sha256(data).hexdigest())
        compile(api.BLENDER_CONVERT_SCRIPT, "convert", "exec")
