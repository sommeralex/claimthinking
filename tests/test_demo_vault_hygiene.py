"""The demo vault in git holds only fictional, hand-written demo documents (CLAUDE.md §3).

`claimthinking serve` without --vault opens the researcher's own folder (~/Claimthinking or
CLAIMTHINKING_VAULT), but `--vault examples/exoplanet_vault` opens the example project, and
documents uploaded there then land inside the repository. They must never be committed: they may
be private (TLP:RED) or copyrighted. This test fails when such a document is staged or committed.
"""

import subprocess
import unittest
from pathlib import Path

from demo_vault import KNOWN_DEMO_PAPERS

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_PAPERS = "examples/exoplanet_vault/papers"
# Every demo project's papers folder: the primary one and each project under spaces/ (CT-B94).
DEMO_PAPER_DIRS = [DEMO_PAPERS] + sorted(
    str(p.relative_to(REPO_ROOT)) for p in (REPO_ROOT / "examples/exoplanet_vault/spaces").glob("*/papers")
)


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
        files = [f for d in DEMO_PAPER_DIRS for f in (tracked_files(d) or [])]
        if tracked_files(DEMO_PAPERS) is None:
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
        if tracked_files(DEMO_PAPERS) is None:
            self.skipTest("git is not available")
        files = [f for d in DEMO_PAPER_DIRS for f in (tracked_files(d + "/_files") or [])]
        stems = {Path(n).stem for n in KNOWN_DEMO_PAPERS}
        unexpected = sorted(f for f in files if Path(f).stem not in stems)
        self.assertEqual(unexpected, [], f"Uploaded originals are staged or committed: {unexpected}.")

    def test_only_known_pdfs_are_in_git(self):
        """Exactly one PDF may be committed: the fictional demo PDF (scripts/make_demo_pdf.py)."""
        if tracked_files(DEMO_PAPERS) is None:
            self.skipTest("git is not available")
        files = [f for d in DEMO_PAPER_DIRS for f in (tracked_files(d + "/_pdfs") or [])]
        unexpected = sorted(f for f in files if Path(f).name != "s42_campaign2026.pdf")
        self.assertEqual(unexpected, [], f"PDFs uploaded into the demo vault are staged or committed: {unexpected}.")

    def test_no_uploaded_documents_are_in_git(self):
        if tracked_files(DEMO_PAPERS) is None:
            self.skipTest("git is not available")
        files = [f for d in DEMO_PAPER_DIRS for f in (tracked_files(d) or [])]
        for rel in files:
            if not rel.endswith(".md"):
                continue
            head = (REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace")[:4000]
            self.assertNotIn("\ningested_at:", head, f"{rel} was added through the app upload, not written for the demo.")



class FictionalDemoDocumentsTests(unittest.TestCase):
    """A fictional demo document must never look like a real publication (AGENTS.md §2.2, CT-B96).

    A real-looking DOI can resolve to a real, unrelated paper, and a real journal name or a real
    researcher's name would attribute invented quotes to them.
    """

    def test_no_doi_and_a_fictional_venue(self):
        from claimthinking.utils import parse_frontmatter
        for d in DEMO_PAPER_DIRS:
            for path in sorted((REPO_ROOT / d).glob("*.md")):
                if path.name not in KNOWN_DEMO_PAPERS:
                    continue
                meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
                self.assertFalse(meta.get("doi"), f"{path.name}: fictional demo documents carry no DOI")
                self.assertFalse(meta.get("arxiv_id"), f"{path.name}: fictional demo documents carry no arXiv id")
                venue = str(meta.get("venue") or "").lower()
                self.assertTrue(
                    "fictional" in venue or "demo" in venue or "internal" in venue,
                    f"{path.name}: venue {venue!r} must say the document is a fictional demo or internal",
                )
                for author in meta.get("authors") or []:
                    self.assertRegex(str(author), r"(?i)demo|fictional|internal", f"{path.name}: author {author!r} looks like a real person")

class DemoPdfTests(unittest.TestCase):
    """The demo PDF is generated, reproducible, hashed in its paper file and has a real text layer."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("make_demo_pdf", REPO_ROOT / "scripts" / "make_demo_pdf.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.pdf_path = REPO_ROOT / DEMO_PAPERS / "_pdfs" / "s42_campaign2026.pdf"
        cls.md_path = REPO_ROOT / DEMO_PAPERS / "s42_campaign2026.md"

    def test_committed_pdf_is_exactly_what_the_script_writes(self):
        self.assertEqual(self.pdf_path.read_bytes(), self.mod.build_pdf(), "Run python3 scripts/make_demo_pdf.py again.")

    def test_paper_file_matches_the_script_and_names_the_pdf_hash(self):
        import hashlib
        sha = hashlib.sha256(self.pdf_path.read_bytes()).hexdigest()
        md = self.md_path.read_text(encoding="utf-8")
        self.assertEqual(md, self.mod.build_markdown(sha))
        self.assertIn(f'sha256: "{sha}"', md)
        self.assertIn("Fictional", md)

    def test_long_enough_for_the_reader_pager(self):
        self.assertGreaterEqual(len(self.mod.PAGES), 13)

    def test_every_paragraph_is_in_the_pdf_text_layer_on_its_page(self):
        try:
            from claimthinking.dms import extract_pdf_pages
            from claimthinking.verifier import normalize_for_quote_match as norm
            pages = extract_pdf_pages(self.pdf_path)
        except RuntimeError as exc:  # pypdf not installed
            self.skipTest(str(exc))
        self.assertEqual(len(pages), len(self.mod.PAGES))
        for page, paras in zip(pages, self.mod.PAGES):
            text = norm(page.text)
            for para in paras:
                self.assertIn(norm(para), text, f"page {page.page}: {para[:50]}")


if __name__ == "__main__":
    unittest.main()
