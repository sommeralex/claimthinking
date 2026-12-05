# Claimthinking — Feature Progress Tracker (Grouped by Thematic Area)

> Single source of truth for major capabilities, thematic grouping, implementation status, module locations, and verification evidence. Updated continuously per [`AGENTS.md`](../AGENTS.md).
>
> **Status Legend:** `planned` · `in_progress` · `built_local` · `verified` · `released`
>
> <!-- home-narrative-sync: f13c9f5 2026-12-05 -->

---

### 1. Governance, Research Guide & Alignment

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-001** | Agent Rules, English Documentation Standard, Idea Log & Feature Tracker | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `docs/IDEA_LOG.md`, `docs/FEATURES.md` | `verified` | Rules synchronized identically across all agent entrypoints. |
| **CT-002** | Complete English Translation of `paper-bibliothek.pdf` (All 20 Pages) | `docs/source-guide/research-system-guide.en.md` | `verified` | Full faithful translation of Sections 1–11, glossary, 23 questions, starter prompt, and appendix. |
| **CT-003** | Proposal Gap Review (Matthias / PDF vs. Core Hypothesis), DMS Spec & Market Differentiation | `docs/PROPOSAL_REVIEW_AND_STRATEGY.md` | `verified` | Evaluates PDF alignment, TLP anti-scooping model, €100/mo shared pool economics, competitor matrix, and `*thinking` bridges. |
| **CT-022** | Thematic Feature Grouping, Original PDF Coverage Tracker & Updated English PDF Brief | `docs/UPDATED_GUIDE_AND_COMPARISON.md`, `docs/assets/claimthinking-updated-guide-en.pdf`, `scripts/build_english_guide_pdf.py`, `src/claimthinking/project_status.py` | `verified` | Parses thematic categories, Matthias/Alexander alignment, PDF coverage gaps, and builds the shareable English PDF edition. |

---

### 2. Epistemic Verification, Knowledge Graph & Linting

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-006** | Epistemic Knowledge Graph, Toulmin Model, Popper Falsification & Heuer ACH Matrix | `src/claimthinking/graph.py` | `verified` | Obsidian-compatible Markdown/YAML vault, neighborhood & chronology queries, ACH ranking by fewest contradictions. |
| **CT-007** | Deterministic Knowledge Linter (SHACL Graph Rules, SI Units & Uncertainties, Numeric Contradiction Solver, TLP Firewall) | `src/claimthinking/linter.py`, `src/claimthinking/units.py` | `verified` | Catches quote tampering, missing falsification, untested echo risks, SI dimension clashes, interval contradictions, and TLP leaks. |
| **CT-012** | Exoplanet Research Demo Vault & Automated Test Suite | `examples/exoplanet_vault/`, `tests/` | `verified` | Deterministic unit & integration tests passing (35/35 checks). |
| **CT-029** | Editable Hypotheses & Deterministic Consequence Graph Engine | `src/claimthinking/hypotheses_mgr.py`, `src/claimthinking/models.py`, `src/claimthinking/graph.py` | `verified` | In-UI Markdown hypothesis CRUD (`depends_on`, `conflicts_with`), Before/After ACH delta simulation, ripple invalidation checks, and centered SVG Consequence Graph. |

---

