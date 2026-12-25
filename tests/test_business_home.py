"""CT-B119: the business story on Home, the wording packs and the Decide tabs."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from claimthinking.i18n_strings import LENS_STRINGS, STRINGS_DE
from claimthinking.project_status import parse_peacethinking_comparison, parse_usp_matrix
from claimthinking.server import build_workspace_payload

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "claimthinking" / "viz" / "ui"
APP = (UI / "app.js").read_text(encoding="utf-8")
HTML = (UI / "index.html").read_text(encoding="utf-8")


class TestBusinessStory(unittest.TestCase):
    def test_figures_are_what_the_engines_compute(self) -> None:
        text = re.search(r"const EXAMPLE_DECISION = \{(.*?)\};", APP).group(1)
        fig = {k: float(v) for k, v in re.findall(r"(\w+): (-?\d+)", text)}
        ws = build_workspace_payload(ROOT / "examples" / "exoplanet_vault", space_id="austria-bjr-erp")
        scores = [r["weighted_score"] for r in ws["mcda"][0]["analysis"]["weighted_sum"]["ranking"]]
        self.assertEqual([fig["scoreA"], fig["scoreB"]], scores)
        a, b = ws["cba"][0]["analysis"]["options"]
        for key, option, case in (("worstA", a, "worst"), ("bestA", a, "best"), ("worstB", b, "worst"), ("bestB", b, "best")):
            self.assertAlmostEqual(fig[key], option["scenarios"][case]["npv"], delta=1, msg=key)
        bjr = ws["governance"]["bjr"]
        self.assertEqual((fig["checks"], fig["checks"]), (bjr["passed_count"], bjr["total_checks"]))
        self.assertEqual(fig["quotes"], sum(1 for c in ws["claims"] if c["verified"]))
        self.assertEqual(len(ws["claims"]), fig["quotes"])
        self.assertEqual([0.4, 0.3, 0.3], [c["weight"] for c in ws["mcda"][0]["criteria"]])

    def test_decide_has_four_tabs_and_every_card(self) -> None:
        view = HTML[HTML.index('id="view-decide"'):HTML.index('id="view-project"')]
        panels = re.findall(r'data-subpanel="(decide-\w+)"', view)
        self.assertEqual(4, len(panels))
        for panel in panels:
            self.assertIn(f'id="{panel}"', view)
        for card in ("Mcda", "Cba", "Gov", "Game", "VoteCal", "Playbook"):
            self.assertEqual(1, view.count(f'id="decide{card}Card"'))


class TestWording(unittest.TestCase):
    def test_numbers_survive_translation(self) -> None:
        for pack in (STRINGS_DE, *LENS_STRINGS.values()):
            for source, target in pack.items():
                holes = re.findall(r"\{[nx]\d?\}", source)
                self.assertEqual(len(holes), len(set(holes)), source)
                self.assertLessEqual(set(re.findall(r"\{[nx]\d?\}", target)), set(holes), source)

    def test_lens_words_have_german(self) -> None:
        missing = [t for t in LENS_STRINGS["business"].values() if t not in STRINGS_DE]
        self.assertEqual([], missing)

    def test_quotes_are_never_reworded(self) -> None:
        keep = re.search(r'const WORDING_KEEP = "([^"]+)"', APP).group(1)
        for selector in ("blockquote", ".quote-box", ".question-quote", ".hc-excerpt", ".reader-split"):
            self.assertIn(selector, keep)

    def test_comparison_tables(self) -> None:
        cmp = parse_peacethinking_comparison(ROOT / "docs" / "CLAIMTHINKING_VS_PEACETHINKING.md")
        self.assertEqual(len(cmp["rows"]), len(cmp["rows_de"]))
        self.assertNotIn("`", str(cmp["rows"]))
        usp = parse_usp_matrix(ROOT / "docs" / "FEATURES.md")
        self.assertTrue([r for r in usp["rows"] if r["group"] == "Decisions and the board"])
        for tool in ("Cloverpop / 1000minds", "Sherpany / Brainloop"):
            self.assertIn(tool, usp["columns"])


if __name__ == "__main__":
    unittest.main()
