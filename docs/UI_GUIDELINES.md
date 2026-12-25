# UI Guidelines

> Binding for every screen of the Studio **and** for the public website (the static demo built by
> `scripts/build_vercel_demo.py` uses the same `index.html`, `styles.css` and `app.js`, so one design
> covers both). CLAUDE.md §4 says *what* a screen must achieve; this file says *how it looks*.
> Every rule marked **[audit]** is measured in a real browser by
> `.claude/skills/verify-ui/scripts/design_audit.mjs`; a change that breaks one fails verification.

Why this exists: screens built feature by feature drift apart. Each one picks its own font size,
radius, button height and label position, and the result looks thrown together even when each
piece works. A small, fixed set of values and patterns prevents that drift, and a check that
measures the rendered page keeps it from coming back.

A living standard, not a fixed law (owner, 2026-12-06): the point is that the platform is
consistent. When a screen needs a pattern these rules do not allow, change the rule here and in
the audit in the same change, then use the new pattern everywhere it fits. Controls may carry
icons from the platform's single shared 1.6 px stroke SVG set (`ui-icon`) paired with plain
words; system emojis remain forbidden (`§ no-emoji-in-controls`).

## 1. Tokens: the only allowed values

Defined once in `:root` of `styles.css`. Use the variable, never a raw number.

| Token | Value | Use |
|---|---|---|
| `--fs-1` | 12 px | badges, meta lines, captions |
| `--fs-2` | 13 px | secondary text, buttons, table cells, field labels |
| `--fs-3` | 14 px | body text, form fields |
| `--fs-4` | 16 px | card titles, lead text |
| `--fs-5` | 20 px | view and section titles, big numbers |
| `--r-control` | 8 px | buttons, fields, chips with corners, small boxes |
| `--r-box` | 12 px | cards, dialogs, drawers, popovers |
| `--control-h` | 38 px | minimum height of buttons and fields |
| `--space-1 … --space-7` | 4 · 8 · 12 · 16 · 24 · 32 · 48 px | all gaps and padding |
| `--serif` | Georgia, "Times New Roman", serif | verbatim page excerpts (`.hc-excerpt`) and Home Hero accent only |
| `--dot-grid` | `rgba(...)` optical dot plate | subtle 16 px coordinate grid on hero & visual stage backgrounds |

- **[audit] type-scale** Text renders in one of the five sizes. Only the Home headline is exempt
  and marked `data-ds="hero"`.
- **[audit] radius** Corners are 0, 8 or 12 px, or fully round for pills and dots. Thin inline
  highlights under 16 px and decorative `aria-hidden` artwork are exempt.
- **[audit] no-all-caps, no-wide-tracking** No `text-transform: uppercase` and no letter-spacing.
  Hierarchy comes from size and weight, not from shouting.

## 2. Layout

- One primary visual or task per screen (CLAUDE.md §4.1). Cards stack in one column or sit in an
  even grid.
- **[audit] column-alignment** The wide top-level blocks of a view share their left and right
  edges. Home is one centered 1240 px column; every other view spans the full stage width.
- **[audit] card-gap** Stacked cards are 16 px apart.
- **The line at the top** (`.data-path-bar`, CT-B54) says where the data of the project is and goes.
  Its colours mean the processing place and nothing else: green stays here, orange leaves this
  computer, red lies open, grey was not checked. Icon and words carry the same meaning. Privacy
  levels (TLP) are shown as plain words without green or orange. Next to every button that asks an
  AI stands the destination (`data-ai-destination`).
- The footer ends the page. Space for floating buttons belongs to `.main-stage`, not below the footer.
- **[audit] mobile-layout** On narrow screens one Menu holds workflow tabs, Help, Settings and other tools. Targets are at least 44 px, the menu fits and scrolls inside the viewport, and desktop tabs stay visible. The Home comparison fits the
  viewport with Claimthinking and an optional tool selected from **Compare with**. Check at 320,
  390 and 720 px, including expanded feature details and the two floating actions.
- **[audit] replay-targets** A scroll story can pair its steps with a sticky graph. On phones each
  graph follows its step. Graph buttons keep their labels and stay within the graph at 390 px, with
  targets at least 38 px tall. Reduced motion presents a single final graph.
- **[audit] workflow-player** An animated walkthrough provides playback controls and manual steps.
  At 390 px the completed form and all controls fit without clipping. Buttons stay at least 38 px
  high. Reduced motion keeps the steps readable without starting playback.
- **[audit] case-steps, follow-links** The five presentation steps use one segmented control and
  keep the source beside the question. Follow links shows direct neighbours, labels each relation
  in words and gives a way back to the previous selection. Each linked item is at least 38 px tall.
