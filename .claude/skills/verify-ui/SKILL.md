---
name: verify-ui
description: Verify the Claimthinking Web Visualization Studio in a real headless browser after any change to src/claimthinking/viz/ui/ or to server endpoints the UI calls. Starts a throwaway server on the demo vault, visits every view in light and dark theme plus the Copilot drawer, and fails on console errors, exceptions, HTTP >= 400, horizontal overflow or any breach of docs/UI_GUIDELINES.md, in the app and in the static public demo (CLAUDE.md §4.4, §4.10, §5.3).
---

# verify-ui

Run this before calling any UI change done, and before marking a UI feature `verified` in `docs/FEATURES.md`.

## Steps

1. **Never reuse the researcher's running server or vault.** Port 8765 is usually their own server on their real vault. Copy the demo vault and use a free port:
   ```bash
   TMP="$(mktemp -d)" && git ls-files -z examples/exoplanet_vault | xargs -0 tar -cf - | tar -xf - -C "$TMP" && VAULT="$TMP/examples/exoplanet_vault"   # tracked demo files only: no caches, chat sessions or documents uploaded into the demo vault
   PYTHONPATH=src python3 -m claimthinking --vault "$VAULT" serve --port 8798   # run in background
   ```
   Wait until `curl -s -o /dev/null http://127.0.0.1:8798/` succeeds.
2. Run the check (Node >= 22, Chrome/Chromium; set `CHROME=` if it is not found):
   ```bash
   node .claude/skills/verify-ui/scripts/check_ui.mjs http://127.0.0.1:8798/ "$(mktemp -d)/ui-check"
   ```
   Exit code 0 = no console errors, exceptions, HTTP errors or horizontal overflow across all `.nav-tab[data-view]` views in both themes and the Copilot drawer, plus the interaction checks: graph nodes, hypothesis card, glossary, reader, the upload drop zone visible without clicking in "1 Collect & Read", labelled axes in Check, the app and local-AI status in the upload card, a simulated lost connection during upload that must offer Try again and succeed on retry, and top bars not clipped at 1280 / 1440 / 1920 px with a long project name (the Ask AI button must not cover the footer). It also counts visible words above the fold per view (budget 150, temporary caps for views not reworked yet; never raise a cap), checks that Home blocks share one column and that no empty page sits below the footer, checks the hypothesis list (one row each, one action menu, row opens the card), the paragraph menu in the reader, the Combine dialog (with a canned AI answer held back 1.5 s, never a real one), and holds the local-AI status endpoints for 1.5 s to check that the clicked control shows a spinner and a working label (CLAUDE.md section 4.9). It never asks the local AI to generate text or load a model.
3. Run the design audit (docs/UI_GUIDELINES.md, CLAUDE.md section 4.10) on the app, then on the public website build:
   ```bash
   OUT="$(mktemp -d)"
   node .claude/skills/verify-ui/scripts/design_audit.mjs http://127.0.0.1:8798/ "$OUT/audit"
   CLAIMTHINKING_DEMO_OUT="$OUT/demo" python3 scripts/build_vercel_demo.py   # tracked files only; never deploy
   (cd "$OUT/demo" && python3 -m http.server 8799 --bind 127.0.0.1) &   # run in background
   node .claude/skills/verify-ui/scripts/design_audit.mjs http://127.0.0.1:8799/ "$OUT/audit-demo"
   ```
   Exit code 0 = every measurable guideline rule holds in every view, both themes, all sub-tabs with accordions open, the Tools menu, the assistant drawer, the hypothesis editor, two link cards on the Evidence Map and fourteen dialogs (including the 14-page demo PDF reader). Exit 1 lists each violation with rule, element and view (full list in `design-audit.txt`); exit 2 means it found no app. Fix the page, not the rule. Change a rule only together with docs/UI_GUIDELINES.md.
4. **Look at the screenshots** of the views you changed (`light-<view>.png`, `dark-<view>.png`, `*-copilot.png`, and the audit's `audit-*.png` for dialogs and the editor). The scripts cannot judge contrast, truncation, or unclear wording; you must. Use the three questions in docs/UI_GUIDELINES.md section 8.
5. Stop both servers.

## Reporting

- Report the script's last lines verbatim, plus what you saw in the screenshots.
- If the script failed, say so with the problem lines. Do not mark anything `verified`.
- The script does not send Copilot messages (that would hit the researcher's local Ollama). For Copilot changes, also send one message through the UI or `POST /api/assistant/chat` and check the persisted session under `<vault>/.claimthinking/sessions/`.
