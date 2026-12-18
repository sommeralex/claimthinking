"""Numerical checks and independently calculable reference cases."""

import math
import unittest

from claimthinking.number_checks import _test_probability, check_reported_p, whole_number_mean_is_possible


class ReportedPValueTests(unittest.TestCase):
    def test_reference_probabilities(self):
        for kind, stat, dfs, expected in (
            ("z", 1.96, (), 0.04999579029644087),
            ("t", 1.0, (1.0,), 0.5),  # Cauchy distribution
            ("t", 2.0, (2.0,), 1 - 2 / math.sqrt(6)),
            ("F", 3.0, (2.0, 2.0), 0.25),  # F(2, 2) survival is 1 / (1 + x)
            ("χ²", 4.0, (2.0,), math.exp(-2)),  # chi-square(2) is exponential
            ("χ²", 0.5, (2.0,), math.exp(-0.25)),  # exercises the series branch
            ("r", 0.42, (2.0,), 0.58),  # r is uniform under the null when the df is 2
        ):
            with self.subTest(kind=kind, stat=stat, dfs=dfs):
                self.assertAlmostEqual(_test_probability(kind, stat, dfs), expected, places=12)

    def test_reported_precision_and_test_direction(self):
        self.assertIn("can match at the printed precision", check_reported_p("t", "2.10", (28,), "=", ".045"))
        self.assertIn("can match at the printed precision", check_reported_p("F", "3.0", (2, 2), "<", ".25"))
        self.assertIn("one-sided", check_reported_p("z", "1.96", (), "=", ".025"))
        self.assertIn("one-sided", check_reported_p("z", "-1.96", (), "=", ".975"))
        self.assertIn("outside the range", check_reported_p("t", "2.10", (28,), "<", ".001"))
        self.assertIn("degrees of freedom", check_reported_p("r", ".45", (), "<", ".001"))
        self.assertIn("outside the valid range", check_reported_p("r", "1.1", (28,), "<", ".001"))


class WholeNumberMeanTests(unittest.TestCase):
    def test_exact_rounded_mean_feasibility(self):
        self.assertFalse(whole_number_mean_is_possible("3.45", 28))
        self.assertTrue(whole_number_mean_is_possible("3.46", 28))
        self.assertTrue(whole_number_mean_is_possible("-3.46", 28))
        self.assertFalse(whole_number_mean_is_possible("3.460", 28))
        self.assertTrue(whole_number_mean_is_possible("3.13", 8))  # 25/8, ties away from zero
        self.assertTrue(whole_number_mean_is_possible("3.12", 8))  # 25/8, ties to even
        self.assertFalse(whole_number_mean_is_possible("3.11", 8))
        with self.assertRaises(ValueError):
            whole_number_mean_is_possible("3.45", 0)
