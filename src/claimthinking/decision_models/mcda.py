"""Deterministic Multi-Criteria Decision Analysis (MCDA) engine (CT-B104).

Ported from `peacethinking.ai/app/lib/math/mcda.ts` with exact parity verified
by `tests/fixtures/mcda_shared_v1.json`, plus Weighted Sum (`Nutzwertanalyse`)
and binary-search tipping-point metadata.

Algorithms:
- Weighted Sum Model (`Nutzwertanalyse`): min-max normalized 0..100 score
- TOPSIS (Hwang & Yoon, 1981): vector-normalized closeness to ideal solution
- Pareto Frontier (Pareto, 1906): non-dominated options and dominance graph
- Sensitivity Analysis: coarse grid matching `mcda.ts` + refined tipping point
- Concordance / Discordance (simplified ELECTRE I, Roy, 1968)

Pure Python stdlib only. Zero network, zero AI, zero database dependencies.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


def _js_round3(value: float) -> float:
    """Round to 3 decimals matching JavaScript `Math.round(x * 1000) / 1000`."""
    rounded = math.floor(value * 1000.0 + 0.5) / 1000.0
    return 0.0 if rounded == 0.0 else rounded


def _round2(value: float) -> float:
    rounded = math.floor(value * 100.0 + 0.5) / 100.0
    return 0.0 if rounded == 0.0 else rounded


def _normalize_matrix(matrix: Any) -> Tuple[List[str], List[Dict[str, Any]], Dict[Tuple[str, str], float]]:
    """Accept snake_case or camelCase matrix payloads (dicts or dataclasses)."""
    if hasattr(matrix, "__dict__") and not isinstance(matrix, dict):
        matrix = vars(matrix)

    raw_options = matrix.get("option_ids")
    if raw_options is None:
        raw_options = matrix.get("optionIds")
    if raw_options is None and isinstance(matrix.get("options"), list):
        raw_options = [o["id"] for o in matrix["options"]]
    option_ids = [str(o) for o in (raw_options or [])]

    criteria: List[Dict[str, Any]] = []
    for raw_c in matrix.get("criteria") or []:
        c = vars(raw_c) if hasattr(raw_c, "__dict__") and not isinstance(raw_c, dict) else raw_c
        is_benefit_raw = c.get("is_benefit")
        if is_benefit_raw is None:
            is_benefit_raw = c.get("isBenefit")
        is_benefit = True if is_benefit_raw is None else bool(is_benefit_raw)
        criteria.append({
            "id": str(c["id"]),
            "name": str(c.get("name") or c["id"]),
            "weight": float(c.get("weight", 0.0)),
            "is_benefit": is_benefit,
        })

    raw_scores: Dict[Tuple[str, str], float] = {}
    for raw_cell in matrix.get("cells") or []:
        cell = vars(raw_cell) if hasattr(raw_cell, "__dict__") and not isinstance(raw_cell, dict) else raw_cell
        opt_id = str(cell.get("option_id") if cell.get("option_id") is not None else cell.get("optionId"))
        crit_id = str(cell.get("criterion_id") if cell.get("criterion_id") is not None else cell.get("criterionId"))
        score_val = cell.get("score")
        if score_val is None:
            score_val = cell.get("avg_score")
        if score_val is None:
            score_val = cell.get("avgScore", 0.0)
        raw_scores[(opt_id, crit_id)] = float(score_val)

    return option_ids, criteria, raw_scores


def _vector_normalize(
    raw_scores: Dict[Tuple[str, str], float],
    option_ids: List[str],
    criteria: List[Dict[str, Any]],
) -> Dict[Tuple[str, str], float]:
    normalized: Dict[Tuple[str, str], float] = {}
    for crit in criteria:
        cid = crit["id"]
        sum_sq = sum(raw_scores.get((oid, cid), 0.0) ** 2 for oid in option_ids)
        norm = math.sqrt(sum_sq)
        for oid in option_ids:
            val = raw_scores.get((oid, cid), 0.0)
            normalized[(oid, cid)] = val / norm if norm > 0.0 else 0.0
    return normalized


# ---------------------------------------------------------------------------
# TOPSIS (exact parity with peacethinking.ai/app/lib/math/mcda.ts)
# ---------------------------------------------------------------------------

def compute_topsis(matrix: Any) -> Dict[str, Any]:
    """Compute TOPSIS ranking (vector normalization, Euclidean ideal distances)."""
    option_ids, criteria, raw_scores = _normalize_matrix(matrix)
    if not option_ids or not criteria:
        return {"method": "topsis", "ranking": [], "winner": None}

    normalized = _vector_normalize(raw_scores, option_ids, criteria)
    total_weight = sum(c["weight"] for c in criteria)

    weighted: Dict[Tuple[str, str], float] = {}
    for oid in option_ids:
        for crit in criteria:
            cid = crit["id"]
            nw = (crit["weight"] / total_weight) if total_weight > 0.0 else (1.0 / len(criteria))
            weighted[(oid, cid)] = normalized.get((oid, cid), 0.0) * nw

    ideal_best: Dict[str, float] = {}
    ideal_worst: Dict[str, float] = {}
    for crit in criteria:
        cid = crit["id"]
        values = [weighted.get((oid, cid), 0.0) for oid in option_ids]
        if crit["is_benefit"]:
            ideal_best[cid] = max(values)
            ideal_worst[cid] = min(values)
        else:
            ideal_best[cid] = min(values)
            ideal_worst[cid] = max(values)

    ranking: List[Dict[str, Any]] = []
    for oid in option_ids:
        d_best_sq = 0.0
        d_worst_sq = 0.0
        for crit in criteria:
            cid = crit["id"]
            val = weighted.get((oid, cid), 0.0)
            d_best_sq += (val - ideal_best[cid]) ** 2
            d_worst_sq += (val - ideal_worst[cid]) ** 2
        d_best = math.sqrt(d_best_sq)
        d_worst = math.sqrt(d_worst_sq)
        closeness = d_worst / (d_best + d_worst) if (d_best + d_worst) > 0.0 else 0.0
        ranking.append({
            "option_id": oid,
            "closeness_coefficient": _js_round3(closeness),
            "distance_to_best": _js_round3(d_best),
            "distance_to_worst": _js_round3(d_worst),
            "rank": 0,
            "is_winner": False,
        })

    # Python's Timsort is stable, matching JS Array.prototype.sort.
    ranking.sort(key=lambda r: r["closeness_coefficient"], reverse=True)
    current_rank = 1
    for i, item in enumerate(ranking):
        if i > 0 and item["closeness_coefficient"] < ranking[i - 1]["closeness_coefficient"]:
            current_rank = i + 1
        item["rank"] = current_rank
        item["is_winner"] = current_rank == 1

    return {
        "method": "topsis",
        "ranking": ranking,
        "winner": ranking[0]["option_id"] if ranking else None,
    }


# ---------------------------------------------------------------------------
# Weighted Sum Model (Nutzwertanalyse, 0..100 scale)
# ---------------------------------------------------------------------------

def compute_weighted_sum(matrix: Any) -> Dict[str, Any]:
    """Compute min-max normalized Weighted Sum ranking (`Nutzwertanalyse`) on 0..100."""
    option_ids, criteria, raw_scores = _normalize_matrix(matrix)
    if not option_ids or not criteria:
        return {"method": "weighted_sum", "ranking": [], "winner": None}

    total_weight = sum(c["weight"] for c in criteria)
    norm_weights: Dict[str, float] = {
        c["id"]: (c["weight"] / total_weight) if total_weight > 0.0 else (1.0 / len(criteria))
        for c in criteria
    }

    bounds: Dict[str, Tuple[float, float]] = {}
    for crit in criteria:
        cid = crit["id"]
        vals = [raw_scores.get((oid, cid), 0.0) for oid in option_ids]
        bounds[cid] = (min(vals), max(vals))

    ranking: List[Dict[str, Any]] = []
    for oid in option_ids:
        total = 0.0
        contributions: Dict[str, float] = {}
        for crit in criteria:
            cid = crit["id"]
            val = raw_scores.get((oid, cid), 0.0)
            lo, hi = bounds[cid]
            if hi == lo:
                norm_val = 1.0
            elif crit["is_benefit"]:
                norm_val = (val - lo) / (hi - lo)
            else:
                norm_val = (hi - val) / (hi - lo)
            contrib = norm_val * norm_weights[cid] * 100.0
            contributions[cid] = _round2(contrib)
            total += contrib
        ranking.append({
            "option_id": oid,
            "weighted_score": _round2(total),
            "rank": 0,
            "is_winner": False,
            "per_criterion_contributions": contributions,
        })

    ranking.sort(key=lambda r: r["weighted_score"], reverse=True)
    current_rank = 1
    for i, item in enumerate(ranking):
        if i > 0 and item["weighted_score"] < ranking[i - 1]["weighted_score"]:
            current_rank = i + 1
        item["rank"] = current_rank
        item["is_winner"] = current_rank == 1

    return {
        "method": "weighted_sum",
        "ranking": ranking,
        "winner": ranking[0]["option_id"] if ranking else None,
    }


# ---------------------------------------------------------------------------
# Pareto Frontier (exact parity with peacethinking.ai/app/lib/math/mcda.ts)
# ---------------------------------------------------------------------------

def _dominates(
    opt_a: str,
    opt_b: str,
    criteria: List[Dict[str, Any]],
    raw_scores: Dict[Tuple[str, str], float],
) -> bool:
    strictly_better = False
    for crit in criteria:
        cid = crit["id"]
        val_a = raw_scores.get((opt_a, cid), 0.0)
        val_b = raw_scores.get((opt_b, cid), 0.0)
        if crit["is_benefit"]:
            if val_a < val_b:
                return False
            if val_a > val_b:
                strictly_better = True
        else:
            if val_a > val_b:
                return False
            if val_a < val_b:
                strictly_better = True
    return strictly_better


def compute_pareto_frontier(matrix: Any) -> Dict[str, Any]:
    """Compute non-dominated options and pairwise dominance relations."""
    option_ids, criteria, raw_scores = _normalize_matrix(matrix)
    if not option_ids:
        return {
            "method": "pareto",
            "frontier_option_ids": [],
            "dominated_option_ids": [],
            "dominance_relations": [],
        }

    dominance_relations: List[Dict[str, Any]] = []
    dominated_ids: List[str] = []
    dominated_set = set()

    for opt_b in option_ids:
        dominators = [
            opt_a for opt_a in option_ids
            if opt_a != opt_b and _dominates(opt_a, opt_b, criteria, raw_scores)
        ]
        if dominators:
            dominated_set.add(opt_b)
            dominated_ids.append(opt_b)
            dominance_relations.append({"dominated_id": opt_b, "dominated_by": dominators})

    frontier_option_ids = [oid for oid in option_ids if oid not in dominated_set]
    return {
        "method": "pareto",
        "frontier_option_ids": frontier_option_ids,
        "dominated_option_ids": dominated_ids,
        "dominance_relations": dominance_relations,
    }


# ---------------------------------------------------------------------------
# Sensitivity Analysis & Tipping Points
# ---------------------------------------------------------------------------

def _perturb_matrix(
    option_ids: List[str],
    criteria: List[Dict[str, Any]],
    raw_scores: Dict[Tuple[str, str], float],
    criterion_id: str,
    new_weight: float,
) -> Dict[str, Any]:
    return {
        "option_ids": option_ids,
        "criteria": [
            {**c, "weight": max(0.0, new_weight) if c["id"] == criterion_id else c["weight"]}
            for c in criteria
        ],
        "cells": [
            {"option_id": oid, "criterion_id": cid, "score": score}
            for (oid, cid), score in raw_scores.items()
        ],
    }


def _find_critical_weight_delta(
    option_ids: List[str],
    criteria: List[Dict[str, Any]],
    raw_scores: Dict[Tuple[str, str], float],
    crit: Dict[str, Any],
    current_winner_id: str,
) -> Optional[float]:
    """Grid search matching `peacethinking.ai/app/lib/math/mcda.ts` exactly."""
    steps = 20
    weight = crit["weight"]
    max_delta = weight * 2.0
    min_delta: Optional[float] = None
    cid = crit["id"]

    for step in range(1, steps + 1):
        delta = (max_delta * step) / steps

        inc_res = compute_topsis(_perturb_matrix(option_ids, criteria, raw_scores, cid, weight + delta))
        if inc_res["winner"] != current_winner_id and (min_delta is None or delta < abs(min_delta)):
            min_delta = delta

        if weight - delta >= 0.0:
            dec_res = compute_topsis(_perturb_matrix(option_ids, criteria, raw_scores, cid, weight - delta))
            if dec_res["winner"] != current_winner_id and (min_delta is None or delta < abs(min_delta)):
                min_delta = -delta

    return min_delta


def _find_tipping_point(
    option_ids: List[str],
    criteria: List[Dict[str, Any]],
    raw_scores: Dict[Tuple[str, str], float],
    crit: Dict[str, Any],
    current_winner_id: str,
) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """Binary search (24 iterations) for the smallest signed flip within [0, 4*weight]."""
    weight = crit["weight"]
    cid = crit["id"]
    if weight <= 0.0 or len(option_ids) < 2:
        return None, None, None

    candidates: List[Tuple[float, str]] = []

    def _search_direction(direction: float, max_step: float) -> None:
        # Bracket first using 32 steps so non-monotonic gaps aren't missed.
        steps = 32
        hi_d: Optional[float] = None
        lo_d = 0.0
        for i in range(1, steps + 1):
            d = (max_step * i) / steps
            w = weight + direction * d
            if w < 0.0:
                continue
            res = compute_topsis(_perturb_matrix(option_ids, criteria, raw_scores, cid, w))
            if res["winner"] != current_winner_id:
                hi_d = d
                break
            lo_d = d
        if hi_d is None:
            return
        for _ in range(24):
            mid = 0.5 * (lo_d + hi_d)
            res = compute_topsis(_perturb_matrix(option_ids, criteria, raw_scores, cid, weight + direction * mid))
            if res["winner"] != current_winner_id:
                hi_d = mid
            else:
                lo_d = mid
        flip_res = compute_topsis(_perturb_matrix(option_ids, criteria, raw_scores, cid, weight + direction * hi_d))
        if flip_res["winner"] and flip_res["winner"] != current_winner_id:
            candidates.append((direction * hi_d, flip_res["winner"]))

    _search_direction(1.0, weight * 3.0)
    _search_direction(-1.0, weight)

    if not candidates:
        return None, None, None
    best_delta, new_winner = min(candidates, key=lambda pair: abs(pair[0]))
    tipping_pct = _round2((best_delta / weight) * 100.0)
    return _js_round3(best_delta), tipping_pct, new_winner


def compute_sensitivity_analysis(matrix: Any) -> Dict[str, Any]:
    """Analyze how stable the current TOPSIS winner is to single-criterion weight changes."""
    option_ids, criteria, raw_scores = _normalize_matrix(matrix)
    base_result = compute_topsis({"option_ids": option_ids, "criteria": criteria, "cells": [
        {"option_id": oid, "criterion_id": cid, "score": s} for (oid, cid), s in raw_scores.items()
    ]})
    current_winner_id = base_result["winner"]
    if not current_winner_id or not criteria:
        return {
            "method": "sensitivity",
            "current_winner_id": None,
            "criterion_sensitivities": [],
            "overall_stability": "robust",
        }

    sensitivities: List[Dict[str, Any]] = []
    for crit in criteria:
        delta = _find_critical_weight_delta(option_ids, criteria, raw_scores, crit, current_winner_id)
        weight = crit["weight"]
        if delta is None:
            stability = "stable"
        elif abs(delta) < weight * 0.2:
            stability = "critical"
        elif abs(delta) < weight * 0.5:
            stability = "sensitive"
        else:
            stability = "stable"

        tip_delta, tip_pct, new_winner = _find_tipping_point(option_ids, criteria, raw_scores, crit, current_winner_id)
        sensitivities.append({
            "criterion_id": crit["id"],
            "criterion_name": crit["name"],
            "current_weight": weight,
            "critical_weight_delta": _js_round3(delta) if delta is not None else None,
            "stability": stability,
            "tipping_delta": tip_delta,
            "tipping_pct": tip_pct,
            "new_winner_id": new_winner,
        })

    critical_count = sum(1 for s in sensitivities if s["stability"] == "critical")
    sensitive_count = sum(1 for s in sensitivities if s["stability"] == "sensitive")
    if critical_count > 0:
        overall = "fragile"
    elif sensitive_count > len(criteria) / 2.0:
        overall = "moderate"
    else:
        overall = "robust"

    return {
        "method": "sensitivity",
        "current_winner_id": current_winner_id,
        "criterion_sensitivities": sensitivities,
        "overall_stability": overall,
    }


# ---------------------------------------------------------------------------
# Concordance / Discordance (simplified ELECTRE I, exact parity with mcda.ts)
# ---------------------------------------------------------------------------

def compute_concordance(
    matrix: Any,
    concordance_threshold: float = 0.65,
    discordance_threshold: float = 0.35,
) -> Dict[str, Any]:
    """Compute pairwise concordance/discordance outranking and non-outranked kernel."""
    option_ids, criteria, raw_scores = _normalize_matrix(matrix)
    if len(option_ids) < 2 or not criteria:
        return {
            "method": "concordance",
            "pairs": [],
            "kernel": list(option_ids),
            "concordance_threshold": concordance_threshold,
            "discordance_threshold": discordance_threshold,
        }

    total_weight = sum(c["weight"] for c in criteria)
    scale_ranges: Dict[str, float] = {}
    for crit in criteria:
        cid = crit["id"]
        values = [raw_scores.get((oid, cid), 0.0) for oid in option_ids]
        span = max(values) - min(values)
        scale_ranges[cid] = span if span != 0.0 else 1.0

    pairs: List[Dict[str, Any]] = []
    outranked_set = set()
    for opt1 in option_ids:
        for opt2 in option_ids:
            if opt1 == opt2:
                continue
            concordance_weight = 0.0
            max_discordance = 0.0
            for crit in criteria:
                cid = crit["id"]
                val1 = raw_scores.get((opt1, cid), 0.0)
                val2 = raw_scores.get((opt2, cid), 0.0)
                diff = (val1 - val2) if crit["is_benefit"] else (val2 - val1)
                if diff >= 0.0:
                    concordance_weight += crit["weight"]
                else:
                    norm_diff = abs(diff) / scale_ranges[cid]
                    if norm_diff > max_discordance:
                        max_discordance = norm_diff
            c_idx = (concordance_weight / total_weight) if total_weight > 0.0 else 0.0
            outranks = (c_idx >= concordance_threshold) and (max_discordance <= discordance_threshold)
            if outranks:
                outranked_set.add(opt2)
            pairs.append({
                "option1_id": opt1,
                "option2_id": opt2,
                "concordance_index": _js_round3(c_idx),
                "discordance_index": _js_round3(max_discordance),
                "outranks": outranks,
            })

    kernel = [oid for oid in option_ids if oid not in outranked_set]
    return {
        "method": "concordance",
        "pairs": pairs,
        "kernel": kernel,
        "concordance_threshold": concordance_threshold,
        "discordance_threshold": discordance_threshold,
    }


# ---------------------------------------------------------------------------
# Explanations & Combined Runner
# ---------------------------------------------------------------------------

def explain_topsis(result: Dict[str, Any]) -> str:
    if not result.get("winner"):
        return "No options to analyze."
    top = result["ranking"][0]
    lines = [
        f'TOPSIS winner: "{top["option_id"]}" with closeness coefficient {top["closeness_coefficient"]} (1.0 = ideal solution).'
    ]
    if len(result["ranking"]) > 1:
        second = result["ranking"][1]
        gap = top["closeness_coefficient"] - second["closeness_coefficient"]
        if gap < 0.05:
            lines.append(f'Very close to runner-up "{second["option_id"]}" (gap: {gap:.3f}) — the decision is tight.')
    return "\n".join(lines)


def explain_pareto(result: Dict[str, Any]) -> str:
    frontier = result.get("frontier_option_ids") or []
    dominated = result.get("dominated_option_ids") or []
    if not frontier:
        return "No options to analyze."
    if not dominated:
        return (
            f"All {len(frontier)} options are Pareto-optimal — none is strictly better than another on all criteria. "
            "The decision requires an explicit value trade-off."
        )
    return "\n".join([
        f"Pareto-optimal options: {', '.join(frontier)}.",
        f"Dominated options: {', '.join(dominated)} — at least one other option is better on all criteria.",
    ])


def explain_sensitivity(result: Dict[str, Any]) -> str:
    if not result.get("current_winner_id"):
        return "No winner to analyze."
    lines = [f'Decision stability: {result["overall_stability"]}.']
    critical = [s for s in result.get("criterion_sensitivities") or [] if s["stability"] == "critical"]
    if critical:
        names = ", ".join(f'"{c["criterion_name"]}"' for c in critical)
        lines.append(f"Warning: The winner is very sensitive to {names}. Small weight changes could flip the result.")
    return "\n".join(lines)


def compute_mcda(matrix: Any) -> Dict[str, Any]:
    """Run Weighted Sum, TOPSIS, Pareto, Sensitivity, and Concordance together."""
    topsis = compute_topsis(matrix)
    pareto = compute_pareto_frontier(matrix)
    sensitivity = compute_sensitivity_analysis(matrix)
    return {
        "weighted_sum": compute_weighted_sum(matrix),
        "topsis": topsis,
        "pareto": pareto,
        "sensitivity": sensitivity,
        "concordance": compute_concordance(matrix),
        "explanations": {
            "topsis": explain_topsis(topsis),
            "pareto": explain_pareto(pareto),
            "sensitivity": explain_sensitivity(sensitivity),
        },
    }
