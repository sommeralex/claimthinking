# Team AI: One Shared AI and a Team Chat for a Research Group

> Requirements for the two ideas Matthias Frenzl added after his original guide (`paper-bibliothek.pdf`).
> Recorded 2026-12-06 from the owner's description, then challenged and made precise.
> Tracked as CT-B66 (shared AI), CT-B67 (team chat) and CT-B68 (Slack / Discord bridge) in
> [`FEATURES.md`](FEATURES.md); shown on the Project page under "Additional ideas from Matthias"
> (table in [`UPDATED_GUIDE_AND_COMPARISON.md`](UPDATED_GUIDE_AND_COMPARISON.md), Part II-b).

## 0. In one sentence

**Share the context, not the seat:** several researchers work on one project with one AI that
knows what the team has said and found, but the AI behind it is either a model the lab runs
itself or a service whose terms allow several users. A personal subscription is never shared.

## 1. What Matthias asked for

1. Several researchers work with the same AI instance, ideally on the same cloud subscription.
   The instance keeps the current context and shares it with every researcher who signs in to
   continue the work, also at the same time.
2. Researchers on different computers chat with each other about the same project, and the AI
   knows that conversation. Possibly also as an agent in Slack or Discord that follows the
   researchers' conversation.

## 2. Challenge: what we do not build, and why

| Proposal | Decision | Why |
|---|---|---|
| Several people share one personal subscription (Claude Pro / Max, ChatGPT Plus, Gemini Advanced), directly or through a shared virtual machine | **No, also not quietly.** | Consumer plans are licensed to one named person. A shared VM does not change that; it only hides it. This is not a grey zone but a breach of the provider's terms. Providers detect shared accounts and close them, so the researcher loses the account and its history. An open-source project with named authors that ships a feature meant to get around terms takes the legal and reputational risk itself. The code already blocks this mode (`shared_personal_vm_seat` in `collab.py`, CT-013). |
| Offer the shared AI only with a local model | **Yes, as the default.** | Legally safe and private: the model runs on a computer of the lab. |
| Also allow official API keys and team or enterprise plans | **Yes, as a second option (owner decision, 2026-12-06).** | Their terms allow serving several users of one organisation; the lab pays per use and each request is attributed to a person (CT-B22 own AI keys, `official_api_key_pool`). It gives frontier quality without sharing a seat. |
| Frontier quality for one researcher | **Already possible:** | each researcher continues in their **own** subscription through the editor hand-off and "Continue in a frontier model" (CT-018, CT-040). The project context is shared, the seat stays personal. |
| An agent that reads all messages of a Slack or Discord workspace | **No.** | Colleagues did not agree to have every message processed (GDPR), and Slack and Discord are cloud services: anything the bot posts is stored there. The bot reads only messages addressed to it in channels connected on purpose (see §5). |

## 3. Requirement M1: one shared AI for a project (CT-B66)

**Goal.** Several signed-in researchers work on one project at the same time. Each can ask the AI;
every answer is visible to the team and the next question, from anyone, builds on it.

**Facts the design must respect.**

- A language model keeps no memory between requests. "Shared context" means: the server keeps the
  team conversation and the project state and sends the relevant part with each request (with the
  compaction of CT-034 when it gets long).
- One local model on one graphics card answers one request after another, or a few at once at a
  multiple of the memory. Simultaneous questions wait in a queue.

**Must.**

1. Sign-in with a named person per researcher (CT-B14). Without it the feature is not offered,
   because a server without sign-in exposes the whole project to the network.
2. AI backends from an allow-list enforced in code: a model run by the lab (`local_ollama_cluster`; another computer, so more than public items only after a recorded decision),
   and official API keys or team plans (`official_api_key_pool`, owner decision 2026-12-06). A personal
   subscription cannot be selected for a shared project; the refusal explains why in one sentence.
3. Every request records who asked, when, which model (tag and digest) and which project items were
   sent (audit ledger, CT-013).
4. **Per-person access:** the context sent to the AI for a request contains only what the asking
   researcher may see, so the AI cannot pass one person's item to another in an answer.
