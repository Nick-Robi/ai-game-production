import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / ".agents/skills/design-taste-frontend/scripts/gate.mjs"
URL = "http://localhost:5173/"
PAGE = "<main>Fixture</main>"

CHECKERS = """
import cp from 'node:child_process';
import { EventEmitter } from 'node:events';
import fs from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import path from 'node:path';
import { PassThrough } from 'node:stream';

const data = JSON.parse(fs.readFileSync('input.fixture', 'utf8'));
const log = args => fs.appendFileSync('calls.fixture', JSON.stringify(args) + '\\n');
const remove = fs.rmSync;
fs.rmSync = (file, options) => {
  if (options?.recursive) return fs.appendFileSync('profiles.fixture', JSON.stringify(['recursive', file]) + '\\n');
  return remove(file, options);
};
cp.spawnSync = (exe, [script, file]) => {
  if (exe !== process.execPath || path.basename(script) !== 'copy-lint.mjs') throw Error('unexpected child');
  log(['copy', fs.readFileSync(file, 'utf8')]);
  return {status: 0, stdout: JSON.stringify({files: [{findings: []}]})};
};
cp.spawn = (exe, [script, ...args]) => {
  if (exe !== process.execPath) throw Error('unexpected child');
  const c = Object.assign(new EventEmitter(), {stdin: new PassThrough(), stdout: new PassThrough(),
    stderr: new PassThrough(), unref() {}});
  if (script === '-e') {
    fs.appendFileSync('profiles.fixture', JSON.stringify(['watchdog', args.length, args[0].includes('rmSync')]) + '\\n');
    return c;
  }
  const name = path.basename(script);
  const opt = flag => args[args.indexOf(flag) + 1];
  const base = opt('--profile');
  fs.appendFileSync('profiles.fixture', JSON.stringify([name, base, fs.existsSync(base)]) + '\\n');
  let report, code;
  if (name === 'consistency.mjs') {
    const out = opt('--out');
    log(['consistency', args[0], opt('--widths'), out]);
    fs.mkdirSync(out, {recursive: true});
    report = {page: args[0], out, ...data.consistency};
    if (data.rendered) fs.writeFileSync(path.join(out, 'rendered.html'), data.rendered);
    if (data.transport === 'file') fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report));
    if (data.transport !== 'stdout') report = null;
    code = data.consistencyExit;
  } else if (name === 'check.mjs') {
    log(['layout', opt('--url'), opt('--sizes')]);
    report = data.layout;
    code = data.layoutExit;
  } else throw Error('unexpected checker');
  queueMicrotask(() => {
    c.stdout.end(report ? JSON.stringify(report) : '');
    c.emit('close', code);
  });
  return c;
};
syncBuiltinESMExports();
"""


def reports():
    return {
        "consistency": {
            "widths": [
                {"width": 1440, "height": 900, "screens": 2, "findings": []},
                {"width": 390, "height": 844, "screens": 3, "findings": []},
            ],
            "narrow": {"width": 320, "height": 640, "errors": [], "findings": []},
            "sweep": {"widths": [1280, 1152, 1024, 896, 768], "errors": [], "findings": []},
            "counts": {"FAIL": 0, "WARN": 0},
            "notChecked": ["hover-spill", "loop-pause"],
        },
        "layout": [
            {"size": "1440x900", "vw": 1440, "vh": 900, "findings": []},
            {"size": "390x844", "vw": 390, "vh": 844, "findings": []},
        ],
        "consistencyExit": 0,
        "layoutExit": 0,
        "transport": "stdout",
        "rendered": PAGE,
    }


