# Security Policy

## Supported Versions

Security fixes apply to the active `main` and `staging` branches of this repository.

## Reporting a Vulnerability

Please report security issues privately through GitHub Security Advisories rather than opening a public issue:

- <https://github.com/Nick-Robi/ai-game-production/security/advisories/new>

Include reproduction steps, affected files or scripts, and any proof-of-concept command or payload. Reports receive an initial acknowledgement as soon as maintainers review the advisory.

## Repository Security Boundaries

- **No unsafe deserialization**: Model pipelines require `.safetensors` weights and block untrusted `pickle`/`.ckpt`/`.pt` deserialization (`scripts/asset_pipeline.py`).
- **Secrets & credentials**: Never commit API keys, cloud signing keys, `.env` secrets, or wiki push tokens (`WIKI_PUSH_TOKEN` belongs only in CI secrets).
- **Authoring vs. shipping boundary**: `tools/*` submodules and `tools/rehab/` remain strictly quarantined outside `game/` and shipping artifacts.
- **Game runtime threat model**: See [studio/SECURITY.md](studio/SECURITY.md) for the STRIDE matrix, `UUIDv7` double-entry ledger, and Passkeys/OAuth 2.1 PKCE guidance for generated games.
