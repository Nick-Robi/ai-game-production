# Model routing and token budgets

Profiles use `model: inherit` with a `capability_tier` and `thinking_level`. The [model catalog](../studio/model_catalog.json) supplies advisory defaults. With `gemini_first_adaptive` and `autonomous_cross_family_routing` enabled, heads can select a different provider for specialist work or independent review. An explicit “Gemini only” request always takes precedence.

## 1. Capability tiers and model references

### 1.1 Role defaults

| Tier | Thinking | Tasks | Gemini | Cross-family examples |
|---|---|---|---|---|
| `frontier_reasoning` | High | Direction, curation, security, policy, QA and telemetry | `gemini-4-neon` for direction and curation, `gemini-4-carbon` for audits | `claude-opus-5-5`, `claude-fable-5-2`, `gpt-6.3-astra`, `grok-4.7` |
| `frontier_coding` | Medium, escalate to high | Simulation, networking, shaders, rigs and economy systems | `gemini-4-neon` | `claude-opus-5-5`, `gpt-6.2-sol`, `grok-4.7` |
| `frontier_multimodal` | Medium | Art, UI, cinematics, audio, voice and narrative | `gemini-4-carbon` with `gemini-4-neon` as fallback | `claude-sonnet-5-5`, `gpt-6.3-astra`, `grok-4.7` |
| `balanced_workhorse` | Medium | Level design, animation, independent QA and playtesting, release operations and CLI automation | `gemini-helium` for independent tasks, `gemini-3.8-flash` for CLI and CI, `gemini-4-hydrogen` for compatibility | `claude-sonnet-5-5`, `gpt-6.2-sol`, `grok-4.20-multi-agent` |
| `fast_throughput` | Low | Asset screening, localization and newcomer playtests | `gemini-3.5-flash-lite` | `claude-haiku-5-5`, `gpt-6-luna`, `grok-4.20` |

### 1.2 Gemini availability and rates

