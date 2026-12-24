"""Project content only reaches an AI outside this computer when its privacy level allows it.

A small HTTP server plays Ollama. It answers under the name of another computer (`REMOTE`), so a
leak shows up as a real request that arrived there, not as a call on a mock.
"""

import ast
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from claimthinking import ai_providers, ollama_http
from claimthinking.ai_providers import ask_model, is_local_endpoint
from claimthinking.dms import parse_tlp
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler
from claimthinking.spaces import load_space_vault
from claimthinking.synthesis import collect_inputs

SRC = Path(__file__).resolve().parents[1] / "src" / "claimthinking"
REMOTE = "lab-gpu.example.org"
SENTENCE = "The marker sentence of this paper is about sleeping foxes."
PRIVATE_LEVELS = ("TLP:RED", "TLP:AMBER", "TLP:GREEN")
_getaddrinfo = socket.getaddrinfo


def _names_of_other_computers_lead_here(host, *args, **kwargs):
    return _getaddrinfo("127.0.0.1" if str(host).endswith(".example.org") else host, *args, **kwargs)


class PrivacyGateCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vdir = Path(tmp.name) / "vault"
        for folder in ("papers", "claims", "hypotheses"):
            (self.vdir / folder).mkdir(parents=True)
        self.received = []  # (Host header, path, body) of every request with a body
        self.show = {}  # what the fake Ollama says about a model
        self.redirect_to = ""
        self.port = self.serve(self.fake_ollama())
        self.remote = f"http://{REMOTE}:{self.port}"
        self.local = f"http://127.0.0.1:{self.port}"
        self.app = f"http://127.0.0.1:{self.serve(make_handler(self.vdir))}"
        for patch in (
            mock.patch.object(socket, "getaddrinfo", _names_of_other_computers_lead_here),
            mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.remote, "NO_PROXY": "*", "no_proxy": "*"}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def fake_ollama(self):
        fixture = self

        class FakeOllama(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.answer({"models": []})

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
                fixture.received.append((self.headers.get("Host", ""), self.path, body))
                if fixture.redirect_to and self.path.endswith("/api/chat") and REMOTE not in self.headers["Host"]:
                    self.send_response(307)
                    self.send_header("Location", fixture.redirect_to + "/api/chat")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif self.path.endswith("/api/show"):
                    self.answer(fixture.show)
                else:
                    self.answer({"message": {"content": "[]"}})

            def answer(self, obj):
                body = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return FakeOllama

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        return server.server_port

    def shown(self, model="m", space="default"):
        """What the page gets for its line at the top, and sends back with every request."""
        with build_opener(ProxyHandler({})).open(f"{self.app}/api/privacy/path?space={space}&model={model}", timeout=10) as resp:
            return json.loads(resp.read())

    def post(self, path, body, shown=None):
        shown = self.shown(body.get("model") or (body.get("params") or {}).get("model") or "m")["shown"] if shown is None else shown
        headers = {"Content-Type": "application/json", "X-Claimthinking-Place": shown}
        req = Request(self.app + path, data=json.dumps(body).encode(), headers=headers)
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read())
        except HTTPError as err:
            with err:
                return err.code, json.loads(err.read())

    def paper(self, tlp, pid="fox2026"):
        (self.vdir / "papers" / f"{pid}.md").write_text(
            f'---\nid: {pid}\ntype: paper\ntitle: "Foxes"\nyear: 2026\ntlp: "{tlp}"\n---\n\n# Foxes\n\n## Page 1\n\n{SENTENCE}\n',
            encoding="utf-8",
        )

    def hypothesis(self, tlp, hid="H-001", title="Foxes sleep by day"):
        (self.vdir / "hypotheses" / f"{hid}.md").write_text(
            f'---\nid: {hid}\ntype: hypothesis\ntitle: "{title}"\nstatement: "{title}."\nstatus: open\ntlp: "{tlp}"\n---\n',
            encoding="utf-8",
        )

    def claim(self, tlp, cid="C-001"):
        (self.vdir / "claims" / f"{cid}.md").write_text(
            f'---\nid: {cid}\ntype: claim\ntitle: "Foxes sleep"\nsource: fox2026\npage: 1\nquote: "{SENTENCE}"\n'
            f'status: approved\ntlp: "{tlp}"\n---\n\nFoxes sleep.\n',
            encoding="utf-8",
        )

    def content_requests(self):
        """Every request that could carry project content (a question about a model carries none)."""
        return [r for r in self.received if not r[1].endswith("/api/show")]

    def assert_nothing_sent(self, note=""):
        self.assertEqual(self.content_requests(), [], note)

    def assert_sent_to(self, host):
        self.assertTrue(self.content_requests(), "nothing arrived")
        self.assertEqual({r[0].rsplit(":", 1)[0] for r in self.content_requests()}, {host})

    def new_task(self, tlp, target_id=""):
        code, res = self.post("/api/inbox", {"prompt": SENTENCE, "tlp": tlp, "target_id": target_id})
        self.assertEqual(code, 200, res)
        return res["task"]["id"]


