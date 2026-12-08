"""The public static demo must contain only committed demo files and no local working-tree state."""

import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def _load_build_module():
    spec = importlib.util.spec_from_file_location("build_vercel_demo", ROOT / "scripts" / "build_vercel_demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VercelDemoBuildTest(unittest.TestCase):
    build_host_key = "build-host-only-test-key"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        forbidden = AssertionError("A static demo must not query the build host's AI or runtime")
        with mock.patch.dict(os.environ, {"CLAIMTHINKING_DEMO_OUT": cls.tmp.name, "CLAIMTHINKING_DEMO_CLIENT_PORT": ""}), \
                mock.patch("claimthinking.server.list_ollama_models", side_effect=forbidden), \
                mock.patch("claimthinking.server.get_ollama_runtime_status", side_effect=forbidden), \
                mock.patch("claimthinking.server.detect_runtime_environment", side_effect=forbidden), \
                mock.patch("claimthinking.ollama_http._credential", ("http://127.0.0.1:11434", cls.build_host_key)):
            _load_build_module().main()
        cls.html = (Path(cls.tmp.name) / "index.html").read_text(encoding="utf-8")
        match = re.search(r'<script id="claimthinking-snapshot" type="application/json">(.*?)</script>', cls.html, re.S)
        cls.payload = json.loads(match.group(1).replace("<\\/", "</"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_untracked_vault_files_never_reach_the_demo(self):
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "examples/exoplanet_vault"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split()
        vault_content = json.dumps([value for key, value in self.payload.items() if key != "project_status"])
        for rel in untracked:
            self.assertNotIn(Path(rel).stem, vault_content, f"untracked file leaked into the public demo: {rel}")

    def test_only_the_committed_replay_is_published(self):
        from claimthinking.replay import REPLAY_PATH

        tracked = subprocess.run(
            ["git", "show", f"HEAD:examples/exoplanet_vault/{REPLAY_PATH.as_posix()}"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(self.payload["home_replay"], json.loads(tracked.stdout) if tracked.returncode == 0 else None)
        self.assertNotIn("raw_answer", self.payload["home_replay"] or {})

    def test_no_local_working_tree_state(self):
        git = self.payload["project_status"]["git"]
        self.assertEqual(git.get("dirty_files", []), [])
        self.assertLessEqual(len(git.get("branches", [])), 1)
        self.assertNotIn(str(ROOT), self.html)
        self.assertNotIn(str(Path.home()), self.html)

    def test_no_local_ai_or_host_metadata(self):
        self.assertNotIn(self.build_host_key, self.html)
        self.assertTrue(self.payload["is_public_demo"])
        self.assertNotIn("local_ai_client_port", self.payload)
        self.assertEqual(self.payload["ollama_status"], {})
        self.assertEqual(self.payload["benchmarks"]["ollama_models"], [])
        self.assertEqual(self.payload["runtime_env"], {})
        self.assertEqual(self.payload["copilot_sessions"], [])


if __name__ == "__main__":
    unittest.main()
