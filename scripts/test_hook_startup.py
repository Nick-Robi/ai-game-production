from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import sync_terminology, vocab_hook as hook
from scripts.test_vocabulary_performance import _all_signals

REFS = Path(".agents/skills/mm-terminology/references")
INDEX = REFS / "vocab_index.json"
TABLE = REFS / "vocab_hook.json"
LIGHTS = "Every streetlamp we add to the night city makes the game run slower"
GRAIN = "Give our horror game subtle moving cinema speckle so dark corridors don't look sterile"
UNRELATED = "The dusty clock stands beside a red umbrella"
PROBE = """
import json
import sys
from unittest.mock import patch

sys.path.insert(0, "scripts")
import vocab_hook as hook

with patch.object(hook, "match_prompt_fast", wraps=hook.match_prompt_fast) as match:
    code = hook.main()
index = match.call_args.args[1]
counts = {key: len(getattr(index[key], "loaded", index[key])) for key in ("entries", "context_rules")}
print(json.dumps([hook.vm._build_lookup.cache_info().misses, counts]))
sys.exit(code)
"""


def _exhaustive(prompt, index):
    with patch.object(hook.vm, "_signal_candidates", _all_signals):
        result = hook.vm.match_prompt(prompt, index, limit=5)
    return result["entries"], result["reference_packs_to_load"]


def _render(entries, packs, *, bundle=False):
    if not entries:
        return {}
    lines = ["Decoded game-dev concepts (owner audience: cannot-read-code):"]
    for entry in entries:
        roles = ", ".join(entry["roles"][:2])
        lines.append(f"- {entry['term']} [{roles}]: {entry['plain_english'][:110].rstrip()}")
    paths = [p.removeprefix(".agents/skills/") if bundle else p for p in packs]
    lines.append("Load on demand: " + ", ".join(paths))
    lines.append("Verify visually/playably and reply in 4-part plain English without unsolicited code dumps.")
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(lines)}}


class HookStartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = json.loads((ROOT / INDEX).read_bytes())

    def _fixture(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root / REFS).mkdir(parents=True)
        (root / INDEX).write_bytes((ROOT / INDEX).read_bytes())
        return root

    def _compare(self, prompt, root=ROOT, *, rebuilds=0, index=None):
        expected = _exhaustive(prompt, self.full if index is None else index)
        observed = []
        match = hook.match_prompt_fast

        def capture(query, data, *args, **kwargs):
            result = match(query, data, *args, **kwargs)
            observed.append((data, result))
            return result

        with (
            patch.object(hook.vm, "_build_lookup", wraps=hook.vm._build_lookup) as rebuild,
            patch.object(hook, "match_prompt_fast", capture),
        ):
            output = hook.build_hook_output(prompt, root)
        self.assertEqual(rebuild.call_count, rebuilds, "unexpected full lookup count")
        self.assertEqual(len(observed), 1)
        data, matches = observed[0]
        self.assertEqual(isinstance(data, hook.vm._PreparedIndex), rebuilds == 0)
        self.assertEqual(len(matches[0]), len(expected[0]), "ordered entry count differs from exhaustive scan")
        self.assertEqual(matches, expected, "ordered entries and reference packs differ from exhaustive scan")
        self.assertEqual(output, _render(*expected))

    def _cold_hook(self, root, prompt):
        proc = subprocess.run(
            [sys.executable, "-IB", "-c", PROBE], input=json.dumps({"prompt": prompt}).encode(),
            cwd=root, capture_output=True, timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        response, stats = map(json.loads, proc.stdout.splitlines())
        builds, counts = stats
        self.assertEqual(builds, 0, "cold hook rebuilt the full vocabulary lookup")
        for key in ("entries", "context_rules"):
            self.assertLess(counts[key], len(self.full[key]), key)
        return response

    def test_no_full_rebuild(self):
        for prompt in (LIGHTS, GRAIN, UNRELATED, "Qxzmbv thlpk jrkwo", "What is Coyote Time?"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self._cold_hook(ROOT, prompt), _render(*_exhaustive(prompt, self.full)))

    def test_hook_parity(self):
        from scripts.test_vocab_parity_and_quality import ADVERSARIAL_PARITY_PROMPTS

        prompts = [
            LIGHTS, GRAIN, UNRELATED, *ADVERSARIAL_PARITY_PROMPTS,
            "A jump cut before landing, then jump buffering on the next level",
            "I can\u2019t jump after running off the cliff",
            "Why does the Wi-Fi stutter in our co-op game?",
            "Jumping right after stepping off a cliff edge drops my input",
            "A room of floating lanterns lit by Forward+ and colour grading",
            "Item description: an amulet whose glow fades when its wearer lies.",
            "The curtains were drawn as the hero stepped into the moonlight.",
            "A list of Deferred Rendering in my game",
            "\u017fpreadsheet of Deferred Rendering in my game",
            "UV \u0131ndex of Deferred Rendering in my game",
            "Please make thi\u017f better",
            "Skinned meshes \u2014 \u96ea \U0001f3ae \tGPU instancing\nand motion blur",
        ]
        for row in self.full["entries"][::43]:
            prompts.extend((f"What does {row['term']} mean?", f"Can we fix {row['signals'][-1]} in the game?"))
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                if prompt.strip():
                    self._compare(prompt)
                else:
                    self.assertEqual(hook.build_hook_output(prompt, ROOT), {})

    def test_stale_index_fallback(self):
        root = self._fixture()
        (root / TABLE).write_bytes((ROOT / TABLE).read_bytes())
        row = next(e for e in self.full["entries"] if e["term"] == "Film Grain")
        description = json.dumps(row["plain_english"], ensure_ascii=False).encode()
        canonical = (root / INDEX).read_bytes()
        edited = canonical.replace(description, description[:4].swapcase() + description[4:], 1)
        self.assertNotEqual(edited, canonical)
        self.assertEqual(len(edited), len(canonical))
        (root / INDEX).write_bytes(edited)
        self._compare(row["term"], root, rebuilds=1, index=json.loads(edited))

    def test_missing_or_corrupt_table_fallback(self):
        root = self._fixture()
        table = (ROOT / TABLE).read_bytes()
        corrupt = table.replace(b"Film Grain", b"Film Grail", 1)
        self.assertNotEqual(corrupt, table)
        version = json.loads(table)["version"]
        wrong_version = table.replace(f'"version":{version}'.encode(), b'"version":-1', 1)
        self.assertNotEqual(wrong_version, table)
        for name, data in (
            ("missing", None), ("truncated", table[:120]), ("binary", b"\xff"),
            ("wrong shape", b"[]"), ("wrong version", wrong_version), ("changed lookup", corrupt),
        ):
            with self.subTest(table=name):
                if data is not None:
                    (root / TABLE).write_bytes(data)
                self._compare("Film Grain", root, rebuilds=1)

    def test_checksummed_table_fallback(self):
        root = self._fixture()
        source = (root / INDEX).read_bytes().replace(b"\r\n", b"\n")
        table = (ROOT / TABLE).read_bytes().replace(b"\r\n", b"\n")
        header, body = table.split(b"\n", 1)
        self.assertEqual(header, hook._table_header(source, body))
        (root / TABLE).write_bytes(table)
        sensor = "Add sensor noise in our game"
        phrase = "Add film grain in our game"
        for prompt in (GRAIN, sensor, phrase):
            self._compare(prompt, root)
        valid = json.loads(table)
        term = "Film Grain"
        pos = valid["lookup"]["by_term"][term]
        spans = valid["blocks"]["entries"]
        start, end = spans[pos]
        for prompt, keys, fault in (
            (GRAIN, ("by_lemma",), None),
            (GRAIN, ("by_lemma", "speckle"), {}),
            (GRAIN, ("by_lemma", "speckle"), []),
            (sensor, ("lookup", "by_form", "sensor"), {}),
            (sensor, ("lookup", "by_form", "sensor"), []),
            (sensor, ("lookup", "by_form", "sensor"), [[1, -1]]),
            (phrase, ("lookup", "phrases", "film"), {}),
            (phrase, ("lookup", "phrases", "film"), []),
            (phrase, ("lookup", "phrases", "film"), [-1]),
            (GRAIN, ("blocks",), []),
            (term, ("lookup", "by_norm"), None),
            (term, ("lookup", "by_norm", "film grain"), None),
            (term, ("lookup", "by_norm", "film grain"), pos + 1),
            (GRAIN, ("lookup", "by_term", term), len(spans)),
            (GRAIN, ("lookup", "by_term", term), pos + 1),
            (term, ("blocks", "entries", pos), None),
            (term, ("blocks", "entries", pos), [start, end - 1]),
            (term, ("blocks", "entries", pos), spans[pos + 1]),
        ):
            with self.subTest(keys=keys, fault=fault):
                data = json.loads(b"{" + body)
                target = data
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = fault
                modified = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode()[1:] + b"\n"
                (root / TABLE).write_bytes(hook._table_header(source, modified) + b"\n" + modified)
                self._compare(prompt, root, rebuilds=1)

    def test_sync_repairs_table_bytes(self):
        root = self._fixture()
        vocab = "studio/vocabulary"
        shutil.copytree(ROOT / vocab, root / vocab)
        self.assertTrue(sync_terminology.sync_all(root)["in_sync"])
        path = root / TABLE
        expected = (ROOT / TABLE).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(path.read_bytes(), expected)
        for kind, data, drift in (
            ("binary", b"\xff", True),
            ("bare CR", expected.replace(b"\n", b"\r"), True),
            ("LF", expected, False),
            ("CRLF", expected.replace(b"\n", b"\r\n"), False),
        ):
            with self.subTest(kind=kind):
                path.write_bytes(data)
                check = sync_terminology.sync_all(root, check_only=True)
                self.assertEqual(check["written_files"], [])
                self.assertEqual(path.read_bytes(), data)
                self.assertEqual(check["in_sync"], not drift)
                self.assertEqual(check["drifted_files"], [TABLE.as_posix()] if drift else [])
                self._compare(GRAIN, root, rebuilds=int(drift))
                if drift:
                    repair = sync_terminology.sync_all(root)
                    self.assertEqual(repair["written_files"], [TABLE.as_posix()])
                    self.assertEqual(path.read_bytes(), expected)
                    self.assertTrue(sync_terminology.sync_all(root, check_only=True)["in_sync"])
                    self._compare(GRAIN, root)

    def test_retrieval_public_function_count(self):
        module = "scripts/vocab_retrieval.py"
        tree = ast.parse((ROOT / module).read_bytes())
        functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        public = [fn.name for fn in functions if not fn.name.startswith("_")]
        wiki = (ROOT / "wiki/SCRIPTS_AND_FUNCTIONS.md").read_text(encoding="utf-8")
        row = next(line for line in wiki.splitlines() if line.startswith(f"| [`{module}`]"))
        self.assertEqual(int(row.split("|")[5]), len(public), public)

    def test_lf_and_crlf(self):
        root = self._fixture()
        for index_eol in (b"\n", b"\r\n"):
            for table_eol in (b"\n", b"\r\n"):
                with self.subTest(index_eol=index_eol, table_eol=table_eol):
                    for path, eol in ((INDEX, index_eol), (TABLE, table_eol)):
                        data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
                        (root / path).write_bytes(data.replace(b"\n", eol))
                    self._compare(LIGHTS, root)

    def test_export_uses_accelerator(self):
        bundle = Path(self.enterContext(TemporaryDirectory())) / "bundle"
        export = sync_terminology.export_bundle(ROOT, bundle)
        self.assertIn("mm-terminology/references/vocab_hook.json", export["files"])
        before = set(bundle.rglob("*"))
        expected = _render(*_exhaustive(LIGHTS, self.full), bundle=True)
        self.assertEqual(self._cold_hook(bundle, LIGHTS), expected)
        private = "sample-private-347"
        payload = json.dumps({"prompt": (LIGHTS + " " + private).ljust(8192)}).encode().ljust(65536)
        oversized = json.dumps({"prompt": LIGHTS.ljust(8193)}).encode()
        for event, valid in ((payload, True), (payload + b" ", False), (oversized, False), (b'{"prompt":', False)):
            with self.subTest(size=len(event)):
                proc = subprocess.run(
                    [sys.executable, "-IB", "scripts/vocab_hook.py"], input=event,
                    cwd=bundle, capture_output=True, timeout=15,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, b"")
                self.assertNotIn(private.encode(), proc.stdout)
                self.assertEqual(json.loads(proc.stdout), expected if valid else {})
        self.assertEqual(set(bundle.rglob("*")), before)
        self.assertEqual(list(bundle.rglob("*.pyc")), [])


if __name__ == "__main__":
    unittest.main()
