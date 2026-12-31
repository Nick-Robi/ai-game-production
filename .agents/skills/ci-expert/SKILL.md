---
name: ci-expert
description: Create, lint, debug, maintain, and optimize GitHub Actions, GitLab CI/CD, and local replay pipelines for full-stack game production.
---

# CI Expert

## Scope

GitHub Actions runs the studio checks. Maintain `.github/workflows/studio-ci.yml` and the two weekly audits, `model-efficiency-check.yml` and `studio-curator-check.yml`. The rehab kit owns `verify-changes.yml`. Coordinate changes to that workflow through the kit. GitLab CI/CD is optional for projects that supply `.gitlab-ci.yml`.

Read `studio/DEVOPS.md` and `studio/SECURITY.md`. Coordinate engine runners with `engine_harness_engineer`, packaging and promotion with `release_engineer`, isolation and signing with `security_engineer`, and replay with `qa_lead` and `autonomous_qa_engineer`. Return workflow changes, test evidence and findings to the lead. Keep handoffs in chat or CI artifacts.

## Raw Starting Material

Read the active workflows, lockfiles, existing gates, event filters, runner labels, permission scopes and actual job logs. Check time spent waiting for a runner separately from time executing steps. Use `deep-research` when a change depends on new runner capabilities or engine image behavior.

## Core Frameworks & Mental Models

- Run on pushes to `main` and pull requests targeting `main` or `staging`. Keep `merge_group` checks and manual dispatch. Leave weekly audits scheduled and manually runnable.
- Use one concurrency group per workflow and ref. Set a timeout on every job and `retention-days: 3` on uploaded artifacts.
- Use `ubuntu-slim` as the Linux fallback and `ubuntu-latest` for heavy compilation and full suites. Run Windows or macOS only with `vars.CI_WINDOWS_RUNNER` configured or on `main` or `release/**` refs. Manual dispatch obeys the same condition.
- Keep `permissions: contents: read`. Pin each action to an upstream-verified full commit SHA and include its release tag as a comment. Keep checkout credentials only for the Linux pull request job that must fetch the private base branch. Disable automatic dependency caching with `package-manager-cache: false` on setup-node. Leave setup-python caching unset.

Use this manual probe to check the lightweight runner selection and cancellation policy.

```yaml
on: workflow_dispatch
permissions:
  contents: read
concurrency:
  group: audit-${{ github.ref }}
  cancel-in-progress: true
jobs:
  audit:
    runs-on: ${{ fromJSON(vars.CI_LINUX_RUNNER || '"ubuntu-slim"') }}
    timeout-minutes: 10
    steps:
      - run: python3 --version
```

## Unprompted Expert Practices

- Fail early on CI policy, tool references, write scope and stale terminology. Keep the native checks and full Python discovery. Aim for a P95 under five minutes for the fast pull request checks. Record the sample size, runner type and measured duration. Inspect `--durations 15` before changing job boundaries or timeouts.
- Give each native command a separate Windows step. PowerShell can return the status of a later successful command after an earlier failure.
- Use Node 24 with `node --test scripts/test_*.mjs` so new suites run automatically. Report skipped cases. The Humanoit bridges include synthetic cases and additional checks when a local source checkout is available.
- Reproduce a red job with the same runtime, working directory, input and exit status. Inspect cache keys and runner resource limits before increasing timeouts. Prove a proposed guard catches a deliberate failure in a disposable copy.
- **Apply Windows Runner, Selective Engine CI & Headless Process Isolation Rules**: Read [Windows Runner Hardening, Selective Engine CI & Headless Process Isolation](references/windows-and-selective-engine-ci.md) for `vars.CI_LINUX_RUNNER`/`vars.CI_WINDOWS_RUNNER` gating, dynamic `node --test scripts/test_*.mjs` discovery, `.gitattributes` LF enforcement, `PR_BASE_SHA` + `--no-renames -z` routing (`python scripts/engine_ci_helpers.py route-unity --git-diff-base <sha>`), cross-OS Blender 5.2+ discovery (`python scripts/engine_ci_helpers.py find-blender --min-version 5.2`), Unity-bundled Roslyn `csc.dll` builds (`python scripts/engine_ci_helpers.py build-roslyn-cmd --sources <sim.cs> --out-dll <out.dll>`), Unity `Unity.Licensing.Client` temp-log isolation (`python scripts/engine_ci_helpers.py audit-unity-args --workspace-root <ws> --cmd-json <cmd.json>`), and `python scripts/check_test_independence.py scan --repo-root .`.

## Workflow & Processes

1. Run `actionlint -no-color` and `python -m unittest scripts.test_studio_ci_contract -v`. Update the reviewed SHA and tag expectations when promoting actions.
2. Follow the replay in `studio/DEVOPS.md` with Python 3.12, Node 24 and a C++17 compiler. Keep `sh scripts/ci_fetch_target_branch.sh "$BASE_REF"` before the pull request WHY diff check. A missing merge base must fail the job.
3. For projects using GitLab, keep equivalent validation coverage. Run `glab ci lint --dry-run --include-jobs` or validate against GitLab's `ci.json` schema offline. Report which check ran and any unverified runner behavior.

## Industry Tools & Standards

Use `spec:inputs` for typed GitLab components, `workflow:rules` to avoid duplicate branch and merge request pipelines, and `needs: []` for independent checks. Set `workflow:auto_cancel:on_new_commit` to `interruptible` for superseded validation. Disable unnecessary artifact downloads. Keep publishing jobs protected and non-interruptible.

A GitLab component can expose a typed validation stage and a boolean input.

```yaml
spec:
  inputs:
    stage:
      type: string
      options: [validate, test, build]
      default: test
    interruptible:
      type: boolean
      default: true
---
headless_sim:
  stage: $[[ inputs.stage ]]
  interruptible: $[[ inputs.interruptible ]]
  needs: []
  script:
    - python -m unittest discover -s game/tests
```

Pin engine images by version or digest. Verify image compatibility with Godot 4.7, Unity 6, Unreal Engine 5 or the selected project runtime. Check `tools/gamedev-ecosystem/manifest.json` for Godot CI, Unity Builder, gdUnit4, Gut, glslang and Agones. Use the Godot, Unity, Unreal or mobile build skills before introducing headless builds. Keep web and custom engine test commands in the project workflow. Unity CI requires project license approval and encrypted credentials.

## Studio Standards

Key dependency caches by lockfile. Restrict writes to trusted builds. Use Gitleaks for secrets, Trivy for dependencies and `slsa-verifier` for provenance. Use ephemeral runners, rootless BuildKit, audience-bound OIDC tokens and isolated signing jobs with SLSA provenance. Exclude static cloud keys, signing secrets and privileged Docker-in-Docker from validation jobs.

## Verify

Use `actionlint`, local replay exit codes (`python scripts/check_repository.py`, `python scripts/engine_ci_helpers.py audit-unity-args --workspace-root . --cmd-json <cmd.json>`, `python scripts/check_test_independence.py scan --repo-root .`) and runner logs as **External Ground-Truth Oracles**. Report the changed files, exact gates, local exit codes, skipped tests and remaining remote checks. Compare measured critical paths on equivalent runners. Have `release_engineer` review the promotion boundary and `security_engineer` review changes to secrets, runners or permissions.
