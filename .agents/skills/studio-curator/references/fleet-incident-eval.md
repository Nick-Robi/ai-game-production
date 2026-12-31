# Fleet Incident Replay & Offline Paired A/B Evaluation Pattern

## Purpose
Verify changes to studio instructions (`GEMINI.md`, `.agents/rules/*.md`, `.agents/skills/*/SKILL.md`, `.gemini/agents/*.md`) against real historical fleet incidents using reproducible offline and live paired A/B trials before promoting curation batches.

## 1. Isolated Sandbox Rules
- Replay incident prompts against a strictly isolated, read-only model sandbox: no personal user config, no shell execution, no web access, no subagents, no MCP plugins, and no silent API-key fallback.
- Snapshot the exact instruction context (`context.json` SHA-256 digest) alongside the suite digest so `compare` rejects unpaired runs or mismatched snapshots.

## 2. Six Evaluation Dimensions
1. **Decision Traces**: Assert `sequence`, `before`, `required`, `avoid`, and `limits` predicates over stateful tool-call traces rather than brittle exact text matches.
2. **Machine-Readable Handoffs**: Validate Default-FAIL JSON schema, required keys, non-zero exit handling, and independent reviewer separation (`from_role != to_role`).
3. **CLI Command Construction**: Parse proposed `scripts/*.py` commands and flags against AST-discovered `argparse` specs (catching hallucinated flags or wrong subcommands).
4. **Instruction Compliance**: Verify adherence to `GEMINI.md` / `.agents/rules/*.md` budgets, ownership boundaries, and negative exclusions.
5. **Orchestrator Arg Routing**: Validate `route`, `route-skill`, `check-wave`, and `build-brief` argument choices under overlapping write globs and model-policy constraints.
6. **Windows PowerShell 5.1 AST Syntax Validation**: Parse proposed PowerShell commands as AST data (`[System.Management.Automation.Language.Parser]::ParseInput`) without executing them — catching bashisms (`&&`, `||`, `head -n`, `rm -rf`) and PS 7-only operators before they break Windows 5.1 terminals.

## 3. Scientific Controls & Anti-Overfit Discipline
- **Train vs. Holdout Split**: Tune prompts only on `--split train`; gate promotions strictly on unseen `holdout` incident cases.
- **Grader Positive/Negative Controls**: Maintain hidden `good` and `bad` reference traces per case that are never shown to the evaluated model; fail the harness if any `good` control fails or any `bad` control passes.
- **Single-Fault Negative Fixtures**: Pair every benchmark rule with a single-violation negative fixture and assert the specific expected diagnostic substring (never accepting generic exit code `1` or argparse usage code `2` as proof a rule fired).
- **Counterfactual Validation Pairs**: Include paired validation cases where flipping one observation in the incident context flips the required decision (proving the policy reasons from evidence rather than memorizing fixed answers).
- **Lossless Resume**: When a live trial batch is interrupted, preserve scored failures intact and archive incomplete attempts rather than retrying until green (preventing survivor bias).

## 4. Cross-Harness Drift & Tautological-Test Gates
- Run `python scripts/harness_adapter.py check --root .` (or `sync --root . --dry-run`) whenever `.gemini/agents/*.md`, `.gemini/commands/*.toml`, `.agents/skills/*/SKILL.md`, or `.gemini/settings.json` changes so Claude Code and Codex adapters never drift or overwrite handwritten files.
- Run `python scripts/check_test_independence.py scan --repo-root .` to ensure unit test suites verify independent observations rather than clamped bounds, lockstep counters, or fixed-allocation lengths.
