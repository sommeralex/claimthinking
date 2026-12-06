"""Verify that the local setup checks the key and keeps it at the local Ollama address."""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from claimthinking import ollama_http
from claimthinking.ai_providers import ask_model
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler


class LocalAiKeyTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.requests = []
        self.redirect_model_list = False
        self.key = "test-local-key"
        fixture = self

        class FakeOllama(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.reply()

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                self.reply()

            def reply(self):
                auth = self.headers.get("Authorization")
                fixture.requests.append((self.path, auth))
                if auth != f"Bearer {fixture.key}":
                    self.send_response(401)
                    self.end_headers()
                    return
                if fixture.redirect_model_list and self.path == "/api/tags":
                    self.send_response(302)
                    self.send_header("Location", "/unexpected")
                    self.end_headers()
                    return
                payloads = {
                    "/api/tags": {"models": [{"name": "local-fixture", "size": 1}]},
                    "/api/ps": {"models": []},
                    "/api/show": {"model_info": {}},
                    "/api/chat": {"message": {"content": "A reply from the local test model."}},
                }
                body = json.dumps(payloads.get(self.path, {})).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.endpoint = self.serve(FakeOllama)
        self.origin = self.serve(make_handler(Path(work.name)))
        for patch in (
            mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.endpoint}),
            mock.patch.object(ollama_http, "_credential", ("", "")),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}"

    def request(self, path, body=None, origin=None):
        req = urllib.request.Request(
            self.origin + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "Origin": origin or self.origin},
        )
        try:
            response = urllib.request.urlopen(req, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read().decode()
            self.assertNotIn(self.key, raw)
            return response.status, json.loads(raw)

    def test_key_works_for_the_check_and_chat_and_can_be_removed(self):
        path = "/api/system/ollama-key"
        self.assertEqual(self.request(path, {"key": "bad"})[0], 401)
        self.assertEqual(self.request(path, {"key": self.key}), (200, {"configured": True}))
        status, check = self.request("/api/system/check?hello=0")
        self.assertEqual(status, 200)
        self.assertTrue(check["local_key_configured"])
        self.assertEqual(check["models"][0]["name"], "local-fixture")
        status, chat = self.request("/api/assistant/chat", {"message": "Test message", "model": "local-fixture"})
        self.assertEqual(status, 200)
        self.assertEqual(chat["source"], "ollama:local-fixture")
        self.assertIn(("/api/chat", f"Bearer {self.key}"), self.requests)
        reply = ask_model([{"role": "user", "content": "Test message"}], TLPLevel.RED, model="local-fixture")
        self.assertEqual(reply.text, "A reply from the local test model.")
        self.assertEqual(self.request(path, {"remove": True}), (200, {"configured": False}))
        self.assertFalse(self.request("/api/system/check?hello=0")[1]["local_key_configured"])

    def test_cross_origin_and_nonlocal_address_are_refused_before_any_model_call(self):
        path = "/api/system/ollama-key"
        self.assertEqual(self.request(path, {"key": self.key}, origin="https://claimthinking.vercel.app")[0], 403)
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": "https://model.example.invalid"}):
            self.assertEqual(self.request(path, {"key": self.key})[0], 403)
        self.assertEqual(self.requests, [])

    def test_key_check_does_not_follow_redirects(self):
        self.redirect_model_list = True
        self.assertEqual(self.request("/api/system/ollama-key", {"key": self.key})[0], 502)
        self.assertEqual(self.requests, [("/api/tags", f"Bearer {self.key}")])
        self.assertEqual(ollama_http.current_key(self.endpoint), "")
