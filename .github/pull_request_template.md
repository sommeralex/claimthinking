## Summary

- What capability or fix does this branch introduce (`CT-xxx` if applicable)?

## Epistemic & Privacy Checklist

- [ ] No private PDFs, local databases (`.claimthinking/`), or secrets committed.
- [ ] `TLP:RED` data remains strictly localhost-only.
- [ ] All code, docs, comments, and UI strings are in English (`AGENTS.md`).
- [ ] `node --check src/claimthinking/viz/ui/app.js` passed (if UI changed).
- [ ] `PYTHONPATH=src python3 -m unittest discover -s tests -v` passed cleanly.
- [ ] Updated `docs/FEATURES.md` / `docs/IDEA_LOG.md` (and Home narrative if `>= 20` commits since sync).
