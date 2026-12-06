# Plan: the right amount of information at every zoom level, relations as things of their own, and one knowledge graph behind the picture

Status: proposal, 2026-12-06 (owner request; backlog CT-B37, CT-B38, CT-B39). Companion to [`GRAPH_MODULE_PLAN.md`](GRAPH_MODULE_PLAN.md).

Owner, 2026-12-06: "In total the graph looks very dense. Shouldn't we allow zooming, and show or hide information depending on the zoom level? Couldn't showing the right information density be an extremely good quality mark and a unique strength of our graph? A live AI could help, optionally." And: "When I click a node, its links should become wider so I can click the link itself and describe the relation between connected documents, as an entity of its own. Also think about how the graph we draw for people can be kept in the background as one or more knowledge graphs, so that machines can work with it well: vector database, knowledge graph, NoSQL database and so on."

## 1. Information density as a measured quality (CT-B37)

### 1.1 Why this can be our strength

Most graph tools show everything and let you zoom the pixels. The result is the "hairball": past roughly fifty nodes nobody can read it. Three proven ideas are rarely combined:

- **Overview first, zoom and filter, then details on demand** (Shneiderman 1996).
- **Semantic zoom**: what is drawn changes with the zoom level, not only its size (Perlin & Fox 1993). Maps do this: countries, then cities, then streets.
- **Degree of interest**: an item's importance is its own weight minus its distance from what you are looking at (Furnas 1986, "fisheye views").

What makes it ours: we can **measure** density and **check** it, as we already do for the 150-word budget per screen. The promise "the map never shows more than you can read, and never hides what speaks against you" can be tested by verify-ui on every change. That is a quality mark others cannot simply claim.

### 1.2 One rule above all: density reduction must not hide counter-evidence

Hiding things to make a map calm can hide what is inconvenient. That would build confirmation bias into the tool, which contradicts the falsification-first method (CLAUDE.md §2.3). So:

- **Contradictions are never hidden at any zoom level.** When details collapse, a contradicting link becomes a red count on the aggregate ("1 contradicts"), never nothing.
- **Every hidden thing is counted where it was hidden** ("12 quotes hidden at this zoom · zoom in or open the list").
- **Code decides what is shown, never an AI** (see 1.6). The same zoom level always shows the same things.

### 1.3 Four zoom levels, switched by fixed thresholds

Fixed levels, not a continuous fade, in line with the deterministic rule for scroll stories (CLAUDE.md §4.8):

