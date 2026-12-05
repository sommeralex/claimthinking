# Your Research System

> **English Translation of `/Users/admin/Documents/paper-bibliothek.pdf`**
> *Original title: "LEITFADEN · STAND NOVEMBER 2026 — Dein Forschungs-System"* (20 pages)

This guide describes a system with which you collect scientific papers, search them with verifiable citations, and mechanically verify your knowledge. It also shows how to build it step by step with an AI. The system has seven core functions:

1. **Evidence-Backed Search** *(Suche mit Beleg)*
2. **Maxims and Hypotheses** *(Maximen und Hypothesen)*
3. **Claims from Papers** *(Aussagen aus Papers)*
4. **Knowledge Graph** *(Wissensgraph)*
5. **Knowledge Linter** *(Wissens-Linter)*
6. **Potential Radar** *(Potenzial-Radar)*
7. **Agent Traffic Light** *(Agenten-Ampel)*

## Table of Contents

1. In Short
2. The Research Process
3. The Seven Functions
4. Three Paths Compared
5. Honest Limitations
6. Becoming Visible as a Researcher
7. Phased Rollout
8. Large PDFs
9. How It Is Built at Peacethinking
10. Questions You Answer First
11. The Starter Prompt
12. Tools and Sources *(Appendix)*

---

## Fixed Terminology Used in This Guide

| Term | Definition |
| :--- | :--- |
| **Agent** | An AI instance (here Claude) that autonomously works on a task using tools. |
| **Sub-Agent** *(Teil-Agent)* | An agent launched by another agent for a clearly bounded sub-task. |
| **Orchestration** *(Orchestrierung)* | A lead agent decomposes a task, distributes the parts to sub-agents, and aggregates their verified results. |
| **Agent Fleet** *(Agenten-Flotte)* | Many agents working independently on the same broad question, incurring API costs beyond a fixed subscription quota. |
| **Machine Verifier** *(Maschineller Prüfer)* | A deterministic program that evaluates a result as true or false without AI—for example, Lean, Z3, or a verification script against public data. |
| **MCP Server** | A program through which Claude Code invokes tools (MCP stands for Model Context Protocol). |
| **Claim** *(Aussage)* | A single factual statement from a paper, accompanied by a verbatim quote and exact locator. |
| **Candidate, Approved** *(Kandidat, freigegeben)* | The status of a claim or rule before and after your review. Only approved items enter answers and automated checks. |
| **Maxim** *(Maxime)* | A rule governing *how* the system works. It specifies methodology, never conclusions or results. |
| **Hypothesis** *(Hypothese)* | An assertion that the system tests using supporting and contradicting evidence. |
| **ACH Matrix** | A comparison table (*Analysis of Competing Hypotheses*) that evaluates multiple competing explanations against the same body of evidence—what decides is **contradictions**, not matching hits. |
| **Embedding** *(Einbettung)* | A text represented as a numerical vector so passages with similar meaning can be retrieved. |
| **Domain Experts / Colleagues** *(Fachleute)* | Humans—researchers, supervisors, and collaborators. This guide never writes "team" when it means agents. |

---

## 1. In Short

### Recommendation

Build **your own system that runs on your laptop**. Zotero collects the papers. A directory of plain-text files in `git` stores your knowledge: claims, maxims, hypotheses, and their connections. Your own MCP server in Python provides Claude Code with the tools: evidence-backed search, knowledge linter, knowledge graph, and potential radar. The AI runs via your Max subscription inside your code editor (IDE).

For everyday work and any demonstration, a single agent suffices. For suitable tasks, Claude Code orchestrates sub-agents. Whether that makes sense is decided by the **Agent Traffic Light** according to fixed rules.

Off-the-shelf solutions like Zotero with an AI connector can search, but they offer neither maxims, nor mechanical verification, nor a knowledge graph. You do not need a web app for any of the seven functions; a web app only becomes worthwhile if you want to search on the go, and it can be layered onto the exact same foundation later.

### Architecture Overview

- **Collect (Zotero):** Zotero manages papers, PDFs, metadata, and BibTeX. On the go, you capture papers via the Zotero mobile app or browser connector.
- **Knowledge (Plain-text files in `git`):** Claims, maxims, hypotheses, and links live as human-readable text files. `git` versions and backs them up.
- **Tools (Custom MCP Server):** A Python program searches, verifies quotes, units, and logic, and constructs the knowledge graph. It operates deterministically without AI and yields identical outputs for identical inputs.
- **AI (Claude Code with Max subscription):** Claude Code drafts, summarizes, and proposes claims. It must invoke the tools and obey your maxims. For suitable tasks, it orchestrates sub-agents that use the same tools.
- **On the Go (Optional, later):** A web app hosted on Vercel with a cloud database (Neon) captures papers and notes on the road and searches the corpus by keywords. The server requires no AI API key.

