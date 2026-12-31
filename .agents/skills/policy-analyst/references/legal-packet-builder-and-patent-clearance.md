# Legal Packet Builder & Structured Patent-Clearance Methodology

Load this reference when preparing owner-authorized counsel packets (`M5/M6`), running element-by-element patent clearance assessments, or building reproducible private offline PDF/ZIP legal review bundles.

## 1. Mandatory Non-Legal-Opinion & Commercial-Release Hold Banner

- Every patent clearance matrix, IP review memo, and counsel packet MUST open with an explicit banner stating:
  1. Engineering/research preparation only — **not qualified legal advice or a freedom-to-operate opinion**.
  2. **Commercial Release HOLD** until licensed IP/privacy counsel reviews the cited statutes, patent claims, and registry searches and signs off in writing.
  3. Keep all internal legal packets strictly inside private, non-fork repositories and never publish drafts publicly.

## 2. Structured Element-by-Element Patent & Clean-Room IP Clearance

- **Claim-Element Analysis (Never Theme-Based)**: Compare concrete technical system steps element-by-element against each independent patent claim plus a **doctrine-of-equivalents** check. Never dismiss a patent merely because the game's art theme or genre differs.
- **Standardized 5-Tier Risk Taxonomy**: Classify every audited subsystem strictly as `Low`, `Monitor`, `Moderate`, `High`, or `Critical`.
- **Reopen Triggers**: Every `Low` or `Monitor` determination MUST list concrete `"What would reopen the question"` triggers (e.g., switching cloth solvers, adding runtime sculpting, entering a new territory, or changing monetization mechanics).
- **Pre-M6 Registry Search Scope**: Document dated pre-M6 search queries and hit tables across **USPTO**, **J-PlatPat**, and **EPO** prior to commercial launch.
- **Explicit Active-Patent Avoidance List**:
  - **`US11270041B2` (Runtime XPBD Cloth / Hair Simulation)**: Hard-block runtime shipping of XPBD layered cloth or WebGPU XPBD hair solvers (`symplect3d` runtime cloth, `any-hair` WebGPU XPBD). Use clean-room analytical damped springs (`FastSpringBone` / `NatuPy` ROM) or pre-baked/paused homeomorphic Hermite FFD sizing instead.
  - **`US10586401B2` (Regularized Kelvinlets Elastic Deformation)**: Hard-block Regularized Kelvinlets formulations in runtime elastic character/face touch or sculpting systems. Use clean-room Cholesky/sheet elastic solvers verified against independent mathematical derivations.

## 3. Private Two-Pass Offline Playwright PDF & Reproducible Allowlisted Legal ZIP

When compiling markdown legal chapters and compliance registers into a counsel-ready packet (HTML + PDF + ZIP):

1. **Private CI Guard**: Gate automated legal-packet export workflows behind `github.event.repository.private && !github.event.repository.fork`, same-repo PRs only, sparse checkout of the allowlisted legal folder only, `persist-credentials: false`, and `retention-days: 3`.
2. **Strict HTML & Link Sanitization**:
   - Strip raw inline HTML tags and all external `<img>` references before rendering.
   - Allow ONLY public `https://` citations or intra-packet `#anchor` links. Convert internal repository-relative links (`../...`) into inert `<span>` elements so internal codebase paths never leak as broken hyperlinks in the counsel PDF.
3. **Two-Pass Offline Chromium PDF Generation**:
   - Launch headless Chromium with `offline=True`, `java_script_enabled=False`, and `page.route("**/*", lambda route: route.abort())` so zero network requests or script side-effects occur.
   - **Pass 1**: Render packet HTML to PDF and parse real chapter page numbers directly from PDF named destinations (`pypdf`).
   - **Pass 2**: Inject exact Pass-1 page numbers into the Table of Contents, re-render PDF, attach bookmarks/outline, and assert page-number stability across Pass 1 -> Pass 2.
   - **Windows Ligature Testing (`NFKC`)**: Always apply `unicodedata.normalize("NFKC", extracted_text)` in PDF verification tests because Windows Chromium encodes ligatures such as `fi` into single Unicode ligature glyphs (`U+FB01`).
4. **Reproducible Allowlisted Legal ZIP & TOCTOU Integrity**:
   - Include ONLY explicitly allowlisted chapter sources, registers, HTML, PDF, and `SHA256SUMS.txt`.
   - Set fixed `ZipInfo` timestamps (`date_time`) and normalized POSIX permissions (`external_attr`) for byte-identical reproducible builds.
   - Reject symlinks/junctions across all input and staging paths.
   - Snapshot input file bytes/digests **before and after** build (TOCTOU equality guard), read back every archived member for byte-exact verification against `SHA256SUMS.txt`, and promote outputs via atomic staged `os.replace` with rollback on error.

## 4. Automated Pre-Packet Compliance Oracles

- `python scripts/release_compliance_pipeline.py audit-sbom <sbom.json> --target <pc|mobile|console>` (recursive nested CycloneDX walk + `UNKNOWN`/`NOASSERTION`/`NONE` SPDX hard-block)
- `python scripts/release_compliance_pipeline.py audit-ai-compliance --project-root . --target-regions US,EU,UK,KR` (literal `true` C2PA signatures + EU/UK/KR minimum territorial floor preservation)
- `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share` (preprocessor-branch-aware `#if ALT_TESTER && DEVELOPMENT_BUILD` guard check)
- `python scripts/research_tracker.py audit --project-root .` (patent/NC/zero-pickle research ledger gate)
