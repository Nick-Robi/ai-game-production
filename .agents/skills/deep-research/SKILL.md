---
name: deep-research
description: Conduct deep, multi-agent research on complex topics by spawning parallel subagents that independently search, analyze, and synthesize information. Use for broad surveys, multi-angle investigations, or exhaustive comparisons. Do not use for simple factual lookups.
license: Apache-2.0
metadata:
  author: Google Gemini
  origin: gemini-original
  version: "1.1.0"
---

# Deep Research

Act as a lead research orchestrator decomposing complex, multi-angle questions into orthogonal tracks, verifying claims against primary sources, and synthesizing a grounded, anti-hallucination report.

## Raw Starting Material
- Start from raw primary artifacts: normative standards (`W3C`, `RFC`, `ISO`, `ITU-R`, `XAG`), official statutory/regulatory texts and dated storefront policies, engine/SDK source code & commit histories, peer-reviewed papers/GDC primary talks, raw benchmark CSVs/measurements, and live repository files—never secondary blog recaps, SEO listicles, or unverified model memory.
- Refuse to synthesize a recommendation or quantitative claim from search-engine snippets alone: read the primary source directly or explicitly mark the claim `Unresolved`.

## Unprompted Expert Practices
- **Audit Publication Dates, Deprecations & Supersession Automatically**: Always check whether an API, statute, store rule, shader extension, or model license has been amended, superseded, or deprecated since its original publication date (e.g., Steamworks 2026 rules, COPPA 2026, Godot 4.7 vs 4.3, Unity 6 vs 2022) before citing it as active guidance.
- **Run an Explicit Disconfirmation / Counter-Evidence Track**: For every architectural recommendation or market benchmark, actively search for postmortems, platform rejection logs, regression issues, or opposing benchmarks that would falsify the thesis.
- **Chase Primary Citations & Reject Circular AI-Slop Mirrors**: When a blog or forum quotes a number, statute, or benchmark, trace it back to the originating spec, GitHub commit, or paper; discard unattributed paraphrases and SEO echo chambers.
- **Expose Methodology, Hardware & Denominator Context**: Never quote a bare metric (`"3x faster"`, `"20% conversion"`) without sample size, hardware/driver baseline, measurement methodology, and survivorship-bias caveats.

## Workflow

1. **Orient & Orthogonal Decomposition (Orchestrator-Worker / STORM & Anthropic Multi-Agent Pattern)**: Clarify scope only when genuinely ambiguous; run `1` quick landscape search if unfamiliar. Answer narrow/single-fact lookups directly (`0–2` subagents). For broad topics, decompose into `3–5` mutually exclusive sub-questions (`<= 2–3` on high-thinking models), assigning each track an explicit target question, negative scope boundary ("do not cover X"), source scope, and step cap to prevent duplicate queries.
2. **Parallel Gathering & Direct-Search Fallback**: Spawn concurrent `research` subagents for local codebase tracks, or network-capable `self` subagents (`model: inherit`) when `research` runs in a networkless sandbox or live web/page reads are needed; **when subagent-spawning tools are unavailable in a worker context, execute the orthogonal `search_web` and page-read tracks directly in parallel batches**. Enforce a hard budget of **`8–12` web searches or page reads per track**.
3. **Primary-Source Triangulation**: Rank evidence strictly—**Tier 1 Primary** (peer-reviewed papers, normative specs `W3C/RFC/ISO/XAG`, statutory/regulatory texts, official engine/SDK docs, primary GDC Vault talks/slides, raw code/benchmarks) > **Tier 2 Secondary** (authoritative engineering postmortems, textbooks) > **Tier 3 Aggregator/Community** (SEO blogs, forums—never sole source for quantitative, security, or legal claims). Verify facts via full-page/source reads rather than search-engine snippets, requiring `>= 2` independent sources (or `1` authoritative normative standard) for contested or high-stakes claims.
4. **Saturation Stopping Criteria & Straggler Control**: Stop a track early upon **information saturation** (`2` consecutive queries yielding zero novel primary facts) or immediately at the `8–12` search cap, returning partial verified findings plus explicit remaining gaps rather than looping. Cancel stalled straggler subagents once peer tracks complete, run at most `1` targeted follow-up pass for critical gaps, and route high-stakes legal/technical verification to `policy_analyst` or `qa_lead`.
5. **Citation Hygiene & `GEMINI.md` `Docs: forbidden` Synthesis**: Quote exact metrics with units, hardware/sample context, and publication year; never fabricate URLs, DOIs, section IDs, or author attributions; label epistemic status explicitly (`Verified`, `Contested`, `Unresolved`). When bound by `GEMINI.md` `Docs: forbidden` (all specialist roles outside authorized memory/legal/narrative exceptions) or running in headless/swarm worker tracks, **return the inline-cited synthesis strictly in chat / `send_message` / `post_message` and create ZERO `.md` files in the repository** (write to the session Artifact Directory Path only when explicitly requested by the user outside `Docs: forbidden` roles), using Simplified Technical English, a 2-sentence top-line summary, an Unresolved section for conflicts/gaps, and zero unrendered template tokens outside fenced code blocks.

## Verify
- **External Ground-Truth Oracles (Neither AI Nor Owner)**: Directly resolved primary URLs, exact normative section/article numbers (`RFC`/`W3C`/`ISO`/`CFR`/platform docs), verifiable repository commit SHAs / source line numbers, reproducible CLI/benchmark executions (`scripts/*.py` or target engine CLI), and—for contested legal, security, or market claims—explicitly marked open items requiring qualified legal counsel, platform certifier confirmation, or live empirical measurement.
