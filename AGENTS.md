# Claimthinking — Agent Rules & Engineering Charter

> Applies equally to all AI agents and coding assistants (Antigravity / Gemini, Claude Code, Cursor, Codex, and local models such as `qwen4:35b-a3b`).
> **This is the one rule file (owner, 2026-12-06).** Codex and Cursor read `AGENTS.md` directly; `CLAUDE.md` (Claude Code) and `GEMINI.md` (Gemini) are short stubs that import it, and `.cursorrules` points to it.
> Write or change rules only here, never in a stub. References such as "CLAUDE.md §5.8" in code and docs mean the section of this file.

---

## 1. Language & Documentation Standard (Mandatory)

1. **English-Only Repository Standard:** All documentation, specifications, code comments, docstrings, commit messages, feature trackers, idea logs, UI strings (with optional localized packs later), and schemas MUST be written in **English**, even when conversations with the project owner occur in German or another language.
2. **Capture Ideas & Prompt Insights Continuously (`docs/IDEA_LOG.md`):**
   - Whenever the user shares a new hypothesis, strategic insight, design preference, architectural constraint, naming nuance, or challenging question—or when an agent uncovers an important trade-off or failure mode—record it in [`docs/IDEA_LOG.md`](docs/IDEA_LOG.md).
   - Every entry MUST include: **Date**, **Active Model** (human-readable name, e.g., `Gemini 4 Hydrogen`, `Qwen4 35B-A3B`), **Topic / Tags**, **User Prompt / Core Idea**, **Synthesis / Architectural Implication**, and **Status / Linked Files**.
3. **Track Major Feature Progress Continuously (`docs/FEATURES.md`):**
   - Every major capability MUST be tracked in [`docs/FEATURES.md`](docs/FEATURES.md) with an explicit ID (`CT-xxx`), status (`planned`, `in_progress`, `built_local`, `verified`, `released`), module paths, verification commands, and open gaps.
   - Never mark a feature `verified` unless the tests, checks, or browser inspection ran after the final edit and passed completely.

---

## 2. Core Epistemic & Confidentiality Principles

1. **Plain-Text Git Source of Truth:**
   - All curated knowledge (`papers/`, `claims/`, `hypotheses/`, `concepts/`, `maxims.md`) MUST live as human-readable Markdown with YAML frontmatter (Obsidian-compatible `[[ID]]` wikilinks + structured metadata).
   - All databases and indices (SQLite FTS5, embedding vectors, cached graphs) MUST be disposable and 100% rebuildable from the plain-text vault.
2. **Strict Quote Verification (Zero-Trust AI):**
   - AI proposes; deterministic code verifies.
   - Every factual claim MUST carry a verbatim quote, citation key, page/section locator, and SHA-256 document hash.
   - Responses MUST cleanly separate **Verified Evidence** from **AI Synthesis**. If no evidence meets the threshold, return `"Nothing found above the evidence threshold."`
   - Never fabricate or silently paraphrase a verbatim quote. Unverified quotes MUST be flagged visibly.
3. **Falsification-First Method:**
   - Every hypothesis MUST define a mandatory Popper **falsification condition** (`falsification_criterion`), structured **Toulmin** fields (`claim`, `grounds`, `warrant`, `backing`, `qualifier`, `rebuttal`), and active **counter-evidence**.
   - A hypothesis that has never undergone a counter-evidence search MUST be flagged as `untested`, never `strong`.
   - Competing hypotheses MUST be evaluated in an **ACH Matrix (Analysis of Competing Hypotheses)** where inconsistencies/contradictions weigh heavier than confirming hits.
   - **Maxims vs. Hypotheses:** Maxims in `maxims.md` govern *methodology* only (never truth claims or conclusions). Support running a **Maxim Counter-Probe** (with vs. without maxims).
