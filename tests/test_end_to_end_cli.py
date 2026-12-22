import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import demo_vault  # noqa: F401 - no real model in tests


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestEndToEndCLIAndMCPStdio(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR)
        return subprocess.run(
            [sys.executable, "-m", "claimthinking", "--vault", str(DEMO_VAULT), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )

    def test_cli_ach_dms_radar_and_export(self):
        ach = self._run_cli("ach")
        self.assertEqual(ach.returncode, 0, ach.stderr)
        ach_json = json.loads(ach.stdout)
        self.assertEqual(ach_json["ranking"][0]["hypothesis_id"], "H-002")

        dms = self._run_cli("dms")
        self.assertEqual(dms.returncode, 0, dms.stderr)
        dms_json = json.loads(dms.stdout)
        self.assertGreaterEqual(len(dms_json), 6)

        radar = self._run_cli("radar")
        self.assertEqual(radar.returncode, 0, radar.stderr)
        radar_json = json.loads(radar.stdout)
        self.assertGreaterEqual(radar_json["count"], 3)

        with tempfile.TemporaryDirectory() as tmp:
            snap_path = Path(tmp) / "snapshot.html"
            exp = self._run_cli("export-html", "--out", str(snap_path))
            self.assertEqual(exp.returncode, 0, exp.stderr)
            self.assertTrue(snap_path.exists())
            self.assertGreater(snap_path.stat().st_size, 10_000)

    def test_mcp_stdio_subprocess_roundtrip(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR)
        reqs = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "navigate_hypothesis",
                            "arguments": {"hypothesis_id": "H-001"},
                        },
                    }
                ),
            ]
        ) + "\n"
        proc = subprocess.run(
            [sys.executable, "-m", "claimthinking", "--vault", str(DEMO_VAULT), "mcp"],
            input=reqs,
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "claimthinking-mcp")
        hood = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertEqual(hood["hypothesis"]["id"], "H-001")


if __name__ == "__main__":
    unittest.main()
