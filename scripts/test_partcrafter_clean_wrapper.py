from __future__ import annotations

from contextlib import nullcontext, redirect_stdout
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zlib

from scripts import partcrafter_clean_wrapper as pcw


def _make_png(path: Path, width: int, height: int, *, color_type: int = 6) -> None:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    bpp = 4 if color_type == 6 else 3
    raw = b"".join(b"\x00" + (b"\x80" * (width * bpp)) for _ in range(height))
    path.write_bytes(pcw.PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _populate_clean_weights(weights_dir: Path) -> None:
    for rel in pcw.REQUIRED_WEIGHT_FILES:
        target = weights_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"safetensors-stub")


class PartCrafterCleanWrapperTests(unittest.TestCase):
    def test_blocks_forbidden_cli_flags_and_repos(self) -> None:
        for flag in ("--rmbg", "--part_suggest", "--style_transfer", "--part_provider=gemini", "--style_model=gemini"):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = pcw.main(["preflight", "--input-image", "a.png", "--num-parts", "4", "--weights-dir", "w", flag])
            self.assertEqual(rc, 2)
            self.assertIn("Blocked flag", buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rgba = root / "chair.png"
            _make_png(rgba, 64, 64, color_type=6)
            weights = root / "weights"
            _populate_clean_weights(weights)
            for bad_repo in ("wgsxm/PartCrafter-Scene", "briaai/RMBG-1.4", "evil/model"):
                res = pcw.preflight_check(input_image=rgba, num_parts=4, weights_dir=weights, repo_id=bad_repo, require_weights=True)
                self.assertFalse(res["valid"])
                self.assertTrue(any("Blocked repo_id" in e for e in res["errors"]))

    def test_preflight_enforces_rgba_matting_zero_pickle_and_outside_game(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rgba = root / "prop_rgba.png"
            rgb = root / "prop_rgb.png"
            _make_png(rgba, 64, 64, color_type=6)
            _make_png(rgb, 64, 64, color_type=2)
            weights = root / "staging/weights"
            out_dir = root / "staging/out"
            _populate_clean_weights(weights)

            ok = pcw.preflight_check(input_image=rgba, num_parts=4, weights_dir=weights, output_dir=out_dir, require_weights=True)
            self.assertTrue(ok["valid"], ok["errors"])

            bad_rgb = pcw.preflight_check(input_image=rgb, num_parts=4, weights_dir=weights, require_weights=True)
            self.assertFalse(bad_rgb["valid"])
            self.assertTrue(any("alpha channel" in e for e in bad_rgb["errors"]))
            ok_rgb = pcw.preflight_check(input_image=rgb, num_parts=4, weights_dir=weights, require_weights=True, allow_opaque_rgb=True)
            self.assertTrue(ok_rgb["valid"], ok_rgb["errors"])

            bad_parts = pcw.preflight_check(input_image=rgba, num_parts=0, weights_dir=weights, require_weights=True)
            self.assertFalse(bad_parts["valid"])
            bad_game = pcw.preflight_check(input_image=rgba, num_parts=4, weights_dir=weights, output_dir=root / "game/raw", require_weights=True)
            self.assertFalse(bad_game["valid"])
            self.assertTrue(any("outside game/" in e for e in bad_game["errors"]))

            (weights / "model.pth").write_bytes(b"pickle")
            (weights / "RMBG-1.4").mkdir()
            (weights / "RMBG-1.4/config.json").write_text("{}", encoding="utf-8")
            bad_w = pcw.preflight_check(input_image=rgba, num_parts=4, weights_dir=weights, require_weights=True)
            self.assertFalse(bad_w["valid"])
            joined = "\n".join(bad_w["errors"])
            self.assertIn("Zero-pickle", joined)
            self.assertIn("BRIA RMBG", joined)

    def test_download_weights_enforces_safetensors_only_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            weights = root / "staging/weights"
            captured: dict[str, object] = {}

            def fake_snapshot(**kwargs):
                captured.update(kwargs)
                _populate_clean_weights(Path(kwargs["local_dir"]))

            fake_hf = types.SimpleNamespace(snapshot_download=fake_snapshot)
            with patch.dict(sys.modules, {"huggingface_hub": fake_hf}):
                res = pcw.download_weights(weights)
            self.assertTrue(res["valid"])
            self.assertRegex(str(captured.get("revision")), r"^[0-9a-f]{40}$")
            self.assertEqual(res["revision"], captured["revision"])
            self.assertEqual(captured["repo_id"], "wgsxm/PartCrafter")
            self.assertEqual(captured["allow_patterns"], ["*.json", "*.safetensors"])
            self.assertIn("*.pth", captured["ignore_patterns"])
            self.assertIn("*RMBG*", captured["ignore_patterns"])

            with self.assertRaises(ValueError):
                pcw.download_weights(weights, repo_id="wgsxm/PartCrafter-Scene")

            override = "a" * 40
            with patch.dict(sys.modules, {"huggingface_hub": fake_hf}), redirect_stdout(io.StringIO()):
                cli = ["download-weights", "--weights-dir", str(weights)]
                self.assertEqual(pcw.main(cli), 0)
                self.assertEqual(captured["revision"], res["revision"])
                self.assertEqual(pcw.main([*cli, "--revision", override]), 0)
            self.assertEqual(captured["revision"], override)

    def test_project_root_never_exempts_another_game_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            studio = Path(tmp) / "game/studio"
            for blocked in (
                studio / "game/raw", studio / "projects/other/game/raw",
                Path(tmp) / "other/game/raw", Path(tmp) / "other/GAME./raw",
            ):
                self.assertTrue(pcw.is_inside_game_tree(blocked, project_root=studio), blocked)
            for allowed in (studio / "staging/raw", studio / "gameplay/raw"):
                self.assertFalse(pcw.is_inside_game_tree(allowed, project_root=studio), allowed)
            sibling = Path(tmp) / "studio"
            self.assertFalse(pcw.is_inside_game_tree(Path(tmp) / "staging/raw", project_root=sibling))

    def test_run_partcrafter_invokes_pipeline_directly_without_briarmbg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "ext/PartCrafter"
            (repo / "src/pipelines").mkdir(parents=True)
            (repo / "src/pipelines/pipeline_partcrafter.py").write_text("", encoding="utf-8")
            weights = root / "ext/weights"
            _populate_clean_weights(weights)
            rgba = root / "ext/prop.png"
            _make_png(rgba, 64, 64, color_type=6)
            out_dir = root / "ext/out"

            class FakeMesh:
                def export(self, path: str) -> None:
                    Path(path).write_bytes(b"glTF-stub")

            call_log: dict[str, object] = {}

            class FakePipeline:
                device = "cpu"

                @classmethod
                def from_pretrained(cls, path: str, **kwargs):
                    call_log["from_pretrained_kwargs"] = kwargs
                    return cls()

                def to(self, device: str, dtype: object):
                    return self

                def __call__(self, **kwargs):
                    call_log["call_kwargs"] = kwargs
                    return types.SimpleNamespace(meshes=[FakeMesh() for _ in range(kwargs["attention_kwargs"]["num_parts"])])

            class FakeGen:
                def __init__(self, device: str = "cpu") -> None:
                    self.device = device

                def manual_seed(self, seed: int):
                    return self

            class FakeImg:
                mode = "RGBA"
                size = (64, 64)
                info: dict[str, object] = {}

                def convert(self, mode: str):
                    return self

            fake_pil_image = types.SimpleNamespace(
                open=lambda p: FakeImg(),
                new=lambda mode, size, color: FakeImg(),
                alpha_composite=lambda a, b: FakeImg(),
            )
            fake_mods = {
                "torch": types.SimpleNamespace(float16="f16", manual_seed=lambda s: None, Generator=FakeGen, no_grad=lambda: nullcontext()),
                "trimesh": types.SimpleNamespace(Trimesh=lambda **kw: FakeMesh()),
                "PIL": types.SimpleNamespace(Image=fake_pil_image),
                "PIL.Image": fake_pil_image,
                "src": types.ModuleType("src"),
                "src.pipelines": types.ModuleType("src.pipelines"),
                "src.pipelines.pipeline_partcrafter": types.SimpleNamespace(PartCrafterPipeline=FakePipeline),
                "src.utils": types.ModuleType("src.utils"),
                "src.utils.data_utils": types.SimpleNamespace(get_colored_mesh_composition=lambda meshes: FakeMesh()),
            }
            with patch.dict(sys.modules, fake_mods):
                receipt = pcw.run_partcrafter(
                    partcrafter_repo=repo,
                    weights_dir=weights,
                    input_image=rgba,
                    output_dir=out_dir,
                    num_parts=3,
                    seed=7,
                    device="cpu",
                    allow_unpinned_repo=True,
                )
            self.assertEqual(call_log["from_pretrained_kwargs"], {"use_safetensors": True})
            self.assertEqual(call_log["call_kwargs"]["attention_kwargs"], {"num_parts": 3})
            self.assertFalse(receipt["rmbg_used"])
            self.assertFalse(receipt["bria_rmbg_imported"])
            self.assertFalse(receipt["part_suggest_used"])
            self.assertFalse(receipt["style_transfer_used"])
            self.assertEqual(receipt["matting_source"], "caller_prematted_rgba")
            self.assertEqual(len(receipt["weight_sha256s"]), 3)
            self.assertEqual(len(receipt["parts"]), 3)
            self.assertTrue((out_dir / "object.glb").is_file())
            self.assertTrue((out_dir / "part_02.glb").is_file())
            self.assertTrue((out_dir / "partcrafter_receipt.json").is_file())

            with patch.dict(sys.modules, {"src.models.briarmbg": types.ModuleType("src.models.briarmbg")}):
                with self.assertRaisesRegex(RuntimeError, "briarmbg"):
                    pcw.assert_no_forbidden_modules()

    def test_hardened_windows_game_dot_allowlist_revision_crc_and_commit_pin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rgba = root / "ok.png"
            _make_png(rgba, 64, 64, color_type=6)
            weights = root / "staging/weights"
            _populate_clean_weights(weights)

            dot_game = pcw.preflight_check(
                input_image=rgba, num_parts=2, weights_dir=weights,
                output_dir=root / "fresh/game./raw", require_weights=True,
            )
            self.assertFalse(dot_game["valid"])
            self.assertTrue(any("outside game/" in e for e in dot_game["errors"]))

            (weights / "extra.npy").write_bytes(b"numpy")
            (weights / "extra.joblib").write_bytes(b"joblib")
            bad_ext = pcw.scan_weights_dir(weights, require_weights=True)
            self.assertTrue(any("extra.npy" in e for e in bad_ext))
            self.assertTrue(any("extra.joblib" in e for e in bad_ext))
            (weights / "extra.npy").unlink()
            (weights / "extra.joblib").unlink()

            with self.assertRaisesRegex(ValueError, "40-character"):
                pcw.download_weights(weights, revision="refs/pr/1")

            bad_crc = root / "bad_crc.png"
            raw = bytearray(rgba.read_bytes())
            raw[28] ^= 0xFF
            bad_crc.write_bytes(bytes(raw))
            self.assertFalse(pcw.inspect_png_alpha(bad_crc)["valid"])

            no_idat = root / "no_idat.png"
            ihdr = struct.pack(">IIBBBBB", 64, 64, 8, 6, 0, 0, 0)
            c_ihdr = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
            c_iend = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
            no_idat.write_bytes(pcw.PNG_SIG + c_ihdr + c_iend)
            self.assertFalse(pcw.inspect_png_alpha(no_idat)["valid"])

            fake_repo = root / "ext/PartCrafter"
            (fake_repo / "src/pipelines").mkdir(parents=True)
            (fake_repo / "src/pipelines/pipeline_partcrafter.py").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pinned commit"):
                pcw.run_partcrafter(
                    partcrafter_repo=fake_repo, weights_dir=weights, input_image=rgba,
                    output_dir=root / "ext/out", num_parts=2, device="cpu",
                )


if __name__ == "__main__":
    unittest.main()
