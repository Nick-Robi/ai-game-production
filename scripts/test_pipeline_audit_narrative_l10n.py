from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import narrative_l10n_pipeline as api


import struct


class LocaleAudit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "en.json"
        self.file.write_text('{"name":"Hello {actor}"}')

    def test_stems(self):
        files = []
        for folder, data in [("a", "{}"), ("b", self.file.read_text())]:
            path = self.root / folder / "fr.json"
            path.parent.mkdir()
            path.write_text(data)
            files.append(str(path))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(api.main(["audit-l10n", str(self.file), files[1]]), 0)
            self.assertEqual(api.main(["audit-l10n", str(self.file), *files]), 1)

    def test_speed(self):
        rows = [dict(text="ok", duration_s=1)]
        for data in (rows, *({k: rows} for k in ("lines", "subtitles", "nodes", "entries"))):
            self.file.write_text(json.dumps(data))
            self.assertFalse(api.audit_kinsoku(self.file, max_cjk_cps=float("nan"))["valid"])
            self.assertTrue(api.audit_kinsoku(self.file)["valid"])

    def test_catalog(self):
        self.assertFalse(api.audit_l10n_catalogs({"a": "hello"}, {"fr": {"a": None}})["valid"])
        self.assertTrue(api.audit_l10n_catalogs({"a": "hello"}, {"fr": {"a": "bonjour"}})["valid"])

    def test_breaks(self):
        for separator in ("\r", "\n", "\u2028"):
            value = "x" + separator + "\u3002"
            self.assertFalse(api.audit_l10n_catalogs({"a": "x"}, {"ja": {"a": value}})["valid"])

    def test_sfnt(self):
        def font(length, offset):
            data = struct.pack(">IHHHH", 65536, 1, 0, 0, 0)
            data += struct.pack(">4sIII", b"name", 0, 28, length)
            data += struct.pack(">HHHHHHHHH", 0, 1, offset, 1, 0, 0, 1, 1, 0) + b"A"
            path = self.root / "font.ttf"
            path.write_bytes(data)
            return api.audit_font_rfn(path, reserved_names=["restricted"])["valid"]
        self.assertFalse(font(19, 1))
        self.assertFalse(font(6, 0))
        self.assertTrue(font(19, 18))
    def test_metadata(self):
        row = dict(id="n1", string_key="dlg.intro.npc.001", speaker="actor", speaker_gender="n",
                   sync_mode="wild_sync", text="Hi", duration_ms=1000, terminal=True)
        graph = dict(start="n1", nodes=[row])
        self.assertTrue(api.audit_dialogue_graph(graph)["valid"])
        self.assertFalse(api.audit_dialogue_graph(graph, max_cps=float("inf"))["valid"])
        row.update(speaker=None, speaker_gender=None, sync_mode=None)
        self.assertEqual(len(api.audit_dialogue_graph(graph)["errors"]), 3)

    def test_encoding(self):
        stream = io.BytesIO()
        output = io.TextIOWrapper(stream, encoding="cp1252")
        with contextlib.redirect_stdout(output):
            self.assertEqual(api.main(["pseudo-l10n", str(self.file), "--mode", "ar-XB"]), 0)
        output.flush()
        self.assertIn("{actor}", json.loads(stream.getvalue().decode("utf-8"))["name"])
