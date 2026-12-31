# Windows Runner Hardening, Selective Engine CI & Headless Process Isolation

## 1. Dynamic Runner Selection & Concurrency Discipline
- Select Linux runners via `${{ fromJSON(vars.CI_LINUX_RUNNER || '"ubuntu-latest"') }}` (heavy builds) or `${{ fromJSON(vars.CI_LINUX_RUNNER || '"ubuntu-slim"') }}` (fast governance/rehab checks).
- Gate Windows and macOS jobs behind `vars.CI_WINDOWS_RUNNER != ''` or protected promotion refs (`main`, `release/**`, `workflow_dispatch`), using `${{ fromJSON(vars.CI_WINDOWS_RUNNER || '"windows-latest"') }}`.
- Define `concurrency: { group: <workflow>-${{ github.ref }}, cancel-in-progress: true }` on branch/PR workflows. When two Windows jobs share a self-hosted machine (e.g., studio suites + Unity tests), serialize them under a non-cancelling per-run concurrency group (`studio-check-${{ github.run_id }}-windows`) so concurrent runner services never thrash CPU or RAM.
- Set `retention-days: 3` on uploaded CI artifacts and `permissions: contents: read` on validation jobs.

## 2. Windows Self-Hosted & Hosted Runner Rules
- **No post-job `actions/cache` tar/gzip on Python wheels**: Compressing binary wheels on Windows cache misses frequently times out after tests pass. Install pinned `--only-binary=:all:` wheels into `${{ runner.temp }}/studio-image-deps` per run instead.
- **Avoid the `WindowsApps` Python stub**: Resolve interpreters in PowerShell using `Get-Command python -CommandType Application -TotalCount 1` and invoke `uv` with `--no-config --no-python-downloads --link-mode=copy`.
- **Memory & BLAS thread caps**: Cap Windows parallel Python test workers at `min(5, cpu_count)` and export `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` to prevent Windows commit-charge exhaustion under NumPy/image workloads.
- **Isolate timed benchmarks**: Run timed benchmark suites serially before starting parallel worker pools so CPU contention never trips strict wall-clock ceilings.
- **Locked legacy log cleanup**: Probe legacy result logs with `[IO.File]::Open($path, 'Open', 'Read', 'None')`; if Win32 returns sharing violation (`HResult -band 0xffff -eq 32`), pass `-e /<log>` to `git clean -ffdx` and direct new run outputs to `$RUNNER_TEMP/engine-results-$RUN_ID-$ATTEMPT`.
- **Child subprocess timeouts & Defender scans**: Use `>= 60s` subprocess timeouts on shared runners (reserve `0.5s` strictly for deliberate hang fixtures), parallelize read-only file scans (`8` threads) to amortize Windows Defender first-open latency, and build relative paths from one directory prefix instead of calling `Path.relative_to()` inside tight loops.
- **Cross-OS line endings**: Enforce `*.sh text eol=lf` and `*.patch text eol=lf` in root `.gitattributes` so POSIX shell helpers (`scripts/ci_fetch_target_branch.sh`) never check out with CRLF under `core.autocrlf=true`.

## 3. Selective Engine Test Routing Pattern (Child Games)
- **Pin diff base to `PR_BASE_SHA`**: Diff against `github.event.pull_request.base.sha` (validated as 40 hex chars), never a moving branch ref like `origin/staging`.
- **Rename-safe NUL parsing**: Compute changed paths with `git diff --no-ext-diff --no-textconv --no-renames --name-only -z "$BASE...HEAD"` so moved files route both old and new paths cleanly without shell-quoting corruption.
- **Fail-safe routing**: Route shared engine config (`Packages/`, `ProjectSettings/`, `.asmdef`/`.asmref`/`.rsp`, test runners) to `both` (unfiltered); route external schemas/contracts/catalogs consumed by editor tests to `editmode`; fall back to `both` (unfiltered) on empty diffs, unknown asset paths, or non-staging promotions.
- **Exact fixture coverage**: Verify every requested `required_fixtures` class name actually appears among passing NUnit/JUnit results (non-zero total test count alone must never pass a selective run). Cross-check `RUN_ALL`, `ENGINE_CHANGED`, and `ENGINE_MODE` consistency in the final summary job.
- **Dynamic Node test discovery**: Run `node --test scripts/test_*.mjs` rather than a hardcoded file list so new Node suites cannot be silently omitted.

## 4. Headless Unity Process Isolation (`child_process` Pattern)
- **Licensing client handle leaks**: `Unity.Licensing.Client` inherits open stdout/stderr/log handles and outlives the editor process, hanging `subprocess.run(..., capture_output=True)` pipes indefinitely and locking files inside the checkout against `git clean`. Redirect stdout, stderr, and `-logFile` to a temporary directory outside the workspace, copy logs back in `finally:`, and sweep `> 24h` temp run folders at startup.
- **Flags that break headless QA**: Never pass `-nographics` when EditMode/PlayMode suites read back GPU/shader pixels (produces blank frames), and never pass `-quit` on async PlayMode/test-runner invocations (aborts before NUnit XML flushes).
- **Clean result & library discipline**: Delete stale NUnit/JUnit XML outputs before launch so a crash never passes on prior results, and stamp a `.ci-unity-version` marker inside `Library/` to wipe stale import caches on version drift.

## 5. Git Diff & Rehab Verification Hygiene
- `scripts/comment_rules.ts` uses `128 MiB` `maxBuffer`, pre-filters code paths via `git diff --name-only --no-renames -z`, and chunks diffs into `64`-path `--literal-pathspecs` batches to avoid `ENOBUFS` on large asset PRs.
- `tools/rehab/defect_guard.py` enforces non-symlink single-parent `MERGE_HEAD` validation, 2-parent merge defect parity reconciliation, and per-`check()` cache clearing.
- Run `python scripts/check_test_independence.py scan --repo-root .` to catch tautological Python and C# assertions mechanically in CI.
