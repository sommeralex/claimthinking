# Claimthinking — Updated Research System Guide, Alignment & PDF Coverage

> **Purpose:** Shareable English edition reconciling Matthias Frenzl's original architecture guide (`paper-bibliothek.pdf`, *"Dein Forschungs-System"*) with Alexander Sommer's open-source Claimthinking architecture and the live working codebase.
>
> **Repository:** [`sommeralex/claimthinking`](https://github.com/sommeralex/claimthinking) · **Authors:** Alexander Sommer (*Architect & Developer*, [LinkedIn](https://www.linkedin.com/in/sommeralex/)) · Matthias Frenzl (*Research Concept & Physics Domain*, [LinkedIn](https://www.linkedin.com/in/matthiasfrenzl/)) · **Updated PDF Export:** [`docs/assets/claimthinking-updated-guide-en.pdf`](assets/claimthinking-updated-guide-en.pdf)

---

## Part I · Mutual Alignment: What You Understood, What We Extended

Both perspectives share the exact same epistemic core: **AI proposes; evidence, deterministic code, and the researcher decide.** Below is an honest side-by-side synthesis showing where both views align 100% and where Alexander's engineering requirements expanded the original guide into Claimthinking.

| Theme | What the Original PDF (`paper-bibliothek.pdf`) Defined | What Alexander Added / Demanded | Shared Result Built in Claimthinking |
| :--- | :--- | :--- | :--- |
| **1. Source of Truth & Anti-Hallucination** | Plain-text Markdown + YAML in `git`; disposable rebuildable indices; mandatory verbatim quote proof (`Belegpflicht`); *"Nothing found"* refusal; Human `candidate -> approved`. | Strict ISO 15489 / OAIS / Dublin Core / W3C PROV-O archival discipline plus multi-file GUI ingestion with automatic thematic clustering. | Plain-text Git vault remains permanent truth; `.claimthinking/` holds disposable SQLite FTS5, `SQLiteVectorStore`, and `JsonFileNoSQLStore` (plus optional Qdrant), with GUI batch upload & auto-linking. |
| **2. Falsification & Scientific Method** | Popper falsification field, Heuer ACH contradiction matrix, Toulmin argument fields, method-only `maxims.md`, Counter-Probe (`with/without maxims`). | First-class interactive visual inspection rather than static HTML or unreadable Obsidian graph hairballs. | 7-view **Visualization Studio** (`http://127.0.0.1:8765` + standalone HTML export): Constellation Graph, Chronology, Toulmin Inspector, interactive ACH Matrix, and Interval Clash Plots. |
| **3. Local Open-Weight Models vs. Frontier Subscriptions** | Assumed personal Claude Max subscription inside IDE (`claude`) for nearly all extraction & reasoning; local models only for embeddings/reranking. | Test & offload ~85–90% of work to strong local open-weight models (`qwen4:35b-a3b`), compare against Frontier empirically, and support a legal hybrid pool within €100/mo lab budgets. | **Live Model Benchmark Observatory** (`BM-01..BM-06`) testing local Ollama (`qwen4:35b-a3b`) head-to-head against subscription Frontier agents via MCP (`Gemini 4 Hydrogen`: 6/6, 95% vs. `qwen4:35b-a3b`: 5/6 local live / 4/6 baseline), plus **Hybrid MCP Task Inbox** (`€0` extra API spend). |
| **4. Anti-Scooping & Research Confidentiality** | Encouraged early public posting (OSF, Research Notes, Zenodo) and an optional Path C Vercel + Neon web app. | Physicists and labs fear cloud Frontier ecosystems absorbing unpublished ideas before publication; confidential research cannot touch third-party APIs. | **First Traffic Light Protocol (`TLP:RED/AMBER/GREEN/CLEAR`)** enforced in Linter + Routing: `TLP:RED` is strictly air-gapped on `localhost` and blocked from cloud LLMs, MCP cloud handoffs, and public Vercel demos (`exclude_tlp_red`). |
| **5. Deterministic Knowledge Linter** | Staged deterministic checks without AI (`Astropy`/`Pint`/`SymPy`, `pySHACL`, `Z3`, optional `Lean 4 + Physlib`). | Run cleanly out-of-the-box on macOS/Linux/Windows without heavy installs, while keeping solver hooks pluggable. | Zero-dependency pure-Python **Knowledge Linter** verifying quotes, Popper fields, `UNTESTED` status, SI units (`_UNIT_REGISTRY`), numeric interval clashes, W3C SHACL shapes, and TLP leaks; external `Z3`/`pySHACL`/`Lean` remain optional extensions. |
| **6. Multi-User & Open-Source Collaboration** | Framed as a personal single-researcher Python script collection; warned against sharing one Claude seat on a public server. | Enable lab collaboration across OSes cleanly with attribution, ToS-compliant access policies, and live progress visibility. | **Multi-Researcher Whiteboard**, **Prompt Audit Ledger**, strict **ToS Access Policy Guard**, optional `Peacethinking` / `Quotethinking` TLP-safe connectors, and live **Project & Git Progress** tracker. |

---

## Part II · Original `paper-bibliothek.pdf` Feature Coverage & Open Gaps

Status legend: `implemented` (built & verified in repo) · `partial` (part of it works; the gap is named) · `missing` (not built yet) · `not_planned` (left out on purpose; the guide itself says not to rebuild it).

The last column names the Claimthinking features (`docs/FEATURES.md`) that carry each item. The Project page compares this list with all features built since (`parse_pdf_coverage_markdown()`); a feature not named here counts as new beyond the guide.

| Ref | PDF Requirement | Theme | Status | Implementation / Remaining Gap | Features |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F1.1** | Dual-track Search (FTS5 + Embeddings with model tag) & Threshold Refusal | Search & Storage | `partial` | `SearchIndex` in `src/claimthinking/search.py` (`SQLite FTS5` + cosine vectors tagged per `embedding_model`, strict zero-hit `"Nothing found"` refusal). Gap found 2026-12-06: the Studio, CLI and MCP server build the index with the default `LocalHashEmbedder`, which counts words and word parts and does not capture meaning; `OllamaEmbedder` exists but only `thematic.py` uses it. Planned as CT-B60. | CT-005, CT-035, CT-B60 |
| **F1.2** | Mandatory Verbatim Citation Proof (`Belegpflicht`) & Mojibake/Hyphen Repair | Epistemic Core | `implemented` | `src/claimthinking/verifier.py` + `repair_mojibake` in `utils.py`/`dms.py`; separates Verified Evidence from AI Synthesis. | CT-005 |
| **F1.3** | Cross-Encoder Neural Reranker & LaTeX Equation-AST Search | Search & Storage | `missing` | Rankings combine normalized BM25 + cosine vectors (`OllamaEmbedder` supported), but no dedicated cross-encoder reranker or `SymPy` equation search index is integrated yet. | CT-B60 |
| **F2.1** | Method-Only Maxims (`maxims.md`), Maxim Counter-Probe & `UNTESTED` Warnings | Epistemic Core | `implemented` | Enforced in `graph.py`, `linter.py`, and `run_maxim_counter_probe()` in `agents.py`. | CT-006, CT-007 |
| **F2.2** | Hypotheses with Popper Falsification, Toulmin Fields & Heuer ACH Matrix | Epistemic Core | `implemented` | Full interactive ACH Matrix ranked by fewest contradictions plus Toulmin Inspector in `graph.py` & Visualization Studio. | CT-006, CT-039 |
| **F2.3** | Quantitative Bayesian Model Comparison (`PyMC`, `emcee`, `dynesty`) | Epistemic Core | `not_planned` | Intentionally delegated to researchers' standalone analysis notebooks (per PDF Section 2 "Do Not Rebuild"). |  |
| **F3.1** | Human Approval Gate (`candidate` -> `approved` -> `rejected`) & SHA-256 Provenance | DMS & Ingestion | `implemented` | Enforced across CLI, MCP, GUI batch upload, and HTTP API (`claims/status`, `W3C PROV-O`). | CT-004, CT-017 |
| **F3.2** | Scheduled Automated arXiv/Zotero Nightly Harvester Daemon | DMS & Ingestion | `missing` | Batch upload, BibTeX/DOI/arXiv fetchers, and Zotero read-only snapshot exist; unattended background crawler daemon is not built yet. |  |
| **F4.1** | Knowledge Graph (`supports`, `contradicts`, `requires`, `measures`, `cites`, `generalizes`) | Epistemic Core | `implemented` | `graph.py` builds Obsidian `[[ID]]` Markdown graphs, deterministic neighborhood & chronology queries, plus interactive Constellation UI & HTML export. | CT-006, CT-053, CT-057 |
| **F5.1** | Units, Uncertainties & Cross-Paper Numeric Contradiction Checks | Linter & Formal | `implemented` | Pure-Python SI registry (`units.py`) + canonical `[low, high]` interval overlap solver (`linter.py`) catching `%` vs. `ppm` and dimension clashes without external installs. | CT-007 |
| **F5.2** | W3C SHACL Graph Constraint Rules & Popper/TLP Linting | Linter & Formal | `partial` | Deterministic Python SHACL rule enforcement (`SHACL-*`, `POPPER-*`, `TLP-*`) and Turtle export (`export_shacl_shapes_ttl()`) are active; external `pySHACL` RDF engine is not installed. | CT-007 |
| **F5.3** | Live `Z3` SMT Formulas, `SymPy` Algebra & `Lean 4 + Mathlib/Physlib` Prover | Linter & Formal | `missing` | `linter.py` exposes `z3_available` check (`import z3`), but `z3-solver`, `sympy`, `astropy`, `pint`, and `lean` CLI runner are not installed or invoked yet. |  |
| **F6.1** | Potential Radar (5 Scored Criteria + Novelty Caveat + Smallest Contribution) | Strategy & Radar | `implemented` | `evaluate_potential_radar()` in `radar.py` + interactive studio view reading `radar/potential_radar.json`. | CT-008 |
| **F6.2** | Live NASA ADS & Astro2020 Automated Harvesting into Potential Radar | Strategy & Radar | `missing` | `connectors/literature.py` fetches arXiv Atom & DOI BibTeX, whereas automatic NASA ADS API search & Decadal Survey scraping remain manual/JSON-seeded. |  |
| **F7.1** | Agent Traffic Light (`GREEN/AMBER/RED`), Machine-Verifier Gate & Cost Guard | AI & Security | `implemented` | `evaluate_agent_traffic_light()` in `agents.py` + `TLP:RED` air-gap firewall + ToS Policy + interactive Studio simulator. | CT-010 |
| **I8.1** | PDF/LaTeX Parsing (`pypdf`, `.tex` formulas, `PyMuPDF`, `Docling`/`Marker`) | DMS & Ingestion | `partial` | Paragraphs and columns from positions with `pypdfium2` (CT-B61), `pypdf` as the fallback, mojibake repair and the arXiv `.tex` chunker work out-of-the-box; `PyMuPDF` (`fitz`), `Docling`, and `Marker` math OCR are not installed. | CT-004, CT-033, CT-B61 |
| **I8.2** | Zotero Integration (Read-Only `zotero.sqlite` Snapshot vs. Zotero Write API) | DMS & Ingestion | `partial` | Non-locking read-only snapshot of `zotero.sqlite` + BibTeX/CSL-JSON/RIS export work; live Zotero Web Write API push is not built. | CT-004 |
| **P4.1** | Path B Local Workbench + Path C Mobile Vercel Cloud DB (`Neon` + `Vercel Blob`) | Studio & Delivery | `partial` | Surpassed Path B via a full local 7-view HTTP Studio + static TLP-safe Vercel bundle (`dist-vercel`); Path C's remote `Neon Postgres` login & mobile PDF Blob uploader were deferred to prevent TLP leaks. | CT-008, CT-015, CT-B19 |

---

## Part II-b · Additional Ideas From Matthias Frenzl (After the Guide)

Ideas Matthias added after the original guide, recorded on 2026-12-06 from the owner's description, challenged and written as requirements in [`TEAM_AI_REQUIREMENTS.md`](TEAM_AI_REQUIREMENTS.md). The Project page shows them under "Additional ideas from Matthias" (`parse_guide_ideas()`); their progress is the progress of the features in the last column.

| Ref | Idea | Matthias's Wish | What We Build | What We Do Not Build | Features |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M1** | One shared AI for a research team | Several researchers work with the same AI instance, ideally on one cloud subscription; it keeps the current context and shares it with everyone who signs in to continue, also at the same time. | Share the context, not the seat: signed-in researchers on one project use one AI run by the lab (a local model, or official API keys and team plans; owner decision 2026-12-06). Shared projects are at most TLP:AMBER, so private work never reaches the lab server. Each request is attributed to a person, the AI only sees what the asker may see, simultaneous questions queue visibly. | One personal subscription shared by several people, directly or through a virtual machine: the provider's terms forbid it, accounts get closed, and the project would carry the risk. Frontier quality stays available through each researcher's own subscription (editor hand-off). | CT-B14, CT-B66, CT-B22 |
| **M2** | Team chat with the AI inside the platform | Researchers on different computers chat about the same project, and the AI knows the conversation. | A chat per project on one shared server per lab (owner decision 2026-12-06); the AI answers when addressed, with checked quotes; a message can become a note or a hypothesis candidate; messages are stored as plain text in the project and never leave the lab server. | An AI that answers every message (cost, noise, and researchers should think first). Synchronised personal apps come later (CT-B15). | CT-B14, CT-B67 |
| **M3** | An agent in Slack or Discord | An agent in Slack or Discord that follows the researchers' conversation. | Optional bridge after M2: the bot reads only messages addressed to it in connected channels and sends only published (TLP:CLEAR) content to these cloud services. | A bot that reads the whole workspace: colleagues did not agree to it (GDPR), and Slack and Discord store everything on their servers. | CT-B68 |

---

## Part III · Updated System Guide (Claimthinking v0.2 Architecture & Usage)

### 1. From Personal Script to Collaborative, Privacy-First Workbench

The November 2026 guide established seven foundational functions on top of Markdown files in `git`. **Claimthinking** implements that foundation as a reusable, cross-platform Python package + MCP server + interactive Studio while closing three structural gaps:

1. **Anti-Scooping Firewall (`TLP:RED`..`TLP:CLEAR`):** Every paper, claim, and hypothesis carries a FIRST Traffic Light Protocol classification. `TLP:RED` material is enforced local-only (`Ollama` / `MLX` / deterministic tools) and physically blocked from cloud frontier models, `Peacethinking` / `Quotethinking` connectors, and public static builds.
2. **True Head-to-Head Model Benchmarking:** Instead of trusting marketing claims or burning API credits blindly, Claimthinking runs deterministic graders (`BM-01`..`BM-06`: Verbatim Quote Fidelity, Zero-Hit Abstention, Anti-Sycophancy Counter-Evidence, Strict Toulmin JSON, Unit Formalization, and Cross-Unit Arithmetic) locally on **Ollama** (`qwen4:35b-a3b`) AND via **MCP self-benchmarking** inside your active Frontier CLI/IDE subscription session.
   - *Measured Comparison on Exoplanet Vault:* **Gemini 4 Hydrogen** (`measured_frontier_run`): **6/6 (95.0%)** vs. **qwen4:35b-a3b** (`measured_local_run`): **5/6 (83.3% @ 42.2 tok/s)** locally / **4/6 (66.7% @ 36.6 tok/s)** baseline.
3. **Hybrid Zero-Extra-Cost Execution + Embedded Storage:**
   - Researchers use either free offline local models (`qwen4:35b-a3b`) OR dispatch `TLP:CLEAR`/`GREEN` tasks through the **Hybrid MCP Task Inbox** directly to their own legally permitted IDE subscription session (`Claude Code`, `Antigravity`, `Cursor`) — €0 additional token API billing.
   - Alongside plain-text Git files, `.claimthinking/` runs three fast embedded stores: **SQLite FTS5** (`index.sqlite`), **SQLiteVectorStore** (`vectors.sqlite`), and **JsonFileNoSQLStore** (`nosql/*.json`), with optional **Qdrant** Docker scaling.

### 2. Seven Interactive Views in the Visualization Studio

Start locally with:

```bash
PYTHONPATH=src python3 -m claimthinking serve --host 127.0.0.1 --port 8765
```

1. **Constellation & Chronology:** Inspect H1/H2/H3 networks, toggle candidate vs. approved claims, click any node for its Toulmin structure & highlighted verbatim source page.
2. **ACH Matrix:** Mask/unmask evidence rows live and verify why contradiction count (`-` vs `+`) selects the winning hypothesis.
3. **Knowledge Linter:** Run deterministic checks (`SHACL`, Popper falsification, `UNTESTED` echo-chamber alerts, SI units, `[low, high]` interval overlap plots, and TLP leaks).
4. **Model Benchmarks:** Run live interruptible Ollama benchmarks with real-time progress bar, inspect Radar/Scatter trade-offs, and copy the Frontier MCP Self-Benchmark prompt.
5. **Search & DMS:** Hybrid FTS5 + Vector query with Evidence vs. Synthesis split, Maxim Counter-Probe (`with` vs. `without` maxims), Multi-Doc GUI batch upload + thematic auto-linking, BibTeX/CSL-JSON/RIS export, and live **Database Storage Inspector**.
6. **Collab & Radar:** Hybrid MCP Task Inbox, attributed multi-researcher Whiteboard, Potential Radar cards, interactive Agent Traffic Light simulator, ToS policy guard, and Prompt Audit Ledger.
7. **Project & Git:** Feature tracker grouped by thematic area, Original `paper-bibliothek.pdf` Coverage Matrix, direct PDF guide download, Git commit timeline, and captured Idea Log.

### 3. Next Concrete Engineering Milestones (Open Roadmap)

1. **Formal Solver & Formula Bridge:** Wire optional `z3-solver`, `pyshacl`, `astropy`/`pint`, and `lean4` subprocess hooks into `linter.py` when present in lab environments.
2. **Math-Aware PDF Extraction & Neural Reranker:** Add optional `Docling` / `Marker` formula extraction and a local cross-encoder reranker alongside `OllamaEmbedder`.
3. **Automated NASA ADS / Zotero Sync:** Connect `potential_radar.py` to live NASA ADS queries and optional Zotero Web API write-back for `TLP:CLEAR` reading lists.
