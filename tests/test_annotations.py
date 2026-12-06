"""Notes on documents, file types, Word sections and images (CT-051, CT-052)."""

import base64
import io
import json
import shutil
import struct
import tempfile
import threading
import unittest
import zipfile
import zlib
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.annotations import (
    create_annotation,
    delete_annotation,
    load_annotations,
    normalize_region,
    to_web_annotation,
    update_annotation,
)
from claimthinking.dms import extract_docx_sections
from claimthinking.doc_formats import describe_document_format
from claimthinking.graph import load_vault
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.utils import parse_frontmatter
from demo_vault import demo_ignore

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


def tiny_png(width: int = 4, height: int = 3) -> bytes:
    """A valid PNG made with the standard library (grey pixels)."""
    raw = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def make_docx(paragraphs) -> bytes:
    """A minimal Word file: [(style_id or None, text), ...]."""
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = []
    for style, text in paragraphs:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        body.append(f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>")
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{w}"><w:body>{"".join(body)}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


class VaultCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, self.root, ignore=demo_ignore)
        shutil.rmtree(self.root / "annotations", ignore_errors=True)

    def tearDown(self):
        self.tmp.cleanup()

    def add_image(self, key="fig1", tlp="TLP:CLEAR"):
        (self.root / "papers" / "_files").mkdir(parents=True, exist_ok=True)
        (self.root / "papers" / "_files" / f"{key}.png").write_bytes(tiny_png())
        (self.root / "papers" / f"{key}.md").write_text(
            f'---\nid: {key}\ntitle: "Figure"\nyear: 2026\ntlp: "{tlp}"\nsource_format: image/png\n'
            f"original_file: _files/{key}.png\n---\n\n# Figure\n",
            encoding="utf-8",
        )


