"""Used offline, nothing leaves this computer (CT-B84).

The test watches every connection and every name lookup of the process while the whole app is used:
all pages the browser can ask for, and every feature that asks an AI, with private items.
"""

import re
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from claimthinking import places
from test_privacy_gate import SRC, PrivacyGateCase

HERE = ("127.0.0.1", "::1", "localhost", "0.0.0.0", "", None)


class OfflineTest(PrivacyGateCase):
    def setUp(self):
        super().setUp()
        self.outside = []
        connect, connect_ex, lookup = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

        def watch(original):
            def call(sock, address):
                if isinstance(address, tuple) and address[0] not in HERE:
                    self.outside.append(address)
                    raise OSError("offline")
                return original(sock, address)
            return call

        def look_up(host, *args, **kwargs):
            if host not in HERE:
                self.outside.append(host)
                raise socket.gaierror("offline")
            return lookup(host, *args, **kwargs)

        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        for patch in (
            mock.patch.object(socket.socket, "connect", watch(connect)),
            mock.patch.object(socket.socket, "connect_ex", watch(connect_ex)),
            mock.patch.object(socket, "getaddrinfo", look_up),
            # A proxy in the environment would carry text away as well.
            mock.patch.dict("os.environ", {
                "OLLAMA_BASE_URL": self.local, places.CONFIG_DIR_ENV: str(Path(config.name) / "c"), "NO_PROXY": "", "no_proxy": "",
                "HTTP_PROXY": "http://proxy.example.org:3128", "http_proxy": "http://proxy.example.org:3128",
            }),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.paper("TLP:RED")
        self.claim("TLP:RED")
        self.hypothesis("TLP:RED")
        self.hypothesis("TLP:RED", "H-002", "Foxes hunt by day")

    def test_the_test_itself_notices(self):
        with self.assertRaises(OSError):
            socket.create_connection(("api.example.org", 443), timeout=1)
        with self.assertRaises(OSError):
            socket.socket().connect(("192.0.2.1", 80))
        self.assertEqual(self.outside, ["api.example.org", ("192.0.2.1", 80)])

    def test_no_page_asks_an_outside_service(self):
        routes = sorted(set(re.findall(r'if path == "(/api/[^"]+)"', (SRC / "server.py").read_text(encoding="utf-8"))))
        self.assertGreater(len(routes), 20)
        for route in ["/", "/app.js", "/styles.css", *routes]:
            url = f"{self.app}{route}?space=default&q=foxes&id=fox2026&model=m"
            try:
                with build_opener(ProxyHandler({})).open(url, timeout=30) as resp:
                    resp.read()
            except HTTPError as exc:  # a page that needs more input still ran
                exc.close()
            self.assertEqual(self.outside, [], route)

    def test_no_feature_that_asks_an_ai_leaves_this_computer(self):
        import json
        actions = {
            "chat": ("/api/assistant/chat", {"message": "What about foxes?"}),
            "find quotes": ("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True}),
            "challenge": ("/api/reviews/challenge", {"hypothesis_id": "H-001"}),
            "combine": ("/api/synthesis/propose", {"hypothesis_ids": ["H-001", "H-002"], "idea": "x"}),
            "task": ("/api/inbox/run-local", {"task_id": self.new_task("TLP:RED")}),
            "summaries": ("/api/jobs", {"kind": "digests", "params": {"mode": "llm", "model": "m", "rebuild_all": True}}),
        }
        for name, (path, body) in actions.items():
            before = len(self.content_requests())
            _, res = self.post(path, {"model": "m", **body})
            if name == "summaries":
                from claimthinking.jobs import get_job_manager
                get_job_manager(self.vdir).wait(res["job"]["id"])
            self.assertGreater(len(self.content_requests()), before, f"{name} did not ask the AI: {json.dumps(res)[:300]}")
            self.assertEqual(self.outside, [], name)


if __name__ == "__main__":
    unittest.main()
