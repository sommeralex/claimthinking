# Claimthinking — Idea & Prompt Log

> Chronological ledger of core hypotheses, strategic insights, architectural decisions, open questions, and prompt evolutions captured in English per [`AGENTS.md`](../AGENTS.md).

---

## 2026-12-05 — Core Vision, Anti-Scooping Hypothesis, Local vs. Frontier Benchmarking, and Ecosystem Naming

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `vision`, `anti-scooping`, `visualization`, `local-models`, `qwen4:35b-a3b`, `dms-standards`, `economics`, `mcp`, `ecosystem`, `naming`
- **User Prompt / Core Ideas:**
  1. Build an open-source research workbench inspired by `paper-bibliothek.pdf` ("Dein Forschungs-System"), prioritizing **exceptional visualization** so researchers can (a) visually **navigate through their hypotheses** and (b) **verify them** deterministically against facts and open-source verification tools.
  2. Keep everything **maximally modular, open, and standards-compatible**—with full **MCP** and multi-agent capabilities, including **local open-weight models**.
  3. **Benchmark local vs. edge/frontier models** (visualize, display, reference, and implement runnable harnesses)—specifically highlighting models like `qwen4:35b-a3b`, which are strong locally, while helping researchers empirically understand their exact failure modes and limitations relative to frontier models.
  4. Adhere to **Document Management System (DMS) standards** (ISO 15489, OAIS, Dublin Core, W3C PROV-O, CSL-JSON/BibTeX, SHACL, TLP confidentiality).
  5. **Market Differentiation & Core Hypothesis:** Researchers will become increasingly cautious about publishing complete papers openly because frontier AI systems absorb and synthesize breakthroughs ("eating away" researcher advantage, e.g., Claude). Consequently, scientists will publish more selectively/restrictively and operate much more locally on private scientific documents. Simultaneously, researchers operate under tight financial constraints and want economical workflows—including pooling/sharing a single expensive €100/month Claude subscription alongside zero-marginal-cost local models.
  6. **Assess Matthias's / Source PDF Alignment:** Check to what extent the PDF proposal (`paper-bibliothek.pdf`) understood and reflected the user's core hypothesis.
  7. **Agent Governance & Translation:** Enforce English-only documentation, continuous capture of important prompt ideas, and continuous feature-progress tracking in agent rules; translate `paper-bibliothek.pdf` completely into English.
  8. **Naming & Ecosystem Bridge:** User provided repo `https://github.com/sommeralex/claimthinking.git` plus naming brainstorms (`VeriCite`, `ProofLint`, `Falsify`, `Grounded`, `CiteGraph`, `ClaimBase`, `Rigor`, etc.) and noted: *"the project is called [Claimthinking / slip: quotethinking] and should (later) allow useful APIs from peacethinking. and quotethinking can also be integrated optionally."*
- **Synthesis & Architectural Implications:**
  - **Project Naming Resolution:** Resolved the repo & `*thinking` family naming (`Peacethinking` → `Quotethinking` → **`Claimthinking`**), while flagging the user's slip of the tongue ("the project is called quotethinking... and we can optionally integrate quotethinking too") clearly for explicit confirmation.
  - **Proposal Gap Analysis:** `paper-bibliothek.pdf` captured Peacethinking's core epistemic patterns well (Git text-as-truth, verbatim quote verification, active counter-evidence / Steelmanning, ACH matrix, deterministic Knowledge Linter, Agent Traffic Light) **but missed three pillars of the user's core hypothesis**: (1) it locked reasoning to a single-user €100/mo Claude Max IDE seat instead of true local LLM autonomy (`qwen4:35b-a3b`) + shared economical hybrid pooling; (2) it promoted early public sharing (OSF, ExoFOP, Zenodo, Vercel web app) without a **TLP Privacy Firewall** or selective disclosure against AI scooping; (3) it reduced visualization to Obsidian's generic graph + one minimal HTML slice rather than an interactive Hypothesis Constellation, Toulmin Inspector, interactive ACH Matrix, and Model Benchmark Observatory.
  - **Architecture Built:** Designed a zero-lock-in, Python-first modular engine + interactive Web Visualization Studio + pure JSON-RPC 2.0 MCP Server + runnable Ollama benchmark harness + optional Peacethinking & Quotethinking API connectors.
- **Status / Linked Files:**
  - Rules: [`AGENTS.md`](../AGENTS.md), [`CLAUDE.md`](../CLAUDE.md), [`GEMINI.md`](../GEMINI.md), [`.cursorrules`](../.cursorrules)
  - Translation: [`docs/source-guide/research-system-guide.en.md`](source-guide/research-system-guide.en.md)
  - Strategy & Matthias Assessment: [`docs/PROPOSAL_REVIEW_AND_STRATEGY.md`](PROPOSAL_REVIEW_AND_STRATEGY.md)
  - Feature Tracker: [`docs/FEATURES.md`](FEATURES.md)

---

## 2026-12-05 — Empirical Discovery: Live `qwen4:35b-a3b` Benchmark Trade-Offs

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen (testing local Ollama `qwen4:35b-a3b`)
- **Topic / Tags:** `benchmark`, `qwen4:35b-a3b`, `local-models`, `failure-modes`, `deterministic-linter`
- **Core Finding:**
  - Executed the 6-task Claimthinking Epistemic Benchmark Suite live against `qwen4:35b-a3b` on local Apple Silicon (`http://localhost:11434`, `think=false`, `temperature=0.0`, `num_predict=320`).
  - **Measured Performance:** `4/6` passed (`overall_score: 0.667`, `36.6 tok/s` average, `57.3 tok/s` peak on quote extraction, `174.5 ms` on zero-hit refusal).
  - **Strengths Observed:** Preserved exact verbatim quotes + page numbers (`BM-01`), abstained cleanly without inventing numbers when evidence was absent (`BM-02`), surfaced the strongest contradicting mechanism rather than agreeing sycophantically (`BM-03`), and accurately parsed single numeric measurements + uncertainty + unit (`BM-05`).
  - **Concrete Limitations Observed:**
    1. *Output Budget Truncation (`BM-04`):* Multi-field Toulmin JSON extraction expanded into verbose prose inside fields and truncated before emitting the closing `}`.
    2. *Instruction-Following Drift on Multi-Step Unit Math (`BM-06`):* Even when explicitly instructed `"Return ONLY a JSON object"`, `qwen4:35b-a3b` reverted to a step-by-step Markdown essay converting `%` to `ppm` and exhausted its output budget before emitting JSON.
- **Architectural Implication:** Confirms Claimthinking's core thesis visually and empirically—local 3B-active MoE models (`qwen4:35b-a3b`) are fast, free, and `TLP:RED`-safe for retrieval/triage/single-claim extraction, **but must be paired with schema-enforced JSON decoding (`format: "json"`) and deterministic Python solvers (`units.py`, `linter.py`)** rather than trusting raw LLM prose for multi-step numeric consistency.

---

## 2026-12-05 — Matthias's Multiplayer Fixation, Shared-VM ToS Limits & Cross-OS / Docker Architecture

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `multiplayer`, `whiteboard`, `tos-compliance`, `prompt-audit`, `windows`, `linux`, `macos`, `docker`
- **User Prompt / Core Ideas:**
  - User shared 3 screenshots from Matthias's research & WhatsApp discussion highlighting what Matthias is fixated on:
    1. **Multiplayer collaboration / Whiteboard UX** (comparing Slack `@Claude` co-prompting, Cursor Multiplayer Projects, Poe group chats, and TypingMind/LibreChat/Stoa/Claude Together).
    2. **Sharing one Claude subscription across multiple researchers via a remote VM**, motivated by tight research budgets (€100/mo seat cost).
    3. **Full Windows, Linux, and macOS compatibility**, ideally packaged via **Docker**, plus **standardized agent prompt attribution** logging *who* prompted *what* across platforms.
- **Synthesis & Architectural Implications:**
  - **Legal / ToS Reality:** Personal consumer subscriptions (Claude Max/Pro, Gemini consumer plans) are single-user licenses; multiplexing multiple individuals onto one personal IDE subscription via a remote VM violates standard Terms of Service, risks account termination, and destroys individual auditability.
  - **Legal & Superior Claimthinking Solution:** Built [`src/claimthinking/collab.py`](../src/claimthinking/collab.py) + Docker support ([`Dockerfile`](../Dockerfile), [`docker-compose.yml`](../docker-compose.yml)) providing:
    1. **Standardized Cross-OS Prompt Audit Ledger (`collab_audit.jsonl`):** Records every query/action with `researcher`, `os_platform` (Windows/Linux/macOS/Docker), `agent_client`, `model_id`, `access_mode`, `tlp`, and token/cost attribution.
    2. **Explicit ToS Policy Guard (`check_access_mode_policy`):** Flags `shared_personal_vm_seat` as discouraged/blocked while cleanly supporting (a) `local_ollama_cluster` (100% legal multi-user shared workstation running `qwen4:35b-a3b` at €0/mo with `TLP:RED` safety) and (b) `official_api_key_pool` (pay-per-token API pool / LibreChat / Team tier with per-researcher ledger tracking for `TLP:CLEAR` tasks).
    3. **Multiplayer Epistemic Whiteboard:** Embedded directly into the Visualization Studio (`Radar, Agents & Collab` view) so researchers across Windows, macOS, and Linux drop attributed challenges/observations onto hypotheses without breaking plain-text Git truth.
    4. **Docker + Native Cross-Platform Parity:** Containerized Studio + `OLLAMA_BASE_URL` host-gateway bridging works identically on Windows Docker Desktop, macOS, and Linux.

---

## 2026-12-05 — Vercel Static Demo Deployment Strategy (Path C Preview vs. Local Vault)

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `vercel`, `deployment`, `static-demo`, `tlp-red`, `economics`
- **User Prompt / Core Idea:** Asked whether the interactive Claimthinking demo can be hosted cleanly on Vercel for Matthias given the Python/UI stack.
- **Synthesis & Architectural Implications:**
  - **Best Fit on Vercel:** A **zero-backend static deployment** (`vercel.json` + `scripts/build_vercel_demo.py` generating `dist-vercel/index.html` from the standalone snapshot exporter). Deploys in seconds on Vercel's €0 Hobby tier, has zero cold starts, preserves full interactive graph/ACH/linter/benchmark visualizations, and runs client-side search, Maxim Counter-Probe, and `localStorage` Whiteboard sandboxing.
  - **Important Boundaries:** Vercel serverless cannot reach a researcher's local Ollama (`qwen4:35b-a3b`) or persist local JSONL/SQLite files without adding Neon Postgres (Path C). Added `--exclude-tlp-red` / `CLAIMTHINKING_EXCLUDE_TLP_RED=1` so real researcher vaults never publish `TLP:RED` drafts to Vercel.

---

## 2026-12-05 — Pluggable NoSQL/Vector DB, Multi-Doc Thematic Linking & Subscription-Native MCP Task Inbox

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `vector-db`, `nosql`, `multi-upload`, `thematic-linking`, `hybrid-mcp-inbox`, `subscription-tokens`
- **User Prompt / Core Ideas:**
  1. Audited current database stack honestly (previously SQLite FTS5 + `vector_json` only; no dedicated NoSQL/Vector abstraction, no GUI multi-upload, no thematic auto-linker).
  2. Requested pluggable **NoSQL + Vector DB** support while preserving plain-text Git files as source of truth.
  3. Requested **multi-document GUI upload** with **thematic cross-document linking**.
  4. Proposed a **legal hybrid execution model** where the local web instance bridges cleanly to the researcher's **active local subscription agent (`Claude Code` / `Antigravity` / `Cursor`) via MCP** so researchers utilize their own existing subscription tokens at €0 extra API fee alongside local Ollama (`qwen4:35b-a3b`).
- **Synthesis & Architectural Implications:**
  - Built [`src/claimthinking/stores.py`](../src/claimthinking/stores.py): `SQLiteVectorStore` + `JsonFileNoSQLStore` defaults, plus pluggable `QdrantVectorStore` REST adapter (and optional `qdrant` service profile in `docker-compose.yml`).
  - Built [`src/claimthinking/thematic.py`](../src/claimthinking/thematic.py) + `POST /api/ingest/upload` + `POST /api/graph/auto-link`: multi-file batch upload (`.pdf`/`.tex`/`.md`/`.txt`/`.bib`) with automatic thematic clustering, Paper-to-Hypothesis affinity discovery, and optional local Ollama quote-verified claim extraction.
  - Built [`src/claimthinking/inbox.py`](../src/claimthinking/inbox.py): **Hybrid MCP Task Inbox** (`list_pending_tasks`, `submit_task_result`, `claimthinking://inbox/pending`) enabling zero-API-cost handoff to the user's own active IDE/Claude subscription MCP session or instant dispatch to local Ollama.

---

## 2026-12-05 — Progressive Disclosure Usability Standards & Live Project/Git Progress View

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `usability`, `information-density`, `progressive-disclosure`, `git-tracking`, `project-status`
- **User Prompt / Core Ideas:**
  1. Flagged excessive immediately visible text in the Visualization Studio ("alles ist gleich da, ohne Dropdowns/aufpoppende Zusatzinfos") and mandated modern **Information Density & Progressive Disclosure** rules directly in `AGENTS.md`.
  2. Requested a dedicated **Project & Git Progress** page showing implemented features (`docs/FEATURES.md`) alongside real Git commit history and repo sync state.
- **Synthesis & Architectural Implications:**
  - Added **Section 4 (UI Usability, Information Density & Progressive Disclosure Standards)** to `AGENTS.md` (synced across `CLAUDE.md`, `GEMINI.md`, `.cursorrules`).
  - Refactored all 6 existing views with `<details>` accordions, `ⓘ` info popovers, sub-tab panels, and a single-model dropdown inspector (cutting default visible text dramatically).
  - Built [`src/claimthinking/project_status.py`](../src/claimthinking/project_status.py) + View 7 (`Project & Git`) exposing live feature status filters, `git log --shortstat`, remote ahead/behind counts, and collapsed `IDEA_LOG.md` timeline.

---

## 2026-12-05 — Explicit-Only Vercel Deployment Policy (No Auto-Deploy on Git Push)

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `vercel`, `deployment-policy`, `governance`, `agents-rules`
- **User Prompt / Core Idea:** Do not trigger a Vercel deployment on every Git push; codify in agent rules that deployments occur only when explicitly triggered.
- **Synthesis & Architectural Implications:**
  - Configured `"git": { "deploymentEnabled": false }` in [`vercel.json`](../vercel.json) (matching `Quotethinking` discipline).
  - Updated [`AGENTS.md`](../AGENTS.md) Section 5 (synced across `CLAUDE.md`, `GEMINI.md`, `.cursorrules`) and added an automated regression check in [`tests/test_project_status.py`](../tests/test_project_status.py).

---

## 2026-12-05 — Active Frontier Self-Benchmark MCP Loop & Live Database Transparency

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `benchmark`, `frontier-vs-local`, `mcp`, `sqlite-fts5`, `vector-db`, `nosql`, `transparency`
- **User Prompt / Core Idea:** Clarify how head-to-head **Frontier vs. Local** benchmarking works by letting the user's active terminal/IDE Frontier model (using existing subscription tokens) run `BM-01..BM-06` itself via prompt/MCP and write deterministic graded scores back into the comparison, alongside clear inspection of active FTS5/Vector/NoSQL databases.
- **Synthesis & Architectural Implications:**
  - Added `get_benchmark_suite` + `submit_frontier_benchmark` MCP tools ([`src/claimthinking/mcp_server.py`](../src/claimthinking/mcp_server.py)), `claimthinking bench --frontier-prompt` ([`src/claimthinking/cli.py`](../src/claimthinking/cli.py)), `POST /api/benchmarks/submit-external` ([`src/claimthinking/server.py`](../src/claimthinking/server.py)), and `merge_saved_benchmarks` ([`src/claimthinking/benchmark.py`](../src/claimthinking/benchmark.py)) cleanly separating `measured_local_run`, `measured_frontier_run`, and `reference_baseline`.
  - Executed a live `measured_frontier_run` self-benchmark with **Gemini 4 Hydrogen** (`6/6`, `0.95` overall) alongside live Ollama `qwen4:35b-a3b` (`4/6`, `0.667`, `36.6 tok/s`) in [`examples/exoplanet_vault/benchmarks/`](../examples/exoplanet_vault/benchmarks/).
  - Surfaced a collapsible **Active Databases & Storage Inspector** inside Search & DMS fed by `get_store_capabilities()` reporting live paths, sizes, chunk/vector counts, NoSQL collections (`thematic_links`, `hypothesis_affinities`, `mcp_inbox`), and optional pluggable adapters (`qdrant_rest`, `lancedb`, `mongodb_nosql`).

---

## 2026-12-05 — Thematic Feature Grouping, Original PDF Coverage Matrix & Shareable English PDF Brief

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `thematic-grouping`, `pdf-coverage`, `matthias-alignment`, `english-pdf`, `project-status`
- **User Prompt / Core Idea:** Requested (1) grouping implemented features by thematic domains, (2) a clear tracker showing which features from the original `paper-bibliothek.pdf` are already implemented vs. still missing, and (3) an updated shareable English PDF document for Matthias Frenzl summarizing mutual understanding, implemented status, and updated guide architecture.
- **Synthesis & Architectural Implications:**
  - Grouped [`docs/FEATURES.md`](../docs/FEATURES.md) into 5 thematic domains (`Governance & Alignment`, `Epistemic Verification & Graph`, `DMS, Search & Storage`, `AI, Benchmarks & Privacy`, `Studio UX & Delivery`) and updated `parse_features_markdown()` in [`src/claimthinking/project_status.py`](../src/claimthinking/project_status.py) plus View 7 filters/accordions.
  - Created [`docs/UPDATED_GUIDE_AND_COMPARISON.md`](../docs/UPDATED_GUIDE_AND_COMPARISON.md) containing the Matthias/Alexander alignment table, honest 18-row Original PDF Coverage Matrix (`implemented` / `partial` / `missing`, flagging remaining items such as neural reranker, `Z3`/`pySHACL`/`Lean 4` external integration, `NASA ADS` automated scraping, `Docling`/`Marker` OCR, and Path C cloud DB), and updated v0.2 English guide.
  - Built reproducible export script [`scripts/build_english_guide_pdf.py`](../scripts/build_english_guide_pdf.py) rendering [`docs/assets/claimthinking-updated-guide-en.pdf`](../docs/assets/claimthinking-updated-guide-en.pdf) and exposed `GET /api/docs/updated-guide.pdf` in View 7.

---

## 2026-12-05 — Self-Updating Apple-Style Scrollytelling Home Page

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `scrollytelling`, `landing-page`, `apple-ux`, `self-updating`, `features-driven`
- **User Prompt / Core Idea:** Requested a concise, professional home landing page styled with Apple-like scrollytelling that stays continuously up to date from `docs/FEATURES.md` and explains what Claimthinking does.
- **Synthesis & Architectural Implications:**
  - Added default Home view (`#view-home` / `data-view="home"`) in [`index.html`](../src/claimthinking/viz/ui/index.html), [`styles.css`](../src/claimthinking/viz/ui/styles.css), and [`app.js`](../src/claimthinking/viz/ui/app.js) shipped in both the local studio and the static Vercel demo bundle (`dist-vercel/index.html`).
  - Hero KPI ribbon, 5 sticky scroll chapters, interactive right-stage visual previews, and bottom CTA bar render **dynamically** from `project_status.categories`, `features`, `pdf_coverage`, `benchmarks.saved_local_runs`, `store_capabilities.stats`, and live Git commits (`IntersectionObserver` + scroll progress hairline + `prefers-reduced-motion` support).

---

## 2026-12-05 — Plain-Language Researcher Use-Case Playbook for Local vs. Frontier Benchmarks

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `researcher-ux`, `layman-friendly`, `benchmark-decision-guide`, `concrete-examples`, `use-cases`
- **User Prompt / Core Idea:** Emphasized that benchmark comparisons must clearly show concrete everyday research use cases with tangible examples—designed for domain scientists rather than LLM experts—explaining exactly when a local model works well vs. when to switch to a Frontier model.
- **Synthesis & Architectural Implications:**
  - Added [`get_researcher_decision_guide()`](../src/claimthinking/benchmark.py) surfaced under `benchmarks.researcher_guide` in [`server.py`](../src/claimthinking/server.py).
  - Rendered **„When to Use Which Model (Guide)“** as the default sub-panel in **Model Benchmarks** (plus a concise takeaway inside Scrollytelling Home Chapter 04): two clean side-by-side summary cards (**Use Local `qwen4:35b-a3b`** vs. **Switch to Frontier**), the non-AI deterministic safety rule (`Safety Net`), and 7 plain-language researcher scenarios (`TLP:RED` unpublished drafts, verbatim quote extraction, missing-answer abstention, Steelman counter-evidence, strict hypothesis structuring, measurement unit extraction, and `% vs. ppm` interval math) enriched dynamically with measured PASS/FAIL badges and concrete examples.

---

## 2026-12-05 — Web Ergonomics Polish & Project-Native Workspace Skills (`.agents/skills/`)

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `web-ux`, `hash-routing`, `toasts`, `quick-jump`, `workspace-skills`, `plugins`
- **User Prompt / Core Idea:** Requested semantic clickable Claimthinking brand logo returning to `#home`, standard modern website ergonomics, and an evaluation of whether dedicated workspace skills or plugins are needed.
- **Synthesis & Architectural Implications:**
  - Upgraded UI ergonomics across [`index.html`](../src/claimthinking/viz/ui/index.html), [`styles.css`](../src/claimthinking/viz/ui/styles.css), and [`app.js`](../src/claimthinking/viz/ui/app.js): semantic `<a href="#home">` brand link, full URL hash routing (`hashchange` / Browser Back-Forward), non-blocking toast stack (`#toastRegion`) replacing `alert()`, `⌘K`/`/` quick-jump palette + `Esc` modal closing, Permalink copy, floating `↑ Top` scroll button, clickable `TLP:RED` privacy modal, and horizontal mobile nav scrolling.
  - Added three repository-scoped Antigravity/agent skills under `.agents/skills/`: `claimthinking-ui-standards`, `claimthinking-epistemic-review`, and `claimthinking-benchmark-frontier`.

---

## 2026-12-05 — 20-Commit Semi-Automatic Home Rule, USP Matrix, Graph-to-Doc Copilot & Open-Source Branch Governance

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `si-units`, `20-commit-rule`, `usp-comparison`, `graph-to-doc`, `self-aware-copilot`, `branch-governance`
- **User Prompt / Core Ideas:**
  1. Asked for clear layman-friendly explanation of SI units and how deterministic bounds prevent hidden cross-paper unit contradictions.
  2. Defined the **Semi-Automatic Homepage Currency Rule**: raw git commit subjects aren't readable for end users; every 20 commits (or major milestones), an LLM editorial pass should refresh the Home narrative + competitive USP comparison table against typical research tools (`Zotero`, `Obsidian`, `Elicit`, `NotebookLM`, `PaperQA2`).
  3. Requested jumping directly from Constellation Graph nodes into source documents to reflect or generate hypotheses using a **self-aware local LLM** (knowing when local MoE vs. small edge 7B vs. Frontier is strongest) via an omnipresent Copilot drawer that can also propose new features safely on isolated branches under clean open-source branch management.
- **Synthesis & Architectural Implications:**
  - Added **Rule 6 (20-Commit Narrative Sync)** & **Rule 7 (Branch & AI-Draft Guard)** to [`AGENTS.md`](../AGENTS.md) (+ synced copies), plus [`CONTRIBUTING.md`](../CONTRIBUTING.md), `.github/pull_request_template.md`, `.github/workflows/ci.yml`, and `parse_home_sync_status()` / `get_competitive_usp_matrix()` in [`project_status.py`](../src/claimthinking/project_status.py).
  - Built [`build_model_self_awareness()`](../src/claimthinking/agents.py), [`create_safe_feature_branch_proposal()`](../src/claimthinking/agents.py), `POST /api/assistant/chat`, and `POST /api/assistant/propose-feature` in [`server.py`](../src/claimthinking/server.py).
  - Built interactive **Document Reader Modal** (`openDocumentReaderModal` accessible from Graph claims/papers/proofs and DMS rows) + slide-over **Self-Aware Copilot Drawer** (`#copilotDrawer`) + **Home Competitive USP Table** (`#homeComparisonTable`).

---

## 2026-12-05 — Starfleet-Inspired Epistemic Delta Logo & Calm Brand Craft

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `brand-identity`, `svg-logo`, `star-trek-subtle`, `usability`, `simplicity`
- **User Prompt / Core Idea:** Requested a recognizable, memorable custom logo for Claimthinking with subtle Star Trek echoes while keeping usability and simplicity as top priority.
- **Synthesis & Architectural Implications:**
  - Designed faceted Epistemic Delta SVG ([`logo.svg`](../src/claimthinking/viz/ui/logo.svg) / [`claimthinking-logo.svg`](../docs/assets/claimthinking-logo.svg)): dual-plane sapphire/sky Starfleet-inspired spire, ascending orbital proof arc, and single amber verified star node—visually inspected at 64 px Light/Dark and 24 px favicon scales via rendered PNG preview.
  - Added translucent glass `.topbar` with a minimal 2.5 px telemetry hairline, SVG favicon (`/logo.svg` + inline data URI in standalone exports), Hero emblem above the Scrollytelling headline, README badge, and masthead emblem in the English PDF guide.

---

## 2026-12-05 — Minimal Comparison Table (`-`) & Expandable Plain-English Feature Items on Home

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `usp-table`, `progressive-disclosure`, `scannability`, `expandable-features`
- **User Prompt / Core Idea:** Replace repetitive `None` labels with concise `-` dashes in the Home comparison table and make both comparison capabilities and Home feature items cleanly expandable with plain-English explanations of what each feature actually does.
- **Synthesis & Architectural Implications:**
  - Updated [`get_competitive_usp_matrix()`](../src/claimthinking/project_status.py) to use concise dashes (`-`) and plain-language `feature_detail` explanations inside collapsible `<details class="usp-details">` rows.
  - Turned static `.scrolly-pill` feature chips in `#scrollyStepsContainer` ([`app.js`](../src/claimthinking/viz/ui/app.js)) into expandable `<details class="scrolly-feature-item">` cards showing each capability's purpose, status, and module links without crowding default views.

---

## 2026-12-05 — Pivot Logo from Delta Chevron to Black Hole Event Horizon & Discovery Star

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `logo-design`, `black-hole`, `event-horizon`, `astrophysics-identity`, `minimal-svg`
- **User Prompt / Core Idea:** Requested refining the logo so it does not overly resemble Star Trek's combadge, preferring a star or black hole motif with clean usability and originality.
- **Synthesis & Architectural Implications:**
  - Redesigned [`logo.svg`](../src/claimthinking/viz/ui/logo.svg) / [`claimthinking-logo.svg`](../docs/assets/claimthinking-logo.svg) around a dark photon-ringed **Black Hole Event Horizon**, tilted two-part relativistic accretion arc, and single four-point amber **Discovery Star**. Visually verified on Light (64 px), Dark (64 px), and 24 px favicon sizes before rolling out across UI, static exports, README, and the English PDF guide.

---

## 2026-12-05 — Self-Explanatory Menu Hierarchy, Uncluttered Topbar Popover & Submenu Hints

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `navigation-ux`, `self-explanatory`, `topbar-cleanup`, `submenu-clarity`, `layman-friendly`
- **User Prompt / Core Idea:** Flagged cluttered top-right controls (`[Darwin] [researche|] [Link] [⌘K] ...`) and unclear developer jargon across navigation tabs and submenus; demanded self-explanatory menu labels and clear submenu guidance.
- **Synthesis & Architectural Implications:**
  - Consolidated 6 small top-right utility widgets into a single clean `Tools ▾` dropdown popover (`#topbarMenu`) keeping `Privacy: N Local-Only`, `Ask Copilot`, and `Tools ▾` at top right, with full-width author input and human-friendly OS labels (`macOS` instead of `Darwin`).
  - Renamed technical nav & submenu tabs into plain-English researcher language (`Evidence Graph`, `Hypothesis Matrix`, `Fact & Unit Check`, `AI Model Guide`, `Papers & Search`, `Team & Next Steps`, `Roadmap & PDF`) with 1-line helper hints directly under every toolbar and sub-tab bar.

---

