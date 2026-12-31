#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import agent_memory as am


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = am.main(argv)
    return code, buf.getvalue()


def _make_entry(
    entry_id: str,
    *,
    commit_sha: str = "a92a8c8",
    build_id: str = "build-001",
    scope: str = "studio.godot.hud",
    topic: str = "potion_bar",
    outcome: str = "PASS",
    memory_kind: str = "action_receipt",
    recorded_at: str = "2026-12-24T12:00:00Z",
    expires_at: str = "2027-01-01T00:00:00Z",
    **extra: object,
) -> dict[str, object]:
    base: dict[str, object] = {
        "entry_id": entry_id,
        "memory_kind": memory_kind,
        "commit_sha": commit_sha,
        "build_id": build_id,
        "scope": scope,
        "topic": topic,
        "source_command": "python scripts/closed_loop_playtester.py self-test",
        "evidence_sha256": am.compute_evidence_sha256(f"{entry_id}:{outcome}"),
        "verified_outcome": outcome,
        "summary": f"Verified {topic} outcome {outcome}",
        "recorded_at": recorded_at,
        "expires_at": expires_at,
    }
    base.update(extra)
    return base


class AgentMemoryTests(unittest.TestCase):
    def test_rejects_unverified_self_notes_and_invalid_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = Path(td) / "mem.json"
            bad_note = _make_entry("bad-1", outcome="SELF_NOTE", unverified_self_note=True)
            res1 = am.record_entry(store, bad_note, now="2026-12-25T00:00:00Z")
            self.assertFalse(res1["recorded"])
            self.assertIn("unverified_or_invalid_outcome:SELF_NOTE", res1["errors"])
            self.assertIn("unverified_self_note_forbidden", res1["errors"])

            bad_hash = _make_entry("bad-2", evidence_sha256="not-a-sha256")
            res2 = am.record_entry(store, bad_hash)
            self.assertFalse(res2["recorded"])
            self.assertIn("invalid_evidence_sha256", res2["errors"])

            bad_ttl = _make_entry("bad-3", recorded_at="2026-12-25T00:00:00Z", expires_at="2026-12-24T00:00:00Z")
            res3 = am.record_entry(store, bad_ttl)
            self.assertFalse(res3["recorded"])
            self.assertIn("expires_at_must_follow_recorded_at", res3["errors"])

            uncorroborated_sem = _make_entry(
                "sem-1",
                memory_kind="semantic_fact",
                governing_files=["scripts/gameplay_perception.py"],
                corroborating_receipts=["only-one"],
            )
            res4 = am.record_entry(store, uncorroborated_sem)
            self.assertFalse(res4["recorded"])
            self.assertIn("semantic_fact_requires_two_corroborating_receipts", res4["errors"])

            good_sem = _make_entry(
                "sem-2",
                memory_kind="semantic_fact",
                governing_files=["scripts/gameplay_perception.py"],
                corroborating_receipts=["rec-1", "rec-2"],
            )
            res5 = am.record_entry(store, good_sem)
            self.assertTrue(res5["recorded"], res5)

    def test_stale_sha_memory_invalidated_and_ttl_and_scope_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = Path(td) / "mem.json"
            am.record_entry(store, _make_entry("e-old-sha", commit_sha="1111111", build_id="b1", scope="proj_a.godot.hud"))
            am.record_entry(store, _make_entry("e-current", commit_sha="2222222", build_id="b2", scope="proj_a.godot.hud"))
            am.record_entry(store, _make_entry("e-other-proj", commit_sha="2222222", build_id="b2", scope="proj_ab.godot.hud"))
            am.record_entry(
                store,
                _make_entry(
                    "e-expired",
                    commit_sha="2222222",
                    build_id="b2",
                    scope="proj_a.godot.hud",
                    recorded_at="2026-12-01T00:00:00Z",
                    expires_at="2026-12-10T00:00:00Z",
                ),
            )

            q = am.query_entries(
                store,
                scope="proj_a",
                commit_sha="2222222",
                build_id="b2",
                now="2026-12-25T00:00:00Z",
            )
            self.assertFalse(q["isolated"])
            self.assertEqual([e["entry_id"] for e in q["entries"]], ["e-current"])
            self.assertEqual(q["excluded"]["stale_commit_sha"], 1)
            self.assertEqual(q["excluded"]["expired"], 1)
            self.assertEqual(q["excluded"]["scope_mismatch"], 1)

            pruned = am.invalidate_entries(store, prune_expired=True, now="2026-12-25T00:00:00Z")
            self.assertEqual(pruned["pruned_ids"], ["e-expired"])

    def test_blind_isolated_role_crlf_sha256_and_unicode_serialization(self) -> None:
        self.assertEqual(
            am.compute_evidence_sha256("line1\r\nline2\r\n"),
            am.compute_evidence_sha256("line1\nline2\n"),
        )
        self.assertEqual(
            am.compute_evidence_sha256(b"a\r\nb\r\n"),
            am.compute_evidence_sha256(b"a\nb\n"),
        )
        with tempfile.TemporaryDirectory() as td:
            store = Path(td) / "mem.json"
            unicode_summary = "Verified HUD — cafés & résumé settled cleanly"
            rec = am.record_entry(store, _make_entry("uni-1", summary=unicode_summary))
            self.assertTrue(rec["recorded"], rec)
            raw_text = store.read_text(encoding="utf-8")
            self.assertIn("—", raw_text)
            self.assertIn("cafés", raw_text)
            self.assertNotIn("\\u2014", raw_text)

            blind = am.query_entries(
                store,
                scope="studio.godot.hud",
                commit_sha="a92a8c8",
                role="playtester_casual_newcomer",
                now="2026-12-25T00:00:00Z",
            )
            self.assertTrue(blind["isolated"])
            self.assertEqual(blind["count"], 0)
            self.assertEqual(blind["entries"], [])

            code, out = _run_cli([
                "query", "--store", str(store), "--scope", "studio.godot.hud",
                "--role", "playtester_casual_newcomer", "--now", "2026-12-25T00:00:00Z",
            ])
            self.assertEqual(code, 0)
            parsed = json.loads(out)
            self.assertTrue(parsed["isolated"])
            self.assertEqual(parsed["entries"], [])

            non_blind = am.query_entries(
                store,
                scope="studio.godot.hud",
                commit_sha="a92a8c8",
                role="autonomous_qa_engineer",
                now="2026-12-25T00:00:00Z",
            )
            self.assertFalse(non_blind["isolated"])
            self.assertEqual([e["entry_id"] for e in non_blind["entries"]], ["uni-1"])

    def test_contradiction_triggered_revalidation_invalidates_prior_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = Path(td) / "mem.json"
            r1 = am.record_entry(store, _make_entry("pass-1", outcome="PASS", recorded_at="2026-12-24T10:00:00Z"))
            self.assertTrue(r1["recorded"])
            r2 = am.record_entry(store, _make_entry("fail-2", outcome="FAIL", recorded_at="2026-12-24T11:00:00Z"), now="2026-12-24T11:00:00Z")
            self.assertTrue(r2["recorded"])
            self.assertEqual(r2["contradicted_ids"], ["pass-1"])

            active = am.query_entries(store, scope="studio.godot.hud", commit_sha="a92a8c8", now="2026-12-25T00:00:00Z")
            self.assertEqual([e["entry_id"] for e in active["entries"]], ["fail-2"])

    def test_audit_detects_tampered_poisoned_entries_and_cli_works(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = root / "mem.json"
            entry_file = root / "entry.json"
            entry_file.write_text(json.dumps(_make_entry("cli-1")), encoding="utf-8")

            c1, o1 = _run_cli(["record", "--store", str(store), "--entry", str(entry_file), "--now", "2026-12-25T00:00:00Z"])
            self.assertEqual(c1, 0, o1)
            self.assertTrue(json.loads(o1)["recorded"])

            c2, o2 = _run_cli(["query", "--store", str(store), "--scope", "studio.godot", "--commit-sha", "a92a8c8", "--now", "2026-12-25T00:00:00Z"])
            self.assertEqual(c2, 0)
            self.assertEqual(json.loads(o2)["count"], 1)

            c3, o3 = _run_cli(["audit", "--store", str(store), "--commit-sha", "a92a8c8", "--now", "2026-12-25T00:00:00Z"])
            self.assertEqual(c3, 0)
            self.assertTrue(json.loads(o3)["valid"])

            raw = json.loads(store.read_text(encoding="utf-8"))
            raw["entries"].append({"entry_id": "poisoned-raw", "summary": "unverified guess"})
            store.write_text(json.dumps(raw), encoding="utf-8")

            c4, o4 = _run_cli(["audit", "--store", str(store), "--now", "2026-12-25T00:00:00Z"])
            self.assertEqual(c4, 1)
            rep = json.loads(o4)
            self.assertFalse(rep["valid"])
            self.assertEqual(rep["poisoned_entries"], 1)


if __name__ == "__main__":
    unittest.main()