> **Core Principle:** The AI drafts and proposes. What holds as true is decided by evidence, machine verifiers, and you.

---

## 2. The Research Process

From top to bottom run the six steps of a research project. Read each row left to right: first the task, then what existing tools cover, and on the right where a custom system delivers a decisive advantage.

| 1. Step & Method | 2. Existing Tools | 3. Your Own System |
| :--- | :--- | :--- |
| **1. Find a Problem**<br>Collect open questions and evaluate fit, testability, and novelty | NASA ADS (astronomy literature database), arXiv, review articles, Decadal Survey Astro2020 | **CUSTOM BUILD · FUNCTION 6**<br>**Potential Radar:** Cross-match against your knowledge and propose a smallest verifiable contribution |
| **2. Read and Collect**<br>Systematic literature search; forward and backward citation tracing | Zotero, NASA ADS, Semantic Scholar | **CUSTOM BUILD · FUNCTIONS 1 & 3**<br>**Evidence-Backed Search & Claims:** Verify verbatim quotes and approve extracted claims |
| **3. Formulate Hypothesis**<br>Falsification criterion, Analysis of Competing Hypotheses (ACH), Toulmin argument structure, pre-registered predictions | OSF for public pre-registration; no adequate off-the-shelf software exists for the remaining methods | **CUSTOM BUILD · FUNCTION 2**<br>**Hypothesis Files:** Active counter-evidence search and comparison table (ACH Matrix) |
| **4. Model and Compute**<br>Bayesian model comparison, simulation, blind analysis | Python with `astropy`, `lightkurve`, `emcee`, `dynesty`, and `PyMC`; Jupyter Notebooks | **DO NOT REBUILD**<br>Computation stays standard Python. Only when fanning out across many evaluations does the **Agent Traffic Light** (Function 7) apply. |
| **5. Verify and Contextualize**<br>Detect contradictions, check units, formalize proofs | Lean with Physlib, Z3, SHACL as individual verification components | **CUSTOM BUILD · FUNCTIONS 4 & 5**<br>**Knowledge Linter & Knowledge Graph:** Apply these verifiers across your entire body of knowledge |
| **6. Publish and Become Visible**<br>Publish reproducibly; reach out to domain experts | LaTeX with Overleaf, BibTeX from Zotero, Zenodo, ORCID, arXiv, *Research Notes of the AAS*, ExoFOP | **DO NOT REBUILD**<br>Writing and submission remain standard. Whom to contact is surfaced beforehand by the **Potential Radar**. |

- **Build custom:** A custom system pays off where knowledge is connected, checked, and weighed—finding problems, citing with proof, managing hypotheses, and linting knowledge. No commercial product knows your maxims and your full personal knowledge base.
- **Use existing tools:** For collecting, computing, writing, and publishing, established tools are superior and expected by peers. Rebuilding them wastes time and loses credibility.

---

## 3. The Seven Functions

### 1. Evidence-Backed Search *(Suche mit Beleg)*

Search retrieves relevant passages from your papers and grounds every factual claim in an answer:

- **Dual-Track Retrieval:** Searches by exact words (technical terms, formula symbols, names) and by semantic meaning (same concept phrased differently). A reranker orders the hits. Everything runs locally without an AI API key.
- **Mandatory Citation Proof *(Belegpflicht)*:** Every factual statement in an answer carries a verbatim quote with paper citation key and page number. A deterministic program verifies that the quote actually appears in the source. Unverified statements are flagged.
- **Strict Separation:** Every response separates **"Evidenced"** (with verbatim quote) from **"Inference / Synthesis"** (generated by AI and labeled as such).
- **No Guessing:** If all hits fall below a configured threshold, the answer is *"Nothing found."*
- **Numbers:** Values, units, and uncertainties are extracted from the source and computed in Python, never by the LLM.

### 2. Maxims and Hypotheses *(Maximen und Hypothesen)*

Maxims and hypotheses remain strictly separated because the system treats them differently:

