# Positioning: what researchers need that does not exist yet, how we differ, and who we fit with

Status: analysis, 2026-12-06 (owner request), expanded 2026-12-25 (OpenAI Voyager / Mistral Discovery / Mistral Vibe & DACH Decision Intelligence positioning). Backlog: CT-B40 to CT-B42, CT-B103 to CT-B115. Companions: [`PROPOSAL_REVIEW_AND_STRATEGY.md`](PROPOSAL_REVIEW_AND_STRATEGY.md) §3, [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md).

**Sources and their reliability.** Denario was read from its paper (arXiv 2510.26887, HTML version; the 272-page PDF was too large to fetch, so some sections are known only from summaries and are marked). OpenAI Voyager / GPT-Ada, Mistral Discovery / Mistral 5 / Mistral Vibe, DACH Board Portals, Decision Intelligence SaaS, BJR (§ 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG), EU AI Act Art. 50, and BVergG 2026 were checked via web search on 2026-12-25. Remaining statements come from earlier assistant knowledge and must be re-checked before public use or funding proposals.

## 1. What researchers need most and cannot get today

Owner's hypothesis (2026-12-06): besides working offline with AI, the biggest need is to work with knowledge and see it, so that new hypotheses can be derived from it. Ordered by impact:

| # | Need | What exists | The gap |
|---|---|---|---|
| 1 | **Derive new hypotheses from what I already know, with a traceable basis** | "AI scientist" systems generate ideas from a model's general knowledge and a literature search (Denario, Google's AI co-scientist, Sakana's AI Scientist) | The idea's basis is a chat or a model, not the researcher's own checked evidence. Nobody shows *where in my material* a new idea comes from. |
| 2 | **Trust every statement down to the page** | Answer engines with citations (Elicit, Consensus, NotebookLM, PaperQA2, OpenScholar) | Citations are links, not checks; a wrong or altered quote looks the same as a right one. |
| 3 | **Use AI on unpublished work without giving it away** | Cloud tools; local chat apps without research structure | We know of no research workbench that checks this per item and shows where the text goes. |
| 4 | **Find what speaks against my idea** | scite shows supporting and contrasting citation statements across the literature | Not for the researcher's own hypotheses and private documents; chat tools tend to confirm. |
| 5 | **Work as a team and show reviewers the chain of proof** | Shared Zotero libraries, Obsidian vaults, Overleaf | The reasoning between documents and conclusions is not shared in a checkable form. |

Need 1 is where the owner's hypothesis and the gap meet. Our graph can make it concrete with deterministic mechanisms, before any AI:

- **Open triangles (literature-based discovery).** If document 1 links A to B and document 2 links B to C, but nothing links A to C, then "A relates to C" is a candidate hypothesis with a visible basis: two quoted passages. This is Swanson's ABC model (1986: fish oil and Raynaud's disease, found by connecting two literatures that did not cite each other). In our graph it is a query over concepts and claims, so it shows its basis and can be reproduced.
- **Contradictions as research questions.** Two verified quotes that contradict each other mark a place where a new hypothesis is needed ("both hold under condition X").
- **Fragile support.** A hypothesis resting on a single document, author or dataset suggests the next experiment or search.
- **Combining hypotheses** (exists: Combine) and **summaries as a basis** (CT-B28), always linked to their sentences.

A local AI can then *word* such candidates and propose a falsification condition; the basis stays the quoted passages, and the candidate stays "AI proposal, not checked" until a person accepts it.

## 2. Denario (arXiv 2510.26887): how we differ and how we fit together

Denario (Villaescusa-Navarro et al., Flatiron Institute and others; PRX Intelligence 1, 021001, 2026) is "an AI multi-agent system designed to serve as a scientific research assistant", built on AG2 and LangGraph. Modules: Idea (an idea maker and an "idea hater"), Literature (novelty check via Semantic Scholar), Methods, Analysis (writes and runs code, makes plots), Paper (writes LaTeX) and Review. It works with Markdown and LaTeX files (`input.md`, `idea.md`, `literature.md`, `methods.md`, `results.md`, `paper.tex`). It uses cloud models (OpenAI, Google, Anthropic, Perplexity, Mistral OCR). Code: github.com/AstroPilot-AI/Denario.

