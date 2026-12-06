"""The page notices an outdated app and can restart it, safely (CT-B27)."""

import importlib.util
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from claimthinking import devmode, server

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


def load_restart_script():
    spec = importlib.util.spec_from_file_location("restart_app", REPO_ROOT / "scripts" / "restart_app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CodeWatchTests(unittest.TestCase):
    def test_changed_python_file_marks_the_app_outdated(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "src" / "claimthinking"
            pkg.mkdir(parents=True)
            (pkg / "a.py").write_text("x = 1\n", encoding="utf-8")
            watch = devmode.CodeWatch(pkg)
            self.assertFalse(watch.status()["code_outdated"])
            (pkg / "a.py").write_text("x = 2\n", encoding="utf-8")
            self.assertTrue(watch.status()["code_outdated"])

    def test_touching_a_file_without_changing_it_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "claimthinking"
            pkg.mkdir()
            f = pkg / "a.py"
            f.write_text("x = 1\n", encoding="utf-8")
            watch = devmode.CodeWatch(pkg)
            time.sleep(0.01)
            f.write_text("x = 1\n", encoding="utf-8")
            self.assertFalse(watch.status()["code_outdated"])

    def test_installed_package_offers_no_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "site-packages" / "claimthinking"
            pkg.mkdir(parents=True)
            self.assertIsNone(devmode.repo_root(pkg))
            self.assertFalse(devmode.restart_allowed(pkg))

    def test_git_head_reads_branch_and_packed_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = root / ".git"
            (git / "refs" / "heads").mkdir(parents=True)
            (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (git / "refs" / "heads" / "main").write_text("abcdef1234567890\n", encoding="utf-8")
            self.assertEqual(devmode.git_head(root), "abcdef123456")
            (git / "refs" / "heads" / "main").unlink()
            (git / "packed-refs").write_text("# pack-refs\n1234567890abcdef refs/heads/main\n", encoding="utf-8")
            self.assertEqual(devmode.git_head(root), "1234567890ab")

    def test_restart_command_keeps_dash_m_for_module_runs(self):
        argv = ["/repo/src/claimthinking/__main__.py", "--vault", "/v", "serve", "--port", "8765"]
        self.assertEqual(
            devmode.restart_argv(argv, "/usr/bin/python3"),
            ["/usr/bin/python3", "-m", "claimthinking", "--vault", "/v", "serve", "--port", "8765"],
        )
        self.assertEqual(
            devmode.restart_argv(["/venv/bin/claimthinking", "serve"], "/venv/bin/python"),
            ["/venv/bin/python", "/venv/bin/claimthinking", "serve"],
        )


class RestartEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(DEMO_VAULT))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _post(self, headers):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/dev/restart", data=b"{}", method="POST",
            headers={"Content-Type": "application/json", **headers},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_health_reports_the_loaded_code(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/health", timeout=10) as r:
            data = json.loads(r.read())
        self.assertIn("code_outdated", data["code"])
        self.assertIn("started_at", data["code"])

    def test_page_from_another_site_cannot_restart_the_app(self):
        with mock.patch.object(devmode, "schedule_restart") as sched:
            self.assertEqual(self._post({"Origin": "https://evil.example"}), 403)
            self.assertEqual(self._post({"Host": "evil.example"}), 403)
            self.assertEqual(self._post({"Origin": "null"}), 403)
            sched.assert_not_called()

    def test_own_page_restarts_in_a_source_checkout_only(self):
        with mock.patch.object(devmode, "schedule_restart") as sched:
            with mock.patch.object(devmode, "restart_allowed", return_value=False):
                self.assertEqual(self._post({"Origin": f"http://127.0.0.1:{self.port}"}), 403)
            sched.assert_not_called()
            with mock.patch.object(devmode, "restart_allowed", return_value=True):
                self.assertEqual(self._post({"Origin": f"http://127.0.0.1:{self.port}"}), 202)
            sched.assert_called_once()


class RestartScriptTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_restart_script()

    def test_reads_the_app_arguments_from_the_process_list(self):
        cmd = "/usr/bin/Python -m claimthinking --vault /Users/a/vault serve --host 127.0.0.1 --port 8765"
        args, exact = self.mod.args_from_command(cmd)
        self.assertEqual(args, ["--vault", "/Users/a/vault", "serve", "--host", "127.0.0.1", "--port", "8765"])
        self.assertTrue(exact)

    def test_vault_path_with_spaces_is_not_guessed(self):
        args, exact = self.mod.args_from_command("/usr/bin/Python -m claimthinking --vault /Users/a/My Research serve")
        self.assertFalse(exact)

    def test_only_claimthinking_servers_are_stopped(self):
        self.assertTrue(self.mod.is_claimthinking("/usr/bin/Python -m claimthinking serve --port 8765"))
        self.assertFalse(self.mod.is_claimthinking("node server.js --port 8765"))
        self.assertFalse(self.mod.is_claimthinking("/usr/bin/Python -m claimthinking mcp"))

    def test_other_program_on_the_port_is_left_alone(self):
        with mock.patch.object(self.mod, "listening_pid", return_value=4242), \
             mock.patch.object(self.mod, "process_command", return_value="nginx: master process"), \
             mock.patch.object(self.mod.os, "kill") as kill, \
             mock.patch.object(self.mod.os, "execve") as execve:
            self.assertEqual(self.mod.main(["--port", "8765"]), 1)
            kill.assert_not_called()
            execve.assert_not_called()

    def test_vault_override_replaces_the_old_vault(self):
        self.assertEqual(
            self.mod.with_vault(["--vault", "/old", "serve", "--port", "1"], "/new"),
            ["--vault", "/new", "serve", "--port", "1"],
        )


if __name__ == "__main__":
    unittest.main()
