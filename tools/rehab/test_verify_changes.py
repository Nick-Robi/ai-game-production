import hashlib
import importlib.util
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("verify_changes", HERE / "verify_changes.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
WORKFLOW = HERE.parents[1] / ".github/workflows/verify-changes.yml"
DIGEST = "500f34f1122415f223cd1e9ffca8702672d9c459230ca86e35654794f3f36f89"


class GateTests(unittest.TestCase):
    def test_mutations(self):
        cases = [
            ("hello.py", b"raise RuntimeError()", b"def broken("),
            ("foo.json", b'{"a":1}', b'{"a":1,"a":2}'),
            ("foo.json", b"[]", b"[NaN]"),
            ("foo.json", b"[]", b"["),
            ("foo.toml", b"a=1", b"a="),
            ("README.md", b"ok", b"<<<<<<< HEAD"),
            ("AGENTS.md", b"A\n" * 120, b"A\n" * 121),
        ]
        for name, original, mutation in cases:
            with self.subTest(name=name, mutation=mutation[:12]):
                gate.check_content(name, original)
                with self.assertRaises((SyntaxError, ValueError)):
                    gate.check_content(name, mutation)
                gate.check_content(name, original)

    def test_ratchet(self):
        old = {"version": 1, "fingerprints": ["x"], "line_caps": {"p": 5}}
        better = dict(old, fingerprints=[], line_caps={"p": 4})
        for change in [{"fingerprints": ["y"]}, {"line_caps": {"p": 6}}, {"line_caps": {"q": 1}}]:
            gate.check_ratchet(better, old)
            with self.assertRaises(ValueError):
                gate.check_ratchet(dict(old, **change), old)
            gate.check_ratchet(better, old)

    def test_explicit_base_and_untracked(self):
        commit = "a" * 40
        output = [b"", b"", commit.encode(), b"x y.py\0", b"", b"committed.json\0"]
        with patch.object(gate, "git", side_effect=output) as run:
            self.assertEqual(gate.changed(commit), (commit, {"x y.py", "committed.json"}))
            self.assertIn(commit, run.call_args_list[2].args[-1])
            for call in run.call_args_list[-2:]:
                self.assertIn(commit, call.args)

    def test_missing_base(self):
        error = subprocess.CalledProcessError(128, "git")
        with (
            patch.object(gate, "git", side_effect=[b"", b"", error]),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            gate.changed("missing")

    def test_initial_push(self):
        with (
            patch.dict(os.environ, GITHUB_EVENT_NAME="push"),
            patch.object(gate, "git", side_effect=[b"", b"", b"", b"first.py\0"]),
        ):
            self.assertEqual(gate.changed("0" * 40), (None, {"first.py"}))

    def test_workflow(self):
        if not WORKFLOW.exists() and not os.getenv("GITHUB_ACTIONS"):
            self.skipTest("Local installation without GitHub Actions")
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), DIGEST)
        for token in ("pull_request:", "push:", '--base "$BASE"', "verify_changes.py"):
            modified = source.replace(token, "")
            self.assertNotEqual(hashlib.sha256(modified.encode()).hexdigest(), DIGEST)


if __name__ == "__main__":
    unittest.main()
