---
name: log-feature-idea
description: Record work in docs/FEATURES.md and docs/IDEA_LOG.md in the format CLAUDE.md §1.2-1.3 requires. Use after building or changing a feature, when the researcher shares a hypothesis, design preference, naming nuance or strategic question, or when you uncover a trade-off or failure mode.
---

# log-feature-idea

## IDEA_LOG.md entry

Insert **above** `## Open Questions for Next Review`, newest last among entries, separated by `---`:

```markdown
## YYYY-MM-DD — <Short title naming the decision, not the activity>

- **Date:** YYYY-MM-DD
- **Active Model:** <human-readable name of the model you are, e.g. Claude Opus 5.5>
- **Topic / Tags:** `tag-one`, `tag-two`
- **User Prompt / Core Idea:** <what the researcher asked or proposed, in English, in their terms>
- **Synthesis & Architectural Implications:**
  - <decision and why>
  - <bugs or risks found, honestly, including ones not fixed>
- **Status / Linked Files:** `<status>` + [`file`](../path) links, feature ID(s).
```

Rules: English only, even if the conversation was in German. Record what was rejected and why, not only what was built. Never invent numbers; quote measured values with model tag and hardware.

## FEATURES.md row

One row per capability: `| **CT-xxx** | Name | Theme | module paths | status | what it does. Verify: <command>. Open gaps: <...> |`

Backlog row (§6): `| **CT-Bxx** | Task | Theme | P1/P2/P3 | status | why / notes |`. Theme is one of `ROADMAP_THEMES` in `src/claimthinking/project_status.py`; priority follows impact for researchers (CLAUDE.md §6.1): `P1` Next, `P2` Soon, `P3` Later, `-` once done. The Project page roadmap reads both, and `tests/test_project_status.py` fails on a row without a known theme or an open row without a priority.

- New ID = highest existing `CT-` number + 1 (`grep -o 'CT-[0-9]*' docs/FEATURES.md | sort -t- -k2 -n | tail -1`).
- Status ladder: `planned` → `in_progress` → `built_local` → `verified` → `released`.
- `verified` only if the tests / checks / browser inspection ran **after the final edit** and passed completely. Tested only with mocks? Say so in "Open gaps".
- `released` only after an explicit deployment the researcher triggered.

## Also check

- Home comparison table (`docs/FEATURES.md` §7): link every new `CT-0xx` from a row (it then shows "Next release" until the feature is built) or add it to `<!-- usp-exempt: ... -->`. `tests/test_project_status.py` fails otherwise. Keep competitor cells neutral and factual.
- `<!-- home-narrative-sync: ... -->` anchor: if this work is a milestone, run the `home-narrative-refresh` skill.
- Rules are written only in `AGENTS.md`. `CLAUDE.md`, `GEMINI.md` and `.cursorrules` are stubs that import or point to it; never copy rule text into them (`tests/test_sessions.py` checks this).
