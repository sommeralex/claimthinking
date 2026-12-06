"""Safe defaults for the three ways to run Claimthinking: own computer, own server, Vercel."""

import contextlib
import io
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claimthinking import cli

ROOT = Path(__file__).resolve().parents[1]


class DefaultVaultTest(unittest.TestCase):
    def test_default_is_own_folder_outside_the_program_folder(self):
        with mock.patch.dict(os.environ, {"CLAIMTHINKING_VAULT": ""}):
            default = cli._default_vault_path()
        self.assertEqual(default, Path.home() / "Claimthinking")
        self.assertFalse(cli._is_inside(default, ROOT))

    def test_environment_variable_chooses_the_folder(self):
        with mock.patch.dict(os.environ, {"CLAIMTHINKING_VAULT": "~/elsewhere"}):
            self.assertEqual(cli._default_vault_path(), Path.home() / "elsewhere")

    def test_serve_creates_an_empty_research_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "new"
            with mock.patch.object(cli, "serve_vault") as serve, contextlib.redirect_stderr(io.StringIO()):
                rc = cli.main(["--vault", str(vault), "serve"])
            self.assertEqual(rc, 0)
            serve.assert_called_once()
            for folder in ("papers", "claims", "hypotheses", "concepts", "radar"):
                self.assertTrue((vault / folder).is_dir(), folder)

    def test_serve_on_the_example_folder_warns(self):
        err = io.StringIO()
        with mock.patch.object(cli, "serve_vault"), contextlib.redirect_stderr(err):
            cli.main(["--vault", str(ROOT / "examples" / "exoplanet_vault"), "serve"])
        self.assertIn("never commit them", err.getvalue())


class NetworkGuardTest(unittest.TestCase):
    def _serve(self, host, env=None):
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cli, "serve_vault") as serve, \
                mock.patch.dict(os.environ, env or {cli.ALLOW_NETWORK_ENV: ""}), contextlib.redirect_stderr(err):
            rc = cli.main(["--vault", tmp, "serve", "--host", host])
        return rc, serve.called, err.getvalue()

    def test_refuses_all_interfaces_without_sign_in(self):
        for host in ("0.0.0.0", "::", "192.168.1.20"):
            rc, served, err = self._serve(host)
            self.assertEqual(rc, 2, host)
            self.assertFalse(served, host)
            self.assertIn("no sign-in", err)

    def test_loopback_is_allowed(self):
        for host in ("127.0.0.1", "localhost", "::1"):
            rc, served, _ = self._serve(host)
            self.assertEqual((rc, served), (0, True), host)

    def test_container_opt_in(self):
        rc, served, _ = self._serve("0.0.0.0", {cli.ALLOW_NETWORK_ENV: "1"})
        self.assertEqual((rc, served), (0, True))


class ContainerConfigTest(unittest.TestCase):
    def test_compose_publishes_every_port_on_loopback_only(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        ports = re.findall(r'^\s*-\s*"([^"]+:\d+)"', compose, re.M)
        self.assertTrue(ports)
        for port in ports:
            self.assertTrue(port.startswith("127.0.0.1:"), port)
        self.assertNotIn("./examples/exoplanet_vault:/vault", compose)

    def test_image_never_contains_the_example_folder(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertNotRegex(dockerfile, r"(?m)^COPY\s+examples")
        ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
        for pattern in ("examples/", ".git", ".env", "**/*.pdf", "**/.claimthinking/"):
            self.assertIn(pattern, ignored)


class GitignoreOriginalsTest(unittest.TestCase):
    """Uploaded originals (PDF, Word, images) may be private and must never be committed (CLAUDE.md 3)."""

    def test_uploaded_originals_are_ignored_but_the_demo_figure_is_not(self):
        rules = (ROOT / ".gitignore").read_text(encoding="utf-8")
        files = {
            "myvault/papers/_pdfs/secret.pdf": True,
            "myvault/papers/_files/thesis.docx": True,
            "myvault/papers/_files/photo.jpg": True,
            "examples/exoplanet_vault/papers/_files/upload.png": True,
            "notes/draft.docx": True,
            "examples/exoplanet_vault/papers/_files/s42_lightcurve.png": False,
            "examples/exoplanet_vault/papers/_pdfs/upload.pdf": True,
            "examples/exoplanet_vault/papers/_pdfs/s42_campaign2026.pdf": False,
            "examples/exoplanet_vault/papers/_pdfs/s42_campaign2026_copy.pdf": True,
            "examples/exoplanet_vault/annotations/A-001.md": False,
        }
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            (Path(tmp) / ".gitignore").write_text(rules, encoding="utf-8")
            for rel in files:
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / rel).write_text("x", encoding="utf-8")
            for rel, should_ignore in files.items():
                ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=tmp).returncode == 0
                self.assertEqual(ignored, should_ignore, rel)


class VercelUploadTest(unittest.TestCase):
    """.vercelignore follows .gitignore syntax, so Git itself decides what would be uploaded."""

    def test_only_the_prebuilt_page_is_uploaded(self):
        rules = (ROOT / ".vercelignore").read_text(encoding="utf-8")
        files = {
            "vercel.json": False,
            "dist-vercel/index.html": False,
            "src/claimthinking/server.py": True,
            "scripts/build_vercel_demo.py": True,
            "examples/exoplanet_vault/papers/kim2025.md": True,
            "examples/exoplanet_vault/papers/_private_upload.md": True,
            "docs/IDEA_LOG.md": True,
            ".env": True,
        }
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            (Path(tmp) / ".gitignore").write_text(rules, encoding="utf-8")
            for rel in files:
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / rel).write_text("x", encoding="utf-8")
            for rel, should_ignore in files.items():
                ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=tmp).returncode == 0
                self.assertEqual(ignored, should_ignore, rel)

    def test_vercel_does_not_build_from_source(self):
        import json

        cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
        self.assertFalse(cfg["git"]["deploymentEnabled"])
        self.assertNotIn("build_vercel_demo.py", cfg["buildCommand"].split("||")[0])
        self.assertEqual(cfg["outputDirectory"], "dist-vercel")


if __name__ == "__main__":
    unittest.main()