- **Two readers on Home (CT-B119)** `data-for="research"` and `data-for="business"` show a block to one
  reader only; the switch is the shared `.segmented` control. Business blocks name what the reader
  gets and leave method names (MCDA, NPV, BJR) to explanations.
- **Long views use sub-tabs** A view with more than four cards groups them under `.sub-tabs`.
- **Wording per project type and language** New visible texts are written in English in the screen; the
  German text, and the business word where "hypothesis" does not fit, go into
  `src/claimthinking/i18n_strings.py` in the same change. Quotes and page text carry one of the
  classes in `WORDING_KEEP` (`app.js`), so they are never reworded.
- **Word budget [verify-ui]** At most 150 visible words above the fold at 1440×900, which is about
  40 s of reading at 238 words per minute (Brysbaert 2019). Longer text goes into `ⓘ` or
  `details.learn-more`.

## 3. Buttons

- **[audit] control-height** Every `.btn`, field and select is at least 38 px tall. Never shrink
  one with inline `min-height`, `padding` or `font-size`.
- **[audit] target-size** Every other clickable thing (summary, icon, pill, link button) is at least
  24 px tall (WCAG 2.2, 2.5.8). Links and glossary words inside running text are exempt.
- **[audit] one-primary** A card, dialog or drawer has at most one primary (blue) button: the
  action the user most likely wants. Everything else is secondary or ghost.
- **[audit] button-width** A primary button keeps its natural width. No full-width bars on desktop.
- **[audit] metric-drill-down** A dashboard metric that summarizes a list is a native button with
  an accessible label and an `aria-controls` link to the panel. Selecting it shows the entries
  behind the number. Topic progress shows written status counts alongside the color bar.
- **[audit] no-emoji-in-controls** Headings, buttons, tabs and summaries carry plain words
  (optionally paired with a shared `<svg class="ui-icon" aria-hidden="true">` icon). Emoji are
  never allowed in controls. Status marks (✓, ✗) inside result text are fine.
- **[audit] icon-aria-hidden** Every `<svg class="ui-icon">` inside a button, tab, summary or
  heading carries `aria-hidden="true"` so screen readers read only the label, and lives in its own
  element so `::before` stays free for the busy spinner (`runBusy()`).
- **Shared button archetypes** Keep human, AI and verification actions visually distinct:
  `.btn-primary` for the single primary human-authored action per card/dialog (e.g., *Add my hypothesis*);
  `.btn-ai` for AI-assisted proposal actions (calm violet-tinted border + 4-point Discovery Star SVG,
  hover shimmer only; combined as `.btn-primary.btn-ai` when AI generation is the main submit of a
  dialog); `.btn-verify` for deterministic code checks (emerald-tinted border + shield SVG);
  `.btn-upload-intake` for document-intake actions (*Add your documents*, *Choose files…*) using a
  20 px miniature intake ring + page icon (`.upload-intake-emblem`, disabled under
  `prefers-reduced-motion: reduce`).
- **Accessible status graphics (WCAG 1.4.1)** The Evidence Balance (Waage) icon in 16 px controls
  is monochrome (`currentColor`). Larger 4-state Balances on cards, ranking tiles and Home Hero
  always encode state by physical tilt, weight size and shape marks (`?`, `✓`, `=`, `✕`) so
  meaning holds in greyscale without relying on colour alone.
- Labels are verbs that say what happens: "Create and open", "Check again", "Queue task". Avoid
  "Submit", "OK" and "Go".
- **Waiting [verify-ui]** Every control that starts asynchronous work shows a spinner and a working
  label within 100 ms, counts seconds after 2 s and cannot start twice (CLAUDE.md §4.9, `runBusy()`).

## 4. Forms

Use the shared pattern. Do not build your own:

```html
<form class="form-stack">
  <label class="field"><span>Name</span><input type="text" placeholder="e.g., Stellar flares 2026" /></label>
  <label class="field"><span>Goal <span class="muted">(optional)</span></span><input type="text" /></label>
  <fieldset class="field"><legend>Which projects?</legend> … </fieldset>
  <div class="form-actions">
    <button type="button" class="btn btn-ghost">Cancel</button>
    <button type="submit" class="btn btn-primary">Create and open</button>
  </div>
</form>
```

- **[audit] field-label** Every field has a visible label or, if a label would only repeat a visible
  heading, an `aria-label`.
