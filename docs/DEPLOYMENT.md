# Running Claimthinking: your computer, your own server, or Vercel

Claimthinking runs in three ways. They differ in where your documents live, which AI can read them,
and who else can reach the app.

| | **1. Your computer** | **2. Your own server** (lab, institute) | **3. Vercel** (hosted) |
|---|---|---|---|
| Status today | works | works for one person through an SSH tunnel | read-only demo with example data |
| Where documents live | a folder on your computer | a folder on the server | today: inside the demo page; full version: needs online storage |
| Database today | SQLite files in the project folder | the same SQLite files on the server's mounted project folder | none |
| AI | local AI (Ollama) | lab's local AI and, if approved, cloud AI | the public demo has no AI connection |
| Private items (`TLP:RED`) | yes | **no**: they must not leave the researcher's computer (CLAUDE.md section 2.4) | **no** |
| Lab items (`TLP:AMBER`) | yes | yes | only with explicit approval |
| Sign-in, guests | not needed | needed before more than one person uses it (CT-B14) | needed (CT-B14, CT-B01) |

## 1. Your computer

```bash
git clone https://github.com/sommeralex/claimthinking.git && cd claimthinking
python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -e ".[pdf]"
.venv/bin/claimthinking serve   # serves http://127.0.0.1:8765
```

