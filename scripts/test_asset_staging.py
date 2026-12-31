#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import asset_staging as astg


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = astg.main(argv)
    return rc, buf.getvalue()


def _make_zip(path: Path, entries: list[tuple[str, bytes, int | None]]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            if mode is not None:
                info.external_attr = mode << 16
            zf.writestr(info, data)


class AssetStagingTests(unittest.TestCase):
    def test_audit_gitignore_dvc_detects_star_vs_qmark_star(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "game/artifacts/vaults").mkdir(parents=True)
            (root / "game/artifacts/vaults/pack.dvc").write_text("outs:\n- path: pack\n", encoding="utf-8")
            (root / ".gitignore").write_text(
                "game/artifacts/vaults/*\n!game/artifacts/vaults/*.dvc\n",
                encoding="utf-8",
            )
            bad = astg.audit_gitignore_dvc(root)
            self.assertEqual(bad["verdict"], "FAIL")
            self.assertEqual(len(bad["findings"]), 1)
            self.assertEqual(bad["findings"][0]["recommended"], "game/artifacts/vaults/?*")

            (root / ".gitignore").write_text(
                "game/artifacts/vaults/?*\n!game/artifacts/vaults/*.dvc\n",
                encoding="utf-8",
            )
            good = astg.audit_gitignore_dvc(root)
            self.assertEqual(good["verdict"], "PASS")
            self.assertEqual(good["findings"], [])

    def test_screen_staging_blocks_scratch_unsafe_ext_big_json_and_bulk_png(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            clean = root / "clean"
            clean.mkdir()
            (clean / "hero.glb").write_bytes(b"glTF" + b"\x00" * 32)
            (clean / "meta.json").write_text('{"ok": true}\n', encoding="utf-8")
            self.assertEqual(astg.screen_staging(clean)["verdict"], "PASS")

            for bad_dir in ("superseded_v1", "scratch", "_tmp", "raw_sweeps", "ab_losers", "rejected", "iter_03", "trial_2"):
                d = root / "scratch_case" / bad_dir
                d.mkdir(parents=True)
                (d / "mesh.glb").write_bytes(b"x")
            res_dir = astg.screen_staging(root / "scratch_case")
            self.assertEqual(res_dir["verdict"], "FAIL")
            self.assertEqual(len(res_dir["violations"]), 8)

            ext_dir = root / "ext_case"
            ext_dir.mkdir()
            for ext in (".pkl", ".ckpt", ".pt", ".pth", ".bin", ".blend1", ".tmp", ".bak"):
                (ext_dir / f"bad{ext}").write_bytes(b"123")
            res_ext = astg.screen_staging(ext_dir)
            self.assertEqual(res_ext["verdict"], "FAIL")
            self.assertEqual(len(res_ext["violations"]), 8)

            json_dir = root / "json_case"
            json_dir.mkdir()
            (json_dir / "huge.json").write_bytes(b"{" + b" " * 1024 + b"}")
            res_json = astg.screen_staging(json_dir, max_json_bytes=512)
            self.assertEqual(res_json["verdict"], "FAIL")
            self.assertEqual(res_json["violations"][0]["rule"], "oversized_debug_json")

            png_dir = root / "png_case"
            png_dir.mkdir()
            payload_6m = b"\x89PNG" + b"\x00" * (6 * 1024 * 1024)
            for i in range(20):
                (png_dir / f"frame_{i:02d}.png").write_bytes(payload_6m)
            res_png = astg.screen_staging(png_dir)
            self.assertEqual(res_png["verdict"], "FAIL")
            self.assertTrue(any("Bulk uncompressed 4K PNG dump" in e for e in res_png["errors"]))
            res_png_ok = astg.screen_staging(png_dir, allow_locked_4k_refs=True)
            self.assertEqual(res_png_ok["verdict"], "PASS")

    def test_stage_atomic_rejects_zip_traversal_symlink_and_casefold_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "game/assets/staged"
            manifest = root / "game/assets/manifest.json"

            trav_zip = root / "trav.zip"
            _make_zip(trav_zip, [("../escape.txt", b"bad", None)])
            with self.assertRaisesRegex(ValueError, "Unsafe ZIP member path"):
                astg.stage_atomic_publish([trav_zip], dest, manifest, project_root=root)

            res_zip = root / "reserved.zip"
            _make_zip(res_zip, [("sub/CON.txt", b"bad", None)])
            with self.assertRaisesRegex(ValueError, "Unsafe ZIP member path"):
                astg.stage_atomic_publish([res_zip], dest, manifest, project_root=root)

            sym_zip = root / "sym.zip"
            _make_zip(sym_zip, [("link.txt", b"/etc/passwd", stat.S_IFLNK | 0o777)])
            with self.assertRaisesRegex(ValueError, "ZIP symlink member rejected"):
                astg.stage_atomic_publish([sym_zip], dest, manifest, project_root=root)

            coll_zip = root / "coll.zip"
            _make_zip(coll_zip, [("Tex/Hero.png", b"a", None), ("tex/hero.png", b"b", None)])
            with self.assertRaisesRegex(ValueError, "Casefold or path collision"):
                astg.stage_atomic_publish([coll_zip], dest, manifest, project_root=root)

    def test_stage_atomic_rolls_back_assets_if_manifest_replace_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "staged/pack"
            manifest = root / "staged/manifest.json"
            v1_src = root / "inputs/v1/mesh.glb"
            v2_src = root / "inputs/v2/mesh.glb"
            v1_src.parent.mkdir(parents=True)
            v2_src.parent.mkdir(parents=True)
            v1_src.write_bytes(b"version-1-mesh")
            v2_src.write_bytes(b"version-2-mesh-longer")

            first = astg.stage_atomic_publish(
                [v1_src], dest, manifest, project_root=root, asset_id="hero_01", provider="local", engine="godot"
            )
            self.assertEqual(first["verdict"], "PASS")
            self.assertEqual((dest / "mesh.glb").read_bytes(), b"version-1-mesh")

            def _boom(src: Path, dst: Path) -> None:
                raise OSError("simulated disk full on manifest replace")

            with self.assertRaises(OSError):
                astg.stage_atomic_publish(
                    [v2_src], dest, manifest, project_root=root, asset_id="hero_01", provider="local", engine="godot",
                    replace_fn=_boom,
                )
            self.assertEqual((dest / "mesh.glb").read_bytes(), b"version-1-mesh")

            (dest / "mesh.glb").write_bytes(b"hand-edited")
            with self.assertRaisesRegex(ValueError, "Refusing to overwrite unowned or modified file"):
                astg.stage_atomic_publish(
                    [v2_src], dest, manifest, project_root=root, asset_id="hero_01", provider="local", engine="godot"
                )

    def test_cli_subcommands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in/tile.png"
            src.parent.mkdir(parents=True)
            src.write_bytes(b"png-bytes")
            rc_st, out_st = _run_cli([
                "stage-atomic", "--source", str(src), "--dest-dir", str(root / "out"),
                "--manifest", str(root / "manifest.json"), "--project-root", str(root),
            ])
            self.assertEqual(rc_st, 0)
            self.assertEqual(json.loads(out_st)["verdict"], "PASS")

            rc_sc, out_sc = _run_cli(["screen-staging", str(root / "out")])
            self.assertEqual(rc_sc, 0)
            self.assertEqual(json.loads(out_sc)["verdict"], "PASS")

            rc_gi, out_gi = _run_cli(["audit-gitignore-dvc", "--repo-root", str(root)])
            self.assertEqual(rc_gi, 0)
            self.assertEqual(json.loads(out_gi)["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
