"""A quote counts as word for word only with whole words and whole numbers (CT-B121)."""

import random
import unittest

from claimthinking.models import PageText, PaperDocument, VerificationStatus
from claimthinking.quote_match import _positions, comparable, find_passage, readable
from claimthinking.verifier import verify_quote_against_paper

PAGE = (
    "We saw a dip of 10.8 percent in every night. A non-planetary cause is possible.\n"
    "The light-\ncurve stays flat out-\nside the dip. The drift was −5 K, with p < 0.05 and f(x) = 2.\n"
    "The dip—caused by dust—lasts 3–5 hours. The ﬁlter is new. COVID-\n19 is not relevant."
)


class QuoteMatchTest(unittest.TestCase):
    def status(self, quote):
        paper = PaperDocument(id="p", title="P", authors=[], year=2024, pages=[PageText(page=1, text=PAGE)])
        res = verify_quote_against_paper(quote, paper, 1)
        if res.status == VerificationStatus.VERIFIED:
            found = readable(PAGE)[res.char_start : res.char_end]
            self.assertEqual(comparable(found), comparable(quote))  # the positions name the passage
            self.assertIn(found, res.context_excerpt)
        return res.status

    def test_a_part_of_a_number_or_word_is_not_verified(self):
        for quote in ("0.8 percent in every night", "8 percent in every night", "planetary cause is possible", "a dip of 10",
                      "a dip of 1", "We saw a di", "5 K, with p", "5 hours", "0.05 and f(x) = 20", "we saw a dip"):
            with self.subTest(quote=quote):
                self.assertNotEqual(self.status(quote), VerificationStatus.VERIFIED)

    def test_the_same_words_are_verified_however_the_page_sets_them(self):
        for quote in ("a dip of 10.8 percent in every night", "A non-planetary cause is possible.", "The light-curve stays flat",
                      "The lightcurve stays flat outside the dip", "-5 K, with p < 0.05", "−5 K", "(x) = 2", "caused by dust",
                      "The dip — caused by dust", "lasts 3-5 hours", "The filter is new", "COVID-19 is not relevant", "< 0.05"):
            with self.subTest(quote=quote):
                self.assertEqual(self.status(quote), VerificationStatus.VERIFIED)

    def test_an_empty_quote_is_found_nowhere(self):
        self.assertIsNone(find_passage("  ", PAGE))
        self.assertIsNone(find_passage("a", ""))

    def test_positions_belong_to_the_compared_text(self):
        rnd = random.Random(1)
        parts = ["light", "-", "- ", " ", "ﬁ", "—", "–", "−", "3", "\n", "--", "'", "«", "ß", "_", ".", "é"]
        for _ in range(4000):
            text = readable("".join(rnd.choice(parts) for _ in range(rnd.randint(1, 14))))
            places = _positions(text)
            self.assertEqual(len(places), len(comparable(text)), repr(text))


if __name__ == "__main__":
    unittest.main()
