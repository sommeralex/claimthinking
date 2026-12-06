# Plan: working with the evidence map over time, in scenarios and in workflows

Status: proposal, 2026-12-06 (owner request; backlog CT-B43 to CT-B47). Companion to
[`GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md`](GRAPH_DENSITY_AND_KNOWLEDGE_PLAN.md) (zoom levels,
relations as entities, the machine graph) and
[`POSITIONING_AND_INTEGRATIONS.md`](POSITIONING_AND_INTEGRATIONS.md) (hypothesis candidates).

Owner, 2026-12-06: "Think about how we should fundamentally work with evidence graphs in a new,
more modern way, also thanks to AI: filters, a scenario view, a history view (a time slider to see
how the graph developed, perhaps also into different branches) and where and how which connection
became stronger or weaker over time. Also animations when hypotheses are being checked by one or
more agents and/or people, for example that I can send a hypothesis and a workflow starts. Perhaps
borrow from n8n, but in the context of science and simple workflows."

## 0. The idea in one paragraph

Today the map is a photograph: it shows what the project knows now. Research is a film. A
researcher needs to ask the map four questions it cannot answer yet: *Show me only what matters for
this question* (lenses), *What would change if this were true or false?* (scenarios), *How did we get
here, and what changed since I last looked?* (history), and *Who is checking what right now, and what
came out?* (workflows). All four rest on one foundation that is missing: **a complete, ordered record
of every change** (an event log). Build that first; everything else is a view on it.

## 1. Foundation: one event log for everything that changes the map (CT-B44, part 1)

What exists: the DMS audit log (`.claimthinking/audit/dms_audit.jsonl`: uploads, notes), the version
files of hypotheses (`hypotheses/_history/`), proposal records, job records. What is missing:
hypothesis saves, claim creation and review, reference drops (CT-056) and link changes are not in
one ordered log. A time slider built on today's data would show a history with holes and present it
as complete, which is exactly the kind of silent error this project exists to prevent.

