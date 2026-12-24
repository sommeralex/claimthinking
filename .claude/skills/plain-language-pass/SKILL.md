---
name: plain-language-pass
description: Check researcher-facing UI text in src/claimthinking/viz/ui/ (labels, badges, buttons, tooltips, empty states, metric chips) so a first-time researcher understands it without asking. Use after adding or changing any visible string, and as part of home-narrative-refresh.
---

# plain-language-pass

The reader is a researcher who has never seen the codebase. Every visible string must answer "what is this, and what does it mean for me?" on its own.

## Find the strings you touched

```bash
git diff -U0 -- src/claimthinking/viz/ui | grep -E '^\+' | grep -vE '^\+\+\+' | grep -oE '>[^<>{}]{3,}<|textContent = [^;]+|title="[^"]+"|`[^`]{3,}`' | sort -u
```

## Rules (with real examples from this project)

| Rule | Wrong | Right |
|---|---|---|
| A number needs a noun and a meaning | `2 Local-Only` | `3 private items` + tooltip `1 paper, 1 claim, 1 hypothesis — read only by AI on this computer` |
| No private abbreviations | `4H / 6P` | `4 hypotheses · 6 papers` |
| No nested or unexplained scores | `(5/6 (83%))`, `95% top` | `passed 5 of 6 test tasks`, `Best local model scored 95% on our test tasks` |
| Buttons say the action | `Ask Self-Aware Assistant` | `Send` |
| Internal terms only after the plain term | `TLP:RED · Localhost Only` | `Private · leaves only if you allow it` (TLP:RED in tooltip) |
| Say how sure a number is | `9% · est` | `9% · measured` / `estimated` / `projected`, with a tooltip saying which |
| Counts must match their label | counting papers + hypotheses as "Files" | count exactly what the label names, from one shared helper |
| Empty states say what to do | `0 Local-Only` | `Mark unpublished work as private to keep it off cloud AI` |

Also: card header = title + at most one badge; long explanations go into `<details>` or a tooltip (CLAUDE.md §4). UI strings are English (§1.1).

Jargon that must never stand alone in a heading, badge or button: TLP, ACH, num_ctx, MoE, KV cache, SHACL, PROV-O, MCP, VRAM, edge model.

## Check consistency

The same concept must use the same words everywhere. Grep the old wording after a rename:

```bash
grep -rn -i "<old wording>" src/claimthinking/viz/ui README.md
```

## Output

A table: location (`file:line`), current text, problem, proposed text. Apply fixes, then run the `verify-ui` skill and look at the screenshots.