4. **Traffic Light Protocol (TLP) Privacy Firewall: local by default, the researcher always knows and decides (owner, 2026-12-07):**
   - Researchers are increasingly cautious about exposing unpublished breakthroughs to cloud frontier models or public repositories. Working fully offline MUST always be possible. Working in the cloud MUST also be possible when a researcher wants or needs it. What matters is that researchers **always know and decide where and how their data is processed**: on this computer, on an on-premises or lab server, or in a named cloud service.
   - Two separate things, never mixed: the **TLP label** says how sensitive an item is and who may see it (standard TLP meaning); the **processing place** says where it is computed. The researcher chooses the processing place; code enforces the choice and the defaults below.
   - Every document, claim, and hypothesis carries a confidentiality classification:
     - `TLP:RED` — Unpublished / sensitive / pre-submission work. **By default processed only on this computer** (local models such as Ollama / MLX, local deterministic tools). It goes to any other place (lab server, cloud LLM API, external search or verification API) **only by an explicit decision of the researcher** for that item or project and that destination, taken after the destination and its terms were shown (who runs it, where, whether it stores or trains on the data). The decision is recorded in the provenance (who, when, destination, scope) and can be revoked. Never by default, never as a silent fallback, never on an agent's own initiative. Code blocks everything but `TLP:CLEAR` to any other place until such a decision exists (CT-B84, `places.py`). An item without a label counts as `TLP:RED` (CT-B102).
     - `TLP:AMBER` — Lab / trusted-collaborator scope. Approved lab or on-premises endpoints with explicit approval; a cloud service only by the same explicit, recorded decision as for `TLP:RED`.
   - The current processing place MUST be visible at all times (CT-B54), and every outbound call shows where it goes before it is sent.
     - `TLP:GREEN` — Collaborator / preprint-ready scope.
     - `TLP:CLEAR` — Published open literature. Eligible for optional frontier escalation (under budget governance) and external verification APIs.
5. **Document Management System (DMS) Standards:**
   - Conform to **ISO 15489** (authenticity, reliability, integrity, usability, audit log), **OAIS / ISO 14721** (SIP/AIP/DIP lifecycle & fixity checksums), **Dublin Core** (`dc:` / `dcterms:`), **CSL-JSON / BibTeX / RIS**, **W3C PROV-O** provenance chains, and **W3C SHACL** graph constraints.
   - Always normalize UTF-8 and repair mojibake on ingestion (learned from Peacethinking corpus migrations).
6. **Deterministic Verification Before Multi-Agent Escalation (Agent Traffic Light):**
   - Default (`GREEN`): Single agent or local model (`qwen4:35b-a3b`, etc.).
   - Orchestrated Sub-Agents (`AMBER`): Only for independently verifiable parallel slices, with pre-execution token/cost estimate and user confirmation.
   - Agent Fleet (`RED`): Strictly prohibited without a deterministic machine verifier (citation check, Z3/numeric solver, SHACL, or Lean), hard spend limit, and explicit user authorization.
7. **Honest Benchmarking & Reporting:**
   - Never invent, extrapolate, or alter benchmark numbers, latencies, or test results.
   - Clearly distinguish **Measured Local Runs** (with exact model tag, digest, timestamp, and hardware) from **Published / Reference Baselines**.
8. **Modular Ecosystem Interoperability:**
   - Keep external integrations behind clean, optional provider interfaces: local LLM runners (Ollama, MLX, OpenAI-compatible local endpoints), frontier shared seats (with lab budget ledger), Zotero / BibTeX / arXiv / Crossref / OpenAlex, and optional bridges to **Peacethinking** (`/api/v1/analyze/*`, `/api/v1/provenance/verify`, `/api/v1/corpus/*`) and **Quotethinking** (`/api/v1/quotes`, `/api/v1/verify`, `/api/v1/debates`).
   - Send `TLP:RED` or `TLP:AMBER` content to Peacethinking or Quotethinking only under the rules of §2.4: a local instance counts as local only if it reports that it computes everything on this computer (CT-B82); any other instance needs the researcher's explicit, recorded decision.

---

## 3. Repository Structure & Hygiene

- `src/claimthinking/` — Core Python engine, DMS, verifier, linter, benchmark suite, MCP server, and web visualization backend/UI.
- `tests/` — Deterministic unit & integration tests (must run offline and pass before commits).
- `docs/` — English-only architecture, source guide translation, `IDEA_LOG.md`, `FEATURES.md`, and strategy documents.
- `examples/` — Safe, reproducible sample research vaults (`TLP:CLEAR` / synthetic demo corpus) for onboarding and testing.
- `.claude/skills/` — Project procedures every agent MUST follow when they apply: `verify-ui` (browser check, §5.3), `tlp-guard` (privacy review of outbound data), `log-feature-idea` (§1.2–1.3 formats), `home-narrative-refresh` (§5.6), `plain-language-pass` (§4 wording), `parallel-sessions` (§5.8). Agents without skill support read the `SKILL.md` files directly.
- `AGENTS.md` — the only rule file. `CLAUDE.md`, `GEMINI.md` and `.cursorrules` stay stubs of a few lines that import or point to it; `tests/test_sessions.py` fails when a stub grows rules of its own or loses its import.
- `.gitignore` MUST exclude private PDFs (`*.pdf` inside user vaults), local vector/SQLite indices (`*.db`, `*.sqlite`, `lancedb/`), `.venv/`, and secret files (`.env*`).

