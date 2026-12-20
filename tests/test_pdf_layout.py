"""Paragraph-exact text from PDFs (CT-B61): reading order, columns and paragraph breaks."""

import json
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from claimthinking import pdf_layout
from claimthinking.dms import extract_pdf_pages, ingest_document_to_vault, read_pdf
from claimthinking.hypothesis_provenance import split_paragraphs
from claimthinking.pdf_layout import Segment, page_paragraphs, segments_from_chars
from claimthinking.uploads import describe_ingested

NEEDS_PDFIUM = unittest.skipUnless(pdf_layout.available(), "pypdfium2 is not installed")

TITLE = "A fictional two-column test paper"
LEFT = [
    "First paragraph of the left column. The depth of the signal is the same in every filter, as a planet would show it.",
    "Second paragraph of the left column. A background binary would give a depth that changes with the colour of the light.",
    "Third paragraph of the left column. Nine transits were timed and none of them was early or late.",
]
RIGHT = [
    "First paragraph of the right column. Spots on the star would change the depth from week to week, which was not seen.",
    "Second paragraph of the right column. The numbers of this page are invented and belong to no observation.",
]


def column(paras, x, top=700.0, width=200.0, size=10.0, leading=12.0, gap=0.0, indent=12.0, chars=40):
    """Lines of a justified column: (text, x0, x1, baseline)."""
    out, y = [], top
    for p in paras:
        lines = textwrap.wrap(p, chars)
        for i, line in enumerate(lines):
            start = x + (indent if i == 0 else 0)
            end = x + width if i < len(lines) - 1 else start + len(line) * 5
            out.append((line, start, end, y))
            y -= leading
        y -= gap
    return out


def segs(lines, size=10.0):
    return [Segment(t, x0, y, x1, y + size, size) for t, x0, x1, y in lines]


def flat(paras):
    return [" ".join(p.split()) for p in paras]


