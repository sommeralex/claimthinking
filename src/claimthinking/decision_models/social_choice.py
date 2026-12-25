"""Deterministic Committee Voting (Social Choice) & Forecast Calibration (CT-B109).

Pure-stdlib Python algorithms with zero external dependencies and no AI calls.
All core voting and calibration functions maintain bit-exact parity with
Peacethinking (`peacethinking.ai/app/lib/math/{socialChoice,calibration}.ts`)
and are verified against `tests/fixtures/social_choice_calibration_shared_v1.json`.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence


def _js_round(value: float, digits: int) -> float:
    """Match JavaScript `Math.round(x * 10**digits) / 10**digits` (half toward +inf)."""
    factor = 10.0 ** digits
    return math.floor(value * factor + 0.5) / factor


def _round4(value: float) -> float:
    return _js_round(value, 4)


def _round1(value: float) -> float:
    return _js_round(value, 1)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


# ============================================================================
# Social Choice Voting Algorithms (parity with socialChoice.ts)
# ============================================================================


def _break_tie_by_total_mentions(
    tied_option_ids: Sequence[str],
    ballots: Sequence[Mapping[str, Any]],
) -> str:
    min_mentions = math.inf
    result = tied_option_ids[0]
    for opt_id in tied_option_ids:
        count = sum(1 for b in ballots if any(r["optionId"] == opt_id for r in b["rankings"]))
        if count < min_mentions:
            min_mentions = count
            result = opt_id
    return result


def _build_final_ranking(
    survivors: Sequence[str],
    eliminated_order: Sequence[str],
    all_option_ids: Sequence[str],
) -> List[Dict[str, Any]]:
    ranked: List[Dict[str, Any]] = []
    rank = 1
    total = len(all_option_ids)
    for opt_id in survivors:
        ranked.append({"optionId": opt_id, "score": total - rank + 1, "rank": rank, "isWinner": rank == 1})
        rank += 1
    for opt_id in reversed(eliminated_order):
        ranked.append({"optionId": opt_id, "score": total - rank + 1, "rank": rank, "isWinner": False})
        rank += 1
    return ranked


def tally_condorcet(ballots: Sequence[Mapping[str, Any]], option_ids: Sequence[str]) -> Dict[str, Any]:
    """Detect the Condorcet winner using pairwise majority comparisons + Copeland ranking."""
    if not ballots or not option_ids:
        return {"method": "condorcet", "winner": None, "pairwiseMatrix": [], "copelandRanking": [], "totalBallots": 0}

    opts = list(option_ids)
    pairwise_matrix: List[Dict[str, Any]] = []
    for i in range(len(opts)):
        for j in range(i + 1, len(opts)):
            opt1, opt2 = opts[i], opts[j]
            w1 = w2 = ties = 0
            for ballot in ballots:
                rank_map = {r["optionId"]: r["rank"] for r in ballot.get("rankings", [])}
                r1 = rank_map.get(opt1)
                r2 = rank_map.get(opt2)
                if r1 is not None and r2 is not None:
                    if r1 < r2:
                        w1 += 1
                    elif r2 < r1:
                        w2 += 1
                    else:
                        ties += 1
                elif r1 is not None:
                    w1 += 1
                elif r2 is not None:
                    w2 += 1
                else:
                    ties += 1
            pairwise_matrix.append(
                {"option1Id": opt1, "option2Id": opt2, "option1Wins": w1, "option2Wins": w2, "ties": ties}
            )

    copeland_scores: Dict[str, float] = {opt_id: 0.0 for opt_id in opts}
    for pair in pairwise_matrix:
        if pair["option1Wins"] > pair["option2Wins"]:
            copeland_scores[pair["option1Id"]] += 1.0
        elif pair["option2Wins"] > pair["option1Wins"]:
            copeland_scores[pair["option2Id"]] += 1.0
        else:
            copeland_scores[pair["option1Id"]] += 0.5
            copeland_scores[pair["option2Id"]] += 0.5

    copeland_ranking = [
        {
            "optionId": opt_id,
            "score": int(copeland_scores[opt_id]) if copeland_scores[opt_id].is_integer() else copeland_scores[opt_id],
            "rank": 0,
            "isWinner": False,
        }
        for opt_id in opts
    ]
    copeland_ranking.sort(key=lambda item: item["score"], reverse=True)

    current_rank = 1
    for i, item in enumerate(copeland_ranking):
        if i > 0 and item["score"] < copeland_ranking[i - 1]["score"]:
            current_rank = i + 1
        item["rank"] = current_rank
        item["isWinner"] = current_rank == 1

    target = float(len(opts) - 1)
    condorcet_winner: Optional[str] = None
    for opt_id in opts:
        if copeland_scores[opt_id] == target:
            condorcet_winner = opt_id
            break

    return {
        "method": "condorcet",
        "winner": condorcet_winner,
        "pairwiseMatrix": pairwise_matrix,
        "copelandRanking": copeland_ranking,
        "totalBallots": len(ballots),
    }


def tally_instant_runoff(ballots: Sequence[Mapping[str, Any]], option_ids: Sequence[str]) -> Dict[str, Any]:
    """Tally ranked ballots using Instant Runoff Voting (IRV / ranked choice)."""
    if not ballots or not option_ids:
        return {
            "method": "instant_runoff",
            "winner": None,
            "rounds": [],
            "finalRanking": [],
            "condorcetWinner": None,
            "totalBallots": 0,
        }

    opts = list(option_ids)
    opt_set = set(opts)
    remaining = list(opts)
    eliminated_order: List[str] = []
    rounds: List[Dict[str, Any]] = []

    active_ballots = [
        {
            "participantId": b.get("participantId", ""),
            "rankings": sorted(
                [r for r in b.get("rankings", []) if r["optionId"] in opt_set],
                key=lambda r: r["rank"],
            ),
        }
        for b in ballots
    ]

    while len(remaining) > 1:
        round_num = len(rounds) + 1
        rem_set = set(remaining)
        counts = {opt_id: 0 for opt_id in remaining}
        for ballot in active_ballots:
            top = next((r for r in ballot["rankings"] if r["optionId"] in rem_set), None)
            if top is not None:
                counts[top["optionId"]] += 1

        vote_counts = [{"optionId": opt_id, "votes": counts[opt_id]} for opt_id in remaining]
        total_active = sum(vc["votes"] for vc in vote_counts)
        majority = total_active / 2.0
        leader = vote_counts[0]
        for vc in vote_counts[1:]:
            if vc["votes"] > leader["votes"]:
                leader = vc

        if leader["votes"] > majority:
            remaining = [leader["optionId"]]
            for vc in vote_counts:
                if vc["optionId"] != leader["optionId"]:
                    eliminated_order.append(vc["optionId"])
            rounds.append(
                {
                    "roundNumber": round_num,
                    "voteCounts": vote_counts,
                    "eliminated": None,
                    "majorityReached": True,
                }
            )
            break

        min_votes = min(vc["votes"] for vc in vote_counts)
        tied = [vc["optionId"] for vc in vote_counts if vc["votes"] == min_votes]
        to_eliminate = tied[0] if len(tied) == 1 else _break_tie_by_total_mentions(tied, active_ballots)
        rounds.append(
            {
                "roundNumber": round_num,
                "voteCounts": vote_counts,
                "eliminated": to_eliminate,
                "majorityReached": False,
            }
        )
        remaining = [opt_id for opt_id in remaining if opt_id != to_eliminate]
        eliminated_order.append(to_eliminate)

    final_ranking = _build_final_ranking(remaining, eliminated_order, opts)
    condorcet = tally_condorcet(ballots, opts)
    return {
        "method": "instant_runoff",
        "winner": final_ranking[0]["optionId"] if final_ranking else None,
        "rounds": rounds,
        "finalRanking": final_ranking,
        "condorcetWinner": condorcet["winner"],
        "totalBallots": len(ballots),
    }


def tally_approval(ballots: Sequence[Mapping[str, Any]], option_ids: Sequence[str]) -> Dict[str, Any]:
    """Tally approval votes with alphabetical tie-breaking."""
    if not ballots or not option_ids:
        return {"method": "approval", "winner": None, "ranking": [], "approvalRates": [], "totalBallots": 0}

    opts = list(option_ids)
    counts = {opt_id: 0 for opt_id in opts}
    for ballot in ballots:
        for opt_id in ballot.get("approvedOptionIds", []):
            if opt_id in counts:
                counts[opt_id] += 1

    ranking = [{"optionId": opt_id, "score": counts[opt_id], "rank": 0, "isWinner": False} for opt_id in opts]
    ranking.sort(key=lambda item: (-item["score"], item["optionId"]))

    current_rank = 1
    for i, item in enumerate(ranking):
        if i > 0 and item["score"] < ranking[i - 1]["score"]:
            current_rank = i + 1
        item["rank"] = current_rank
        item["isWinner"] = current_rank == 1

    total = len(ballots)
    rates = [{"optionId": opt_id, "rate": counts[opt_id] / float(total) if total > 0 else 0} for opt_id in opts]
    return {
        "method": "approval",
        "winner": ranking[0]["optionId"] if ranking else None,
        "ranking": ranking,
        "approvalRates": rates,
        "totalBallots": total,
    }


def tally_weighted(
    ballots: Sequence[Mapping[str, Any]],
    option_ids: Sequence[str],
    point_budget: float,
) -> Dict[str, Any]:
    """Tally weighted / point-allocation ballots."""
    if not ballots or not option_ids:
        return {
            "method": "weighted",
            "winner": None,
            "ranking": [],
            "averagePoints": [],
            "totalBallots": 0,
            "totalPointsBudget": point_budget,
        }

    opts = list(option_ids)
    totals: Dict[str, float] = {opt_id: 0.0 for opt_id in opts}
    for ballot in ballots:
        for alloc in ballot.get("allocations", []):
            opt_id = alloc["optionId"]
            if opt_id in totals:
                totals[opt_id] += alloc["points"]

    ranking = [
        {
            "optionId": opt_id,
            "score": int(totals[opt_id]) if isinstance(totals[opt_id], float) and totals[opt_id].is_integer() else totals[opt_id],
            "rank": 0,
            "isWinner": False,
        }
        for opt_id in opts
    ]
    ranking.sort(key=lambda item: item["score"], reverse=True)

    current_rank = 1
    for i, item in enumerate(ranking):
        if i > 0 and item["score"] < ranking[i - 1]["score"]:
            current_rank = i + 1
        item["rank"] = current_rank
        item["isWinner"] = current_rank == 1

    total_ballots = len(ballots)
    avg_points = [
        {"optionId": opt_id, "avgPoints": _round1(totals[opt_id] / float(total_ballots)) if total_ballots > 0 else 0}
        for opt_id in opts
    ]
    return {
        "method": "weighted",
        "winner": ranking[0]["optionId"] if ranking else None,
        "ranking": ranking,
        "averagePoints": avg_points,
        "totalBallots": total_ballots,
        "totalPointsBudget": point_budget,
    }


def validate_ranked_ballot(ballot: Mapping[str, Any], option_ids: Sequence[str]) -> Dict[str, Any]:
    """Validate a ranked ballot: known options, positive integer ranks, no duplicates."""
    opt_set = set(option_ids)
    errors: List[str] = []
    rankings = ballot.get("rankings", [])
    for ranking in rankings:
        opt_id = ranking["optionId"]
        rank = ranking["rank"]
        if opt_id not in opt_set:
            errors.append(f"Unknown option: {opt_id}")
        if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
            errors.append(f"Invalid rank {rank} for option {opt_id} — must be a positive integer")
    ranks = [r["rank"] for r in rankings]
    if len(set(ranks)) != len(ranks):
        errors.append("Duplicate ranks detected — each option must have a unique rank")
    opts = [r["optionId"] for r in rankings]
    if len(set(opts)) != len(opts):
        errors.append("Duplicate option rankings detected")
    return {"valid": len(errors) == 0, "errors": errors}


def validate_weighted_ballot(
    ballot: Mapping[str, Any],
    option_ids: Sequence[str],
    point_budget: float,
) -> Dict[str, Any]:
    """Validate a weighted ballot: known options, non-negative points, sums to budget."""
    opt_set = set(option_ids)
    errors: List[str] = []
    allocs = ballot.get("allocations", [])
    for alloc in allocs:
        opt_id = alloc["optionId"]
        pts = alloc["points"]
        if opt_id not in opt_set:
            errors.append(f"Unknown option: {opt_id}")
        if pts < 0:
            errors.append(f"Negative points ({pts}) for option {opt_id}")
    total_allocated = sum(a["points"] for a in allocs)
    if abs(total_allocated - point_budget) > 0.01:
        errors.append(f"Total points ({total_allocated}) does not equal budget ({point_budget})")
    return {"valid": len(errors) == 0, "errors": errors}


def evaluate_committee_vote(
    method: str,
    ballots: Sequence[Mapping[str, Any]],
    option_ids: Sequence[str],
    point_budget: float = 100,
) -> Dict[str, Any]:
    """Evaluate a committee vote and emit governance diagnostics for cycles/divergence."""
    findings: List[Dict[str, str]] = []
    if method == "ranked":
        irv = tally_instant_runoff(ballots, option_ids)
        condorcet = tally_condorcet(ballots, option_ids)
        if condorcet["winner"] is None and ballots and len(option_ids) >= 3:
            findings.append(
                {
                    "code": "VOTE-CONDORCET-CYCLE",
                    "severity": "warn",
                    "message": "No Condorcet winner exists (cyclical majority preferences). Check Copeland ranking and consider approval or weighted voting.",
                }
            )
        if condorcet["winner"] is not None and irv["winner"] != condorcet["winner"]:
            findings.append(
                {
                    "code": "VOTE-METHOD-DIVERGENCE",
                    "severity": "warn",
                    "message": (
                        f"Voting method divergence: IRV picks '{irv['winner']}', while Condorcet pairwise "
                        f"majority picks '{condorcet['winner']}'."
                    ),
                }
            )
        return {
            "method": "ranked",
            "winner": irv["winner"],
            "condorcet_winner": condorcet["winner"],
            "irv": irv,
            "condorcet": condorcet,
            "findings": findings,
        }
    if method == "approval":
        res = tally_approval(ballots, option_ids)
        return {"method": "approval", "winner": res["winner"], "approval": res, "findings": findings}
    if method == "weighted":
        res = tally_weighted(ballots, option_ids, point_budget)
        return {"method": "weighted", "winner": res["winner"], "weighted": res, "findings": findings}
    raise ValueError(f"Unsupported voting method '{method}'.")


# ============================================================================
# Forecast Calibration (parity with calibration.ts)
# ============================================================================


def compute_ece(predictions: Sequence[Mapping[str, Any]], num_bins: int = 10) -> Dict[str, Any]:
    """Compute Expected Calibration Error (ECE) and reliability-diagram bins."""
    n = len(predictions)
    if n == 0:
        return {
            "ece": 0,
            "mce": 0,
            "bins": [],
            "accuracy": 0,
            "avgConfidence": 0,
            "n": 0,
            "interpretation": "well_calibrated",
        }

    bin_width = 1.0 / float(num_bins)
    bins: List[Dict[str, Any]] = []
    for i in range(num_bins):
        lo = i * bin_width
        hi = (i + 1) * bin_width
        bin_preds = [
            p
            for p in predictions
            if p["confidence"] >= lo and (p["confidence"] <= hi if i == num_bins - 1 else p["confidence"] < hi)
        ]
        if not bin_preds:
            bins.append({"binLower": _round4(lo), "binUpper": _round4(hi), "avgConfidence": 0, "avgOutcome": 0, "count": 0, "gap": 0})
            continue
        cnt = len(bin_preds)
        avg_conf = sum(p["confidence"] for p in bin_preds) / float(cnt)
        avg_out = sum(1 for p in bin_preds if p["actualOutcome"]) / float(cnt)
        gap = abs(avg_conf - avg_out)
        bins.append(
            {
                "binLower": _round4(lo),
                "binUpper": _round4(hi),
                "avgConfidence": _round4(avg_conf),
                "avgOutcome": _round4(avg_out),
                "count": cnt,
                "gap": _round4(gap),
            }
        )

    ece = 0.0
    mce = 0.0
    for b in bins:
        if b["count"] > 0:
            ece += (b["count"] / float(n)) * b["gap"]
            mce = max(mce, b["gap"])

    accuracy = sum(
        1
        for p in predictions
        if (p["confidence"] >= 0.5 and p["actualOutcome"]) or (p["confidence"] < 0.5 and not p["actualOutcome"])
    ) / float(n)
    avg_confidence = sum(p["confidence"] for p in predictions) / float(n)

    if ece < 0.05:
        interp = "well_calibrated"
    elif ece < 0.15:
        interp = "slightly_miscalibrated"
    else:
        interp = "poorly_calibrated"

    return {
        "ece": _round4(ece),
        "mce": _round4(mce),
        "bins": bins,
        "accuracy": _round4(accuracy),
        "avgConfidence": _round4(avg_confidence),
        "n": n,
        "interpretation": interp,
    }


def fit_platt_scaling(
    predictions: Sequence[Mapping[str, Any]],
    learning_rate: float = 0.01,
    max_iterations: int = 500,
) -> Dict[str, Any]:
    """Fit logistic Platt scaling parameters via gradient descent on log-loss."""
    if len(predictions) < 5:
        return {"parameters": {"a": -1, "b": 0}, "eceBefore": 0, "eceAfter": 0, "improved": False}

    ece_before = compute_ece(predictions)["ece"]
    a = -1.0
    b = 0.0
    n = float(len(predictions))

    for _ in range(max_iterations):
        grad_a = 0.0
        grad_b = 0.0
        for pred in predictions:
            conf = float(pred["confidence"])
            calibrated = _sigmoid(a * conf + b)
            y = 1.0 if pred["actualOutcome"] else 0.0
            err = calibrated - y
            grad_a += err * conf
            grad_b += err
        a -= learning_rate * (grad_a / n)
        b -= learning_rate * (grad_b / n)

    recalibrated = [
        {"confidence": _clamp01(_sigmoid(a * float(p["confidence"]) + b)), "actualOutcome": bool(p["actualOutcome"])}
        for p in predictions
    ]
    ece_after = compute_ece(recalibrated)["ece"]
    return {
        "parameters": {"a": _round4(a), "b": _round4(b)},
        "eceBefore": _round4(ece_before),
        "eceAfter": _round4(ece_after),
        "improved": ece_after < ece_before,
    }


def apply_platt_scaling(raw_confidence: float, params: Mapping[str, float]) -> float:
    """Apply fitted Platt scaling parameters to recalibrate a probability."""
    return _round4(_clamp01(_sigmoid(float(params["a"]) * float(raw_confidence) + float(params["b"]))))


def compute_brier_decomposition(predictions: Sequence[Mapping[str, Any]], num_bins: int = 10) -> Dict[str, Any]:
    """Compute Brier score and its Reliability - Resolution + Uncertainty decomposition."""
    n = len(predictions)
    if n == 0:
        return {"brierScore": 0, "reliability": 0, "resolution": 0, "uncertainty": 0}

    brier_score = sum((float(p["confidence"]) - (1.0 if p["actualOutcome"] else 0.0)) ** 2 for p in predictions) / float(n)
    base_rate = sum(1 for p in predictions if p["actualOutcome"]) / float(n)
    uncertainty = base_rate * (1.0 - base_rate)

    bin_width = 1.0 / float(num_bins)
    reliability = 0.0
    resolution = 0.0
    for i in range(num_bins):
        lo = i * bin_width
        hi = (i + 1) * bin_width
        bin_preds = [
            p
            for p in predictions
            if p["confidence"] >= lo and (p["confidence"] <= hi if i == num_bins - 1 else p["confidence"] < hi)
        ]
        if not bin_preds:
            continue
        nk = len(bin_preds)
        avg_conf = sum(float(p["confidence"]) for p in bin_preds) / float(nk)
        avg_out = sum(1 for p in bin_preds if p["actualOutcome"]) / float(nk)
        reliability += (nk / float(n)) * ((avg_conf - avg_out) ** 2)
        resolution += (nk / float(n)) * ((avg_out - base_rate) ** 2)

    return {
        "brierScore": _round4(brier_score),
        "reliability": _round4(reliability),
        "resolution": _round4(resolution),
        "uncertainty": _round4(uncertainty),
    }