---

## 4. UI Usability, Information Density & Progressive Disclosure Standards

1. **Primary Visual First (Calm Hierarchy):** Every screen MUST center on one clear primary visual or interactive task (graph, matrix, chart, or search). Never flood the default viewport with walls of explanatory prose, stacked bullet lists, or developer telemetry all at once.
2. **Progressive Disclosure by Default:** Secondary controls, long explanations (e.g., model limitations, SHACL specs, raw citations, multi-upload panels, audit logs, ecosystem bridges), and detailed metadata MUST reside inside clean collapsible `<details>` accordions, dropdown selectors, modal/drawer inspectors, or `ⓘ` info popovers—never dumped permanently open.
3. **Scannable Card Budgets:** Keep card headers to a concise title + max 1 short status badge or single-line subtitle. Keep table cells scannable (ID, title, badge), offloading full verbatim quotes and multi-line context into clickable Proof Spotlights.
4. **Cross-Viewport & Accessibility Discipline:** Ensure primary touch controls have at least 44 × 44 CSS px hit areas (provide an equivalent list for dense graph controls), with crisp contrast in both Light and Dark themes, zero horizontal overflow, and consistent spacing.
5. **Maximal Self-Explanation (Hard Rule — Highest UI Priority):** A first-time researcher MUST understand every screen without asking anyone. When in doubt, choose the simpler word, the shorter sentence, and one more explanation.
   - **Every technical term is clickable:** Terms such as hypothesis, claim, falsification condition, ACH, TLP, digest, context window, frontier/local model, MCP or bridge MUST be marked `<span class="term" data-term="…">` and open a plain-language explanation (glossary in `app.js` `GLOSSARY`). New terms get a glossary entry in the same change.
   - **Every choice has "learn more":** Each dropdown, radio group, or mode switch whose options are not self-evident MUST offer a collapsible "What is the difference?" / "Learn more" explanation next to it.
   - **Menu follows the research process:** Navigation is ordered by the workflow, not by technology: 1 Collect & Read → 2 Hypotheses → 3 Evidence Map → 4 Check → 5 Challenge & Team, with two separate areas outside the process: **Settings** for things the researcher sets up or checks (local AI, models, background jobs, editor connection, storage) and **Help** for explanations (glossary, how the steps fit together). **About** (who we are, about this project, roadmap) is reached from the footer, as on most websites (owner decision, 2026-12-06). Menu labels are plain words without symbols ("Help", not "? Help"). Never mix explanations into Settings. New views slot into this order.
   - **Never use third-party brand names for our own features** (e.g., not "Copilot"); use generic names everyone knows ("AI Assistant", "Ask AI").
6. **Graphs Are Navigable, Never Decorative (Hard Rule):**
   - Every node in every graph MUST be clickable (and keyboard-focusable) where it represents something the user can inspect: clicking selects it and highlights the matching list item/card next to the graph; a second click or an explicit button opens its full source (quote, page, hypothesis card).
   - Every graph MUST carry a visible legend explaining node letters/colors (e.g., "C = Claim: a statement quoted word-for-word from a paper page; H = Hypothesis") and edge colors/styles, using plain words.
   - The user must always be able to answer from the UI: *What is this node? Where does it come from (document, page, paragraph)? Who created it, when, on what basis? Are there other versions?*
7. **Hypotheses Are Smart Cards With Provenance:** A hypothesis is shown as one card that carries all its references: statement, author and creation date, last editor and change note, optional author context, falsification condition, quoted evidence (claims with page), document references at document / page / paragraph precision, related hypotheses, and a navigable version history (older/newer). Text shown next to a document reference is read from the archived page at display time — never stored or generated.
8. **Scroll Stories Are Short and Deterministic:** Each scroll-story step shows one headline and one short sentence; details live in collapsible sections. The sticky stage switches by a fixed geometric rule (the step card's top edge reaching the stage's top edge; last step at page end), never by fuzzy visibility thresholds.

