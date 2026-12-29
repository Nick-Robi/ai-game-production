import errno
import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/skill-creator"


def load_tool(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ViewerStartup(unittest.TestCase):
    def check_port(self, requested, bound, busy=False):
        workspace = Path(self.enterContext(TemporaryDirectory()))
        (workspace / "run/outputs").mkdir(parents=True)
        server = Mock(server_address=("127.0.0.1", bound))
        attempts = [("127.0.0.1", requested)]
        responses = [server]
        if busy:
            attempts.append(("127.0.0.1", 0))
            responses.insert(0, OSError(errno.EADDRINUSE, "busy"))
        with (
            patch("subprocess.run", return_value=SimpleNamespace(stdout="123\n")) as run,
            patch("subprocess.Popen") as popen,
            patch("os.kill") as kill,
            patch("time.sleep"),
            patch("http.server.HTTPServer", side_effect=responses) as bind,
            patch("webbrowser.open") as browse,
            patch.object(sys, "argv", ["viewer", str(workspace), "--port", str(requested)]),
            redirect_stdout(io.StringIO()) as output,
        ):
            load_tool(SKILL / "eval-viewer/generate_review.py").main()
        kill.assert_not_called()
        run.assert_not_called()
        popen.assert_not_called()
        self.assertEqual([call.args[0] for call in bind.call_args_list], attempts)
        server.serve_forever.assert_called_once_with()
        browse.assert_called_once_with(f"http://localhost:{bound}")
        self.assertIn(f"http://localhost:{bound}", output.getvalue())

    def test_free_port(self):
        self.check_port(3117, 3117)

    def test_busy_port(self):
        self.check_port(3117, 45123, busy=True)

    def test_requested_zero(self):
        self.check_port(0, 45124)


class RenderedReport(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.titles = []
        self.tags = []

    def handle_data(self, data):
        self.text.append(data)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if "title" in dict(attrs):
            self.titles.append(dict(attrs)["title"])


class ViewerReport(unittest.TestCase):
    def setUp(self):
        self.viewer = load_tool(SKILL / "eval-viewer/generate_review.py")

    def test_embedded_data(self):
        label = 'A </ScRiPt> <label> & "quotes" \u2028 \u2603'
        files = [{"name": "example.txt", "type": "text", "content": label}]
        runs = [{"id": "run", "prompt": label, "outputs": files, "grading": {"note": label}}]
        previous = {"run": {"feedback": label, "outputs": files}}
        benchmark = {"notes": [label]}
        page = self.viewer.generate_html(runs, label, previous, benchmark)
        data = page.split("const EMBEDDED_DATA = ", 1)[1].split(";\n", 1)[0]
        self.assertNotIn("<", data)
        self.assertEqual(json.loads(data), {
            "skill_name": label, "runs": runs, "previous_feedback": {"run": label},
            "previous_outputs": {"run": files}, "benchmark": benchmark,
        })

    def test_rendered_fields(self):
        label = """<Label>R&D "Sample" 'A'</Label>"""
        assertion = {"text": label, "evidence": label, "passed": True}
        counts = {"passed": label, "failed": label, "total": label, "pass_rate": 0.5}
        grading = {"summary": counts, "expectations": [assertion]}
        runs = [{"id": "run", "prompt": label, "grading": grading}]
        stats = {"mean": 10, "stddev": 1}
        benchmark = {
            "metadata": {"skill_name": label, "timestamp": label, "evals_run": [label],
                         "runs_per_configuration": label},
            "run_summary": {"with_skill": {"time_seconds": stats, "tokens": stats},
                            "delta": {"time_seconds": label, "tokens": label, "pass_rate": label}},
            "runs": [{"eval_id": 1, "configuration": label, "run_number": label,
                      "result": {**counts, "errors": label}, "expectations": [assertion]},
                     {"eval_id": 1, "configuration": "without_skill", "run_number": 2,
                      "result": {"pass_rate": 1, "passed": 1, "total": 1, "errors": 1}}],
            "notes": [label],
        }
        page = self.viewer.generate_html(runs, label, {"run": {"feedback": label}}, benchmark)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        dom = """
const elements = {};
const fetch = () => { throw Error("offline"); };
const document = {
  addEventListener() {},
  querySelector() { return {}; },
  getElementById(id) {
    return elements[id] ??= { style: {}, classList: { add() {}, remove() {} }, addEventListener() {} };
  },
  createElement() {
    return { get innerHTML() {
      return String(this.textContent).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
    } };
  },
};
"""
        result = subprocess.run(
            ["node", "-"], input=dom + script + "\nconsole.log(JSON.stringify(elements));",
            encoding="utf-8", capture_output=True, timeout=10, check=True,
        )
        elements = json.loads(result.stdout)
        for key in ("skill-name", "prompt-text", "prev-feedback-text"):
            self.assertEqual(elements[key]["textContent"], label)
        parsed = RenderedReport()
        parsed.feed(elements["grades-content"]["innerHTML"])
        self.assertEqual("".join(parsed.text).count(label), 5)
        parsed.feed(elements["benchmark-content"]["innerHTML"])
        self.assertNotIn("label", parsed.tags)
        self.assertEqual("".join(parsed.text).count(label), 21)
        self.assertEqual(parsed.titles, [f"Run {label}: {label}"])
        self.assertIn("100% (1/1)", parsed.text)
        self.assertIn("Without Skill", parsed.text)


class SkillPackage(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / "demo"
        self.source.mkdir()
        (self.source / "SKILL.md").write_text("demo")
        self.validate = Mock(return_value=(True, "valid"))
        validator = SimpleNamespace(validate_skill=self.validate)
        with patch.dict(sys.modules, {"scripts.quick_validate": validator}):
            self.tool = load_tool(SKILL / "scripts/package_skill.py")
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        original = zipfile.ZipFile.write

        def bounded_write(archive, path, *args, **kwargs):
            if os.path.samefile(path, archive.fp.name):
                raise OSError("archive attempted to include itself")
            return original(archive, path, *args, **kwargs)

        self.enterContext(patch.object(zipfile.ZipFile, "write", bounded_write))

    def test_repeat_in_source(self):
        (self.source / "evals").mkdir()
        (self.source / "evals/input.txt").write_text("excluded")
        (self.source / "keep.skill").write_bytes(b"asset")
        for _ in range(2):
            target = self.tool.package_skill(self.source, self.source)
            self.assertEqual(target, self.source / "demo.skill", self.output.getvalue())
            with zipfile.ZipFile(target) as archive:
                self.assertCountEqual(archive.namelist(), ["demo/SKILL.md", "demo/keep.skill"])
                self.assertEqual(archive.read("demo/keep.skill"), b"asset")
                self.assertIsNone(archive.testzip())
        self.assertEqual(self.validate.call_count, 2)

    def test_existing_output_alias(self):
        target = self.root / "demo.skill"
        target.write_bytes(b"old")
        alias = self.source / "previous"
        alias.hardlink_to(target)
        self.assertEqual(self.tool.package_skill(self.source, self.root), target, self.output.getvalue())
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.namelist(), ["demo/SKILL.md"])
        self.assertEqual(alias.read_bytes(), b"old")

    def test_write_failure_preserves_archive(self):
        target = self.root / "demo.skill"
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("old.txt", b"complete")
        before = target.read_bytes()
        with patch.object(zipfile.ZipFile, "write", side_effect=OSError("write failed")) as write:
            self.assertIsNone(self.tool.package_skill(self.source, self.root))
        write.assert_called_once()
        self.assertEqual(target.read_bytes(), before)
        self.assertCountEqual(self.root.iterdir(), [self.source, target])

    def test_publish_failure_preserves_archive(self):
        target = self.root / "demo.skill"
        target.write_bytes(b"previous")
        with patch("os.replace", side_effect=OSError("destination busy")) as publish:
            self.assertIsNone(self.tool.package_skill(self.source, self.root))
        publish.assert_called_once()
        self.assertEqual(target.read_bytes(), b"previous")
        self.assertCountEqual(self.root.iterdir(), [self.source, target])

    def test_invalid_skill(self):
        self.validate.return_value = (False, "invalid")
        self.assertIsNone(self.tool.package_skill(self.source, self.root))
        self.validate.assert_called_once_with(self.source)
        self.assertEqual(list(self.root.iterdir()), [self.source])


if __name__ == "__main__":
    unittest.main()
