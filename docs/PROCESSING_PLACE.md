# Where is my data processed? The processing-place bar

Status: design, 2026-12-07 (owner request). Nothing built yet. Builds on CT-B54 (vault key) and CT-B84 (choose where data is processed). Rule: [`AGENTS.md`](../AGENTS.md) §2.4.

## The promise, and what makes it true

Old public line: "Private stays on this computer." After the rule change of 2026-12-07 it becomes:

> **Nothing leaves this computer without your decision, and you always see where it goes.**

This is only true if three things hold together:
1. **The bar shows the real path.** One function computes where data goes. The outbound calls use the same function, so the bar cannot show one thing while the code does another.
2. **A decision is asked before data leaves.** An action that would send a TLP:RED item somewhere other than this computer stops. It asks once for that item or project and that destination, and records the answer (CT-B84).
3. **An unknown result is never shown as safe.** If a check fails, the bar shows "Not checked", never green.

## Why the instance is not enough

The owner's point: the online instance can run with a local model, and the offline instance with a cloud model. So the colour must follow the data, not the instance. Four things decide it (the fourth is new compared with CT-B54):

| # | Question | Examples |
|---|---|---|
| a | Where are the project files stored? | Own folder on this computer; a folder synced to iCloud or Dropbox; **the server of the hosted Claimthinking** |
| b | Who runs the app, and so sees the text? | This computer only; the lab network; **the hosted service** |
| c | Where does the AI model run? | Ollama on this computer (also through the local helper, CT-068); a lab server; a cloud provider |
| d | Which outside services get text? | Crossref, OpenAlex, arXiv, Peacethinking, Quotethinking |

**The bar shows the least private of the four.**

## The combinations

| App | Model | Bar | Text in the bar |
|---|---|---|---|
| Local Studio | Ollama on this computer | **green** | "Everything on this computer" |
| Local Studio | Cloud model (own key) | **orange** | "Asking AI sends text to <provider, country>. Your files stay here." |
| **Hosted Claimthinking** | **Ollama on this computer (local helper)** | **orange, not green** | "Your project is stored at <host, country>. The AI runs on your computer." |
| Hosted Claimthinking | Cloud model | orange | "Your project is stored at <host>. Asking AI sends text to <provider>." |
| Lab server | Lab model | orange | "Your project and the AI run on <lab server name>." |
| Public demo | none, or the local helper | green | "Demo: nothing of yours is processed." |

The third row is the trap. A local model does not make a hosted project local, because the hosted server stores the files and sees the text.

## Two colours plus one warning

The owner asked for two colours, and they stay two colours:
- **green:** everything on this computer;
- **orange:** something leaves this computer, and the destination is named.

On-premises and cloud differ in the *name* in the text ("Lab server of the institute" or "Provider X, USA"), not in a third colour. For a single researcher the question that matters is "does it leave my computer, and to whom".

There is one more state, but it is not a choice: **red warning**, "Exposed". It comes from CT-B54. Examples: private items in a synced folder, or the app open to the network without anyone deciding so. It shows something nobody decided.

## Colour clash with the TLP labels

TLP:GREEN means "for collaborators" and TLP:AMBER means "lab only". Both are about *who may see* an item, not about where it is processed. A green bar next to a "TLP:GREEN" badge would be read as the same thing.

**Rule:**
- Green and orange are reserved for the processing place.
- The UI shows TLP labels as plain words without those colours: "Private", "Lab", "Collaborators", "Public". `TLP_WORDS` in `app.js` already has the words.
- "TLP:…" stays in the files and in explanations.

## Design within the UI rules

- **A slim bar, not a large banner** (AGENTS.md §4.1: calm hierarchy). It is the vault key of CT-B54 as a full-width strip of one line: a symbol, a word and the destination.
- **One click opens "Where does my data go?"** It lists (a) to (d): what was checked (path, host, endpoint), what goes there, since when, and each recorded decision with a button to revoke it.
- **The bar changes before an action, not after.** Choosing a cloud model turns it orange at the moment of choice.
- **Glossary:** "processing place" and "vault status".

## How it is checked

- **Unit tests for each detector:** synced path, hosted storage, network host, cloud endpoint, outside service.
- **verify-ui:** the bar turns orange when a non-local model is configured, and shows "Not checked" when a detector fails.
- **tlp-guard:** every new outbound path must report its destination to the processing-place function. A path that does not is a blocking finding.

## The same pattern in Peacethinking

Peacethinking will run in the cloud, locally, and with a local model for "Frag Cora". The same bar and the same rule fit there: green means everything on this device, orange means the destination is named. The proposal is recorded in [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md) §7 (P7).

## What changes in public text once this is built

The UI option "TLP:RED (stays on this computer)", the "Private stays on this computer" line in [`POSITIONING_AND_INTEGRATIONS.md`](POSITIONING_AND_INTEGRATIONS.md) and the Home page all become the promise above. Not before: until CT-B84 exists, the code blocks TLP:RED to anything non-local, and the old line is still true.