- **Maxims:** A maxim defines *how* the system works—for example, *"Experiment before simulation"* or *"Values without uncertainty count as weak."* The AI obeys them because they live in a rule file read at every session start.
- **Hypotheses:** A hypothesis asserts *what* is true. The system tests it; it does not obey it. Every hypothesis has a status (`open`, `supported`, `contested`, `refuted`) plus a list of supporting evidence and a list of contradicting evidence.
- **Counter-Evidence:** For every hypothesis, the system actively searches for counter-evidence and displays it with equal visual weight. It searches for the strongest objection, not a strawman.
- **Warning Signal:** A hypothesis for which no counter-evidence search has ever been run is flagged as **untested** *(ungeprüft)*, never as strong.
- **Boundary for Maxims:** Maxims may only specify methods. *"Theory X is right"* is not a maxim—it is a hypothesis.
- **Counter-Probe *(Gegenprobe)*:** On request, the system answers the same question once *with* your maxims and once *without* them, exposing the difference.

Four established methods are suited for modeling hypotheses:

| Method | Purpose | Implementation in the System |
| :--- | :--- | :--- |
| **Popper Falsification Criterion** | Every hypothesis names the finding that would refute it | Mandatory field in every hypothesis file |
| **Analysis of Competing Hypotheses (ACH) after Heuer** | Multiple hypotheses are tested against the same evidence; what matters is what *contradicts* a hypothesis, not what fits it | Matrix of hypotheses and evidence; the system populates candidates, you approve them |
| **Toulmin Argument Structure** | Claim, Grounds/Data, Warrant, Backing, Qualifier, and Rebuttal are recorded separately | Structured fields in the hypothesis file and edges in the knowledge graph |
| **Bayesian Model Comparison** | Quantitative hypotheses are formulated as models; data determines which model explains observations better (Bayes factor) | `PyMC`, `emcee`, or `dynesty` (common in astronomy) |

- **Recommendation:** Start with the falsification criterion and the ACH Matrix. Both require no prior background and the ACH Matrix is the strongest defense against echo chambers because it directs attention to contradicting evidence.
- **Pre-Registration:** Defining predictions before analyzing data prevents post-hoc fitting. In physics this is called blind analysis; generally, pre-registration (e.g., publicly on OSF).

#### Example ACH Matrix (Hypothetical Example: Light-Curve Signal)

| Evidence (Observation) | H1 · Exoplanet | H2 · Background Binary | H3 · Starspot |
| :--- | :--- | :--- | :--- |
| Equal transit depth across all color filters | `+ consistent` | `0 neutral` | `− contradicts` |
| Depth and shape constant over years | `+ consistent` | `+ consistent` | `− contradicts` |
| Photocenter shifts slightly sideways | `− contradicts` | `+ consistent` | `0 neutral` |

**How to read it:** The winner is not the column with the most `+` hits, but the column with the **fewest contradictions**. H1 and H2 each match two observations—but H1 is eliminated by its one hard contradiction, leaving H2 standing.

### 3. Claims from Papers *(Aussagen aus Papers)*

The AI reads a paper and proposes claims and candidate rules. Every proposal starts as a **candidate**. Only after your approval does it enter answers and checks, storing its source and approval timestamp. Thus the AI never decides unilaterally what counts as established knowledge.

```yaml
---
# claims/critical-temp-resistance.md (hypothetical example)
source: sample2024, p. 4
quote: "..." # verbatim, mechanically checked against the PDF
kind: experimental
status: approved # candidate | approved | rejected
---
Below the critical temperature, electrical resistance drops to zero.

Supports: [[H-003]]
```

Because of the `.md` extension and double brackets `[[H-003]]`, Obsidian displays the link directly in its graph view while Python parses the YAML frontmatter above it.

### 4. Knowledge Graph *(Wissensgraph)*

The knowledge graph exists in two forms: one for programs and one for you.

- **For Programs:** Papers, claims, concepts, hypotheses, and maxims are nodes. Edges carry fixed types: `supports`, `contradicts`, `requires`, `measures`, `cites`, `generalizes`. A deterministic program parses the graph from the plain-text files.
- **For You in Obsidian:** Every claim and every hypothesis is simultaneously a Markdown note in Obsidian, whose built-in graph view displays links with zero extra effort.
- **Targeted Cards Instead of Hairballs:** Above roughly a hundred notes, a full graph becomes unreadable. Therefore you query directly inside Claude Code—such as *"Which papers support or refute H1?"* or *"Order the papers related to this idea chronologically."* Python extracts that exact subgraph without AI and optionally opens a standalone local HTML browser file where clicking any node displays its verbatim quote and page number:
  - **View A · What hangs on H1?** (*"Which papers support or refute H1?"*): `Vega et al. 2023 ("Depth Blue = Red")` `supports` → `H1 · Exoplanet (Status: contested)` ← `supports` `Chen et al. 2024 ("Period stable")`; `Kim et al. 2025, p. 6 ("Photocenter shifts")` `contradicts` `H1`; `Park 2026 (Candidate)` `check?` (`untested`).
  - **View B · How the idea grew** (*"Order the papers for H1 chronologically"*): `2020 Alonso 2020 · Light-curve method` (`requires → measures first signal`) → `2023 Vega 2023 · Transit supports H1 (Planet)` (`checks counter-evidence → contradiction found`) → `2025 Kim 2025 · Photocenter shifts (p. 6)` (`leads to revised assessment`) → `Today Your Note · H1 rejected, H2 leads (next step: check follow-up observation)`.

