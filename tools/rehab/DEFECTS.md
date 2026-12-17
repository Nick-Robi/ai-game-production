# Prevent a defect from recurring

Start on any defect from review, CI, a user report or your own work, even before committing.
No special request, commit label or model is required. Respect ownership and
protected paths. Report unrelated or blocked work to the lead with a reproducer
and affected scope. Keep it open until verified.

## Investigate and prevent

1. Reproduce the failure safely. Save the smallest failing input, expected
   result and observed result. Identify the violated invariant and root cause.
2. Search repository-wide for semantic equivalents across callers, variants,
   generators, templates and supported platforms. Count occurrences, record
   search boundaries and fix every authorized occurrence. Prefer syntax-aware
   codemods for repeated changes. Coordinate other owners for the rest.
3. Choose the strongest feasible prevention, in this order. Eliminate the
   invalid state by construction. Otherwise enforce the invariant at a shared
   boundary with a type or schema. Gate recurrence locally and in CI with
   reusable lint, regression tests, invariants or asset checks. Use documentation only to
   explain the control. Every fix needs executable coverage.
4. Exercise a known bad case and a legitimate neighbor. Confirm the expected
   failure before repair and success afterward. For a new test, reintroduce
   one fault in isolation, confirm the intended failure, reverse only that
   edit and rerun. Preserve existing tests and unrelated work.
5. Never suppress a finding, weaken a check, expand a baseline, exclude a
   failing path or rename work to evade detection. Investigate false positives
   with fixtures and independent review. Unresolved exceptions block closure.

## Record the current diff

Add one new `.rehab/defects/<slug>.json` per cause. Use a unique lowercase
hyphenated slug. Keep prior records intact. Limit each record to 64 KiB and
each referenced source or test file to 8 MiB. Use at least eight meaningful
characters per explanation or observation. Supply exactly these fields.

| Field | Content |
| --- | --- |
| `root_cause` | Explain why the failure was possible. |
| `prevention` | Describe the durable control and how it catches recurrence. |
| `scope` | Explain where and how you searched, including variants and boundaries. |
| `found`, `fixed` | Equal positive integer occurrence counts. |
| `paths` | Nonempty list of unique changed source file paths relative to the repo root, with forward slashes. |
| `exceptions` | Empty array `[]`. |
| `proof` | One object of either form below. |

**Rule proof** uses `rule` (active rule ID), `path` (one of `paths`), `bad`
and `good` (source strings up to 4096 UTF-8 bytes each). The bad snippet must trigger that rule
and appear in the base file. Count every match in the listed base paths.
The gate checks this count and rejects narrower scopes or deleted rules.
The good snippet must pass and appear in the
working file. Only for a fault introduced and caught within this change,
add `"transient": true` inside the proof to document the missing base example.

**Native proof** uses `test` (repository path to a tracked or new nonignored test),
`command` (exact native invocation), `failure`, `success`, `mutation` (specific
observations, including the fault and expected failure) and `sha256` (hex
digest of current test bytes with CRLF normalized to LF). Compute it locally
with the test path as the last argument.

```sh
python -IB -c "import hashlib,pathlib,sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes().replace(b'\r\n',b'\n')).hexdigest())" tests/test_example.py
```

Use an executable test, spec, benchmark or validation module, or a source file
containing inline tests. Native proof is an attestation. The gate checks the file and evidence structure.
It never executes recorded commands. Run the native suite and require native CI
and independent review of the actual results, coverage, cause and counts.
Keep secrets, private logs and unrelated data out of evidence.

## Add or share a rule

Reuse an active rule where possible. Put project-specific rules in
`.rehab/rules/<id>.json`. For a reusable cause, promote the minimal generic
rule with regression fixtures to the kit's `linters/rules/` for review.
Bootstrap installs shared rules in `tools/rehab/rules/`. Avoid duplicate IDs
or equivalent logic. For existing projects preview
`python <kit>/scripts/sync_defects.py <repo>`, review the changes, then
repeat with `--apply`. Test compatible projects before rolling out shared rules.

Use exactly these eight keys. Consult `tools/rehab/rules/root-hf-cache.json`
for a working example.

| Field | Content |
| --- | --- |
| `id` | Unique slug matching the filename stem, such as `root-hf-cache`. |
| `kind` | `python-call` or `literal`. |
| `match` | Exact Python call expression matched by syntax tree, or literal text. |
| `suffixes` | Supported code extensions including the dot, listed in `defect_rules.py`. Use Python extensions for calls. |
| `roots` | List of relative source directories. Use `["."]` for all. |
| `message` | Explain the violation and safe correction. |
| `bad`, `good` | Source strings that must respectively trigger and pass the rule. |

## Verify and report

Run from the repository root with Python 3.12+ after the first commit.

```sh
python -IB tools/rehab/test_verify_changes.py
python -IB tools/rehab/test_defects.py
python -IB tools/rehab/verify_changes.py --fix
python -IB tools/rehab/verify_changes.py --audit-defects
```

Default comparison is against HEAD. For committed work pass
`--base <reviewed-SHA>` to the verifier. Use `--fix` until green even for
unmarked fixes. Non-merge commit subjects in the range and pull request titles
starting with markers such as `fix:`, `bugfix(scope):`, `hotfix:` or `Revert`
also trigger evidence checks. Automation cannot infer all unmarked bugs.
New records are validated even without a marker. Rules normally check changed
files. Installation, fixes, new records and `--audit-defects` scan the full
rule scope across tracked and nonignored source. Audit alone requires no new
record. Actions runs the defect tests automatically through the verifier.

Report the cause, scope, counts, changed paths, prevention, record, failing
and passing controls, mutation result, native and gate results, pending CI,
skips and residual risks. Identify any needed promotion and affected projects.
