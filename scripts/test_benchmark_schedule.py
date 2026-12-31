import __main__
import multiprocessing as mp
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import ANY, MagicMock, Mock, call, patch

from scripts import studio_benchmark as sb


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkScheduleTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(__main__, "__file__", __file__, create=True))
        self.parent = self.enterContext(patch.object(mp, "current_process")).return_value
        self.parent.daemon = False
        self.enterContext(patch.object(sb, "_git_head", return_value="test"))
        self.events = Mock()
        self.enterContext(patch.object(sb, "time", self.events))
        self.events.perf_counter.side_effect = (1.0, 3.5)
        self.reader, self.writer = Mock(), MagicMock()
        self.pipe = self.enterContext(patch.object(mp, "Pipe", return_value=(self.reader, self.writer)))
        self.create = self.enterContext(patch.object(mp, "Process"))
        self.worker = self.create.return_value
        self.worker.pid, self.worker.exitcode = 123, 0
        self.events.attach_mock(self.worker.start, "start")
        self.events.attach_mock(self.reader.recv, "receive")
        self.events.attach_mock(self.worker.join, "join")
        for i in range(1, 6):
            dim = sb.DimensionResult(f"D{i}", f"Dimension {i}", 20.0)
            probe = sb.ProbeResult(f"p{i}", "probe", dim.id, 20.0, 20.0, "pass", "")
            dim.probes.append(probe)
            evaluate = self.enterContext(patch.object(sb, f"evaluate_d{i}", return_value=dim))
            self.events.attach_mock(evaluate, f"d{i}")
        self.events.receive.return_value = self.events.d1.return_value

    def assert_closed(self, *, terminated=False):
        self.writer.__exit__.assert_called_once()
        self.reader.close.assert_called_once_with()
        self.worker.close.assert_called_once_with()
        if self.worker.pid is None:
            self.worker.join.assert_not_called()
        else:
            self.worker.join.assert_called_once_with()
        if terminated:
            self.worker.terminate.assert_called_once_with()
        else:
            self.worker.terminate.assert_not_called()

    def test_d1_runs_alongside_d2_through_d4(self):
        report = sb.run_benchmark(ROOT)
        self.pipe.assert_called_once_with(duplex=False)
        self.create.assert_called_once_with(target=sb._send_d1, args=(sb.evaluate_d1, ROOT, self.reader, self.writer))
        self.assertEqual(list(self.events.mock_calls), [
            call.perf_counter(), call.start(), call.d2(ROOT),
            call.d3(ROOT, ANY), call.d4(ROOT, ANY, ANY), call.receive(), call.join(),
            call.d5(ROOT, ANY, ANY, ANY), call.perf_counter(),
        ])
        self.assert_closed()
        self.assertEqual(report["elapsed_ms"], 2500.0)
        self.assertEqual([d["id"] for d in report["dimensions"]], ["D1", "D2", "D3", "D4", "D5"])
        self.assertEqual(report["summary"]["passed_probes"], 5)
        self.assertEqual((report["total_score"], report["grade"]), (100.0, "A+"))

    def test_dependencies_and_nonpassing_results_reach_scorecard(self):
        d1 = self.events.receive.return_value
        d1.probes[0].status = "partial"
        d1.probes[0].score = 19.0
        report = sb.run_benchmark(ROOT)
        d3, d4 = self.events.d3.return_value, self.events.d4.return_value
        self.events.d4.assert_called_once_with(ROOT, self.events.d3.call_args.args[1], d3)
        self.events.d5.assert_called_once_with(ROOT, d1, d3, d4)
        self.assertEqual(report["total_score"], 99.0)
        self.assertEqual([p["id"] for p in report["failing_probes"]], ["p1"])

    def assert_serial(self, root=ROOT):
        sb.run_benchmark(root)
        self.assertEqual(list(self.events.mock_calls), [
            call.perf_counter(), call.d1(root), call.d2(root), call.d3(root, ANY),
            call.d4(root, ANY, ANY), call.d5(root, ANY, ANY, ANY), call.perf_counter(),
        ])

    def test_custom_root_stays_serial(self):
        with TemporaryDirectory() as root:
            self.assert_serial(Path(root).resolve())
        self.pipe.assert_not_called()
        self.create.assert_not_called()

    def test_daemon_stays_serial(self):
        self.parent.daemon = True
        self.assert_serial()
        self.pipe.assert_not_called()
        self.create.assert_not_called()

    def test_unimportable_main_stays_serial(self):
        with patch.object(__main__, "__file__", "<stdin>"):
            self.assert_serial()
        self.pipe.assert_not_called()
        self.create.assert_not_called()

    def test_unavailable_process_runs_serially_once(self):
        self.create.side_effect = OSError("process unavailable")
        self.assert_serial()
        self.create.assert_called_once()
        self.writer.__exit__.assert_called_once()
        self.reader.close.assert_called_once_with()

    def test_failed_launch_closes_pipe_and_runs_d1_once(self):
        self.worker.pid = None
        self.events.start.side_effect = RuntimeError("worker could not start")
        sb.run_benchmark(ROOT)
        self.events.start.assert_called_once_with()
        self.events.d1.assert_called_once_with(ROOT)
        self.events.receive.assert_not_called()
        self.assert_closed()

    def test_error_after_launch_reaps_child_without_retry(self):
        self.events.start.side_effect = RuntimeError("late failure")
        with self.assertRaisesRegex(RuntimeError, "late failure"):
            sb.run_benchmark(ROOT)
        self.events.d1.assert_not_called()
        self.events.d2.assert_not_called()
        self.assert_closed(terminated=True)

    def test_child_error_propagates_without_retry(self):
        self.events.receive.return_value = OSError("probe failed")
        with self.assertRaisesRegex(OSError, "probe failed") as raised:
            sb.run_benchmark(ROOT)
        self.assertIs(raised.exception, self.events.receive.return_value)
        self.events.d1.assert_not_called()
        self.events.d5.assert_not_called()
        self.assert_closed()

    def test_nonzero_exit_after_result_fails_closed(self):
        self.worker.exitcode = 7
        with self.assertRaisesRegex(ChildProcessError, "status 7"):
            sb.run_benchmark(ROOT)
        self.events.d1.assert_not_called()
        self.events.d5.assert_not_called()
        self.assert_closed()

    def test_parent_error_stops_child_without_retry(self):
        self.events.d3.side_effect = RuntimeError("parent failed")
        with self.assertRaisesRegex(RuntimeError, "parent failed") as raised:
            sb.run_benchmark(ROOT)
        self.assertIs(raised.exception, self.events.d3.side_effect)
        self.events.d1.assert_not_called()
        self.events.d4.assert_not_called()
        self.events.d5.assert_not_called()
        self.events.receive.assert_not_called()
        self.assert_closed(terminated=True)


