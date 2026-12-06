# Contributing & Branch Management Policy

Claimthinking welcomes external contributors, domain scientists, and supervised AI-assisted enhancements while strictly protecting epistemic integrity, test stability, and user privacy (`TLP:RED`).

## Branching Model

- **`main`** — Protected integration branch. All commits on `main` must pass the offline test suite and JS checks. **Direct pushes or unreviewed bot commits to `main` are prohibited.**
- **`feat/<ct-id>-<slug>`** — New user-facing capabilities, benchmarks, connectors, or UI features.
- **`fix/<slug>`** — Bug fixes and deterministic linter/verifier refinements.
- **`docs/<slug>`** — Specifications, English translations, guides, and governance updates.
- **`ai-draft/<slug>`** — Sandboxed feature specifications or candidate patches drafted locally via Claimthinking's self-aware Research Copilot or MCP agents. Always reviewed by a human maintainer before merge.

## Parallel Agent Sessions

Several agent sessions may work at the same time (CLAUDE.md §5.8, CT-059):

1. **Register first, in your own worktree:** `python3 scripts/sessions.py start --topic "<topic>" --worktree-branch feat/<id>-<slug>`. You get your own worktree under `.claude/worktrees/`, your own branch and your own ports. Use those ports for every server you start; never 8765 (the owner's app).
2. **Commit only your own changes,** with explicit paths (never `git add -A`). If a worktree is shared after all (`--share`, only with the owner's agreement), stage only your own hunks and never leave files staged: one index is shared, so staged files of one session end up in the other session's commit or block it. `sessions.py status` lists staged files per worktree.
3. **Sign off:** `python3 scripts/sessions.py finish --note "<what was done>"`. The last session to sign off gets a merge plan (order, trial-merge conflicts, uncommitted or staged work, sessions with no sign of life for 90 minutes) and proposes to the owner to merge all open branches. The script never merges.

## Required Pull Request Checks

1. Keep all repository documentation, code, UI copy, and tests in **English** per [`AGENTS.md`](AGENTS.md).
2. Run UI & unit verification cleanly:
   - `node --check src/claimthinking/viz/ui/app.js`
   - `PYTHONPATH=src python3 -m unittest discover -s tests -v`
3. Verify **no confidential research data** (`*.pdf` inside user vaults, `.claimthinking/`, API keys, `.env`) is staged.
4. Update [`docs/FEATURES.md`](docs/FEATURES.md) and [`docs/IDEA_LOG.md`](docs/IDEA_LOG.md); trigger a semi-automatic Home narrative pass if ≥ 20 commits have elapsed since the `home-narrative-sync` anchor.