9. **Every Waiting Control Shows That It Works (Hard Rule):** Any button, pill or menu item that starts asynchronous work (a server request, a check, a job, and above all any call to a local or frontier LLM) MUST show visible feedback within 100 ms: a spinner plus a working label ("Checking…", "Asking the model…"), a running seconds counter for anything that can take longer than 2 s, and no second start while it runs (`runBusy()` in `app.js`; a fetch-based safety net marks any other clicked control busy until its answer arrives). The result or error MUST then be shown where the user clicked, not only in a hidden panel. verify-ui delays the local-AI endpoints and fails if the clicked control does not show it is busy.

10. **One Design, Written Down and Measured (Hard Rule):** Every screen of the Studio and of the public website follows [`docs/UI_GUIDELINES.md`](docs/UI_GUIDELINES.md): five font sizes, two corner radii, 38 px controls, labels above fields, one primary button per card or dialog, icon close buttons, plain placeholders. Use the tokens and shared classes (`.field`, `.form-stack`, `.form-actions`, `.icon-btn`, `details.learn-more`), never inline sizes. `design_audit.mjs` (part of verify-ui) measures these rules on the rendered app and on the static demo build, and fails on any violation. A new pattern is added to the guideline and the audit in the same change. **The guidelines serve consistency, not the other way round** (owner, 2026-12-06): they are a living standard. When a screen needs something a rule does not allow (for example icons in buttons), do not quietly work around the rule and do not drop the need either: propose the change, update `docs/UI_GUIDELINES.md` and `design_audit.mjs` together, and then apply the new pattern everywhere on the platform where it fits, so it stays one design.

---

### Digital Experience is a release criterion

- For any new or materially changed user journey, make the next action, its expected result and the way back legible to a first-time researcher. Keep core actions keyboard-accessible with visible focus and plain-language labels; check the supported narrow/mobile and desktop layouts, both themes, and reduced motion where applicable. If a source, model or import fails, explain what happened, preserve the user's work and offer recovery without weakening provenance or confidentiality.
- In learning surfaces, let the researcher do one meaningful thing and see its consequence: start with a hypothesis in a clearly marked example vault, inspect a counterexample at the original page and see which judgment changes or stays open. Make practice optional. Do not rank researchers or award points for confirming claims; keep simulations and real evidence unmistakably separate.
- Record the entry point, device/viewport, keyboard path, observed outcome and one recovery check alongside the feature's release evidence. Use a realistic first-time task, not just screenshots. Report what actually worked, not blanket accessibility claims.

## 5. Verification & Deployment Discipline

1. Run the test suite: `python3 -m unittest discover -s tests -v` (or `pytest`).
2. Verify MCP server tool listing & schema integrity.
3. Verify the local Web Visualization Studio renders cleanly across views with zero console or HTTP errors when UI files are changed.
4. Update `docs/FEATURES.md` and `docs/IDEA_LOG.md` when adding features or capturing major design decisions.
5. **Explicit Deployment Only (No Auto-Deploy on Git Push):**
   - Automatic Vercel deployments on `git push` MUST remain disabled (`"git": { "deploymentEnabled": false }` in `vercel.json`).
   - A `git commit` or `git push` is NEVER an instruction to deploy; Vercel deployments happen **only when explicitly triggered** (`vercel --prod` or manual trigger in the Vercel dashboard).
6. **Semi-Automatic Homepage Narrative Refresh (20-Commit Rule):**
   - Maintain a baseline commit anchor `<!-- home-narrative-sync: <hash> <date> -->` inside `docs/FEATURES.md` (`parse_home_sync_status()`).
   - Raw developer Git logs are not self-explanatory for researchers. Whenever **≥ 20 commits** accumulate since the anchor (or major milestones ship), an LLM editorial pass MUST update the Home page narrative & USP highlights in plain language and advance the anchor commit.
7. **Open-Source Branch Management & AI-Draft Guard:**
   - Never allow autonomous chatbot edits or external contributions to rewrite `main` directly.
   - Use scoped branches (`feat/<id>-<slug>`, `fix/<slug>`, `docs/<slug>`, and `ai-draft/<slug>` for assistant-proposed code drafts).
   - Every Pull Request MUST pass automated tests (`unittest`, JS check, TLP hygiene) and human maintainer review before merging into `main` (see [`CONTRIBUTING.md`](CONTRIBUTING.md)).
