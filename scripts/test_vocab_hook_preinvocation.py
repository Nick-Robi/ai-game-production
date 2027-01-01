#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import vocab_hook


def _run_hook_stdin(raw_input: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/vocab_hook.py")],
        input=raw_input,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout.strip())


class VocabHookPreInvocationTests(unittest.TestCase):
    def test_user_prompt_submit_emits_additional_context(self) -> None:
        out = vocab_hook.run_hook(
            {"hook_event_name": "UserPromptSubmit", "prompt": "My fast bullets pass through thin walls"},
            root=ROOT,
        )
        self.assertIn("hookSpecificOutput", out)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("Continuous Collision Detection", out["hookSpecificOutput"]["additionalContext"])

    def test_only_prompt_events_add_context(self) -> None:
        prompt = "My fast bullets pass through thin walls"
        for event in ("PreToolUse", "Stop", "beforeSubmitPrompt", "SessionStart", "", False):
            self.assertEqual(vocab_hook.run_hook({"hook_event_name": event, "prompt": prompt}), {})
        for event in ("UserPromptSubmit", "BeforeAgent"):
            out = vocab_hook.run_hook({"hook_event_name": event, "prompt": prompt})
            self.assertEqual(out["hookSpecificOutput"]["hookEventName"], event)
            self.assertIn("Continuous Collision Detection", out["hookSpecificOutput"]["additionalContext"])
        payload = {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": prompt}
        self.assertEqual(len(vocab_hook.run_hook(payload)["injectSteps"]), 1)

    def test_preinvocation_turn_zero_extracts_user_request_and_injects_steps(self) -> None:
        payload = {
            "hookEventName": "PreInvocation",
            "invocationNum": 0,
            "prompt": "System prelude\n<user_request>\nMy fast bullets pass through thin walls and enemies all attack at once\n</user_request>\nTrailing context",
        }
        out = vocab_hook.run_hook(payload, root=ROOT)
        self.assertIn("injectSteps", out)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Continuous Collision Detection", msg)
        self.assertIn("Decoded game-dev concepts", msg)

        msg_payload = {
            "hook_event_name": "PreInvocation",
            "invocationNum": "0",
            "messages": [{"role": "user", "content": "<user_request>The shadows look blocky on buildings</user_request>"}],
        }
        out2 = vocab_hook.run_hook(msg_payload, root=ROOT)
        self.assertIn("injectSteps", out2)
        self.assertIn("Shadow", out2["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_preinvocation_non_turn_zero_returns_empty_silently(self) -> None:
        for inv in (1, 2, "1", True):
            out = vocab_hook.run_hook(
                {
                    "hookEventName": "PreInvocation",
                    "invocationNum": inv,
                    "prompt": "<user_request>My fast bullets pass through thin walls</user_request>",
                },
                root=ROOT,
            )
            self.assertEqual(out, {}, f"expected silent empty output for invocationNum={inv!r}")

    def test_history_does_not_supply_the_current_prompt(self) -> None:
        old = {"role": "user", "content": "<user_request>My fast bullets pass through thin walls</user_request>"}
        for last in (dict(old, role="assistant"), dict(old, content="Reconcile monthly bank statements")):
            self.assertEqual(vocab_hook.run_hook({"hookEventName": "PreInvocation", "messages": [old, last]}), {})

    def test_non_game_prompt_and_malformed_stdin_fail_silently(self) -> None:
        out = vocab_hook.run_hook(
            {"hookEventName": "PreInvocation", "invocationNum": 0, "prompt": "<user_request>Reconcile monthly bank statements for office payroll</user_request>"},
            root=ROOT,
        )
        self.assertEqual(out, {})

        rc_bad, parsed_bad = _run_hook_stdin("{not valid json")
        self.assertEqual(rc_bad, 0)
        self.assertEqual(parsed_bad, {})

        rc_ok, parsed_ok = _run_hook_stdin(json.dumps({
            "hookEventName": "PreInvocation",
            "invocationNum": 0,
            "prompt": "<user_request>My fast bullets pass through thin walls</user_request>",
        }))
        self.assertEqual(rc_ok, 0)
        self.assertIn("injectSteps", parsed_ok)


if __name__ == "__main__":
    unittest.main()
