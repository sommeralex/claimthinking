# Running Claimthinking: your computer, your own server, or Vercel

Claimthinking runs in three ways. They differ in where your documents live, which AI can read them,
and who else can reach the app.

| | **1. Your computer** | **2. Your own server** (lab, institute) | **3. Vercel** (hosted) |
|---|---|---|---|
| Status today | works | works for one person through an SSH tunnel | read-only demo with example data |
| Where documents live | a folder on your computer | a folder on the server | today: inside the demo page; full version: needs online storage |
| AI | local AI (Ollama) and, if you choose, cloud AI | lab's local AI and, if approved, cloud AI | cloud AI only (Vercel has no local AI) |
| Private items (`TLP:RED`) | yes | **no**: they must not leave the researcher's computer (CLAUDE.md section 2.4) | **no** |
| Lab items (`TLP:AMBER`) | yes | yes | only with explicit approval |
| Sign-in, guests | not needed | needed before more than one person uses it (CT-B14) | needed (CT-B14, CT-B01) |

## 1. Your computer

```bash
pip install "claimthinking[pdf] @ git+https://github.com/sommeralex/claimthinking"
claimthinking serve            # opens http://127.0.0.1:8765
```

Use a current pip (`python3 -m pip install --upgrade pip`): old pip versions (such as 21.2 bundled
with Xcode's Python 3.9) install an empty package named `UNKNOWN`.

- Without `--vault`, your documents go into `~/Claimthinking` (or the folder in `CLAIMTHINKING_VAULT`).
  The folder is created on first start. It is never inside the program folder, so an upload can
  never end up in a Git commit of Claimthinking itself.
- To look at the example project: `claimthinking --vault <program folder>/examples/exoplanet_vault serve`.
  The app then warns that uploads there sit in the program's Git working tree.
- The app only listens on `127.0.0.1`, so nobody else on your network can open it.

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
- Do not put private (`TLP:RED`) documents on a shared server. Keep them on your own computer.

## 3. Vercel

Today Vercel serves the **read-only demo**: one page, built on your computer from committed files
only, then uploaded as is.

```bash
python3 scripts/build_vercel_demo.py   # from a Git checkout; writes dist-vercel/index.html
vercel --prod                          # explicit deploy only; never on git push
```

- `.vercelignore` lets only `vercel.json` and `dist-vercel/` through: no source code, no example
  folder, no uncommitted upload reaches Vercel. `tests/test_deployment_safety.py` checks this with
  Git's own ignore rules (same syntax).
- Vercel does not build anything; its build step only fails if you forgot to build the page first.
- Not yet tried: an actual deploy with this setup. Check the first one in the Vercel dashboard
  (Source tab: only two files).

### The full app on Vercel (planned, CT-B19)

A hosted version with accounts, guests and saving needs more than a new deploy target:

1. **Storage.** Vercel functions have no lasting disk. The research folder (Markdown files, the
   source of truth) needs online storage, preferably a Git repository per project so files stay
   plain text and every change stays traceable.
2. **Sign-in and guests** (CT-B14, CT-B01): accounts, guest links with read scope per project,
   guest questions land in a quarantine inbox.
3. **AI.** No local model on Vercel: cloud models only, with a key and a spending limit per lab.
4. **Privacy.** Hosted projects hold `TLP:CLEAR` and `TLP:GREEN` items; `TLP:AMBER` only after
   approval; `TLP:RED` never. The upload page must say this before the first upload.
5. **Server code.** The local server is one long-running process; on Vercel each request runs
   separately, so request handlers must not rely on memory between requests.
