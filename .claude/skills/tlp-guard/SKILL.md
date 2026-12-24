---
name: tlp-guard
description: Privacy review for any change that sends data out of the process or writes it somewhere shareable - LLM calls (Ollama, frontier), connectors (Zotero, arXiv, Crossref, OpenAlex, Peacethinking, Quotethinking), HTML/static exports, Vercel demo builds, MCP tools, logs and git-tracked files. Checks that TLP:RED stays on this computer unless the researcher explicitly chose another destination, that TLP:AMBER only goes to approved endpoints, and that the researcher can always see where data goes (AGENTS.md §2.4, §2.8).
---

# tlp-guard

**AI calls have one door.** Every request with text goes through `ollama_request` / `open_ollama_request` in `src/claimthinking/ollama_http.py` with `tlp=<strictest level of everything in the prompt>`; the rule itself is `privacy.py`. Only `TLP:CLEAR` leaves this computer, unless the researcher recorded a decision (`places.py`). Another AI place (own server, cloud service) has its own door with the same check: `place_http.chat`. Every feature passes `route=self._route(space_id, model)`: the route is what the line at the top shows (`processing_place.py`) and what sends, and nothing is sent if the page had shown something else. Never add a rule or an address check of your own. `tests/test_privacy_gate.py` fails when a file opens its own connection or when a new function declares its text free of project content.

**MCP answers have one view.** Build every MCP tool on `self.vault` and `self.index`: they hold only what the connected program may read (`mcp_access.py`, public items by default). A tool that reads anything else from the project folder must filter it itself. `tests/test_mcp_access.py` calls every tool, resource and prompt and fails when one shows a private item; a new tool that needs arguments gets them in its `ARGS`.

Run this when a diff touches `requests.`, `urlopen`, `fetch(`, `OLLAMA_BASE_URL`, `build_workspace_payload`, `render_standalone_html`, `scripts/build_vercel_demo.py`, `mcp_server.py`, `connectors/`, or anything that writes files outside `.claimthinking/`.

## 1. Find every outbound path in the diff

```bash
git diff main...HEAD -- src scripts | grep -nE '^\+.*(requests\.(get|post)|urlopen|fetch\(|OLLAMA_BASE_URL|_BASE_URL|https?://)'
git diff main...HEAD --stat
```

For each hit, answer in writing:

| Question | Required answer |
|---|---|
| What content can reach this call? | Name the fields (grounding, quotes, page text, hypothesis statements, chat history). |
| What is the highest TLP of that content? | Compute it from the data, not from a UI flag. |
| Is the destination this machine? | RED, AMBER and GREEN are allowed if the text is processed on this computer (`runs_on_this_computer` in `ollama_http.py`: a loopback address or `host.docker.internal`, and not a cloud model that Ollama forwards), or if the researcher recorded an explicit decision for this item or project and this destination (AGENTS.md §2.4, CT-B84: `places.decide`, per project and place, ends when the place changes). Env overrides such as `OLLAMA_BASE_URL` can point anywhere: guard them. A config switch or an agent can never stand in for the researcher's decision. |
| Does the researcher see where it goes? | The destination is shown before the call, and the processing place stays visible (CT-B54). A new way out that is not an AI call must appear in `processing_place.data_path`; one that does not is a blocking finding. |
| Is AMBER going to an approved lab endpoint only? | Needs explicit approval and a config switch, never a default. |
| What happens when the guard blocks? | A visible message, never a silent fallback that still sends. |

## 2. Shareable artefacts

- Exports (`export-html`, `/api/export/html`, Share Instance, Vercel demo build) must drop RED items **and** chat transcripts (`include_copilot_sessions=False`), and claims whose source paper was dropped.
- Nothing from `<vault>/.claimthinking/` (sessions, indices, audit) may be embedded or committed. Check `.gitignore` still covers `.claimthinking/`, `*.db`, `*.sqlite`, `lancedb/`, `.env*`, vault PDFs.
- Logs and the agent audit log hold summaries; check they do not copy full RED text.

## 3. Tests

Every new outbound path needs a test that a RED space with a non-local endpoint makes **zero** calls (pattern: `OtherComputerTest` in `tests/test_privacy_gate.py`: a real HTTP server under the name of another computer). `tests/test_offline.py` watches every connection of the process while the app is used; add a new AI feature to its `actions`. Run `python3 -m unittest discover -s tests -v`.

## Output

List each outbound path with: content, max TLP, destination, guard, test. Mark any path without a guard as a blocking finding.
