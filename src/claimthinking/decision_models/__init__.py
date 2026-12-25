"""Deterministic rational decision models for Claimthinking.

Pure-function algorithms live alongside plain-text persistence helpers so every
calculation is reproducible, offline, and verifiable without AI. Algorithms ported
from Peacethinking (`peacethinking.ai/app/lib/math/`) are verified against shared
language-neutral JSON fixtures under `tests/fixtures/`.
"""

from .cba import (
    classify_item_evidence,
    compute_cba,
    compute_monte_carlo,
    compute_tornado,
    evaluate_cba_option,
)
from .cba_store import (
    CBAInputError,
    delete_cba_analysis,
    load_cba_analyses,
    save_cba_analysis,
)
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
    "CBAInputError",
    "MCDAInputError",
    "classify_item_evidence",
    "compute_cba",
    "compute_concordance",
    "compute_mcda",
    "compute_monte_carlo",
    "compute_pareto_frontier",
    "compute_sensitivity_analysis",
    "compute_topsis",
    "compute_tornado",
    "compute_weighted_sum",
    "criteria_fingerprint",
    "delete_cba_analysis",
    "delete_mcda_matrix",
    "evaluate_cba_option",
    "explain_pareto",
    "explain_sensitivity",
    "explain_topsis",
    "load_cba_analyses",
    "load_mcda_matrices",
    "lock_mcda_criteria",
    "save_cba_analysis",
    "save_mcda_matrix",
    "simulate_mcda",
]
