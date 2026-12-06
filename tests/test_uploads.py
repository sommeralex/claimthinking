"""Upload rules, scanned-PDF warnings, no silent overwrite, and 'Add the PDF' (CT-042)."""

import base64
import http.client
import io
import json
import re
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking import uploads
from claimthinking.server import make_handler
from claimthinking.uploads import ALLOWED_UPLOAD_TYPES, MAX_UPLOAD_BYTES, UploadRejected, check_upload
from claimthinking.utils import parse_frontmatter
from demo_vault import demo_ignore

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"
UI_DIR = REPO_ROOT / "src" / "claimthinking" / "viz" / "ui"


def blank_pdf(pages: int = 2) -> bytes:
    """A PDF with pages but no text layer, like a scan."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def text_pdf(lines) -> bytes:
    """A minimal one-page PDF with a real text layer (Helvetica), built by hand."""
    ops = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    for ln in lines:
        safe = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"({safe}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


class UploadRuleTests(unittest.TestCase):
    def test_unsupported_empty_fake_and_oversize_files_are_rejected(self):
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("thesis.doc", b"\xd0\xcf\x11\xe0")
        self.assertEqual((ctx.exception.code, ctx.exception.http_status), ("unsupported_type", 415))
        self.assertIn("save it as .docx", str(ctx.exception))  # old Word: says what to do
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("figure.svg", b"<svg onload='alert(1)'/>")
        self.assertIn("scripts", str(ctx.exception))  # SVG can carry scripts
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("fake.docx", b"hello")
        self.assertEqual(ctx.exception.code, "not_a_docx")
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("renamed.png", b"GIF89a...")
        self.assertEqual((ctx.exception.code, ctx.exception.http_status), ("not_an_image", 415))
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("renamed.webp", b"RIFF\x00\x00\x00\x00WAVE")
        self.assertEqual(ctx.exception.code, "not_an_image")
        self.assertEqual(check_upload("Photo.JPG", b"\xff\xd8\xff\xe0rest"), ".jpg")
        self.assertEqual(check_upload("plot.webp", b"RIFF\x10\x00\x00\x00WEBPVP8 "), ".webp")
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("notes", b"hello")
        self.assertEqual(ctx.exception.code, "unsupported_type")
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("empty.txt", b"")
        self.assertEqual(ctx.exception.code, "empty")
        with self.assertRaises(UploadRejected) as ctx:
            check_upload("renamed.pdf", b"<html>not a pdf</html>")
        self.assertEqual((ctx.exception.code, ctx.exception.http_status), ("not_a_pdf", 415))
        with mock.patch.object(uploads, "MAX_UPLOAD_BYTES", 10):
            with self.assertRaises(UploadRejected) as ctx:
                uploads.check_upload("big.txt", b"x" * 11)
        self.assertEqual((ctx.exception.code, ctx.exception.http_status), ("too_large", 413))
        self.assertEqual(check_upload("Paper.PDF", text_pdf(["hi"])), ".pdf")

    def test_browser_rules_match_server_rules(self):
        """The drop zone's accept list, app.js checks and the visible type list follow uploads.py."""
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        js = (UI_DIR / "app.js").read_text(encoding="utf-8")
        accept = re.search(r'id="multiFileInput"[^>]*accept="([^"]+)"', html).group(1)
        self.assertEqual(sorted(accept.split(",")), sorted(ALLOWED_UPLOAD_TYPES))
        js_allowed = re.search(r"allowed: \[([^\]]+)\]", js).group(1)
        self.assertEqual(sorted(re.findall(r'"(\.[a-z]+)"', js_allowed)), sorted(ALLOWED_UPLOAD_TYPES))
        self.assertIn(f"maxBytes: {MAX_UPLOAD_BYTES // (1024 * 1024)} * 1024 * 1024", js)
        self.assertIn("Up to 100 MB per file", html)
        for suffix in ALLOWED_UPLOAD_TYPES:
            self.assertIn(suffix, html.split('id="uploadTypesBox"')[1].split("</ul>")[0])
        self.assertIn("no full text", html)  # BibTeX limitation stated next to the drop zone
        self.assertIn('data-term="ocr"', html)  # no OCR stated next to the drop zone


class UploadHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, self.root, ignore=demo_ignore)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def post(self, path, body):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    @staticmethod
    def file(name, data):
        return {"filename": name, "content_base64": base64.b64encode(data).decode("ascii")}

    def test_rejected_types_get_a_clear_message_and_write_nothing(self):
        before = sorted(p.name for p in (self.root / "papers").glob("*.md"))
        status, res = self.post("/api/ingest/upload", {"files": [self.file("thesis.odt", b"PK\x03\x04data")]})
        self.assertEqual(status, 415)
        self.assertEqual(res["results"][0]["status"], "rejected")
        self.assertIn(".odt files are not supported", res["results"][0]["error"])
        status, res = self.post("/api/ingest/upload", {"files": [self.file("fake.pdf", b"not a pdf at all")]})
        self.assertEqual(status, 415)
        self.assertIn("not a PDF", res["error"])
        self.assertEqual(sorted(p.name for p in (self.root / "papers").glob("*.md")), before)

    def test_mixed_batch_adds_good_files_and_reports_bad_ones(self):
        status, res = self.post(
            "/api/ingest/upload",
            {"files": [self.file("notes.md", b"# Notes\n\nPhotocenter shift seen twice."), self.file("pic.png", b"\x89PNG")]},
        )
        self.assertEqual(status, 200)
        self.assertEqual([r["status"] for r in res["results"]], ["ok", "rejected"])
        self.assertEqual(res["ingested_ids"], ["notes"])
        self.assertIn("workspace", res)  # refresh defaults to on for API clients

    def test_scanned_pdf_without_text_layer_warns(self):
        status, res = self.post("/api/ingest/upload", {"files": [self.file("scan.pdf", blank_pdf(2))], "refresh": False})
        self.assertEqual(status, 200)
        row = res["results"][0]
        self.assertEqual(row["pages"], 2)
        self.assertEqual(row["pages_without_text"], [1, 2])
        self.assertTrue(any("No text found on any page" in w and "OCR" in w for w in row["warnings"]))
        self.assertNotIn("workspace", res)  # refresh=False: browser finalizes once
        status, fin = self.post("/api/ingest/finalize", {"space_id": "default"})
        self.assertEqual(status, 200)
        paper = next(p for p in fin["workspace"]["papers"] if p["id"] == row["id"])
        self.assertEqual(paper["pages_without_text"], 2)
        self.assertTrue(paper["has_pdf"])

    def test_pdf_with_text_has_no_warning_and_private_by_default(self):
        status, res = self.post("/api/ingest/upload", {"files": [self.file("real.pdf", text_pdf(["Transit depth of S-42 b measured again", "with a new detector calibration."]))]})
        self.assertEqual(status, 200)
        row = res["results"][0]
        self.assertEqual(row["warnings"], [])
        meta, _ = parse_frontmatter((self.root / "papers" / f"{row['id']}.md").read_text(encoding="utf-8"))
        self.assertEqual(meta["tlp"], "TLP:RED")

    def test_same_file_name_never_overwrites_an_existing_document(self):
        original = (self.root / "papers" / "kim2025.md").read_text(encoding="utf-8")
        status, res = self.post("/api/ingest/upload", {"files": [self.file("kim2025.txt", b"Something else entirely.")]})
        self.assertEqual(status, 200)
        row = res["results"][0]
        self.assertEqual(row["id"], "kim2025-2")
        self.assertTrue(any("Nothing was overwritten" in w for w in row["warnings"]))
        self.assertEqual((self.root / "papers" / "kim2025.md").read_text(encoding="utf-8"), original)

    def test_bibtex_imports_references_only_and_says_so(self):
        bib = b"@article{doe2024,\n  title = {A Study},\n  author = {Doe, Jane},\n  year = {2024},\n  abstract = {Short abstract.}\n}\n"
        status, res = self.post("/api/ingest/upload", {"files": [self.file("refs.bib", bib)]})
        self.assertEqual(status, 200)
        self.assertEqual(res["results"][0]["kind"], "BibTeX")
        self.assertTrue(any("no full text" in w for w in res["results"][0]["warnings"]))

    def test_same_file_twice_is_recognised_not_stored_again(self):
        # A retry after a lost answer sends the same bytes again: no second copy.
        pdf = text_pdf(["Photocenter shift of S-42 b measured with speckle imaging."])
        status, first = self.post("/api/ingest/upload", {"files": [self.file("shift.pdf", pdf)], "refresh": False})
        self.assertEqual(status, 200)
        doc_id = first["results"][0]["id"]
        before = sorted(p.name for p in (self.root / "papers").glob("*.md"))
        status, again = self.post("/api/ingest/upload", {"files": [self.file("shift (copy).pdf", pdf)], "refresh": False})
        self.assertEqual(status, 200)
        row = again["results"][0]
        self.assertEqual(row["status"], "ok")
        self.assertTrue(row["already_present"])
        self.assertEqual(row["id"], doc_id)
        self.assertEqual(again["ingested_ids"], [])
        self.assertTrue(any("Nothing was added twice" in w for w in row["warnings"]))
        self.assertEqual(sorted(p.name for p in (self.root / "papers").glob("*.md")), before)

    def test_health_endpoint_answers_without_loading_the_vault(self):
        with urlopen(f"http://127.0.0.1:{self.port}/api/health", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertTrue(json.loads(resp.read().decode("utf-8"))["ok"])

    def test_internal_error_gets_an_answer_instead_of_a_dropped_connection(self):
        # Before: an exception closed the connection and the browser could only say
        # "connection failed" (seen with an index file written by another app version).
        with mock.patch("claimthinking.server.build_thematic_links", side_effect=RuntimeError("index schema mismatch")):
            status, res = self.post("/api/ingest/finalize", {"space_id": "default"})
        self.assertEqual(status, 500)
        self.assertEqual(res["code"], "internal_error")
        self.assertIn("index schema mismatch", res["error"])
        self.assertIn("reload", res["error"])

    def test_request_larger_than_limit_is_refused_before_reading(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/ingest/upload")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(uploads.MAX_REQUEST_BYTES + 1))
        conn.endheaders()
        resp = conn.getresponse()
        self.assertEqual(resp.status, 413)
        conn.close()

    def test_attach_pdf_to_existing_document(self):
        kim = (self.root / "papers" / "kim2025.md").read_text(encoding="utf-8")
        _, kim_body = parse_frontmatter(kim)
        status, res = self.post("/api/papers/attach_pdf", {"id": "kim2025", "filename": "kim.pdf", "content_base64": base64.b64encode(blank_pdf(1)).decode()})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["quotes_found"], 0)
        self.assertGreater(res["quotes_checked"], 0)
        self.assertTrue(any("None of the" in w for w in res["warnings"]))
        meta, body = parse_frontmatter((self.root / "papers" / "kim2025.md").read_text(encoding="utf-8"))
        self.assertEqual(meta["pdf_file"], "_pdfs/kim2025.pdf")
        self.assertEqual(len(meta["pdf_sha256"]), 64)
        self.assertEqual(body.strip(), kim_body.strip())  # text and verified quotes unchanged
        self.assertTrue((self.root / "papers" / "_pdfs" / "kim2025.pdf").exists())
        paper = next(p for p in res["workspace"]["papers"] if p["id"] == "kim2025")
        self.assertTrue(paper["has_pdf"])
        # A second PDF is refused instead of silently replacing the first.
        status, res = self.post("/api/papers/attach_pdf", {"id": "kim2025", "content_base64": base64.b64encode(blank_pdf(1)).decode()})
        self.assertEqual(status, 409)
        status, res = self.post("/api/papers/attach_pdf", {"id": "chen2024", "filename": "x.pdf", "content_base64": base64.b64encode(b"nope").decode()})
        self.assertEqual(status, 415)
        status, res = self.post("/api/papers/attach_pdf", {"id": "missing", "content_base64": ""})
        self.assertEqual(status, 404)

    def test_attach_pdf_whose_text_matches_the_quotes(self):
        claim_quotes = []
        for f in sorted((self.root / "claims").glob("*.md")):
            meta, _ = parse_frontmatter(f.read_text(encoding="utf-8"))
            if meta.get("source") == "chen2024" and meta.get("quote"):
                claim_quotes.append(str(meta["quote"]))
        self.assertTrue(claim_quotes)
        status, res = self.post("/api/papers/attach_pdf", {"id": "chen2024", "filename": "chen.pdf", "content_base64": base64.b64encode(text_pdf(claim_quotes)).decode()})
        self.assertEqual(status, 200, res)
        self.assertEqual(res["quotes_found"], res["quotes_checked"])
        self.assertEqual(res["warnings"], [])


if __name__ == "__main__":
    unittest.main()