5. Queue visible where the question was asked: position, "Asking the model…", running seconds
   (CLAUDE.md §4.9). Fair order across people; one person cannot fill the queue.
6. Verified Evidence and AI Synthesis stay separate in every answer; hypotheses the AI proposes
   arrive as candidates that a person approves (CLAUDE.md §2.2).

**Privacy decision (owner, 2026-12-06: option A).** `TLP:RED` must never leave `localhost`. A lab server is not
`localhost` for the other researchers. Options:

**Changed by the owner on 2026-12-07:** `TLP:RED` stays on this computer *by default*. It may go to another place, including a shared lab server or a cloud service, only by the researcher's explicit, recorded decision for that item or project and that destination; researchers must always know and decide where their data is processed (AGENTS.md §2.4, CT-B84). The limit of TLP:AMBER for shared projects remains the default.

- **A (recommended):** a shared project is at most `TLP:AMBER` (lab scope, which CLAUDE.md §2.4
  already defines as "shared lab endpoints with explicit approval"). Private (`TLP:RED`) work stays
  single-person; moving an item into a shared project asks first.
- B: redefine `TLP:RED` as "the lab's own machines". This weakens the anti-scooping promise, so we
  advise against it.

**Acceptance check.** Two browsers, signed in as two people, on one project served from a lab
machine: A asks, B sees question and answer without reloading; B's follow-up uses A's exchange;
both asking at once shows a queue position to the second; choosing a personal subscription for the
shared project is refused with the reason; a `TLP:RED` project cannot be shared; the audit ledger
lists both requests with person and model.

## 4. Requirement M2: team chat with the AI inside the platform (CT-B67)

**Goal.** Researchers on different computers talk about one project in the app. The AI is a
participant that knows the conversation and the project.

**Must.**

1. One chat per project (later: threads per hypothesis or document). Messages show author and time.
2. The AI answers when it is addressed ("@AI" or "Ask AI about this thread"), not after every
   message: fewer costs and less noise, and the researchers think first (CT-B33 generation effect).
3. Answers follow the evidence rules of M1 (§3, items 4 and 6). From a message, a person can create
   a note, a hypothesis candidate or a link, with the message as its source.
4. Messages are stored in the project as plain text with author and time (rebuildable, Git-friendly,
   CLAUDE.md §2.1) and carry the project's privacy level. They never leave the lab server.
5. New messages appear without reloading (server push).

**Architecture decision (owner, 2026-12-06: option A).**

- **A (recommended):** one shared server per lab that every researcher's browser connects to. The
  same server as M1. Simple and consistent.
- B: every researcher runs their own app, and the apps synchronise project and chat. Needs a sync
  protocol with conflict handling; much harder. Later, built on CT-B15 (federated bundles).

**Acceptance check.** Two signed-in people exchange messages that appear on the other screen within
two seconds; "@AI" gets an answer with checked quotes; a message turned into a hypothesis candidate
links back to the message; the chat file in the project lists all messages with author and time.

## 5. Requirement M3: Slack or Discord bridge (CT-B68, later)

Optional, after M2. Slack and Discord are cloud services, so:

1. Only `TLP:CLEAR` content may be sent there (and `TLP:GREEN` with explicit approval); the bot
   checks every outgoing answer and leaves out anything more private, saying that it did.
2. The bot reads only messages that mention it, in channels connected on purpose, never the whole
   workspace.
3. Messages coming in from Slack or Discord are marked as coming from outside.
4. Installing it needs the workspace administrator and a bot token stored like other secrets.

## 6. Order and prerequisites

1. CT-B14 sign-in and identity (needed by M1 and M2; today the server has no sign-in).
2. CT-B66 shared AI with a lab-run model, with the privacy decision above.
3. CT-B67 team chat on the same server.
4. CT-B22 API keys as the second backend (decided).
5. CT-B68 Slack / Discord bridge.

## 7. Decisions (owner, 2026-12-06)

1. Official API keys and team plans are allowed next to local models. A shared personal
   subscription is never offered, also not quietly.
2. A shared project is at most `TLP:AMBER`; private (`TLP:RED`) work stays with one person.
3. One shared server per lab; synchronised personal apps are not planned before CT-B15.
