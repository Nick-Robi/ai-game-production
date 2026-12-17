import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from materialize import RESOURCES, materialize


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target = self.root / "prototype"

    def test_offline(self):
        target = materialize(self.target)
        hashes = {p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in target.rglob("*") if p.is_file()}
        expected = json.loads((RESOURCES / "manifest.json").read_bytes())["files"]
        self.assertEqual(hashes, expected)
        self.assertEqual(len(hashes), 78)
        self.assertEqual(sum(name.endswith(".meta") for name in hashes), 28)
        weights = "unity/Assets/NedoCloth/Resources/nedo_weights_v1.bytes"
        info = json.loads(subprocess.check_output(
            [sys.executable, "-B", "tools/convert_nedo_weights.py", "--verify", weights], cwd=target
        ))
        self.assertEqual((info["param_count"], info["flags"]), (113574, 1))
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tools/tests"],
                       cwd=target, check=True)

    def test_missing_or_altered(self):
        copy = self.root / "copy"
        shutil.copytree(RESOURCES, copy)
        for name in ("manifest.json", "nedo.zip", "LICENSE", "NOTICE"):
            with self.subTest(name=name):
                path = copy / name
                original = path.read_bytes()
                path.unlink()
                with self.assertRaises(FileNotFoundError):
                    materialize(self.target, copy)
                path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
                with self.assertRaises(ValueError):
                    materialize(self.target, copy)
                self.assertFalse(self.target.exists())
                path.write_bytes(original)

    def test_no_overwrite_or_shipping(self):
        self.target.mkdir()
        with self.assertRaises(FileExistsError):
            materialize(self.target)
        self.assertFalse(list(self.target.iterdir()))
        for part in ("Game", "product", "Assets"):
            with self.assertRaises(ValueError):
                materialize(self.root / part)
            self.assertFalse((self.root / part).exists())

    def test_replaced_archive_and_manifest(self):
        copy = self.root / "copy"
        shutil.copytree(RESOURCES, copy)
        archive = copy / "nedo.zip"
        archive.write_bytes(archive.read_bytes().replace(b"LICENSE", b"../evil"))
        path = copy / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["archive_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Manifest digest"):
            materialize(self.target, copy)
        self.assertFalse(self.target.exists())
        self.assertFalse((self.root / "evil").exists())


if __name__ == "__main__":
    unittest.main()
