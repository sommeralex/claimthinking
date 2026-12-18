"""Recompute reported test probabilities and check rounded means using only Python."""

from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction


_TOLERANCE = 2e-14
_TINY = 1e-300
_MAX_ITERATIONS = 2000


def _nonzero(value: float) -> float:
    return value if abs(value) >= _TINY else math.copysign(_TINY, value)


def _beta_fraction(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (modified Lentz method)."""
    c = 1.0
    d = 1.0 / _nonzero(1 - (a + b) * x / (a + 1))
    fraction = d
    for m in range(1, _MAX_ITERATIONS + 1):
        double = 2 * m
        even = m * (b - m) * x / ((a + double - 1) * (a + double))
        odd = -(a + m) * (a + b + m) * x / ((a + double) * (a + double + 1))
        for coefficient in (even, odd):
            d = 1.0 / _nonzero(1 + coefficient * d)
            c = _nonzero(1 + coefficient / c)
            update = c * d
            fraction *= update
        if abs(update - 1) < _TOLERANCE:
            return fraction
    raise ArithmeticError("Incomplete beta did not converge")


def _regularized_beta(x: float, a: float, b: float) -> float:
    if x <= 0 or x >= 1:
        return min(1.0, max(0.0, x))
    prefactor = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return prefactor * _beta_fraction(a, b, x) / a
    return 1 - prefactor * _beta_fraction(b, a, 1 - x) / b


def _gamma_survival(a: float, x: float) -> float:
    """Regularized upper incomplete gamma, using the series or continued fraction."""
    if x == 0:
        return 1.0
    prefactor = math.exp(a * math.log(x) - x - math.lgamma(a))
    if x < a + 1:
        term = total = 1 / a
        for n in range(1, _MAX_ITERATIONS + 1):
            term *= x / (a + n)
            total += term
            if term <= total * _TOLERANCE:
                return 1 - total * prefactor
    else:
        b = x + 1 - a
        c = 1.0 / _TINY
        d = fraction = 1.0 / _nonzero(b)
        for n in range(1, _MAX_ITERATIONS + 1):
            coefficient = n * (a - n)
            b += 2
            d = 1.0 / _nonzero(b + coefficient * d)
            c = _nonzero(b + coefficient / c)
            update = c * d
            fraction *= update
            if abs(update - 1) < _TOLERANCE:
                return fraction * prefactor
    raise ArithmeticError("Incomplete gamma did not converge")


def _test_probability(kind: str, statistic: float, dfs: tuple[float, ...]) -> float:
    """Two-sided for t, z and Pearson r. Upper tail for F and chi-square."""
    if not math.isfinite(statistic) or any(not math.isfinite(df) or df <= 0 for df in dfs):
        raise ValueError("Invalid statistic or degrees of freedom")
    if kind == "z" and not dfs:
        return math.erfc(statistic / math.sqrt(2))
    if kind in {"t", "r"} and len(dfs) == 1:
        df = dfs[0]
        if kind == "r":
            return _regularized_beta((1 - statistic) * (1 + statistic), df / 2, 0.5)
        return _regularized_beta(df / (df + statistic * statistic), df / 2, 0.5)
    if kind == "F" and len(dfs) == 2:
        numerator, denominator = dfs
        return _regularized_beta(denominator / (denominator + numerator * statistic), denominator / 2, numerator / 2)
    if kind in {"χ2", "χ²", "chi2", "chi-square"} and len(dfs) == 1:
        return _gamma_survival(dfs[0] / 2, statistic / 2)
    raise ValueError("Missing or unsupported degrees of freedom")


def _rounding_half_width(number: Decimal) -> Decimal:
    return Decimal(5).scaleb(number.as_tuple().exponent - 1)


def _report_matches(low: float, high: float, operator: str, reported: Decimal) -> bool:
    limit = float(reported)
    if operator == "=":
        half_width = float(_rounding_half_width(reported))
        return high >= limit - half_width and low <= limit + half_width
    if operator in {"<", "≤"}:
        return low < limit or (operator == "≤" and low == limit)
    return high > limit or (operator == "≥" and high == limit)


def check_reported_p(kind: str, value: str, dfs: tuple[float, ...], operator: str, p_text: str) -> str:
    """Compare the report with all probabilities compatible with the printed statistic."""
    statistic = Decimal(value)
    reported = Decimal(p_text)
    unsigned = kind not in {"t", "r", "z"}
    if not 0 <= reported <= 1 or (unsigned and statistic < 0) or (kind == "r" and abs(statistic) > 1):
        return "The numbers are outside the valid range for this test."
    try:
        magnitude = statistic.copy_abs()
        half_width = _rounding_half_width(statistic)
        lower_stat = float(max(Decimal(0), magnitude - half_width))
        upper_stat = float(magnitude + half_width)
        if kind == "r":
            upper_stat = min(upper_stat, 1.0)
        center = _test_probability(kind, float(magnitude), dfs)
        low = _test_probability(kind, upper_stat, dfs)
        high = _test_probability(kind, lower_stat, dfs)
        if any(not 0 <= probability <= 1 for probability in (low, center, high)):
            raise ArithmeticError("Probability is outside its valid range")
    except ValueError:
        return "The quote does not give usable degrees of freedom or statistic values for this check."
    except ArithmeticError:
        return "The calculation did not converge at this scale."

    computed = "upper-tail" if unsigned else "two-sided"
    result = f"Calculated {computed} p ≈ {center:.4g}."
    if _report_matches(low, high, operator, reported):
        return f"{result} The reported p-value can match at the printed precision."
    if not unsigned:
        alternatives = ((low / 2, high / 2), (1 - high / 2, 1 - low / 2))
        if any(_report_matches(bottom, top, operator, reported) for bottom, top in alternatives):
            return f"{result} The reported p-value can match a one-sided test. Check which test the paper used."
    return f"{result} The reported p-value falls outside the range allowed by the printed precision."


def whole_number_mean_is_possible(value: str, sample_size: int) -> bool:
    """Find a whole-number sum that rounds to the printed mean at the given sample size.

    Accept either ties away from zero or ties to even. If there is no way to match,
    a change between those rounding conventions cannot explain the discrepancy.
    """
    if sample_size < 1:
        raise ValueError("A sample size must be positive")
    mean = Decimal(value)
    center = Fraction(mean)
    width = Fraction(_rounding_half_width(mean))
    low, high = sample_size * (center - width), sample_size * (center + width)
    candidate = math.floor(low) + 1
    if candidate < high:
        return True

    # Only boundary totals can still work. Check whether each rounds to the printed digit.
    scaled_mean = center / (2 * width)
    digit_is_even = scaled_mean.numerator % 2 == 0
    return (
        low.denominator == 1 and (digit_is_even or mean > 0)
        or high.denominator == 1 and (digit_is_even or mean < 0)
    )
