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
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with mock.patch.dict(os.environ, {"CLAIMTHINKING_DEMO_OUT": cls.tmp.name}):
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
        for rel in untracked:
            self.assertNotIn(Path(rel).stem, self.html, f"untracked file leaked into the public demo: {rel}")

    def test_no_local_working_tree_state(self):
        git = self.payload["project_status"]["git"]
        self.assertEqual(git.get("dirty_files", []), [])
        self.assertLessEqual(len(git.get("branches", [])), 1)
        self.assertNotIn(str(ROOT), self.html)
        self.assertNotIn(str(Path.home()), self.html)


if __name__ == "__main__":
    unittest.main()