### 3. Document Management, Search & Hybrid Storage

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-004** | DMS Vault & Ingestion Engine (ISO 15489 / OAIS / Dublin Core / BibTeX / CSL-JSON / RIS / Zotero RO / LaTeX / PDF / Mojibake Repair / TLP) | `src/claimthinking/dms.py`, `src/claimthinking/connectors/literature.py` | `verified` | Tested via `test_dms_and_verifier.py` (ingestion, audit log, BibTeX/CSL-JSON/RIS, Zotero read-only snapshot). |
| **CT-005** | Hybrid Search & Deterministic Verbatim Quote Verifier | `src/claimthinking/search.py`, `src/claimthinking/verifier.py` | `verified` | SQLite FTS5 + pluggable embeddings + line-break/hyphenation-aware verbatim proof + zero-hit refusal tested. |
| **CT-016** | Pluggable Vector DB & NoSQL Document Store Layer | `src/claimthinking/stores.py`, `docker-compose.yml` | `verified` | `SQLiteVectorStore` + `JsonFileNoSQLStore` active locally; pluggable `QdrantVectorStore` REST adapter + Docker Qdrant profile included. |
| **CT-017** | GUI Multi-Document Upload, Candidate Approval & Thematic Auto-Linking | `src/claimthinking/thematic.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Multi-file `.pdf`/`.tex`/`.md`/`.txt`/`.bib` batch upload, thematic cross-document linking, and claim approval verified via HTTP tests. |
| **CT-030** | Isolated Project Spaces & Non-Destructive Cross-Project Bridge Instances | `src/claimthinking/spaces.py`, `src/claimthinking/server.py` | `verified` | Scopes hypotheses/papers strictly per Project Space while enabling read-only linked Cross-Project Bridge synthesis instances (filtering `TLP:RED` automatically when shareable) without mutating source spaces. |

---

### 4. Local & Frontier AI, Benchmarks & Privacy Firewall

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-009** | Modular MCP Server (JSON-RPC 2.0 over stdio: Tools, Resources, Prompts) | `src/claimthinking/mcp_server.py` | `verified` | Verified via unit tests + full `claimthinking mcp` subprocess JSON-RPC roundtrip (`test_end_to_end_cli.py`). |
| **CT-010** | Local vs. Frontier/Edge Epistemic Benchmark Suite, Agent Traffic Light & Shared Lab Economics | `src/claimthinking/benchmark.py`, `src/claimthinking/agents.py` | `verified` | Unit/grader tests pass + live Ollama `qwen4:35b-a3b` (4/6 baseline & 5/6 local live) vs. live Frontier `Gemini 4 Hydrogen` (6/6, 0.95). |
| **CT-011** | Optional Peacethinking & Quotethinking API Connectors | `src/claimthinking/connectors/peacethinking.py`, `src/claimthinking/connectors/quotethinking.py` | `verified` | TLP privacy gate (`TLP:RED`/`AMBER` blocked outbound) verified in `test_agents_mcp_and_server.py`. |
| **CT-018** | Hybrid Subscription-Native MCP Task Inbox (`list_pending_tasks` / `submit_task_result`) | `src/claimthinking/inbox.py`, `src/claimthinking/mcp_server.py`, `src/claimthinking/viz/ui/` | `verified` | Allows users to dispatch GUI tasks to their own active Claude Code/Antigravity/Cursor subscription session via MCP (€0 extra API cost) or local Ollama. |
| **CT-021** | Active Frontier Self-Benchmark MCP/CLI Loop & Database Storage Inspector | `src/claimthinking/benchmark.py`, `src/claimthinking/mcp_server.py`, `src/claimthinking/stores.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | `get_benchmark_suite`, `submit_frontier_benchmark`, `--frontier-prompt`, `POST /api/benchmarks/submit-external`, and live DB stats inspector verified via tests. |
| **CT-024** | Plain-Language Researcher Use-Case Guide for Local vs. Frontier Selection | `src/claimthinking/benchmark.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Translates `BM-01..BM-06` and `TLP:RED` into concrete everyday science examples with clear Local vs. Frontier decision rules for non-LLM-expert researchers. |
| **CT-031** | Grounded Space + Codebase Copilot Context & Ollama VRAM Warm-Up Telemetry | `src/claimthinking/benchmark.py`, `src/claimthinking/agents.py`, `src/claimthinking/server.py` | `verified` | Injects all active hypotheses, papers, claims, consequence simulations, and codebase modules into every Copilot chat; monitors `/api/ps` cold-load state and preloads weights via `/api/ollama/warmup`. |
| **CT-034** | Persistent Multi-Turn Copilot Sessions, Live Context Window Meter & Auto-Compaction (`num_ctx`) | `src/claimthinking/sessions.py`, `src/claimthinking/benchmark.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Disk-backed per-space sessions (`GET/POST /api/copilot/sessions`, atomic writes) survive reloads. Ollama `/api/chat` is stateless, so each turn re-sends a byte-stable system prefix (KV-cache reuse) + replayable history; offline fallback replies are never replayed. When history no longer fits, older turns are folded into a running local-model summary (labelled AI synthesis). Meter distinguishes measured / estimated / projected and flags `num_ctx` overflow. TLP:RED spaces refuse non-local `OLLAMA_BASE_URL`; HTML exports never embed chat transcripts. Verify: `python3 -m unittest discover -s tests -v`. Open gaps: compaction verified with mocked Ollama only; full-space grounding grows linearly with vault size (needs retrieval-based grounding beyond a few hundred claims); an in-flight turn is not visible after reload until the model finishes. |

---