class AnnotationRuleTests(VaultCase):
    def test_paragraph_note_with_checked_passage(self):
        vault = load_vault(self.root)
        ann = create_annotation(
            self.root, vault, source="vega2023", page=3, paragraph=1,
            exact="identical transit depth in blue (g')", note="Only two filters.", links=["H-001"], researcher="ana",
        )
        self.assertEqual(ann["id"], "A-001")
        self.assertTrue(ann["quote_found"])
        self.assertEqual((ann["page"], ann["paragraph"], ann["links"]), (3, 1, ["H-001"]))
        meta, body = parse_frontmatter((self.root / "annotations" / "A-001.md").read_text(encoding="utf-8"))
        self.assertEqual(meta["type"], "annotation")
        self.assertEqual(body.strip(), "Only two filters.")
        # A passage that is not in the archived text is stored, but marked as not found.
        other = create_annotation(self.root, vault, source="vega2023", page=3, exact="a sentence nobody wrote", note="x")
        self.assertEqual(other["id"], "A-002")
        self.assertFalse(other["quote_found"])

    def test_note_is_never_less_private_than_its_document(self):
        vault = load_vault(self.root)
        on_private = create_annotation(self.root, vault, source="lab_speckle2026", note="n", tlp="TLP:CLEAR")
        self.assertEqual(on_private["tlp"], "TLP:RED")
        on_public = create_annotation(self.root, vault, source="vega2023", note="n", tlp="TLP:RED")
        self.assertEqual(on_public["tlp"], "TLP:RED")
        default = create_annotation(self.root, vault, source="vega2023", note="n")
        self.assertEqual(default["tlp"], "TLP:CLEAR")

    def test_bad_input_is_refused_and_writes_nothing(self):
        vault = load_vault(self.root)
        with self.assertRaises(KeyError):
            create_annotation(self.root, vault, source="nope", note="n")
        with self.assertRaises(ValueError):
            create_annotation(self.root, vault, source="vega2023", note="   ")
        with self.assertRaises(ValueError):
            create_annotation(self.root, vault, source="vega2023", note="n", links=["H-999"])
        with self.assertRaises(ValueError):
            create_annotation(self.root, vault, source="vega2023", note="n", page=99)
        with self.assertRaises(ValueError):
            create_annotation(self.root, vault, source="vega2023", note="n", page=3, paragraph=7)
        with self.assertRaises(ValueError):  # boxes only on images
            create_annotation(self.root, vault, source="vega2023", note="n", region="xywh=percent:1,1,10,10")
        self.assertFalse((self.root / "annotations").exists() and list((self.root / "annotations").glob("A-*.md")))

    def test_image_regions(self):
        self.add_image()
        vault = load_vault(self.root)
        ann = create_annotation(self.root, vault, source="fig1", note="Dip here", region="xywh=percent:10.123,20,30,15")
        self.assertEqual(ann["region"], "xywh=percent:10.12,20,30,15")
        self.assertIsNone(ann["page"])
        whole = create_annotation(self.root, vault, source="fig1", note="Axis unlabeled")
        self.assertEqual(whole["region"], "")
        for bad in ("xywh=10,10,5,5", "xywh=percent:90,10,20,5", "xywh=percent:1,1,0.1,0.1", "xywh=percent:-1,0,5,5"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_region(bad)

    def test_update_delete_and_unsafe_ids(self):
        vault = load_vault(self.root)
        ann = create_annotation(self.root, vault, source="vega2023", note="first")
        changed = update_annotation(self.root, vault, ann["id"], note="second", links=["H-002"], researcher="ben")
        self.assertEqual((changed["note"], changed["links"], changed["updated_by"]), ("second", ["H-002"], "ben"))
        self.assertEqual(load_annotations(self.root)[0]["note"], "second")
        for bad in ("../hypotheses/H-001", "A-1", "B-001"):
            with self.assertRaises(KeyError):
                delete_annotation(self.root, bad)
        delete_annotation(self.root, ann["id"], researcher="ben")
        self.assertEqual(load_annotations(self.root), [])

    def test_export_leaves_private_notes_out(self):
        vault = load_vault(self.root)
        create_annotation(self.root, vault, source="vega2023", note="public note")
        create_annotation(self.root, vault, source="vega2023", note="private thought", tlp="TLP:RED")
        create_annotation(self.root, vault, source="lab_speckle2026", note="on a private document")
        full = build_workspace_payload(self.root)
        self.assertEqual(len(full["annotations"]), 3)
        shared = build_workspace_payload(self.root, exclude_tlp_red=True)
        self.assertEqual([a["note"] for a in shared["annotations"]], ["public note"])
        self.assertNotIn("private thought", json.dumps(shared))
        self.assertNotIn("on a private document", json.dumps(shared))

    def test_w3c_web_annotation_mapping(self):
        vault = load_vault(self.root)
        ann = create_annotation(self.root, vault, source="vega2023", page=3, exact="identical transit depth", note="n", links=["H-001"])
        wa = to_web_annotation(ann)
        self.assertEqual(wa["@context"], "http://www.w3.org/ns/anno.jsonld")
        self.assertEqual(wa["type"], "Annotation")
        sel = wa["target"]["selector"]
        self.assertEqual((sel["type"], sel["value"]), ("FragmentSelector", "page=3"))
        self.assertEqual(sel["refinedBy"], {"type": "TextQuoteSelector", "exact": "identical transit depth"})
        self.assertEqual(wa["body"][1]["purpose"], "linking")


class FormatTests(VaultCase):
    def test_format_table(self):
        self.assertEqual(describe_document_format("", False)["tag"], "MD")  # hand-written records
        self.assertEqual(describe_document_format("markdown", True)["tag"], "PDF")  # PDF attached later
        self.assertEqual(describe_document_format("application/x-bibtex", True)["tag"], "PDF")
        docx = describe_document_format("application/vnd.openxmlformats-officedocument.wordprocessingml.document", True)
        self.assertEqual((docx["tag"], docx["unit"]), ("DOCX", "section"))  # sections stay sections
        self.assertEqual(describe_document_format("image/png", False)["kind"], "image")

    def test_word_sections_follow_headings_in_any_language(self):
        path = Path(self.tmp.name) / "t.docx"
        path.write_bytes(make_docx([
            (None, "Preface text."),
            ("Heading1", "Methods"),
            (None, "We used TESS."),
            (None, "And ground photometry."),
            ("berschrift1", "Ergebnisse"),  # German Word's style ID for "Überschrift 1"
            (None, "Keine Farbabhängigkeit."),
        ]))
        secs = extract_docx_sections(path)
        self.assertEqual([s.page for s in secs], [1, 2, 3])
        self.assertEqual(secs[1].text, "Methods\n\nWe used TESS.\n\nAnd ground photometry.")
        self.assertIn("Farbabhängigkeit", secs[2].text)

    def test_graph_node_and_payload_carry_the_file_type(self):
        self.add_image()
        payload = build_workspace_payload(self.root)
        node = {n["id"]: n for n in payload["graph"]["nodes"]}
        self.assertEqual(node["fig1"]["metadata"]["format"], "IMG")
        self.assertEqual(node["vega2023"]["metadata"]["format"], "MD")
        paper = {p["id"]: p for p in payload["papers"]}["fig1"]
        self.assertTrue(paper["original_url"].startswith("/api/papers/fig1/original"))
        self.assertEqual(paper["original_data_url"], "")  # the live app loads it from the server
        snap = build_workspace_payload(self.root, include_copilot_sessions=False, include_page_text=True)
        embedded = {p["id"]: p for p in snap["papers"]}["fig1"]["original_data_url"]
        self.assertTrue(embedded.startswith("data:image/png;base64,"))


class HttpTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def post(self, path, body):
        req = Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(req, timeout=60) as resp:
                return resp.status, json.loads(resp.read())
        except HTTPError as err:
            return err.code, json.loads(err.read())

    def upload(self, name, data):
        return self.post("/api/ingest/upload", {"files": [{"filename": name, "content_base64": base64.b64encode(data).decode()}], "tlp": "TLP:CLEAR", "refresh": False})

    def test_upload_types_are_recorded(self):
        for name, data, tag in (
            ("notes.md", b"# Notes\n\nA markdown note.", "MD"),
            ("log.txt", b"Plain observing log.", "TXT"),
            ("thesis.docx", make_docx([("Heading1", "Intro"), (None, "Text one.")]), "DOCX"),
            ("plot.png", tiny_png(), "IMG"),
        ):
            status, res = self.upload(name, data)
            self.assertEqual(status, 200, res)
            pid = res["results"][0]["id"]
            meta, _ = parse_frontmatter((self.root / "papers" / f"{pid}.md").read_text(encoding="utf-8"))
            ws = build_workspace_payload(self.root)
            self.assertEqual({p["id"]: p for p in ws["papers"]}[pid]["format"]["tag"], tag, (name, meta.get("source_format")))
        bib = b"@article{smith2020,\n  title={A Title},\n  author={Smith, J.},\n  year={2020}\n}\n"
        status, res = self.upload("refs.bib", bib)
        self.assertEqual(status, 200, res)
        ws = build_workspace_payload(self.root)
        self.assertEqual({p["id"]: p for p in ws["papers"]}["smith2020"]["format"]["tag"], "BIB")

    def test_original_file_is_served_safely(self):
        status, res = self.upload("plot.png", tiny_png())
        pid = res["results"][0]["id"]
        with urlopen(f"http://127.0.0.1:{self.port}/api/papers/{pid}/original?space=default", timeout=30) as resp:
            self.assertEqual(resp.headers["Content-Type"], "image/png")
            self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")
            self.assertTrue(resp.headers["Content-Disposition"].startswith("inline"))
            self.assertEqual(resp.read(), tiny_png())
        status, res = self.upload("thesis.docx", make_docx([(None, "x")]))
        pid = res["results"][0]["id"]
        with urlopen(f"http://127.0.0.1:{self.port}/api/papers/{pid}/original?space=default", timeout=30) as resp:
            self.assertTrue(resp.headers["Content-Disposition"].startswith("attachment"))
        with self.assertRaises(HTTPError) as ctx:
            urlopen(f"http://127.0.0.1:{self.port}/api/papers/vega2023/original?space=default", timeout=30)
        self.assertEqual(ctx.exception.code, 404)

    def test_note_endpoints(self):
        status, res = self.post("/api/annotations/create", {"source": "vega2023", "page": 3, "paragraph": 1, "note": "Two filters only.", "researcher": "ana"})
        self.assertEqual(status, 200, res)
        aid = res["annotation"]["id"]
        self.assertEqual(res["workspace"]["annotations"][0]["id"], aid)
        status, res = self.post("/api/annotations/create", {"source": "vega2023", "note": ""})
        self.assertEqual(status, 400)
        status, res = self.post("/api/annotations/update", {"id": aid, "note": "Changed."})
        self.assertEqual((status, res["annotation"]["note"]), (200, "Changed."))
        status, res = self.post("/api/annotations/delete", {"id": "../../etc/passwd"})
        self.assertEqual(status, 404)
        status, res = self.post("/api/annotations/delete", {"id": aid})
        self.assertEqual((status, res["workspace"]["annotations"]), (200, []))


if __name__ == "__main__":
    unittest.main()