## 2026-12-05 — Researcher-First Home Scrollytelling (Technical Details Deferred & Collapsible)

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `home-ux`, `plain-language`, `progressive-disclosure`, `scrollytelling`, `layman-first`
- **User Prompt / Core Idea:** Noted that the Home page felt too "nerdy" at first glance; requested leading with simple, crystal-clear messages for non-technical researchers and moving engineering, Git, and storage internals either to the end of the scrollstory or inside collapsible accordions.
- **Synthesis & Architectural Implications:**
  - Replaced technical hero kicker/chips (`Live from Git`, `Original PDF 9/18`, `TLP:RED Artifacts`) in [`index.html`](../src/claimthinking/viz/ui/index.html) and [`app.js`](../src/claimthinking/viz/ui/app.js) with everyday research value metrics (`Quotes Checked`, `Competing Ideas`, `Local-Only Files`, `Local vs. Cloud Guide`).
  - Reordered the 5 Home Scrollytelling chapters so researchers immediately see *Zero Hallucinations*, *Fair Hypothesis Testing*, *Private & Cost-Smart AI*, and *Visual Graph & Teamwork* first, placing *For Engineers & Reviewers* at Chapter 5 alongside collapsed `Technical specs` disclosures on each card and a collapsed `For Engineers & Power Users` accordion below the comparison table.
  - Simplified [`get_competitive_usp_matrix()`](../src/claimthinking/project_status.py) visible cell labels (`Offline-Only Mode`, `Exact Page Match`, `Contradiction Rank` / `ACH + Counter-Test`, `Auto Unit Check`) while keeping methodological/technical jargon inside clickable row explanations.

---

## 2026-12-05 — Isolated Project Spaces, Cross-Project Bridge Instances, Hypothesis Consequence Graph & Grounded Copilot Context

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `project-spaces`, `cross-project-bridge`, `consequence-graph`, `copilot-context`, `ollama-warmup`
- **User Prompt / Core Idea:** Reported that asking the local model *"Which hypotheses do we have?"* from General Vault returned a context-missing response, noted Ollama cold-load pauses need visual feedback, and asked for: (1) full codebase + vault grounding in Copilot, (2) a full Hypothesis Editor & interactive Consequence Graph showing upstream paper and downstream follow-on impact of any hypothesis revision, and (3) strict separation of hypotheses per Project Space with optional non-destructive Cross-Project Bridge instances for cross-domain synthesis & sharing without mutating original spaces.
- **Synthesis & Architectural Implications:**
  - Built [`spaces.py`](../src/claimthinking/spaces.py) isolating papers/claims/hypotheses per Project Space while supporting `bridge` instances (`shareable_clear` filtering out `TLP:RED`, read-only source attribution, blocking writes back to source spaces).
  - Built [`hypotheses_mgr.py`](../src/claimthinking/hypotheses_mgr.py) for plain-text hypothesis CRUD (`depends_on`, `conflicts_with`), deterministic consequence propagation, Before/After ACH shifts, and SVG graph payloads.
  - Fixed `/api/assistant/chat` (`_build_copilot_context()` in [`server.py`](../src/claimthinking/server.py)) so Copilot always receives all active hypotheses, papers, claims, consequence previews, and repository module summaries, paired with `/api/ollama/ps` + `/api/ollama/warmup` telemetry ([`benchmark.py`](../src/claimthinking/benchmark.py)) and a live UI load timer in [`app.js`](../src/claimthinking/viz/ui/app.js).

---

## 2026-12-05 — Integrated Open-Source Mozilla `PDF.js` Reader with Document & Paragraph Hypothesis Mapping

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `pdfjs`, `document-reader`, `hypothesis-provenance`, `paragraph-pinning`, `apache-2.0`
- **User Prompt / Core Idea:** Asked whether Claimthinking includes an integrated open-source PDF reader and explicitly challenged us to pick the highest-usability architecture (vendored `PDF.js`) while surfacing hypothesis origins both at the document overview level ("above the document") and concretely inline at specific passages/paragraphs.
- **Synthesis & Architectural Implications:**
  - Vendored official Mozilla `PDF.js 4.10.38` (Apache-2.0: `pdf.min.mjs`, `pdf.worker.min.mjs`, `pdf_viewer.css`, `LICENSE`) under [`vendor/pdfjs/`](../src/claimthinking/viz/ui/vendor/pdfjs/) served strictly from `localhost` (zero external CDN calls so `TLP:RED` documents remain air-gapped).
  - Updated [`dms.py`](../src/claimthinking/dms.py) to archive uploaded binary PDFs safely under gitignored `papers/_pdfs/<ID>.pdf` alongside plain-text Markdown AIPs and stream them via `GET /api/papers/<id>/pdf`.
  - Upgraded `openDocumentReaderModal()` in [`app.js`](../src/claimthinking/viz/ui/app.js) with a **Document Hypothesis Map** ribbon at the top, a synchronized **Split (`PDF.js` Canvas + TextLayer highlights + margin pins | Annotated Passages)** workspace, and `POST /api/claims/create` ([`hypotheses_mgr.py`](../src/claimthinking/hypotheses_mgr.py)) to select any PDF/paragraph snippet and verify-pin it straight to an existing or brand-new hypothesis.

---

## 2026-12-05 — Core Brand Principle: Token-Efficient Hybrid AI (Local + Global, Optionally Collaborative) & Falsification-First Motto

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `positioning`, `motto`, `token-efficiency`, `local-global-mix`, `collaborative`
- **User Prompt / Core Idea:** Questioned whether "verification" alone captures Claimthinking's primary motto and proposed explicitly surfacing: working with AI in a **token-efficient** way using **the best mix of local and global models — optionally also collaborative**.
- **Synthesis & Architectural Implications:**
  - Elevated the Hero headline from verification-only wording to **`Question every claim. Prove what holds.`** paired with the explicit positioning principle: *"Work with AI token-efficiently using the best mix of free local and global models—optionally collaborative across shareable project bridges."*
  - Refreshed [`index.html`](../src/claimthinking/viz/ui/index.html), [`app.js`](../src/claimthinking/viz/ui/app.js) (Hero, Chapter 03, Model Guide, Team Collaboration), and [`README.md`](../README.md) with unified, non-nerdy language.

---

## 2026-12-05 — Persistent Multi-Turn Copilot Sessions, Context Window Meter & Dark Mode Input Polish

- **Date:** 2026-12-05
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `copilot-sessions`, `context-window`, `persistence`, `multi-turn`, `dark-mode-css`
- **User Prompt / Core Idea:** Pointed out unstyled `<textarea>` white box & cramped helper text in Dark Mode screenshot, asked whether Copilot calls were stateless fire-and-forget vs. true persistent sessions across page reloads, and requested live Context Window metering.
- **Synthesis & Architectural Implications:**
  - Built [`sessions.py`](../src/claimthinking/sessions.py) storing gitignored per-space multi-turn chat sessions (`<space_dir>/.claimthinking/sessions/*.json`) plus `localStorage` active-session ID recovery so conversations survive browser reloads and remain strictly isolated per Project Space.
  - Upgraded `/api/assistant/chat` to forward multi-turn history within active `num_ctx` budgets (`get_ollama_model_context_info()` via `/api/show`), track exact `prompt_eval_count + eval_count`, and display a live Context Window bar inside `#copilotDrawer`.
  - Fixed global `<textarea>` styling (`background: var(--bg-surface)`, crisp Dark Mode contrast) and bumped `.view-subtitle` / `.subtab-hint` / placeholder sizing to `13–13.5px`.

---

## 2026-12-05 — Copilot Sessions Review: Stateless Ollama, KV-Cache Prefix, Auto-Compaction & Plain-Language Privacy Labels

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `copilot-sessions`, `context-window`, `auto-compaction`, `kv-cache`, `tlp-firewall`, `ux-copy`
- **User Prompt / Core Idea:** Asked whether local-model calls (qwen4:35b-a3b) are fire-and-forget or long sessions needing auto-compact, how chats survive page reloads, and pointed out the unexplained "2 Local-Only" label in the menu and on the Home page.
- **Synthesis & Architectural Implications:**
  - Ollama `/api/chat` keeps no conversation state; only the KV cache of a loaded model survives between calls (within `keep_alive`). A "session" is therefore our persisted transcript, re-sent every turn. Consequence: the system prompt must stay byte-identical between turns, otherwise the whole prompt is re-prefilled every turn. Per-turn focus (selected paper page, consequence simulation, module symbols) moved from the system prompt into the user turn.
  - Auto-compaction is needed once history exceeds the `num_ctx` budget; silent sliding-window truncation loses decisions. Older turns are now folded into a running summary by the same local model, with hysteresis (keep ~50% of the budget verbatim) so it does not fire every turn. The summary is labelled AI synthesis, never evidence.
  - Found and fixed: offline fallback summaries were replayed to the model as if it had said them; warm-up loaded the model with a different `num_ctx` than chat (forcing a reload); non-atomic session writes; `claimthinking export-html` embedded private chat transcripts; a TLP:RED space would send its full grounding to any `OLLAMA_BASE_URL`, including remote hosts.
  - "2 Local-Only" was a number without a noun and also undercounted (claims were ignored). Replaced with "N private items" plus a breakdown ("1 paper, 1 claim, 1 hypothesis — read only by AI on this computer") from one shared `countPrivateItems()` helper. Replaced other shorthand ("4H / 6P", "Self-Awareness: (5/6 (83%))", "Ask Self-Aware Assistant").
  - Open risk: grounding includes every claim of the space each turn; this does not scale past a few hundred claims and needs retrieval-based grounding.
- **Status / Linked Files:** `built_local` + tests: [`sessions.py`](../src/claimthinking/sessions.py), [`server.py`](../src/claimthinking/server.py), [`benchmark.py`](../src/claimthinking/benchmark.py), [`app.js`](../src/claimthinking/viz/ui/app.js), [`test_spaces_consequences_and_copilot.py`](../tests/test_spaces_consequences_and_copilot.py), CT-034 in [`FEATURES.md`](FEATURES.md).

---

## 2026-12-05 — Motto: "Every hypothesis, tested on every page."

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `positioning`, `motto`, `hypothesis-overlay`, `local-first`, `hybrid-ai`, `collaboration`
- **User Prompt / Core Idea:** The deployed tagline "Proof before fluent guesses" (and the later "Question every claim. Prove what holds.") is proof-only. The platform is equally about working locally / hybrid with local and frontier models, and about laying hypotheses — one's own, collaborators', and the AI's — over a single document and across many documents.
- **Synthesis & Architectural Implications:**
  - Headline: **"Every hypothesis, tested on every page."** It names the object (hypotheses, regardless of author), the method (testing, not confirming) and the scope (one page, one paper, a whole library). It deliberately does not carry the local/hybrid message: a headline with four ideas is not remembered.
  - The local/hybrid and team message moved into the kicker ("Local-first AI · Frontier models when you choose · Built for research teams") and the lead ("Lay your own hypotheses, your collaborators' and the AI's over one paper or a whole library … frontier models join only when you choose").
  - Rejected: "Every hypothesis. Every page. Your machine." (contradicts optional frontier use and collaboration); "Question every claim. Prove what holds." (claims-only, no hypotheses, no overlay).
  - The live Vercel demo still shows the old tagline; it changes only on an explicit deployment (§5.5).
- **Status / Linked Files:** `built_local`: [`index.html`](../src/claimthinking/viz/ui/index.html), [`app.js`](../src/claimthinking/viz/ui/app.js), [`README.md`](../README.md); project skills under `.claude/skills/`.

---

## 2026-12-05 — Large corpora, guest questions, hypothesis provenance, navigable graphs

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `scale`, `digests`, `jobs`, `guest-access`, `hypothesis-spaces`, `provenance`, `graph-ux`, `usability`, `philosophy`, `privacy`
- **User Prompt / Core Idea:** Handle many large PDFs (summaries with "more detail on pages X–Y", progress bars, searches as background jobs). Let outsiders ask our document base with their own hypotheses, visibly referring to or proposing changes to ours. Projects hold versioned hypothesis spaces with scenarios; several projects merge into a branch without changing the originals; spaces can be shared or fully opened, including to frontier providers. Record the philosophy: AI makes researchers more cautious about publishing early; they reflect in groups first. Graph nodes must be clickable and always explain what they are, where they come from, who created them, when, on what basis, and which versions exist; hypotheses as smart cards with optional author context and references to a document, page or paragraph.
- **Synthesis & Architectural Implications:**
  - Scale was the real risk: workspace load took >10 min on a 400-paper synthetic vault because thematic links were rewritten O(n²) on every load. Fixed with incremental indexing, parse cache, lazy page text and top-k links (CT-035). Measured numbers are local runs only (Apple M4 Pro), not benchmarks.
  - Digests are AI synthesis, never evidence: they only route the search to page ranges; every passage shown is verbatim source text (CT-036).
  - Guest editing was rejected: guests submit proposals into a quarantine inbox; acceptance creates a new version with attribution. Guest retrieval must be filtered before retrieval, not at display, or answers leak RED documents (docs/HYPOTHESIS_SPACES.md).
  - Opening a space without a priority record defeats the stated philosophy; timestamps come first (CT-B05).
  - Document references store a locator, never text. The card reads the text from the archived page, so references cannot carry fabricated quotes. Found while testing: an auto-generated change note named a private document in shareable exports; free text naming a RED document is now withheld. Also found: exports embedded local filesystem paths (user name), and the static demo build lost page text after lazy loading; both fixed (CT-041).
  - The philosophy is written as a falsifiable hypothesis with its own counter-evidence (open-science mandates), not as a slogan (docs/PHILOSOPHY.md).
  - Usability became hard rules in the agent charter (§4.5–4.8): clickable terms, "learn more" on every choice, process-ordered menu, navigable graphs with legends, smart cards, short deterministic scroll stories, no third-party brand names ("Copilot" → "AI Assistant").
- **Status / Linked Files:** `verified` for CT-035–CT-041 (tests + browser check); backlog CT-B01–CT-B13 in [`FEATURES.md`](FEATURES.md); [`PHILOSOPHY.md`](PHILOSOPHY.md); [`HYPOTHESIS_SPACES.md`](HYPOTHESIS_SPACES.md); [`hypothesis_provenance.py`](../src/claimthinking/hypothesis_provenance.py).

---

## 2026-12-05 — Upload first, comparison table follows the tracker, Help apart from Settings, federation instead of P2P

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `upload`, `usability`, `plain-language`, `comparison-table`, `layout`, `collaboration`, `p2p`, `federation`, `privacy`
- **User Prompt / Core Idea:** Researchers could not find where to upload documents or which file types work; the upload must be the obvious first action with allowed types, privacy level, progress, results and the next step, plus adding a PDF to an existing document. The Collect & Read, Check and Home comparison views looked chaotic (badges floating mid-row, bars without explanation, nothing aligned). The comparison table should show more of what we have, mark firmly planned items as "Next release", and update automatically when features are added. Settings mixed configuration with the glossary. Question: should Claimthinking become an optional peer-to-peer network where instances share projects or invite others to validate hypotheses, while anyone can stay fully private?
- **Synthesis & Architectural Implications:**
  - Upload rules live in one module (`uploads.py`); the browser checks the same rules first and a test keeps `accept`, `app.js` and the visible type list in sync. Files go one per request so progress is real; the search index is rebuilt once at the end.
  - Found a data-loss bug: uploading a file whose name matched an existing citation key overwrote that document and its PDF without notice. Keys are now unique; nothing is ever overwritten.
  - "Add the PDF" never replaces the archived text: existing quotes were verified against it. The PDF's own text is compared with the quotes to catch a wrong file, as a warning, not a block.
  - Scanned PDFs are detected (pages with almost no text) and the UI says plainly that there is no OCR. The first draft named macOS Preview as an OCR tool; removed, because it cannot reliably export a searchable PDF.
  - The comparison table moved from Python into FEATURES.md §7. Release state is derived from feature status; competitor columns stay human judgment, so "automatic" means: status updates itself, and a test forces a decision (row or exemption) for every new feature. Pejorative cells ("Hairball", "Opaque AI") were replaced by neutral wording.
  - Root cause of floating badges: disclosure summaries used `space-between` with three children (title, badge, arrow). The Check view's "Candidates" tile actually counted info findings; renamed to match what it counts.
  - Help (glossary, research steps, about) is separated from Settings (things you set up or check); the charter §4.5 was updated accordingly.
  - The reported top-bar clipping at ~1440 px could not be reproduced with the current code at 1152–1920 px; the bars were made robust anyway (short select options, wrapping actions) and verify-ui now checks them with a long project name. The footer overlap by the Ask AI button was reproduced on short pages and fixed.
  - P2P recommendation: do not build a peer-to-peer network (discovery, NAT traversal, always-on nodes and sync conflicts add attack surface for little gain). Prefer federation by signed, TLP-filtered challenge bundles with a priority timestamp first and a quarantine inbox on return; transport-agnostic, works offline, and private work simply shares nothing. Identity and sign-in (CT-B14) come first: today the server has no authentication. Honest limit: without the document text a colleague cannot check quotes, only logic and falsification.
- **Status / Linked Files:** `verified`: CT-042, CT-043, CT-044 in [`FEATURES.md`](FEATURES.md); proposals CT-B14, CT-B15 `planned`; [`uploads.py`](../src/claimthinking/uploads.py), [`project_status.py`](../src/claimthinking/project_status.py), [`test_uploads.py`](../tests/test_uploads.py).

---

## 2026-12-05 — Upload failed with "connection failed": root cause, safe retries, visible app and AI state; formats, API docs, density

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `upload`, `resilience`, `local-ai`, `formats`, `api-docs`, `mcp`, `schema`, `usability`, `density`, `privacy`
- **User Prompt / Core Idea:** Two PDF uploads ended with "Connection to the local server failed". The researcher suspected the sleeping local model and asked that uploads do not simply end: everything can be tried again, and one sees at once whether the model is active. Questions: why not Word (.doc/.docx) and other open formats? Should we document our API (Swagger), MCP and database schemas, and would Prisma help? The text and information density is still a bit too high (screenshot of 2 Hypotheses).
- **Synthesis & Architectural Implications:**
  - Root cause, reproduced with the exact code the researcher's server was started with (commit `9a0abb6`) and the same vault state: both PDFs were read and stored, then the index rebuild crashed on an index file written by newer code (`table embeddings has no column named vector_json`). The handler raised, the server closed the connection without an answer, and the browser could only say "connection failed". The local model was not involved: uploads never call it. The current index code already rebuilds on a schema version change; the lasting fix is that every request now gets an answer (readable 500), plus `GET /api/health`.
  - A dropped answer leaves it unknown whether the file arrived. Retrying is only safe if the server recognises the same bytes: uploads are now deduplicated by SHA-256 ("already in this project"). The page waits up to 30 s for the app, retries once by itself, then offers "Try again" per file and for all.
  - The old code had also overwritten the first book with the second (both names truncated to the same ID); the current code already prevents that (CT-042).
  - Privacy incident, caught before any push: `serve` without `--vault` opens the demo vault inside the repository, so the uploaded book (TLP:RED, copyrighted) landed in `examples/` and was swept into a local commit. It was removed from that commit; the file stays on disk. Now a test fails when documents uploaded into the demo vault are tracked, and tests and verify-ui copy only tracked demo files. Open decision: should `serve` refuse uploads into the demo vault or default to a vault outside the repository?
  - Formats: nothing technical blocks .docx/.odt/.epub/.html (ZIP + XML or plain markup); what is missing is an honest locator, because Word has no fixed pages. Headings as sections, never invented page numbers (CT-B16).
  - API/MCP/schema docs: yes, generated from code so they cannot drift (CT-B17). Prisma: no. It is a Node/TypeScript ORM; this is a Python standard-library server whose SQLite files are disposable caches with a schema version, and the Markdown vault is the source of truth. An ORM adds a toolchain and a second schema to keep in sync for no gain.
  - Density: agreed it is still too high; recorded as CT-B18 with a concrete direction and a measurable check, not fixed in this change.
- **Status / Linked Files:** CT-042 updated in [`FEATURES.md`](FEATURES.md); CT-B16, CT-B17, CT-B18 `planned`; [`server.py`](../src/claimthinking/server.py), [`uploads.py`](../src/claimthinking/uploads.py), [`test_uploads.py`](../tests/test_uploads.py), [`test_demo_vault_hygiene.py`](../tests/test_demo_vault_hygiene.py), [`demo_vault.py`](../tests/demo_vault.py).

---

## 2026-12-05 — Density is measured, waiting is visible, and the GUI needs a written design guideline

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `usability`, `density`, `layout`, `busy-feedback`, `local-ai`, `design-guideline`, `home-narrative`
- **User Prompt / Core Idea:** (1) Lower the information density, starting with 2 Hypotheses (one row per hypothesis, details on click, badges only when they carry information, actions in one menu), then Collect & Read and Home, with a measurable check. (2) Home "is not professional": the footer is not at the bottom, elements are not aligned, some are bigger than others for no visible reason. (3) Make it a rule that every button with an asynchronous function shows that it is working, above all for local LLM calls: clicking the local-AI status in the top bar or the checks in Settings gave no visual feedback at all. (4) "It is not lean and clean, it looks carelessly thrown together. Are there no guidelines we can record as a rule?"
- **Synthesis & Architectural Implications:**
  - Density is now a number, not an opinion: verify-ui counts visible words above the fold at 1440x900 and fails above 150 (about 40 s of reading at 238 words/min, Brysbaert 2019). Measured on the demo vault: Hypotheses 314 -> 68, Collect & Read 193 -> 125, Home 186 -> 146. Check (179) and Settings (211) still exceed it and carry caps that may only go down. Limitation stated openly: a word count does not judge visual quality; a calm screen can still look careless.
  - The project's usual privacy level is derived from the hypotheses (most common level) because projects have no stored default; only deviations get a badge and the level is stated once above the list, so private items are never silently hidden. If the owner wants a stored per-project default, that is a model change (space.json), not a UI tweak.
  - "Include Pending Claims" only filters matrix rows (the ranking already counts approved, verified quotes only), so it moved into Compare (ACH); keeping it in the view toolbar was the cause of the clipping.
  - Footer root cause: the Ask AI clearance was padding on the page shell after the footer, so every short page ended with 72 px of empty background below the footer. The clearance now sits above the footer.
  - Home narrative refresh (21 commits since the anchor): kicker removed, lead shortened, number tiles say what each number means, chapter eyebrows in plain words. "Zero hallucinations" was removed as an overclaim: code verifies quotes, but AI synthesis can still be wrong. The local-model tile says "score", not "solved tasks", because the stored value is a score.
  - Busy feedback is a charter rule (section 4.9) with two layers: `runBusy()` with a working label and seconds counter for slow actions, and a fetch-based safety net that marks any clicked control busy until its request answers. The safety net cannot see requests started after an await, so slow actions must still use `runBusy()` explicitly. Two real bugs were found by the new check: status re-renders wiped the busy state, and the verify-ui upload hook released every intercepted request.
  - On (4), honestly: the repository has rules for density and self-explanation but no visual design guideline (spacing scale, type scale, control sizes, form and dialog patterns), so every view was styled locally and fixes were per screen. Example from the researcher's screenshot of "New project": one label left of its field and the next above its field, a learn-more link rendered as a full-size box, a full-width primary button, an all-caps section label, and jargon in a placeholder. Decision: write a short, checkable guideline (tokens plus component patterns) and enforce the measurable parts in verify-ui, instead of more per-view patches.
- **Status / Linked Files:** `verified`: CT-045, CT-046 in [`FEATURES.md`](FEATURES.md); CT-B18 `in_progress`; design guideline next; [`app.js`](../src/claimthinking/viz/ui/app.js), [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs), charter section 4.9 in [`CLAUDE.md`](../CLAUDE.md).

---

