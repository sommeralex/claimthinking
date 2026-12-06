"""The demo vault in git holds only fictional, hand-written demo documents (CLAUDE.md §3).

`claimthinking serve` without --vault opens examples/exoplanet_vault, so documents a researcher
uploads there land inside the repository. They must never be committed: they may be private
(TLP:RED) or copyrighted. This test fails when such a document is staged or committed.
"""

import subprocess
import unittest
from pathlib import Path

from demo_vault import KNOWN_DEMO_PAPERS

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_PAPERS = "examples/exoplanet_vault/papers"


def tracked_files(path: str):
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", path],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return [line for line in out.splitlines() if line.strip()]


class DemoVaultHygieneTests(unittest.TestCase):
    def test_only_known_demo_documents_are_in_git(self):
        files = tracked_files(DEMO_PAPERS)
        if files is None:
            self.skipTest("git is not available")
        names = {Path(f).name for f in files if f.endswith(".md") and Path(f).parent.name == "papers"}
        unexpected = sorted(names - KNOWN_DEMO_PAPERS)
        self.assertEqual(
            unexpected, [],
            f"Documents uploaded into the demo vault are staged or committed: {unexpected}. "
            "Remove them from git (git rm --cached <file>); they may be private or copyrighted.",
        )

    def test_only_known_original_files_are_in_git(self):
        """Stored originals (images, Word files) belong to a known demo document too."""
        files = tracked_files(DEMO_PAPERS + "/_files")
        if files is None:
            self.skipTest("git is not available")
        stems = {Path(n).stem for n in KNOWN_DEMO_PAPERS}
        unexpected = sorted(f for f in files if Path(f).stem not in stems)
        self.assertEqual(unexpected, [], f"Uploaded originals are staged or committed: {unexpected}.")

    def test_no_uploaded_documents_are_in_git(self):
        files = tracked_files(DEMO_PAPERS)
        if files is None:
            self.skipTest("git is not available")
        for rel in files:
            if not rel.endswith(".md"):
                continue
            head = (REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace")[:4000]
            self.assertNotIn("\ningested_at:", head, f"{rel} was added through the app upload, not written for the demo.")


if __name__ == "__main__":
    unittest.main()
