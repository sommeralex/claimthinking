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
from .governance import (
    BJR_DISCLAIMER,
    GovernanceInputError,
    build_ai_provenance_block,
    defer_decision_debt,
    delete_decision_debt,
    evaluate_bjr_readiness,
    load_governance_payload,
    record_dissent,
    render_board_dossier_html,
    resolve_dissent,
    save_decision_debt,
    verify_dissent_integrity,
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
    "BJR_DISCLAIMER",
    "CBAInputError",
    "GovernanceInputError",
    "MCDAInputError",
    "build_ai_provenance_block",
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
    "defer_decision_debt",
    "delete_cba_analysis",
    "delete_decision_debt",
    "delete_mcda_matrix",
    "evaluate_bjr_readiness",
    "evaluate_cba_option",
    "explain_pareto",
    "explain_sensitivity",
    "explain_topsis",
    "load_cba_analyses",
    "load_governance_payload",
    "load_mcda_matrices",
    "lock_mcda_criteria",
    "record_dissent",
    "render_board_dossier_html",
    "resolve_dissent",
    "save_cba_analysis",
    "save_decision_debt",
    "save_mcda_matrix",
    "simulate_mcda",
    "verify_dissent_integrity",
]
