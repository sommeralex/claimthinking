"""Deterministic SI dimensional analysis, unit conversion, and interval comparison.

Provides zero-dependency unit scaling and dimensional compatibility checks across
quantitative claims, plus optional Pint/Astropy hooks when installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


# Base dimensions tuple: (M, L, T, Theta, dimensionless_kind)
# Mapping unit symbol -> (scale_to_canonical, dimension_signature)
_UNIT_REGISTRY: Dict[str, Tuple[float, str]] = {
    # Dimensionless / fractional
    "": (1.0, "dimensionless"),
    "1": (1.0, "dimensionless"),
    "ratio": (1.0, "dimensionless"),
    "%": (1e-2, "fraction"),
    "percent": (1e-2, "fraction"),
    "ppm": (1e-6, "fraction"),
    "ppb": (1e-9, "fraction"),
    # Time (canonical: seconds)
    "s": (1.0, "time"),
    "sec": (1.0, "time"),
    "ms": (1e-3, "time"),
    "us": (1e-6, "time"),
    "min": (60.0, "time"),
    "h": (3600.0, "time"),
    "hr": (3600.0, "time"),
    "d": (86400.0, "time"),
    "day": (86400.0, "time"),
    "days": (86400.0, "time"),
    "yr": (31557600.0, "time"),
    "year": (31557600.0, "time"),
    # Length (canonical: meters)
    "m": (1.0, "length"),
    "km": (1e3, "length"),
    "cm": (1e-2, "length"),
    "mm": (1e-3, "length"),
    "um": (1e-6, "length"),
    "µm": (1e-6, "length"),
    "nm": (1e-9, "length"),
    "au": (1.495978707e11, "length"),
    "pc": (3.085677581e16, "length"),
    "ly": (9.460730472e15, "length"),
    # Angle (canonical: arcsec)
    "arcsec": (1.0, "angle"),
    "mas": (1e-3, "angle"),
    "uas": (1e-6, "angle"),
    "µas": (1e-6, "angle"),
    "deg": (3600.0, "angle"),
    "rad": (206264.806247, "angle"),
    # Velocity (canonical: m/s)
    "m/s": (1.0, "velocity"),
    "km/s": (1e3, "velocity"),
    "cm/s": (1e-2, "velocity"),
    # Temperature (canonical: K)
    "k": (1.0, "temperature"),
    "mk": (1e-3, "temperature"),
    # Frequency (canonical: Hz)
    "hz": (1.0, "frequency"),
    "khz": (1e3, "frequency"),
    "mhz": (1e6, "frequency"),
    "ghz": (1e9, "frequency"),
    # Energy / Power
    "j": (1.0, "energy"),
    "kj": (1e3, "energy"),
    "erg": (1e-7, "energy"),
    "ev": (1.602176634e-19, "energy"),
    "w": (1.0, "power"),
    "erg/s": (1e-7, "power"),
    # Mass
    "kg": (1.0, "mass"),
    "g": (1e-3, "mass"),
    # Flux / Magnitude-like
    "jy": (1.0, "flux_density"),
    "mjy": (1e-3, "flux_density"),
}


@dataclass
class CanonicalInterval:
    """Quantitative measurement converted into canonical dimension & [low, high] bounds."""

    claim_id: str
    source: str
    quantity: str
    raw_value: float
    raw_uncertainty: float
    raw_unit: str
    dimension: str
    canonical_value: float
    canonical_uncertainty: float
    low: float
    high: float
    comparator: str = "approx"


def parse_unit(unit_str: str) -> Optional[Tuple[float, str]]:
    """Resolve unit string to `(scale_factor, dimension_signature)` or None if unknown."""
    key = (unit_str or "").strip().lower()
    if key in _UNIT_REGISTRY:
        return _UNIT_REGISTRY[key]
    return None


def to_canonical_interval(
    claim_id: str,
    source: str,
    quantity: str,
    value: float,
    uncertainty: Optional[float],
    unit: str,
    comparator: str = "approx",
) -> Tuple[Optional[CanonicalInterval], Optional[str]]:
    """Convert measurement + uncertainty to canonical interval; returns error if unit unknown."""
    resolved = parse_unit(unit)
    if resolved is None:
        return None, f"Unrecognized unit '{unit}' on claim '{claim_id}'."

    scale, dim = resolved
    unc = abs(float(uncertainty)) if uncertainty is not None else 0.0
    c_val = float(value) * scale
    c_unc = unc * scale

    if comparator in ("lt", "le"):
        low = float("-inf")
        high = c_val
    elif comparator in ("gt", "ge"):
        low = c_val
        high = float("inf")
    else:
        low = c_val - c_unc
        high = c_val + c_unc

    return (
        CanonicalInterval(
            claim_id=claim_id,
            source=source,
            quantity=quantity,
            raw_value=float(value),
            raw_uncertainty=unc,
            raw_unit=unit,
            dimension=dim,
            canonical_value=c_val,
            canonical_uncertainty=c_unc,
            low=low,
            high=high,
            comparator=comparator,
        ),
        None,
    )


def intervals_compatible(a: CanonicalInterval, b: CanonicalInterval) -> bool:
    """Return True if two intervals in the same dimension have a non-empty intersection."""
    if a.dimension != b.dimension:
        return False
    return max(a.low, b.low) <= min(a.high, b.high)


def analyze_quantity_consistency(
    intervals: List[CanonicalInterval],
) -> Dict[str, object]:
    """Check dimensional compatibility and mutual interval overlap for one quantity."""
    if not intervals:
        return {"compatible": True, "dimensions": [], "conflicts": []}

    dims = sorted({iv.dimension for iv in intervals})
    conflicts: List[Dict[str, object]] = []

    if len(dims) > 1:
        conflicts.append(
            {
                "type": "dimension_mismatch",
                "dimensions": dims,
                "claims": [iv.claim_id for iv in intervals],
                "message": (
                    f"Quantity '{intervals[0].quantity}' mixes incompatible dimensions: "
                    + ", ".join(dims)
                ),
            }
        )
        return {"compatible": False, "dimensions": dims, "conflicts": conflicts}

    # Check pairwise interval overlap (equivalent to Helly's theorem on 1D intervals)
    for i in range(len(intervals)):
        for j in range(i + 1, len(intervals)):
            a, b = intervals[i], intervals[j]
            if not intervals_compatible(a, b):
                conflicts.append(
                    {
                        "type": "interval_disjoint",
                        "claim_a": a.claim_id,
                        "claim_b": b.claim_id,
                        "source_a": a.source,
                        "source_b": b.source,
                        "range_a": [a.low, a.high],
                        "range_b": [b.low, b.high],
                        "message": (
                            f"Disjoint intervals for '{a.quantity}': "
                            f"{a.claim_id} ({a.raw_value} ± {a.raw_uncertainty} {a.raw_unit}) vs "
                            f"{b.claim_id} ({b.raw_value} ± {b.raw_uncertainty} {b.raw_unit})."
                        ),
                    }
                )

    return {
        "compatible": len(conflicts) == 0,
        "dimensions": dims,
        "conflicts": conflicts,
    }
