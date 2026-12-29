from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def staging_routes(case, fixtures, prompts, read_routes):
    frozen = fixtures["staging_route_baselines"]
    for prompt in prompts:
        case.assertIn(prompt, frozen, f"Missing staging baseline for {prompt!r}")
    live = read_routes(prompts)
    if live is None:
        return frozen
    for prompt in prompts:
        case.assertEqual(live[prompt], frozen[prompt], f"Staging drift on {prompt!r}")
    return live


def check_parity(self, probes, idx, env, root, bdir):
    import lookup_term
    from scripts import studio_orchestrator as so, vocab_hook, vocab_translator as vt

    for q in probes:
        vt_t = [c["term"] for c in vt.translate(q, root=root, limit=5)["detected_concepts"]]
        hk_t = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
        lt_t = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
        so_t = [c["term"] for c in so.route_prompt(root, q)["vocabulary_translation"]["detected_concepts"][:5]]
        proc = subprocess.run(
            [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", q, "--limit", "5", "--format", "json"],
            cwd=str(bdir), env=env, capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        b_t = [e["term"] for e in json.loads(proc.stdout.decode("utf-8"))["entries"]]
        self.assertEqual(vt_t, hk_t, q)
        self.assertEqual(vt_t, lt_t, q)
        self.assertEqual(vt_t, so_t, q)
        self.assertEqual(vt_t, b_t, q)


def check_bundle_and_latency(self, probes, idx, env, root):
    from scripts import sync_terminology, vocab_hook

    with tempfile.TemporaryDirectory() as td:
        bdir = Path(td) / "bundle"
        sync_terminology.export_bundle(root, bdir)
        self.assertEqual(list(bdir.rglob("*.pyc")), [])
        check_parity(self, probes, idx, env, root, bdir)
        self.assertEqual(list(bdir.rglob("*.pyc")), [])

    prompt = "Every streetlamp we add to the night city makes the game run slower"
    cpu0 = time.process_time()
    for _ in range(11):
        hits, _ = vocab_hook.match_prompt_fast(prompt, idx)
        self.assertIn("Deferred Rendering", [h["term"] for h in hits])
    self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 30.0)
    build_ms: list[float] = []
    cpu0 = time.process_time()
    for _ in range(11):
        t0 = time.perf_counter()
        out = vocab_hook.build_hook_output(prompt, root=root)
        build_ms.append((time.perf_counter() - t0) * 1000.0)
        self.assertIn("Deferred Rendering", out["hookSpecificOutput"]["additionalContext"])
    self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 75.0)
    self.assertLess(sorted(build_ms)[len(build_ms) // 2], 150.0, sorted(build_ms))
    latencies: list[float] = []
    payload = json.dumps({"prompt": prompt})
    for _ in range(11):
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, "-B", str(root / "scripts/vocab_hook.py")],
            input=payload, text=True, cwd=str(root), capture_output=True, check=True,
        )
        latencies.append((time.perf_counter() - t0) * 1000.0)
        self.assertIn("Deferred Rendering", proc.stdout)
    latencies.sort()
    # WHY(platform): Cold Windows process launches can include Defender scans.
    sub_limit = 450.0 if sys.platform == "win32" else 150.0
    self.assertLess(latencies[len(latencies) // 2], sub_limit, latencies)