class StudioGate(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.gate = self.root / "scripts/gate.mjs"
        self.gate.parent.mkdir()
        shutil.copyfile(GATE, self.gate)
        self.preload = self.root / "checkers.mjs"
        self.preload.write_text(CHECKERS, encoding="utf-8")
        self.project = self.root / "site"
        self.dot = self.project / ".taste-skill"
        self.dot.mkdir(parents=True)
        self.index = self.project / "index.html"
        self.index.write_text(PAGE, encoding="utf-8")
        self.marker = self.dot / "build.json"
        self.marker.write_text(json.dumps({"start": "test-build", "page": None}), encoding="utf-8")
        self.data = reports()

    def gate_run(self, *args, code=0, verdict=None):
        (self.project / "input.fixture").write_text(json.dumps(self.data), encoding="utf-8")
        log = self.project / "calls.fixture"
        log.write_text("", encoding="utf-8")
        result = subprocess.run(
            ["node", "--import", self.preload.as_uri(), self.gate, *args],
            input="{}",
            text=True,
            capture_output=True,
            cwd=self.project,
            env={**os.environ, "NODE_OPTIONS": "", "TASTE_SKILL_TMP": str(self.root)},
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        self.calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if verdict:
            self.assertTrue(result.stdout.splitlines()[-1].startswith(f"GATE: {verdict}"), result.stdout)
        return result.stdout

    def state(self):
        return json.loads((self.dot / "gate.json").read_text(encoding="utf-8"))

    def test_profile_base_is_left_to_the_checkers(self):
        base = self.root / "profiles"
        self.gate_run("--profile", base, verdict="PASS")
        profiles = (self.project / "profiles.fixture").read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            [json.loads(line) for line in profiles],
            [
                ["consistency.mjs", str(base), False],
                ["watchdog", 2, False],
                ["check.mjs", str(base), False],
                ["watchdog", 2, False],
            ],
        )
        self.assertFalse(base.exists())

    def test_missing_armed_file_and_later_creation(self):
        self.gate_run("--start", "landing.html")
        self.assertEqual(json.loads(self.marker.read_text(encoding="utf-8"))["page"], "landing.html")
        self.gate_run(code=3, verdict="SETUP")
        self.assertEqual(self.calls, [])
        landing = self.project / "landing.html"
        landing.write_text(PAGE, encoding="utf-8")
        self.gate_run(verdict="PASS")
        self.assertEqual(self.calls[0][1], str(landing))

    def test_explicit_missing_path_beats_saved_url(self):
        self.gate_run("--start", URL)
        self.gate_run("missing.html", "--quick", code=3, verdict="SETUP")
        self.assertEqual(self.calls, [])
        self.gate_run("missing.html", code=3, verdict="SETUP")
        self.assertEqual(self.calls, [])

    def test_directory_requires_its_own_index(self):
        folder = self.project / "dist"
        folder.mkdir()
        self.gate_run("--start", "dist")
        self.gate_run(code=3, verdict="SETUP")
        self.assertEqual(self.calls, [])
        (folder / "index.html").write_text(PAGE, encoding="utf-8")
        self.gate_run(verdict="PASS")
        self.assertEqual(self.calls[0][1], str(folder / "index.html"))

    def test_unnamed_page_discovery_and_fresh_file_report(self):
        page = self.index.rename(self.project / "only.html")
        self.data["transport"] = "file"
        self.gate_run(verdict="PASS")
        self.assertEqual(self.calls[0][:3], ["consistency", str(page), "1440,390"])
        self.assertEqual(self.calls[1], ["layout", str(page), "1440x900,390x844"])
        self.assertEqual(self.calls[2], ["copy", PAGE])

    def test_stale_files_cannot_substitute_for_this_run(self):
        old = self.dot / "gate/consistency"
        old.mkdir(parents=True)
        report = old / "report.json"
        previous = json.dumps(dict(self.data["consistency"], page=str(self.index), out=str(old)))
        report.write_text(previous, encoding="utf-8")
        rendered = old / "rendered.html"
        rendered.write_text("existing", encoding="utf-8")
        self.data["transport"] = "missing"
        self.gate_run(code=2, verdict="ERROR")
        self.assertEqual(report.read_text(encoding="utf-8"), previous)
        self.assertEqual(rendered.read_text(encoding="utf-8"), "existing")
        self.assertNotEqual(self.calls[0][3], str(old))

    def test_shell_needs_its_own_rendered_copy(self):
        self.index.write_text('<div id="app"></div>', encoding="utf-8")
        self.data["rendered"] = None
        old = self.dot / "gate/consistency"
        old.mkdir(parents=True)
        (old / "rendered.html").write_text(PAGE, encoding="utf-8")
        self.gate_run(code=2, verdict="ERROR")
        self.assertEqual([call[0] for call in self.calls], ["consistency", "layout"])
        self.data["rendered"] = PAGE
        self.gate_run(verdict="PASS")
        self.assertEqual(self.calls[2], ["copy", PAGE])

    def test_incomplete_or_inconsistent_reports(self):
        cases = [
            ("consistency", {"widths": []}),
            ("consistency", {"page": "elsewhere.html"}),
            ("consistency", {"out": "old"}),
            ("consistency", {"notCheckedAt": [390]}),
            ("consistency", {"counts": {"FAIL": 1, "WARN": 0}}),
            ("consistency.widths.1", {"width": 1440, "height": 900}),
            ("consistency.widths.1", {"height": 800}),
            ("consistency.widths.1", {"failed": True}),
            ("consistency.widths.1", {"screens": 0}),
            ("consistency.widths.1", {"findings": [{"check": "bad", "sev": "other"}]}),
            ("consistency.narrow", {"width": 360}),
            ("consistency.narrow", {"errors": ["did not walk"]}),
            ("consistency.sweep", {"failed": True}),
            ("consistency.sweep", {"errors": ["896: first screen did not load"]}),
            ("consistency.sweep", {"errors": None}),
            ("consistency.sweep", {"widths": []}),
            ("layout.1", {"size": "1440x900", "vw": 1440, "vh": 900}),
            ("layout.1", {"size": "390x800"}),
            ("layout.1", {"vh": 800}),
            ("layout.1", {"findings": None}),
            ("", {"layout": []}),
            ("", {"consistencyExit": 1}),
            ("", {"consistencyExit": 7}),
            ("", {"layoutExit": 1}),
            ("", {"layoutExit": 7}),
        ]
        for location, patch in cases:
            with self.subTest(location=location, patch=patch):
                self.data = reports()
                obj = self.data
                for part in location.split(".") if location else ():
                    obj = obj[int(part) if part.isdecimal() else part]
                obj.update(patch)
                self.marker.write_text(json.dumps({"start": str((location, patch))}), encoding="utf-8")
                self.gate_run(code=2, verdict="ERROR")
                self.assertTrue(self.marker.is_file())
                checker = (
                    "check.mjs"
                    if "layout" in location or any(k.startswith("layout") for k in patch)
                    else "consistency.mjs"
                )
                self.assertTrue(self.state()["found"]["crashed"][0].startswith(checker))

    def test_held_warning_still_blocks_a_clean_exit(self):
        self.data["consistency"]["widths"][0]["findings"] = [{"check": "hero-enter", "sev": "WARN"}]
        self.data["consistency"]["counts"]["WARN"] = 1
        self.gate_run(code=1, verdict="FAIL 1")
        self.assertEqual(self.state()["open"][0]["check"], "hero-enter")
        self.assertFalse(self.state()["found"]["crashed"])

    def test_quick_still_checks_both_consistency_widths(self):
        self.data["layout"].pop()
        self.gate_run("--quick", verdict="QUICK 0")
        self.assertEqual(self.calls[0][2], "1440,390")
        self.assertEqual(self.calls[1][2], "1440x900")
        self.data["consistency"]["widths"].pop()
        self.gate_run("--quick", code=2)
        self.assertTrue(self.marker.is_file())

    def test_findings_are_valid_reports_and_static_results_are_reused(self):
        self.data["consistency"]["narrow"]["findings"] = [{"check": "tap-size", "sev": "FAIL", "width": 320}]
        self.data["consistency"]["counts"]["FAIL"] = 1
        self.data["consistencyExit"] = 1
        self.data["layout"][0]["findings"] = [{"rule": "spill", "where": "main"}]
        self.data["layoutExit"] = 1
        self.gate_run(verdict="FAIL 2", code=1)
        self.assertFalse(self.state()["found"]["crashed"])
        self.gate_run(verdict="FAIL 2", code=1)
        self.assertEqual(self.calls, [])
        self.assertTrue(self.state()["history"][-1]["reused"])
        self.index.write_text("<main>Changed</main>", encoding="utf-8")
        self.data = reports()
        self.gate_run(verdict="PASS")
        self.assertFalse(self.state()["history"][-1]["reused"])

    def test_same_url_rechecks_changed_server_content(self):
        self.data["layout"][0]["findings"] = [{"rule": "spill", "where": "main"}]
        self.data["layoutExit"] = 1
        self.gate_run(URL, verdict="FAIL 1", code=1)
        first = self.calls[0][3]
        self.data = reports()
        self.data["rendered"] = "<main>Changed at origin</main>"
        self.gate_run(verdict="PASS")
        self.assertNotEqual(first, self.calls[0][3])
        self.assertEqual(self.calls[2], ["copy", self.data["rendered"]])
        self.assertFalse(self.state()["history"][-1]["reused"])

    def test_unverified_static_cache_is_rechecked_without_spending_a_round(self):
        self.data["layout"][0]["findings"] = [{"rule": "spill", "where": "main"}]
        self.data["layoutExit"] = 1
        self.gate_run(verdict="FAIL 1", code=1)
        legacy = self.state()
        legacy.pop("reportVersion", None)
        (self.dot / "gate.json").write_text(json.dumps(legacy), encoding="utf-8")
        self.gate_run(verdict="FAIL 1", code=1)
        self.assertEqual(len(self.calls), 3)
        self.assertFalse(self.state()["history"][-1]["reused"])
        self.assertEqual(self.state()["round"], 1)

    def test_static_cache_from_before_sweep_validation_is_rechecked(self):
        self.data["layout"][0]["findings"] = [{"rule": "spill", "where": "main"}]
        self.data["layoutExit"] = 1
        self.gate_run(verdict="FAIL 1", code=1)
        legacy = self.state()
        legacy["reportVersion"] = 1
        (self.dot / "gate.json").write_text(json.dumps(legacy), encoding="utf-8")
        self.data = reports()
        self.data["consistency"]["sweep"]["errors"] = ["896: first screen did not load"]
        self.gate_run(code=2, verdict="ERROR")
        self.assertFalse(self.state()["history"][-1]["reused"])

    def test_same_url_recovers_after_two_errors(self):
        self.data["consistencyExit"] = 2
        self.gate_run(URL, code=2, verdict="ERROR")
        self.gate_run(code=2, verdict="ERROR")
        self.data = reports()
        self.gate_run(verdict="PASS")
        self.assertFalse(self.state()["history"][-1]["reused"])


if __name__ == "__main__":
    unittest.main()
