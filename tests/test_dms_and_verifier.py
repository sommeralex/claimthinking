import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from claimthinking.dms import (
    build_dms_manifest,
    export_bibtex,
    export_csl_json,
    export_ris,
    ingest_document_to_vault,
    parse_bibtex_entries,
    read_zotero_readonly,
)
from claimthinking.models import PageText, TLPLevel, VerificationStatus
from claimthinking.utils import normalize_for_quote_match, repair_mojibake
from claimthinking.verifier import verify_quote_against_paper


class TestDMSAndVerifier(unittest.TestCase):
    def test_mojibake_repair_and_hyphenation_normalization(self):
        broken = "WÃ¤rmeÃ¼bertragung und Sprung-\ntemperatur mit Â± 0.5 K."
        repaired = repair_mojibake(broken)
        self.assertIn("Wärmeübertragung", repaired)
        self.assertIn("± 0.5", repaired)

        norm = normalize_for_quote_match(broken)
        self.assertIn("Sprungtemperatur", norm)

    def test_ingest_and_verbatim_quote_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            doc = ingest_document_to_vault(
                vault_dir=vault,
                citation_key="test2026",
                title="Testing Verbatim Proof",
                authors=["Ada Lovelace", "Carl Sagan"],
                year=2026,
                pages=[
                    PageText(page=1, text="Introductory context across two\nlines."),
                    PageText(
                        page=2,
                        text="Below the critical temper-\nature, resistance drops to zero.",
                    ),
                ],
                doi="10.1000/test2026",
                tlp=TLPLevel.RED,
            )
            self.assertEqual(doc.tlp, TLPLevel.RED)
            self.assertEqual(len(doc.pages), 2)

            # Exact quote across line-break hyphenation passes
            ok = verify_quote_against_paper(
                quote="Below the critical temperature, resistance drops to zero.",
                paper=doc,
                cited_page=2,
            )
            self.assertEqual(ok.status, VerificationStatus.VERIFIED)
            self.assertEqual(ok.matched_page, 2)

            # Wrong page cited is flagged as mismatch with true page identified
            wrong_page = verify_quote_against_paper(
                quote="Below the critical temperature, resistance drops to zero.",
                paper=doc,
                cited_page=1,
            )
            self.assertEqual(wrong_page.status, VerificationStatus.MISMATCH)
            self.assertEqual(wrong_page.matched_page, 2)

            # Altered wording is caught
            tampered = verify_quote_against_paper(
                quote="Below the critical temperature, resistance becomes roughly negligible.",
                paper=doc,
                cited_page=2,
            )
            self.assertNotEqual(tampered.status, VerificationStatus.VERIFIED)

            # DMS exports & audit log
            manifest = build_dms_manifest([doc])
            self.assertEqual(manifest[0]["tlp"], "TLP:RED")
            self.assertIn("dc:title", manifest[0]["dublin_core"])
            self.assertIn("@article{test2026", export_bibtex([doc]))
            self.assertEqual(export_csl_json([doc])[0]["id"], "test2026")
            self.assertIn("TY  - JOUR", export_ris([doc]))

            audit_file = vault / ".claimthinking" / "dms_audit.jsonl"
            self.assertTrue(audit_file.exists())
            entry = json.loads(audit_file.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(entry["action"], "INGEST_AIP")

    def test_bibtex_parser_and_zotero_readonly_snapshot(self):
        bib = """@article{vega2023,
  title = {Achromatic Depth},
  author = {L. Vega and K. Patel},
  year = {2023},
  doi = {10.3847/test}
}"""
        parsed = parse_bibtex_entries(bib)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["id"], "vega2023")
        self.assertEqual(parsed[0]["year"], 2023)

        # Synthetic Zotero SQLite schema test
        with tempfile.TemporaryDirectory() as tmp:
            zdb = Path(tmp) / "zotero.sqlite"
            conn = sqlite3.connect(str(zdb))
            conn.executescript(
                """
                CREATE TABLE itemTypes (itemTypeID INTEGER PRIMARY KEY, typeName TEXT);
                CREATE TABLE items (itemID INTEGER PRIMARY KEY, key TEXT, itemTypeID INTEGER);
                CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
                CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value TEXT);
                CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER, valueID INTEGER);
                INSERT INTO itemTypes VALUES (1, 'journalArticle');
                INSERT INTO items VALUES (10, 'ABCD1234', 1);
                INSERT INTO fields VALUES (1, 'title'), (2, 'DOI');
                INSERT INTO itemDataValues VALUES (1, 'Sample Zotero Paper'), (2, '10.1234/zot');
                INSERT INTO itemData VALUES (10, 1, 1), (10, 2, 2);
                """
            )
            conn.commit()
            conn.close()
            rows = read_zotero_readonly(zdb)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Sample Zotero Paper")


if __name__ == "__main__":
    unittest.main()
