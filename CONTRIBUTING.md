# Contributing & Branch Management Policy

Claimthinking welcomes external contributors, domain scientists, and supervised AI-assisted enhancements while strictly protecting epistemic integrity, test stability, and user privacy (`TLP:RED`).

## Branching Model

- **`main`** — Protected integration branch. All commits on `main` must pass the offline test suite and JS checks. **Direct pushes or unreviewed bot commits to `main` are prohibited.**
- **`feat/<ct-id>-<slug>`** — New user-facing capabilities, benchmarks, connectors, or UI features.
- **`fix/<slug>`** — Bug fixes and deterministic linter/verifier refinements.
- **`docs/<slug>`** — Specifications, English translations, guides, and governance updates.
- **`ai-draft/<slug>`** — Sandboxed feature specifications or candidate patches drafted locally via Claimthinking's self-aware Research Copilot or MCP agents. Always reviewed by a human maintainer before merge.

## Required Pull Request Checks

1. Keep all repository documentation, code, UI copy, and tests in **English** per [`AGENTS.md`](AGENTS.md).
2. Run UI & unit verification cleanly:
   - `node --check src/claimthinking/viz/ui/app.js`
   - `PYTHONPATH=src python3 -m unittest discover -s tests -v`
3. Verify **no confidential research data** (`*.pdf` inside user vaults, `.claimthinking/`, API keys, `.env`) is staged.
4. Update [`docs/FEATURES.md`](docs/FEATURES.md) and [`docs/IDEA_LOG.md`](docs/IDEA_LOG.md); trigger a semi-automatic Home narrative pass if ≥ 20 commits have elapsed since the `home-narrative-sync` anchor.