- **[audit] label-above-field** The label sits above its field, so labels and fields line up in
  one column. The only exception is a compact toolbar selector (`label.toolbar-field`, e.g.,
  "Project:" in the top bar, or "Go to page" in the reader's page pager).
- **[audit] label-style** Every field label is 13 px, weight 600.
- **[audit] plain-placeholder** Placeholders are realistic examples ("e.g., …") in plain words, with
  no internal terms (corpus, space, TLP, ACH, MCP, num_ctx …).
- Optional fields say "(optional)" in the label; required ones say nothing.
- Options in a select are plain sentences ("Private · leaves only if you allow it", not "TLP:RED").
- `.form-actions` aligns right: secondary actions first, the one primary action last.

## 5. Dialogs

- `openModal(title, html, wide, "form")` gives input dialogs 560 px. Reading dialogs use the default
  780 px; the document reader uses `wide`.
- **[audit] dialog-close** The close control is an icon button (`.icon-btn`, "×") with
  `aria-label="Close"`. Esc closes the dialog too.
- A dialog that asks for input ends with `.form-actions` (Cancel + one primary).

- Dialogs that create something for another person (the review invitation, CT-B99) say on the
  next screen what happens next in numbered steps, with the one download as the primary button.
- **The review file** (`viz/ui/review.html`) is a separate page that is sent to other people. It
  has no access to the app's stylesheet, so it carries its own copy of the tokens (five font sizes,
  two radii, 38 px controls) and follows the same rules; it is checked by `tests/test_reviews.py`,
  not by the audit.
- **Marks on the PDF page** (hypothesis boxes and flags, CT-B99) use fixed colours, not theme
  colours, because the page is always white paper. Blue means "a hypothesis points here", like the
  dotted *based on* line on the Evidence Map.

## 6. Explanations

- Every technical term is a `<span class="term" data-term>` with a glossary entry (CLAUDE.md §4.5).
- **[audit] learn-more-style** "What is the difference?" and "Learn more" explanations use
  `details.learn-more`, which looks like a quiet link and not like a content box.
- A view title may carry one `ⓘ` button. Its text lives in `INFO_COPY` in `app.js`.

## 7. Tables and lists

- One row per item: title (clickable, opens the item), one status badge, at most one number. Row
  actions go into one `details.row-menu`. Details open in a dialog, never as a disclosure inside a
  cell.
- **[audit] row-alignment** Cells of one row share their middle line (`vertical-align: middle` for
  every table).
- **[audit] table-columns-align** Tables repeated per group (one per topic, one per run) use
  `.grid-table` with a `<colgroup>` of fixed widths, so their columns line up down the page.
- **[audit] disclosure-marker** No browser-default triangle: every `summary` uses the shared
  disclosure style.
- Facts about one item (from, to, who recorded it, where, privacy) are a `dl.fact-list`: label in
  muted text on the left, value on the right, `--fs-2`, no table and no badge per fact. Used by the
  link card on the Evidence Map (CT-B38); the design audit opens a quote link card and a based-on
  link card in both themes.
- A card that asks the researcher something (`.question-card`, *Open questions*) is neutral: title, one
  question, at most two quotes with their source, the reason in one line, actions on the right. Violet
  borders stay reserved for AI proposals (`.proposal-card`). Several cards in one panel use secondary buttons.
- **[audit] reply-quotes** Quotes in an AI answer (CT-B120) are underlined and followed by a badge that
  says what the check found. The line style differs as well as the colour: solid and `✓` for word for
  word, wavy and `✗` for not confirmed, dotted without a mark for words from the project itself. If a
  quote is not confirmed, a notice stands first in the answer and shows what the page says, in
  `--serif`. An older answer that was never checked says so.
- Show a badge only when it differs from the default. For example, the privacy badge appears only
  when an item is not at the project's most common level.

## 8. What the audit cannot judge

The audit measures values. It cannot tell whether a screen is *clear*. Before every UI change,
look at the screenshots (`audit-*.png` from the audit, the view shots from `check_ui.mjs`) in both
themes and ask:

1. Do I see within 3 seconds what this screen is for and what I should do first?
2. Is there anything I would have to ask a colleague about?
3. Does any element look different from its siblings without a reason I can name?

## 9. Running the checks

```bash
# Everything, side by side. Each part starts and stops its own server on a safe copy of the example project:
node .claude/skills/verify-ui/scripts/run_all.mjs "$OUT"

# Only this audit, on the app and on the public website (static demo, built from tracked files only):
node .claude/skills/verify-ui/scripts/design_audit.mjs "$OUT/audit"
node .claude/skills/verify-ui/scripts/design_audit.mjs --demo "$OUT/audit-demo"
```

The audit visits every view (also those only reachable from the Tools menu) in light and dark theme, every sub-tab with all accordions open, the
Tools menu, the assistant drawer, the hypothesis editor and thirteen dialogs. It writes
`design-audit.txt` and exits 1 on any violation, or 2 if it cannot find the app. A dialog that does
not open is a violation (`dialog-opens`) unless the app shows a notice saying why; such dialogs are
listed as "not checked", never counted as passed.

New patterns: add the token or class here first, then a measurable rule to `design_audit.mjs`
in the same change.
