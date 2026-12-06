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
            # The mock must still be in place when the server plans the restart; a real one would
            # replace the test process (seen once under load, 2026-12-06).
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

    # The 2026-12-05 incident: an app started without --vault under an older default was restarted
    # into the new, empty default folder without any warning.
    def _run(self, argv, command, record=None, cwd="/somewhere"):
        with mock.patch.object(self.mod, "listening_pid", return_value=4242), \
             mock.patch.object(self.mod, "process_command", return_value=command), \
             mock.patch.object(self.mod, "read_run_file", return_value=record), \
             mock.patch.object(self.mod, "process_cwd", return_value=cwd), \
             mock.patch.object(self.mod, "stop", return_value=True) as stop, \
             mock.patch.object(self.mod.os, "chdir"), \
             mock.patch.object(self.mod.os, "execve") as execve:
            code = self.mod.main(argv)
        return code, stop, execve

    def test_app_started_without_vault_is_not_restarted_into_a_guessed_folder(self):
        code, stop, execve = self._run(["--port", "8765"], "/usr/bin/Python -m claimthinking serve --port 8765")
        self.assertEqual(code, 1)
        stop.assert_not_called()
        execve.assert_not_called()

    def test_stop_alone_does_not_need_the_folder(self):
        code, stop, execve = self._run(["--port", "8765", "--stop"], "/usr/bin/Python -m claimthinking serve --port 8765")
        self.assertEqual(code, 0)
        stop.assert_called_once()
        execve.assert_not_called()

    def test_relative_vault_from_the_process_list_becomes_absolute(self):
        code, _, execve = self._run(
            ["--port", "8765"],
            "/usr/bin/Python -m claimthinking --vault examples/exoplanet_vault serve --port 8765",
            cwd=str(REPO_ROOT),
        )
        self.assertEqual(code, 0)
        cmd = execve.call_args[0][1]
        self.assertEqual(cmd[cmd.index("--vault") + 1], str(DEMO_VAULT.resolve()))
        self.assertEqual(cmd.count("--vault"), 1)

    def test_vault_named_in_the_run_file_wins(self):
        record = {"argv": ["/usr/bin/python3", "-m", "claimthinking", "serve", "--port", "8765"],
                  "cwd": "/elsewhere", "vault": str(DEMO_VAULT.resolve())}
        code, _, execve = self._run(["--port", "8765"], "/usr/bin/Python -m claimthinking serve --port 8765", record)
        self.assertEqual(code, 0)
        cmd = execve.call_args[0][1]
        self.assertEqual(cmd[cmd.index("--vault") + 1], str(DEMO_VAULT.resolve()))

    def test_missing_folder_stops_nothing(self):
        code, stop, execve = self._run(
            ["--port", "8765"], "/usr/bin/Python -m claimthinking --vault /no/such/vault serve --port 8765"
        )
        self.assertEqual(code, 1)
        stop.assert_not_called()
        execve.assert_not_called()


class PinnedVaultTests(unittest.TestCase):
    def test_restart_command_names_the_served_folder_absolutely(self):
        cmd = devmode.restart_argv(
            ["/repo/src/claimthinking/__main__.py", "--vault", "old", "serve", "--port", "8765"],
            "/usr/bin/python3", vault=DEMO_VAULT,
        )
        self.assertEqual(cmd[:5], ["/usr/bin/python3", "-m", "claimthinking", "--vault", str(DEMO_VAULT.resolve())])
        self.assertEqual(cmd[5:], ["serve", "--port", "8765"])

    def test_restart_command_adds_the_folder_when_it_was_left_out(self):
        cmd = devmode.restart_argv(["/venv/bin/claimthinking", "serve"], "/venv/bin/python", vault=DEMO_VAULT)
        self.assertEqual(cmd, ["/venv/bin/python", "/venv/bin/claimthinking", "--vault", str(DEMO_VAULT.resolve()), "serve"])

    def test_run_file_records_the_served_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(devmode, "RUN_DIR", Path(tmp)):
            path = devmode.write_run_file("127.0.0.1", 59999, DEMO_VAULT)
            data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["vault"], str(DEMO_VAULT.resolve()))
        self.assertIn(str(DEMO_VAULT.resolve()), data["argv"])


if __name__ == "__main__":
    unittest.main()