### 5. Knowledge Linter *(Wissens-Linter)*

The Knowledge Linter checks your approved knowledge for contradictions, gaps, and errors just as a code linter checks source code for formal defects. It operates **without AI**. Each verification type maps to a specialized tool:

| Check | Tool | Example |
| :--- | :--- | :--- |
| **Units and Transformations** | `astropy.units` or `pint`; `SymPy` | Do the units match? Is the algebraic step in Equation (12) valid? |
| **Knowledge Graph Structure** | SHACL (W3C standard for graph constraints; in Python: `pySHACL`) | Does every approved claim carry a citation? Does any hypothesis rely on a rejected claim? |
| **Contradictions in Numbers & Conditions** | Z3 (SMT solver for logical and mathematical constraints, Python bindings) | Do values exist that satisfy all approved measurements including uncertainties simultaneously? If not: which claims contradict each other? |
| **Formal Proofs** | Lean 4 with Mathlib and Physlib (community formalization of physics in Lean) | Does Theorem B follow from Theorem A? Any proof accepted by Lean is completely verified. |

- **Division of Labor:** The AI translates approved claims into formal facts for the tool. The deterministic tool draws the conclusions. The AI explains the result without altering it.
- **State of the Art:** Having an AI construct a knowledge graph while deterministic rule checking like SHACL decides what is permitted inside has become an established pattern. Lean is the strictest verifier: the public agent fleet working on $P = NP$ since November 2026 accepts only what Lean verifies.

### 6. Potential Radar *(Potenzial-Radar)*

The Potential Radar cross-matches open research problems against your knowledge and capabilities. It outputs a ranked table where each row names the problem, the **smallest verifiable contribution**, and why *you* specifically can deliver it.

- **Sources:** NASA ADS and arXiv, "open questions" sections in review articles, priorities from the US astronomy strategy (*Decadal Survey Astro2020*), recent submissions in your fields, and your own hypotheses.
- **Criteria:** Each score documents five criteria with sources: (1) fit with your knowledge, (2) availability of a machine verifier (public data, simulation, Lean), (3) novelty, (4) effort, and (5) domain experts already working on it.
- **Novelty Caveat:** *"Novel"* only means search across existing literature found nothing; it is not proof of novelty.
- **Scale:** A "big problem" almost always leads to a small concrete contribution. The radar therefore proposes contributions verifiable in **weeks**, not years.

### 7. Agent Traffic Light *(Agenten-Ampel)*

Multiple agents process broad tasks faster, yet consume dramatically more resources. According to Anthropic, multi-agent systems consume roughly **15× as many tokens** as a single chat—and without a machine verifier, they also multiply errors. Before any larger task, the Traffic Light decides according to fixed rules:

| Level | Suitable For | Implementation |
| :--- | :--- | :--- |
| **GREEN · Single Agent** | Long chains of reasoning with many dependencies; tasks without a machine verifier; live demos | Claude Code via Max subscription; the default mode |
| **AMBER · Orchestrated Sub-Agents** | Tasks decomposing into independent, individually verifiable parts (e.g., evaluating 10 papers in parallel or cross-checking 5 hypotheses separately) | Claude Code launches sub-agents within the Max subscription; hard max count; shared quota |
| **RED · Agent Fleet** | Broad search over many candidates where a cheap machine verifier scores every result | Only with explicit user approval, via API with a hard spend cap and predefined stopping condition |

- **Hard Rule:** Without a machine verifier, **never** run an Agent Fleet. Agents that agree with each other manufacture certainty, not knowledge.
- **Shared Tools:** All agents must use the exact same MCP server—enforcing the same citation verification, Knowledge Linter, and maxims.
- **Upfront Estimate:** Before launching more than one agent, the Traffic Light states the sub-tasks, expected token/cost budget, and expected benefit, and waits for your explicit approval.

---

## 4. Three Paths Compared