- One append-only file per project, `events.jsonl`: time, who (person, or "AI (model)" or an agent
  name), action, item IDs, before/after for the fields that changed, reason if given. Never edited;
  privacy level of the item it touches (a TLP:RED item's event never leaves the computer).
- Written by the same functions that write the Markdown files (one place, so no path can forget it).
- Rebuildable in part: on first start, past events are reconstructed from the version files, the
  audit log and Git history, and **marked as reconstructed**. The slider shows "history before
  6 Dec 2026 is reconstructed from saved versions and may be incomplete".
- Format: W3C PROV-O compatible (activity, agent, entity), so it can be exported with the graph.

## 2. Lenses instead of filters (CT-B43)

Classic filters hide things by type. A researcher thinks in questions. A **lens** is a saved,
named question that decides what is bright, what is faded and what is counted:

| Lens | Shows |
|---|---|
| What speaks against H-002? | H-002, every contradicting quote and its documents, plus what those documents also support |
| Rests on one source | hypotheses whose support comes from a single document |
| Not yet checked | untested hypotheses and unreviewed links |
| From this document | everything that cites, is based on or annotates one document |
| Changed since … | items with events after a date (uses section 1) |
| Mine / by person | items created or last changed by someone |

- Facets on the side (type, status, privacy, document, person, time) for people who prefer filters;
  every combination can be saved as a lens and shared as a link.
- **Rule from the density plan applies:** a lens never hides a contradiction silently. Hidden
  counter-evidence is counted on screen ("2 contradicting quotes outside this lens · show").
- AI's role: translate a question in plain words into a lens ("which hypotheses would fall if the
  Kim 2025 measurement is wrong?") and show the lens definition before applying it. The AI never
  decides what is hidden; the lens is deterministic and inspectable.

## 3. Scenario view: "what if" as a temporary branch (CT-B45)

The consequence simulation (`analyze_hypothesis_consequences`) already computes what changes if a
hypothesis changes. A scenario makes this visible on the map and comparable:

- Start: right-click (or menu) on a node → *What if … is refuted / supported / this quote is
  withdrawn / this document is retracted?* Several assumptions can be combined.
- The map shows the scenario as an overlay: items whose status would change get an outline and a
  small "before → after" label; the ranking of competing hypotheses (ACH) shows the shift.
- Side by side: "now" and "scenario" next to each other, or a slider that fades between them.
- Scenarios are saved as small files (`scenarios/S-xxx.md`: assumptions, date, author, result
  summary), never as changes to the real hypotheses. Turning a scenario into reality is an explicit
  action that writes normal versions.
- This is where new hypotheses come from (owner's thesis): a scenario that removes a contradiction
  is a candidate hypothesis, with its basis (CT-B40).

**Branches, carefully.** The owner asked about branches like in Git. Recommendation: scenarios are
the branches. A full branch model for knowledge (diverging edits, merging two lines of work) is
expensive, and merging contradicting knowledge is a research decision, not a text merge. Build
persistent, editable branches only if researchers ask after using scenarios. Existing merged
projects (bridges between projects) are shown as a second kind of line in the history view.

## 4. History view: a time slider (CT-B44, part 2)

- A slider under the map, from the project's first event to now, with marks for days that had
  changes. Dragging it redraws the map as it was then (from the event log); play button with fixed
  speed; reduced motion turns playback into steps.
- **Change feed next to it:** "Since your last visit: 2 new quotes contradict H-002 (Kim 2025 p.6),
  H-004 became private, Matthias placed H-001 on vega2023 p.3." Every line links to the item and to
  the event. An AI may summarize the feed in two sentences, marked as a summary, each claim linked.
- **Stronger and weaker over time.** Two different things must not be mixed:
  1. *Strength set by a person* (strong / moderate / weak with a reason, CT-B38): its history is
     shown on the relation card as a small step line with who changed it and why.
  2. *Weight of evidence computed by code*: number of verified supporting and contradicting quotes,
     number of independent documents, the ACH score. Shown as a sparkline per hypothesis and, on
     demand, as line width on the map over time ("thicker = more independent support").
  The second is never called "strength" or "truth"; it is a count, labelled as such.
- Lanes view for branches: the main line, scenarios and merged projects as parallel lines, like a
  Git graph, each event a dot. Only after scenarios exist.

## 5. Workflows: send a hypothesis, and a check starts (CT-B46)

The owner's example: "I send a hypothesis and a workflow starts." This is the most useful new idea
in the request, because a hypothesis is only as good as the checks it went through, and today those
checks are manual and leave no trace of their order.

### 5.1 What to borrow from n8n, and what not

| Borrow | Leave out |
|---|---|
| A workflow is a short chain of steps, drawn left to right | Hundreds of integrations, arbitrary code steps |
| Templates you start with one click | A general automation platform |
| Each run is recorded: input and output of every step can be opened | Hidden state; runs that cannot be inspected |
| A step can wait for a person (approval, review) | Background loops that run forever |
| Retry one failed step | Silent automatic retries of AI steps |

### 5.2 Steps for science (a small, fixed library first)

- **Search counter-evidence in this project** (deterministic search + local AI ranking).
- **Search outside** (OpenAlex, arXiv, Crossref): only for TLP:CLEAR items, enforced by the step.
- **Check every quote word for word** (verifier, deterministic).
- **Compare with competing hypotheses** (ACH).
- **Ask a person** (colleague reviews; becomes a task in their inbox; the run waits).
- **Ask a local AI** for a falsification test or a weak point (proposal only).
- **Decide** (a person accepts, rejects or edits; the only step that may change a status).

Built-in rules, checked in code, not by convention:
- *AI proposes, code verifies:* an AI step can never change a status or create a verified item; it
  must be followed by a check step or a person.
- *Privacy per step:* each step declares where data goes (this computer, lab server, cloud). A run on
  a TLP:RED hypothesis cannot contain a cloud step; the editor refuses it before the run starts.
- *Agent traffic light (CLAUDE.md §2.6):* steps that run several agents show a cost estimate and need
  confirmation; no fleet without a deterministic verifier and a spending limit.

### 5.3 Three templates to start

1. **Counter-evidence check** (search in project → search outside if allowed → check quotes → person
   decides). Running it sets `counter_evidence_checked` only after the person decides. This answers
   the platform's own rule that a hypothesis without a counter-evidence search stays "untested".
2. **Colleague review** (send to a person → they comment or mark quotes → author decides).
3. **Pre-submission check** (every claim in a draft verified, every hypothesis with a falsification
   condition, no private item referenced).

Stored as plain files: `workflows/W-xxx.md` (the template) and `runs/R-xxx.md` (one run, with each
step's result and who did it), so the record lives in the research folder like everything else.
Runs use the existing job manager (`jobs.py`) and inbox (`inbox.py`); no new engine.

## 6. Live activity on the map (CT-B47)

- A node that is part of a running workflow gets a slow pulsing ring and a small label in words:
  "checking quotes · step 2 of 4", "waiting for Matthias", "local AI · 12 s".
- A list "Being checked now" next to the map says the same in text (animation is never the only
  signal; screen readers and reduced motion get the text).
- When a step finishes, the changed links draw in once (a short animation, off with reduced motion),
  and the change feed gets the line.
- Only items with active work move. A map where everything pulses tells nothing.
- Several people at once: show who has which item open (presence) only after sign-in exists
  (CT-B14); until then, workflow steps assigned to a person are enough.

## 7. Order by impact, and why

1. **Event log** (section 1). Small, invisible, and everything else depends on it. Without it the
   history and the change feed would show holes as if they were the full story.
2. **Lenses** (section 2), together with the zoom levels of CT-B37: the biggest immediate gain in
   "seeing my knowledge", and it uses data that exists today.
3. **Send a hypothesis: counter-evidence workflow** (sections 5 and 6, one template, live status on
   the map). It turns the falsification rule into a button and leaves a record.
4. **Change feed and time slider** (section 4), once the event log has some weeks of data.
5. **Scenarios** (section 3), building on the consequence simulation; then the lanes view.
6. Relation strength over time, after relations exist as entities (CT-B38).

## 8. Risks and how we answer them

- *A beautiful film of an incomplete history.* Answer: reconstructed events are marked; the slider
  names the date from which the history is complete.
- *Animation as decoration.* Answer: only active work moves; every animated state has a text twin;
  verify-ui checks reduced motion.
- *Workflow engine creep.* Answer: fixed step library, no code steps, templates first; a new step
  needs a written reason in this plan.
- *AI steps that look like checks.* Answer: an AI step is labelled as a proposal and cannot end a
  run; the run record shows which step was a person, which was code and which was AI.
- *Computed weight mistaken for truth.* Answer: never called "strength"; shows its formula on hover.
