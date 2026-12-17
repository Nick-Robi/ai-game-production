# Contributing to AI Game Production

Thank you for contributing to the AI Game Production Studio template. Please read [GEMINI.md](GEMINI.md), [wiki/GOVERNANCE_CI_AND_COMPLIANCE.md](wiki/GOVERNANCE_CI_AND_COMPLIANCE.md), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before opening a pull request.

## Prerequisites

- **Python 3.12+** (zero third-party pip dependencies required for core governance and pipeline CLIs)
- **Node 24** (`node --check` and `node scripts/comment_rules.ts`)
- **Git** with submodules initialized when working on companion tool integrations:

```bash
git -c core.longpaths=true submodule update --init --checkout --depth 1
```

## Working Rules & Boundaries

1. **Keep studio tooling outside shipping builds**: Never copy authoring tools, `tools/*` submodules, or `tools/rehab/` into `game/` or `product/`.
2. **Code comments (`scripts/comment_rules.ts`)**: `scripts/*.py`, `scripts/*.ts`, and `scripts/*.mjs` enforce strict zero-slop rules—do not add docstrings, block comments, JSDoc, or narration comments; only single-line `WHY(<kind>):` rationales are allowed.
3. **Generated wiki indexes**: Never hand-edit `<!-- BEGIN GENERATED:... -->` tables in [wiki/COMMANDS_AND_SKILL_CALLS.md](wiki/COMMANDS_AND_SKILL_CALLS.md) or [wiki/AGENT_CATALOG.md](wiki/AGENT_CATALOG.md). Run `python scripts/wiki_sync.py index` after changing commands, agent frontmatter, skill frontmatter, script argparse flags, or CI workflows, and document new public symbols in [wiki/SCRIPTS_AND_FUNCTIONS.md](wiki/SCRIPTS_AND_FUNCTIONS.md).
4. **Asset & legal disclosures**: When a change adds or updates external, scraped, third-party, or AI-generated assets under `game/`, include the output of `python scripts/asset_pipeline.py legal-brief --format markdown` in [the pull request template](.github/PULL_REQUEST_TEMPLATE.md).
5. **Context budget**: Keep `GEMINI.md` at or below 120 lines / 1,200 tokens and each agent profile under `.gemini/agents/*.md` within 800 tokens (`python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`).

## Local Verification Checklist

Run these checks from the repository root before pushing:

```bash
python scripts/check_repository.py
python scripts/wiki_sync.py index --check
python scripts/model_efficiency.py audit
python scripts/model_efficiency.py sync-agents --check
python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
python scripts/studio_orchestrator.py audit-roster --format json
python scripts/studio_curator.py check
python scripts/shader_vfx_pipeline.py toolkit-audit
python scripts/studio_benchmark.py --strict
python -m unittest discover -s scripts -p "test_*.py" -v
node scripts/comment_rules.ts --strict .
node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs
python -IB tools/rehab/anti_slop_lint.py --repo .
```

When submodules are initialized locally, also run:

```bash
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
```

## License

Contributions to this repository are licensed under the [Apache License 2.0](LICENSE) (see also [NOTICE](NOTICE)).