## 2026-12-05 — The drop zone shows that it absorbs knowledge; Ask AI looks alive

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `ui`, `upload`, `motion`, `ask-ai`, `responsive`
- **User Prompt / Core Idea:** The researcher asked for an effect on the upload drop zone where documents and "knowledge" are pulled in perspective into it, so that the zone says by itself "I absorb knowledge, give me your document"; the Ask AI button should get a nice effect too; both fully responsive.
- **Synthesis & Architectural Implications:**
  - The vanishing point is the core above the title: the page layers are 0×0 boxes in the core centre with `perspective`, so `translateZ` alone makes pages shrink into the core. They spiral in from the zone edges (radius in `cqw`, the drop zone is an inline-size container), mostly from the sides because the zone is wide and short.
  - Calm by default (CLAUDE.md §4.1): a slow stream; a faster stream fades in only on hover or while files are over the zone, the core gulps on drop. Hover never changes a running animation's duration (that jumps); a second, paused layer is shown instead.
  - Stacking pitfall found while building: transforming the core would give it its own stacking context and lift the pages above the title text, so only its pseudo-elements and icon scale (`scale` property, which also runs alongside the rim's spin).
  - Ask AI: orbiting conic border via a registered `@property` angle, spark rotating by 90° (four-fold symmetric, so no jump), and a light sweep every 9 s. `::before` is left free because the busy safety net (§4.9) draws its spinner there. The dark theme previously showed white text on `#60a5fa`; a fixed blue→violet fill fixes the contrast.
  - Not fixed (found during the check): at 375 px the document table in Collect & Read makes the page scroll sideways; verify-ui does not test widths below 1280 px.
- **Status / Linked Files:** `verified` (verify-ui after the final edit) — [`index.html`](../src/claimthinking/viz/ui/index.html), [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`app.js`](../src/claimthinking/viz/ui/app.js), CT-042.

---

## 2026-12-05 — One design for the app and the public website, written down and measured

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `design-guideline`, `design-tokens`, `forms`, `dialogs`, `public-website`, `privacy`, `verification`
- **User Prompt / Core Idea:** "The guideline should test our whole website right away" and "our website must use the same design layout."
- **Synthesis & Architectural Implications:**
  - The guideline ([`UI_GUIDELINES.md`](UI_GUIDELINES.md)) has only rules a browser can measure, plus three questions for the human look at the screenshots. Rules that cannot be measured are written as questions, not as rules, so the audit does not claim to check what it cannot see.
  - Same design by construction, not by discipline: the public demo is built from the same `index.html`, `styles.css` and `app.js`, and the audit runs on both. A separate marketing site would need its own audit run and should reuse `styles.css`.
  - Measure first, then fix: the first audit run found 818 distinct violations (mostly font sizes off the scale, labels beside fields, buttons below 38 px through inline overrides). A bulk token normalization fixed most of them; the rest needed pattern changes (form stack, icon close, one primary). Fixing pages one by one, as before, would not have converged.
  - Two audit bugs found on the way, both of the "false pass" kind: decorative 3D artwork gave timing-dependent results (now exempt as `aria-hidden` decor), and a stopped server produced "all rules hold" with zero views checked (now exit 2). Lesson: every checker must fail when it saw nothing.
  - Privacy finding while building the website for the audit: the demo build would have published uncommitted uploads from the demo vault and the local `git status` with private file names. Fixed and tested (CT-048). This also bears on the open owner decision whether `serve` should refuse uploads into the demo vault: with the fix the public build is safe either way, but the working copy still mixes demo and private files.
  - Trade-off accepted: the 24 px minimum for small clickable things follows WCAG 2.2 (2.5.8); the stricter 38 px from the charter applies to buttons and fields only, otherwise inline badges and summaries would have to grow and add visual weight.
- **Status / Linked Files:** `verified`: CT-047, CT-048 in [`FEATURES.md`](FEATURES.md); [`UI_GUIDELINES.md`](UI_GUIDELINES.md); charter section 4.10 in [`CLAUDE.md`](../CLAUDE.md); [`design_audit.mjs`](../.claude/skills/verify-ui/scripts/design_audit.mjs); [`build_vercel_demo.py`](../scripts/build_vercel_demo.py).

---

## 2026-12-05 — Owner decisions: guests, cloud hand-off, demo documents, comparison columns

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `decisions`, `guest-access`, `frontier-handoff`, `demo-projects`, `comparison`, `privacy`
- **User Prompt / Core Idea:** Answers to five open questions. (1) "You can upload anything into the demo folder, right?" (2) Guests need the usual functions, such as signing in as a guest. (3) Handing a project with private items to a cloud model is fine; the user only has to know it and get information when switching. (4) Search for openly licensed documents yourself or write fictional ones. (5) Find fitting products for the comparison yourself; "Next release" rows are public.
- **Synthesis & Architectural Implications:**
  - (1) Technically yes, and that is the problem: `serve` started in the repository uses `examples/exoplanet_vault` by default, uploaded PDFs are ignored by Git, but their extracted text (`papers/*.md`) is not, so one `git add -A` publishes the full text of an uploaded book in a public repository. The demo build is safe since CT-048; the repository is not. Recommendation to the owner: start without `--vault` in a personal folder outside the repository and open the example explicitly. Awaiting the owner's choice.
  - (2) Guest sign-in needs a place where the app is reachable for others; today it listens on this computer only and has no sign-in (CT-B14). The hosting choice (tunnel, lab server, hosted service) is still the owner's, because it decides cost, uptime and where private data lives.
  - (3) Matches what exists: "Continue in a frontier model" sends nothing by itself; it prepares a prompt, warns when the project has private items and needs a confirmation before copying. The charter (section 2.4) stays as it is: the app itself never sends private (TLP:RED) items to a cloud API. A future direct cloud model in the assistant must therefore leave private items out and say so when the user switches ("3 private items are left out"). If the owner wants the app itself to send private items, that is a charter change and would make the Home claim "never leave this computer" false.
  - (4) Fictional documents are allowed for the demo projects if they are labelled as fictional; openly licensed ones need license and source. Fictional is the safer default: no license risk, and quotes can be designed to exercise contradictions and unit conflicts.
  - (5) Added scite and AnythingLLM after a web search, as the closest tools on two of our claims (contrasting citations; local document chat). Fairness: their cells name what they do well ("Contrasting citations", "Local possible") instead of a dash. Not added: Consensus, SciSpace, Undermind (search and summary tools, already represented by Elicit); open ACH tools (Open Synthesis, in maintenance, no AI). More columns would make the table hard to read at 1440 px.
- **Status / Linked Files:** comparison table in [`FEATURES.md`](FEATURES.md) section 7; CT-B01 and CT-B08 updated; (1) and (2) await the owner.

---

## 2026-12-05 — Three ways to run it: own computer, own server, Vercel

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `deployment`, `vercel`, `docker`, `download`, `privacy`, `defaults`
- **User Prompt / Core Idea:** Follow the recommendation: documents go into the researcher's own folder, not the example folder in the repository. Support all three ways to run it: "I want the product on Vercel, but it must also be possible to download it and run it locally on a PC or on an own server."
- **Synthesis & Architectural Implications:**
  - The three ways differ in what they may hold, not only in where they run. The charter says private (`TLP:RED`) items never leave the researcher's computer, so a shared server and Vercel hold lab, collaborator and public items only. This is stated in [`DEPLOYMENT.md`](DEPLOYMENT.md) and must be visible in the hosted upload page.
  - Checking the existing setup for these three ways found five real problems, all now fixed and tested: Docker Compose published the studio (no sign-in) and the Qdrant vector store on every network interface; the image copied `examples/` including uncommitted uploads; the Vercel build (changed earlier today to read Git) would have failed on Vercel, which receives no `.git`, and the upload would still have carried the whole working copy; the installable package left out the PDF viewer. Lesson: "works on my machine in the repository" hid every one of them; the download test (clean venv, installed wheel, empty folder) is the check that found the packaging bug.
  - Vercel now receives a page built on the researcher's computer, never source files. Simpler and safer than teaching Vercel which files are committed.
  - `serve --host 0.0.0.0` is refused until sign-in exists (CT-B14). Reaching an own server goes through an SSH tunnel meanwhile. Trade-off: less convenient, but an open studio without sign-in would expose everything.
  - The full hosted app (CT-B19) is a project of its own: online storage (Git repository per project keeps the plain-text principle), accounts and guests, cloud AI only, stateless request handlers.
- **Status / Linked Files:** CT-049 `verified`; CT-B19, CT-B20 `planned`; CT-B01 updated in [`FEATURES.md`](FEATURES.md); [`DEPLOYMENT.md`](DEPLOYMENT.md); [`cli.py`](../src/claimthinking/cli.py); [`docker-compose.yml`](../docker-compose.yml); [`.vercelignore`](../.vercelignore).

---

## 2026-12-05 — The core is combining hypotheses into new ones; own AI keys; layout that lines up

- **Date:** 2026-12-05
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `positioning`, `hypothesis-synthesis`, `ai-assist`, `api-keys`, `layout`, `design-audit`
- **User Prompt / Core Idea:** (1) "It is not only about identifying contradicting papers, but about combining hypotheses from papers to derive or propose new hypotheses, isn't it? Exactly here AI should support, or the researcher's impulse." (2) "Besides Ollama, allow setting your own key: as administrator (global) or as user, overriding the global one with an own key." (3) A screenshot of the roadmap screen: "this does not look clean (layout)".
- **Synthesis & Architectural Implications:**
  - (1) Correct, and the product under-serves it. Home, the motto and the comparison table speak almost only about checking and contradictions; combining is the creative step those checks are for. Today there is only the `derived_from` field and one reader prompt, no workflow. Plan in CT-B21. The checks stay the guard rail: a combined hypothesis, from a person or from AI, starts `untested` and must pass counter-evidence search and the ACH ranking like any other. AI proposals must name their inputs and the bridging assumption, so the researcher can see why two findings were joined; quotes may only come from existing verified claims. The Home narrative needs a refresh once CT-B21 ships (lead: combine, then test).
  - (2) Design in CT-B22. Key point: a personal key that stays in the browser and is used per request needs no sign-in and works the same on the own computer, an own server and Vercel. The global key is set by whoever runs the app until CT-B14 adds roles. Privacy does not change with a key: private items are never sent to a cloud model.
  - (3) The roadmap screen was never checked: the audit only visited views in the main navigation, not the two in the Tools menu. Its tables each computed their own column widths (columns jumped between groups), the base table style aligned cells to the top while some tables overrode it (88 rows misaligned once measured), and feature details opened as browser-default triangles inside cells. Fixed with one rule (cells centered in every table), a shared fixed column grid for repeated tables, details in a dialog, and three new audit rules (row alignment, table columns across groups, disclosure marker), each shown to fail on the old state before the fix. Lesson repeated from earlier today: a check that does not visit a screen cannot vouch for it.
- **Status / Linked Files:** CT-B21, CT-B22 `planned` and CT-047 updated in [`FEATURES.md`](FEATURES.md); [`UI_GUIDELINES.md`](UI_GUIDELINES.md) section 7; [`design_audit.mjs`](../.claude/skills/verify-ui/scripts/design_audit.mjs).

---

## 2026-12-06 — Combining built: AI proposes, code checks, the researcher decides; the reader's placement checked

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `hypothesis-synthesis`, `ai-assist`, `zero-trust`, `provenance`, `reader`, `usability`
- **User Prompt / Core Idea:** "Build it, and check whether we already have a PDF reader with simple but usable functions (placing hypotheses)."
- **Synthesis & Architectural Implications:**
  - Combining (CT-050) follows "AI proposes, deterministic code verifies" literally. The model gets only the items the researcher picked plus their idea; its answer must be JSON, and code then removes every item it was not given and every cited finding that is not verified word for word, and marks a missing test or a near-duplicate. The researcher sees what was removed and why. A model that invents an ID gains nothing.
  - Proposals are files, not chat messages: `proposals/P-xxx.md` with status, model, inputs, the researcher's idea and who decided when. Rejected proposals stay, so the record of what the AI suggested and what the human chose is part of the research folder (PROV-O: generated by, derived from, accepted by).
  - An accepted proposal is credited to "AI (model)" as author and to the researcher as editor, starts `untested`, and cannot be accepted without a falsification condition. The AI never gets the last word on what counts as a hypothesis.
  - Privacy sits in one place (`ai_providers.ask_model()`): the strictest level of the inputs decides, and a refused call sends nothing (tested by patching the network call). CT-B22 (own keys) plugs in there, so the rule cannot be forgotten in a new feature.
  - Trade-off: the checks guarantee that a proposal only rests on verified material, not that it is a good idea. Quality of real local-model proposals was not measured; that needs a small evaluation set (several pick sets, judged by a researcher).
  - Reader, checked: placement exists only in the text view and per paragraph; there were three loose buttons per paragraph ("+ Attach to hypothesis", "Reference", "Ask AI") whose difference was not clear, and no way to start a new hypothesis from a paragraph. Now one menu per paragraph says what each choice does ("Start a new hypothesis here", "Quote it as evidence…", "Mark as basis of a hypothesis…", "Ask AI about it"). Still missing (CT-B06): markers for hypotheses in the original-PDF view, "new hypothesis" and "mark as basis" from a PDF selection, drag-to-place.
  - A demo proposal written by hand (labelled so in the file and on the card) lets visitors of the public demo see the feature without an AI, as the owner allowed for fictional demo content if labelled.
- **Status / Linked Files:** CT-050 in [`FEATURES.md`](FEATURES.md) (replaces CT-B21); CT-B06 updated; [`synthesis.py`](../src/claimthinking/synthesis.py), [`ai_providers.py`](../src/claimthinking/ai_providers.py), [`tests/test_synthesis.py`](../tests/test_synthesis.py).

---

## 2026-12-06 — Documents show what they are; notes on text, PDF passages and image regions; uploads never wait for an AI

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `documents`, `file-types`, `annotations`, `images`, `word`, `graph`, `privacy`, `handoff`, `comparison-table`, `evaluation`
- **User Prompt / Core Idea:** (1) For the next agent's handoff: "How good real proposals of a local model are was not measured. The checks only ensure that a proposal rests on checked material, not that it is good in substance; that needs a few test cases judged by a researcher. The graph has no edges yet showing which hypotheses a new one was combined from." (2) "The product comparison table should become more detailed." (3) "Which file shows documents in the PDF reader? The graph must already show which document is stored in a node (txt, pdf, md, doc/docx, ...). Images must be allowed and annotatable: not only hypotheses, annotations must be possible too." (4) "Shouldn't an upload check that an AI model is available before it is processed and indexed?"
- **Synthesis & Architectural Implications:**
  - (1) Recorded as CT-B24 (evaluation set) and CT-B25 (combined-from edges). The data for the edges already exists (`derived_from`, `toulmin.grounds`), but `derived_from` also marks copies, so a naive edge would mislabel copies as combinations.
  - (2) Recorded as CT-B23, scope to be confirmed. Risk: the table is public and speaks about other companies' products; more detail without a source and a date makes it less trustworthy, not more. Rule proposed: every competitor cell gets an official source and a checked-on date, otherwise "unclear".
  - (3) The reader is `openDocumentReaderModal` in `app.js`, using the bundled PDF.js; the server delivers the file at `GET /api/papers/<id>/pdf`. Everything else was shown as extracted text only. Built: one format table (`doc_formats.py`) that uploads, graph, list and reader share (CT-051); Word in sections (a .docx has no fixed pages, so the locator says "section", never an invented page number); images as documents and notes (annotations) on paragraphs, PDF passages, image boxes or whole documents (CT-052). A note is deliberately not a hypothesis and not evidence: it claims nothing and changes no status, so it cannot weaken the falsification-first method. Stored as one Markdown file per note, exported as W3C Web Annotation. Rejected: SVG images (they can carry scripts), legacy .doc (needs LibreOffice; refused with "save as .docx"), notes as graph nodes for now (the graph shows a note count per document instead, to keep it readable).
  - (3) Found and fixed on the way: uploaded `.md` files were stored as `text/plain` and BibTeX entries as Markdown, so the file type was lost; graph nodes were not reachable with the keyboard (CLAUDE.md 4.6); `.gitignore` covered private PDFs but not uploaded Word files or images; ribbon buttons in the reader were 18 px tall (WCAG 24 px), which the audit had never seen because it opened a document without links. A real bug only the screenshots showed: the image area was wider than the image, so drawn boxes were stored relative to the wrong width; all scripted checks were green at that moment. Third time this week that a green audit hid a visible bug.
  - (4) No, by design. Upload and indexing are deterministic (text extraction, SHA-256, SQLite FTS5, hash-based related-document links) and must work with the AI asleep or switched off; a pre-check would block uploads for nothing. Only the optional steps after it (summaries, AI proposals, Ask AI) need a model and check its status themselves. Real problem found while checking: with Ollama embeddings switched on and Ollama not answering, related-document links silently fall back to the hash embedder (CT-B26).
  - (5) Follow-up question: "Why don't I see in Settings which connector (like Ollama) is available and which models it has? Shouldn't the connector be configurable (IP address etc.)?" Both points are right. Status and models appear only after clicking "Check connection"; the address can only be set through `OLLAMA_BASE_URL` before start; its default is repeated in 8 places and "local or not" is decided in two places. Folded into CT-B22 (one "AI connections" card for Ollama and the cloud keys) instead of a separate setting, because both need the same config file, the same privacy check and the same protection against an editable address being misused on a shared server.
  - (6) "This document always fails when I try it with a3b, why?" Not the model: uploads never call one. The owner's app (port 8765) had been started at 12:35 on 2026-12-05, before the upload fixes of 15:32. The page itself is served fresh from disk, so a new page talked to an old server: no `/api/health` (shown as "not reachable"), no readable error answers, no duplicate detection (the same 636-page PDF was read in full four times, 23:39 to 23:47 UTC, audit log). Remedy: restart the app. Product gap: the page cannot tell an old server from a dead one (CT-B27). Side note, not verified: the loaded qwen4:35b-a3b runner uses a 262,144-token context, while Claimthinking asks for at most 32,768; something else (a terminal `ollama run` or an Ollama setting) loaded it that way, which costs a lot of memory and makes Ollama reload the model when the app asks for a different size.
  - Not fixed, seen on screenshots: the graph legend covers the label of the lowest node (chen2024); a one-line BibTeX entry (`@article{k, title={...}}` on one line) is not parsed, the parser expects the closing brace on its own line.
- **Status / Linked Files:** CT-051 and CT-052 in [`FEATURES.md`](FEATURES.md); CT-B16 and CT-B06 updated; CT-B23, CT-B24, CT-B25, CT-B26 `planned`; [`annotations.py`](../src/claimthinking/annotations.py), [`doc_formats.py`](../src/claimthinking/doc_formats.py), [`tests/test_annotations.py`](../tests/test_annotations.py).

---

## 2026-12-06 — The graph shows documents as pages, selection as a halo; 3D and VR only as measured experiments

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `graph`, `usability`, `didactics`, `3d`, `vr`, `summaries`, `history`
- **User Prompt / Core Idea:** The owner asked for a graph overhaul: no letters cut off in nodes; a selected node must look highlighted in both themes (the white ring vanished or turned black in dark mode and the node looked smaller); a legend that does not say "PDF Document with its file type", because a document should simply look like a document with a small tag; views centred on documents or on hypotheses; notes on and off; drag, multi-select and grouping; full screen with a small bar; maybe 3D, then VR; summaries as their own step; a document click shows its summary; editing the knowledge base in the graph; subtle animations for direction and strength; an AI agent to discuss and edit the graph by voice. Later the same day: a project history with every step (vertical audit line and a compact snake line, validated own hypotheses marked). The owner asked to challenge the plan from a researcher's and an educator's view and to look for related work.
- **Synthesis & Architectural Implications:**
  - Built now (CT-053): page-icon documents with a type tag, measured node sizes, halo selection in the accent colour with fading of unrelated nodes, grey for untested, generated legend below the map that can be hidden, notes as nodes, two arrangements, dragging remembered per project, full screen, second click opens the source, document panel with summary and the hypotheses it serves. The layout now spaces whole boxes (shape plus label); the first attempt only spaced shapes and labels covered other nodes, found on screenshots.
  - Researcher's view: a summary is a claim about a document, not the document. AI summaries must stay visibly "not checked" until each sentence is matched to a passage, otherwise they get quoted later as if they were the source ("summary laundering"). "Strength" of support must be shown as counts, never as a number we cannot justify. Layout and groups are view state, stored apart from knowledge, and every destructive edit in the graph asks first and can be undone.
  - Educator's view: building a concept map helps learning more than studying a finished one (Schroeder et al. 2017: g = 0.72 vs 0.43; Nesbit & Adesope 2006: 55 studies, 5,818 participants), which supports editing in the graph. Experienced users benefit less from heavy guidance (expertise reversal), so the legend can be hidden. Asking the AI first weakens the generation effect: the researcher writes their own idea first, then compares. No gamified counts of hypotheses: quantity is not quality.
  - 3D and VR: VR raised presence but lowered learning and raised cognitive load in a controlled study (Makransky, Terkildsen & Mayer 2019, n = 52). 3D helps path tracing in some studies (Ware & Mitchell 2008) but replications are mixed. Decision: 3D in the browser as a switchable experiment measured against 2D, VR through WebXR rather than a native app, neither as a default without evidence.
  - Animation: tapered edges show direction better than arrowheads and as well as animated edges (Holten & van Wijk); animation advantages in older studies often came from unequal comparisons (Tversky, Morrison & Betrancourt 2002). Decision: animate only transitions, respect reduced motion, no flowing particles.
  - Colour is never the only signal: untested also has a dashed ring, refuted a strike line, contradicting links are dashed.
  - Not fixed: "Documents in the middle" still pulls strongly linked hypotheses to one side; summaries were only checked in their empty state because the demo vault has none.
- **Status / Linked Files:** `verified` (CT-053) + planned CT-B28 to CT-B34 in [`docs/FEATURES.md`](FEATURES.md); [`app.js`](../src/claimthinking/viz/ui/app.js), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs).

---

## 2026-12-06 — The app says when it runs old code, and restarts only itself

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `dev-experience`, `reliability`, `restart`, `security`
- **User Prompt / Core Idea:** "We had new code several times while the page was not updated, and a reload did not help. Show on the page whether there is a new commit and, in dev mode only, let me restart from the page. Or give me a command that stops and restarts only this project's instance, not all processes."
- **Synthesis & Architectural Implications:**
  - Root cause: the page is served fresh from disk, the Python server keeps its start-time code. Old server plus new page gave misleading errors ("No answer from the app" for a server that answered with 404). The owner's app ran as `PYTHONPATH=src python3 -m claimthinking serve` with the system Python 3.9; the `claimthinking serve` command suggested earlier was wrong for this setup (no such command on the PATH).
  - Compare file contents, not commits: a commit that only changes docs or the UI needs no restart, and an uncommitted edit does. The commit ids are shown as context only.
  - The restart endpoint is a new way to affect the machine from a browser, so it is limited to loopback client, loopback Host (against DNS rebinding) and loopback Origin (against other web pages), and to source checkouts. Restarting in place keeps the process id, environment and folder.
  - The terminal script stops a process only when it listens on the named port and its command line is Claimthinking `serve`; it never matches by name alone, so other instances (test servers on other ports) survive.
  - Rejected: automatic restart when code changes (a running upload or AI job would be cut off without warning).
- **Status / Linked Files:** `verified` (CT-054, closes CT-B27); [`devmode.py`](../src/claimthinking/devmode.py), [`restart_app.py`](../scripts/restart_app.py), [`test_devmode.py`](../tests/test_devmode.py).

---

## 2026-12-06 — Automatic theme, the status is the button, About lives in the footer; a project history is planned

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `ui`, `navigation`, `theme`, `local-ai`, `history`
- **User Prompt / Core Idea:** (1) Light/dark should have an automatic mode that follows the browser. (2) "Local AI ready" and a separate "Load model" button should be one smart button that starts loading when the model is not loaded. (3) A "? Help" menu entry is untypical, and reaching "About this project" only through Help is too: put About in the footer, with a short text about Matthias and Alexander and then a section about the project. (4) Explore Graph's "Chronological Story" should also exist as a full history of every step (when which document and hypothesis was added), as a list and as a compact picture: a vertical line that records every action like an audit trail, or a snake line with the most important actions as nodes; own hypotheses that could be validated get a special mark.
- **Synthesis & Architectural Implications:**
  - (1)–(3) built as CT-055. The status pill as the control removes a decision ("which of the two buttons?") and keeps one place for feedback. The browser check answers the load request itself, so verifying never loads a model on the researcher's machine.
  - The About text names only facts in the repository (names, profile links, licence). A biography is the authors' to write; inventing one would be exactly the kind of unverified claim this project exists to prevent.
  - CLAUDE.md §4.5 said Help covers "about the project"; the owner's decision changes it, in all four synchronized rule files.
  - (4) planned as CT-B34. It can be built from data that already exists (the DMS audit log and the hypothesis version history), read-only. The snake layout keeps a long history compact; "validated" must mean the hypothesis went through a counter-evidence check and held up (status supported with `counter_evidence_checked`), not merely that it gathered support.
- **Status / Linked Files:** `verified` (CT-055), `planned` (CT-B34); [`index.html`](../src/claimthinking/viz/ui/index.html), [`app.js`](../src/claimthinking/viz/ui/app.js), [`CLAUDE.md`](../CLAUDE.md).

---

## 2026-12-06 — Owner review of the new graph: one meaning per colour, a neutral legend icon, highlighting that can be cleared, a real PDF in the demo

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `graph`, `colour`, `legend`, `selection`, `demo-vault`, `pdf`, `review`
- **User Prompt / Core Idea:** "I am not sure you have covered all my requirements for the graph. (1) You use orange for notes and for contested; that can be confusing. (2) The document symbol shows PDF, but PDF is only one form: the legend should show the document symbol without PDF, and the graph shows each document with its file type. (3) It is unclear why certain things or subgraphs are highlighted, and there is no way to show the graph fully normal, without highlighting. (4) There is still no PDF example; I want a dedicated PDF in the graph to test the PDF integration." Record all open points as a prompt for the next session.
- **Synthesis & Architectural Implications:**
  - All four are valid, and the automated checks passed anyway: the checks tested what was built, not what was asked. Lesson: before marking a UI feature verified, review the screenshots against the owner's request item by item.
  - (3) has a concrete cause: the view selects the first hypothesis whenever nothing is selected, so the graph never shows its neutral state and the fading looks arbitrary. Highlighting must always be explained and reversible.
  - (1) is wider than one pair: teal concepts sit next to green "supports", and claims share blue with "open" hypotheses. Each colour gets one meaning everywhere; shape or line style carries it as well.
  - (4) needs a generated, copyright-free PDF with a text layer, so quote verification against PDF text can be tested; tracking it needs a narrow exception to the rule that PDFs in vaults are never committed.
- **Status / Linked Files:** `planned` (CT-B35), follow-up prompt prepared; [`docs/FEATURES.md`](FEATURES.md), [`app.js`](../src/claimthinking/viz/ui/app.js).

---

## 2026-12-06 — The graph as an open module: share the model, not the drawing; guidelines are a living standard

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `open-source`, `interoperability`, `graph`, `strategy`, `design-system`
- **User Prompt / Core Idea:** (1) Plan how our graph view, for 2D, 3D and VR, and the way it shows and edits knowledge, could be offered as a framework and open-source module for existing document management systems, and whether we should. (2) The design guidelines may change when needed; the point is one consistent standard. "Buttons must not have graphics" is not a fixed truth; when a rule changes, apply the new pattern across the whole platform. (3) Full screen could not be found, and nodes cannot be added in the graph. (4) A browser button to restart the app instance.
- **Synthesis & Architectural Implications:**
  - (1) Plan in `docs/GRAPH_MODULE_PLAN.md` (CT-B36). The valuable part is the epistemic model, not rendering: an open format on existing standards, a headless core with undo and a selection that can always be cleared, replaceable renderers, adapters per host. Main risks: freezing an unstable 2D design, maintenance promises, privacy that cannot be enforced inside foreign hosts, and hosts claiming "verified" without checking (answered with verification records instead of flags).
  - (2) Written into CLAUDE.md §4.10 (all four copies) and `docs/UI_GUIDELINES.md`. The rule that made me strip a symbol from the Full screen button exists because emoji render differently on every system; a shared SVG icon set next to words would be a legitimate rule change, applied everywhere at once.
  - (3) Full screen existed only as a symbol button using the browser's full-screen API, which headless Chrome refused, which hides dialogs opened from a node, and which the check never clicked. Rebuilt as a labelled button; the map fills the window and zooms to fit. Adding nodes in the graph is still not built (CT-B29); it is now the first item after CT-B35 in the follow-up prompt.
  - (4) "Restart the app" is now always in the Tools menu in a source checkout, not only in the outdated-code banner.
- **Status / Linked Files:** `planned` (CT-B36, CT-B29), fixes committed in b3ad3b7; [`GRAPH_MODULE_PLAN.md`](GRAPH_MODULE_PLAN.md), [`UI_GUIDELINES.md`](UI_GUIDELINES.md).

---

## 2026-12-06 — A restart must never guess the research folder

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `restart`, `vault`, `failure-mode`, `dev-tooling`
- **User Prompt / Core Idea:** After a restart with `scripts/restart_app.py` the app suddenly showed an empty project. The old server had been started without `--vault` when the default was still the example project; the script copied only the explicit options and the app came back with today's default `~/Claimthinking`. Owner: repair the script so it always passes an explicit path and stops when it cannot determine it for sure.
- **Synthesis & Architectural Implications:**
  - A default is a property of the code version and environment at start time, not of the command line. Any tool that "starts the same thing again" must record the resolved value, not the arguments that produced it.
  - The server now writes the absolute vault path into its run file and into its own restart command; the script refuses to stop anything when the folder is unknown or missing. Failing loudly before stopping is cheaper than a silently empty app that makes a researcher think their work is gone.
  - Starting without `--vault` still opens `~/Claimthinking` (by design: uploads must not land in the Git tree); the script now prints which folder it uses.
- **Status / Linked Files:** `verified` (CT-054 fix); [`scripts/restart_app.py`](../scripts/restart_app.py), [`devmode.py`](../src/claimthinking/devmode.py), [`test_devmode.py`](../tests/test_devmode.py).

---

## 2026-12-06 — Graph colours, legend density and clearing a highlight: owner decisions

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `graph`, `colour`, `legend`, `selection`, `icons`, `decision`
- **User Prompt / Core Idea:** Owner chose violet sticky notes (status colours only for hypotheses and links), three-line labels with the full text on hover and in the panel, and one shared SVG icon set for buttons across the platform (always next to words). On seeing the new legend: "the legend is important, but it looks very overloaded; maybe hide it or show it differently." On the first build: the note boxes looked bold and blurry.
- **Synthesis & Architectural Implications:**
  - The legend now lists only what is on the map, in one row; line styles and marks fold out. A legend generated from the visible graph scales with the graph instead of with the feature list.
  - The blurry note was a CSS inheritance bug: the node group and the note shape shared the class `gn-note`, so the text inherited the shape's outline. Style shapes by element (`path.gn-note`), never by a class the group also carries.
  - "Blue" for a generic hypothesis in the legend collided with "open"; generic shapes are now drawn as outlines in neutral ink.
- **Status / Linked Files:** `in_progress` (CT-B35 items 1-3 done); [`app.js`](../src/claimthinking/viz/ui/app.js), [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs).

---

## 2026-12-06 — Information density as a measured strength; relations as entities; one knowledge graph behind the picture

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `graph`, `semantic-zoom`, `density`, `relations`, `knowledge-graph`, `vectors`, `ai-role`, `reader`
- **User Prompt / Core Idea:** (1) "The graph looks very dense. Shouldn't we allow zoom that shows or hides information by zoom level? Couldn't the right information density be an extremely good quality mark and unique strength of our graph? A live AI could help, optionally." (2) "When I click a node, its links should become wider so I can click the link itself and describe the relation between connected documents as an entity of its own." (3) "How can this graph for human users be kept in the background as one or more knowledge graphs machines work with well: vector database, knowledge graph, NoSQL and so on." (4) In the reader of a 636-page PDF: "what is this supposed to show?" (a wall of 636 page buttons).
- **Synthesis & Architectural Implications:**
  - (1) Density can be our strength only if it is measured and checked like the word budget, and only if reducing it never hides counter-evidence: hiding inconvenient links would build confirmation bias into the tool. Rule proposed: contradictions are never hidden, hidden things are always counted, code (not AI) decides what is shown. AI may translate questions into deterministic lenses, caption groups (marked unchecked) or propose unreviewed links.
  - (2) Relations get stable IDs, a card with their basis (quote and page), and their own Markdown file when described; document-to-document types come from CiTO so they mean the same outside our app.
  - (3) One typed graph built from the vault, several projections (map, JSON-LD, SQLite, optional RDF store, optional vectors). Rejected for now: a graph database server and a NoSQL store (installation burden, offline promise, a new place for TLP:RED to leak). Vectors carry the privacy level of their text, because text can be partly recovered from embeddings.
  - (4) A per-page button list does not scale; long documents now get Previous / Next, first, nearby and last pages and a "Go to page" field.
- **Status / Linked Files:** `planned` (CT-B37, CT-B38, CT-B39), reader pager built; [`GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md`](GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md), [`app.js`](../src/claimthinking/viz/ui/app.js).

---

## 2026-12-06 — Prioritize by impact; drag hypotheses into documents; Denario and our place in the field

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `strategy`, `positioning`, `denario`, `integrations`, `relations`, `reader`, `working-rules`
- **User Prompt / Core Idea:** "Continue by priority, and when you ask questions always make proposals." "In a document such as a PDF we cannot simply place hypotheses yet, for example by drag and drop onto the paragraph, the page or the whole document." "I want to avoid standing phrases, but if something makes our USP we can take it up." Relation types: "direction, directed or undirected, then the strength of the relation (strong or weak evidence)"; relations without basis: "yes, those are conjectures". "Prioritize by impact, keep that as a rule. What do researchers need most that does not exist yet? My hypothesis: besides offline work with AI, working with and visualizing knowledge to derive new hypotheses. Check how arXiv 2510.26887 differentiates from us, and with which scientific applications we fit perfectly." Later: "add Denario to our comparison matrix".
- **Synthesis & Architectural Implications:**
  - Working rules written into CLAUDE.md §6 (all four copies): impact first, every question with proposals, no slogans.
  - Denario (Flatiron and others) automates idea → analysis → paper with cloud agents and no knowledge graph; its own paper says a human expert should check its claims. That is our step. We differ on checked quotes, falsification, privacy and the researcher's own evidence as the basis; we fit as the layer before it (checked hypotheses as its input) and after it (checking its drafts). Added as a column to the Home comparison table.
  - The owner's hypothesis gets a concrete, deterministic mechanism: open triangles (Swanson's ABC model), contradictions and fragile support as candidate sources, before any AI (CT-B40).
  - Strength of a relation is set by a person with a reason, never computed; line width carries strength, style carries type, colour carries for or against.
  - Mistake to avoid: after the graph commit the Python tests were not re-run and a DOM-id test failed; it was fixed. Run the full suite after every UI change, not only verify-ui.
