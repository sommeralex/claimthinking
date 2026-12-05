---
name: claimthinking-ui-standards
description: >-
  Use this skill whenever editing the Claimthinking Visualization Studio frontend
  (`index.html`, `styles.css`, `app.js`) or `viz/exporter.py` to enforce
  progressive disclosure, clickable Home navigation, URL hash routing, non-blocking
  toasts, and UI regression checks.
---

# Claimthinking UI & Web Ergonomics Standards

Follow these rules whenever modifying the web interface under `src/claimthinking/viz/ui/`.

## Core UX Requirements

1. **Clickable Brand & Deep Links:** The header logo (`#brandHomeBtn`) must remain an accessible `<a href="#home">` link returning to `#home`, and view tabs must update `window.location.hash` + handle `hashchange`.
2. **Progressive Disclosure First:** Keep default cards scannable (single header + concise summary or visual). Move long explanations, raw quotes, and secondary metadata into `<details class="disclosure">` accordions, sub-tabs, or modals.
3. **Non-Blocking Feedback:** Never call native `alert()` or `confirm()`. Use `showToast(message, kind)` via `#toastRegion` and support `Escape` + `/` / `Cmd+K` shortcuts cleanly.
4. **Live Feature Sync:** Update [`docs/FEATURES.md`](../../../docs/FEATURES.md) so the `#view-home` Scrollytelling overview and `#view-project` tracker stay automatically synchronized.

## Verification Checklist

1. Run syntax check: `node --check src/claimthinking/viz/ui/app.js`
2. Rebuild static Vercel snapshot: `PYTHONPATH=src python3 -S scripts/build_vercel_demo.py`
3. Run DOM ID parity and full tests: `PYTHONPATH=src python3 -m unittest discover -s tests -v`
4. Inspect live UI at `http://127.0.0.1:8765` across Light and Dark themes when Chrome remote debugging is active.