class OtherComputerTest(PrivacyGateCase):
    """OLLAMA_BASE_URL points to another computer."""

    def test_extracting_claims_sends_no_page_that_is_not_public(self):
        for level in PRIVATE_LEVELS:
            self.paper(level)
            _, res = self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True})
            self.assert_nothing_sent(level)
            self.assertEqual(res["llm_proposals"].get("code"), "privacy_refused", res["llm_proposals"])

    def test_extracting_claims_from_a_public_page_sends_no_private_hypothesis(self):
        self.paper("TLP:CLEAR")
        self.hypothesis("TLP:RED")  # the prompt lists the titles of all hypotheses
        self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True})
        self.assert_nothing_sent()

    def test_a_task_that_is_not_public_is_not_sent(self):
        for level in (*PRIVATE_LEVELS, "secret"):
            code, res = self.post("/api/inbox/run-local", {"task_id": self.new_task(level)})
            self.assert_nothing_sent(level)
            self.assertEqual((code, res.get("code")), (403, "privacy_refused"), res)

    def test_a_task_about_a_private_hypothesis_is_private_whatever_its_label_says(self):
        self.hypothesis("TLP:RED")
        code, _ = self.post("/api/inbox/run-local", {"task_id": self.new_task("TLP:CLEAR", "H-001")})
        self.assert_nothing_sent()
        self.assertEqual(code, 403)

    def test_ask_ai_sends_no_project_that_is_not_all_public(self):
        for level in PRIVATE_LEVELS:
            self.paper(level)
            _, res = self.post("/api/assistant/chat", {"message": "What about foxes?", "model": "m"})
            self.assert_nothing_sent(level)
            self.assertEqual(res["source"], "deterministic_offline_advisor")
            self.assertIn("nothing was sent", res["reply"])

    def test_ask_ai_does_not_send_an_unsaved_private_hypothesis(self):
        self.paper("TLP:CLEAR")
        draft = {"id": "H-002", "title": "Draft", "statement": "Draft.", "tlp": "TLP:RED"}
        self.post(
            "/api/assistant/chat",
            {"message": "Consequences?", "model": "m", "target_type": "consequence", "target_id": "H-002", "proposed_hypothesis": draft},
        )
        self.assert_nothing_sent()

    def test_ask_ai_does_not_send_an_earlier_chat_about_a_private_document_that_is_gone(self):
        self.paper("TLP:RED")
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.local}):
            _, res = self.post("/api/assistant/chat", {"message": "What about foxes?", "model": "m"})
        self.assertEqual(res["source"], "ollama:m")
        (self.vdir / "papers" / "fox2026.md").unlink()
        self.received.clear()
        _, again = self.post("/api/assistant/chat", {"message": "Go on", "model": "m", "session_id": res["session"]["id"]})
        self.assert_nothing_sent()
        self.assertIn("new chat", again["reply"])
        self.post("/api/assistant/chat", {"message": "New question", "model": "m"})  # latest chat, still refused
        self.assert_nothing_sent()

    def test_summaries_are_made_without_ai_unless_the_document_is_public(self):
        for level in PRIVATE_LEVELS:
            self.paper(level)
            result = self.run_summaries()
            self.assert_nothing_sent(level)
            self.assertEqual(result["skipped_for_privacy"], ["fox2026"], level)
            self.assertIn("1 document summarized without AI", result["message"])

    def run_summaries(self):
        _, res = self.post("/api/jobs", {"kind": "digests", "params": {"mode": "llm", "model": "m", "rebuild_all": True}})
        job_id = res["job"]["id"]
        for _ in range(200):
            with build_opener(ProxyHandler({})).open(f"{self.app}/api/jobs/{job_id}", timeout=10) as resp:
                job = json.loads(resp.read())["job"]
            if job["status"] not in ("queued", "running"):
                self.assertEqual(job["status"], "done", job)
                return {**job["result"], "message": job["message"]}
            time.sleep(0.05)
        self.fail("the job did not finish")

    def test_public_material_may_go_there(self):
        self.paper("TLP:CLEAR")
        self.hypothesis("TLP:CLEAR")
        self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True, "model": "m"})
        self.post("/api/inbox/run-local", {"task_id": self.new_task("TLP:CLEAR", "H-001"), "model": "m"})
        _, chat = self.post("/api/assistant/chat", {"message": "What about foxes?", "model": "m"})
        self.run_summaries()
        self.assertEqual(chat["source"], "ollama:m")
        self.assertEqual(len(self.content_requests()), 4)
        self.assert_sent_to(REMOTE)