- **Path A · Off-the-Shelf (`zotero-mcp`):** Setup in one afternoon; searches and summarizes.
- **Path B · Recommended (Custom Local System):** Zotero + text files in `git` + custom Python MCP server; delivers all seven functions and grows in stages.
- **Path C · Path B with Web Access:** Path B extended with a Vercel + Neon web app for mobile capture and keyword search on the go; requires no AI key on the server.

| Dimension | A · Off-the-Shelf | B · Custom Local System | C · Path B + Web Access |
| :--- | :--- | :--- | :--- |
| **Setup Time** | 1 afternoon | Stage 1: 1 weekend; each later stage: 1–3 evenings | Like B, plus 1–2 weekends |
| **Ongoing Cost** | €0 | €0 | €0 within free tiers |
| **Evidence-Backed Search** | Semantic search; quotes unverified | Keyword + semantic + reranker; quotes mechanically verified | Like B; mobile uses keyword search only\* |
| **Maxims & Hypotheses** | Only prompt text | Versioned files with status, evidence & counter-evidence | Like B; appendable on the go |
| **Claims from Papers** | No (summaries only) | Yes; candidates requiring human approval | Like B |
| **Knowledge Graph** | No | Yes; plain-text files + Obsidian | Like B; mobile graph viewer |
| **Knowledge Linter** | No | Yes; units, SHACL, Z3, optional Lean | Like B; runs on laptop |
| **Potential Radar** | No | Yes | Like B; report readable on mobile |
| **Agent Traffic Light** | No | Yes; within Max quota | Like B; runs on laptop |
| **Mobile Capture** | Yes (Zotero app) | Yes (Zotero app & notes app) | Yes (dedicated capture page) |
| **LaTeX & BibTeX** | Very good (`Better BibTeX`) | Very good (via Zotero) | Good (Zotero or `bibtexparser`/`citation-js`; DOI gives BibTeX directly) |
| **Maintenance** | Minimal | Low (own code, local only) | Ongoing (auth, updates, security) |

\* *Semantic search requires embedding the search query with the exact same embedding model used on the laptop; otherwise vector spaces do not match.*

### Why Path B

1. **Dedicated Data Model:** Evidence-backed search, maxims, knowledge graph, linter, and radar require an explicit epistemic data model that no off-the-shelf tool provides—and none of them need a remote server.
2. **Readable Files:** Your knowledge lives in plain text files. If any software tool disappears, your knowledge survives intact.
3. **Extensible:** Path C builds seamlessly atop Path B without rebuilding the core.

---

## 5. Honest Limitations

1. **Translation Errors:** The AI translates paper prose into claims and claims into formal facts for verifiers. It can make mistakes—hence only human-approved claims count, and every claim preserves its quote.
2. **Quote vs. Context:** Verbatim string matching proves a quote exists in the source, *not* that it supports the claim without out-of-context distortion. Therefore every answer exposes the quote for human inspection.
3. **Time Investment:** Reviewing and approving claims takes several minutes per paper; focus it on foundational papers.
4. **Quantitative Physics:** Logical tools check structure; Python, unit libraries, and Z3 check calculations and orders of magnitude.
5. **Formulas in PDFs:** Parsing math from PDFs is error-prone. Prefer arXiv LaTeX sources whenever available; otherwise use `Docling` or `Marker`.
6. **One-Sidedness:** Even maxims can create bias. Counter-evidence and counter-probes surface bias, though they cannot eliminate it completely.

---

## 6. Becoming Visible as a Researcher

Scientific recognition comes from contributions others can verify and build upon.

- **The Risk:** AI makes it effortless to generate impressive-sounding grand theories; physicists receive such manuscripts daily and discard them unread. Anyone working with AI on big questions must unmistakably show *what has been verified*.
- **Concrete Pathways:**
  - **Physlib in Lean:** Any accepted formalization (e.g., a lecture derivation) bears your name in a community repository and is machine-checked by Lean.
  - **Exoplanet Candidates:** Report TESS candidates via ExoFOP (*Community TESS Objects of Interest*), following Planet Hunters TESS precedent.
  - **Short Peer-Reviewed Notes:** *Research Notes of the AAS* publish concise peer-reviewed findings suited for a first contribution.
  - **Reproducible Notebooks:** Publish data + code notebooks on Zenodo with a persistent DOI linked to your ORCID.
  - **Targeted Expert Outreach:** Use Potential Radar to send short, concrete messages (*"I reproduced X, here is the notebook"*).

---

## 7. Phased Rollout

Each stage is independently useful. Work with each stage for several weeks before building the next:

