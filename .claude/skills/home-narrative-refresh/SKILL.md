---
name: home-narrative-refresh
description: Refresh the Home page narrative (hero motto, lead, chapter pitches) in plain language for researchers when 20 or more commits have landed since the home-narrative-sync anchor in docs/FEATURES.md, or after a major milestone (CLAUDE.md §5.6). Advances the anchor afterwards.
---

# home-narrative-refresh

## 1. Is a refresh due?

```bash
PYTHONPATH=src python3 -c "from pathlib import Path; from claimthinking.project_status import parse_home_sync_status as f; print(f(Path('docs/FEATURES.md'), Path('.')))"
```

Due if `refresh_due` is true, or the researcher asks, or a milestone shipped.

## 2. Gather what changed

```bash
ANCHOR=$(grep -o 'home-narrative-sync: [a-f0-9]*' docs/FEATURES.md | awk '{print $2}')
git log --oneline "$ANCHOR"..HEAD
grep -n 'built_local\|verified\|released' docs/FEATURES.md
```

Only features with status `verified` or `released` may be promoted on Home. `built_local` may appear only as "coming soon" or not at all.

## 3. Rewrite for researchers, not developers

Where the text lives:
- Hero: `.scrolly-headline`, `.scrolly-lead` and the start buttons in `src/claimthinking/viz/ui/index.html` (the kicker line was removed in CT-B18 to stay within the word budget).
- No metric chips above the story (owner, 2026-12-08): every figure stands inside its chapter (`pillText`), where it is explained.
- Chapters: `buildHomeChapters()` in `app.js`.
- README tagline (line under `# Claimthinking`).

The motto is **"Every hypothesis, tested on every page."** (IDEA_LOG 2026-12-05). Keep it unless the researcher decides otherwise; adapt the lead and chapters around it. The three pillars the Home page must carry: hypotheses (own, collaborators', AI's) laid over one or many documents; word-for-word verification with contradictions weighted first; local-first AI with frontier models only by choice.

Rules: the first screen stays within the verify-ui word budget (visible words above the fold); every number has a noun and a one-line meaning; no unexplained abbreviations (TLP, ACH, num_ctx, MoE) in headings; one primary visual per screen; long detail goes into `<details>`. Run the `plain-language-pass` skill on the result.

## 4. Verify and advance the anchor

1. Run the `verify-ui` skill.
2. Set `<!-- home-narrative-sync: <short HEAD hash> <YYYY-MM-DD> -->` in `docs/FEATURES.md` to the commit that contains the refresh.
3. Log the refresh with the `log-feature-idea` skill.