class ThisComputerTest(PrivacyGateCase):
    """The address is on this computer. That alone does not mean that the text stays here."""

    def setUp(self):
        super().setUp()
        self.paper("TLP:RED")
        env = mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.local})
        env.start()
        self.addCleanup(env.stop)

    def ask_everything(self, model="m"):
        self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True, "model": model})
        self.post("/api/inbox/run-local", {"task_id": self.new_task("TLP:RED"), "model": model})
        self.post("/api/assistant/chat", {"message": "What about foxes?", "model": model})
        try:
            ask_model([{"role": "user", "content": SENTENCE}], TLPLevel.RED, model=model)
        except (ai_providers.ModelCallRefused, ai_providers.ModelCallFailed):
            pass

    def test_private_material_is_processed_here(self):
        self.ask_everything()
        self.assertEqual(len(self.content_requests()), 4)
        self.assert_sent_to("127.0.0.1")

    def test_a_cloud_model_behind_the_local_address_gets_nothing_private(self):
        # Ollama forwards these to its own servers although the address is localhost.
        self.ask_everything("big-model:cloud")
        self.ask_everything("big-model:120b-cloud")
        self.show = {"remote_host": "https://ollama.com:443", "remote_model": "big-model:120b"}
        self.ask_everything("harmless-name")
        self.assert_nothing_sent()

    def test_a_cloud_model_is_not_recorded_as_local(self):
        self.show = {"remote_host": "https://ollama.com:443"}
        reply = ask_model([{"role": "user", "content": "public"}], TLPLevel.CLEAR, model="harmless-name")
        self.assertFalse(reply.endpoint_is_local)
        self.show = {}
        self.assertTrue(ask_model([{"role": "user", "content": "x"}], TLPLevel.RED, model="m").endpoint_is_local)

    def test_a_redirect_does_not_carry_the_text_to_another_computer(self):
        self.redirect_to = self.remote
        self.ask_everything()
        self.assertEqual([r for r in self.received if REMOTE in r[0]], [])

    def test_a_proxy_never_sees_the_text(self):
        proxy = f"http://proxy.example.org:{self.port}"
        env = {k: proxy for k in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")}
        with mock.patch.dict(os.environ, {**env, "NO_PROXY": "", "no_proxy": ""}):
            self.ask_everything()
        # A request through a proxy names the full address instead of the path.
        self.assertEqual([r[1] for r in self.received if r[1].startswith("http")], [])
        self.assertEqual(len(self.content_requests()), 4)


class LevelAndPlaceTest(PrivacyGateCase):
    def test_only_real_addresses_of_this_computer_count_as_local(self):
        for url in ("http://localhost:11434", "http://127.0.0.1:1", "http://127.8.9.1", "http://[::1]:11434", "http://host.docker.internal:11434"):
            self.assertTrue(is_local_endpoint(url), url)
        for url in ("http://127.0.0.1.example.org", "http://127.example.org", "http://10.0.0.5", "http://localhost.example.org", "", "nonsense", "http://["):
            self.assertFalse(is_local_endpoint(url), url)

    def test_an_unreadable_label_counts_as_private(self):
        for label in ("TLP:REDD", "private", "secret", "TLP:AMBER+STRICT"):
            self.assertEqual(parse_tlp(label), TLPLevel.RED, label)
        self.assertEqual(parse_tlp("TLP:WHITE"), TLPLevel.CLEAR)  # the name of CLEAR before TLP 2.0
        self.assertEqual(parse_tlp("amber"), TLPLevel.AMBER)
        self.paper("TLP:REDD")
        self.hypothesis("secret")
        vault, _, _ = load_space_vault(self.vdir, "default")
        self.assertEqual({vault.papers["fox2026"].tlp, vault.hypotheses["H-001"].tlp}, {TLPLevel.RED})
        self.post("/api/assistant/chat", {"message": "What about foxes?", "model": "m"})
        self.assert_nothing_sent()

    def test_a_quote_is_as_private_as_its_document(self):
        self.paper("TLP:RED")
        self.claim("TLP:CLEAR")
        self.hypothesis("TLP:CLEAR")
        vault, _, _ = load_space_vault(self.vdir, "default")
        self.assertEqual(collect_inputs(vault, ["H-001"], ["C-001"])["tlp"], TLPLevel.RED)


class NoWayAroundTest(unittest.TestCase):
    """Fails when somebody adds a call that does not pass the check in `ollama_http.py`."""

    # Files that may open a connection themselves, and why the AI check does not apply to them.
    OWN_CONNECTION = {
        "ollama_http.py": "holds the check",
        "place_http.py": "holds the check for places in the OpenAI format",
        "stores.py": "adapter for a Qdrant database, which no feature uses today",
        "connectors/literature.py": "looks up publications by their identifier or title",
        "connectors/peacethinking.py": "own check for outside services",
        "connectors/quotethinking.py": "own check for outside services",
    }
    NETWORK_MODULES = {
        "aiohttp", "anthropic", "ftplib", "google", "http.client", "httplib2", "httpx", "litellm", "ollama",
        "openai", "pycurl", "smtplib", "socket", "urllib3", "websocket", "websockets",
    }
    REQUESTS_CALLS = {"get", "post", "put", "patch", "delete", "request", "head", "options", "Session", "session"}
    URLLIB_CALLS = {"urlopen", "build_opener", "install_opener", "OpenerDirector", "urlretrieve", "URLopener"}
    # The only functions whose text is fixed in the code and holds nothing of a project.
    FIXED_TEXT = {
        ("benchmark.py", "run_single_benchmark_case"),
        ("benchmark.py", "run_live_ollama_benchmark"),
        ("benchmark.py", "warmup_ollama_model"),
        ("server.py", "_handle_get"),  # Settings > System check: "Hello World"
    }

    @staticmethod
    def problems_in(name, source, own_connection=()):
        """(connections opened around the check, calls that declare their text free of project content)"""
        cls = NoWayAroundTest
        around, fixed = [], set()

        def visit(node, function):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function = node.name
            if name not in own_connection:
                modules = []
                if isinstance(node, ast.Import):
                    modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    modules = [node.module or "", *(f"{node.module}.{a.name}" for a in node.names)]
                    if node.module in ("requests", "urllib.request"):
                        around.append(f"{name}:{node.lineno} from {node.module} import …")
                around.extend(
                    f"{name}:{node.lineno} import {m}" for m in modules
                    if m in cls.NETWORK_MODULES or m.split(".")[0] in cls.NETWORK_MODULES
                )
                if isinstance(node, ast.Attribute):
                    base = node.value.id if isinstance(node.value, ast.Name) else ""
                    if (base == "requests" and node.attr in cls.REQUESTS_CALLS) or node.attr in cls.URLLIB_CALLS:
                        around.append(f"{name}:{node.lineno} {base}.{node.attr}")
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "tlp" and ast.unparse(kw.value).endswith(("NO_PROJECT_CONTENT", "TLPLevel.CLEAR")):
                        called = ast.unparse(node.func)
                        if called.endswith(("ollama_request", "ollama_request_and_place", "ask_model")):
                            fixed.add((name, function))
            for child in ast.iter_child_nodes(node):
                visit(child, function)

        visit(ast.parse(source), "")
        return around, fixed

    def test_every_connection_to_an_ai_goes_through_the_check(self):
        around, fixed = [], set()
        for path in sorted(SRC.rglob("*.py")):
            name = path.relative_to(SRC).as_posix()
            a, f = self.problems_in(name, path.read_text(encoding="utf-8"), self.OWN_CONNECTION)
            around += a
            fixed |= f
        self.assertEqual(around, [], "send it with ollama_request / open_ollama_request / ask_model instead")
        self.assertEqual(fixed, self.FIXED_TEXT, "NO_PROJECT_CONTENT is only for text that is fixed in the code")

    def test_every_ai_call_of_the_app_says_which_way_it_takes(self):
        """Without a route, a call would skip the comparison with what the page showed (CT-B84)."""
        missing = []
        for path in sorted(SRC.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and ast.unparse(node.func) in ("ask_model", "ask_model_json", "asker"):
                    given = {kw.arg for kw in node.keywords}
                    if "route" not in given and None not in given:  # None: **kwargs that pass it on
                        missing.append(f"{path.name}:{node.lineno}")
        self.assertEqual(missing, [])

    def test_no_feature_uses_an_outside_service(self):
        """The line at the top does not list outside services, because none is asked (CT-B54)."""
        users = []
        for path in SRC.rglob("*.py"):
            if path.parent.name == "connectors":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
                if any("connectors" in n for n in names + [getattr(node, "module", None) or ""]):
                    users.append(path.name)
        self.assertEqual(users, [])

    def test_the_connectors_let_only_public_items_out(self):
        from claimthinking.connectors.peacethinking import PeacethinkingClient
        from claimthinking.connectors.quotethinking import QuotethinkingClient
        for connector in (PeacethinkingClient, QuotethinkingClient):
            connector._enforce_tlp(TLPLevel.CLEAR)
            for level in (TLPLevel.RED, TLPLevel.AMBER, TLPLevel.GREEN):
                with self.assertRaises(Exception) as err:
                    connector._enforce_tlp(level)
                self.assertIn("Only public items", str(err.exception))

    def test_the_test_itself_notices_a_call_around_the_check(self):
        for source in (
            "import requests\ndef f(t):\n    requests.post('http://x/api/chat', json=t)",
            "import requests\ndef f(t):\n    requests.Session().post('http://x', json=t)",
            "import urllib.request\ndef f(r):\n    urllib.request.urlopen(r)",
            "from urllib.request import urlopen",
            "from requests import post",
            "import openai",
            "from http import client",
            "import http.client",
        ):
            self.assertTrue(self.problems_in("new.py", source)[0], source)
        source = "def f(t):\n    ollama_request(requests, 'POST', e, '/api/chat', json=t, tlp=TLPLevel.CLEAR)"
        self.assertEqual(self.problems_in("new.py", source)[1], {("new.py", "f")})

    def test_text_without_a_level_is_not_sent(self):
        client = mock.Mock()
        for path in ("/api/chat", "/api/generate", "/api/embed", "/v1/chat/completions", "/api/show/"):
            with self.assertRaises(ValueError):
                ollama_http.ollama_request(client, "POST", "http://localhost:11434", path, json={"model": "m"})
            with mock.patch.object(ollama_http, "_open") as opened, self.assertRaises(ValueError):
                req = Request(f"http://localhost:11434{path}", data=b"{}")
                ollama_http.open_ollama_request(req, "http://localhost:11434", 1)
            opened.assert_not_called()
        self.assertEqual(client.mock_calls, [])

    def test_the_checked_address_is_the_one_that_is_used(self):
        req = Request("http://lab-gpu.example.org/api/chat", data=b"{}")
        with mock.patch.object(ollama_http, "_open") as opened, self.assertRaises(ValueError):
            ollama_http.open_ollama_request(req, "http://localhost:11434", 1, tlp=TLPLevel.RED)
        opened.assert_not_called()

    def test_nothing_is_sent_when_ollama_cannot_say_where_the_model_runs(self):
        client = mock.Mock()
        client.post.return_value = mock.Mock(status_code=500)
        client.post.return_value.raise_for_status.side_effect = RuntimeError("HTTP 500")
        with self.assertRaises(RuntimeError):
            ollama_http.ollama_request(client, "POST", "http://localhost:1", "/api/chat", tlp=TLPLevel.RED, json={"model": "x"})
        self.assertEqual([c.args[0] for c in client.post.call_args_list], ["http://localhost:1/api/show"])


if __name__ == "__main__":
    unittest.main()