[Google released Helium on December 18, 2026](https://ai.google.dev/gemini-api/docs/changelog#12-18-2026). Its exact ID is `gemini-helium`. [Helium](https://ai.google.dev/gemini-api/docs/models/gemini-helium) has a shared 1M-token context, a 65,536-token default per request and five thinking levels (`minimal`, `low`, `medium`, `high` and `xhigh`). Studio workhorse profiles use `medium`. Helium supports implicit caching only.

The [Gemini API pricing table](https://ai.google.dev/gemini-api/docs/pricing) lists these standard paid rates in USD per million tokens on December 26, 2026. Output includes thinking tokens. Check the current schedule before budgeting a run.

| Model | Input | Cached input | Output |
|---|---:|---:|---:|
| `gemini-4-neon` | $3.00 | $0.15 | $15.00 |
| `gemini-4-carbon` | $4.00 | $0.20 | $20.00 |
| `gemini-helium` | $1.50 | $0.075 | $7.50 |
| `gemini-4-hydrogen` | $1.50 | $0.075 | $7.50 |
| `gemini-3.8-flash` through Dec 31 | $0.75 | $0.075 | $3.75 |
| `gemini-3.8-flash` from Jan 1, 2027 | $1.50 | $0.15 | $7.50 |
| `gemini-3.5-flash-lite` | $0.30 | $0.03 | $2.50 |
| `gemini-3.1-pro-preview` fallback, prompts up to 200K | $2.00 | $0.20 | $12.00 |

#### Deprecated routes

- [Google retired `gemini-4-argon` on December 15](https://ai.google.dev/gemini-api/docs/deprecations). Existing projects route to Carbon at Carbon rates. New projects cannot use Argon.
- [OpenAI deprecated `gpt-5.3-codex` on October 1](https://developers.openai.com/api/docs/deprecations) and schedules shutdown for April 1, 2027. Use `gpt-6.2-sol` for coding, CI and engine harnesses.
- `model_efficiency.py audit` fails on deprecated task defaults, fallbacks and provider alternatives. It also reports deprecated profile pins, tier examples and fallback-order entries under `deprecated_pins`. The resolver skips retired Gemini candidates and rejects deprecated overrides. Existing bans on `gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.*`, `o3`, `o4-mini`, `grok-3` and `grok-code-fast-1` still apply.

### 1.3 Cross-family alternatives

[Anthropic released Opus and Sonnet 5.6 on December 21](https://platform.claude.com/docs/en/release-notes/overview#december-21-2026). Both are still within the seven-day review period as of December 26. Keep the 5.5 references. Before changing endpoints, test stable system prompts, tool lists and conversation history, delayed thinking summaries and the `schema_enforcement_failed` stop reason. Check Opus retention eligibility. Sonnet 5.6 keeps thinking on and defaults to medium effort.

| Provider | Model ID | Pricing (In / Cached / Out per 1M) | Suggested Swarm / Delegation Use Case |
|---|---|---|---|
| **Anthropic** | `claude-fable-5-2` | `$8.00` / `$0.20` / `$40.00` | Escalation for formal security reviews, policy/legal audits, and deep QA sign-off |
| **Anthropic** | `claude-opus-5-5` | `$4.00` / `$0.20` / `$20.00` | Second-opinion frontier architecture, multi-file gameplay/netcode coding, executive review |
| **Anthropic** | `claude-sonnet-5-5` | `$2.00` / `$0.10` / `$10.00` | High-craft UI/frontend polish, narrative dialogue voice, balanced swarm workers |
| **Anthropic** | `claude-haiku-5-5` | `$0.10–$0.50` / `$0.01–$0.05` / `$0.50` | Ultra-low-cost bulk classification, localization checks, novice FTUE checks |
| **OpenAI** | `gpt-6.3-astra` / `gpt-6.2-astra` | Tiered API pricing | Deep mathematical/econometric proofs, security threat modeling, orchestration second opinions |
| **OpenAI** | `gpt-6.2-sol` | Tiered API pricing | Coding, cross-engine implementation, CI and engine harnesses |
| **OpenAI** | `gpt-5.4` | `$2.50` / `$0.25` / `$15.00` | `1.05M` context deep research, multimodal computer-use, visual/design critique |
| **OpenAI** | `gpt-6-luna` / `gpt-5-mini` | `$0.25` / `$0.025` / `$2.00` (5-mini) | High-volume structured extraction, JSON schema verification, L10n checks |
| **xAI** | `grok-4.7` | `$2.00` / `$0.50` / `$6.00` (500K ctx) | Cost-efficient output tokens for coding, live-market publishing research, fast critiques |
| **xAI** | `grok-4.20` / `grok-4.20-multi-agent` | `$1.25` / `$0.20` / `$2.50` (1M–2M ctx) | Massive-context (up to 2M) parallel swarm sweeps, adversarial chaos fuzzing, soak-log triage |

## 2. Resolving and auditing roles

[The resolver](../scripts/model_efficiency.py) reads the catalog and agent profiles. [Routing tests](../scripts/test_model_efficiency.py) and [model availability tests](../scripts/test_current_models.py) cover policy, current defaults and offline discovery.

### 2.1 Choosing a model

Without an availability list or a pin, the resolver returns `inherit`. With an availability list, it tries the role's default first, then tier preferences and fallbacks. Explicit tier and model requests take priority. Use `--provider` to select a provider for an independent review.

```bash
python scripts/model_efficiency.py resolve --role game_programmer
python scripts/model_efficiency.py resolve --role level_designer --available-models gemini-helium,gemini-4-hydrogen
python scripts/model_efficiency.py resolve --role art_director --available-models gemini-4-carbon,gemini-4-neon
python scripts/model_efficiency.py resolve --role ci_expert --provider openai
python scripts/model_efficiency.py resolve --role game_programmer --provider claude --prompt "gemini only audit"
```

### 2.2 Checking availability

`sync-gemini` requires the assigned AI Studio `GEMINI_API_KEY`. It exits with code 2 if the key is missing. An online curator scan skips this optional check without the key. For offline testing, pass `--mock-response` with a local models fixture and `--output` with a disposable cache path.

```bash
python scripts/model_efficiency.py sync-gemini
python scripts/model_efficiency.py sync-agents --check
```

Live sync requests `GET https://generativelanguage.googleapis.com/v1beta/models` and writes `.gemini/available_models.json` after a successful listing. New IDs appear under `new_unregistered_models`. To restore inherited profiles, run `sync-agents --apply`. Use `sync-agents --pin-models --apply` only for intentional pins.

### 2.3 Local and CI checks

[Studio CI](../.github/workflows/studio-ci.yml) runs on pushes to `main`, pull requests targeting `main` or `staging`, merge groups and manual runs. [The model workflow](../.github/workflows/model-efficiency-check.yml) runs Mondays at 14:00 UTC and on manual dispatch. Catalog age beyond 90 days and new model IDs remain advisory.

```bash
python scripts/model_efficiency.py audit
python scripts/model_efficiency.py sync-agents --check
python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
python -m unittest scripts.test_current_models scripts.test_model_efficiency -v
```

## 3. Token budgets

The December 26 report counted 43 agent profiles totaling 22,049 estimated tokens, averaging 512 each. The largest, `game_programmer.md`, used 744 of the 800-token allowance. `GEMINI.md` used 1,185 of 1,200 tokens. Rerun `token-report` after profile or governance changes.

Load the primary skill and only the references needed for the current task. Keep shared instructions ahead of changing task data to support prompt caching. Review the [MCP configuration](TOOLS_AND_MCP.md) before enabling additional tool schemas. Use the thinking level in the role profile unless the task warrants escalation.
