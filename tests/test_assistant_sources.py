"""The assistant says when the documents could not be searched, instead of answering as if they were silent."""

import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.request import Request, urlopen

from claimthinking import corpus, server
from claimthinking.corpus import SourceSearchError, index_path, retrieve_for_question
from claimthinking.server import make_handler
from claimthinking.spaces import load_space_vault
from demo_vault import demo_ignore

EXO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"
QUESTION = "transit photometry centroid"


class AssistantSourcesTest(unittest.TestCase):
    reply = "A fictional reply."

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, self.root, ignore=demo_ignore)
        shutil.rmtree(self.root / ".claimthinking", ignore_errors=True)
        self.prompts = []
        self.model_status = 200
        fixture = self

        class FakeOllama(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.answer({"models": []})

            def do_POST(self):
                sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
                if self.path == "/api/chat":
                    fixture.prompts.append(sent["messages"][-1]["content"])
                    self.answer({"message": {"content": fixture.reply}}, fixture.model_status)
                else:
                    self.answer({"model_info": {}})

            def answer(self, obj, status=200):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.ollama = self.serve(FakeOllama)
        env = mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.ollama})
        env.start()
        self.addCleanup(env.stop)
        self.app = self.serve(make_handler(self.root))

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}"

    def ask(self, message=QUESTION, **extra):
        body = json.dumps({"message": message, "model": "local-fixture", **extra}).encode()
        req = Request(self.app + "/api/assistant/chat", data=body, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())

    def test_a_failed_search_is_told_to_the_model_shown_and_kept_with_the_chat(self):
        with mock.patch.object(corpus, "deep_search", side_effect=sqlite3.OperationalError("database is locked")):
            res = self.ask()
        self.assertEqual(res["source"], "ollama:local-fixture")  # the question still gets its answer
        self.assertEqual(res["source_search"]["status"], "failed")
        self.assertIn("busy", res["source_search"]["reason"])
        self.assertIn("SOURCE SEARCH FAILED", self.prompts[-1])
        self.assertEqual(res["session"]["messages"][-1]["source_search"], res["source_search"])
        # Recovery: the same question again, once the search works.
        res = self.ask(session_id=res["session"]["id"])
        self.assertEqual(res["source_search"]["status"], "found")
        self.assertIn("switched off", res["source_search"]["words_only"])  # the chat keeps the reason (CT-B60)
        self.assertIn("RETRIEVED SOURCE PASSAGES", self.prompts[-1])

    def test_nothing_found_is_not_a_failure(self):
        empty = {"direct_hits": [], "drilldown": []}
        with mock.patch.object(corpus, "deep_search", return_value=empty):
            res = self.ask()
        self.assertEqual(res["source_search"], {"status": "nothing_found"})
        self.assertNotIn("SOURCE SEARCH FAILED", self.prompts[-1])

    def test_a_damaged_index_is_built_again_from_the_documents(self):
        vault, _, space_dir = load_space_vault(self.root, "default")
        path = index_path(space_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"this is not a database " * 400)
        self.assertIn("RETRIEVED SOURCE PASSAGES", retrieve_for_question(QUESTION, vault, space_dir, 400))

    def test_a_locked_index_is_never_deleted(self):
        vault, _, space_dir = load_space_vault(self.root, "default")
        retrieve_for_question(QUESTION, vault, space_dir, 400)
        with mock.patch.object(corpus.SearchIndex, "sync", side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertRaises(SourceSearchError):
                retrieve_for_question(QUESTION, vault, space_dir, 400)
        self.assertTrue(index_path(space_dir).exists())

    def test_the_reason_is_named_when_the_model_gives_no_answer(self):
        self.model_status = 404
        self.assertIn("is not installed", self.ask()["reply"])
        self.model_status = 500
        self.assertIn("HTTP 500", self.ask()["reply"])
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": "http://127.0.0.1:9"}):
            self.assertIn("is not running", self.ask()["reply"])

    # The answer observed on 2026-12-25 with qwen4:35b-a3b: altered, shown as if verbatim (CT-B120).
    ALTERED = 'Yes. "the still light centre speaks for a planet and against a blend" [s42_campaign2026 p.12]'

    def test_an_altered_quote_is_flagged_and_the_flag_stays_with_the_chat(self):
        self.reply = self.ALTERED
        res = self.ask("Which measurement speaks against the planet hypothesis?")
        q = res["quote_check"]["quotes"][0]
        self.assertEqual((q["status"], q["reason"], q["source"], q["page"]), ("unverified", "altered", "s42_campaign2026", 12))
        self.assertTrue(q["page_text"].startswith("The equal depth in four filters and the still light centre speak"))
        self.assertEqual(res["session"]["messages"][-1]["quote_check"], res["quote_check"])

    def test_a_failing_quote_check_keeps_the_answer_and_says_so(self):
        self.reply = self.ALTERED
        with mock.patch.object(server, "check_reply_quotes", side_effect=RuntimeError("broken")), mock.patch("sys.stderr"):
            res = self.ask()
        self.assertEqual(res["reply"], self.ALTERED)
        self.assertTrue(res["quote_check"]["failed"])

    def test_without_an_answer_of_a_model_there_is_no_quote_check(self):
        res = self.ask(mode="offline_only")
        self.assertIsNone(res["quote_check"])
        self.assertNotIn("quote_check", res["session"]["messages"][-1])


if __name__ == "__main__":
    unittest.main()
