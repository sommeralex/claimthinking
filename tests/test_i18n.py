"""Unit and HTTP tests for CT-B113 EN + DE (AT/DE/CH) UI language pack."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

from claimthinking.decision_models import render_board_dossier_html
from claimthinking.i18n import UI_PACKS, get_all_ui_packs, get_ui_pack, normalize_lang
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.spaces import load_space_vault

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestI18nPacks(unittest.TestCase):
    def test_en_and_de_key_parity_and_german_glossary(self) -> None:
        en = UI_PACKS["en"]
        de = UI_PACKS["de"]
        for section in ("nav", "decide", "dossier"):
            with self.subTest(section=section):
                self.assertEqual(sorted(en[section].keys()), sorted(de[section].keys()))
        self.assertEqual(sorted(en["lenses"].keys()), sorted(de["lenses"].keys()))
        for lens in en["lenses"]:
            self.assertEqual(sorted(en["lenses"][lens].keys()), sorted(de["lenses"][lens].keys()))
        self.assertGreaterEqual(len(de["glossary_de"]), 30)
        self.assertEqual(normalize_lang("de-AT"), "de")
        self.assertEqual(normalize_lang("de-CH"), "de")
        self.assertEqual(normalize_lang("fr"), "en")
        self.assertEqual(get_ui_pack("de-DE")["lang"], "de")

    def test_german_bjr_dossier_rendering(self) -> None:
        vault, _, _ = load_space_vault(DEMO_VAULT, "austria-bjr-erp")
        html_de, sha_de = render_board_dossier_html(
            space_name="AlpenWerk AG",
            vault=vault,
            vault_dir=DEMO_VAULT,
            space_id="austria-bjr-erp",
            lang="de",
        )
        self.assertEqual(len(sha_de), 64)
        self.assertIn('<html lang="de">', html_de)
        self.assertIn("Vorstands-Entscheidungsdossier", html_de)
        self.assertIn("§ 84 Abs. 1a AktG", html_de)
        self.assertIn("keine Rechtsberatung", html_de)

    def test_workspace_embeds_i18n_and_http_endpoints(self) -> None:
        ws = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=False)
        self.assertEqual(sorted(ws["i18n"].keys()), sorted(get_all_ui_packs().keys()))

        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(DEMO_VAULT))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/i18n", timeout=5) as r:
                data = json.loads(r.read().decode("utf-8"))
                self.assertIn("de", data["packs"])
                self.assertIn("en", data["packs"])
            with urlopen(f"http://127.0.0.1:{port}/api/governance/dossier?space=austria-bjr-erp&lang=de", timeout=5) as r:
                body = r.read().decode("utf-8")
                self.assertIn('<html lang="de">', body)
                self.assertIn("Vorstands-Entscheidungsdossier", body)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
