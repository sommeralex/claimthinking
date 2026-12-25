"""Deterministic rational decision models for Claimthinking.

Pure-function algorithms live alongside plain-text persistence helpers so every
calculation is reproducible, offline, and verifiable without AI. Algorithms ported
from Peacethinking (`peacethinking.ai/app/lib/math/`) are verified against shared
language-neutral JSON fixtures under `tests/fixtures/`.
"""

from .mcda import (
    compute_concordance,
    compute_mcda,
    compute_pareto_frontier,
    compute_sensitivity_analysis,
    compute_topsis,
    compute_weighted_sum,
    explain_pareto,
    explain_sensitivity,
    explain_topsis,
)
from .mcda_store import (
    MCDAInputError,
    criteria_fingerprint,
    delete_mcda_matrix,
    load_mcda_matrices,
    lock_mcda_criteria,
    save_mcda_matrix,
    simulate_mcda,
)

__all__ = [
    "MCDAInputError",
    "compute_concordance",
    "compute_mcda",
    "compute_pareto_frontier",
    "compute_sensitivity_analysis",
    "compute_topsis",
    "compute_weighted_sum",
    "criteria_fingerprint",
    "delete_mcda_matrix",
    "explain_pareto",
    "explain_sensitivity",
    "explain_topsis",
    "load_mcda_matrices",
    "lock_mcda_criteria",
    "save_mcda_matrix",
    "simulate_mcda",
]
