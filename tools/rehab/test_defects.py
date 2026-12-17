"""Exercise the installed gate against disposable local Git history."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE if (HERE / "verify_changes.py").is_file() else HERE.parent / "linters"
RULE = "tools/rehab/rules/root-hf-cache.json"
RECORD = ".rehab/defects/cache-location.json"
APP = "src/cache.py"
BAD = 'cache = Path("/root/.cache/huggingface")'
GOOD = "cache = Path.home() / '.cache' / 'huggingface'"


def evidence():
    return {
        "root_cause": "The cache initializer assumed every process ran as the root user.",
        "prevention": "Reject direct calls constructing the root Hugging Face cache path.",
        "scope": "All tracked and nonignored Python sources using the cache initializer.",
        "found": 1,
        "fixed": 1,
        "paths": [APP],
        "exceptions": [],
        "proof": {"rule": "root-hf-cache", "path": APP, "bad": BAD, "good": GOOD},
    }


class Repository(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = home / "repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT"}}
        self.env.update(
            HOME=str(home),
            USERPROFILE=str(home),
            TMP=str(home),
            TEMP=str(home),
            TMPDIR=str(home),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ATTR_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="",
            GIT_TERMINAL_PROMPT="0",
            GIT_NO_LAZY_FETCH="1",
            GIT_AUTHOR_NAME="Fixture",
            GIT_AUTHOR_EMAIL="fixture@example.invalid",
            GIT_COMMITTER_NAME="Fixture",
            GIT_COMMITTER_EMAIL="fixture@example.invalid",
        )
        self.git("init", "-q", "--template=")
        target = self.repo / "tools/rehab"
        (target / "rules").mkdir(parents=True)
        for name in ("verify_changes.py", "defect_guard.py", "defect_rules.py", "rules/root-hf-cache.json"):
            shutil.copyfile(SOURCE / name, target / name)
        self.write(".gitignore", "ignored/")
        self.write("ignored/cache.py", BAD)
        self.write(APP, BAD)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, timeout=15).decode().strip()

    def commit(self, subject):
        self.git("add", "-A")
        self.git("commit", "-qm", subject)

    def write(self, path, source):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source + "\n", encoding="utf-8", newline="\n")

    def record(self, **changes):
        self.write(RECORD, json.dumps(evidence() | changes))

    def gate(self, *args, reject=False, base="HEAD", title=None):
        env = self.env.copy()
        if title is not None:
            event = self.repo.parent / "event.json"
            event.write_text(json.dumps({"pull_request": {"title": title}}), encoding="utf-8")
            env.update(GITHUB_EVENT_NAME="pull_request", GITHUB_EVENT_PATH=str(event))
        result = subprocess.run(
            [sys.executable, "-IB", "tools/rehab/verify_changes.py", "--base", base, *args],
            env=env,
            cwd=self.repo,
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = result.stdout + result.stderr
        self.assertNotIn("Traceback (most recent call last)", output)
        self.assertEqual(result.returncode, int(reject), output)
        return output


class DefectControls(Repository):
    def test_fix_and_proof(self):
        self.commit("Initial cache implementation")
        self.write(APP, GOOD)
        self.gate()
        self.gate("--fix", reject=True)
        self.gate(title="fix(cache): respect the current user", reject=True)
        self.commit("fix(cache): respect the current user")
        self.gate(base="HEAD~1", reject=True)
        self.record(fixed=2)
        self.gate(base="HEAD~1", reject=True)
        self.record()
        self.commit("Document the cache regression")
        for _ in range(2):
            self.gate("--fix", base="HEAD~2")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_full_scan(self):
        self.write("src/other.py", BAD)
        self.commit("Initial cache implementations")
        self.write(APP, GOOD)
        self.gate()
        self.gate("--audit-defects", reject=True)
        self.record()
        self.gate("--fix", reject=True)
        self.write("src/other.py", GOOD)
        self.record(paths=[APP, "src/other.py"], found=2, fixed=2)
        self.gate("--fix")

    def test_changed_source(self):
        self.write(APP, GOOD)
        self.commit("Initial portable cache")
        self.write(APP, BAD.replace('"', "'"))
        self.gate(reject=True)
        self.write(APP, f"# {BAD}\n{GOOD}")
        self.gate("--audit-defects")


if __name__ == "__main__":
    unittest.main()