This is the one install way used everywhere (Home, Settings, [`OFFLINE_GUIDE.md`](OFFLINE_GUIDE.md),
which also has the Windows lines). The pip upgrade inside `.venv` matters: old pip versions (such as
21.2 bundled with Xcode's Python 3.9) install an empty package named `UNKNOWN`. `[pdf]` adds `pypdf`,
without which PDF uploads fail, and `pypdfium2`, which finds columns and paragraphs. The clone keeps the example project and the tests next to the app.

- Without `--vault`, your documents go into `~/Claimthinking` (or the folder in `CLAIMTHINKING_VAULT`).
  The folder is created on first start. It is never inside the program folder, so an upload can
  never end up in a Git commit of Claimthinking itself.
- To look at the example project: `.venv/bin/claimthinking --vault examples/exoplanet_vault serve`.
  The app then warns that uploads there sit in the program's Git working tree.
- The app only listens on `127.0.0.1`, so nobody else on your network can open it.

### Where project data is stored

The project folder is the vault. The standard location is `~/Claimthinking`. An explicit
`--vault` path or `CLAIMTHINKING_VAULT` can select a different folder.

| What the app stores | Where to find it |
|---|---|
| Documents, claims, hypotheses, and concepts | Markdown with YAML metadata in the vault. The files are the source of truth. |
| Uploaded originals | PDFs in `papers/_pdfs/` and other originals in `papers/_files/`. |
| Search | The embedded SQLite database `.claimthinking/index.sqlite` stores the full-text search index and search vectors. |
| Related documents | The related-document job stores similarity vectors in `.claimthinking/vectors.sqlite` and generated links in `.claimthinking/nosql/`. |
| Chat history, audit records, and editor tasks | Local JSON and JSON Lines files under `.claimthinking/`. |

Python opens the SQLite files directly. The Studio can rebuild the search index and recompute
related documents from the vault. A backup should include the whole vault, including the hidden
`.claimthinking/` folder, to preserve state such as chat history and audit records. In the local
Studio, open **Settings → Where your data is stored → Technical details** to inspect the index paths.

### Use Ollama from the local Studio

1. Start Ollama on your computer and make sure it has a model installed. Run `ollama list` to check.
2. Leave Ollama running, start Claimthinking with `.venv/bin/claimthinking serve`, and open
   [the local Studio](http://127.0.0.1:8765/#settings) in your browser.
3. Check Local AI in Settings, then choose an installed model in Ask AI.

**Check connection** updates the model list and the status shown by **Ask AI** and **Local AI**.
If the selected model is asleep, use **Load** in the Local AI button or open **Ask AI** with
automatic wake-up enabled. The connection check itself only reads Ollama's status.

The browser talks to Claimthinking on this computer. Claimthinking sends the prompt and the
selected project context to Ollama on this computer and saves chat history in the local vault.
This setup needs no API key for local Ollama. Keep the two services listening on loopback and
leave Ollama's cross-origin settings at their defaults.

The Studio is the full local Claimthinking app. It serves the interface in your browser and
manages the local vault, search, chats, and Ollama connection. The demo link opens that local
interface. A desktop launcher could make starting the Studio easier for offline research.

### A lightweight client for the website (proposed, CT-B69)

For researchers who want to stay on the website, install a small client that connects to their
existing Ollama. In the first pilot, Settings pairs a browser session with the client after
approval on the computer. Ask AI then stays in the website tab. The client can report whether
Ollama is ready, list installed chat models, and answer a question about the public demo.

Scope the connection to the approved site and session, give it an expiry, and allow the
researcher to disconnect from the client. Keep Ollama credentials in the client and accept
requests only from the approved frontend. Limit the client to model operations and leave
project-folder access out of the pilot. Use only public (`TLP:CLEAR`) content, because the
website can read the replies returned to it. Private projects and their replies stay in the
local Studio.

#### Test the prototype on this computer

The pilot runs from a single Python script with the standard library. The normal public demo
keeps its existing setup guide. To preview the pilot on your own computer, start Ollama and run:

```bash
CT_PILOT_DEMO=$(mktemp -d)
CLAIMTHINKING_DEMO_CLIENT_PORT=8766 CLAIMTHINKING_DEMO_OUT="$CT_PILOT_DEMO" python3 scripts/build_vercel_demo.py
python3 -m http.server 8801 --bind 127.0.0.1 --directory "$CT_PILOT_DEMO"
```

In another terminal, start the client:

```bash
python3 scripts/local_ai_client.py --website-origin http://127.0.0.1:8801
```

Open [the preview settings](http://127.0.0.1:8801/#settings), choose **Connect local client**, and
approve the connection in the small window. Return to the preview, choose a model, and select
**Ask local model**. Keep the client window open for the duration of the session. You can
disconnect in either window. For this pilot, the client sends a single built-in public demo
question to Ollama. The preview has no field for private projects or custom prompts.

### Set up AI from the public demo

Select **Ask AI** on the demo to open the setup guide in **Settings**. Select standard Ollama or
local Ollama with an access key. The website remembers that choice for 90 days in its own cookie.
If only Ollama is running, install Claimthinking and run `claimthinking serve` before using the
link. The link opens the already running Studio at `127.0.0.1:8765` in a new tab. It includes the
selected setup option and runs a local connection check that lists available models without
generating a reply. The demo remains available in the original tab while you start the Studio.

If you already run an Ollama-compatible service requiring a bearer key, set `OLLAMA_BASE_URL` to
its loopback address when starting the local Studio. Open **Settings → Connect with a local
access key**, enter the key, then select **Test and use key**. The Studio checks the service's model
list before using the key for inference. **Remove key** clears the key. Stopping the Studio also
clears it. The local process keeps the key in memory and sends it only to the configured loopback
address. It bypasses proxies and refuses redirects for requests with the key. The key setup
requires the Studio itself to be listening on loopback.

The public page has no field for a credential and no direct call to a local service. Its setup
cookie stores only the selected option. The access-key check sends the key and asks for model
names. It sends no project content. Local inference still uses the project's existing privacy
checks. Hosted provider keys remain a separate planned feature (CT-B22).

## 2. Your own server

```bash
git clone https://github.com/sommeralex/claimthinking && cd claimthinking
CLAIMTHINKING_VAULT=/srv/claimthinking docker compose up -d --build
```

- The container publishes the app on the server's `127.0.0.1:8765` only. Reach it from your
  computer through an SSH tunnel: `ssh -L 8765:127.0.0.1:8765 you@server`, then open
  `http://127.0.0.1:8765`.
- `claimthinking serve --host 0.0.0.0` is refused: the app has no sign-in yet, so anyone on the
  network could read everything. Containers opt in with `CLAIMTHINKING_ALLOW_NETWORK=1` and still
  publish only on loopback.
- The image contains the program only, never the `examples/` folder, so files from the build
  machine cannot travel inside an image.
- Docker mounts the vault into the app container as `/vault`. SQLite still writes its files in
  that folder. The optional `with-qdrant` profile starts a separate vector database for
  experiments. Studio search and the related-document job currently use SQLite even when
  Qdrant is running.
- Do not put private (`TLP:RED`) documents on a shared server. Keep them on your own computer.

## 3. Vercel

Today Vercel serves the **read-only demo**. The build reads the example vault from the current
Git commit (`HEAD`) and embeds it into the page. Local edits and staged files in the vault are
excluded. The build refuses symbolic links and submodules in the example vault.

```bash
python3 scripts/build_vercel_demo.py   # from a Git checkout; writes dist-vercel/index.html
vercel --prod                          # explicit deploy only; never on git push
```

- `.vercelignore` lets only `vercel.json` and `dist-vercel/` through: no source code, no example
  folder, no uncommitted upload reaches Vercel. `tests/test_deployment_safety.py` checks this with
  Git's own ignore rules (same syntax).
- Vercel does not build anything; its build step only fails if you forgot to build the page first.
- The public demo is hosted at [claimthinking.vercel.app](https://claimthinking.vercel.app/).
  To inspect what a deployment uploaded, check its Source tab in the Vercel dashboard.

### The full app on Vercel (planned, CT-B19)

A single-user pilot on a private server can use the current app and a persistent mounted vault.
For a hosted service with accounts, guests and concurrent edits, the proposed setup is:

1. **Durable data.** Use managed PostgreSQL for sign-in data, project membership, job state, and
   audit metadata. Neon is one candidate. Keep the research Markdown versioned in a private
   Git-backed store, and keep uploaded originals in private object storage. Use the database for
   rebuildable search indexes as needed. Hosting provider selection and the storage integration
   are still planned.
2. **Sign-in and guests** (CT-B14, CT-B01): accounts, guest links with read scope per project,
   guest questions land in a quarantine inbox.
3. **AI.** Hosted inference could use cloud models with server-side credentials and a spending limit
   per lab. For models running on the researcher's computer, offer a handoff to the local Studio.
4. **Privacy.** Hosted projects hold `TLP:CLEAR` and `TLP:GREEN` items; `TLP:AMBER` only after
   approval; `TLP:RED` never. The upload page must say this before the first upload.
5. **Server code.** The local server is one long-running process; on Vercel each request runs
   separately, so request handlers must not rely on memory between requests.