| | Denario | Claimthinking |
|---|---|---|
| Goal | From an idea to analysis and a paper draft | From documents to checked evidence and testable hypotheses |
| Knowledge structure | Files per step; no knowledge graph described | A graph of documents, quotes, hypotheses, notes and links, built from plain text |
| Quotes | Not checked mechanically; the authors write "a human expert should always check the codes and claims made by Denario written papers" (Sec. 6.2) | Every quote checked against the archived page text by code |
| Criticism | An "idea hater" agent and a referee agent | A falsification condition per hypothesis, counter-evidence search, hypothesis matrix (ACH) |
| AI | Cloud models; no privacy discussion found in the parts read | Local models first; private items never leave the computer |
| Who decides | Agents run the steps; a person can step in | The researcher; AI proposes, code checks |

**Where we fit together (the strongest integration):** Denario starts where we stop, and its own paper names the step we automate.

1. **Claimthinking → Denario:** export a checked hypothesis (statement, falsification condition, verified quotes with pages) as Denario's `input.md` / `idea.md`, so its analysis starts from checked evidence instead of a prompt.
2. **Denario → Claimthinking:** import Denario's ideas as "AI proposal, not checked" and its literature list as candidate documents.
3. **Check Denario's drafts:** run our quote verifier over the claims and citations of a Denario paper draft; report which quotes are found on the cited page.
4. **Privacy:** Denario sends text to cloud models, so the bridge only passes TLP:CLEAR (and TLP:GREEN with approval) items, enforced in code (tlp-guard).

## 2a. Dec 2026 Frontier Science Wave: OpenAI Voyager, Mistral Discovery & Mistral Vibe

Note: there is no AI product named "Mistral Voyager" (that name belongs to a tanker ship). Two closely timed announcements in December 2026 reshaped the research AI landscape:

- **OpenAI Voyager (announced 2026-12-21):** an invitation-only, gated early-access program providing vetted enterprises and labs with unreleased frontier models such as **GPT-Ada** for chip design, robotics, software engineering, and physics simulations. It reinforces Claimthinking's core thesis in [`PHILOSOPHY.md`](PHILOSOPHY.md): frontier synthesis is concentrating behind closed partnerships, making sovereign research tools more important rather than less.
- **Mistral Discovery (announced 2026-12-22):** Mistral AI's open-science counterweight ("in the spirit of Bell Labs", partnering with CERN, CNRS, INRIA, ASML, Samsung), releasing open benchmarks (*RiemannBench*, *CritPt v2*), reasoning traces, and locally runnable open-weight models (**Mistral 5 Flash / Nano**).
- **Mistral Vibe** (evolution of *Le Chat*, including `vibe-cli`, deep research, OCR, and managed agents): a general AI assistant and agent workspace.

**Why Claimthinking remains distinct:** Voyager and Discovery build *model engines*; Vibe builds a *general assistant*. Claimthinking sits one layer above any model as a **deterministic verification, falsification, and per-item TLP governance workbench**. Simply running a local model is no longer a differentiator on its own — Mistral 5 Nano/Flash become **inputs/engines** that make Claimthinking's offline workflow stronger (`CT-B110`).

## 2b. Enterprise & Complex Decisions (Austria / DACH / EU)

Beyond academic research, Claimthinking targets rational complex business and personal decisions where opaque, self-interested, or deferred decisions hurt organizations — detailed in [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md). In Austria, Germany, and Switzerland, the defensible niche sits between:

- **DACH Board Portals** (*Sherpany*, *Brainloop*, *Diligent*): distribute finished PDFs and manage votes, but do not verify quotes/figures, compute CBA/MCDA/game-theory models, or detect pseudo-rational weight changes. They are natural **export targets** (`CT-B114`).
- **Decision Intelligence / MCDA SaaS** (*Cloverpop*, *TransparentChoice*, *1000minds*, *Decision Lens*): structured prioritization and cloud decision logs, but without deterministic PDF page verification, local-first TLP privacy firewalls, or DACH-specific governance templates.
- **Process / Rule Engines** (*Camunda DMN*, *ACTICO*, *n8n*): built for repeatable operational rules rather than one-off strategic, investment, or research decisions under uncertainty.

Key DACH/EU adoption levers: **Business Judgment Rule (BJR)** documentation support (AT § 84 Abs. 1a AktG, § 25 Abs. 1a GmbHG; DE § 93 Abs. 1 S. 2 AktG, incl. dissenting opinions under § 84 Abs. 2 AktG), **EU AI Act Art. 50** provenance (enforced since 2026-08-02), **Austrian Public Procurement Act (BVergG 2026, effective 2026-03-01)** best-bidder traceability, and GDPR / works-council (*Betriebsrat*) compatibility via local/on-prem execution.

## 3. The wider field (verify before public use)