### 5. Visualization Studio, Collaboration & Delivery

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-008** | Interactive Visualization Studio & Standalone HTML Snapshot Exporter | `src/claimthinking/viz/ui/`, `src/claimthinking/viz/exporter.py`, `src/claimthinking/server.py` | `built_local` | `node --check app.js`, HTTP API/HTML endpoints, and snapshot exporter verified; live Chrome DevTools inspection pending Chrome remote debugging setup. |
| **CT-013** | Multi-Researcher Prompt Audit Ledger, ToS Access Policy & Epistemic Whiteboard | `src/claimthinking/collab.py`, `src/claimthinking/viz/ui/`, `src/claimthinking/mcp_server.py` | `verified` | Tracks researcher, OS, model, TLP, and ToS-safe access mode (`local_ollama_cluster`, `official_api_key_pool`, blocks `shared_personal_vm_seat`). |
| **CT-014** | Cross-Platform Windows/Linux/macOS Compatibility & Docker Packaging | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | `built_local` | Cross-OS Python compatibility verified locally on macOS; Docker manifests authored (live `docker build` not executed). |
| **CT-015** | Vercel Static Demo Build & TLP-Safe Public Snapshot Mode | `vercel.json`, `scripts/build_vercel_demo.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/app.js` | `verified` | Tested `build_vercel_demo.py`, `exclude_tlp_red=True` filtering, `git.deploymentEnabled=false` guardrail, and sandbox mode. |
| **CT-019** | Progressive Disclosure UI Density Standard & Refactor | `AGENTS.md`, `src/claimthinking/viz/ui/index.html`, `src/claimthinking/viz/ui/styles.css`, `src/claimthinking/viz/ui/app.js` | `verified` | Enforced primary-visual-first density: collapsible `<details>` drawers, sub-tabs, model-profile selector, and `ⓘ` info modals across all views. |
| **CT-020** | Live Project Status & Git Progress Tracking View | `src/claimthinking/project_status.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Parses `docs/FEATURES.md`, `docs/IDEA_LOG.md`, and live `git log` / branch sync state directly in `/api/project` and View 7. |
| **CT-023** | Apple-Style Scrollytelling Home Page Driven Live by `FEATURES.md` | `src/claimthinking/viz/ui/index.html`, `src/claimthinking/viz/ui/styles.css`, `src/claimthinking/viz/ui/app.js` | `verified` | Default Home overview (`#view-home`) with sticky scroll stages, `IntersectionObserver` progression, and live Git/Feature/Benchmark telemetry. |
| **CT-025** | Standard Web Ergonomics & Workspace Agent Skills (`.agents/skills/`) | `src/claimthinking/viz/ui/`, `.agents/skills/*/SKILL.md` | `verified` | Clickable `#home` brand link, URL hash routing (`hashchange`), `⌘K`/`/` quick-jump palette, non-blocking toasts, back-to-top button, interactive TLP shield modal, and 3 workspace skills. |
| **CT-026** | Semi-Automatic Home Narrative Sync (20-Commit Rule) & Competitive USP Matrix | `AGENTS.md`, `docs/FEATURES.md`, `src/claimthinking/project_status.py`, `src/claimthinking/viz/ui/` | `verified` | Tracks `commits_since_sync` vs. 20-commit threshold (`home-narrative-sync`), exposes copyable LLM refresh prompt, and displays research-tool USP comparison table on Home. |
| **CT-027** | Graph-to-Document Reader, Self-Aware Research Copilot & Safe `ai-draft/*` Branch Governance | `CONTRIBUTING.md`, `.github/`, `src/claimthinking/agents.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Direct jump from Graph/DMS to multi-page paper reader, self-aware Local/Edge/Frontier reflection drawer, and isolated `ai-draft/*` PR branch proposals protecting `main`. |
| **CT-028** | Custom Black Hole Event Horizon & Discovery Star SVG Logo & Calm Studio Aesthetics | `src/claimthinking/viz/ui/logo.svg`, `docs/assets/claimthinking-logo.svg`, `styles.css`, `exporter.py`, `README.md` | `verified` | Recognizable event-horizon accretion ring + discovery star emblem across topbar, Home hero, favicon, static exports, README, and English PDF brief. |
| **CT-032** | Project Space Bar, Hypothesis Editor Sub-Tabs, Consequence SVG & Warm-Up Progress UI | `src/claimthinking/viz/ui/index.html`, `src/claimthinking/viz/ui/styles.css`, `src/claimthinking/viz/ui/app.js` | `verified` | Context bar for switching/creating isolated projects or shareable bridges, integrated Hypothesis Workbench & SVG Consequence Visualizer, and live Ollama load timer. |
| **CT-033** | Integrated Mozilla `PDF.js` Reader (Apache-2.0), Document Hypothesis Map & Paragraph Pinning | `src/claimthinking/viz/ui/vendor/pdfjs/`, `src/claimthinking/dms.py`, `src/claimthinking/hypotheses_mgr.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/` | `verified` | Air-gapped local `PDF.js 4.10.38` canvas + TextLayer with green/red quote highlights & margin pins, document-top Hypothesis Map, paragraph pinning (`POST /api/claims/create`), and `_pdfs/` archival. |
