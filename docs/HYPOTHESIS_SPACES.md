# Hypothesis Spaces, Branches, Sharing and Guest Questions — Design Review

*For maintainers and contributors. Status of each part is tracked in [`FEATURES.md`](FEATURES.md) (CT-038, CT-B01–CT-B13).*

## 1. The use case as stated

A project holds documents and one or more lists of hypotheses (own, collaborators', the AI's). Hypotheses change over time, have versions and scenarios. Several projects can be merged into a larger project that behaves like its own branch, so questions can be asked across them without colouring any single project. Projects or hypothesis spaces can be shared so others challenge them, up to fully public spaces that frontier providers may also read. Outsiders can ask questions of our document base with their own hypotheses, and it stays visible which of our hypotheses they refer to or want to change.

## 2. Challenges to the use case

| Assumption | Problem | Decision |
| :--- | :--- | :--- |
| "Outsiders can query our documents" | Any answer quotes the documents. A guest question against a RED paper leaks it through the answer, even if the paper itself is never shown. | Guests only ever query CLEAR/GREEN items. The filter applies to retrieval, not only to display. |
| "Guests can change our hypotheses" | Direct edits by strangers destroy attribution and invite vandalism. | Guests never edit. They submit a *proposal* (new hypothesis, or a change to an existing one by ID) into a quarantine inbox. The owner accepts, which creates a new version with `derived_from` and the guest as author. |
| "Merging projects" | Two sources can contain the same paper with different metadata, or hypotheses with the same ID. | Already handled by Bridges: sources are read-only, IDs are remapped, new work lives only in the bridge. Missing: a view of what came from where and where sources disagree (CT-B03). |
| "Open the space to frontier providers" | Once public, priority is gone if no record exists. | Require a priority record (hash + trusted timestamp) before a space can become public (CT-B05). |
| "Versioned hypotheses" | Git history alone is invisible to most researchers and absent in non-git vaults. | Every save keeps the previous file in `hypotheses/_history/<ID>/` and the card shows a navigable timeline (built, CT-038). |
| "Scenarios" | Easily becomes a second, competing data model. | A scenario is just a named set of hypotheses assumed true; the consequence engine already simulates one change at a time and can take a set (CT-B02). |
| "Researchers will keep things private" (core hypothesis) | Funders increasingly mandate open sharing. | Privacy is a per-item choice, never forced; see [`PHILOSOPHY.md`](PHILOSOPHY.md). |

## 3. Data model (what exists, what is planned)

- **Hypothesis file** (`hypotheses/<ID>.md`, built): statement, falsification condition, Toulmin fields, status, TLP, competing group, depends/conflicts, plus provenance: `author`, `last_edited_by`, `created_at`, `updated_at`, `version`, `change_note`, `author_context`, `source_refs`, `derived_from`.
- **Document reference** (built): `[[PAPER]]`, `[[PAPER]] p.4`, `[[PAPER]] p.4 ¶3 — note`. Paragraph numbers follow the reader (page text split on blank lines). No quoted text is stored with a reference; the card reads it from the archived page. Word-for-word evidence remains the job of verified claims.
- **History** (built): `hypotheses/_history/<ID>/vNNN.md`, never loaded as live hypotheses, never overwritten.
- **Hypothesis space** (planned): a named list inside a project (`spaces/<name>.yaml` listing hypothesis IDs), so one project can hold "main" and "scenario" lists over the same documents.
- **Guest proposal** (planned): `inbox/guest/<id>.md` with guest identity, referenced hypothesis IDs, proposed change, question, and the evidence they cite; status `pending | accepted | rejected` with owner note.

## 4. Guest access flow (planned)

1. Owner creates a guest link for a project: scope (which spaces), allowed levels (CLEAR, optionally GREEN), expiry, rate limit.
2. Guest sees the hypothesis cards and documents in scope, asks a question and optionally attaches a hypothesis (new or "change H-002").
3. Retrieval runs over the filtered corpus only; the answer separates verified evidence from AI synthesis as everywhere else.
4. The proposal lands in the owner's inbox with a clear diff against the referenced hypothesis.
5. Accepting creates a new version (`derived_from`, guest as author, PROV-O record).

Hosting is an owner decision: local tunnel (simple, machine must be on), lab server, or a relay. The app must stay usable without any of them.

## 5. PDF annotation and graph

- Built: paragraph references (📌) from the reader, paragraph numbers, references shown on the card and in the reader, clickable consequence graph with legend.
- Planned: attach a PDF to an existing paper; place a hypothesis on a PDF region like a signature field (stored as W3C Web Annotation with page + text-quote selector); document-level hypotheses shown as a band over the document; project-wide graph where 📌 references are edges.

## 6. Risks we accept for now

- Paragraph boundaries from extracted text are approximate; a different extractor (GROBID, PyMuPDF) may renumber paragraphs. References then show "this paragraph does not exist" rather than pointing at the wrong text.
- History is per file. Renaming an ID by hand breaks the link to its history.
