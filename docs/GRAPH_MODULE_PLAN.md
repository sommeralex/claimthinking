# Plan: the evidence graph as an open-source module for other document systems

Status: proposal, 2026-12-06 (backlog CT-B36). Owner request: "Make a plan for how our graph view, for every phase (2D, 3D, VR), and the way it lets people see and edit knowledge, could be offered as a framework and open-source module for existing document management systems. And whether we should."

## 1. Should we? Yes, but not yet, and not as a drawing library

**What is worth sharing is not the drawing.** Mature open-source libraries already draw graphs: Cytoscape.js and sigma.js (with Graphology) in 2D, three.js and 3d-force-graph in 3D and VR. We would not beat them, and competing with them would eat a two-person team. What no document system offers is the *meaning* our graph carries:

- a claim is a word-for-word quote with page, document hash and a verification result made by code, not by AI;
- a hypothesis states what would prove it wrong, has a status that weighs contradictions more than support, and stays "untested" until counter-evidence was searched;
- notes, hypotheses and documents keep their provenance (who, when, from which paragraph, which version);
- a privacy level (TLP) on every item decides what may leave the computer.

That model, plus a way to see and edit it, is the module. The rendering is a replaceable layer on top.

**Reasons for:** more researchers reach the method through tools they already use; outside use finds weak spots in the model early; an open format makes Claimthinking easier to trust and to leave, which helps adoption.

**Reasons against, and how we answer them:**

| Risk | Answer |
|---|---|
| The 2D graph is not stable yet (owner review 2026-12-06, CT-B35). Publishing now would freeze mistakes. | Publish nothing before graph phase 1b is done and used for a while. |
| Maintenance: a public API is a promise. | Start inside this repository; promise stability only for the data format first, and only from version 1.0. |
| Privacy cannot be enforced inside someone else's system. | The module never sends data anywhere itself. Adapters declare which privacy levels they may handle; TLP:RED data is refused by any adapter that talks to a non-local endpoint, with a test for each adapter. The limits are written in the README, not hidden. |
| A host system could mark claims "verified" without checking. | "Verified" is not a flag but a record: method, checker version, document hash and time. Viewers show unverified or unsigned results as unverified. |
| Focus: the core product is not finished. | Every step below must also improve Claimthinking itself (we use the module ourselves), or it waits. |

**Recommendation:** yes, in stages, with a clear trigger for going public: one real external system that wants to use it, and the 2D graph accepted by the owner.

Information density, relations as their own items and the knowledge graph behind the picture are planned in [`GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md`](GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md) (CT-B37 to CT-B39); the module's core (§2.2) should carry the zoom levels and the relation model from the start.

## 2. What the module consists of

```
evidence-graph format   (open data standard, versioned, with validation)
        │
evidence-graph core     (no screen: load, validate, filter, select, edit with undo, layout)
        │
renderers               2D SVG (accessible, default) │ 2D WebGL for large graphs │ 3D │ WebXR
        │
host adapters           Markdown folder (Obsidian, Claimthinking) │ Zotero │ Paperless-ngx │ Nextcloud │ Hypothes.is
        │
verifier service        (Python, from Claimthinking: quote check against the archived page text)
```

### 2.1 Format: build on standards, invent only what is missing

- Documents: Dublin Core terms and CSL-JSON for citations; SHA-256 of the file.
- Places in documents: W3C Web Annotation selectors (TextQuoteSelector with page, FragmentSelector for image regions), as our notes already export (`annotations.to_web_annotation`).
- Provenance and versions: W3C PROV-O.
- Rules ("a hypothesis needs a falsification condition", "a claim needs a quote and a locator"): W3C SHACL shapes, which `linter.export_shacl_shapes_ttl` already produces.
- Our own additions, kept small and documented: hypothesis (statement, falsification condition, Toulmin fields, status, counter-evidence checked), claim verification record, fixed edge vocabulary (supports, contradicts, cites, requires, measures, generalizes, qualifies, rebuts, note on, concerns, combined from), TLP level on every item.
- Serialisation: JSON-LD, so the same file reads as plain JSON and as linked data. Our Markdown vault stays the source of truth; the format is an exchange layer that can be rebuilt from it.
- A conformance suite: sample graphs plus expected validation results, so other implementations can prove they read the format correctly.

