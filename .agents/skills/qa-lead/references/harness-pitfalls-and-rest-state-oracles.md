# Test-Harness Anti-False-Pass Pitfalls & Rest-State Oracles

Load this playbook when building, reviewing, or debugging Python, C#/Unity, Godot, Playwright/WebView, or desktop QA test harnesses so suites never report hollow green runs or mid-animation false failures.

## 18 Mandatory Test-Harness Anti-False-Pass Rules

1. **Zero-Test Discovery Must Fail (`exit 1`)**: Require `total > 0 and passed == total` on every runner; an empty filter or mismatched namespace that discovers `0` tests must fail loudly rather than exit `0`.
2. **Skipped-Only Optional-Tool Tests Fail Preflight**: Never let a suite pass solely by `unittest.skip` when a required compiler, browser, or engine binary is absent; return explicit `HOLD` or non-zero preflight failure instead of green-washing unexecuted checks.
3. **Check `IsFinite()` Before `<=` / `>=` Bounds**: Lightweight headless NUnit/C# shims or negated comparisons can silently evaluate `NaN <= limit` as false-safe or hide `NaN`/`Infinity`; assert `float.IsFinite(value)` / `math.isfinite(value)` before any numeric ceiling or floor assertion.
4. **Enforce UI Rest-State Settlement Before Hitbox or HUD Sampling**: Wait for entrance, fade, slide, and scale animations to settle before measuring control bounds or sampling HUD pixels. In browsers, gate on `element.getAnimations().every(a => a.playState === "finished")` (Chromium sub-pixel rounds a mid-flight 44 px button to `43.999969 px`). In headless perception runs, pass `--require-settled` to `python scripts/gameplay_perception.py audit-hud-parity --frame <frame.png> --state <state.json> --spec <spec.json> --require-settled`.
5. **Never Monkey-Patch Missing CSS or JS Into Live Browser Tests**: Test the real built HTML/CSS/JS artifact unmodified; injecting shims or style overrides masks missing bundle assets and shipping layout defects.
6. **Verify Exact Intended Control Hit via `elementFromPoint`**: Confirm the center (and touch insets) of each interactive control actually resolves to that control or its descendant via `document.elementFromPoint(cx, cy)`, catching invisible overlays, modal backdrops, and z-index traps.
7. **Freeze Deterministic Time Across All Mandatory Viewport Matrix Profiles**: Freeze `Date.now()` / timers via Playwright `addInitScript` before page load and verify layout, touch targets, and overflow across `320x568`, `390x844`, `844x390`, `568x320`, and `1280x800` viewports.
8. **Capture Loss, Empty, and Edge States & Fail on Any `pageerror`**: Exercise defeat, zero-currency, max-overflow, and offline/corrupt states explicitly, and hard-fail browser runs on any uncaught `pageerror` or console error.
9. **Isolate HTTP Preview Server Teardown in Independent `try/finally` Blocks**: Wrap server close, browser context close, and browser shutdown in independent `try/finally` blocks so exceptions during launch, page assertions, or context close never leak orphaned local preview processes.
10. **Separate Valid-Syntax Boundary Tests from Malformed-Syntax Tests**: Test exact wire/envelope limits with valid JSON/payloads (`100` vs `101` bytes, nesting `depth 16` vs `depth 17`) separately from corrupted syntax fixtures so a parser error never masquerades as a limit check.
11. **Assert Found Indices `>= 0` Before Ordering Comparisons**: Whenever verifying sequence order (`idxA < idxB`), first assert `idxA >= 0 and idxB >= 0` so a missing item returning `-1` never accidentally satisfies `-1 < idxB`.
12. **Assert Every Intermediate Key/Input Transition**: After multi-step keyboard, gamepad, or focus sequences, verify every intermediate focused node and state transition rather than checking only the final state after `N` presses.
13. **Drive Public Entry Gates Without Bypassing Transaction Wrappers**: Invoke the same public command, purchase, save, or UI entry points players trigger rather than calling private inner helpers that skip locks, persistence probes, or eligibility guards.
14. **Use Thread-Scoped Allocation Counters & Best-of-12 Perf Passes on Shared Hosts**: Measure per-frame GC allocations with thread-scoped counters (never whole-editor process heap totals that include background tooling) and use best-of-12 warm timing samples on noisy CI hosts while rejecting cold asset-load measurements from runtime frame budgets.
15. **Reject `None` Coerced to `0` in QA Metrics**: Treat missing or `None` latency, error-rate, clipping, or frametime metrics as fail-closed schema errors rather than silently defaulting them to `0.0` (which looks like a perfect score).
16. **Scan C# Partial Classes (`Foo.*.cs`) Together**: When auditing Unity C# components for lifecycle cleanup, preprocessor guards, or field wiring, read every `Foo.*.cs` partial file as one logical unit so single-file reads do not produce false positives or miss split mutations.
17. **Verify Desktop Offscreen Software Rendering & Missing-WebView2 Fallbacks**: On Windows WPF/WebView2 shells, include explicit tests covering `RenderMode.SoftwareOnly` offscreen stability and clean fallback messaging when WebView2 runtime is absent.
18. **Ban Tautological Self-Fulfilling Assertions**: Reject unit tests that clamp a value (`x = max(bound, raw)`) and immediately assert `x >= bound`, compare unused lockstep counters, or compare hardcoded fixed array lengths; treat tautological tests as `< 3.0` critical grading defects under `scripts/grading_rubric.py`.

## Verification Oracles

- `python scripts/gameplay_perception.py audit-hud-parity --frame <frame.png> --state <state.json> --spec <spec.json> --require-settled`
- `python scripts/closed_loop_playtester.py self-test --format json`
- `python scripts/grading_rubric.py evaluate <grade.json> --require-cross-family`