| Stage | Deliverable | Estimated Effort with AI |
| :--- | :--- | :--- |
| **1 · Evidence-Backed Search** | Query papers; receive verified-quote answers or *"Nothing found"* | 1 weekend |
| **2 · Claims, Maxims, Hypotheses** | Candidate claims with approval; active maxims; hypotheses with falsification criterion, evidence, counter-evidence, ACH Matrix | 2 evenings |
| **3 · Knowledge Graph** | Obsidian links; targeted queries (hypothesis neighborhood, chronology) & filtered browser map | 1 evening |
| **4 · Knowledge Linter** | Automated checks for units, graph rules (SHACL), numeric contradictions (Z3); Lean on request | 2–3 evenings |
| **5 · Potential Radar** | Ranked open problems with smallest verifiable contribution | 2 evenings |
| **6 · Agent Traffic Light** | Orchestrated sub-agents under deterministic rules | 1 evening |
| **7 · Web Access (optional)** | Mobile capture and search on the go | 1–2 weekends |

---

## 8. Large PDFs

On your laptop (Path B), there is **no file-size limit**. Constraints apply only to Zotero sync or optional web hosting (Path C):

- **Local (Paths A & B):** PDFs reside on your laptop with no size limit.
- **Zotero Sync:** 300 MB free (~50–100 papers), ~$20/year for 2 GB, or free via university WebDAV.
- **Web App (Path C):** Serverless 4.5 MB request limits are bypassed via **Client Upload** directly to Vercel Blob (1 GB free tier; hard cap without overage fees).
- **Database (Neon 1 GB free):** Stores only text chunks and embeddings, never raw PDFs (~100–300 MB per 1,000 papers).
- **Processing:** PDF text extraction and embedding computation run on your laptop, not the server.

---

## 9. How It Is Built at Peacethinking

Peacethinking is a conflict-resolution platform whose AI companion **Cora** operates over the **Cora Corpus** (~3,000 curated entries from scholarly papers and case studies) plus an epistemic graph layer of methods, sources, and relationships:

1. **Files as Truth:** Markdown/text files in `git` are the source of truth; Postgres (`pgvector` on Neon EU) is purely a rebuildable index.
2. **Swappable Embeddings:** Embeddings use a pluggable adapter, storing the exact embedding model identifier alongside every vector.
3. **Rules Over AI in Critical Flows:** State machines govern conversational flow; AI only drafts language. Citation enforcement and linting follow the same rule.
4. **Verified Candidates:** New graph relations begin as cited proposals with typed edges and harden only after verification.
5. **Steelmanning (Strongest Counter-Position):** Formulates the opposing view in its strongest form—mirroring this system's anti-echo-chamber safeguard.
6. **Expensive Steps Require Approval:** Multi-agent or full-corpus jobs declare scope and cost upfront and wait for confirmation (implemented here as the Agent Traffic Light).
7. **Rules in Files:** AI instructions reside in files loaded at the start of every session (`CLAUDE.md` / `maxims.md`).

### Lessons Learned (What Went Wrong at Peacethinking)

- **Database Migration:** After migrating databases, Postgres was empty; because source texts lived in `git`, ~3,000 entries restored quickly, while re-embedding under free-tier API rate limits took ~3.5 hours.
- **Silent Automation Failures:** An automated harvesting job failed 51 consecutive times silently; verify background jobs regularly.
- **Free-Tier Rate Limits:** Cloud embedding free tiers exhaust rapidly; local embedding models have no rate cap.
- **Broken Encoding (Mojibake):** Some imports corrupted UTF-8 characters (e.g., `ä` becoming `Ã¤`); ingestion pipelines must repair character encoding automatically.

### Four Essential Warnings

1. **Subscription Terms:** A personal Claude Max subscription is intended for IDE work, not driving a public web server; run AI exclusively locally.
2. **Copyright:** Third-party PDFs must never be publicly accessible; any web app needs authentication from day one.
3. **Backup Verification:** Test restoring from backup at least once before trusting it.
4. **Discipline in Sequencing:** Do not start stage $N+1$ until stage $N$ works smoothly in daily research.

---

## 10. Questions You Answer First (`ANTWORTEN.md`)

Write keyword answers into a plain-text file `ANTWORTEN.md` before running the starter prompt (`"I don't know"` is valid—the AI proposes an option):

**Corpus**
1. How many papers do you have, how many are added monthly, and what is their total size?
2. Where are they stored today (folders, Zotero, Mendeley, bookmarks), and do notes already exist?
3. Which sources do you primarily use (arXiv, DOI publishers, textbooks, lecture notes)? *(arXiv provides LaTeX source for reliable formula extraction.)*
4. Are private/confidential unpublished drafts included? *(Never upload these to any public server.)*