| Tool | What it does | Relation to us |
|---|---|---|
| OpenAI Voyager (GPT-Ada) | Invitation-only frontier model program for enterprises and labs (cloud) | Closed engine; confirms our sovereignty thesis; no open research workbench or per-item TLP layer |
| Mistral Discovery / Mistral 5 | Open-science initiative + locally runnable open-weight math/physics models (Flash, Nano) | **Direct upgrade / local engine** behind our verifier and TLP firewall (`CT-B110`) |
| Mistral Vibe | General AI assistant/agent workspace (formerly *Le Chat*, deep research, OCR, CLI) | Stronger for ad-hoc chat and synthesis; lacks deterministic quote check, ACH, and BJR audit trail |
| Sherpany, Brainloop, Diligent | DACH/global board portals for meeting packets and voting | Complementary **export targets** for finished board decision dossiers (`CT-B114`) |
| Cloverpop, TransparentChoice, 1000minds, Decision Lens | Decision logs, AHP/MCDM prioritization, capital allocation (cloud SaaS) | Overlap on MCDA/logging; lack PDF proof checks, local-first TLP, game theory/econometrics, and BJR/BVergG focus |
| Elicit, Consensus | Literature search and answers with citations (cloud) | Upstream source of candidate documents; we check their quotes |
| scite | Classifies citation statements as supporting, contrasting or mentioning | Closest to our support/contradict links, but for the public literature, not private evidence; a possible source of candidate links |
| NotebookLM | Chat over your uploaded sources (cloud) | Similar entry point, no checked quotes, no hypothesis structure, cloud only |
| PaperQA2 (FutureHouse), OpenScholar (Ai2 / UW) | Open-source retrieval and answer engines over papers | Could run locally as **candidate quote finders**; our verifier decides |
| Google AI co-scientist, Sakana AI Scientist, Denario | Agents that generate ideas and experiments | Downstream or parallel; we supply checked bases and check their output |
| ORKG (Open Research Knowledge Graph, TIB Hannover) | Research contributions as structured, comparable data | **Very good fit**: publish our checked hypotheses and claims as ORKG contributions; import ORKG comparisons |
| Nanopublications | Small signed units of a statement plus its provenance | Fits "claim + quote + hash + provenance" for publishing checked claims |
| Zotero | Library, PDFs, notes; local API in Zotero 7, Web API | **First adapter**: most researchers keep their PDFs there |
| Obsidian | Markdown notes with `[[links]]` | Same file format as our vault: already compatible |
| Hypothes.is | Web annotations | Our notes already export as W3C Web Annotation |
| OpenAlex, Crossref, Semantic Scholar | Open metadata and citation graphs | Metadata and citation links (we have DOI and arXiv lookups) |
| Argdown, Kialo | Argument maps | Import and export of pro/contra structures |
| Jupyter | Analysis notebooks | A notebook result (cell output with hash) as evidence, like a page |
| Wikidata | Shared identifiers for concepts | Map our concepts to shared IDs (SKOS) |

## 4. Where we differ, in one sentence each

1. The researcher's **own checked material** is the basis of every new idea, and the map shows that basis.
2. A quote counts only when **code** finds it on the cited page.
3. **Nothing leaves this computer without your decision, and you always see where it goes**: checked per item, so AI can be used before publication.
4. **Counter-evidence first**: every hypothesis names what would refute it, and the tool looks for it.
5. **Open formats**: plain Markdown files, W3C standards, so others can build on it (GRAPH_MODULE_PLAN).

## 5. Next steps, ordered by impact

1. **CT-B42 – Place hypotheses in documents by drag and drop** onto a paragraph, a page or the whole document (owner, 2026-12-06). It is the shortest path from reading to a linked hypothesis.
2. **CT-B40 – A "new hypothesis candidates" lens**: open triangles, contradictions and fragile support as deterministic queries, each candidate with its quoted basis; a local AI may word it. Built 2026-12-22 as *Open questions* (over phrases in verified quotes instead of concepts).
3. **CT-B41 – Denario bridge** (export checked hypotheses, import proposals, check drafts), behind the TLP guard.
4. Zotero adapter, then ORKG export.

## Sources

- Villaescusa-Navarro, F., et al. (2025/2026). The Denario project: Deep knowledge AI agents for scientific discovery. arXiv:2510.26887; PRX Intelligence 1, 021001.
- Swanson, D. R. (1986). Fish oil, Raynaud's syndrome, and undiscovered public knowledge. Perspectives in Biology and Medicine, 30(1), 7–18.
- Smalheiser, N. R., & Swanson, D. R. (1998). Using ARROWSMITH: a computer-assisted approach to formulating and assessing scientific hypotheses. Computer Methods and Programs in Biomedicine.