- **Status / Linked Files:** `planned` (CT-B40, CT-B41, CT-B42); [`POSITIONING_AND_INTEGRATIONS.md`](POSITIONING_AND_INTEGRATIONS.md), [`GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md`](GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md), [`CLAUDE.md`](../CLAUDE.md).

---

## 2026-12-06 — A comparison grouped by what we stress; "knowledge graph" means different things to different researchers

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `comparison`, `home`, `naming`, `positioning`
- **User Prompt / Core Idea:** "Should our platform stay fixed in the comparison so you can scroll to see the others and keep an overview on one page?" "Shouldn't a product comparison also include basics (open source, which platforms) and group the compared topics into themes, sorted by priority, starting with what we want to stress, such as how you work with our knowledge graph? Scientists understand 'knowledge graph' differently; maybe call it knowledge map. Do most people understand the technical substrate?"
- **Synthesis & Architectural Implications:**
  - The capability and Claimthinking columns stay fixed; the other tools scroll sideways (checked in verify-ui). Rows are grouped by `<!-- usp-group -->` lines in FEATURES.md, in priority order: work with the evidence map, trust every statement, private AI on your computer, library and projects, basics (open source, platforms; plus "works without internet"). Basic rows state facts and need no feature ID.
  - Naming: "knowledge graph" is ambiguous. In computer science and industry it means the technical data model (entities and typed relations in a database, e.g. Wikidata, Google's Knowledge Graph); in education "concept map" (Novak) is the drawn diagram; in evidence synthesis an "evidence map" is an overview of what research exists on a question. Our human-facing view is a map of documents, quotes, hypotheses and how they support or contradict each other. Working name in the comparison: "evidence map"; "knowledge graph" stays reserved for the machine layer (CT-B39). Final name to be decided by the owner.
- **Status / Linked Files:** built (comparison), naming `open`; [`FEATURES.md`](FEATURES.md) §7, [`project_status.py`](../src/claimthinking/project_status.py), [`app.js`](../src/claimthinking/viz/ui/app.js).

---

## 2026-12-06 — Placing a hypothesis by dragging it: one save path, a checked place, and Undo as a new version

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `reader`, `hypotheses`, `drag-and-drop`, `accessibility`, `provenance`, `undo`
- **User Prompt / Core Idea:** (from the owner, recorded as CT-B42) "In a document such as a PDF we cannot simply place hypotheses yet, by drag and drop onto the paragraph, the page or the whole document."
- **Synthesis & Architectural Implications:**
  - Built as CT-056. Pointer events instead of HTML5 drag and drop: they work with touch and pen, can be simulated in the browser check, and keep one code path for every input device. Every drag has a keyboard equivalent (pick up, Tab, Enter, Esc), because a drag-only feature excludes researchers who cannot use a mouse.
  - Undo is a second new version that removes exactly the dropped reference, never a rewrite of history. This keeps the hypothesis history honest (it shows that something was placed and taken back) and matches CT-B13 (restoring is a new version).
  - The server, not the browser, checks the place against the archived document and refuses places that do not exist; a second drop on the same place answers "already" without writing a version. A drop is a frequent, low-effort action, so duplicates must cost nothing.
  - The menu path and the drag path now share one save function: before, the menu had no busy state and no Undo, which is how two paths to the same action drift apart.
  - Failure mode found while testing: the browser check first assumed H-001 had no reference on vega2023 p.3 ¶1, but the demo vault already has it; the app answered correctly with "already points". Checks must name their assumptions about demo data, and claim badges and reference badges now have distinct classes.
- **Status / Linked Files:** `verified` (CT-056); [`app.js`](../src/claimthinking/viz/ui/app.js), [`hypotheses_mgr.py`](../src/claimthinking/hypotheses_mgr.py), [`server.py`](../src/claimthinking/server.py), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs).

---

## 2026-12-06 — The evidence map as a film: lenses, scenarios, a time slider and check workflows; an honest comparison

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `graph`, `filters`, `scenarios`, `history`, `workflows`, `agents`, `animation`, `comparison`, `positioning`
- **User Prompt / Core Idea:** (1) "Think about how we should fundamentally work with evidence graphs in a new, more modern way, also thanks to AI: filters, a scenario view, a history view (a time slider to see how the graph developed, perhaps into different branches) and where and how which connection became stronger or weaker over time; animations when hypotheses are being checked by agents and/or people; I send a hypothesis and a workflow starts; perhaps borrow from n8n, for science and simple workflows." (2) "Our comparison table should not only show how great we are, but simply where our focus lies compared with others. Two tables, or a filterable one: strengths of us and of others, and the complete comparison as before?" (3) "Every finished feature in the comparison may be too much; judge semantically which features set us apart; small, extremely useful features others neglect can be exceptions."
- **Synthesis & Architectural Implications:**
  - (1) Plan in `docs/EVIDENCE_MAP_WORKFLOWS_AND_TIME_PLAN.md` (CT-B43 to CT-B47). The map today is a photograph; the four new questions (lens, what if, how did we get here, who checks what) all need one missing foundation: a complete, ordered event log. Today hypothesis saves, claims and reference drops are not in one log, so a time slider would show holes as if they were history. Build the log first and mark reconstructed history.
  - Scenarios are the branches. Merging contradicting knowledge is a research decision, not a text merge; persistent branches only if researchers ask after using scenarios.
  - "Stronger or weaker" mixes two things that must stay apart: strength a person sets with a reason (CT-B38) and weight of evidence code counts. The second is never called strength.
  - Workflows are the strongest new idea: they turn the falsification rule into a button and leave a record. Borrow from n8n only the chain of steps, templates, inspectable runs, human waits and retry of one step; rules in code (an AI step cannot change a status; privacy per step).
  - Animation only for active work, always with a text twin.
  - (2) Recommendation: one table with a view switch (*All · Where we focus · Where others are stronger*), adding rows where others lead. Two tables would duplicate the source and drift apart. Recorded as CT-B48, owner to choose.
  - (3) The test that every verified feature appears in the comparison or in `usp-exempt` stays: it forces a conscious decision, not a row. CT-056 became half a sentence in an existing row, not a new row.
- **Status / Linked Files:** `planned` (CT-B43 to CT-B48); [`EVIDENCE_MAP_WORKFLOWS_AND_TIME_PLAN.md`](EVIDENCE_MAP_WORKFLOWS_AND_TIME_PLAN.md), [`FEATURES.md`](FEATURES.md).

---

## 2026-12-06 — Owner decisions: one switchable comparison, the order of the map plan, "Evidence Map", no embedded RDF store

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `decision`, `comparison`, `naming`, `roadmap`, `knowledge-graph`
- **User Prompt / Core Idea:** Answers to the four proposals: (1) the comparison gets a view switch (*All · Where we focus · Where others are stronger*), not two tables; (2) order of the map plan: event log → lenses with zoom levels → send a hypothesis (counter-evidence check) → time slider → scenarios; (3) the human-facing map is called **Evidence Map**; "knowledge graph" stays reserved for the machine layer (CT-B39); (4) no embedded RDF store, RDF as export only.
- **Synthesis & Architectural Implications:**
  - (3) The UI still says "Explore Graph" and "graph" in many places; the rename to "Evidence Map" is applied in one change across navigation, glossary, Help, Home and the checks, so the platform never uses both words for the same thing.
  - (2) fixes the order of CT-B44 (part 1) → CT-B43 with CT-B37 → CT-B46/CT-B47 → CT-B44 (part 2) → CT-B45.
  - (4) keeps the offline, no-server promise; SQLite node/edge tables and a JSON-LD/RDF export serve machines.
  - "Who we are" (owner, later the same day): Matthias Frenzl is an entrepreneur with a background in physics and research and had the need; Alexander Sommer has a background in application management and builds it. LinkedIn refused automated reading (HTTP 999); the owner then pasted both profiles and asked for a very compact summary that only explains why the platform exists. Used: Matthias, over twenty years of building products and companies, physics studies at TU Wien, the need from his research; Alexander, business informatics at TU Wien, leads application teams, builds software since 2008 including privacy-preserving apps. Employers, certificates and project details stay out. New rule (CLAUDE.md §6.4, all four copies): read web pages through the owner's signed-in Chrome, read-only, because plain fetches get blocked; signed in as the owner means no sign-ins, posts or bulk scraping.
  - Graph module (`GRAPH_MODULE_PLAN.md` §4), owner chose all recommendations: release only after the 2D map is accepted and a partner is interested; Zotero first; MIT; name `evidence-map`; the two authors maintain it as a preview until 1.0.
- **Status / Linked Files:** decided; [`FEATURES.md`](FEATURES.md) (CT-B48), [`EVIDENCE_MAP_WORKFLOWS_AND_TIME_PLAN.md`](EVIDENCE_MAP_WORKFLOWS_AND_TIME_PLAN.md), [`GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md`](GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md).

---

## 2026-12-06 — Visual identity & recognition factor: Hypothesis iconography, process-chain marks, and AI vs. human button language

- **Date:** 2026-12-06
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `visual-identity`, `brand`, `hypothesis-icon`, `process-icons`, `ai-buttons`, `ui-guidelines`
- **User Prompt / Core Idea:** Asked how a hypothesis can be visualized as a picture/graphic, which visual elements can give the platform a high recognition factor (moving beyond a "typical nerd project" look), whether each step in the 5-step process bar (`1 Collect & Read` … `5 Challenge & Team`) should carry its own emblem/icon, whether **"Generate hypotheses" (AI)** vs. **"Add my hypothesis" (human)** should have distinct button designs, and how main sections of the website can be graphically underpinned.
- **Synthesis & Architectural Implications:**
  - **Root cause of the "nerd project" feel:** Only the Black Hole logo (`logo.svg`), the Upload vortex (`.dz-core`), and the floating `✦ Ask AI` pill currently carry bespoke visual craft. Everything else uses bare text buttons (`no-emoji-in-controls`) and flat gray boxes, and a Hypothesis on the Evidence Map is just a generic circle while Documents, Claims, and Notes already have distinct silhouettes (folded page, speech bubble, sticky note).
  - **Cohesive Brand DNA already in place:** Event Horizon / Gravitational Lens (`logo.svg` + `.dz-core`), 4-point Amber/Aurora Discovery Star (`✦` on `.ask-ai-fab` and `logo.svg`), and paper-document geometry (`docIconSvg`, `quoteIconSvg`, `noteIconSvg`).
  - **Proposed Hypothesis Metaphor (3 options presented, "Testing Prism / Keystone Lens" recommended):** A beveled hexagonal/keystone lens placed *over* document lines, anchored by supporting evidence beams and a bottom Popper falsification counterweight/notch. Works at `16 px` (button/row icon), `36–48 px` (Evidence Map node & Smart Card), and `140 px` (Home Hero & empty states).
  - **Process-Chain Icons & Shared SVG Set:** Builds directly on `CT-B35` / `UI_GUIDELINES.md` §3 (`words only` was meant against inconsistent OS emojis, not a unified SVG set). Keep `::before` free inside buttons so `runBusy()` spinners work unchanged.
  - **Epistemic Button Split:** Solid Cobalt (`var(--accent)`) + Testing Prism/Nib for **"Add my hypothesis"** (human epistemic commitment) vs. calm Blue-Violet Aurora border + `✦` Discovery Star (matching `.ask-ai-fab`) for **"Generate with AI"** (tentative AI synthesis checked by code before acceptance), preserving `one-primary` in `design_audit.mjs`.
  - **Living Guidelines Rule (§4.10):** Any rollout of SVG icons in buttons, `.btn-ai`, or typography accents must update [`UI_GUIDELINES.md`](UI_GUIDELINES.md) and [`design_audit.mjs`](../.claude/skills/verify-ui/scripts/design_audit.mjs) in the same change and apply across both Studio and Vercel demo.
- **Status / Linked Files:** `proposal` (awaiting owner choice on visual direction); [`UI_GUIDELINES.md`](UI_GUIDELINES.md), [`logo.svg`](../src/claimthinking/viz/ui/logo.svg), [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`index.html`](../src/claimthinking/viz/ui/index.html).

---

## 2026-12-06 — Links you can click: a card for every line, and the map gets its name

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `evidence-map`, `relations`, `accessibility`, `naming`, `provenance`
- **User Prompt / Core Idea:** CT-B38, first part: links of a selected node become wider and clickable, so a relation can be looked at as a thing of its own; together with the owner's decision to call the human-facing map **Evidence Map**.
- **Synthesis & Architectural Implications:**
  - Built as CT-057, read-only and only from data that exists. The card never invents what is not stored: no author or history for a link until relations have their own files (CT-B38 rest), and "No quoted basis recorded yet" where no page shows the link. This keeps the next step honest: the missing fields are visible gaps, not blank placeholders.
  - Hit lines for the selected node's links sit right after that node in the page order. Tab then moves from the node to its links without making every link of the whole map a Tab stop, which would make keyboard use of a big map unbearable. Trade-off: those invisible lines lie above other nodes and can take a click that lands within 7 px of a line crossing a node; accepted because they exist only for the selected node's links.
  - A link is as private as the most private thing it joins or rests on. This is the rule the relation files (CT-B38 rest) must keep: a TLP:CLEAR quote linking to a TLP:RED hypothesis is a TLP:RED fact.
  - Failure mode found while testing: the selected link moves into a layer above the nodes, so a check that looked for "the first matching link" clicked a different one the second time. Checks now target the selected link by its key; links carry stable keys (`type|from|to`).
  - The rename covered menu, full screen, Help, Home, glossary, comparison row and the rule files in one change. The consequence graph keeps its name: it is a different picture with a different question ("what breaks if this changes"), and calling both "map" would blur that.
- **Status / Linked Files:** `verified` (CT-057); CT-B38 `in_progress`; [`app.js`](../src/claimthinking/viz/ui/app.js), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs), [`design_audit.mjs`](../.claude/skills/verify-ui/scripts/design_audit.mjs), [`UI_GUIDELINES.md`](UI_GUIDELINES.md).

---

## 2026-12-06 — Ask AI and the Local AI pill show one state; opening Ask AI wakes the local model, never a cloud one

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `ask-ai`, `local-ai`, `ollama`, `ui-consistency`, `tlp`, `verify-ui`
- **User Prompt / Core Idea:** Shouldn't the Ask AI button and the "awake" Local AI pill be synchronised: when the pill shows "asleep", Ask AI should look asleep too; clicking it could bring the wake-up animation and/or the question which AI should be active, and from there one should always reach the settings. Follow-up: shouldn't Ask AI be smart enough to trigger the wake-up by itself when it is configured (for example Ollama is set up, or a key exists)?
- **Synthesis & Architectural Implications:**
  - One status function drives three places (top pill, assistant status row, Ask AI button), so they cannot disagree. The button carries `data-ai` = ready / asleep / off / waking and a short word tag, because a word is clearer to a first-time researcher than a colour change alone (§4.5).
  - First version deliberately did *not* wake on click: verify-ui and the design audit click Ask AI in every run, and a wake-up loads a 24 GB model. After the owner's follow-up, auto wake-up is on by default but is a visible setting (Settings → 1), and both scripts switch it off; a hard guard in verify-ui now fails any real model-load request. Loading many GB of memory is a real cost on a laptop, so it must stay switchable.
  - "A key exists" was not turned into an automatic switch: Ask AI has no cloud path today, and switching silently from a sleeping local model to a cloud model would send project text, possibly TLP:RED, off the computer. A cloud fallback belongs to CT-B22 with an explicit TLP gate and the researcher's choice, never an automatic one.
  - Ollama unloads idle models after a few minutes, so a "ready" seen once goes stale; the status is now refreshed every 60 s while the page is visible and on focus.
  - Risks found honestly: qwen4:35b-a3b was loaded at about 14:12 while two sessions ran UI checks in parallel against a shared working tree; the cause is not proven (my audit run without the off switch is the likely one). My first throwaway server also failed to bind because another session held its port, so the first checks ran against that session's server; ports are now separate. With the assistant open, Ask AI still covers the drawer's bottom-right corner (pre-existing).
- **Status / Linked Files:** `verified` (wake-up tested with a canned reply only) — CT-058; [`app.js`](../src/claimthinking/viz/ui/app.js), [`index.html`](../src/claimthinking/viz/ui/index.html), [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs), [`design_audit.mjs`](../.claude/skills/verify-ui/scripts/design_audit.mjs).

---

## 2026-12-06 — A demo PDF that is honest about being made up, and a static demo that says what it cannot show

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `demo-vault`, `pdf`, `reproducibility`, `copyright`, `static-demo`
- **User Prompt / Core Idea:** CT-B35 item 4: the demo had no PDF, so the PDF reader, the page pager and placing hypotheses in the split view could not be tried. One generated, copyright-free PDF with a text layer and at least 13 pages.
- **Synthesis & Architectural Implications:**
  - The PDF is written byte by byte with the standard library (built-in Helvetica, uncompressed streams, an ID derived from the content, no dates). Uncompressed on purpose: zlib output may differ between library versions, and "the same bytes every run" is what lets a test compare the committed file with the script.
  - The archived text and the PDF come from the same list of paragraphs, and a test checks every paragraph against the PDF's own text layer page by page. So the demo shows the real path (PDF → text → quote check), not a PDF that merely looks right.
  - Failure mode avoided: the first version of C-009 also contradicted H-002 and silently changed the demo's ranking, which two tests and the demo story rely on. New demo evidence must not rewrite the existing story as a side effect; it supports H-001 only.
  - The `.gitignore` exception names exactly one file, and a test allows exactly that one PDF in Git, so the private upload lying next to it can never ride along.
  - The static demo stays one HTML file and shows the page text only. Its reader used to say "no PDF is attached" for such a document, which would have been false; it now says the PDF opens in the app on your own computer.
- **Status / Linked Files:** CT-B35 item 4 done (CT-B35 stays `in_progress`); [`make_demo_pdf.py`](../scripts/make_demo_pdf.py), [`test_demo_vault_hygiene.py`](../tests/test_demo_vault_hygiene.py), [`test_deployment_safety.py`](../tests/test_deployment_safety.py), [`check_ui.mjs`](../.claude/skills/verify-ui/scripts/check_ui.mjs).

---

## 2026-12-06 — A vault key that always shows offline, protected or online, and never a false "safe"

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `privacy`, `tlp`, `vault`, `status`, `ui`, `icons`
- **User Prompt / Core Idea:** Add a vault status the researcher always sees: whether they work offline, in a protected area, or online. A small vault key would fit.
- **Synthesis & Architectural Implications:**
  - "Online" means four separate things here: where the vault folder lives (own, repository example, cloud-synced), who can reach the app (localhost or network), where AI and lookups send text (local, cloud key, external services), and the public demo. A single icon is only honest if it shows the least safe of the four and lists each one on click.
  - Biggest risk is false safety: a closed key while the vault sits in iCloud Drive or Dropbox would be worse than no key. "Sealed" therefore needs every check to pass; anything unknown shows "Not checked".
  - A cloud-synced vault folder is a TLP:RED leak the app cannot see today; detecting it (known sync paths) is the most valuable part of this feature.
  - The key is the first icon in a control, so the "words only" rule in `docs/UI_GUIDELINES.md` must change together with the audit (owner rule §4.10), with one shared SVG set and the icon next to a word.
  - Owner decision (2026-12-06): the vault key replaces the private-items chip; the count of private items moves into the key's popover, so the top bar keeps one privacy control. Rejected: two badges side by side (competing signals), and key plus count in the bar (more text in the calmest place of the screen).
- **Status / Linked Files:** `planned` — CT-B54 (extends CT-B53) in [`FEATURES.md`](FEATURES.md).

---

## 2026-12-06 — Visual identity plan logged (CT-B55) & cohesive subtle intake effect on upload buttons (CT-B56)

- **Date:** 2026-12-06
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `visual-identity`, `upload-buttons`, `micro-animation`, `brand-cohesion`, `features-backlog`
- **User Prompt / Core Idea:** Requested recording the visual identity plan in the feature tracker (`docs/FEATURES.md`) and extending it so all upload buttons—specifically `"Add your documents"` (`#homeStartBtn`, `#homeLaunchDmsBtn`) alongside `"Choose files…"` (`#chooseFilesBtn`)—share a cohesive visual design with the animated document-intake dropzone (`.dz-core`): scaled down to a very subtle, restrained effect suitable for a smaller button, preserving strong brand recognition without visual clutter.
- **Synthesis & Architectural Implications:**
  - Logged as **`CT-B55`** (Visual Identity & Recognition Overhaul) and **`CT-B56`** (Cohesive Document-Intake Design & Subtle Animation Across Upload Buttons) in [`FEATURES.md`](FEATURES.md).
  - **Design rule for small upload buttons:** The full spiraling paper vortex belongs inside the large `.dropzone`, whereas a `38–42 px` CTA pill (`#homeStartBtn` / `.scrolly-cta-lg`) needs restraint: a compact `18 px` intake-ring + folded-page SVG mark paired with a soft inward ripple / micro-page glide on hover/focus (echoing `.dz-inhale`), zero aggressive spinning at rest, `::before` kept clear for `runBusy()` (§4.9), and `prefers-reduced-motion: reduce` turning off motion cleanly.
- **Status / Linked Files:** `planned` — **CT-B55**, **CT-B56** in [`FEATURES.md`](FEATURES.md); [`styles.css`](../src/claimthinking/viz/ui/styles.css), [`index.html`](../src/claimthinking/viz/ui/index.html).

---

## 2026-12-06 — Parallel sessions know about each other, and the last one to finish proposes the merge

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `agents`, `parallel-sessions`, `git`, `worktrees`, `merge`, `governance`
- **User Prompt / Core Idea:** Sessions should work in parallel and bring their work back together at the end, and that must be ensured. Preferred logic: parallel agents working on several topics know about each other, and the agent that finishes last explicitly proposes merging all open branches.
- **Synthesis & Architectural Implications:**
  - Today's incidents show what "knowing about each other" has to cover: two sessions in one worktree shared one index (staged files of one blocked or leaked into the other's commit), both picked port 8798 so one session checked the other's server, and a private upload was copied into two scratchpads. A registry therefore records worktree, branch, ports, scratchpad and staged files, not only a topic.
  - The registry lives in the shared Git directory: every worktree sees it, nothing in it can be committed by accident, and no server or network is needed. One file per session avoids write races between sessions.
  - "The last one to finish" is only reliable if a crashed session cannot block it forever, and if two sessions finishing at once cannot both miss it. Last sign of life is therefore the latest of heartbeat, commit and file edit (stale after 90 minutes), and `finish` reads the registry again after its own write.
  - Proposing, not merging: the plan is computed in memory (trial merges, contained branches, uncommitted or staged work), and the owner decides, in line with §5.5 and §5.7. Rejected: an automatic merge by the last session (would merge unreviewed and possibly broken work into `main`), and a lock file or server (more moving parts, fails when a session crashes).
  - Enforcement is layered: a SessionStart hook shows every new Claude Code session who else is working; the rule (§5.8) and the skill oblige every agent, including Gemini, Cursor and Codex, to register and sign off; the merge plan reads Git itself, so even an unregistered session's branch is not forgotten.
- **Status / Linked Files:** `verified` — CT-059 in [`FEATURES.md`](FEATURES.md); [`sessions.py`](../scripts/sessions.py), [`parallel-sessions/SKILL.md`](../.claude/skills/parallel-sessions/SKILL.md), [`test_sessions.py`](../tests/test_sessions.py), [`CONTRIBUTING.md`](../CONTRIBUTING.md); CT-B49 updated.

---

