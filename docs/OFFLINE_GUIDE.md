# Work offline: Claimthinking and a local AI on your own computer

This guide takes about 20 minutes. Once it is done, your papers, quotes and hypotheses stay on
your computer, and the AI runs there too. After the downloads, no internet connection is needed.

## Why offline

Your unpublished ideas are your most valuable research asset. If you type them into a cloud AI
service, they leave your control:

- **You cannot take them back.** Depending on the service's terms, what you type may be stored,
  read by staff or used to train future models. Once it is sent, you can no longer check what
  happens to it.
- **Credit gets lost.** AI answers rarely say whose work they draw on. Ideas, wording and
  results from researchers come back as a fluent answer with no name and no source, and the
  service gets the credit for work that others did.

Claimthinking takes the other approach. The AI runs on your computer, and every claim keeps its
word-for-word quote, its source and its page. The people whose work you build on stay visible,
and so does your own work. Private items (`TLP:RED`) are processed only on this computer, unless you allow another place: the
app refuses to send them to an AI that is not local.

## 1. Get the code and install it

You need Python 3.9 or newer (`python3 --version`; on Windows `python --version`) and Git.
Everything goes into one folder, `claimthinking`, including its own copy of the Python packages
it needs (a "virtual environment", `.venv`). Your system Python is not changed.

macOS and Linux:

```bash
git clone https://github.com/sommeralex/claimthinking.git && cd claimthinking
python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -e ".[pdf]"
```

Windows (PowerShell):

```powershell
git clone https://github.com/sommeralex/claimthinking.git; cd claimthinking
python -m venv .venv; .venv\Scripts\python -m pip install --upgrade pip; .venv\Scripts\python -m pip install -e ".[pdf]"
```

No Git? On the GitHub page, choose **Code → Download ZIP**, unpack it, open a terminal in the
unpacked folder (`claimthinking-main`) and run only the second line.

Why these lines and not a plain `pip install`: the pip that comes with older Pythons (for example
pip 21.2 with the Python 3.9 of Apple's command line tools) installs an empty package named
`UNKNOWN`, so the first step upgrades pip inside the folder. `[pdf]` adds the PDF reader; without
it, adding PDFs fails. The folder also holds the example project and the tests.

## 2. Check that it works

This runs the built-in tests, offline:

```bash
.venv/bin/python -m unittest discover -s tests                # macOS / Linux
.venv\Scripts\python -m unittest discover -s tests          # Windows
```

The last line should say `OK`.

## 3. Install the local AI (Ollama)

1. Download Ollama from <https://ollama.com/download> and install it (macOS, Windows, Linux).
2. Download a model once. You need an internet connection for this one step:
   ```bash
   ollama pull qwen4:35b-a3b
   ```
   This is the model the project was tested with. It needs a lot of memory (roughly 32 GB of
   RAM or more). On a smaller computer, choose a smaller model from <https://ollama.com/library>
   and select it in Claimthinking under **Settings**.
3. For search by meaning (a question finds pages that say the same in other words or another
   language), add a small language model, about 560 MB:
   ```bash
   ollama pull paraphrase-multilingual
   ```
   Without it the app searches by words only and says so next to the results.
4. Check that it runs: `ollama list` shows the models. Ollama listens only on this computer
   (`http://localhost:11434`).

## 4. Start Claimthinking

In the `claimthinking` folder:

```bash
.venv/bin/claimthinking serve                 # macOS / Linux
.venv\Scripts\claimthinking serve             # Windows
```

Open <http://127.0.0.1:8765> in your browser. Your research folder is `~/Claimthinking` (it is
created on the first start). To try the example project first:

```bash
.venv/bin/claimthinking --vault examples/exoplanet_vault serve
```

## 5. Check that you really work offline

- The **Local AI** pill in the top bar shows whether Ollama is ready; **Settings** lists your models.
- To test it, switch off Wi-Fi and ask the AI a question in the app (**Ask AI**). You still get an answer.

## Troubleshooting

- **"Local AI: not reachable"**: start the Ollama app (or run `ollama serve`) and reload the page.
- **The answer is very slow**: the model is too large for your memory. Pull a smaller one.
- **Port 8765 is taken**: add `--port 8790` and open that port instead.
- **A warning "urllib3 v2 only supports OpenSSL 1.1.1+" at start**: it appears with the Python 3.9 of
  Apple's command line tools. The app still works; a Python from python.org or Homebrew avoids it.
- Running it on a lab server, or with Docker: see [`DEPLOYMENT.md`](DEPLOYMENT.md).
