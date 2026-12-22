"""Private uploads never land in, or are copied out of, the example project (CT-B53)."""

import base64
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claimthinking import cli  # noqa: E402
from demo_vault import KNOWN_DEMO_PAPERS  # noqa: E402
from claimthinking.example_project import (  # noqa: E402
    EXAMPLE_VAULT,
    committed_files,
    copy_example_project,
    is_example_project,
)
from claimthinking.server import build_workspace_payload, make_handler  # noqa: E402

PRIVATE = '---\nid: "private_book"\ntitle: "Private book"\ntlp: "TLP:RED"\ningested_at: "2026-12-06T10:00:00Z"\n---\n\n# Page 1\n\nSecret.\n'


def fake_program_folder(tmp: Path) -> Path:
    """A program folder with an example project in it, as after `git clone`; returns the example."""
    (tmp / "src" / "claimthinking").mkdir(parents=True)
    return copy_example_project(tmp / "examples" / "exoplanet_vault")


def leave_private_files(vault: Path) -> None:
    (vault / "papers" / "_pdfs").mkdir(parents=True, exist_ok=True)
    (vault / "papers" / "private_book.md").write_text(PRIVATE, encoding="utf-8")
    (vault / "papers" / "_pdfs" / "private_book.pdf").write_bytes(b"%PDF-1.4 secret")
    (vault / ".claimthinking" / "sessions").mkdir(parents=True, exist_ok=True)
    (vault / ".claimthinking" / "sessions" / "s1.json").write_text("{}", encoding="utf-8")


def names(folder: Path):
    return {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()}


class SafeCopyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.example = fake_program_folder(self.tmp / "program")
        self.clean = names(self.example)
        leave_private_files(self.example)

    def test_copy_with_git_takes_only_files_git_knows(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.tmp / "program", check=True, capture_output=True)
        try:
            git("init", "-q")
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git is not available")
        for rel in self.clean:
            git("add", "-f", f"examples/exoplanet_vault/{rel}")
        out = copy_example_project(self.tmp / "copy", self.example)
        self.assertEqual(names(out), self.clean)

    def test_copy_without_git_leaves_out_uploads_and_local_data(self):
        self.assertIsNone(committed_files(self.example))
        out = copy_example_project(self.tmp / "copy", self.example)
        self.assertEqual(names(out), self.clean)

    def test_init_with_demo_uses_the_safe_copy(self):
        """It was a plain copytree and took private documents along."""
        original = cli.copy_example_project
        cli.copy_example_project = lambda target: original(target, self.example)
        self.addCleanup(setattr, cli, "copy_example_project", original)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["init", str(self.tmp / "mine"), "--with-demo"]), 0)
        self.assertEqual(names(self.tmp / "mine"), self.clean)

    def test_script_copies_only_files_git_knows(self):
        known = committed_files(EXAMPLE_VAULT)
        if known is None:
            self.skipTest("git is not available")
        res = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "demo_vault_copy.py"), str(self.tmp / "copy")],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(names(Path(res.stdout.strip())), {str(p) for p in known if (EXAMPLE_VAULT / p).is_file()})

    def test_every_document_of_the_example_is_known_by_name(self):
        """tests/demo_vault.py (by name) and the safe copy (by Git) must agree on what belongs to it."""
        known = committed_files(EXAMPLE_VAULT)
        if known is None:
            self.skipTest("git is not available")
        self.assertEqual({p.name for p in known if p.parent.name == "papers" and p.suffix == ".md"}, KNOWN_DEMO_PAPERS)


class ExampleUploadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def serve(self, vault: Path) -> str:
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vault))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def post(self, url: str, body: dict):
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read())

    def test_browser_checks_refuse_the_owners_app_and_private_documents(self):
        """A check pointed at a running server makes screenshots of it (CT-B49, CT-B53)."""
        node = shutil.which("node")
        if node is None or committed_files(EXAMPLE_VAULT) is None:
            self.skipTest("node or git is not available")

        def check(url: str):
            script = (ROOT / ".claude/skills/verify-ui/scripts/own_server.mjs").as_uri()
            code = f'import("{script}").then((m) => m.assertSafeUrl("{url}")).then(() => process.exit(0), (e) => {{ console.log(e.message); process.exit(3); }})'
            res = subprocess.run([node, "-e", code], capture_output=True, text=True, timeout=60)
            return res.returncode, res.stdout + res.stderr

        code, said = check("http://127.0.0.1:8765/")
        self.assertEqual(code, 3, said)
        self.assertIn("owner's app", said)
        vault = copy_example_project(self.tmp / "own")
        base = self.serve(vault)
        self.assertEqual(check(base)[0], 0)
        leave_private_files(vault)
        code, said = check(base)
        self.assertEqual(code, 3, said)
        self.assertIn("1 document(s)", said)
        self.assertNotIn("private_book", said)

    def test_parallel_checks_never_share_a_browser(self):
        """Chrome picks its own debugging port; a port chosen by the script can be chosen twice."""
        folder = ROOT / ".claude/skills/verify-ui/scripts"
        for name in ("check_ui.mjs", "design_audit.mjs"):
            text = (folder / name).read_text(encoding="utf-8")
            self.assertIn('"--remote-debugging-port=0"', text, name)
            self.assertIn("connectToChrome(profile)", text, name)

    def test_only_a_vault_inside_a_program_folder_is_the_example(self):
        self.assertTrue(is_example_project(fake_program_folder(self.tmp / "program")))
        self.assertTrue(is_example_project(EXAMPLE_VAULT))
        self.assertFalse(is_example_project(copy_example_project(self.tmp / "examples" / "copy")))

    def test_upload_into_the_example_needs_a_confirmation(self):
        example = fake_program_folder(self.tmp / "program")
        base = self.serve(example)
        before = names(example / "papers")
        body = {"files": [{"filename": "mine.txt", "text": "My unpublished idea."}], "refresh": False}
        for unconfirmed in (body, {**body, "example_project_ok": "yes"}):
            status, answer = self.post(f"{base}/api/ingest/upload", unconfirmed)
            self.assertEqual((status, answer["code"]), (409, "example_project"))
        pdf = {"id": "park2026", "filename": "x.pdf", "content_base64": base64.b64encode(b"%PDF-1.4").decode()}
        self.assertEqual(self.post(f"{base}/api/papers/attach_pdf", pdf)[0], 409)
        self.assertEqual(names(example / "papers"), before)

        status, answer = self.post(f"{base}/api/ingest/upload", {**body, "example_project_ok": True})
        self.assertEqual((status, answer["ingested_ids"]), (200, ["mine"]))

    def test_own_folder_needs_no_confirmation(self):
        base = self.serve(copy_example_project(self.tmp / "own"))
        status, _ = self.post(f"{base}/api/ingest/upload", {"files": [{"filename": "mine.txt", "text": "Idea."}], "refresh": False})
        self.assertEqual(status, 200)

    def test_the_page_is_told_but_exports_are_not(self):
        example = fake_program_folder(self.tmp / "program")
        self.assertTrue(build_workspace_payload(example)["is_example_project"])
        self.assertFalse(build_workspace_payload(example, include_copilot_sessions=False)["is_example_project"])

    def test_cli_ingest_into_the_example_needs_a_flag(self):
        example = fake_program_folder(self.tmp / "program")
        source = self.tmp / "mine.txt"
        source.write_text("My unpublished idea.", encoding="utf-8")
        args = ["--vault", str(example), "ingest", str(source), "--id", "mine", "--title", "Mine"]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(args), 2)
        self.assertIn("--into-example", err.getvalue())
        self.assertFalse((example / "papers" / "mine.md").exists())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(args + ["--into-example"]), 0)


if __name__ == "__main__":
    unittest.main()