## 2026-12-06 — One rule file for every agent: AGENTS.md, imported by the others instead of copied

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `agent-rules`, `agents-md`, `parallel-sessions`, `governance`
- **User Prompt / Core Idea:** Should we keep copying all rules into every agent's file, or give the others only a reference to one main rule file that they always take into account?
- **Synthesis & Architectural Implications:**
  - One main file: `AGENTS.md`, the shared convention that Codex and current Cursor read directly. Claude Code and Gemini get stubs that *import* it (`@AGENTS.md`, `@./AGENTS.md`). An import loads the text at session start, as reliably as a copy, while a plain-text pointer ("read AGENTS.md") only works if the agent obeys it before acting. Pointer alone was rejected for that reason; it stays only as the fallback line in each stub and as `.cursorrules` for older Cursor.
  - Copies were rejected because every rule change meant four edits, and on 2026-12-06 parallel sessions collided on exactly these files. Rules belong in one place; a test keeps the stubs small and importing.
  - A global per-tool memory (e.g. Gemini's `~/.gemini/GEMINI.md`) should hold at most a one-line pointer, never rule text: a copy outside the repository cannot be kept current.
  - Not measured: whether each tool resolves the import (no agent CLI on this Mac). Risk: Antigravity may not support the `@` import in GEMINI.md; the fallback line then has to carry it. Older branches still hold full copies and can bring rule edits back into a stub when merged; the test catches this.
- **Status / Linked Files:** `built_local` — CT-063; [`AGENTS.md`](../AGENTS.md), [`CLAUDE.md`](../CLAUDE.md), [`GEMINI.md`](../GEMINI.md), [`.cursorrules`](../.cursorrules), [`tests/test_sessions.py`](../tests/test_sessions.py).

---

## 2026-12-06 — Evidence Balance (Waage) chosen over Prism; shape-first accessibility; Upload Option A chosen

- **Date:** 2026-12-06
- **Active Model:** Gemini 4 Hydrogen
- **Topic / Tags:** `visual-identity`, `evidence-balance`, `accessibility`, `wcag`, `upload-buttons`, `decision`
- **User Prompt / Core Idea:** Rejected the Prism metaphor ("not understandable at all") and chose the **Balance / Fulcrum (Waage)** ("most understandable; legal association is fine"). Pointed out a physical contradiction in the first draft (the smaller green circle sat lower than the larger red circle) and proposed expanding the Balance for refuted hypotheses so the heavy contradicting weight rests down onto the triangle fulcrum. Asked whether symbols should be static or interactive/data-driven, and flagged the accessibility risk if icons rely on red/green dots. Confirmed **Option A (Micro-Intake Core)** for upload buttons (`CT-B56`) and asked which remaining design choices actually need owner input.
- **Synthesis & Architectural Implications:**
  - **Balance physics & accessibility solve two problems at once:** Because heavier weights tip downward (`Supported` → left `+` pan heavier & lower with `✓`; `Refuted` → heavy `✕` block resting down onto the triangle base; `Contested` → level tension with `=`; `Untested` → flat dashed beam with `?`), **tilt angle + block size + symbol (`✓ / = / ? / ✕`) communicate status without relying on colour** (WCAG 1.4.1).
  - **Clean static vs. interactive split:** `16 px` buttons and navigation use a single-colour (`currentColor`) static balance silhouette (never shrinking red/green dots into unreadable pixels). Larger Hypothesis Cards, ACH Ranking tiles, and Home Hero use the data-driven 4-state Balance. Map nodes in *3 Evidence Map* already have shape marks (`statusMarkSvg`: `✓`, `=`, `?`, slash, dashed ring) from CT-B35 and can either keep those crisp ID-sized circles or adopt a mini balance indicator.
  - **Upload buttons (`CT-B56`):** Locked in Option A (*Micro-Intake Core* with gentle inward ripple).
- **Status / Linked Files:** `planned` — **CT-B55**, **CT-B56** updated in [`FEATURES.md`](FEATURES.md).

---

## 2026-12-06 — Keep local AI in the Studio and publish the committed demo vault

- **Date:** 2026-12-06
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `ollama`, `vercel`, `local-first`, `public-demo`, `project-dashboard`
- **User Prompt / Core Idea:** The public AI settings show data from the builder's computer. The owner asks how a web visitor could use Ollama on their own computer without exposing credentials, and whether a small client would help. The owner also wants category progress and clickable dashboard totals, including the items from the original guide.
- **Synthesis & Architectural Implications:**
  - Use the existing local Studio for Ollama. A future desktop launcher could start the Studio, check Ollama, and open the local page. The public page can link to the local Studio after a click. A cross-origin call from a hosted page would need locally approved, scoped, revocable access. The hosted page must never receive private data or a local credential.
  - The demo previously selected paths from the Git index but read the file contents from the working tree. A private edit to a tracked file or a staged new file could enter a release. The build now reads the committed blobs at HEAD and rejects symbolic links and submodules.
  - The demo vault input and the model inventory are separate. A test with a mock Ollama model confirmed that the earlier build also embedded model inventory supplied by its server. The owner authorized completing CT-066 in a separate worktree. The exporter now skips host AI checks, the demo links to local setup, and the dashboard numbers open the lists behind them.
  - The Home narrative refresh clarifies which workflow runs in the local Studio and labels historical benchmark measurements as saved results.
- **Status / Linked Files:** CT-048 and CT-066 `verified` locally. Local launch and a possible desktop launcher are described in [Deployment](DEPLOYMENT.md). Related implementation and tests are in [the Vercel build script](../scripts/build_vercel_demo.py) and [deployment safety tests](../tests/test_deployment_safety.py).

---

## 2026-12-06 — Embedded storage today and durable storage for a hosted Studio

- **Date:** 2026-12-06
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `storage`, `sqlite`, `docker`, `cloud`, `postgresql`, `neon`
- **User Prompt / Core Idea:** The owner asked which database Claimthinking currently uses, how that differs from a local Docker database, and whether a hosted version should use a service such as Neon.
- **Synthesis & Architectural Implications:**
  - The Studio embeds SQLite for search and related-document vectors. The vault is the source of truth. Local chat, audit, and task files require backups alongside the vault. Docker mounts the vault and can start optional Qdrant, but the normal Studio paths still use SQLite.
  - A private single-user server can reuse the mounted vault. A hosted team service needs durable project access and application state, versioned research text, and private storage for original files. PostgreSQL is a proposed fit for application state, and Neon is a candidate. The public Vercel demo is static.
- **Status / Linked Files:** CT-B19 remains `planned`. [Deployment](DEPLOYMENT.md) describes the current storage and the proposed hosted setup.

---

## 2026-12-06 — Ask AI opens a local setup guide and remembers the guest's choice

- **Date:** 2026-12-06
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `ask-ai`, `ollama`, `guest`, `cookies`, `credentials`
- **User Prompt / Core Idea:** Online Ask AI should open Settings with installation instructions, a way to connect to a local model, and a connection test for people using a key. The setup choice should persist for unsigned-in visitors.
- **Synthesis & Architectural Implications:**
  - The public guide remembers only the connection option for 90 days. An explicit link opens the installed Studio on this computer and requests a model-list check. The public page has no credential field and does not probe the local service.
  - The local Studio supports a key for a configured Ollama-compatible loopback service. It verifies the model list before keeping the key in process memory, scopes key use to the configured address, and rejects redirects and cross-origin updates. The researcher can remove the key and its lifetime ends when the Studio stops.
  - Cloud provider keys remain under CT-B22. Neither the public cookie nor the handoff link carries a key or project data.
- **Status / Linked Files:** CT-067 `verified` locally. See [Deployment](DEPLOYMENT.md) and [local setup tests](../tests/test_local_ai_setup.py).

---

## 2026-12-07 — Refresh model readiness after checking Ollama

- **Date:** 2026-12-07
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `ollama`, `settings`, `ask-ai`, `onboarding`
- **User Prompt / Core Idea:** Check connection reported that Ollama was reachable while Ask AI and Local AI kept showing their previous state. The owner also asked what visitors should do if they have only Ollama running.
- **Synthesis & Architectural Implications:**
  - The Settings check refreshed the installed models without rechecking the loaded state of the selected model. It now refreshes both and uses the same status renderer as Ask AI and Local AI. An empty chat-model list produces a no-model state with no load action. The check itself never loads a model.
  - The demo explains the two local processes before the handoff. Visitors with Ollama alone install and start Claimthinking Studio first. A desktop launcher is a possible packaging step for simplifying startup.
- **Status / Linked Files:** CT-058 and CT-067 follow-up. See [Studio code](../src/claimthinking/viz/ui/app.js) and [deployment guide](DEPLOYMENT.md).

---

## 2026-12-07 — Keep online Ask AI in the browser with a small local client

- **Date:** 2026-12-07
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `onboarding`, `local-client`, `ollama`, `vercel`
- **User Prompt / Core Idea:** The owner asked what the Studio is, why the website asks users to start the full app locally, and whether a small client would be a better fit for people who already run Ollama.
- **Synthesis & Architectural Implications:**
  - The Studio is the full local workspace. The website hands off to its local address today. Packaging a launcher would ease startup for offline researchers while preserving that handoff.
  - A lightweight client makes more sense for visitors who want to stay on the website. Pilot a locally approved connection that can check Ollama, list models, and answer a public demo question in the same tab. Keep credentials and project-folder access outside the website.
  - Hosted page code can read what is returned to it. Restrict the pilot to public content and use the Studio for private projects and their replies.
- **Status / Linked Files:** Proposed as CT-B69 in [Features](FEATURES.md). The design is in [Deployment](DEPLOYMENT.md).

---

## 2026-12-07 — Pair the browser with the standalone client

- **Date:** 2026-12-07
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `local-client`, `pairing`, `public-demo`, `ollama`
- **User Prompt / Core Idea:** Proceed with the status-fix release and start testing a small client that lets visitors use their local Ollama from the website tab.
- **Synthesis & Architectural Implications:**
  - The website opens a local approval window. The two windows exchange messages only after checking the peer window and origin. Once approved, the client can list models and ask Ollama one fixed public question. The website displays the reply in the original tab.
  - The opt-in demo build keeps the pilot separate from production. The client script has no dependency on the Studio or its vault. The approval window and the website both offer disconnect.
  - The Mac Chrome test reached the local client from an HTTPS preview, returned a test-service reply in the original tab, and revoked access. A separate run paired with the real local Ollama and listed its models. No small local chat model was available for an additional real-generation check.
- **Status / Linked Files:** CT-068 `built_local`, CT-B69 `in_progress`. See [the client](../scripts/local_ai_client.py), [its tests](../tests/test_local_ai_client.py), and [preview instructions](DEPLOYMENT.md).

---

## 2026-12-07 — Fit the workflow and tool comparison on phones

- **Date:** 2026-12-07
- **Active Model:** Codex (GPT-6)
- **Topic / Tags:** `mobile`, `navigation`, `comparison`
- **User Prompt / Core Idea:** Fix the mobile layout shown in the public demo. Workflow steps and comparison text were cut off on a phone.
- **Synthesis & Architectural Implications:** Let workflow steps wrap. Show Claimthinking and an optional second tool in a comparison that fits the screen. Retain the full set of columns on desktop. Put the floating actions in opposite corners on phones.
- **Status / Linked Files:** CT-026, [UI guidelines](UI_GUIDELINES.md), [browser audit](../.claude/skills/verify-ui/scripts/design_audit.mjs). Public release requires explicit deployment.

---

## 2026-12-07 — Verify the standalone client with a real local chat model

- **Date:** 2026-12-07
- **Active Model:** GPT-6 (Codex)
- **Topic / Tags:** `local-client`, `ollama`, `browser-test`
- **User Prompt / Core Idea:** Verify the Ollama pilot with a real model before integrating the client and the mobile layout fix.
- **Synthesis & Architectural Implications:**
  - Ollama lists installed models for multiple tasks. Use model details to confirm chat capability before showing a model in the picker. The prompt stays limited to the public example.
  - Chrome completed local approval, generation in the original HTTPS preview tab, and revocation. Test model: `qwen3.8:27b-mlx`, digest `5642e97495e1a088883805981563dcdc4a040c2f53388b7a41d1f24d3622cf7e`, Ollama 0.40.21, Apple M4 Pro with 48 GB RAM.
- **Status / Linked Files:** CT-068 `verified`, CT-B69 `in_progress`. [Client](../scripts/local_ai_client.py), [tests](../tests/test_local_ai_client.py).

---

## 2026-12-07 — A small proof toolkit of our own, Peacethinking's methods as data, and language checks that support proof

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-toolkit`, `peacethinking`, `cora-core`, `knowledge-linter`, `language-checks`, `self-refutation`, `logotherapy`, `spin`, `business-decisions`, `tlp`
- **User Prompt / Core Idea:** Peacethinking has the CORA core graph, a corpus engine with psychological, game-theory and mathematical models, and a paper search, all to support decisions and conflict resolution. Does Claimthinking need its own method toolkit, or should it use Peacethinking? Peacethinking lacks ways to support and show chains of proof (the knowledge linter), which belongs to science; but complex business decisions are already scientific in character, so the two overlap. The owner finds language-level proof aids especially interesting for both projects, for example "Nichts macht Sinn" ("nothing makes sense"): a logotherapy topic, but a smart tool should notice that the sentence, if true, also negates itself. Record the plan as a feature collection.
- **Synthesis & Architectural Implications:**
  - **Own small toolkit, Peacethinking as data and optional bridge.** Unpublished material (TLP:RED) can never reach Peacethinking, which runs in the cloud and sends text to cloud models. So the proof checks must run locally in Claimthinking. Copying Peacethinking's 119 mediation methods was rejected: they do not check proofs, and two copies would drift. Peacethinking's method list comes in as read-only, cited data (CT-B79). The existing bridge (CT-011) stays limited to TLP:CLEAR and TLP:GREEN, and its results are stored as AI synthesis.
  - **The stronger direction is Claimthinking to Peacethinking.** Peacethinking's evidence chains are generated by an LLM. Its corpus has 12 of 2,989 entries reviewed. Its method sources are author-year strings without a page. Claimthinking's verifier can supply the missing proof layer (CT-B80), which addresses Peacethinking's own architecture review of 2026-11.
  - **Language checks: shared rules, two voices.** Rules are written once as data, with test cases in German and English that every implementation must pass (CT-B70). Claimthinking states the finding; Peacethinking asks. Peacethinking's distortion detector already flags "nothing" as an overgeneralization but never asks whether the sentence applies to itself.
  - **"Nichts macht Sinn" is ambiguous, and the tool must ask, not refute.** The sentence refutes itself only when "Sinn" means linguistic meaning. In the everyday sense ("is sensible") it applies to itself only weakly. In the logotherapy sense (meaning in life) there is no contradiction: following Frankl, the complaint presupposes a search for meaning. So the check (CT-B73) writes out the self-applied reading, sorts it (self-refuting, performative contradiction, self-sealing, does not apply) and asks which meaning is meant. In Peacethinking the sentence can signal a crisis, so its safety check must run before any reflective question, and despair is never refuted with logic.
  - **Ordered by impact, the owner's example is not first.** The overclaim checks (claim stronger than its quote, CT-B71; strength words against the evidence count, CT-B72) catch the most common real error in research writing and use what only Claimthinking has. The self-application check is the most distinctive and cheap to build, but it is rarer in real material. It still goes into the first packages because it shares its word list with CT-B72.
  - **Risks recorded:** rules on wording see only the surface (German word order, irony, quotes inside quotes, the reach of a negation), so a rule is switched on by default only after its precision has been measured, and no precision number is stated before that. Business decisions are usually TLP:AMBER or RED, so a decision bridge to Peacethinking works only with Cora Open on the company's own server (CT-B81).
- **Status / Linked Files:** plan only, nothing built. [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md); CT-B70 to CT-B81 `planned` in [`FEATURES.md`](FEATURES.md). Open owner decisions are listed in the plan, §10.

---

## 2026-12-07 — Take the CORA core out as one shared open module, not a separate version; Ask AI with a local model in Peacethinking

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-toolkit`, `peacethinking`, `cora-core`, `open-source`, `local-ai`, `tlp`, `shared-module`
- **User Prompt / Core Idea:** Peacethinking will also run locally; both projects can. A local instance, above all for businesses, is planned. How much of Peacethinking becomes open source is not decided. Should the CORA core become its own module that serves both projects, or should Claimthinking get an adapted version? And when should Peacethinking take something from Claimthinking, and the reverse? Also: "SaaS first does not mean SaaS only". Record as a plan for Peacethinking that its Ask AI button ("Frag Cora") reaches a local model as easily as in Claimthinking, instead of requiring a dedicated API key.
- **Synthesis & Architectural Implications:**
  - **One shared open module, not a separate version.** Peacethinking's catalogue already drifted from its own engine (on 2026-07-09: about 46 methods called but unknown, about 41 never activated). A copy for Claimthinking would add drift between projects that no test catches. The module holds data and test cases only: `methods/` (Peacethinking), `rules/language/` (Claimthinking), `sources/` (checked method sources), `fixtures/`. Each project keeps its engine and has a thin reader (TypeScript, Python).
  - **The open-source question can be split.** Peacethinking's own three-layer model calls layer 1 (validated methods with sources) "free for all" and layer 2 (routing, weighting) the USP. Its open-source plan already releases "intellectual infrastructure" as MIT packages. The module is layer 1. It must be open because Claimthinking is MIT. Layer 2 is decided separately.
  - **"Who takes what, when" is pull, not copy.** Each folder has one owner. A project starts reading a folder when it builds a feature that needs it, takes new versions when it chooses, and changes shared pieces only in the module with test cases. Plan §6 lists the expected moments. The first is Claimthinking's package 1. The one-time import of Peacethinking's word list happens there.
  - **Local Peacethinking changes the privacy rule, not the split.** A local instance may get TLP:RED only if it computes everything locally. Today its embeddings still go to Google. So the bridge must decide by where the other service computes (CT-B82). Claimthinking still must not need Peacethinking to run.
  - **Local model for "Frag Cora":** reuse Claimthinking's loopback helper (CT-068), one helper for both websites (CT-B83). Critical points recorded in Peacethinking's step 9. The server cannot reach the person's computer, so the browser calls the model through `cora-client-llm` and the server keeps the safety check and output check. It is no privacy promise towards Peacethinking. Each capability must pass `llm-eval` with the local model first. The Python helper is too hard for Peacethinking's audience until an installer exists.
- **Status / Linked Files:** plan only. [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §1, §3, §6, §7, §10 revised; CT-B79, CT-B80 updated; CT-B82, CT-B83 `planned`. Peacethinking: `docs/architecture/compute-placement-remaining-steps.md` step 9, commit `e805b6df` on branch `docs/local-model-ask-ai` (not merged).

---

## 2026-12-07 — Researchers decide where their data is processed; a method map in Claimthinking, not a separate product

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `tlp`, `informed-choice`, `cloud`, `method-toolkit`, `method-map`, `process-tracing`, `metascience`, `licensing`, `naming`, `sessions`
- **User Prompt / Core Idea:** (1) "TLP:RED only to a fully local Peacethinking" is wrong as a hard rule: researchers should be able to work offline, but also in the cloud when they want or must; what matters is that they always know and decide where and how their data is processed (on-premises, cloud). (2) Unclear what "language rules" means. Should Claimthinking show, like the CORA core graph, which methods exist and fire for a research question? Do we need lint and may we offer it as open source; may we use existing code given open source plus a paid hosted service? Separate open-source "Sciencethinking" (domain about 2,000 USD; alternative explorerthinking.com) or everything in Claimthinking? Which tools exist for hypotheses that are not mathematical, which does the assistant use, which suit people; distinguish methods people apply from computational ones; does the topic explode? (3) Which conversation is `opus-ct-b48`; should sessions be tied to conversation titles?
- **Synthesis & Architectural Implications:**
  - **Rule changed (AGENTS.md §2.4, §2.8; tlp-guard; TEAM_AI_REQUIREMENTS):** the TLP label keeps its standard meaning (how sensitive, who may see it); the processing place is a separate choice by the researcher. TLP:RED stays local by default and goes elsewhere only by an explicit, recorded, revocable decision for that item or project and destination, never by default, as a fallback or on an agent's initiative. Code keeps blocking until the choice exists (CT-B84). Risk recorded: this weakens the public line "private stays on this computer"; it must become "nothing leaves without your decision", which is still a strong claim only if code enforces it and the UI always shows the processing place (CT-B54).
  - **"Language rules" renamed to "wording checks"** (rules that read how a sentence is worded and compare it with the evidence).
  - **Method map (CT-B85):** three kinds, "runs by itself", "guided" and "overview only"; methods light up from fixed rules on the project, with their reason. Lesson from Peacethinking's own review (its method selection collapsed into about seven fixed groups): every trigger has test cases, and a method that never fires shows drift. Limits so the topic does not explode: an entry without a trigger is left out; start with about 8 + 8 + 40.
  - **Enough tools exist for hypotheses that are not mathematical:** process tracing with its four tests (CT-B87), negative cases, triangulation, ACH, Bayes worksheets. The highest-impact computational gap is checking numbers in published papers (GRIM, recomputed p-values, retractions, CT-B86).
  - **Licences (CT-B88):** permissive libraries in the core; GPL and AGPL only as optional separate tools, because AGPL in a hosted service blocks closed features and GPL blurs the MIT package.
  - **No separate product now.** The toolkit only has value connected to hypotheses and evidence; a third product costs a solo founder too much; the method data lives in the shared module, so a separate site stays cheap later. "Explorer" fits deriving hypotheses better than "science", if a name is ever needed.
  - **Sessions (CT-B89):** `opus-ct-b48` was the conversation "Followup_prompt.md scratchpad" (2026-12-06); its branch has nothing beyond `main`. The automatic title says nothing about the work, so status should show the title the owner sees, found from the transcripts.
- **Status / Linked Files:** rule changed in [`AGENTS.md`](../AGENTS.md); [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §11 and §10 decisions 5 and 6; CT-B84 to CT-B89 `planned`.

---

## 2026-12-07 — A bar that follows the data, not the instance; a humorous explainer animation; the method map is decided

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `processing-place`, `tlp`, `vault-status`, `promise`, `explainer-animation`, `method-map`, `quotethinking`, `sessions`
- **User Prompt / Core Idea:** (1) Record in the plan that Claimthinking gets a humorous animation like Peacethinking's (a simulated conflict over cleaning) that shows how the product works; record the same for Quotethinking, centred on making playlists. (2) Sign off `opus-ct-b48`. (3) Find a solution for the promise problem after the TLP change: should a banner show green (all local) and orange (cloud processing), whatever instance is used, given that the online instance can use a local model and the offline instance a cloud model? (4) Build the methods in Claimthinking, with a graph like Peacethinking's, which is visually very impressive, isn't it?
- **Synthesis & Architectural Implications:**
  - **The bar follows the data, not the instance.** Four questions decide it: where files are stored, who runs the app, where the model runs, which outside services get text. It shows the least private of them. **Trap found:** a hosted project with a local model is orange, not green, because the hosted server stores the files and sees the text. On-premises and cloud differ in the named destination, not in a third colour; a separate red warning ("Exposed", from CT-B54) marks what nobody decided.
  - **The promise becomes "Nothing leaves this computer without your decision, and you always see where it goes".** It holds only if one function computes the path for both the bar and the outbound calls, a decision is asked before a TLP:RED item leaves, and an unknown result is never shown green. The old line stays true until CT-B84 exists, because code still blocks.
  - **Colour clash recorded:** TLP:GREEN and TLP:AMBER mean who may see an item, not where it is processed. Green and orange are reserved for the processing place, and TLP labels are shown as words without those colours.
  - **Animation:** proposed story "The missing sock" (fictional, at most 60 s). Unbuilt features are marked "planned", like Peacethinking's "vision" demos; showing features that do not exist would contradict the product's own promise.
  - **Method map decided** (CT-B85, P1). On "visually impressive": yes, but the effect carries only when methods light up from the researcher's own project with a reason. A static constellation of 50 nodes is decoration and breaks AGENTS.md §4.6.
  - `opus-ct-b48` signed off: conversation "Followup_prompt.md scratchpad", nothing on its branch beyond `main`.
- **Status / Linked Files:** [`PROCESSING_PLACE.md`](PROCESSING_PLACE.md) (design); [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §7 P7, §10 decision 6, §12; CT-B54 and CT-B84 extended, CT-B85 now P1, CT-B90 `planned`. Quotethinking: WEB-457 and plan `docs/plaene/2026-12-07-erklaer-animation-playlists.md` on branch `docs/erklaer-animation-playlists`.

---

## 2026-12-07 — A navigable map explains every node; "can fire" must be tested as "does fire"

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-map`, `navigability`, `triggers`, `drift`, `owner-decision`
- **User Prompt / Core Idea:** The owner follows all recommendations. "Navigable" can simply mean that a node can be clicked to see what it means, or, for a case, why it fired. And the remark about Peacethinking's "seven fixed groups of three" made no sense to the owner: every method we offer can fire, a graph with unreachable paths would be pointless, and reachability naturally depends on the case.
- **Synthesis & Architectural Implications:**
  - **Agreed, and the earlier wording was wrong:** a catalogue graph whose nodes explain themselves is navigable under AGENTS.md §4.6, not decoration. The map gets two modes on one graph: "catalogue" (what each method is) and "project" (why it fired, with the facts; or what would make it fire).
  - **Clarified:** "can fire" is the design; "does fire for the right case" must be checked. Peacethinking's review of 2026-11-12 measured that its proposal path picked the same three methods for an inheritance dispute, a team purchase and a noisy neighbour. Every main method had the same fixed score, so the list order decided. An earlier audit found about 41 of 88 methods never activated. The methods were reachable on paper, but the code did not reach them, and no test said which case must bring up which method. The fix is still open there (A9, A10).
  - **Consequence for Claimthinking:** triggers are rules on real project facts with test cases (must fire, must not fire), and the map counts firings across the demo projects to show drift.
  - **Owner decisions recorded:** all options A in plan §10, among them the shared open module, layer 1 under MIT, the first package (L3 and L2), the licence policy, and no separate product.
- **Status / Linked Files:** [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §10, §11.3.

---

## 2026-12-07 — The method map is a second tab of Check; methods fire by fixed rules and say why

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-map`, `triggers`, `drift`, `ui`, `owner-decision`, `CT-B85`
- **User Prompt / Core Idea:** Build the first slice of the method map (CT-B85): one graph, two modes (this project / all methods), 8 methods that run by themselves and 8 guided ones (4 of them planned), triggers as fixed rules on vault facts, tests in both directions, firings counted across the demo projects, and a visible "Planned" mark on everything not built.
- **Synthesis & Architectural Implications:**
  - **Placement (owner, option A):** the map sits inside step 4 Check as a second sub-tab "Findings | Method map". Help links to the catalogue mode ("All research methods"). Rejected: a separate top-level view (it would break the menu that follows the research process, AGENTS.md §4.5) and a 40-entry overview catalogue in the first slice (no trigger, so nothing to explain).
  - **Methods are data, triggers are code:** 16 JSON definitions in `method_catalog/methods/`; 13 trigger functions in `methods.py`. A trigger never uses a score or list order, and every firing carries the ids it concerns, why it fired and what it found. The catalogue loader refuses unknown triggers, unknown "feeds into" targets and cycles.
  - **Found by a test:** the unit check first fired only on what the linter had already compared, so a quote in a unit the linter does not know made it silent. It now fires on the quotes themselves (two accepted numbers for one quantity) and says when it cannot compare a unit.
  - **Honest counting:** the project summary counts only built methods ("8 of 12 built methods fire for this project"); planned methods that match are listed apart ("4 planned methods would also apply"), so a plan is never shown as a working check.
  - **Drift signal working:** in the demo project 12 of 16 methods fire; consequence graph, evidence status, falsification check and falsification condition never fire there, because the demo has no "depends on" link and every hypothesis has a falsification condition. The owner then chose to add one link: H-004 (bound companion) records that it conflicts with H-001 (planet transit), which is true of the science; a "depends on" link to H-002 was rejected because H-002 says the companion is a background star, the opposite of H-004. Now 9 of 12 built methods fire; the three that need an error stay silent, which is correct for a clean demo.
  - **Layout:** deterministic layers from the "feeds into" links (longest path, sources one layer before their earliest target, barycentre order, tie by id): 6 columns of at most 3. Below 600 px the layers become rows, so every node stays a 34 px target at 320 px; after a tap on a narrow screen the card scrolls into view.
  - **Plain words:** short labels no longer let "ACH" stand alone ("Rate quotes (ACH)", "Rank hypotheses (ACH)"); "Feature" became "Roadmap item"; planned methods say what to do until they exist. Sources are marked "reference not yet checked against the original" until someone checks them.
  - **Not done:** method sources not checked against the originals; the four planned methods have no template yet; the ui-consistency calibration run was skipped (owner decision), so the checker's result was not proven on a planted difference.
- **Status / Linked Files:** CT-B85 first slice; [`methods.py`](../src/claimthinking/methods.py), [`method_catalog/`](../src/claimthinking/method_catalog/), [`tests/test_methods.py`](../tests/test_methods.py), [`app.js`](../src/claimthinking/viz/ui/app.js), [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §11.

---

## 2026-12-07 — Show several ways to test a hypothesis, each only with a trigger from the project

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-map`, `hypothesis-testing`, `triggers`, `owner-decision`, `CT-B85`
- **User Prompt / Core Idea:** The owner asked whether the method map should show more methods, to make visible that there are several ways to test a hypothesis. Chosen: option A, six methods from plan §11.2.
- **Synthesis & Architectural Implications:**
  - **Added:** multiple working hypotheses (fires when a standing hypothesis has no rival), triangulation (all accepted support from one document), strongest case against it (only supporting quotes judged), causal diagram (causal wording such as "caused by" or "arise from"), recompute reported p-values (a quote reports a test statistic with p), GRIM test (a quote reports a mean with decimals and a sample size). The first three are built; the last three are planned and say what to do by hand until then.
  - **Rejected:** the up to 40 overview-only entries (option C). Without a trigger they would never fire and the map would become an encyclopedia.
  - **Found by a probe:** the first causal pattern counted "the cause is unclear" as a causal claim. Only verb forms count now ("causes", "caused by", not "cause"), with a test for it.
  - **Layout:** a layer can now hold five methods. The map's height follows its rows instead of a fixed 460 or 760 px; on narrow screens a full layer wraps onto a second row. Known compromise: there, lines can cross a label (the label keeps a background outline and stays readable).
  - **Drift:** in the demo 11 of 15 built methods fire. The p-value recheck and GRIM test never fire there because astronomy quotes report no test statistics or means of whole-number answers; a demo from psychology or medicine would exercise them.
  - **Not done:** the separate ui-consistency checker did not re-check this slice (the patterns are unchanged); the automated UI checks and design audit did.
- **Status / Linked Files:** CT-B85 second slice; [`methods.py`](../src/claimthinking/methods.py), [`method_catalog/methods/`](../src/claimthinking/method_catalog/methods/), [`tests/test_methods.py`](../tests/test_methods.py), [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §11.2.

---

## 2026-12-07 — Method map next: group by research task like the CORA core graph, then the number checks, then an animation from real results

- **Date:** 2026-12-07
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `method-map`, `visualization`, `owner-decision`, `cora`, `CT-B85`
- **User Prompt / Core Idea:** The owner likes the CORA core graph of Peacethinking (one hub per topic with its items around it) and wants the method map to read the same way. Order chosen (option A, by impact for researchers, AGENTS.md §6.1): (1) group methods by research task and draw the catalogue mode as hubs; (2) build the two planned number checks, p-value recheck and GRIM test; (3) an animation that shows methods lighting up.
- **Synthesis & Architectural Implications:**
  - **Hubs only in the catalogue mode.** "All methods" answers "what can I do for this task?", so grouping by task fits. "This project" keeps the flow layout, because there the order (what feeds into what) is the message.
  - **Copy the idea, not the code.** Peacethinking draws CORA with React Flow and framer-motion; Claimthinking is plain JS and SVG without a build step, so the hub layout is rebuilt with deterministic angles (methods sorted by id), never a force simulation that moves between visits.
  - **Hubs are nodes too** (AGENTS.md §4.6): focusable, with a card that names the task and lists its methods.
  - **The animation must come from the engine.** Every lit node must match a real trigger result on staged copies of the demo vault; a hand-made sequence would show firings that never happen. In the Studio there is no permanent animation (§4.1), only a one-time glow for methods that newly fire after "Run Checks Again".
  - **Constraint kept:** every method needs a trigger from project facts. Overview-only entries stay rejected (option C), so the hubs do not turn the map into an encyclopedia.
- **Status / Linked Files:** `planned` → step 1 starts on `feat/ct-b85-task-hubs`; CT-B85, coordinate step 3 with CT-B90. Reference (read only): Peacethinking `app/[locale]/cora-core/`.

---

## 2026-12-08 — Who does the synthesis of research? Download on Home, a replay of two researchers, a business example

- **Date:** 2026-12-08
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `home`, `onboarding`, `core-message`, `animation`, `demo-project`, `business-example`, `abcthinking`, `owner-request`
- **User Prompt / Core Idea:** Four requests, in the owner's order of impact:
  1. **Download and start.** A visitor of the website asks "where do I download it and how do I start it?" Today the answer is hidden in Settings (an install accordion) and in the footer's GitHub link. Home should say it.
  2. **The core message.** The question the whole project must answer is: *who does the synthesis of research: only the large AI companies, or research groups together, in a controlled network?* Researchers get a tool that combines local and cloud AI, and they are better protected against their work being used for announced breakthroughs without credit. Business decisions are a by-product.
  3. **An animation** like Peacethinking's cleaning-rota example: two researchers upload documents; researcher 1 writes a hypothesis; researcher 2 later adds more documents to the same project; the local AI proposes hypotheses; one is refuted by the evidence, one holds.
  4. **A business example.** Hypothesis: "AI/LLM tools for employees plus consultants called in now and then cannot replace analyst firms such as Gartner, IDC and Forrester (at least in IT)." Background: a company cancelled its Gartner subscription without a replacement. It should become a Claimthinking demo project with a falsification condition and rival hypotheses, and a conflict dossier on abcthinking shown in its graph next to the geopolitical dossier from the Afghanistan repository.
- **Synthesis & Architectural Implications:**
  - **Install: two instructions disagreed, and both had a trap.** Settings and `DEPLOYMENT.md` said `pip install "claimthinking[pdf] @ git+…"`; the offline guide said `git clone` plus `PYTHONPATH=src`. The pip line fails silently with the pip 21.2 that ships with the Python 3.9 of macOS's command line tools (it installs an empty package named `UNKNOWN`) and leaves out the example project (`init --with-demo` cannot find `examples/`, CT-B20). The `PYTHONPATH` way skips `pypdf`, so PDF uploads fail with "pypdf is required". One way now everywhere: clone, a virtual environment with a current pip, `pip install -e ".[pdf]"`, `claimthinking serve`. It keeps the example project, the tests and the PDF reader, and it does not touch the system Python.
  - **The download block appears only on the public website.** Someone who sees the local Studio already runs it; telling them "run it on your computer" there would only confuse.
  - **Story before numbers (owner follow-up, same day).** "Shouldn't our scroll story come first, before example numbers nobody understands?" Yes: the four number tiles under the hero showed figures of the example project without saying what they mean, and one ("95% score") did not even name the model. The tiles were removed; every figure now stands inside the chapter that explains it. Still open in the story itself: the last chapter shows developer details (commit hash, "SQLite FTS5 (0 chunks)"), which belongs to the CT-B92 rewrite.
  - **The core message is a claim about named companies (AGENTS.md §2.7, §6.3).** Saying that OpenAI, Google or Anthropic do not credit researchers is a factual claim. Proposed to the owner: (A, recommended) ask it as the open question it is and show our mechanism (quotes with source, page and author; local by default; a recorded decision before anything goes to the cloud), no company names; (B) names only with cited, documented cases; (C) names without sources, advised against. The Home scroll story waits for this decision.
  - **The animation must be a replay, not a drawing (§2.2, §2.7).** A drawn sequence could show a refutation that never happens. Plan: a small demo project in which the scenario really happens (real quotes, real checks, the refuted hypothesis really contradicted by a quote added later), replayed step by step, labelled as a demo, AI hypotheses labelled as AI synthesis. This is the same mechanism as CT-B90 (explainer animation) and CT-B85 step 3 (methods lighting up from engine results): one replay engine, three stories.
  - **Business example: analyst firms are named only neutrally.** Gartner, IDC and Forrester appear as the subject of the hypothesis; no claim about their quality, prices or methods without a source. Cross-repository work in `abcthinking.com`, `Afghanistan` and `structured-consulting-simulation` is read-only until the owner says go.
- **Status / Linked Files:** CT-B91 (download on Home, `in_progress`), CT-B92 (core message, waits for the owner), CT-B93 (replay of two researchers, waits for the owner), CT-B94 (business example, waits for the owner); related CT-B20, CT-B90, CT-B85. [`docs/OFFLINE_GUIDE.md`](OFFLINE_GUIDE.md), [`docs/DEPLOYMENT.md`](DEPLOYMENT.md).

---

## 2026-12-08 — The core question goes on Home as an open question; the replay goes on Home; pricing must not punish evidence or local work

- **Date:** 2026-12-08
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `home`, `core-message`, `owner-decision`, `business-model`, `pricing`, `collaboration`, `demo-project`, `abcthinking`, `dossier`
- **User Prompt / Core Idea:**
  1. Decisions: the core question is asked as an open question and shows our mechanism, **without company names** (option A); the replay of two researchers goes on **Home** (not Help); CT-B91 merged into local main.
  2. Caution from the owner: online, Claimthinking is only a demo today, but a subscription is planned, for example "up to 10 documents free, 11–20 documents x euros, more than 20 y euros". We also have to work out the business model for users who want local models and use Claimthinking online mainly as a **collaboration platform**, because working together is harder when everyone works offline.
  3. Read the three sibling repositories for the business example (CT-B94).
- **Synthesis & Architectural Implications:**
  - **Pricing by document count conflicts with the product (proposed to the owner, not decided).** (a) It charges for exactly what the method asks for: falsification-first means searching for and adding counter-evidence, so a price per document discourages adding counter-evidence. (b) Local documents are not on our server. Counting them would mean uploading them or reporting them home, which is the opposite of the core question. (c) A document is a poor unit: a one-page note and a 900-page book count the same. (d) Our costs do not grow per document. They grow with hosted shared projects, sync, storage and any cloud AI we pay for. With local AI, the marginal AI cost is zero for us. What online adds is **working together**. Options put to the owner: (A, recommended) the local app stays free (MIT); paid is the online collaboration network, charged per shared project or per active collaborator, with a small free tier and institutional licences for labs (own server, single sign-on); cloud AI only as an optional pass-through with a budget cap. (B) document tiers as proposed, but counting only documents in shared online projects, never local ones. (C) storage tiers.
  - **What a collaboration platform must hold first, before any price:** sign-in and roles (CT-B14), the recorded decision before anything leaves the computer (CT-B84), EU hosting and a data processing agreement for shared items, and a clear rule that `TLP:RED` is never on the server. Architecture idea to check: the quote check is deterministic code and the AI can be local, so the server could relay **end-to-end encrypted** shared projects it cannot read. That would turn "we do not synthesise your research" into a checkable property instead of a promise. The trade-off is that server-side search over shared content goes away and the search index has to be built on each client.
  - **Home today:** "This website is a demo you can only look at" (CT-B91) is correct now. When online collaboration exists, Home needs two paths: work online with your group, or run it on your computer.
  - **Sibling repositories (read only):**
    - `structured-consulting-simulation` (Knowledge Sourcing Navigator) models the analyst-firm question. It uses seven value drivers of an analyst call (synthesis 0.30, contextualisation 0.20, tacit knowledge 0.15, peer benchmarks 0.12, pricing intel 0.10, red-teaming 0.08, institutional backing 0.05) and a substitution degree σ. Its stated result for σ 0.45–0.75 is a hybrid: broad AI access plus a few analyst seats. These weights and the € figures in its plan are **model assumptions**, labelled there as illustrative. In Claimthinking they may appear only as such, never as evidence.
    - `abcthinking.com` lists "Conflict dossiers" as one of six tools. Afghanistan is its only worked example; Gaza and Taiwan are topic ideas. ABC-038 plans a template for future dossiers. (Corrected the same day: at the time of reading it had no `.git`; the owner has since committed it as a repository. Its purpose: present and market all our projects as one ecosystem.)
    - `Afghanistan` separates three kinds of data: journalistic facts (`actors.json`, `corridors.json`), AI perspectives (model, provider, date, one fixed benchmark prompt) and model assumptions (`structural-model.json`), plus corrections and a score method. It has about 30 uncommitted changed files from other work, which must not be touched.
  - **Proposal for CT-B94:** (1) A Claimthinking demo project about a **fictional** company that cancelled its analyst subscription, labelled as fictional (CT-B08 rule). It contains invented internal documents (cancellation memo, 12-month review, staff survey, negotiation notes) that name no real firm. Hypotheses: the owner's H1 with a falsification condition, plus rivals ("an internal knowledge base plus an LLM covers most uses", "the hybrid wins", "what is lost is the external authority for board and audit"). (2) On abcthinking, a "decision dossier" built on the Afghanistan three-part model. It needs **real** sources, because abcthinking's rules require journalistically sourced facts for dossiers; fictional material is allowed there only for play scenarios. The σ weights belong in the model-assumption part. Analyst firms are named only neutrally.
- **Status / Linked Files:** CT-B92 `in_progress` (option A), CT-B93 place decided (Home), CT-B94 proposal waits for the owner, CT-B95 (business model) `planned`. [`docs/PHILOSOPHY.md`](PHILOSOPHY.md).

---

## 2026-12-08 — Owner follows the recommendations: pricing by collaboration, a fictional company as the second demo project, one scenario for the replay

- **Date:** 2026-12-08
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `owner-decision`, `business-model`, `demo-project`, `replay`, `abcthinking`, `honesty`
- **User Prompt / Core Idea:** "I follow your recommendations." Also: abcthinking is a repository (already committed); it should present and market all our projects as one ecosystem.
- **Synthesis & Architectural Implications:**
  - **Decided:** the core question on Home was merged (CT-B92). Business model option A (CT-B95): the local app stays free, and the online collaboration network is what is paid for, never a price per document. Business example option A (CT-B94): (1) a Claimthinking demo project about a fictional company, (2) an abcthinking dossier with real sources. The Home replay (CT-B93) plays the same fictional project, so there is one scenario instead of two.
  - **Built, part 1 of CT-B94:** the second project `spaces/analyst-subscription` in the demo vault. Fictional company "Demo Freight Ltd"; every document says on page 1 that it is fictional and carries no DOI. Round 1 is from researcher A (board memo, AI rollout plan) and holds the owner's hypothesis H-101 and the board's view as a rival, H-102. Round 2 is from researcher B (12-month review, staff survey) and adds H-103. Engine results, not hand-set: all 7 quotes are found word for word on their pages; the linter finds nothing; ACH ranks H-103 (0 against) > H-101 (1 against: 18 of 23 vendor questions were answered without outside help) > H-102 (3 against, all from round 2). So the owner's own hypothesis ends **contested**, not confirmed, which is the honest result of the documents as written. H-102's history shows it open in round 1 and refuted after round 2. Analyst firms are not named in the documents.
  - **Not done yet, on purpose:** the "local AI proposes hypotheses" step of the replay. P-001 in the exoplanet project is hand-written and labelled as such. For the replay to say "the local AI proposed", a real run of the local model on this project has to be recorded (model tag, date, output). Planned as the next step with the owner's go, because it loads a large model on the owner's computer.
  - **Pre-existing problem found (not fixed, owner decision needed):** four fictional exoplanet demo papers (`vega2023`, `chen2024`, `kim2025`, `alonso2020`) carry real-looking DOIs and real journal names (ApJ Letters, MNRAS, A&A, Astronomy and Computing). A DOI may resolve to a real, unrelated paper, so the demo would attribute invented quotes to real journals, which is against AGENTS.md §2.2. Proposed: remove the DOIs, set the venue to "Fictional demo document" and add a test like the new one (no DOI on fictional documents).
  - **Upload guard extended:** the demo-vault hygiene tests now cover every `spaces/*/papers` folder. An upload into the new project is caught (mutation-checked).
- **Status / Linked Files:** CT-B94 part 1 `verified`, CT-B95 option A decided, CT-B93 waits for the recorded local-AI run. [`tests/test_analyst_demo_space.py`](../tests/test_analyst_demo_space.py), `examples/exoplanet_vault/spaces/analyst-subscription/`.

---

## 2026-12-08 — The recorded local-AI run predicts the negotiation loss; the "refuted" part of the story belongs to a human rival

- **Date:** 2026-12-08
- **Active Model:** Claude Opus 5.5 (run recorded with qwen4:35b-a3b)
- **Topic / Tags:** `replay`, `local-ai`, `honesty`, `CT-B93`, `CT-B94`, `measured-run`
- **User Prompt / Core Idea:** Owner's go for one real run of the local model on the fictional analyst-subscription project, so that the Home replay can truthfully say "the local AI proposed".
- **Synthesis & Architectural Implications:**
  - **Measured local run:** `qwen4:35b-a3b`, Ollama digest `8669a5d169d3bcf6…`, Apple M4 Pro (Mac16,7), 48 GB RAM, 2026-12-08, 43.4 s including model load, temperature 0.3, through the same path as "Generate hypotheses" (`synthesis.propose`). Input: only what existed after round 1 (H-101, H-102 as first written, C-101, C-102). Three proposals passed the deterministic check. Raw answer, prompt and proposals are stored in `replay/ai_run_round1.json`. The fictional round-2 documents had been written before the run; the model never saw them (tested).
  - **What round 2 says about each proposal, judged by each proposal's own falsification condition:**
    - P-001 "vendor selection is the irreducible gap": **not refuted.** Its condition ("all vendor-selection questions answered without outside help") is not met: 18 of 23 were answered, 5 needed outside help. But C-103 weakens its premise that vendor selection inherently needs outside data.
    - P-002 "consultants close the gap only if pre-briefed": **open.** Two consultant engagements cost 38,000 euros, which is below the 140,000-euro subscription. Its own test (cost for 19 call-equivalents, delivery in 3 of 5 engagements) is not reported.
    - P-003 "contract negotiation is the hidden risk; outcomes will measurably degrade within the first year": **holds.** C-104: without a market price comparison the discount fell from 17 to 6 percent. That is the outcome its condition predicted, from one renewal.
  - **Consequence for the story (decision for the owner):** the owner's sketch was "the AI proposes, one is refuted, one holds". In the real run, no AI proposal is refuted by its own condition. What is refuted is the board's view H-102, a human rival. Re-running the model until a proposal gets refuted would be cherry-picking, so it was rejected. Proposed replay: round 1 (researcher A, H-101 and H-102) → the local AI predicts the negotiation risk (P-003) → round 2 (researcher B) → H-102 refuted by three quotes; P-003 holds; H-101 contested. Each step is labelled: demo, fictional company, AI synthesis.
  - **Owner decision (2026-12-08): option A.** The replay tells it as it really happened: researcher A writes H-101 and H-102 → the local AI predicts the negotiation risk (P-003) → researcher B adds round 2 → H-102 refuted by three quotes, P-003 holds, H-101 stays contested.
- **Status / Linked Files:** CT-B93 step 1 done; CT-B96 `verified`. [`scripts/record_demo_ai_run.py`](../scripts/record_demo_ai_run.py), `examples/exoplanet_vault/spaces/analyst-subscription/replay/ai_run_round1.json`, [`tests/test_analyst_demo_space.py`](../tests/test_analyst_demo_space.py).

---

## 2026-12-08 — Replay preserves the recorded AI proposal and exposes the evidence behind the outcome

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `home`, `replay`, `CT-B93`, `provenance`, `committed-demo`
- **User Prompt / Core Idea:** Continue from the replay and dossier handover, starting with the Home replay of the fictional analyst-subscription project.
- **Synthesis & Architectural Implications:**
  - The recorded prompt preserves H-101’s initial wording and test. Its only stored card already includes the later counter-evidence, so the first replay stage marks the test as pending and identifies that card as a reconstruction. H-102 uses its archived first version.
  - The engine verifies the fictional quotes and counts the links recorded by researchers. The outcome for the AI proposal uses one renewal as an editorial comparison with C-104 and leaves P-003 pending.
  - The Studio and static demo share the scene renderer. On wide screens the stage follows each story card’s top edge. On phones each graph follows its story card. Reduced motion opens the final scene with the supporting sources still available.
  - The public build reads the replay from the same committed vault copy as the older demo. The artifact contains source pages and model provenance. Prompt and raw response stay in their original recording.
- **Status / Linked Files:** CT-B93 `verified`. [Replay builder](../scripts/build_replay.py), [replay regression tests](../tests/test_home_replay.py), [Studio](../src/claimthinking/viz/ui/app.js).

---

## 2026-12-08 — The analyst decision dossier compares public evidence from different sources

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B94`, `ABC-038`, `dossier`, `source-review`
- **User Prompt / Core Idea:** Proceed with the recommended comparison across multiple sources and retry reading the public sources in the owner’s Chrome.
- **Synthesis & Architectural Implications:**
  - The ABCthinking dossier compares the UK Government Digital Service office-assistant evaluation with the Competition and Markets Authority’s cloud-services investigation. Neither tracks procurement outcomes across an analyst subscription cancellation. A verified before-and-after case remains an open question.
  - Three quotes were checked against public pages read in Chrome. The two candidate AI studies could not be verified through the available original pages and were left out of the findings. The fictional Claimthinking project remains the replay’s source.
  - ABCthinking links to the new dossier from the same map node as Afghanistan. The fixed prompt, AI judgment and seven illustrative assumptions each have their own labels and provenance.
- **Status / Linked Files:** CT-B94 part 2, initial dossier locally checked in ABCthinking revision 9f6e5d4. Routes: `/en#ecosystem` and `/en/dossiers/analyst-subscriptions`. Editorial review, a documented cancellation case and publication are open.

---

## 2026-12-08 — ABCthinking hosts small dossiers and links to the standalone simulator

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B94`, `ABC-038`, `dossier`, `ecosystem`, `simulator`
- **User Prompt / Core Idea:** Distinguish the small dossiers ABCthinking displays directly from the projects it links to. Present the analyst-subscription simulator as a separate website based in its own repository.
- **Synthesis & Architectural Implications:**
  - The ecosystem map labels the short decision dossier “On ABCthinking” and Afghanistan “External project.” The Knowledge Sourcing Navigator has a separate simulator link from the graph and the dossier’s assumptions.
  - The simulator’s public repository is the link target until its own website address is confirmed. The dossier uses a read-only table for the model assumptions cited there.
- **Status / Linked Files:** ABCthinking `feat/abc-038-analyst-decision-dossier` revision 2e4c144, locally verified at 320, 768 and 1440 px. [Simulator project](https://github.com/sommeralex/structured-consulting-simulation). CT-B94 part 2 remains open for editorial review and publication.

---

## 2026-12-08 — Number checks account for the precision of the published result

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B85`, `p-values`, `GRIM`, `rounding`
- **User Prompt / Core Idea:** Implement the p-value and GRIM checks in the fourth step of the research workflow, with no SciPy dependency.
- **Synthesis & Architectural Implications:**
  - Recompute probabilities for reported t, F, z, Pearson r and chi-square tests using the test statistic and degrees of freedom. Allow for rounding in the statistic and reported probability. Show when a one-sided test is needed for the numbers to agree.
  - A GRIM result describes what would be possible if the sample consists of whole numbers. Use exact arithmetic and accept either of the common rounding rules for ties. A quote with several possible mean and sample-size pairs needs the researcher to identify the right pair.
  - Each finding remains attached to its quote in the Method map. The numeric result is a check on the report. The researcher can open the source to interpret it.
- **Status / Linked Files:** CT-B85 number-check slice `verified`. [Number checks](../src/claimthinking/number_checks.py), [method triggers](../src/claimthinking/methods.py), [independent numerical references](../tests/test_number_checks.py).

---

## 2026-12-08 — Show the research actions in an animation on Home

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B90`, `CT-B93`, `home`, `animation`
- **User Prompt / Core Idea:** Show someone writing and checking hypotheses and uploading documents in an actual animation.
- **Synthesis & Architectural Implications:**
  - The walkthrough uses a 45-second playback timeline. Document cards visibly move into the drop area, the saved hypothesis and its test appear as typed text, and quote checks resolve into results. Each scene is also selectable as a still.
  - Reuse the archived analyst-subscription project, the recorded model response and the engine checks behind CT-B93. The story is a reenactment and playback makes no writes to the app. Each separate source stays available through the existing scroll replay below the player.
  - Playback starts with a deliberate click. Reduced motion opens the outcome and allows reading each completed scene. The proposed missing-sock story remains a separate scenario.
- **Status / Linked Files:** CT-B90 `verified`. [Home player](../src/claimthinking/viz/ui/app.js), [interaction checks](../.claude/skills/verify-ui/scripts/check_ui.mjs), [plan](METHOD_TOOLKIT_PLAN.md).

---

## 2026-12-08 — Animated typing follows the punctuation

- **Date:** 2026-12-08
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B90`, `animation`, `typing`, `release`
- **User Prompt / Core Idea:** Pause briefly after commas and periods so the animated typing feels natural, then commit and deploy the update to Vercel.
- **Synthesis & Architectural Implications:** Reserve 140 ms after commas and 240 ms after periods in the demo text. Keep the existing field and scene durations by distributing the remaining time among the letters. The browser check measures both pauses from the displayed text across controlled playback frames.
- **Status / Linked Files:** CT-B90 `released` in `c5f9f6b`. [Public app](https://claimthinking.vercel.app/), [playback code](../src/claimthinking/viz/ui/app.js), [timing check](../.claude/skills/verify-ui/scripts/check_ui.mjs).

---

## 2026-12-12 — Claimthinking team call background

- **Date:** 2026-12-12
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `visual-identity`, `team-calls`
- **User Prompt / Core Idea:** Create a striking video call background that represents Claimthinking.
- **Synthesis & Architectural Implications:** The book and constellation on the left represent sources and links between pieces of evidence. The black hole and discovery star on the right echo the [logo](assets/claimthinking-logo.svg). A speaker would cover a central illustration, so the center stays dark and open.
- **Status / Linked Files:** `built_local` · [Team call background](assets/Claimthinking-Teamcall.jpg) · 1920 × 1080 JPEG exported from the built-in image generator's 1672 × 941 PNG.

<details>
<summary>Image generation prompt</summary>

Create a finished cinematic 16:9 widescreen virtual background for a Claimthinking team video call, full bleed. A poetic scientific illustration in midnight blue, cyan and periwinkle with tiny sparks of amber. Keep the entire middle 44% of the frame quiet, very dark blue soft space for a person's head and shoulders. No person in the image.

Upper left, inset 8% from left and 15% from top, set the single word “Claimthinking” exactly once in crisp softly white modern medium-weight sans serif, about 22% of canvas width. No other typography.

On the RIGHT at x=82%, y=37%, bring the brand symbol to life as a magnificent cinematic black hole with a perfectly circular pitch black core, bright delicate icy blue photon ring, and luminous swirling tilted accretion disk sweeping from lower left to upper right at 26 degrees. A single small four-point gold discovery star shines just above the ring at two o'clock. Fine streams of glowing dust, rich depth, restrained bloom.

Lower LEFT, centered at x=16%, y=78%, an exquisite small open book with layered midnight blue pages lit on their edges in silver blue. A few threads of light rise out of the pages and become an elegant branching constellation of connected stars, like a map of linked evidence, with a handful of warm gold nodes among the blue. Keep this constellation below the word and confined to the left quarter. Both subjects belong to one continuous deep space panorama with faint wispy nebulae at the outer edges. Sophisticated, immersive, spacious, polished editorial art. No panels, extra logos, borders, watermarks or interface.

</details>

---

## 2026-12-12 — Let local AI find a counterexample that a researcher can inspect

- **Date:** 2026-12-12
- **Active Model:** GPT-6 Codex
- **Topic / Tags:** `CT-B97`, `CT-B98`, `local-ai`, `evidence-map`
- **User Prompt / Core Idea:** Show several documents, competing ideas, an AI proposal and a check, then preserve the decision. Make the graph easier to navigate for a live audience.
- **Synthesis & Architectural Implications:**
  - Give Qwen a narrow second task. It receives the original test and five verified quotes without the decision or evidence links. Only IDs in the input can be returned. The researcher decides. The recorded review selected two direct counterexamples, while the researchers linked three opposing quotes. One renewal cannot establish the cause of the discount change.
  - Only fictional public text goes to local Ollama in the recording script. Reject other endpoints before sending. The live practice upload posts the two public sample texts to a fresh project on the same Studio server. The decision download uses the public replay alone. Opening a replay never triggers inference.
  - Follow links isolates one step at a time without moving pinned nodes. Keep an offline copy for presentations and label the practice upload separately so it is clear which evidence is prepared.
- **Status / Linked Files:** `built_local` · [review recording](../examples/exoplanet_vault/spaces/analyst-subscription/replay/ai_review_round2.json), [offline builder](../scripts/build_case_demo.py), [Studio](../src/claimthinking/viz/ui/app.js), CT-B97 and CT-B98.

---

## 2026-12-25 — Rational Decision Method Catalog, Peacethinking Superset Boundary, Hybrid Playbooks & Dual Comparison Tables

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `CT-B108`, `CT-B116`, `CT-B117`, `CT-B118`, `decision-methods`, `peacethinking`, `comparison`, `game-theory`
- **User Prompt / Core Idea:** Proceed with Phase 2 (`CT-B108`) and answer three questions: (1) whether Claimthinking's decision-method toolkit is truly complete across simple (e.g., Optimal Stopping) and complex tools, (2) how the catalog maps to Peacethinking and how optimal method recommendations should work (automated vs. configurable workflow pinning like Peacethinking's Dialog-Workflow Editor), and (3) add a competitor comparison table covering Voyager/Mistral/decision tools plus a dedicated Claimthinking vs. Peacethinking table (and prepare the reciprocal comparison for Peacethinking).
- **Synthesis & Architectural Implications:**
  - **Superset boundary confirmed:** Peacethinking (`toolkit-registry.ts`, 119 methods across 14 categories) stays the **superset** covering rational + 84 psychological/emotional/conflict methods. Claimthinking intentionally stays strictly **rational, mathematical, game-theoretic, epistemic-proof, and corporate-governance** (no psychological profiling, keeping it safe for corporate boards and works councils).
  - **Complete 3-tier catalog audit:** Identified genuine gaps beyond MCDA/CBA/BJR and grouped them into Tier 1 (1-Way/2-Way Door, Satisficing/KO, 10-10-10/WRAP, Optimal Stopping), Tier 2 (Decision Trees & `EVPI`/`EVSI`, Deep Uncertainty, Reference-Class Forecasting), and Tier 3 (Game Theory, Principal-Agent, Fair Division, Social Choice, Econometrics/DAG, Real Options, Portfolio Optimization). Shipped Optimal Stopping (exact harmonic `k* = r - 1` / ~37% rule), Deep Uncertainty (Wald Maximin, Savage Minimax Regret, Laplace, Hurwicz), Principal-Agent & Veto Matrix, and all 14 Peacethinking game-theory/fairness/fair-division algorithms with bit-exact parity inside `CT-B108`. Tracked remaining gaps as `CT-B116..CT-B118`.
  - **Bit-exact JS/Python parity lesson:** JavaScript `fairness.ts:pseudoRandom` retains `* 0x45d9f3b` in IEEE-754 float64 before `>>`/`^` applies `ToInt32`; replicating that exact float64-then-int32 sequence matched Monte Carlo Shapley (`n=6`, 200 samples) bit-for-bit.
  - **Hybrid method recommendation (`CT-B118`):** Reject purely score-based auto-pickers (Peacethinking's A9 audit showed fixed `0.75` thresholds suppressed 41 methods). Combine Layer 1 deterministic fact-based risk triggers with Layer 2 configurable Decision Playbooks (admin-pinned mandatory gates per template, inspired by Peacethinking's Dialog-Workflow Editor).
  - **Dual comparison tables + cross-repo restraint:** Added `OpenAI Voyager`, `Mistral Discovery / Vibe`, `Cloverpop / 1000minds`, and `Sherpany / Brainloop` plus a `Rational decisions & board governance` group to `docs/FEATURES.md §7` (live Home table), added a dedicated `Claimthinking vs. Peacethinking` table parsed live from `docs/CLAIMTHINKING_VS_PEACETHINKING.md`, and staged a ready EN/DE reciprocal spec in that same doc without editing sibling repo `peacethinking.ai` before owner approval.
- **Status / Linked Files:** `verified` (`CT-B108`) / `planned` (`CT-B116..CT-B118`) · [`game_theory.py`](../src/claimthinking/decision_models/game_theory.py), [`game_theory_store.py`](../src/claimthinking/decision_models/game_theory_store.py), [`gametheory_shared_v1.json`](../tests/fixtures/gametheory_shared_v1.json), [`DECISION_METHOD_CATALOG.md`](DECISION_METHOD_CATALOG.md), [`CLAIMTHINKING_VS_PEACETHINKING.md`](CLAIMTHINKING_VS_PEACETHINKING.md).

---

## 2026-12-25 — Reciprocal Peacethinking Comparison Table & CT-B109 Committee Voting / Forecast Calibration

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `CT-B109`, `social-choice`, `calibration`, `brier-score`, `peacethinking`, `cross-repo`
- **User Prompt / Core Idea:** Execute Option A: land the reciprocal *Peacethinking vs. Claimthinking* comparison table in `peacethinking.ai` on an isolated branch, and implement `CT-B109` (Condorcet, IRV, Approval, Weighted committee voting + Brier-score/ECE/Platt forecast calibration) in Claimthinking.
- **Synthesis & Architectural Implications:**
  - **Cross-repo reciprocity:** Added `PeacethinkingVsClaimthinkingComparison.tsx` below `NaiveVsResolutionComparison` in `peacethinking.ai` (`feat/claimthinking-comparison-table`, commit `f367388e8`) with 66 matching EN/DE keys in `messages/{en,de}/PlatformDepth.json`, keeping `peacethinking.ai/main` untouched.
  - **Bit-exact parity:** All 9 vector groups from `peacethinking.ai/app/lib/math/{socialChoice,calibration}.ts` matched bit-for-bit on the first run via `tests/fixtures/social_choice_calibration_shared_v1.json`.
  - **Governance diagnostics:** Ranked committee votes automatically run both IRV and Condorcet pairwise comparison to flag `VOTE-CONDORCET-CYCLE` (cyclical majority preferences) and `VOTE-METHOD-DIVERGENCE` (elimination order flipping the winner). Forecasts track probability vs. outcome with `TLP:RED` default and Brier/ECE/Platt recalibration.
- **Status / Linked Files:** `verified` (`CT-B109`) · [`social_choice.py`](../src/claimthinking/decision_models/social_choice.py), [`social_choice_store.py`](../src/claimthinking/decision_models/social_choice_store.py), [`social_choice_calibration_shared_v1.json`](../tests/fixtures/social_choice_calibration_shared_v1.json), [`test_social_choice.py`](../tests/test_social_choice.py).

---

## 2026-12-25 — Tier-1 Decision Triage & Hybrid Decision Playbooks (`CT-B116`, `CT-B118`)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `CT-B116`, `CT-B118`, `triage`, `ko-criteria`, `wrap`, `playbooks`, `workflow`
- **User Prompt / Core Idea:** Continue after merging Phase 0–2 (`a51f2c5`) by implementing the highest-impact remaining UX gap: fast Tier-1 triage (1-Way/2-Way Door, KO criteria, 10-10-10/WRAP) and hybrid Decision Playbooks (deterministic fact triggers + configurable pinned gates).
- **Synthesis & Architectural Implications:**
  - **Right-sized process:** `evaluate_door_triage` routes `two_way` + `low` stakes straight to lightweight framing (`skip_heavy_models: true`), while `one_way` + `high` stakes escalates to Tier 3 (`ko_satisficing`, `mcda_lock`, `cba_knr`, `principal_agent`, `bjr_governance`).
  - **Nested lock key catch:** Testing against the live Austrian BJR demo (`austria-bjr-erp`) caught that `mcda_store.py` stores lock state under `criteria_lock.locked` rather than top-level `locked`; fixed both gate status and `TRIG-UNLOCKED-MCDA`, giving `6/6` pinned gates done locally (`3/6` on static export where MCDA/CBA/governance stay hidden).
  - **No black-box scoring:** All 9 Layer-1 triggers inspect concrete vault/model state (`TRIG-2WAY-FAST`, `TRIG-1WAY-GATE`, `TRIG-NARROW-FRAME`, `TRIG-KO-FILTER`, `TRIG-UNLOCKED-MCDA`, `TRIG-UNVERIFIED-CBA`, `TRIG-HIGH-VETO-RISK`, `TRIG-VOTE-PARADOX`, `TRIG-NO-FORECAST`).
- **Status / Linked Files:** `verified` (`CT-B116`, `CT-B118`) · [`triage_playbooks.py`](../src/claimthinking/decision_models/triage_playbooks.py), [`test_triage_playbooks.py`](../tests/test_triage_playbooks.py), [`DECISION_METHOD_CATALOG.md`](DECISION_METHOD_CATALOG.md).

---

## 2026-12-25 — Bidirectional Case Migration `ct-pt-case-v1` (`CT-B111`)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `CT-B111`, `case-migration`, `peacethinking`, `tlp`, `pseudonymization`, `ct-pt-case-v1`
- **User Prompt / Core Idea:** After merging `CT-B116` & `CT-B118` into local `main`, continue with `CT-B111`: bidirectional case migration between Claimthinking and Peacethinking enforcing `CT-B82` (local confirmation), `CT-B84` (explicit recorded consent), and optional pseudonymization.
- **Synthesis & Architectural Implications:**
  - **Strict privacy + verification contract:** By default, exports omit `TLP:RED`/`TLP:AMBER` items and unverified quotes. `local_peacethinking` demands both loopback URL and `local_compute_confirmed=True` (`CT-B82`); external export of private items returns HTTP `403` without recorded consent (`approved_by`, `destination_label`, `terms_shown`, `allow_tlp`).
  - **Safe return path:** Imported bundles verify canonical `content_sha256` (rejecting tampering with HTTP `400`), create `untested` `TLP:RED` hypotheses (`H-xxx.md`), never fabricate quotes, and optionally seed a draft MCDA matrix.
  - **Caught & fixed:** Missing regex capturing group in `_MIG_ID_RE` (`MIG-(\d{3,})`) surfaced during the second audit log write in `test_case_migration.py`.
- **Status / Linked Files:** `verified` (`CT-B111`) · [`case_migration.py`](../src/claimthinking/decision_models/case_migration.py), [`test_case_migration.py`](../tests/test_case_migration.py), [`CLAIMTHINKING_VS_PEACETHINKING.md`](CLAIMTHINKING_VS_PEACETHINKING.md).

---

## 2026-12-25 — German (AT/DE/CH) + English UI Language Pack (`CT-B113`)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `CT-B113`, `i18n`, `dach`, `german`, `bjr-dossier`, `glossary`
- **User Prompt / Core Idea:** Merge `CT-B111` into `main`, build `CT-B113` (German AT/DE/CH + English UI language pack), merge it into `main`, and push both `Claimthinking` and `peacethinking.ai` `main` branches to GitHub (no Vercel deploy).
- **Synthesis & Architectural Implications:**
  - **Repository stays English-only (`AGENTS.md §1.1`), runtime switches offline:** Embedded EN/DE packs inside `build_workspace_payload()["i18n"]` so switching works in both local Studio and static offline exports, defaulting to `"en"`.
  - **AT/DE/CH BJR readiness:** `render_board_dossier_html(..., lang="de")` outputs `<html lang="de">`, German headings (`Vorstands-Entscheidungsdossier`), § 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG / § 93 Abs. 1 S. 2 AktG / Swiss corporate-law disclaimer, and valid SHA-256.
  - **Zero topbar bloat:** Added `#langChoice` directly under `#themeChoice` inside `#topbarMenu`, keeping 1280/1440/1920 px and mobile headers clean.
- **Status / Linked Files:** `verified` (`CT-B113`) · [`i18n.py`](../src/claimthinking/i18n.py), [`test_i18n.py`](../tests/test_i18n.py), [`governance.py`](../src/claimthinking/decision_models/governance.py).

---

## 2026-12-25 — Quotation marks of a model are a claim, not a quote (CT-B120)

- **Date:** 2026-12-25
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `zero-trust-ai`, `quote-verification`, `ask-ai`, `i18n`
- **User Prompt / Core Idea:** *Ask AI* did not check the quotes in its answers, against AGENTS.md §2.2. Observed with `qwen4:35b-a3b` on the demo vault: s42_campaign2026 p. 12 was quoted as "the still light centre speaks for a planet and against a blend"; the page says "The equal depth in four filters and the still light centre speak for a planet and against a blend."
- **Synthesis & Architectural Implications:**
  - **Mark, do not repair:** the answer stays as the model wrote it. Replacing the words by those of the page would hide that the model changed them. The page's own words stand next to the warning instead.
  - **Strict on purpose:** no similarity score decides. Similarity is used only to find the sentence that the warning shows. A part of a number ("0.8 percent" in "10.8 percent") or of a word ("planetary" in "non-planetary") is not a match; the older `verifier.py` still accepts both for claims, because it searches for a plain substring. Not changed here.
  - **A wrong place is not verified:** true words with a wrong page or document are flagged with the right place. When the answer is unclear about which source belongs to a quote, the check follows fixed rules and names the place it found, so a wrong guess stays visible.
  - **Words of the project are a third kind:** quoting a hypothesis or the researcher's question is neither evidence nor an error. It gets a neutral mark.
  - **One or two words are a term:** otherwise every "blend" would raise an alarm and the marks would soon be ignored.
  - **Rejected:** asking the model to check itself (AI proposes, code verifies), and checking old chats when the project opens (too slow for large libraries; they carry a notice instead).
  - **Live run:** two questions to `qwen4:35b-a3b` through Ollama on this Mac. First question: 1 of 3 quotes word for word, 2 changed and both flagged. Second question, asking for verbatim sentences in German: 3 of 3 word for word. Two answers are an example, not a rate.
- **Status / Linked Files:** `verified` + [`reply_quotes.py`](../src/claimthinking/reply_quotes.py), [`server.py`](../src/claimthinking/server.py), [`sessions.py`](../src/claimthinking/sessions.py), [`i18n.py`](../src/claimthinking/i18n.py), [`app.js`](../src/claimthinking/viz/ui/app.js), [`test_reply_quotes.py`](../tests/test_reply_quotes.py), CT-B120.

---

## 2026-12-25 — Word for word means whole words and whole numbers (CT-B121)

- **Date:** 2026-12-25
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `quote-verification`, `false-positive`, `evidence`
- **User Prompt / Core Idea:** Go on with the next step after CT-B120: the older check of claims accepted parts of numbers and words, and verified claims count as evidence in the Hypothesis Matrix.
- **Synthesis & Architectural Implications:**
  - **One rule in one place:** claims and AI answers use the same `quote_match.py`. Two implementations had already drifted apart after a few hours.
  - **The sign belongs to the number:** "5 K" is not verified where the page says "−5 K", nor "0.05" where it says "<0.05" without a space. A quote has to include the sign.
  - **Claims stay stricter than AI answers:** a claim is a recorded quote, so its case and punctuation must agree; in running text a changed first letter is normal.
  - **Found while sharing the code:** the check of the same day (CT-B120) took "dip—caused" for one word and rejected the true quote "caused by dust". Dashes between parts of a sentence are now kept apart from hyphens.
  - **Checked before and after:** all 21 claims of the example projects keep their result (20 verified, C-007 is wrong on purpose). Projects of researchers were not looked at.
- **Status / Linked Files:** `verified` + [`quote_match.py`](../src/claimthinking/quote_match.py), [`verifier.py`](../src/claimthinking/verifier.py), [`reply_quotes.py`](../src/claimthinking/reply_quotes.py), [`test_quote_match.py`](../tests/test_quote_match.py), CT-B121.

---

## Open Questions for Next Review

1. **Project Name Confirmation:** Confirm keeping **`Claimthinking`** as the project/package name (matching `sommeralex/claimthinking.git`) while integrating `Quotethinking` as an optional discourse/quote verification connector alongside `Peacethinking`. *(Recommended: Keep `Claimthinking`, because `Quotethinking` already exists in its own repository and Claimthinking describes the epistemic layer of claims, citations, and falsifiable hypotheses.)*
2. **Matthias Follow-Up Text:** Check if Matthias sent an additional written message/email outside `paper-bibliothek.pdf`; if so, add it to the assessment so we can evaluate his direct response beyond the PDF guide.
3. **Target Lab Quota & Shared Seat Policy:** Confirm how shared frontier access should operate economically in practice (e.g., anonymized/redacted API relay vs. lab-member daily credit quota on `TLP:CLEAR` tasks only, keeping `TLP:RED` strictly local).

---

## 2026-12-06 — Roadmap by topic and priority, the original guide next to everything added, and a whiteboard for the map

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `roadmap`, `priorities`, `project-page`, `guide-comparison`, `whiteboard`, `2d-3d-vr`, `agent-control`, `voice`, `honest-counting`
- **User Prompt / Core Idea:** (1) Asked which items of the original guide (`paper-bibliothek.pdf`, shown as "PDF Implemented 9/18") to build next. (2) Wants an overview of every planned but unbuilt feature on the Project page: grouped by related topics with progress (done, in progress, backlog), and within groups sorted by priority; plus a single list without groups sorted by priority; fed from the project's Markdown files. (3) Restated the plan for several views of the graph (2D, 3D, later VR) and a whiteboard-like 2D mode: a button that redraws a dense graph so nothing overlaps, even if it grows larger than the window, since a whiteboard can be zoomed; adding a node, a note attached where you want it, or a new hypothesis with an optional document; and working with the agent on the whiteboard, steering more or less every function by text prompt or audio recording. (4) Wants a visual comparison for Matthias Frenzl: which features of the original guide the platform covers versus how many new features were added.
- **Synthesis & Architectural Implications:**
  - **The 9/18 was overstated.** F1.1 "dual-track search" counted as implemented, but the Studio, CLI and MCP server build the index with `LocalHashEmbedder` (a 128-slot word counter, no meaning); `OllamaEmbedder` is only used by `thematic.py`. Now `partial` with CT-B60. F2.3 (Bayesian comparison) was counted as missing although the guide says "do not rebuild": now `not_planned`. Honest count: 8 done, 5 partly, 4 not built, 1 left out.
  - **Recommended next from the guide, by impact:** search by meaning with a local model plus local re-ranking (CT-B60, F1.1 + F1.3), then paragraph-exact PDF text (CT-B61, I8.1; PyMuPDF is AGPL and conflicts with our MIT licence, so `pypdfium2` or Docling), then optional Z3 / SymPy checks (F5.3). Not to build: F2.3, the cloud part of P4.1 (conflicts with TLP), NASA ADS (F6.2), Zotero write-back (I8.2). A paper harvester (F3.2) must never search with words taken from a TLP:RED hypothesis, because the query itself discloses the idea.
  - **One source, no second list:** topic and priority became columns of `docs/FEATURES.md` rather than a separate roadmap file, so a feature cannot be in one list and missing from the other. Columns are read by header name, so tables can change shape; rows written by tools that do not know the new columns still parse, and a test fails until they get a topic and a priority. Topics follow the research process (CLAUDE.md §4.5). Alternative rejected: priority as a free number, because nobody keeps 50 numbers consistent; three words (Next, Soon, Later) are enough to sort and easy to argue about.
  - **Comparison counted from data, with its limits stated:** each guide item names the features that carry it (new Features column); everything else counts as added. Website and documentation entries are not platform features and are reported apart. Guide items are larger than single feature entries, so the page says so instead of implying "84 vs. 18" is a like-for-like ratio. Both bars share one scale so their lengths are honest.
  - **Whiteboard and agent control recorded, not built:** CT-B62 (zoom, pan, "Spread out" with a deterministic layout and no overlaps; editing of CT-B29 on the canvas), CT-B63 (one action list shared by buttons, AI Assistant and MCP, so the agent can do exactly what a button can, every AI change confirmed and undoable), CT-B64 (voice through local speech-to-text; browser speech recognition is not used for private projects because some browsers send audio to a cloud service). The 2D / whiteboard / 3D / VR switch was added to CT-B31: one data source and one selection, the switch only changes the drawing.
  - **Risk seen while working:** several agent sessions were editing this working tree at the same time (staged changes from another session, a verify-ui run on port 8798), so this work was done in a separate git worktree (`.claude/worktrees/roadmap`, branch `feat/roadmap-and-guide-comparison`); merging will conflict on `docs/FEATURES.md` rows added meanwhile, which the legacy-row parsing and the topic/priority test are there to catch. See CT-B49. It already happened once: while this was being built, other sessions gave CT-B54 to CT-B56 and CT-059 different meanings on the main branch, so this work was renumbered to CT-B60 to CT-B64 and CT-061 / CT-062 before committing. The `parallel-sessions` skill (claim IDs before writing them) addresses exactly this.
- **Status / Linked Files:** CT-061, CT-062 `verified` (unit tests, verify-ui and design audit on app and static demo); CT-B60 to CT-B64 `planned`. [`FEATURES.md`](FEATURES.md), [`UPDATED_GUIDE_AND_COMPARISON.md`](UPDATED_GUIDE_AND_COMPARISON.md), [`project_status.py`](../src/claimthinking/project_status.py), [`app.js`](../src/claimthinking/viz/ui/app.js), [`index.html`](../src/claimthinking/viz/ui/index.html), [`styles.css`](../src/claimthinking/viz/ui/styles.css).

---

## 2026-12-06 — Matthias's later ideas: one shared AI and a team chat; and is "verified" really verified?

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `team-ai`, `shared-context`, `licensing`, `team-chat`, `slack`, `discord`, `tlp`, `honest-counting`, `project-page`
- **User Prompt / Core Idea:** (1) The owner doubts the Project page: "Built features by topic" looks almost complete, but many functions are only planned. (2) A new tab between the guide checklist and the Git log: "Additional ideas from Matthias". Matthias wants several researchers to work with the same AI instance, ideally on the same cloud subscription, with the instance sharing the current context with everyone who signs in, also at the same time. The owner told him this is not legal to offer; a VM would be an indirect way but allows no real parallel work; the owner suggested offering it in a grey zone without advertising it, or supporting it only with a local model, which would be legally safe. (3) An agent in Slack or Discord, or rather a chat window in the platform, where researchers on different computers chat about the same project and the LLM knows the context. Asked to record this as requirements, challenge and professionalise it.
- **Synthesis & Architectural Implications:**
  - **The doubt is justified.** The old Project page listed only built features (`CT-0xx`); the 50 backlog rows (`CT-B…`) were not shown at all, so it looked complete. The new roadmap tab (CT-061) shows 47 planned and 7 in progress next to 60 done. Three spot checks of `verified` rows found overstatements: CT-005 hybrid search (no meaning-based search in the app), CT-016 Qdrant adapter (no test against a real Qdrant, store layer used only by `thematic.py`), CT-013 "multi-researcher" (no sign-in, no second user). Cause: `verified` was set when a module and its unit test passed. Recorded as CT-B65 (P1): re-check every `verified` row against "can a researcher do this in the running app?".
  - **Challenge accepted in part, rejected in part.** Sharing one personal subscription, also through a VM, is not a grey zone but a breach of the provider's terms; providers close such accounts, and an open-source project with named authors would carry the risk of a feature built to get around terms. The code already blocks this mode (`shared_personal_vm_seat`, CT-013), and this entry keeps it that way. Rejected: offering it quietly. Accepted: the owner's "only with a local model" as the default, extended (owner to confirm) by official API keys and team plans, whose terms allow several users of one organisation.
  - **Professional framing: share the context, not the seat.** A model keeps no memory, so "shared context" is server state (team conversation plus project) sent with each request; one local GPU answers in turn, so simultaneous questions queue visibly. Needs sign-in first (CT-B14), per-person access so the AI cannot pass one person's item to another, attribution per request, and evidence rules unchanged. Frontier quality stays available through each researcher's own subscription (editor hand-off, CT-018 / CT-040).
  - **Privacy conflict found:** TLP:RED must never leave `localhost`, but a shared lab server is not `localhost` for the others. Recommended: shared projects at most TLP:AMBER (lab scope, as CLAUDE.md §2.4 already defines it); rejected: redefining RED, which would weaken the anti-scooping promise.
  - **Team chat in the platform first, Slack / Discord later and narrow:** in-app chat on the same lab server, AI answers when addressed (cost, noise, and researchers think first), messages as plain text in the project. Slack and Discord are cloud services and a bot reading a whole workspace processes colleagues' messages without consent (GDPR), so the bridge reads only messages addressed to it in connected channels and sends only TLP:CLEAR content.
  - **Data source:** the ideas are a new Part II-b table in `UPDATED_GUIDE_AND_COMPARISON.md` (wish, what we build, what we do not build, features); an idea's progress is derived from its features, so it cannot drift from `FEATURES.md`. The guide-coverage parser now stops before Part II-b, so later ideas never count as guide items.
- **Status / Linked Files:** requirements [`TEAM_AI_REQUIREMENTS.md`](TEAM_AI_REQUIREMENTS.md); CT-B65 to CT-B68 `planned`; Project page tab "Additional ideas from Matthias" (`parse_guide_ideas()` in [`project_status.py`](../src/claimthinking/project_status.py), [`app.js`](../src/claimthinking/viz/ui/app.js), [`index.html`](../src/claimthinking/viz/ui/index.html)). Open owner decisions: API keys as a second backend; shared projects at most TLP:AMBER; one lab server or synchronised personal apps.

---

## 2026-12-06 — Owner decisions: team AI backends, privacy scope, one lab server; honest "Runs On"

- **Date:** 2026-12-06
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `owner-decision`, `team-ai`, `tlp`, `licensing`, `comparison-table`, `docker`, `cross-platform`
- **User Prompt / Core Idea:** The owner followed all recommendations: (1) official API keys and team plans are allowed next to local models for the shared team AI; (2) shared projects are at most TLP:AMBER; (3) one shared server per lab. And for the comparison table, after asking "isn't everything that runs in Docker automatically compatible with the other platforms?": split "Runs On" into operating systems and installation, with an honest cell for us.
- **Synthesis & Architectural Implications:**
  - **Docker is not "runs everywhere".** Images are Linux containers; on Mac and Windows they need Docker Desktop and run in a hidden Linux machine (and larger organisations may need a paid Docker Desktop licence). On a Mac a container cannot use the Apple graphics chip, so local AI inside Docker runs on the processor only, which matters for a local-AI-first product: on a Mac, native Ollama is the right path.
  - **Our own cell claimed more than we checked:** "Win, Mac, Linux, Docker" was shown as available while CT-014 (`built_local`) says only macOS was tested and the Docker image was never built. Now: Runs On "Mac (tested); Windows and Linux not tested yet", How to Install "pip from GitHub; Docker file not tested yet". Same pattern as CT-B65: a claim on a public page must not outrun the check behind it.
  - The comparison session (`opus-ct-b48`, working on §7) could not be reached; its branch had not touched the "Runs On" row, so the change was made on `feat/roadmap-and-guide-comparison`. Merging may still conflict if that session edits the row later.
- **Status / Linked Files:** [`TEAM_AI_REQUIREMENTS.md`](TEAM_AI_REQUIREMENTS.md) §7 decisions; CT-B66, CT-B67 notes; CT-014 gap; [`FEATURES.md`](FEATURES.md) §7 "Runs On" and "How to Install".

---

## 2026-12-13 — Mobile navigation without a wrapped toolbar

- **Date:** 2026-12-13
- **Active Model:** OpenAI ChatGPT
- **Topic / Tags:** `mobile`, `navigation`, `accessibility`, `public demo`
- **User Prompt / Core Idea:** Make Claimthinking’s menu usable on phones.
- **Synthesis / Architectural Implication:** Collapse workflow navigation and tools into one touch-friendly disclosure below 961 px. Reuse the same buttons so selection, text, history and deep links cannot drift between mobile and desktop. Keep the privacy indicator visible.
- **Status / Linked Files:** CT-069; [feature tracker](FEATURES.md) and [UI guidelines](UI_GUIDELINES.md). Production is unchanged pending explicit release.

---

## 2026-12-18 — From Document to Decision: PDF Anchors, AI Challenge, Offline Review Files, 6 Decide (CT-B99)

- **Date:** 2026-12-17 (request) / 2026-12-18 (built)
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `digital-experience`, `business-users`, `collaboration`, `privacy`, `pdf`, `decision`, `review`
- **User Prompt / Core Idea:** The owner (away, unattended session) asked that this use case be very good from a digital-experience view: a user uploads documents, formulates hypotheses about the whole document or a paragraph or page and sees that reference visually in the PDF; lets AI challenge the hypotheses or invites outside people to verify or comment on them or to add their own; and in the end can make good decisions or develop the knowledge work further. Target group: scientists and, explicitly, ordinary business decision-makers facing complex problems.
- **Synthesis / Architectural Implication:**
  - **Gaps found before building:** references to a page or paragraph were invisible in the PDF (only quotes were highlighted); marked PDF text could not start or link a hypothesis; there was no way to invite anyone (CT-B01/B04 planned, blocked on sign-in); *Challenge & Team* opened on developer tools ("Hybrid MCP Task Inbox", "Cost Guard"), which a business user cannot read; nothing turned the evidence into a decision.
  - **Serious trade-off: no review links into the app.** The app has no sign-in, and `CLAIMTHINKING_ALLOW_NETWORK=1` exposes every API, private items included. A guest link would require exactly that. Chosen instead: a **self-contained offline review file** (one HTML page, strict CSP, no requests) plus an **answer file** that is imported and quarantined. It works in all three ways to run the app, needs no accounts, and carries only what the researcher chose. Online links stay with CT-B14/CT-B01.
  - **Privacy follows AGENTS.md §2.4:** TLP:RED hypotheses, quotes and text from private documents never go into a review file; TLP:AMBER only by a decision recorded in the invitation for that named person. Exports never carry reviewer names, answers or decisions.
  - **AI proposes, code checks, the human decides** (as CT-050): AI challenges are AI synthesis with check notes, never evidence; reviewer answers are opinions in quarantine; accepted new hypotheses start `untested` and need a falsification condition.
  - **New step 6 Decide** (an information-architecture change the owner has not approved yet): ACH-style order, opinions beside but not inside the ranking, open points, decision records with a status snapshot that flags a decision when its ground changes, and a Markdown brief that separates verified evidence from opinions and AI synthesis.
  - **Found while testing:** the review file named the sender "admin" (the operating-system user); the invite dialog now asks for the name the reviewer will see. The design audit assumed the last workflow tab is *Challenge & Team*; it now expects *Decide*.
  - **Open:** online review links (CT-B14/CT-B01), a live-model run of the AI challenge, a business wording option ("assumption" for "hypothesis"), and whether *6 Decide* should stay a separate step.
- **Status / Linked Files:** CT-B99 and CT-B06 in [`FEATURES.md`](FEATURES.md); `src/claimthinking/reviews.py`, `src/claimthinking/viz/ui/review.html`, `src/claimthinking/viz/ui/{app.js,index.html,styles.css}`, `src/claimthinking/server.py`, `tests/test_reviews.py`, `.claude/skills/verify-ui/scripts/design_audit.mjs`, [`UI_GUIDELINES.md`](UI_GUIDELINES.md).

---

## 2026-12-20 — Two live models play the critic, and the index survives two jobs at once (CT-B99, CT-037)

- **Date:** 2026-12-20
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `ai-challenge`, `local-ai`, `measured`, `prompt-wording`, `search-index`, `ci`
- **User Prompt / Core Idea:** Test the AI challenge with a real local model (`qwen4:35b-a3b`), also with Muse Glimmer 1.5 on Ollama, and fix the search error found under Linux together with the CI.
- **Synthesis / Architectural Implication:**
  - **Measured local runs** (Ollama 0.40.25, Apple M4 Pro, 48 GB, models one after the other, seven demo hypotheses, two runs each): `qwen4:35b-a3b` (digest 8669a5d169d3) median 21 s, range 13–32 s; `muse-glimmer-1.5:latest` (digest 48d59e0e5f2d) median 64 s, range 45–93 s. All 28 answers had the required form and cited only linked findings. About 12–18 GB were swapped out, so both may be faster on a free machine.
  - **A question with two meanings.** The prompt asked "what would change my mind" and the app showed "What would change your mind". The models often answered as the critic and named what would *confirm* the hypothesis (H-004: four of four answers). The prompt now asks for one decisive test, with the result against the hypothesis first and the result for it second; all eight answers after the change did this. Hand-written test answers could not have shown it.
  - **Evidence must be one click away.** The strongest objection named findings only as plain text in 23 of 28 answers. Finding IDs in a challenge now open the quote.
  - **A disposable index still needs one writer at a time.** Two syncs on a new index could drop and fill tables at once (`UNIQUE constraint failed: embeddings.chunk_id`). Schema creation and each sync batch are now one write transaction, and fingerprints are read again inside it.
  - **A check that fails now and then was right.** `check_ui.mjs` failed on the Home animation in three of five runs and was first put down to load. The cause was a real one-frame jump to the previous scene (CT-B90): a frame's timestamp can lie just before the click. Fixed, with a check that does not depend on timing.
  - **CI did not run on `main`**, only on pull requests and feature branches; it does now.
  - **Open:** `retrieve_for_question` hides any search error, so the assistant would answer without sources and not say so. On the fictional business demo both models object that the evidence is fictional, which is correct but weakens the demo.
- **Status / Linked Files:** CT-B99, CT-037 in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{reviews.py,search.py}`, `src/claimthinking/viz/ui/app.js`, `tests/{test_reviews.py,test_search_and_graph.py}`, `.github/workflows/ci.yml`.

## 2026-12-20 — Can the sources be trusted: failed searches are shown, PDF paragraphs are exact (CT-B61)

- **Date:** 2026-12-20
- **Active Model:** Claude Opus 5.5
- **Topic / Tags:** `assistant`, `provenance`, `pdf`, `paragraphs`, `two-column`, `measured`, `pypdfium2`
- **User Prompt / Core Idea:** Do the two open points that decide whether a source can be trusted: the assistant that answers without its sources and does not say so, and paragraph-exact text from PDFs.
- **Synthesis / Architectural Implication:**
  - **"Could not look" is not "found nothing".** When the document search fails, the assistant still answers, but the model is told, the notice stands above the answer with the reason and *Ask again*, and it is stored with the chat, so it is still there after a reload. A damaged search index is built again from the documents; a locked one is never deleted. When the model itself gives no answer, the reason is named (not running, not installed, too slow) instead of a general tip.
  - **Present in the page is not visible.** The first version passed every check for the notice and still scrolled it out of sight in the small chat box. Only the screenshot showed it. The check now asks whether the notice is inside the visible part.
  - **A page was one paragraph.** `pypdf` gives no gaps between paragraphs, so every uploaded PDF page counted as one paragraph and a hypothesis could in fact only point at a page. The demo hid this, because its text was written by hand with paragraphs.
  - **Positions instead of drawing order.** A PDF may draw its text in any order. Columns are found by the gap that most lines respect; a page number printed in that gap, a table inside a column and a repeated table header each broke an earlier version and now have a test or a measured case.
  - **Why paragraphs are not joined across columns:** the box in the PDF would cover both columns. A paragraph that goes on counts as two, as at a page break.
  - **Old documents stay as they are.** Reading them again would move paragraph numbers and could break quotes that were checked against the old text.
  - **A sleeping computer looks like a hanging program.** Two browser checks seemed stuck; the power log showed idle sleep. Long checks now run under `caffeinate -i`.
- **Status / Linked Files:** CT-B61, CT-B60 in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{pdf_layout.py,dms.py,corpus.py,server.py,sessions.py,uploads.py}`, `src/claimthinking/viz/ui/{app.js,styles.css}`, `tests/{test_pdf_layout.py,test_assistant_sources.py}`.

---

## 2026-12-22 — The example project is guarded in both directions, and checks bring their own server (CT-B53, CT-B49)

- **Date:** 2026-12-22
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `privacy`, `example-project`, `verify-ui`, `parallel-sessions`, `mobile`
- **User Prompt / Core Idea:** Take on the work packages an agent can finish alone. Chosen by impact and by needing no owner decision: first the P1 rows on private uploads (CT-B53) and on checks that test the wrong server (CT-B49), because every later check depends on them.
- **Synthesis / Architectural Implication:**
  - **A second way out nobody had listed.** `claimthinking init --with-demo` copied the example folder as it was, with uploads, chats and indices. A rule in a skill file did not stop agents from copying it either; now there is one function that copies it, and the script, the CLI and the browser checks use it.
  - **Confirm, not forbid** (informed choice, AGENTS.md section 2.4): an upload into the example is possible after a clear question. The server refuses without the answer, so a page opened before a restart cannot skip it; the browser sends "confirmed" only when it really asked.
  - **Any program folder counts, not only the running one.** With several worktrees, the app of one can open the example of another.
  - **A check that starts its own server can be split.** One run used to be one long chain on one server; 17 independent parts now run side by side. Splitting showed one check that silently relied on a node an earlier check had selected.
  - **Found on the way:** at 390 px, *Collect & Read* and *Hypotheses* were wider than the screen. Labels for screen readers inside wide tables were positioned against the page instead of the table's scroll box. No check looked at these views on a phone.
- **Status / Linked Files:** CT-B53, CT-B49 `verified` in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{example_project.py,cli.py,server.py}`, `src/claimthinking/viz/ui/{app.js,index.html,styles.css}`, `scripts/demo_vault_copy.py`, `.claude/skills/verify-ui/`, `tests/test_example_project.py`.

---

## 2026-12-22 — "Nothing found" has to be possible: search by meaning, and small words stop counting (CT-B60)

- **Date:** 2026-12-22
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `search`, `local-ai`, `embeddings`, `measured`, `honest-counting`, `privacy`
- **User Prompt / Core Idea:** Take on the work packages an agent can finish alone. CT-B60 is named in the tracker as the biggest lever for working offline with AI.
- **Synthesis / Architectural Implication:**
  - **The evidence threshold did nothing.** Before the change, "What is the capital of France?" returned eight passages with a best score of 0.72 on the exoplanet project, more than most real questions. A word-counting vector gives every text some similarity, and "what is the of" counted as words of the question.
  - **The existing model adapter had never worked on a real page.** It failed for every text longer than 128 tokens, and its only live check was the word "test". A check with a toy input proves the connection, not the feature.
  - **Cut the page, do not truncate it.** The model reads about 400 characters, so a vector for a page would have described its first lines. A short rest at the end of a page is widened backwards: a passage of a few words was "found" for a question about furniture.
  - **Two halves that do not need each other.** Words are always complete, also without AI. Vectors are kept while Ollama is off. Before, a change of embedder would have indexed everything again, inside a write lock.
  - **One supported model.** The limit between "found" and "not found" is a measurement for one model, not a constant. Another model needs its own measurement first.
  - **Rejected:** falling back to words without a word about it; asking an Ollama on another computer (its texts may be private); loading a large chat model for every search (left open as the second look).
  - **Limits, honestly:** two of twelve fitting questions were still missed ("Wie viel Geld wurde gespart?"), and two of 24 unrelated searches still had a hit ("Mietpreisbremse Berlin" in the business project).
- **Status / Linked Files:** CT-B60 `in_progress` in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{meaning.py,search.py,corpus.py,server.py,cli.py,mcp_server.py,thematic.py,digests.py}`, `src/claimthinking/viz/ui/{app.js,index.html}`, `tests/{test_search_by_meaning.py,demo_vault.py}`.

---

## 2026-12-22 — Open questions: the evidence itself says where a hypothesis is missing (CT-B40)

- **Date:** 2026-12-22
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `hypotheses`, `literature-based-discovery`, `deterministic`, `no-ai`, `combine`
- **User Prompt / Core Idea:** Go on with the next package. CT-B40 answers the owner's hypothesis of 2026-12-06: researchers most need to work with their knowledge so that new hypotheses can be derived from it.
- **Synthesis / Architectural Implication:**
  - **The plan would have shown an empty list.** It built triangles over concepts, but no part of the app creates a concept file. The rule now uses what every project has: quotes that were found word for word.
  - **Phrases, not words.** On the demo projects, single shared words were mostly noise ("sigma", "percent", "reveals"); two topic words side by side ("transit depth", "vendor selection") were not. Long capitalized words cover German compound nouns.
  - **Say what is already answered.** H-001 has quotes on both sides, but so does H-101, and there H-103 already accounts for them. Without that check the list would ask questions the researcher has solved. Answered questions stay visible with the reason, so the rule can be followed.
  - **Finding and wording are separate.** The finder only hands its basis to Combine, which already checks AI proposals and records decisions. There is no second way for an AI text to become a hypothesis.
  - **Setting aside belongs to the evidence, not to the title.** The id of a question follows from its quotes, so new evidence brings it back.
  - **A flaky check was a wrong check.** One of 18 browser parts failed on a page nobody had touched. Its screenshot showed the page of another part: both had drawn the same random debugging port, so one had tested the other's browser (a fault of CT-B49, which made the parts run side by side). It could as well have passed for the wrong page. Chrome now picks the port itself and the script reads it from its own profile.
  - **Neutral cards.** Violet marks AI proposals; these questions come from code.
  - **Rejected:** ranking by a score (there is no measurement to base one on); showing a phrase that occurs in more than six quotes (it is the topic of the project; it is named, not offered).
- **Status / Linked Files:** CT-B40 `verified` in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{open_questions.py,server.py}`, `src/claimthinking/viz/ui/{app.js,index.html,styles.css}`, `tests/test_open_questions.py`, `.claude/skills/verify-ui/scripts/{check_ui.mjs,run_all.mjs}`.

---

## 2026-12-22 — Product goal: a tool for decisions and scientific hypothesis tests, with privacy as the top topic

- **Date:** 2026-12-22
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `vision`, `positioning`, `privacy`, `digital-sovereignty`, `model-choice`, `decisions`, `hypothesis-tests`
- **User Prompt / Core Idea:** Claimthinking is a tool for making decisions and for testing scientific hypotheses. Privacy is the top topic, in the context of digital sovereignty and as a clear distinction from large LLMs. Practical tools belong to it, such as a flexible choice of LLMs, above all local ones.
- **Synthesis / Architectural Implication:**
  - **Two uses, one method.** Decisions and hypothesis tests both need checked quotes, counter-evidence, competing explanations and a record of why. New features should serve both.
  - **Privacy has to be true before it is said.** A privacy promise is worth what the least careful path in the code does. The audit of the same day found paths without a check (next entry), so closing them comes before wording.
  - **Choosing a model is part of sovereignty, not a comfort feature.** It gives CT-B22 (other AI providers), CT-B84 (choose the place of processing) and CT-B54 (always visible status) a common purpose. Their priority and order are the owner's decision and are open.
- **Status / Linked Files:** goal set by the owner; [`FEATURES.md`](FEATURES.md) CT-B22, CT-B54, CT-B84; [`PROCESSING_PLACE.md`](PROCESSING_PLACE.md).

---

## 2026-12-22 — "Local" is a property of the computation, not of the address (CT-070)

- **Date:** 2026-12-22
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `privacy`, `tlp`, `ollama`, `security`, `tests`, `mcp`
- **User Prompt / Core Idea:** When the AI address points to another computer, some features send project text without a privacy check, and the others use three different rules. Reproduce it first, then lead every call with project content through one check, with a test that fails when a new call goes around it.
- **Synthesis / Architectural Implication:**
  - **The check sits in the transport, not in the features.** Each feature had been trusted to remember it, and two did not. Now text without a privacy level is not sent at all, so forgetting is an error and not a leak.
  - **The strictest of the three rules won:** only public items leave this computer. AGENTS.md allows `TLP:AMBER` on approved lab servers with explicit approval, but nothing can record an approval yet (CT-B84). The cost: whoever uses an Ollama on another computer loses AI for lab and collaborator items until then.
  - **An address on this computer proves nothing.** Ollama forwards the text of its cloud models to its own servers while the address stays `localhost`. The app asks Ollama about the model before it sends text, and sends nothing if there is no answer. Proxies and redirects are switched off for local calls.
  - **The label of one item is not the level of the prompt.** A public page was sent together with the titles of private hypotheses; a quote marked public could come from a private document; a chat kept what a deleted private document had said.
  - **A typing mistake made a document public.** `TLP:REDD` was read as the default, `TLP:CLEAR`. It now counts as private. A file without any label still counts as public: changing that would hide items from exports in existing projects, so it is left to the owner.
  - **Rejected:** a check in every endpoint (the same mistake again); recognizing cloud models by name only (a copy can have any name).
  - **Not solved here:** the MCP server hands private text to any connected AI program (CT-B101, reproduced; closed on 2026-12-24). An SSH tunnel to another computer looks local and cannot be recognized.
- **Status / Linked Files:** CT-070 in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{privacy.py,ollama_http.py}`, `tests/test_privacy_gate.py`, [`tlp-guard`](../.claude/skills/tlp-guard/SKILL.md).

---

## 2026-12-23 — An AI answer is complete, asked for once more, or unusable (CT-B100)

- **Date:** 2026-12-23
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `local-ai`, `privacy`, `structured-output`, `no-silent-failure`
- **User Prompt / Core Idea:** Harden how every product reads JSON from a language model: robust reading, strict checks, at most one retry with the concrete error, everything logged.
- **Synthesis / Architectural Implication:**
  - **A cut-off list looked like a short list.** The old readers returned nothing, or a fragment, without saying why. The length limit that Ollama reports (`done_reason`) was never read.
  - **Nothing is repaired.** Closing a bracket turns half an answer into a whole one. A second attempt costs seconds on a local model; a wrong quote costs trust.
  - **The retry stands behind the privacy check, not beside it.** `ask_model_json` calls `ask_model` for each attempt, so there is no second way out of the computer.
  - **Found on the way:** two features called Ollama directly and skipped the privacy check. The prompt for claim proposals also names all hypotheses, so the strictest level of the project decides, not only that of the paper. A test now counts direct calls.
  - **Rejected:** a third attempt; logging the unusable answer (it can hold unpublished text); keeping the parts that happened to be readable.
- **Status / Linked Files:** CT-B100 `verified` in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{ai_providers.py,synthesis.py,reviews.py,thematic.py,server.py}`, `tests/{test_ai_answers.py,test_synthesis.py}`.

---

## 2026-12-24 — A connected AI program gets a view of the project, not the project (CT-B101)

- **Date:** 2026-12-24
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `privacy`, `mcp`, `tlp`, `informed-choice`, `digital-sovereignty`
- **User Prompt / Core Idea:** The owner chose option A: over MCP only public items by default, with the number of items left out, and private items only after a recorded decision per connection that can be withdrawn. Order: this first, then the package on model choice and the visible data path.
- **Synthesis / Architectural Implication:**
  - **Filter the project, not the answers.** Fifteen tools, several resources and two prompts would each need a filter, and the next tool would forget it. The server now builds everything from a copy without the private items. A test calls all of them.
  - **A partial view must say so.** Without private counter-evidence a ranking of hypotheses can turn around. An AI that does not know this would report the wrong winner with confidence, so the notice comes with every answer, also with "unknown hypothesis".
  - **The researcher's own data stays whole.** Syncing the shared search index with the restricted view would have thrown private pages out of the researcher's search, and storing the partial document links would have replaced the full ones. Both were caught before they were built in.
  - **A name is not proof.** MCP programs introduce themselves. The rule prevents handing out private text by accident; it is not a lock against a program that can read the files itself. The Settings page says so.
  - **Rejected:** a start option without a record (nobody remembers a flag); a warning only; one switch for all programs.
- **Status / Linked Files:** CT-B101 in [`FEATURES.md`](FEATURES.md); `src/claimthinking/{mcp_access.py,mcp_server.py,inbox.py,corpus.py,thematic.py,server.py,cli.py}`, `src/claimthinking/viz/ui/{app.js,index.html}`, `tests/test_mcp_access.py`.
- **Decided by the owner (2026-12-24):** option A, CT-B102 first and then the package CT-B22, CT-B84 and CT-B54; the go for both.


---

## 2026-12-24 — What the line shows is what sends (CT-B102, CT-B22, CT-B84, CT-B54)

- **Date:** 2026-12-24
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `privacy`, `digital-sovereignty`, `tlp`, `cloud-ai`, `openai-format`, `informed-choice`
- **User Prompt / Core Idea:** Choose the model freely and always see the way of the data: this computer, an own server or institute, a named cloud service. The destination is shown before every send, display and sending use the same function, and what is unknown never counts as safe. `TLP:RED` leaves only after a recorded decision that can be withdrawn. First, an item without a label must count as private.
- **Synthesis / Architectural Implication:**
  - **Same function is not enough; the page can be old.** Somebody chooses another place in a second window, and the first page still says "Everything on this computer". So the page sends back a short sign for what it had shown, and the server sends nothing if the text would go elsewhere now.
  - **A decision is about terms, not about a name.** It is bound to address, model, operator, country and the answers on storing and training. If one of them changes, it ends by itself.
  - **The widest choice is not preselected.** After a refusal the dialog says what the question needs, but starts at "Public items only". One click must not release everything.
  - **A program on this computer is not proof.** Another AI program at `localhost` may pass text on. It is shown as "Not checked", not as green.
  - **A cluster is another computer.** `local_ollama_cluster` was described as safe for private items. It is not; the code, the README and the test said the opposite of the rule.
  - **Leaving out the items is not enough.** The shared page dropped private items and still held the tasks and notes about them.
  - **The check itself must not do what it checks for.** A faulty first run of the new browser check asked the real local model. The check now refuses to ask unless the line names the service it plays, and has its own settings folder.
  - **Rejected:** a decision per question (people click it away); keys in the project folder (they would travel with a synced or shared project); switching to another place by itself when the local AI is off.
- **Status / Linked Files:** CT-B54 and CT-B102 `verified`, CT-B22 and CT-B84 `in_progress` in [`FEATURES.md`](FEATURES.md); limits in [`PROCESSING_PLACE.md`](PROCESSING_PLACE.md); `src/claimthinking/{places.py,place_http.py,processing_place.py,labels.py}`, `tests/{test_places.py,test_offline.py,test_missing_label.py}`.
- **Decided by the owner (2026-12-24):** merge into `main`. Not deployed.
- **Open for the owner:**
  - A try with a real service (for example the institute's), with public items only. Then CT-B84 can be `verified`.
- **Open work, in the order proposed (impact for researchers first):**
  1. CT-B65 (P1): re-check every `verified` feature in the running app, end to end. It decides which of the other rows can be trusted.
  2. CT-B60 (P1): the local second look at the best hits, and a measurement on a real library instead of two small demo projects.
  3. CT-B22 (P1): spending limit and usage counter before anybody uses a paid key in daily work. Personal keys and the administrator role wait for sign-in (CT-B14).
  4. CT-B40: try the AI wording of *Open questions* with a live local model, and the number of useful questions on a real library.
  5. The browser checks wait fixed times (`sleep`) at many places. On 2026-12-24 different parts failed from run to run while other programs kept the computer at a load of about 50 on 14 cores. Wait for the expected state instead of a time; until then run them on a quiet computer.
  6. The narrative on Home is due for its refresh (AGENTS.md §5.6): 57 commits since the anchor in `FEATURES.md`, the limit is 20.


---

## 2026-12-25 — Positioning vs. Voyager / Discovery and expanding into rational DACH Decision Intelligence (CT-B103..CT-B115)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `strategy`, `positioning`, `decision-intelligence`, `dach`, `bjr`, `bvergg`, `peacethinking`, `game-theory`, `mcda`, `mistral-discovery`, `openai-voyager`
- **User Prompt / Core Idea:** Evaluate Claimthinking's justification against "Mistral Voyager"-style tools, carve out a real scientific niche, and explicitly include complex rational business and personal decisions — specifically addressing decisions swept under the rug, self-interested executive opacity, and staff weakening — analyzed from four lenses (psychologist, game theorist, strategic power politician, executive board). Reuse rational Peacethinking modules where appropriate, allow bidirectional case migration between Claimthinking and Peacethinking, and target Austria / DACH / EU first.
- **Synthesis / Architectural Implication:**
  - **Frontier landscape clarification:** No AI tool named "Mistral Voyager" exists (tanker ship). The Dec 2026 announcements are **OpenAI Voyager** (2026-12-21, invite-only gated preview of GPT-Ada) and **Mistral Discovery** (2026-12-22, open-science Bell-Labs-style unit releasing open benchmarks and locally runnable Mistral 5 Flash/Nano), alongside **Mistral Vibe** (rebranded *Le Chat* assistant/agent workspace). Simply running local AI is no longer a moat; Claimthinking's durable layer is deterministic quote/number verification, falsification-first ACH, and per-item TLP governance *above* interchangeable models.
  - **Ecosystem split (Claimthinking vs. Peacethinking):** Commercially Claimthinking is the rational, non-threatening entry product; architecturally it is an intersection, not a strict subset. Pure math/decision engines already built in `peacethinking.ai/app/lib/math/` (`mcda`, `gameTheory`, `socialChoice`, `fairness`, `fairDivision`, `bayesian`, `calibration`, `timeSeries`, `survival`) and `app/lib/financial-model/` will be ported via **shared language-neutral JSON test fixtures** (no blind copy-paste drift). Emotional/manipulation modules stay strictly in Peacethinking. Cases move both ways via a TLP-guarded `ct-pt-case-v1` schema (`CT-B111`).
  - **Anti-politics & DACH buying triggers:** Four-role analysis yields concrete mechanism-design features: timestamped **criteria/weight lock** (anti-HiPPO), **Decision Debt timer** + mandatory deferral/`override_reason` (anti-"under-the-rug"), tamper-evident **Dissenting Opinions** (§ 84 Abs. 2 AktG), **Stakeholder Payoff/Veto Matrix**, and **Brier-score calibration**. Commercial wedges in Austria/DACH/EU: BJR documentation support (AT § 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG; DE § 93 AktG), EU AI Act Art. 50 provenance (enforced since 2026-08-02), Austrian BVergG 2026 best-bidder traceability (effective 2026-03-01), and works-council-friendly local/on-prem execution.
  - **One design, three lenses:** Instead of splitting into separate apps, projects get a Domain Lens (`research` | `business` | `personal`) over the existing 6-step workflow and `UI_GUIDELINES.md`, paired with a future DE (AT/DE/CH) / EN UI language pack (`CT-B113`).
  - **Rejected:** Building a separate business app; copying Peacethinking TypeScript code without shared JSON fixtures; positioning Claimthinking as "anti-boss software" (fails corporate adoption — position as BJR shield upwards and evidence filter downwards); claiming legal compliance instead of documentation support.
- **Status / Linked Files:** `planned` — [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md), [`POSITIONING_AND_INTEGRATIONS.md`](POSITIONING_AND_INTEGRATIONS.md) (§2a, §2b, §3), `CT-B103..CT-B115` in [`FEATURES.md`](FEATURES.md) §6.
- **Next step:** Execute Phase 1 incrementally (`CT-B103` lenses & Austrian BJR demo, `CT-B104` MCDA + lock + sensitivity, `CT-B105` evidence-linked CBA/KNR, `CT-B106` BJR decision dossier, `CT-B107` Decision Debt tracker).

---

## 2026-12-25 — Shared-fixture MCDA engine and tamper-evident criteria lock (CT-B104)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `mcda`, `topsis`, `pareto`, `sensitivity`, `criteria-lock`, `shared-fixtures`, `peacethinking`, `decision-intelligence`
- **User Prompt / Core Idea:** Proceed step by step with Phase 1 of [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md), starting with `CT-B104`.
- **Synthesis / Architectural Implication:**
  - **Bit-exact cross-repo parity via JSON fixtures:** Generated `tests/fixtures/mcda_shared_v1.json` directly from `peacethinking.ai/app/lib/math/mcda.ts` (7 canonical cases across TOPSIS, Pareto, sensitivity grid, and ELECTRE concordance/discordance) and matched JS `Math.round(x * 1000) / 1000` (`math.floor(x * 1000 + 0.5) / 1000`) in pure stdlib Python. No Peacethinking files were edited.
  - **Anti-manipulation by design:** Once locked, `mcda_store.py` hashes canonical criterion IDs, names, weights, and directions (SHA-256). Updating option scores stays frictionless while locked, whereas changing any criterion or weight requires a non-empty `change_reason` and appends a permanent diff to `weight_history`.
  - **What-if previews never mutate disk:** `/api/mcda/simulate` evaluates temporary weights read-only so researchers and executives can probe tipping points without silently drifting saved weights.
  - **Privacy & MCP isolation:** Stored under `<space>/reviews/mcda/MCDA-001.md`; missing/invalid TLP defaults to `TLP:RED`, static exports return `[]`, and restricted MCP views never read `reviews/`.
  - **Screenshot note:** On the static demo `audit-decide.png`, the bottom-right floating `Ask AI demo` pill overlaps the `Local only` badge of the new MCDA card header (same class of floating-button overlap as `CT-B51`). Left as a tracked gap rather than expanding scope outside `CT-B104`.
- **Status / Linked Files:** `verified` — `src/claimthinking/decision_models/{__init__.py,mcda.py,mcda_store.py}`, `tests/fixtures/mcda_shared_v1.json`, `tests/test_mcda.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/{index.html,app.js,styles.css}`.

---

## 2026-12-25 — Evidence-linked Cost-Benefit Analysis (CBA / KNR) with Tornado & Monte-Carlo (CT-B105)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `cba`, `knr`, `npv`, `irr`, `tco`, `tornado`, `monte-carlo`, `evidence`, `decision-intelligence`
- **User Prompt / Core Idea:** Continue Phase 1 of [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md) with `CT-B105`.
- **Synthesis / Architectural Implication:**
  - **Strict separation of money vs. non-monetary value:** Monetary cashflows (TCO, NPV, BCR, IRR, payback, `[low, base, high]` bounds) stay in `cba.py`; non-monetary criteria stay in MCDA (`mcda.py`). When linked, both sit side-by-side in a 2D Pareto table without inventing fake euro values for compliance or resilience.
  - **Real quote check caught a model-field nuance:** `claim.verification` is a `QuoteVerificationResult` object (`.status == VerificationStatus.VERIFIED`), not the enum itself. Caught immediately by testing against `examples/exoplanet_vault`.
  - **Reproducible uncertainty:** Triangular Monte-Carlo stores its `mc_seed` so boards and auditors get identical P10/P50/P90/prob-positive figures on every reload.
  - **Word-budget discipline:** Adding two cards to `6 Decide` pushed above-the-fold words to 167 (> 150) on `check_ui-home`. Tightening both empty-state prompts restored `20 of 20` passing browser parts.
- **Status / Linked Files:** `verified` — `src/claimthinking/decision_models/{cba.py,cba_store.py,__init__.py}`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/{index.html,app.js,styles.css}`, `tests/test_cba.py`.

---

## 2026-12-25 — BJR documentation linter, tamper-evident dissenting opinions & Decision Debt (CT-B106, CT-B107)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `bjr`, `governance`, `dissenting-opinions`, `decision-debt`, `eu-ai-act`, `sha256`, `austria`, `dach`
- **User Prompt / Core Idea:** Continue Phase 1 of [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md) by implementing `CT-B106` and `CT-B107`.
- **Synthesis / Architectural Implication:**
  - **Immutable objections, accountable overrides:** Dissenting opinions receive a canonical `objection_sha256` at creation. Overriding them never alters the original objection text or hash and fails with HTTP 400 unless a non-empty `override_reason` is recorded.
  - **Making delay visible, not impossible:** Open decisions (`DEBT-xxx`) track owner, due date, and weekly delay cost. Deferring is allowed only with a recorded reason appended permanently to `deferral_history`.
  - **Zero-network, print-ready dossier:** `GET /api/governance/dossier` returns a standalone HTML5 snapshot under `default-src 'none'; style-src 'unsafe-inline';` with `X-Claimthinking-Dossier-SHA256`, keeping verified evidence strictly separated from AI synthesis, recording EU AI Act Art. 50 provenance, and carrying an explicit non-legal-advice disclaimer.
  - **Parallel browser-check note:** Running `run_all.mjs` alongside the full Python suite caused one known CPU-load timing flake in `check_ui-questions`; running `check_ui.mjs --part questions` on its own passed with zero errors.
- **Status / Linked Files:** `verified` — `src/claimthinking/decision_models/governance.py`, `src/claimthinking/reviews.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/{index.html,app.js,styles.css}`, `tests/test_governance.py`.

---

## 2026-12-25 — Domain Lenses, 5 templates & fictional Austrian BJR demo space complete Phase 1 (CT-B103)

- **Date:** 2026-12-25
- **Active Model:** Gemini Neon
- **Topic / Tags:** `lenses`, `templates`, `business`, `bjr`, `austria`, `demo-vault`, `phase-1-complete`
- **User Prompt / Core Idea:** Complete Phase 1 of [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md) with `CT-B103`.
- **Synthesis / Architectural Implication:**
  - **One engine, three lenses:** Rather than splitting research and business into separate apps, every project carries `lens` (`research` | `business` | `personal`) in `space.json`, relabelling the 6 workflow steps while keeping quote verification, math engines, and TLP privacy identical.
  - **Authentic fictional BJR demo:** `examples/exoplanet_vault/spaces/austria-bjr-erp` was seeded through the real Python engines (`save_mcda_matrix`, `lock_mcda_criteria`, `save_cba_analysis`, `record_dissent`, `resolve_dissent`, `save_decision_debt`, `record_decision`) so every SHA-256 hash and quote check is genuine: 4/4 quotes verified, linter 0 issues, `MCDA-001` locked, `CBA-001` 100% verified quote share, `DIS-001` integrity OK, and **7/7 BJR checks ready**.
  - **Full verification without CPU contention:** Running the Python suite (`415 OK`) and `verify-ui` (`20/20 passed`) sequentially eliminated the parallel timing flake seen earlier in `check_ui-questions`.
- **Status / Linked Files:** `verified` — `src/claimthinking/{spaces.py,server.py}`, `src/claimthinking/viz/ui/app.js`, `examples/exoplanet_vault/spaces/austria-bjr-erp/`, `tests/{demo_vault.py,test_lenses_and_bjr_demo.py}`. **Phase 1 (`CT-B103..CT-B107`) complete.**

---

## 2026-12-25 — A business view on Home, and what to share with Peacethinking (CT-B119)

- **Date:** 2026-12-25
- **Active Model:** Claude Opus 5.6
- **Topic / Tags:** `business`, `home`, `plain-language`, `german`, `peacethinking`, `shared-methods`
- **User Prompt / Core Idea:** The page still looks very nerdy and lacks a business view. Could the two products share code, because they could share the method toolkits, with Peacethinking as the superset?
- **Synthesis / Architectural Implication:**
  - **Two readers, two stories, one engine:** A lens that renames six tabs does not make a business view. Home now tells executives about one decision (facts, options, worst case, objections, record) and leaves method names to the explanations.
  - **Words are data:** One word list per project type and one for German, applied to complete texts only. A quote is never reworded, even when it equals a menu word.
  - **Share the method toolkit, not the engine:** Definitions, rules, texts and test cases can live in one module that both products read, with Peacethinking adding the psychological methods on top. The calculations stay small and separate (Python offline here, TypeScript there) and must pass the same test cases. Sharing running code would make Claimthinking need Node or a server, against working offline.
  - **Found on the way:** The shared test cases (`tests/fixtures/*_shared_v1.json`) and the case format `ct-pt-case-v1` are used only by Claimthinking so far. Parity with Peacethinking is therefore not checked automatically.
- **Status / Linked Files:** `verified` — `src/claimthinking/i18n_strings.py`, `src/claimthinking/viz/ui/`, `tests/test_business_home.py`, `docs/CLAIMTHINKING_VS_PEACETHINKING.md`, `docs/METHOD_TOOLKIT_PLAN.md`.