**Search**
5. Write five concrete questions you want to ask your collection (acceptance benchmark for Stage 1, e.g., *"Which papers measure the coherence time of X, using what method and what value?"*).
6. Must equations be searchable, or is plain text enough?
7. What counts as sufficient proof for you: verbatim quote with page, figure, or table?

**Maxims, Hypotheses, Claims**
8. Which 3–5 methodological maxims should your system enforce?
9. Which two hypotheses are you currently investigating, and what finding would falsify each?
10. Which types of claims do you want to extract (measurements, laws, assumptions, methods)?
11. How much review time per paper are you willing to spend, and for all papers or core ones only?

**Knowledge Graph & Verification**
12. Which edge types do you need (`supports`, `contradicts`, `requires`, `measures`, `cites`, `generalizes`), and is any missing?
13. Give an example contradiction or gap the Knowledge Linter (Stage 4) must detect.
14. What should be machine-verified: units & graph structure only, numeric contradictions too, or formal proofs in Lean?

**Research & Strategy**
15. Which subfields excite you (e.g., exoplanets, cosmology, gravitational waves, solar physics), and what three big questions drive you?
16. What are your strongest skills (math/modeling, programming, data analysis, proving, observing)?
17. What would signal recognition as a researcher to you (paper, acknowledgement, working group, community project contribution)?
18. Which researchers, groups, or projects would you like to collaborate with?
19. What is the maximum cost cap for an Agent Fleet run beyond Max quota (€0, €20, or €50)?

**Constraints**
20. What do you want to do on mobile (capture only, search, or browse the graph)?
21. Which IDE, laptop (OS, RAM), and phone do you use? *(Determines permissible local model size.)*
22. What monthly budget and maintenance time can the system consume?
23. Should other domain experts (advisor, research group) get access?

---

## 11. The Starter Prompt

Verify Zotero, `git`, Python (≥ 3.11), and Claude Code are installed. Create an empty directory with `ANTWORTEN.md`, open it in your IDE, and paste the starter prompt:

```text
You are helping me build a personal research system for scientific papers.
I study physics, know Python basics, and am not a software developer.
My answers to the pre-flight questions are in ANTWORTEN.md. Read them first.

TERMINOLOGY (use exactly as defined)
Agent: an AI instance performing a task with tools. Sub-agent: an agent started by another for a bounded sub-task. Orchestration: a lead agent splits the task, assigns sub-agents, and merges verified outputs. Agent fleet: many independent agents incurring API spend beyond the subscription. Machine verifier: a non-AI program classifying output as true or false. Domain experts: humans. Never write "team" when referring to agents.

GOAL: seven functions
1 Evidence-backed search, 2 Maxims and hypotheses, 3 Claims from papers, 4 Knowledge graph (machine-readable and visual), 5 Knowledge linter, 6 Potential radar, 7 Agent traffic light.
My subscription: Claude Max. Every function must be demonstrable with a single agent in a local Claude Code session.

ARCHITECTURE (local)
- Collect: Zotero (with Better BibTeX if needed). Read via Zotero local interface or read-only copy of zotero.sqlite; write only via Zotero API.
- Knowledge: git repo of readable Markdown + YAML files (Obsidian-compatible): papers/, claims/, hypotheses/, maxims.md, concepts/. Single source of truth; every index (search, embeddings, graph) is derived and rebuildable. .gitignore must exclude *.pdf, *.db, *.sqlite, lancedb/, .venv/, and secret files from the start.
- Tools: custom Python MCP server (official MCP SDK) for Claude Code.
- AI: Claude Code via subscription. No part requires an AI API key except an Agent Fleet under Rule 10.
- Optional (Stage 7): Vercel + Neon web app with auth, no AI key, Client Upload to Vercel Blob.

RULES. Principle: AI drafts and proposes; truth is governed by evidence, machine verifiers, and me.
1. Mandatory citation proof: every factual claim carries a verbatim quote, citation key, and page. Deterministic code verifies verbatim existence after cleaning line breaks and hyphenation; unverified statements are flagged; responses separate "Evidenced" from "Inference".
2. If all search hits fall below threshold, respond "Nothing found."
3. Numbers, units, and uncertainties are processed by Python (astropy.units/pint, uncertainties), not by the AI.
4. Extracted claims and rules stay candidates until I approve them, recording source, quote, type, status, and approval timestamp.
5. Maxims govern methodology, never conclusions. Create CLAUDE.md embedding @maxims.md at startup.
6. Hypotheses: mandatory falsification criterion + Toulmin fields (claim, grounds, warrant, backing, qualifier, rebuttal). Competing hypotheses are tested in an ACH Matrix against shared evidence. Bayesian comparison (PyMC, emcee, dynesty) on request only. Anti-echo-chamber: actively search counter-evidence; flag unchallenged hypotheses as untested; support Counter-Probe with/without maxims.
7. Knowledge graph: fixed edge types (supports, contradicts, requires, measures, cites, generalizes) + Obsidian [[ID]] links. Deterministic Python MCP queries for (a) hypothesis neighborhood and (b) chronological timeline, plus single-file local HTML map on request.
8. Knowledge linter without AI, staged: units/algebra (astropy.units/pint, SymPy), SHACL graph rules (pySHACL), numeric/logic contradictions (Z3), Lean 4 + Mathlib/Physlib on request. AI translates and explains, never decides.
9. Potential radar: matches open problems (NASA ADS, Astro2020, arXiv, review open questions, own hypotheses) across 5 cited criteria; outputs smallest verifiable contribution. "Novel" only means nothing was found.
10. Agent traffic light: single agent default; sub-agents only for independent verifiable splits; agent fleet only with machine verifier + spend cap + stopping condition + explicit user approval after upfront estimate.
11. Third-party PDFs and unpublished personal drafts must never be publicly accessible.

TECH SUGGESTIONS (verify maintenance status before adoption)
Full text: PyMuPDF for page numbers/quotes; prefer arXiv LaTeX for formulas, else Docling or Marker. Search: SQLite FTS5 + sqlite-vec or LanceDB, local embedder + reranker sized to RAM, storing model name per vector. Graph: NetworkX + pySHACL. BibTeX: Zotero or doi.org.

WORKFLOW
- Step 1: Summarize ANTWORTEN.md in 5 lines, flag contradictions/gaps, ask <= 3 clarifying questions with recommended defaults.
- Step 2: Propose Stage 1 plan & directory layout; wait for approval.
- Step 3: Build Stage 1 with tests (5 benchmark queries, zero-hit refusal test, mutated-quote flag test, index rebuild test).
- Use established tools where sufficient; build only what connects, verifies, or weighs knowledge.
- Proceed stage by stage (2..7) only after approval and acceptance tests.
- Maintain README.md (setup, daily workflow, tested backup/restore, troubleshooting). Write readable Python with brief inline definitions of technical terms and report built items, exact commands, and next steps after each milestone.
```