### 2.2 Core: everything except the pixels

TypeScript without DOM access, so it runs in a browser, in Node and inside host plugins:

- load and validate the format; report problems in plain words;
- filters (privacy level, notes on/off, unreviewed items, focus on one hypothesis) and a selection model that can always return to "nothing selected" (lesson from CT-B35);
- edits as commands with undo and redo (add document, hypothesis, note; link; remove with confirmation); the core returns proposed changes, and the host decides whether to save them;
- view state (positions, groups, zoom) kept apart from knowledge, stored by the host or locally;
- deterministic layout (same input, same picture), so screenshots and teaching material stay stable;
- events for the host: selected, open source, change proposed.

### 2.3 Renderers: one state, several views

- **2D SVG** (today's graph, extracted): keyboard reachable, screen-reader labels, legend generated from the vocabulary, themeable through CSS variables (our design tokens).
- **2D WebGL** for thousands of nodes, built on sigma.js rather than our own code.
- **3D** on three.js / 3d-force-graph, as an optional package and only after a measured comparison with 2D (CT-B31). Evidence so far: 3D helps some path-tracing tasks but adds occlusion.
- **WebXR** on top of the 3D renderer (CT-B32), optional; a VR study found more presence but less learning, so it must prove itself on real research tasks.
- Every renderer also offers a list view of the same data (accessibility, and a fallback when a picture does not help).

### 2.4 Embedding in other systems

- A Web Component `<evidence-graph src="…">`, usable in any web page or framework.
- An iframe embed for systems that cannot load scripts into their pages.
- Adapters, one per system, each with the same small interface (list documents, read page text, read and write notes and hypotheses, report privacy capability). Likely order by fit:
  1. a plain Markdown folder (Claimthinking's own vault; Obsidian vaults are the same idea), because it needs no server;
  2. Zotero (Web API; researchers already keep their PDFs and notes there);
  3. Hypothes.is (Web Annotation is already our note format);
  4. Paperless-ngx and Nextcloud (REST and WebDAV), for labs and archives.
- The verifier stays a service: hosts send a quote, a locator and the document hash, and get a verification record back. Local by default; TLP:RED never goes to a remote verifier.

## 3. Stages

| Stage | What | Done when |
|---|---|---|
| 0 — now | Finish 2D in Claimthinking (CT-B35, graph phase 1b). Write the format as an export of today's graph (`/api/graph/export`), with JSON Schema and SHACL shapes. | Owner accepts the 2D graph; export validates; round trip vault → format → vault loses nothing. |
| 1 — extract | Move core and SVG renderer into `packages/evidence-graph/` in this repository; Claimthinking uses it itself. Conformance suite. | Claimthinking runs on the package with no visible change; verify-ui stays green. |
| 2 — first outside use | One adapter for one real partner system; publish 0.x as a preview with honest limits. | An outside person uses it on their own documents without our help. |
| 3 — more views | 3D and WebXR renderers as optional packages, each after a measured comparison with 2D on real tasks. | Measured results recorded, not assumed. |
| 4 — 1.0 | Stability promise for the format; separate repository only if outside contributors need it. | Two independent systems read and write the format. |

## 4. Decisions needed from the owner

**Decided by the owner on 2026-12-06 (all recommended options):** (1) yes, no public release before the 2D map is accepted and one partner system is interested; (2) Zotero first; (3) MIT, as for the whole repository; (4) the module is called `evidence-map` (availability on npm and GitHub to be checked before the first publication); (5) the two authors maintain it, marked as a preview without guarantees until 1.0. The questions as they were asked:

1. Is the trigger right: no public release before 2D is accepted and one partner system is interested?
2. Which partner system first: Zotero, Obsidian, Paperless-ngx, Nextcloud, or one your lab or Matthias's network already uses?
3. Licence: MIT as today, or Apache-2.0 for the module (adds an explicit patent grant, which some institutions require)?
4. A name for the module that is generic and not a third-party brand (CLAUDE.md §4.5).
5. Who maintains it once outsiders depend on it?
