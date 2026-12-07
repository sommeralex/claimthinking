"""Verify the pilot's loopback transport and pairing limits."""

import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from scripts import local_ai_client


class ClientPilotTest(unittest.TestCase):
    def setUp(self):
        requests = self.ollama_requests = []

        class FakeOllama(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                requests.append((self.path, None))
                self.reply({"models": [
                    {"name": "local-fixture:latest"},
                    {"name": "remote-fixture:cloud"},
                    {"name": "named-local", "remote_host": "https://example.invalid"},
                    {"name": "embedding-fixture"},
                    {"name": "decision-fixture"},
                    {"name": "cloud-alias"},
                ]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, body))
                if self.path == "/api/show":
                    models = {
                        "local-fixture:latest": {"capabilities": ["completion"]},
                        "embedding-fixture": {"capabilities": ["embedding"]},
                        "decision-fixture": {"capabilities": ["decision"]},
                        "cloud-alias": {"capabilities": ["completion"], "remote_host": "https://example.invalid"},
                    }
                    self.reply(models[body["model"]])
                else:
                    self.reply({"message": {"content": "Compare the transit depth in two bands."}})

            def reply(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        ollama = self.start(ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama))
        self.client = self.start(local_ai_client.PilotServer(
            0, local_ai_client.PUBLIC_SITE, local_ai_client.LocalOllama(ollama.server_port)
        ))
        self.origin = f"http://127.0.0.1:{self.client.server_port}"
        with urllib.request.urlopen(self.origin, timeout=5) as response:
            page = response.read().decode()
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.token = re.search(r'"token": "([^"]+)"', page)[1]

    def start(self, server):
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def post(self, path, body, origin=None, token=None):
        request = urllib.request.Request(
            self.origin + path, data=json.dumps(body).encode(), headers={
                "Content-Type": "application/json",
                "Origin": origin or self.origin,
                "X-Claimthinking-Client": self.token if token is None else token,
            },
        )
        try:
            response = urllib.request.urlopen(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def test_only_the_approved_public_question_can_reach_ollama(self):
        question = {"model": "local-fixture:latest", "question": "observation"}
        self.assertEqual(self.post("/ask", question)[0], 403)
        self.assertEqual(self.post("/pair", {}, origin=local_ai_client.PUBLIC_SITE)[0], 403)
        self.assertEqual(self.post("/pair", {}, token="wrong")[0], 403)
        self.assertEqual(self.ollama_requests, [])

        self.assertEqual(self.post("/pair", {}), (200, {"models": ["local-fixture:latest"]}))
        self.assertEqual(self.ollama_requests, [
            ("/api/tags", None),
            *[("/api/show", {"model": name}) for name in (
                "local-fixture:latest", "embedding-fixture", "decision-fixture", "cloud-alias"
            )],
        ])
        self.assertEqual(self.post("/ask", {**question, "prompt": "A private draft"})[0], 400)
        self.assertEqual(self.post("/ask", {**question, "model": "remote-fixture:cloud"})[0], 400)
        status, response = self.post("/ask", question)
        self.assertEqual(status, 200)
        self.assertEqual(response["answer"], "Compare the transit depth in two bands.")
        path, body = self.ollama_requests[-1]
        self.assertEqual(path, "/api/chat")
        self.assertEqual(body["messages"][0]["content"], local_ai_client.DEMO_QUESTION)

        self.assertEqual(self.post("/disconnect", {}), (200, {"connected": False}))
        self.assertEqual(self.post("/ask", question)[0], 403)

    def test_a_paired_session_expires(self):
        with mock.patch.object(local_ai_client, "SESSION_SECONDS", -1):
            self.assertEqual(self.post("/pair", {})[0], 200)
        self.assertEqual(self.post("/ask", {"model": "local-fixture:latest", "question": "observation"})[0], 403)
        self.assertNotIn("/api/chat", [path for path, _ in self.ollama_requests])