def two_column_pdf() -> bytes:
    """A one-page PDF (standard library only) that draws the page row by row ACROSS both columns,
    so a reader that follows the drawing order mixes the two columns."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    rows = {}
    for side, (paras, x) in enumerate(((LEFT, 60), (RIGHT, 320))):
        for text, x0, _, y in column(paras, x, top=680, gap=8, indent=0, chars=44):
            rows.setdefault(y, []).append((side, x0, text))
    ops = [f"BT /F1 16 Tf 60 730 Td ({esc(TITLE)}) Tj ET"]
    for y in sorted(rows, reverse=True):
        for _, x0, text in sorted(rows[y]):
            ops.append(f"BT /F1 10 Tf {x0} {y} Td ({esc(text)}) Tj ET")
    ops.append("BT /F1 8 Tf 304 40 Td (1) Tj ET")  # page number in the middle
    stream = "\n".join(ops).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)


class LayoutRuleTests(unittest.TestCase):
    """The rules work on positions, so they are tested without any PDF library."""

    def test_two_columns_are_read_one_after_the_other(self):
        page = segs([(TITLE + " with a long title line", 60, 520, 760)]) + segs(column(LEFT, 60) + column(RIGHT, 320))
        page.sort(key=lambda s: (-s.y0, s.x0))  # row by row, the wrong order
        self.assertEqual(flat(page_paragraphs(page))[1:], LEFT + RIGHT)

    def test_a_page_number_between_the_columns_does_not_hide_them(self):
        page = segs(column(LEFT, 60) + column(RIGHT, 270)) + [Segment("12", 262, 40, 269, 50)]
        self.assertEqual(flat(page_paragraphs(page)), LEFT + RIGHT + ["12"])

    def test_a_line_across_the_page_ends_the_columns_above_it(self):
        page = segs(column(LEFT[:2], 60) + column(RIGHT, 320) + [("A caption across the whole page between two halves.", 60, 520, 560)]
                    + column(LEFT[1:], 60, top=530) + column(RIGHT[::-1], 320, top=530))
        self.assertEqual(
            flat(page_paragraphs(page)),
            LEFT[:2] + RIGHT + ["A caption across the whole page between two halves."] + LEFT[1:] + RIGHT[::-1],
        )

    def test_paragraphs_by_gap_indent_and_bullet(self):
        for how in ({"gap": 8.0, "indent": 0.0}, {"gap": 0.0, "indent": 12.0}):
            self.assertEqual(flat(page_paragraphs(segs(column(LEFT, 60, **how)))), LEFT, how)
        items = ["• " + LEFT[0], "• " + LEFT[1]]
        self.assertEqual(flat(page_paragraphs(segs(column(items, 60, indent=0.0)))), items)

    def test_references_with_a_hanging_indent(self):
        lines, y = [], 700.0
        refs = [f"[{n}] Demo, A. and Sample, B. An invented paper about transits. Journal of Nothing, volume {n}." for n in (1, 2, 3)]
        for ref in refs:
            for i, line in enumerate(textwrap.wrap(ref, 40)):
                lines.append((line, 60 if i == 0 else 75, 260, y))
                y -= 12
        self.assertEqual(flat(page_paragraphs(segs(lines))), refs)

    def test_a_table_does_not_become_columns(self):
        rows = [(f"Filter {c}", 60, 110, 700 - 14 * i) for i, c in enumerate("griz")]
        rows += [(f"{i}.01", 200, 220, 700 - 14 * i) for i in range(4)]
        text = "\n".join(page_paragraphs(segs(rows)))
        self.assertIn("Filter g 0.01", text)
        self.assertIn("Filter z 3.01", text)

    def test_a_table_at_the_top_of_a_column_does_not_hide_the_columns(self):
        table = [(t, x, x + 40, 750 - 20 * i) for i in range(4) for t, x in ((f"Option {i}", 70), ("32 000 EUR", 130), ("low risk", 190))]
        page = segs(table + column(LEFT[:1], 60, top=650, indent=0) + column(RIGHT + LEFT[1:], 320, top=750))
        found = flat(page_paragraphs(page))
        self.assertEqual(found[-5:], LEFT[:1] + RIGHT + LEFT[1:])

    def test_no_word_is_added_or_lost(self):
        page = segs(column(LEFT, 60) + column(RIGHT, 320))
        self.assertEqual(sorted(" ".join(s.text for s in page).split()), sorted(" ".join(page_paragraphs(page)).split()))

    def test_a_line_that_jumps_back_starts_a_new_piece(self):
        # PDFium reports no line end after some hyphens ("ver-" / "sion").
        chars = [(c, (100 + 5 * i, 100, 105 + 5 * i, 110)) for i, c in enumerate("ver-")]
        chars += [(c, (60 + 5 * i, 89, 65 + 5 * i, 99)) for i, c in enumerate("sion")]
        self.assertEqual([s.text for s in segments_from_chars(chars)], ["ver-", "sion"])


class PdfFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vault = Path(tmp.name)
        self.pdf = self.vault / "two.pdf"
        self.pdf.write_bytes(two_column_pdf())

    def ingest(self):
        return ingest_document_to_vault(self.vault, "two", TITLE, ["Demo"], 2026, source_path=self.pdf)

    @NEEDS_PDFIUM
    def test_two_column_pdf_comes_out_in_reading_order_with_paragraph_numbers(self):
        doc = self.ingest()  # read back from the archived Markdown, as the reader does
        self.assertEqual(flat(split_paragraphs(doc.pages[0].text)), [TITLE] + LEFT + RIGHT + ["1"])
        self.assertEqual(describe_ingested(doc, ".pdf")["warnings"], [])
        log = "".join(p.read_text(encoding="utf-8") for p in self.vault.rglob("*.jsonl"))
        self.assertIn("pypdfium2", json.dumps(log))

    @NEEDS_PDFIUM
    def test_the_demo_report_keeps_its_paragraphs(self):
        root = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault" / "papers"
        archived = (root / "s42_campaign2026.md").read_text(encoding="utf-8")
        for page in extract_pdf_pages(root / "_pdfs" / "s42_campaign2026.pdf"):
            paras = flat(split_paragraphs(page.text))[:-1]  # the last one is the printed footer
            section = archived.split(f"## Page {page.page}\n", 1)[1].split("\n## Page ", 1)[0]
            self.assertEqual(paras, flat(split_paragraphs(section)), f"page {page.page}")

    def test_without_pypdfium2_the_text_still_comes_in_and_the_upload_says_what_is_missing(self):
        try:
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("pypdf is not installed")
        with mock.patch.object(pdf_layout, "pdfium", None):
            pages, by = read_pdf(self.pdf)
            self.assertIn("First paragraph of the right column", " ".join(pages[0].text.split()))
            self.assertIn("pypdf", by)
            self.assertIn("pypdfium2", describe_ingested(self.ingest(), ".pdf")["warnings"][0])


if __name__ == "__main__":
    unittest.main()