8. **Parallel Sessions Know About Each Other and Merge at the End (owner, 2026-12-06):**
   - Several agent sessions may work on different topics at the same time. Each one registers before it changes a file: `python3 scripts/sessions.py start --topic "<topic>" --worktree-branch feat/<id>-<slug>` gives it its own worktree under `.claude/worktrees/`, its own branch and its own pair of ports (never 8765, the owner's app). Never share a worktree or a branch with a live session unless the owner agreed (`--share`): one index means one session's staged files block or leak into the other's commit.
   - `python3 scripts/sessions.py status` shows who works on what, where, on which ports, and what is staged. Check it before touching files another session may be changing, and agree with that session (or ask the owner) first.
   - When done, commit your own work and run `python3 scripts/sessions.py finish --note "<what was done>"`. The session that finishes last is told so and MUST explicitly propose to the owner to merge all open branches, with the plan the script prints (order, conflicts, uncommitted or staged work, sessions with no sign of life). Nothing is merged, pushed or deployed without the owner's go (§5.5, §5.7).
   - Procedure: [`.claude/skills/parallel-sessions/SKILL.md`](.claude/skills/parallel-sessions/SKILL.md).

---

## 6. Working With the Owner

1. **Prioritize by impact (owner, 2026-12-06):** Order open work by its impact for researchers, not by the order it was listed or by how easy it is. Impact first means: what researchers most need and cannot get elsewhere (today: working with knowledge offline with AI, and seeing and editing it so that new hypotheses can be derived), then what unblocks testing of that, then the rest. State the order you chose and why in one line.
2. **Every question comes with proposals (owner, 2026-12-06):** Never ask an open question alone. Give two or three concrete options, mark the recommended one and say why, so the owner can answer with one word.
3. **No boilerplate promises:** Do not add slogans or standing phrases to the product. A principle goes into public text only when it is a real, checked strength (a USP), and then with the check that proves it.
4. **Web pages through the owner's browser (owner, 2026-12-06):** When you need to read a web page, use the owner's own Chrome with their profile (e.g., the `chrome-browser` skill or Claude in Chrome), not a plain HTTP fetch: many sites (LinkedIn returned HTTP 999) block automated requests. Because that browser is signed in as the owner, read only: do not sign in, post, send, accept, buy or change settings; open only the pages the task needs; never type private (`TLP:RED`/`TLP:AMBER`) content into a site; do not scrape in bulk (it can get the owner's account restricted). If the browser is not available, say so instead of switching to another way of fetching.
5. **Session economy (owner, 2026-12-25):** The shared core below applies. In this project:
   - Status files are `docs/FEATURES.md` (open gaps) and `docs/IDEA_LOG.md` (decisions); update them, then sign off (§5.8).
   - Logs go to the session's scratchpad. Sub-agents only under §2.6.

---

<!-- BEGIN:abc-shared-rules session-economy -->
<!-- Generated. Source: abcthinking repository, shared/agent-rules/session-economy.md. Do not edit here. -->

## Session economy (shared core)

Applies to every model and tool. Long sessions use up the owner's usage limits and lose details when they are compacted. Project rules add to this core; where they are stricter, they win.

1. **One session, one task.** When the task is done, or the owner opens a new topic, say so and propose a new session instead of carrying on. Follow-up questions and corrections belong to the running task.
2. **The state lives in the repository, not in the chat.** Before a session ends, update the project's status files and commit your own work where the project rules allow it; otherwise name what is uncommitted.
3. **Hand over in at most 1,500 characters:** branch and worktree, what was checked and how, the next step, open points, and what the owner has and has not approved. Point to files instead of repeating them. If the tool can suggest a session with a start button, use that.
4. **Work in packages.** In long runs, each package ends in a state the next session can pick up, with a two-line status in the chat. Compact only in the middle of a task, at such a state, and name what must be kept.
5. **Read and print sparingly.** Search first, then read only the section you need. Cap command output, or write it to a file and read the relevant lines. Run expensive checks once per package, not after every small change.
6. **Sub-agents use the same limits.** Start them only as the project rules allow; if those say nothing, ask first with a one-line estimate. The same goes for large batch runs.
7. **Watch the meter.** If the tool shows context or usage, check it before a large step and hand over before it runs out. Otherwise never claim to know the remaining quota.
8. **Load detail on demand.** Rule files name the trigger and the prohibitions; the detail is in the linked file. Read that file before you start work it covers, and keep new rules just as short.

<!-- END:abc-shared-rules session-economy -->
