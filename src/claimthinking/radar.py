"""Potential Radar: match open scientific problems against the researcher's vault.

Evaluates open problems across the five mandatory criteria defined in the research guide:
1. Fit with existing personal knowledge (vault coverage)
2. Availability of a deterministic machine verifier (public data, simulation, Lean)
3. Novelty indicator (with explicit caveat that absence of hits != proof of novelty)
4. Effort in weeks ("smallest verifiable contribution")
5. Domain experts active in the topic
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .graph import ResearchVault


DEFAULT_RADAR_PROBLEMS: List[Dict[str, Any]] = [
    {
        "id": "PR-01",
        "problem": "Centroid-shift vetting of contested TESS exoplanet candidates via Gaia astrometry & speckle follow-up",
        "source": "ExoFOP / Research Notes of the AAS",
        "keywords": ["photocenter", "centroid", "exoplanet", "background", "binary", "achromatic"],
        "machine_verifier": "Public TESS lightcurves + deterministic centroid offset thresholds + Gaia DR3 RUWE",
        "verifier_score": 0.95,
        "novelty_status": "Targeted follow-up (no automated joint centroid-ACH registry found in vault)",
        "novelty_score": 0.78,
        "effort_weeks": 2,
        "experts": ["Vega et al.", "Kim et al.", "Planet Hunters TESS Working Group"],
        "smallest_verifiable_contribution": (
            "Publish a reproducible Python notebook + Zenodo DOI ruling out background binary blends "
            "for 5 contested TESS threshold-crossing events using astrometric centroid vectors."
        ),
    },
    {
        "id": "PR-02",
        "problem": "Formalizing photometric transit dilution bounds in Lean 4 / Physlib",
        "source": "Physlib Community Backlog / arXiv Astro-PH",
        "keywords": ["transit", "dilution", "flux", "depth", "binary"],
        "machine_verifier": "Lean 4 kernel + Mathlib/Physlib typechecker",
        "verifier_score": 1.0,
        "novelty_status": "Novel formalization gap (0 matching Lean theorems in Physlib search)",
        "novelty_score": 0.88,
        "effort_weeks": 3,
        "experts": ["Leanprover Physlib Maintainers"],
        "smallest_verifiable_contribution": (
            "Submit one verified Lean 4 theorem proving upper bounds on true planet radius given "
            "unresolved companion flux ratio."
        ),
    },
    {
        "id": "PR-03",
        "problem": "Chromatic dependence of stellar spot contamination in multi-band JWST transit spectra",
        "source": "arXiv / Astro2020 Decadal Survey Priority",
        "keywords": ["starspot", "chromatic", "spectrum", "filter", "jwst"],
        "machine_verifier": "Public JWST calibration spectra + PyMC Bayesian comparison",
        "verifier_score": 0.82,
        "novelty_status": "Active crowded frontier (multiple recent 2025-2026 preprints)",
        "novelty_score": 0.45,
        "effort_weeks": 5,
        "experts": ["Park et al.", "JWST Transiting Exoplanet Community"],
        "smallest_verifiable_contribution": (
            "Reproduce starspot contamination priors on one public target and submit a 1,000-word "
            "Research Note of the AAS comparing Bayes factors."
        ),
    },
]


def evaluate_potential_radar(
    vault: ResearchVault,
    problems_override: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Score and rank candidate research problems against the user's loaded vault."""
    radar_file = vault.root / "radar" / "potential_radar.json"
    if problems_override is not None:
        problems = problems_override
    elif radar_file.exists():
        problems = json.loads(radar_file.read_text(encoding="utf-8"))
    else:
        problems = DEFAULT_RADAR_PROBLEMS

    corpus_tokens = set()
    for p in vault.papers.values():
        corpus_tokens.update(w.lower() for w in (p.title + " " + p.abstract).split())
    for c in vault.claims.values():
        corpus_tokens.update(w.lower() for w in (c.title + " " + c.statement).split())

    ranked: List[Dict[str, Any]] = []
    for item in problems:
        kws = [k.lower() for k in item.get("keywords", [])]
        matched_kws = [k for k in kws if any(k in tok for tok in corpus_tokens)]
        knowledge_fit = round(len(matched_kws) / max(1, len(kws)), 2)

        verifier_score = float(item.get("verifier_score", 0.5))
        novelty_score = float(item.get("novelty_score", 0.5))
        effort_weeks = int(item.get("effort_weeks", 4))
        effort_score = round(max(0.1, 1.0 - (effort_weeks - 1) * 0.12), 2)

        composite = round(
            0.30 * knowledge_fit
            + 0.30 * verifier_score
            + 0.20 * novelty_score
            + 0.20 * effort_score,
            3,
        )

        ranked.append(
            {
                "id": item["id"],
                "problem": item["problem"],
                "source": item.get("source", ""),
                "composite_score": composite,
                "criteria": {
                    "knowledge_fit": knowledge_fit,
                    "matched_keywords": matched_kws,
                    "machine_verifier": item.get("machine_verifier", ""),
                    "verifier_score": verifier_score,
                    "novelty": item.get("novelty_status", ""),
                    "novelty_caveat": "Novelty reflects only absence of hits in checked sources, not proof.",
                    "effort_weeks": effort_weeks,
                    "experts": item.get("experts", []),
                },
                "smallest_verifiable_contribution": item.get("smallest_verifiable_contribution", ""),
            }
        )

    ranked.sort(key=lambda r: r["composite_score"], reverse=True)
    return {
        "count": len(ranked),
        "disclaimer": (
            "'Novel' indicates only that searched literature returned no exact match; "
            "it is never a formal proof of novelty."
        ),
        "opportunities": ranked,
    }