---

## Tools and Sources *(Page 20 Appendix)*

- **Zotero:** [zotero.org](https://zotero.org) · Storage pricing: [zotero.org/storage](https://zotero.org/storage)
- **zotero-mcp (Path A):** [github.com/54yyyu/zotero-mcp](https://github.com/54yyyu/zotero-mcp)
- **PaperQA2 (citation-backed reference, requires API key):** [github.com/Future-House/paper-qa](https://github.com/Future-House/paper-qa)
- **Official Python MCP SDK:** [github.com/modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk)
- **Physlib & Lean:** [github.com/leanprover-community/physlib](https://github.com/leanprover-community/physlib) · [lean-lang.org](https://lean-lang.org)
- **pySHACL, Z3, Astropy:** [github.com/RDFLib/pySHACL](https://github.com/RDFLib/pySHACL) · [github.com/Z3Prover/z3](https://github.com/Z3Prover/z3) · [astropy.org](https://astropy.org)
- **ExoFOP & Research Notes of the AAS:** [exofop.ipac.caltech.edu/tess](https://exofop.ipac.caltech.edu/tess) · [journals.aas.org/research-notes](https://journals.aas.org/research-notes)
- **Multi-Agent Token Costs:** Anthropic, *"How we built our multi-agent research system"* — [anthropic.com/engineering/multi-agent-research-system](https://anthropic.com/engineering/multi-agent-research-system)
- **NASA ADS, OSF, dynesty, emcee:** [ui.adsabs.harvard.edu](https://ui.adsabs.harvard.edu) · [osf.io](https://osf.io) · [dynesty.readthedocs.io](https://dynesty.readthedocs.io) · [emcee.readthedocs.io](https://emcee.readthedocs.io)
- **Obsidian & Docling:** [obsidian.md](https://obsidian.md) · [github.com/docling-project/docling](https://github.com/docling-project/docling)
- **Vercel Blob Pricing & Limits:** [vercel.com/docs/vercel-blob/usage-and-pricing](https://vercel.com/docs/vercel-blob/usage-and-pricing)

*(Numbers and prices in original document as of November 2026; verify live pricing before making commitments.)*
