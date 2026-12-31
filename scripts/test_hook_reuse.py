from collections import Counter
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import vocab_hook as hook
from scripts.test_hook_startup import GRAIN, INDEX, LIGHTS, ROOT, TABLE, UNRELATED, _exhaustive, _render


CONFLICT = "my game fast trails objects"
RANKING = ("retrieval_config", "retrieval_idf", "retrieval_avg")


class HookReuseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / INDEX).read_bytes().replace(b"\r\n", b"\n")
        cls.table = (ROOT / TABLE).read_bytes().replace(b"\r\n", b"\n")
        cls.full = json.loads(cls.source)

    def setUp(self):
        hook._render_index.cache_clear()
        self.addCleanup(hook._render_index.cache_clear)

    def _fixture(self, references=INDEX.parent):
        root = Path(self.enterContext(TemporaryDirectory()))
        directory = root / references
        directory.mkdir(parents=True)
        (directory / INDEX.name).write_bytes(self.source)
        (directory / TABLE.name).write_bytes(self.table)
        return root

    def _count_decodes(self):
        counts = Counter()
        loads = json.loads

        def count(raw):
            data = loads(raw)
            if isinstance(data, dict):
                for key in ("blocks", "schema_version"):
                    if key in data:
                        counts[key] += 1
                for key in RANKING:
                    if key in data or data == self.full[key]:
                        counts[key] += 1
            return data

        self.enterContext(patch.object(json, "loads", count))
        return counts

    def test_repeat_decode(self):
        expected = {prompt: _render(*_exhaustive(prompt, self.full)) for prompt in (LIGHTS, GRAIN, UNRELATED)}
        counts = self._count_decodes()
        with patch.object(hook, "_read_bytes", wraps=hook._read_bytes) as read:
            for prompt in (*expected, LIGHTS):
                output = hook.build_hook_output(prompt, ROOT)
                self.assertEqual(output, expected[prompt])
                output.clear()
        self.assertEqual(counts["blocks"], 1)
        self.assertEqual(counts["schema_version"], 1)
        paths = [Path(call.args[0]).relative_to(ROOT) for call in read.call_args_list]
        self.assertEqual(paths, [INDEX, TABLE] * 4)

    def test_rank_data_on_demand(self):
        retrieval = hook.vm.vr
        with patch.object(retrieval, "rerank_context_hits", wraps=retrieval.rerank_context_hits) as rank:
            ranked = _exhaustive(CONFLICT, self.full)
        self.assertGreater(len({tag for _, tag in rank.call_args.args[1]}), 1)
        unranked = _exhaustive(CONFLICT, {**self.full, "retrieval_idf": {}})
        self.assertNotEqual([r["term"] for r in ranked[0]], [r["term"] for r in unranked[0]])
        normal = _render(*_exhaustive(LIGHTS, self.full))
        counts = self._count_decodes()
        self.assertEqual(hook.build_hook_output(LIGHTS, ROOT), normal)
        for key in RANKING:
            self.assertEqual(counts[key], 0, key)
        for _ in range(2):
            self.assertEqual(hook.build_hook_output(CONFLICT, ROOT), _render(*ranked))
            for key in RANKING:
                self.assertEqual(counts[key], 1, key)

    def test_reuse_across_roots_resolves_packs_each_time(self):
        entries, packs = _exhaustive(LIGHTS, self.full)
        references = Path("mm-terminology/references")
        bundle = self._fixture(references)
        for pack in packs:
            (bundle / references / Path(pack).name).touch()
        counts = self._count_decodes()
        self.assertEqual(hook.build_hook_output(LIGHTS, ROOT), _render(entries, packs))
        self.assertEqual(hook.build_hook_output(LIGHTS, bundle), _render(entries, packs, bundle=True))
        for pack in packs:
            (bundle / pack).parent.mkdir(parents=True, exist_ok=True)
            (bundle / pack).touch()
        self.assertEqual(hook.build_hook_output(LIGHTS, bundle), _render(entries, packs))
        self.assertEqual(counts["blocks"], 1)

    def test_mutable_load_is_independent(self):
        expected = _render(*_exhaustive(GRAIN, self.full))
        self.assertEqual(hook.build_hook_output(GRAIN, ROOT), expected)
        first = hook._load_index(ROOT)
        first["retrieval_config"]["stopwords"].clear()
        row = next(row for row in first["entries"] if row["term"] == "Film Grain")
        row["plain_english"] = "poison marker"
        self.assertEqual(hook._load_index(ROOT), self.full)
        self.assertEqual(hook.build_hook_output(GRAIN, ROOT), expected)
        prepared, _ = hook._load_index_with_path(ROOT, accelerated=True)
        pos = prepared.lookup.by_term["Film Grain"]
        prepared["entries"][pos]["plain_english"] = "poison marker"
        fresh, _ = hook._load_index_with_path(ROOT, accelerated=True)
        self.assertEqual(fresh["entries"][pos], self.full["entries"][pos])
        self.assertEqual(hook.build_hook_output(GRAIN, ROOT), expected)

    def _edit(self, path, content):
        before = path.stat()
        self.assertNotEqual(path.read_bytes(), content)
        path.write_bytes(content)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(path.stat().st_size, before.st_size)
        self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)

    def _resign(self, source):
        body = self.table.partition(b"\n")[2]
        return hook._table_header(source, body) + b"\n" + body

    def _check_output(self, root, expected, rebuilds):
        with patch.object(hook.vm, "_build_lookup", wraps=hook.vm._build_lookup) as build:
            self.assertEqual(hook.build_hook_output("Film Grain", root), expected)
        self.assertEqual(build.call_count, rebuilds)

    def test_same_size_edits_with_restored_timestamps(self):
        root = self._fixture()
        original = _render(*_exhaustive("Film Grain", self.full))
        row = next(entry for entry in self.full["entries"] if entry["term"] == "Film Grain")
        raw = json.dumps(row["plain_english"], ensure_ascii=False).encode()
        source = self.source.replace(raw, raw[:5].swapcase() + raw[5:], 1)
        edited = _render(*_exhaustive("Film Grain", json.loads(source)))
        self.assertNotEqual(edited, original)
        self._check_output(root, original, 0)
        self._edit(root / INDEX, source)
        self._check_output(root, edited, 1)
        self._edit(root / TABLE, self._resign(source))
        self._check_output(root, edited, 0)
        self._edit(root / TABLE, self.table)
        self._check_output(root, edited, 1)
        self._edit(root / INDEX, self.source)
        self._check_output(root, original, 0)
        self._edit(root / TABLE, self.table.replace(b"Film Grain", b"Film Grail", 1))
        self._check_output(root, original, 1)
        (root / TABLE).unlink()
        self._check_output(root, original, 1)
        (root / TABLE).write_bytes(self._resign(source))
        self._check_output(root, original, 1)
        self._edit(root / TABLE, self.table)
        self._check_output(root, original, 0)
        (root / INDEX).unlink()
        self.assertEqual(hook.build_hook_output("Film Grain", root), {})

    def test_single_snapshot_eviction(self):
        root = self._fixture()
        expected = _render(*_exhaustive("Film Grain", self.full))
        alternate = self.table.replace(b'\n"blocks"', b'\n "blocks"', 1)
        body = alternate.partition(b"\n")[2]
        alternate = hook._table_header(self.source, body) + b"\n" + body
        self.assertNotEqual(alternate, self.table)
        counts = self._count_decodes()
        for table in (self.table, alternate, self.table):
            (root / TABLE).write_bytes(table)
            self._check_output(root, expected, 0)
        self.assertEqual(counts["blocks"], 3)
        self.assertEqual(hook._render_index.cache_info().currsize, 1)

    def test_unknown_layout_falls_back(self):
        root = self._fixture()
        expected = _render(*_exhaustive("Film Grain", self.full))
        source = self.source.replace(b'\n  "retrieval_idf": ', b'\n   "retrieval_idf":', 1)
        self._edit(root / INDEX, source)
        self._edit(root / TABLE, self._resign(source))
        self._check_output(root, expected, 1)


if __name__ == "__main__":
    unittest.main()