| Level | What you see | Labels |
|---|---|---|
| **Overview** (whole project) | Hypotheses as status circles; documents grouped ("7 documents"); links between groups bundled and counted ("3 support · 1 contradicts") | Short hypothesis titles only |
| **Structure** | Every document as a page icon with its key; claims as small bubbles without text; notes as a violet count on their document | Hypotheses and documents |
| **Reading** (today's map) | Everything, three-line labels | All, with collision rules (1.4) |
| **Detail** (one neighbourhood) | The quote snippet in each claim bubble, page numbers on links, note text | All, longer |

Controls: mouse wheel and pinch, buttons "Zoom in", "Zoom out", "Fit", keys + and −, and a small level indicator ("Overview · Structure · Reading · Detail") that can also be clicked. In full screen, an optional mini map for large projects. No animated zoom when the system asks for reduced motion.

### 1.4 A label budget instead of overlapping text

- Labels are placed in a fixed priority order: selection, its direct neighbours, contested and refuted hypotheses, other hypotheses, documents, claims, notes.
- A label that would overlap a higher-priority label or another node is not drawn. Its text stays available on hover, on keyboard focus, in the side panel and in the list view.
- The share of the map covered by text stays under a set limit per level.

### 1.5 Checks that make density measurable (verify-ui)

At every level, in both themes: no label box overlaps another label or node; the number of drawn labels stays within the budget; every contradicting link stays visible or counted; hidden items are counted on screen. Later: count edge crossings, to compare layouts with numbers instead of taste.

### 1.6 What a live AI may do here (optional, local first)

AI proposes; code decides and draws. Useful roles:

1. **Questions become lenses.** "What speaks against H-001?" or "Which documents have I not used?" becomes a deterministic filter that is shown in the Filter line and can be edited. The AI only translates the question; the query runs as code, so the picture can be reproduced.
2. **Captions for groups at the Overview level** ("three documents about centroid shifts"). Generated locally, marked "AI, not checked", cached, never shown as evidence.
3. **Candidate links** ("these two documents may disagree about the transit depth"), drawn as grey dotted "not reviewed yet" links until a person confirms them, as with candidate quotes today.

Not allowed: an AI choosing what to hide or where nodes go. That would be neither reproducible nor neutral (1.2). TLP:RED content only goes to a local model.

### 1.7 New ideas worth testing (not yet asked for)

- **Lenses as standard questions**, each a fixed query with a plain explanation: *against* (all contradictions of the selection), *fragile* (a hypothesis whose support rests on one document, one author or one dataset), *unused* (documents with no quote yet), *unchecked* (hypotheses with no counter-evidence search), *new since my last visit*. They report counts, never a computed "strength".
- **Time slider**: show the map as it was on a date, built from the audit log and hypothesis versions (ties in with CT-B34, project history).
- **Focus and context**: around the selection, neighbours are drawn larger and further items smaller, instead of only fading.
- **The reader and the map follow each other**: the page open in the reader is marked on the map, and selecting a link opens the page that justifies it.
- **Density as a reported figure**: the Check step can say "your map has 4 places where labels collide" like it reports missing falsification conditions.

## 2. Relations as things of their own (CT-B38)

### 2.1 In the picture

- Every link gets an invisible, wide hit area (about 14 px) under the visible line, so it can be clicked and hovered without precision.
- When a node is selected, its links become wider and keyboard reachable (Tab moves from node to its links), with a hover text such as "C-004 contradicts H-001 · kim2025, page 6".
- Clicking a link selects it (same halo rules as nodes; Esc and empty space clear it). A second click opens what justifies it: the quote and page for quote links, the note for note links.
- At the Detail level, the relation type is written at the middle of the line.

### 2.2 In the side panel

A relation card, like the hypothesis card: type in plain words; from and to; **basis** (the quote and page, or "no basis recorded yet"); who created it, when, last change and change note; reviewed or not; privacy level; a free description; how sure it is, in words (the Toulmin qualifier: "probably", "in this sample only"), never a number we cannot justify; and other relations between the same two items.

### 2.3 Links between documents

New, because the owner wants to describe how documents relate: *extends*, *confirms*, *disagrees with*, *uses data from*, *replicates*, *responds to*, *same dataset as*. These come from the Citation Typing Ontology (CiTO, part of the SPAR ontologies), so they mean the same thing outside our app. A document-to-document relation should name the passage that shows it (page or paragraph); one without it is drawn as "not justified yet".

### 2.3a Direction, strength and conjectures (owner answers, 2026-12-06)

- **Direction.** Every relation is either directed ("C-004 contradicts H-001", "kim2025 extends vega2023") or undirected ("same dataset as", "related to"). Directed links keep a direction mark; undirected links have none. The type fixes the default; the researcher can only choose where the type allows both.
- **Strength.** The owner wants to record how strong a relation is ("strong or weak evidence"). Proposal: three words plus "not rated": *strong*, *moderate*, *weak*, each with a required one-line reason ("independent replication with n = 400", "single observation, no error bars"). The levels follow the idea of the GRADE scale for certainty of evidence, simplified. Code never computes a strength; a person sets it and gives the reason, and the history keeps who changed it. In the picture, strength is the line width (three widths), the type is the line style, and for or against is the colour, so each visual channel has one job.
- **Conjectures.** A relation without a quoted basis is allowed and is called a **conjecture**: drawn thin and dashed, labelled "conjecture" in the card, and listed by the Check step so it can be backed or dropped. It never counts as evidence in the hypothesis matrix.

### 2.4 Storage, still plain text

Today a link is an attribute inside the claim or hypothesis file. Proposal:

- Every relation gets a stable ID (`R-001`).
- Simple links stay where they are.
- A relation with a description, a basis or a document-to-document type gets its own file, `relations/R-001.md`, with YAML frontmatter (`from`, `to`, `type`, `directed`, `strength` with `strength_reason`, `basis` with quote, page and document hash (empty for a conjecture), `qualifier`, `tlp`, `created_by`, `created_at`, history) and a Markdown body for the description. Obsidian-compatible, rebuildable, versioned in Git like everything else.
- The linter gets rules: a relation needs a known type and existing ends; a "disagrees with" between documents without a basis is a warning.

## 3. One knowledge graph behind the picture, for machines (CT-B39)

### 3.1 Principle: one model, several projections

The Markdown vault stays the only source of truth (CLAUDE.md §2.1). From it, code builds one typed graph; the map for people, the export for other systems and the indices for AI are all **projections** of that graph, rebuildable at any time. The map must never contain knowledge the machine graph lacks; only positions and view settings belong to the picture alone.

### 3.2 Several graphs, kept apart but joinable

| Graph | Contents | Standard vocabulary |
|---|---|---|
| Evidence | documents, pages, claims, hypotheses, notes, and how they support or contradict | Web Annotation, own small vocabulary (GRAPH_MODULE_PLAN §2.1) |
| Citation | document-to-document relations | CiTO |
| Concepts | terms and how they relate | SKOS |
| Provenance | who did what, when, with which tool or model | PROV-O |
| View | positions, groups, zoom (not knowledge) | none, stored per user |

In RDF these are named graphs; in the property-graph model they are labelled subsets. Either way one query can cross them ("which hypotheses rest on documents that a later document disagrees with?").

### 3.3 Storage layers, smallest first

1. **In memory** (exists, `graph.py`): enough for one project.
2. **SQLite** (exists for search): node and edge tables; paths through recursive queries. One file, no server, rebuildable. This is the default for queries and for the MCP server.
3. **Semantic layer, optional**: the JSON-LD export (CT-B36 stage 0) loaded into an embedded RDF store (for example Oxigraph through `pyoxigraph`: SPARQL, RDF 1.2 statements about statements, no server) for users and machines that speak linked data, and for SHACL validation of the whole graph. RDF 1.2 can attach provenance and a qualifier to a single link, which fits relations as things of their own.
4. **Vectors, optional** (search exists with the embedding model recorded per vector): one vector per paragraph, claim, hypothesis and note, in a disposable index (sqlite-vec or LanceDB). Uses: find candidate quotes, candidate links between documents, near-duplicate hypotheses, and retrieval for Ask AI.
5. **Graph retrieval for AI**: find by meaning (vectors), widen along the graph (hypothesis → claims → pages), answer only with verified quotes, and show the path. The graph gives each answer its provenance; the vectors only find the starting points.
6. **MCP tools** on the same graph: neighbourhood, path between two items, the lenses from 1.7, export. Agents then work on structured data with IDs and provenance, not on screenshots.

### 3.4 What we should not do, and why

- **No separate graph database server** (for example Neo4j) for now. Our projects have hundreds to tens of thousands of items, which SQLite and an embedded store handle. A server adds installation work, breaks the "one folder, runs offline" promise, and becomes a place where TLP:RED could leak. Reconsider only if a lab wants one shared graph across many projects, and then as an optional adapter.
- **No document database (NoSQL)**: the Markdown files already are the document store; a JSON cache of them is the same thing, rebuildable.
- **Vectors are as private as their text.** Text can be partly recovered from embeddings, so a vector of a TLP:RED paragraph is TLP:RED: computed only locally, stored only locally, never in an export. Every index is split or filtered by privacy level.

## 4. Order of work

1. CT-B38 first, small part: wide hit areas, clickable and keyboard-reachable links, the relation card read-only (uses data that exists).
2. CT-B37: zoom with fixed levels and the label budget, with the verify-ui density checks in the same change.
3. CT-B39: SQLite node/edge tables and MCP graph tools, together with the CT-B36 export (stage 0).
4. CT-B38 rest: relation files, document-to-document types, the linter rules.
5. Lenses (1.7), then the optional AI roles (1.6) after measuring that the deterministic version is not already enough.

## 5. Owner answers and remaining question (2026-12-06)

1. *Public promise?* Owner: avoid standing phrases; take it up only if it is a real strength. Decision: "contradictions are never hidden, hidden things are always counted" is an internal rule enforced by verify-ui. It appears in public text only once the checks exist and pass, and then as a statement with its check, not as a slogan (CLAUDE.md §6.3).
2. *Relation types?* Owner: direction (directed or undirected) and strength (strong or weak evidence). Built into 2.3a.
3. *Relations without basis?* Owner: yes, as conjectures. Built into 2.3a.
4. *Embedded RDF store?* Recommendation: no extra dependency now. Linked data stays an export (JSON-LD file) that RDF tools can load themselves; an embedded store comes only when a user or partner needs SPARQL queries inside the app.

## Sources

- Shneiderman, B. (1996). The eyes have it: a task by data type taxonomy for information visualizations. IEEE Symposium on Visual Languages.
- Perlin, K., & Fox, D. (1993). Pad: an alternative approach to the computer interface. SIGGRAPH.
- Furnas, G. W. (1986). Generalized fisheye views. CHI.
- Holten, D., & van Wijk, J. J. (2009). Force-directed edge bundling for graph visualization. EuroVis.
- Peroni, S., & Shotton, D. (2012). FaBiO and CiTO: ontologies for describing bibliographic resources and citations. Journal of Web Semantics.
- W3C: PROV-O (2013), Web Annotation Data Model (2017), SKOS (2009), SHACL (2017), RDF 1.2 Concepts (working draft).
- Morris, J. X., et al. (2023). Text embeddings reveal (almost) as much as text. EMNLP.
