"""Exercise the installed gate against disposable local Git history."""

import hashlib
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
EXTRA = "src/legacy.py"
TEST = "tests/test_cache.py"
GITHUB = "noreply@github.com"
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
            HOME=str(home), USERPROFILE=str(home), TMP=str(home), TEMP=str(home), TMPDIR=str(home),
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
            GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
            GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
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
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, timeout=60).decode().strip()

    def commit(self, subject):
        self.git("add", "-A")
        self.git("commit", "-qm", subject)

    def write(self, path, source):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source + "\n", encoding="utf-8", newline="\n")

    def record(self, **changes):
        self.write(RECORD, json.dumps(evidence() | changes))

    def attest(self, source, **changes):
        self.write(TEST, source)
        proof = {
            "test": TEST,
            "command": "python -m unittest tests/test_cache.py",
            "failure": "The hard-coded cache path fails for any other account.",
            "success": "The cache now resolves inside the current home folder.",
            "mutation": "Restoring the hard-coded path fails the assertion again.",
            "sha256": hashlib.sha256(f"{source}\n".encode()).hexdigest(),
        }
        self.record(proof=proof, **changes)

    def merge(self, branch, into, subject="Merge pull request #1 from fixture/branch", committer=GITHUB, squash=False):
        self.git("switch", "-q", *(["--detach"] if into == "main" else []), into)
        env = self.env | {"GIT_COMMITTER_EMAIL": committer}
        steps = [["merge", "-q", "--squash", branch], ["commit", "-qm", subject]]
        for step in steps if squash else [["merge", "-q", "--no-ff", "-m", subject, branch]]:
            subprocess.run(["git", *step], cwd=self.repo, env=env, timeout=60, check=True, stdout=subprocess.DEVNULL)

    def start(self):
        self.commit("Initial cache implementation")
        self.git("branch", "-M", "main")
        self.git("branch", "staging")
        self.git("switch", "-qc", "first", "staging")
        self.write(APP, GOOD)

    def gate(self, *args, reject=False, base="HEAD", title=None):
        env = self.env.copy()
        if title is not None:
            event = self.repo.parent / "event.json"
            event.write_text(json.dumps({"pull_request": {"title": title}}), encoding="utf-8")
            env.update(GITHUB_EVENT_NAME="pull_request", GITHUB_EVENT_PATH=str(event))
        result = subprocess.run(
            [sys.executable, "-IB", "tools/rehab/verify_changes.py", "--base", base, *args],
            env=env, cwd=self.repo, capture_output=True, text=True, timeout=60,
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

    def test_release_accepts_evidence_of_merged_pull_requests(self):
        self.start()
        self.write(EXTRA, "value = 1")
        self.attest("assert cache", paths=[APP, EXTRA])
        self.commit("fix(cache): respect the current user")
        self.gate(base="staging")
        self.merge("first", "staging")
        self.git("switch", "-qc", "second")
        self.write(TEST, "assert cache.is_absolute()")
        (self.repo / EXTRA).unlink()
        self.commit("Extend the cache test and drop the legacy module")
        self.gate(base="staging")
        self.merge("second", "staging", "Merge pull request #2 from fixture/second")
        self.gate(base="main")
        self.merge("staging", "main", "Merge staging into main")
        self.gate(base="main")
        self.git("switch", "-q", "staging")
        self.attest("assert cache", paths=[APP, EXTRA], scope="Rewritten after the merge, so nobody checked it.")
        self.write(TEST, "assert cache.is_absolute()")
        self.commit("Rewrite merged evidence")
        self.assertIn("cache-location.json", self.gate(base="main", reject=True))

    def test_open_work_needs_current_evidence(self):
        self.start()
        self.attest("assert cache")
        self.commit("fix(cache): respect the current user")
        self.git("branch", "lead", "staging")
        self.merge("first", "lead", "Merge branch 'first' into lead", "fixture@example.invalid")
        self.gate(base="staging")
        self.write(TEST, "assert True")
        self.commit("Change the test after recording it")
        self.assertIn("stale test digest", self.gate(base="staging", reject=True))
        self.merge("lead", "staging", "Merge lead into staging")
        self.assertIn("stale test digest", self.gate(base="main", reject=True))

    def test_changed_source(self):
        self.write(APP, GOOD)
        self.commit("Initial portable cache")
        self.write(APP, BAD.replace('"', "'"))
        self.gate(reject=True)
        self.write(APP, f"# {BAD}\n{GOOD}")
        self.gate("--audit-defects")

    def _begin_merge(self, branch):
        result = subprocess.run(
            ["git", "merge", "--no-commit", "--no-ff", branch],
            cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=60,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)

    def _native_record(self, path, test_path, source, src_path, **changes):
        self.write(test_path, source)
        proof = {
            "test": test_path,
            "command": f"python -m unittest {test_path}",
            "failure": f"Failure observed before fixing {src_path}.",
            "success": f"Verification passed after fixing {src_path}.",
            "mutation": f"Reintroducing the fault in {src_path} fails {test_path}.",
            "sha256": hashlib.sha256(f"{source}\n".encode()).hexdigest(),
        }
        self.write(path, json.dumps(evidence() | {"paths": [src_path], "proof": proof} | changes))

    def _init_release(self):
        old_rec = ".rehab/defects/older-cache.json"
        self.write(APP, GOOD)
        self.write("src/old.py", "old = 1")
        self._native_record(old_rec, "tests/test_old.py", "assert True", "src/old.py", root_cause="Old path mismatch.")
        self.commit("Initial released state")
        self.git("branch", "-M", "main")
        self.git("branch", "staging")
        return old_rec

    def test_release_merge_reconciles_diverged_records(self):
        old_rec, both_rec = self._init_release(), ".rehab/defects/both-sides.json"
        self.write(old_rec, (self.repo / old_rec).read_text(encoding="utf-8").strip().replace("Old path mismatch.", "Main rewrote old."))
        self.write("src/both.py", "both = 1")
        self._native_record(both_rec, "tests/test_both.py", "assert 1 == 1", "src/both.py", root_cause="Both-side main version.")
        self.commit("Main promoted divergent records")
        main_base = self.git("rev-parse", "main")

        self.git("switch", "-qc", "pr1", "staging")
        self.write("src/both.py", "both = 2")
        self._native_record(both_rec, "tests/test_both.py", "assert 2 == 2", "src/both.py", root_cause="Both-side staging version.")
        self.commit("fix(both): add staging record")
        self.merge("pr1", "staging", "Merge pull request #1 from fixture/pr1")

        self.git("switch", "-qc", "pr2", "staging")
        self.write(EXTRA, "extra = 1")
        self.attest("assert cache", paths=[EXTRA])
        self.commit("fix(cache): add new staging record")
        self.merge("pr2", "staging", "Merge pull request #2 from fixture/pr2")

        self.git("switch", "-qc", "pr3", "staging")
        self.write(TEST, "assert cache.is_absolute()")
        self.write("tests/test_both.py", "assert 2 == 2 and True")
        self.commit("Extend tests after merge")
        self.merge("pr3", "staging", "Merge pull request #3 from fixture/pr3")

        self.git("switch", "-qc", "release", "main")
        self._begin_merge("staging")
        self.git("checkout", "staging", "--", old_rec, both_rec, "src/both.py", "tests/test_both.py")
        self.git("add", "-A")
        self.gate(base="main")

        for target in (old_rec, both_rec):
            original = (self.repo / target).read_bytes()
            (self.repo / target).write_bytes(original.replace(b'."', b'!"', 1))
            self.assertIn("is append-only", self.gate(base="main", reject=True))
            (self.repo / target).write_bytes(original)
        self.gate(base="main")

        self.commit("Merge staging into release")
        self.gate(base="main")
        self.merge("release", "main", "Merge pull request #4 from fixture/release")
        self.gate(base=main_base)

    def test_release_merge_rejects_tampering(self):
        old_rec = self._init_release()
        self.git("switch", "-qc", "feat", "main")
        self.write(old_rec, (self.repo / old_rec).read_text(encoding="utf-8").strip().replace("Old", "Feat"))
        self.commit("Hand-edit existing record")
        self.assertIn("is append-only", self.gate(base="main", reject=True))

        self.git("switch", "-qc", "local-stale", "main")
        self.write(EXTRA, "extra = 1")
        self.attest("assert cache", paths=[EXTRA])
        self.commit("fix(cache): local record")
        self.write(TEST, "assert False")
        self.commit("Outdate test locally")
        self.git("switch", "-qc", "merge-local-stale", "main")
        self._begin_merge("local-stale")
        self.assertIn("stale test digest", self.gate(base="main", reject=True))
        self.git("merge", "--abort")

        self.git("switch", "-q", "main")
        self.write(old_rec, (self.repo / old_rec).read_text(encoding="utf-8").strip().replace("Old", "Main"))
        self.commit("Main diverged")
        self.git("switch", "-q", "staging")
        self.write(old_rec, (self.repo / old_rec).read_text(encoding="utf-8").strip().replace("Old", "Forged"))
        self.commit("Direct unverified rewrite on staging")
        self.git("switch", "-qc", "unrelated", "staging")
        self.write("src/other.py", "other = 1")
        self.commit("Unrelated change")
        self.merge("unrelated", "staging", "Merge pull request #5 from fixture/unrelated")
        self.git("switch", "-qc", "merge-forged", "main")
        self._begin_merge("staging")
        self.git("checkout", "staging", "--", old_rec)
        self.git("add", "-A")
        self.assertIn("is append-only", self.gate(base="main", reject=True))
        self.commit("Merge forged staging")
        self.assertIn("is append-only", self.gate(base="main", reject=True))


if __name__ == "__main__":
    unittest.main()
