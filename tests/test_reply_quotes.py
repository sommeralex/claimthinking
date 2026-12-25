"""Quotes in answers of the AI Assistant are checked by code against the archived pages (CT-B120).

`test_assistant_sources.py` tests the same check behind POST /api/assistant/chat."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from claimthinking.graph import ResearchVault
from claimthinking.i18n import UI_PACKS
from claimthinking.models import Claim, Hypothesis, PageText, PaperDocument
from claimthinking.reply_quotes import check_reply_quotes
from claimthinking.spaces import load_space_vault

EXO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"
# Observed 2026-12-25 with qwen4:35b-a3b: altered and shortened, shown as if verbatim.
ALTERED = "the still light centre speaks for a planet and against a blend"
ON_PAGE = "The equal depth in four filters and the still light centre speak for a planet and against a blend."


def small_vault() -> ResearchVault:
    def paper(pid, title, *pages):
        return PaperDocument(id=pid, title=title, authors=["A"], year=2024, sha256="ab" * 32,
                             pages=[PageText(page=n, text=t) for n, t in pages])

    vault = ResearchVault(Path("unused"))
    vault.papers = {
        "wendt2024": paper(
            "wendt2024", "Dips of a Fictional Star",
            (1, "We saw a dip of 10.8 percent in every night.\n\nThe light-\ncurve stays flat out-\nside the dip."),
            (2, "The spectra neither confirm nor rule out a planet. A non-planetary cause is possible. It lasts 3 hours."),
            (3, ""),
            (4, "The dip—caused by dust near the star—is short."),
        ),
        "kim2025": paper("kim2025", "Light Centre Shifts Measured", (6, "The light centre moves by 1.8 mas during the dip.")),
    }
    vault.claims = {"C-001": Claim(id="C-001", title="Centre", statement="The centre shifts a lot in the dip", source="kim2025", page=6,
                                   quote="The light centre moves by 1.8 mas during the dip.")}
    vault.hypotheses = {"H-001": Hypothesis(id="H-001", title="A planet passes in front", statement="A planet causes every dip we see.")}
    return vault


class ReplyQuotesTest(unittest.TestCase):
    def one(self, reply, **kw):
        found = check_reply_quotes(reply, small_vault(), **kw)["quotes"]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def verdict(self, reply, **kw):
        q = self.one(reply, **kw)
        return q["status"], q.get("reason")

    def test_the_observed_answer_is_flagged_and_the_page_is_quoted(self):
        vault, _, _ = load_space_vault(EXO_VAULT, "default")
        for reply in (
            f'The page says "{ALTERED}" [s42_campaign2026 p.12].',
            f'- **s42_campaign2026 p.12**: "{ALTERED}"',
            f"Laut s42_campaign2026, S. 12: „{ALTERED}“.",
            f"> {ALTERED}\n> — s42_campaign2026, page 12",
            f"It says “{ALTERED}”.\n\nSee s42_campaign2026 p.12.",
        ):
            with self.subTest(reply=reply):
                res = check_reply_quotes(reply, vault)
                self.assertEqual((res["verified"], res["unverified"]), (0, 1))
                q = res["quotes"][0]
                self.assertEqual((q["status"], q["reason"], q["source"], q["page"]), ("unverified", "altered", "s42_campaign2026", 12))
                self.assertEqual(q["page_text"], ON_PAGE)
        true = "the equal depth in four filters and the still light centre speak for a planet and against a blend"
        q = check_reply_quotes(f'The page says "{true}" [s42_campaign2026 p.12].', vault)["quotes"][0]
        self.assertEqual((q["status"], q["page"], q["elided"]), ("verified", 12, False))
        self.assertEqual(q["sha256"], vault.papers["s42_campaign2026"].sha256)

    def test_word_for_word(self):
        for reply in (
            '"The spectra neither confirm nor rule out a planet" [wendt2024 p.2]',
            '"the spectra neither confirm nor rule out a planet." (wendt2024, page 2)',
            "wendt2024 p. 2 says 'neither confirm nor rule out a planet'.",
            "«neither confirm nor rule out a planet» (wendt2024 S. 2)",
            "„neither confirm nor rule out a planet“ [wendt2024, Seite 2]",
            '„neither confirm nor rule out a planet" [wendt2024, Seite 2]',
            '"The light-curve stays flat outside the dip" [wendt2024 p.1]',
            '"The lightcurve stays flat" [wendt2024 p.1]',
            '"neither confirm nor rule out a planet" [wendt2024 pp. 1-2]',
            '"neither confirm nor rule out a planet" [kim2025 p.6; wendt2024 p.2]',
            '"neither confirm nor rule out a planet" on page 2 of wendt2024',
            'According to wendt2024, "neither confirm nor rule out a planet" (p. 2).',
            "Dips of a Fictional Star, p. 2:\n\n- \"neither confirm nor rule out a planet\"",
            '| "neither confirm nor rule out a planet" | wendt2024 p.2 |',
            'C-001: "The light centre moves by 1.8 mas"',
            '"caused by dust near the star" [wendt2024 p.4]',
            'It is "neither confirm nor rule out a planet".',
        ):
            with self.subTest(reply=reply):
                self.assertEqual(self.verdict(reply), ("verified", None))

    def test_a_shown_gap_is_accepted_only_in_order_on_one_page(self):
        q = self.one('"The spectra … rule out a planet" [wendt2024 p.2]')
        self.assertEqual((q["status"], q["elided"]), ("verified", True))
        self.assertEqual(self.verdict('"rule out a planet ... The spectra neither" [wendt2024 p.2]')[0], "unverified")
        self.assertEqual(self.verdict('"We saw a dip [...] rule out a planet" [wendt2024]')[0], "unverified")

    def test_words_that_only_look_the_same(self):
        for reply in (
            '"a dip of 0.8 percent" [wendt2024 p.1]',  # the page says 10.8
            '"0.8 percent in every night" [wendt2024 p.1]',  # part of the number 10.8
            '"planetary cause is possible" [wendt2024 p.2]',  # the page says non-planetary
            '"nor rule out a plan" [wendt2024 p.2]',
            '"The spectra confirm a planet" [wendt2024 p.2]',
        ):
            with self.subTest(reply=reply):
                self.assertEqual(self.verdict(reply)[0], "unverified")

    def test_reasons(self):
        true = "neither confirm nor rule out a planet"
        cases = {
            f'"{true}" [wendt2024 p.1]': "wrong_page",
            f'"{true}" [kim2025 p.6]': "wrong_source",
            f'"{true}" [smith2019 p.4]': "wrong_source",
            '"Aliens built a big mirror" [smith2019 p.4]': "unknown_source",
            '"Aliens built a big mirror" [kim2025 p.6]': "not_found",
            '"Aliens built a big mirror" [wendt2024 p.3]': "no_text",
            '"Aliens built a big mirror", they say.': "no_source",
            'kim2025 p.6 says "A planet causes every dip we see".': "project_text",
        }
        for reply, reason in cases.items():
            with self.subTest(reply=reply):
                self.assertEqual(self.verdict(reply), ("unverified", reason))
        self.assertEqual(self.one(f'"{true}" [wendt2024 p.1]')["page"], 2)
        # The wording of a claim is not the wording of the page it rests on.
        self.assertEqual(self.verdict('C-001 (kim2025 p.6): "The centre shifts a lot in the dip"')[0], "unverified")

    def test_each_quote_gets_its_own_source(self):
        a, b = "neither confirm nor rule out a planet", "The light centre moves by 1.8 mas"
        for reply in (
            f'wendt2024 p.2 says "{a}", while kim2025 p.6 says "{b}".',
            f'"{a}" [wendt2024 p.2] and "{b}" [kim2025 p.6].',
            f'- wendt2024 p.2: "{a}"\n- kim2025 p.6: "{b}"',
            f'"{a}" (wendt2024 p.2). kim2025 p.6 adds "{b}".',
        ):
            with self.subTest(reply=reply):
                self.assertEqual(check_reply_quotes(reply, small_vault())["verified"], 2)
        swapped = check_reply_quotes(f'"{b}" [wendt2024 p.2] and "{a}" [kim2025 p.6].', small_vault())
        self.assertEqual([q["reason"] for q in swapped["quotes"]], ["wrong_source", "wrong_source"])

    def test_own_words_terms_and_code_are_not_quotes_from_a_document(self):
        self.assertEqual(self.verdict('H-001 ("A planet causes every dip we see") is open.')[0], "project")
        self.assertEqual(self.verdict('You asked "what moves the light centre".', question="So what moves the light centre?")[0], "project")
        for reply in ('The "blend" idea is weak.', "It isn't the planet's fault, it's the stars' light.", 'A 5" mirror.',
                      '```json\n{"a long key here": "with a long value"}\n```', '"Dips of a Fictional Star" is a paper.', "", "No quotes."):
            with self.subTest(reply=reply):
                self.assertEqual(check_reply_quotes(reply, small_vault())["quotes"], [])
        # Short, but with a number or directly attached to a source: checked.
        self.assertEqual(self.verdict('The dip is "0.8 percent" [wendt2024 p.1]')[0], "unverified")

    def test_a_quote_that_is_never_closed_is_checked(self):
        self.assertEqual(self.verdict('wendt2024 p.2 says "neither confirm nor deny a plan')[0], "unverified")
        self.assertEqual(self.verdict('wendt2024 p.2 says “neither confirm nor rule\n\n[This answer was cut off.]')[0], "verified")

    def test_positions_fit_javascript(self):
        reply = '🪐 It says "neither confirm nor rule out a planet" [wendt2024 p.2]'
        q = self.one(reply)
        units = reply.encode("utf-16-le")
        self.assertEqual(units[q["start"] * 2 : q["end"] * 2].decode("utf-16-le"), q["text"])
        self.assertEqual(q["text"], '"neither confirm nor rule out a planet"')

    def test_every_status_has_words_in_both_languages(self):
        en, de = UI_PACKS["en"]["reply_quotes"], UI_PACKS["de"]["reply_quotes"]
        self.assertEqual(sorted(en), sorted(de))
        for reason in ("altered", "wrong_page", "wrong_source", "not_found", "unknown_source", "no_text", "no_source", "project_text"):
            self.assertIn(f"tag_{reason}", en)
            self.assertIn(f"why_{reason}", en)
        for key in en:
            self.assertEqual(sorted(re.findall(r"\{\w+\}", en[key])), sorted(re.findall(r"\{\w+\}", de[key])), key)


if __name__ == "__main__":
    unittest.main()