def _child_pid(root):
    return sb.DimensionResult("D1", str(os.getpid()), 15.0)


def _large_response(root):
    return sb.DimensionResult("D1", "x" * 1_000_000, 15.0)


def _failed_probe(root):
    raise OSError(f"probe failed in {os.getpid()}")


def _abrupt_exit(root):
    if mp.parent_process() is None:
        raise AssertionError("expected a child process")
    os._exit(7)


class BenchmarkProcessTests(TestCase):
    def setUp(self):
        self.before = set(mp.active_children())
        self.enterContext(patch.object(__main__, "__file__", __file__, create=True))
        self.create = self.enterContext(patch.object(mp, "Process", wraps=mp.get_context("spawn").Process))
        self.enterContext(patch("threading.Thread.start", side_effect=RuntimeError("no threads available")))
        self.enterContext(patch.object(sb, "_git_head", return_value="test"))
        for i in range(2, 6):
            dim = sb.DimensionResult(f"D{i}", f"Dimension {i}", 20.0)
            self.enterContext(patch.object(sb, f"evaluate_d{i}", return_value=dim))

    def tearDown(self):
        leaked = set(mp.active_children()) - self.before
        for worker in leaked:
            worker.terminate()
            worker.join()
            worker.close()
        self.assertFalse(leaked)
        self.create.assert_called_once()

    def test_spawn_without_thread_start(self):
        with patch.object(sb, "evaluate_d1", _child_pid):
            report = sb.run_benchmark(ROOT)
        self.assertNotEqual(int(report["dimensions"][0]["name"]), os.getpid())

    def test_parent_failure_stops_live_child(self):
        def fail(root, tmp):
            self.assertEqual(len(set(mp.active_children()) - self.before), 1)
            raise RuntimeError("parent failed")

        sb.evaluate_d3.side_effect = fail
        with patch.object(sb, "evaluate_d1", _large_response), self.assertRaisesRegex(RuntimeError, "parent failed"):
            sb.run_benchmark(ROOT)
        sb.evaluate_d5.assert_not_called()

    def test_child_failure_preserves_probe_error(self):
        with patch.object(sb, "evaluate_d1", _failed_probe), self.assertRaisesRegex(OSError, "probe failed") as raised:
            sb.run_benchmark(ROOT)
        self.assertNotEqual(str(raised.exception), f"probe failed in {os.getpid()}")
        sb.evaluate_d5.assert_not_called()

    def test_child_exiting_without_a_result_is_reaped(self):
        with patch.object(sb, "evaluate_d1", _abrupt_exit), self.assertRaises(EOFError):
            sb.run_benchmark(ROOT)
        sb.evaluate_d5.assert_not_called()


class BenchmarkPolicySearchTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.dim = sb.DimensionResult("D1", "fixture", 15.0)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def evaluate(self):
        return sb.evaluate_d5(self.root, self.dim, self.dim, self.dim)

    def test_each_part_can_use_a_different_document_or_fallback(self):
        docs = ("prefix\nHuME\nsafetensors", "TtS-1", "pickle")
        corpus = "\n".join(docs)
        patterns = [
            ("split", [r"^hume$", r"tts-1"]),
            ("fallback", [r"safetensors", r"pickle"]),
            ("absent", [r"hume", r"unknown"]),
        ]
        expected = (2 / 3, ["split", "fallback"], ["absent"])
        self.assertEqual(sb._pattern_coverage(corpus, patterns), expected)
        self.assertEqual(sb._pattern_coverage(corpus, patterns, docs[:2]), expected)

    def test_priority_sources_are_never_joined_across_other_documents(self):
        files = [self.write(f"{i}.md", text) for i, text in enumerate(("left", "middle", "right"))]
        corpus, first = sb._policy_corpus(files, [files[0], files[2]])
        patterns = [("gap", r"left\s+right"), ("boundary", r"left\s+middle")]
        self.assertEqual(sb._pattern_coverage(corpus, patterns, first), (0.5, ["boundary"], ["gap"]))

    def test_d5_searches_candidates_before_the_complete_corpus(self):
        policy = "fLuX.1 kOnTeXt\nHume\nArticle 50"
        gemini = "TTS-1"
        other = "F5-TTS\n15M"
        release = "FLUX.1 Kontext\nHUME\nArticle 50"
        assets = "tts-1"
        source = "f5-TTS\n15m"
        paths = [
            self.write(".agents/skills/policy-analyst/SKILL.md", policy),
            self.write("studio/OTHER.md", other),
            self.write("GEMINI.md", gemini),
            self.write("scripts/asset_pipeline.py", assets),
            self.write("scripts/other.py", source),
            self.write("scripts/release_compliance_pipeline.py", release),
        ]
        with patch.object(sb, "_read_text", wraps=sb._read_text) as read, patch.object(re, "search", wraps=re.search) as search:
            result = self.evaluate()
        self.assertEqual(read.call_args_list, [call(path) for path in paths])

        def searched(pattern):
            return [c.args[1] for c in search.call_args_list if c.args[0] == pattern]

        docs = "\n".join((policy, other, gemini))
        scripts = "\n".join((assets, source, release))
        self.assertEqual(searched(r"FLUX\.1[\s_-]*Kontext"), [policy, release])
        self.assertEqual(searched(r"\btts-1\b"), [policy, gemini, release, assets])
        self.assertEqual(searched(r"\bF5-TTS\b"), [policy, gemini, docs, release, assets, scripts])
        statutes = result.probes[2].evidence
        self.assertEqual(statutes["eu_ai_act_art50_2026"], {"doc": True, "script": True})
        self.assertEqual(statutes["voice_likeness_elvis_ab2602"], {"doc": False, "script": False})

    def test_missing_candidates_preserve_full_evidence_and_exclusions(self):
        self.write("studio/OTHER.md", "HY-Motion\n24 GB\nHume")
        self.write("scripts/other.py", "HY-MOTION\n24 gb\nHume")
        self.write("scripts/test_sample.py", "RTX 5080 CUDA 12.8 tts-1")
        self.write("scripts/studio_benchmark.py", "RTX 5080 CUDA 12.8 tts-1")
        self.write("elsewhere.md", "RTX 5080 CUDA 12.8 tts-1")
        result = self.evaluate()
        for key in ("doc_missing", "script_missing"):
            self.assertEqual(result.probes[1].evidence[key], ["rtx5080_sm120_cuda128"])
            self.assertIn("deprecated_hume_tts1", result.probes[0].evidence[key])
