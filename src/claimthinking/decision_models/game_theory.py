"""Deterministic Game Theory, Fairness, Fair Division, Optimal Stopping & Deep Uncertainty (CT-B108).

Pure-stdlib Python algorithms with zero external dependencies and no AI calls.
The cooperative, non-cooperative, fairness, and fair-division functions preserve
bit-exact parity with Peacethinking (`peacethinking.ai/app/lib/math/{gameTheory,fairness,fairDivision}.ts`)
and are verified against `tests/fixtures/gametheory_shared_v1.json`.

Claimthinking adds three rational decision-analysis extensions:
- Principal-Agent & Veto Matrix (incentive divergence & blocker detection)
- Optimal Stopping / 37% Rule (exact harmonic threshold + optional simulation)
- Decisions under Deep Uncertainty (Wald Maximin, Savage Minimax Regret, Laplace, Hurwicz)
"""

from __future__ import annotations

import itertools
import math
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple


def _js_round(value: float, digits: int) -> float:
    """Match JavaScript `Math.round(x * 10**digits) / 10**digits` (half toward +inf)."""
    factor = 10.0 ** digits
    return math.floor(value * factor + 0.5) / factor


def _round4(value: float) -> float:
    return _js_round(value, 4)


def _round6(value: float) -> float:
    return _js_round(value, 6)


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _js_int32(x: float) -> int:
    """Convert numeric value to signed 32-bit integer matching JS `| 0` / `>>`."""
    n = int(x) & 0xFFFFFFFF
    return n - 0x100000000 if n >= 0x80000000 else n


def _js_uint32(x: float) -> int:
    """Convert numeric value to unsigned 32-bit integer matching JS `>>> 0`."""
    return int(x) & 0xFFFFFFFF


def _js_pseudo_random(seed: int) -> int:
    """Bit-exact port of Peacethinking `fairness.ts:pseudoRandom`.

    JavaScript keeps `* 0x45d9f3b` in IEEE-754 float64 before the next `>>` / `^`
    truncates it via ToInt32 (`_js_int32`).
    """
    h = float(_js_uint32(float(seed) * 2654435761.0))
    h = float((_js_int32(h) >> 16) ^ _js_int32(h)) * float(0x45D9F3B)
    h = float((_js_int32(h) >> 16) ^ _js_int32(h)) * float(0x45D9F3B)
    h_final = (_js_int32(h) >> 16) ^ _js_int32(h)
    return _js_uint32(h_final)


def _player_utility(player: Mapping[str, Any], outcome: float) -> float:
    fn = player.get("utility_function") or player.get("utilityFunction")
    if callable(fn):
        return float(fn(outcome))
    utils = player.get("utilities")
    if isinstance(utils, Mapping):
        if outcome in utils:
            return float(utils[outcome])
        key = str(outcome)
        if key in utils:
            return float(utils[key])
    slope = float(player.get("slope", 0.0))
    intercept = float(player.get("intercept", 0.0))
    return slope * float(outcome) + intercept


# ============================================================================
# Cooperative Game Theory (parity with gameTheory.ts)
# ============================================================================


def compute_nash_bargaining(
    players: Sequence[Mapping[str, Any]],
    feasible_outcomes: Sequence[float],
    bargaining_powers: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Compute the Nash Bargaining Solution over discrete feasible outcomes."""
    powers = list(bargaining_powers) if bargaining_powers is not None else [1.0] * len(players)
    if not feasible_outcomes or not players:
        return {
            "outcome": 0,
            "nashProduct": 0,
            "playerPayoffs": [
                {
                    "playerId": p.get("playerId", p.get("player_id", "")),
                    "payoff": p.get("disagreementPoint", p.get("disagreement_point", 0.0)),
                    "gainOverDisagreement": 0,
                }
                for p in players
            ],
            "paretoOptimal": False,
        }

    disagreements = [
        float(p.get("disagreementPoint", p.get("disagreement_point", 0.0))) for p in players
    ]
    ids = [str(p.get("playerId", p.get("player_id", ""))) for p in players]

    best_outcome = feasible_outcomes[0]
    best_product = -math.inf
    best_payoffs: List[Dict[str, Any]] = []

    for x in feasible_outcomes:
        payoffs = [_player_utility(p, x) for p in players]
        gains = [payoffs[i] - disagreements[i] for i in range(len(players))]
        if any(g < 0 for g in gains):
            continue

        product = 1.0
        valid = True
        for i, g in enumerate(gains):
            pw = float(powers[i])
            if g == 0 and pw > 0:
                product = 0.0
                break
            product *= math.pow(g, pw)
            if not math.isfinite(product):
                valid = False
                break
        if not valid:
            continue

        if product > best_product:
            best_product = product
            best_outcome = x
            best_payoffs = [
                {
                    "playerId": ids[i],
                    "payoff": _round4(payoffs[i]),
                    "gainOverDisagreement": _round4(gains[i]),
                }
                for i in range(len(players))
            ]

    if best_product == -math.inf:
        payoffs = [_player_utility(p, feasible_outcomes[0]) for p in players]
        return {
            "outcome": feasible_outcomes[0],
            "nashProduct": 0,
            "playerPayoffs": [
                {
                    "playerId": ids[i],
                    "payoff": _round4(payoffs[i]),
                    "gainOverDisagreement": _round4(payoffs[i] - disagreements[i]),
                }
                for i in range(len(players))
            ],
            "paretoOptimal": False,
        }

    best_vals = [_player_utility(p, best_outcome) for p in players]
    pareto_optimal = True
    for x in feasible_outcomes:
        if x == best_outcome:
            continue
        alt = [_player_utility(p, x) for p in players]
        if any(alt[i] > best_vals[i] for i in range(len(players))) and all(
            alt[i] >= best_vals[i] for i in range(len(players))
        ):
            pareto_optimal = False
            break

    return {
        "outcome": best_outcome,
        "nashProduct": _round4(best_product),
        "playerPayoffs": best_payoffs,
        "paretoOptimal": pareto_optimal,
    }


def compute_kalai_smorodinsky(
    players: Sequence[Mapping[str, Any]],
    feasible_outcomes: Sequence[float],
) -> Dict[str, Any]:
    """Compute the Kalai-Smorodinsky proportional fairness solution."""
    ids = [str(p.get("playerId", p.get("player_id", ""))) for p in players]
    disagreements = [
        float(p.get("disagreementPoint", p.get("disagreement_point", 0.0))) for p in players
    ]
    if not feasible_outcomes or not players:
        return {
            "outcome": 0,
            "proportionalityRatio": 0,
            "playerPayoffs": [
                {
                    "playerId": ids[i],
                    "payoff": disagreements[i],
                    "idealPayoff": float(p.get("idealPoint", p.get("ideal_point", 0.0))),
                    "proportionalGain": 0,
                }
                for i, p in enumerate(players)
            ],
        }

    ideal_payoffs = [max(_player_utility(p, x) for x in feasible_outcomes) for p in players]
    best_outcome = feasible_outcomes[0]
    best_variance = math.inf
    best_payoffs: List[Dict[str, Any]] = []

    for x in feasible_outcomes:
        payoffs = [_player_utility(p, x) for p in players]
        gains = [payoffs[i] - disagreements[i] for i in range(len(players))]
        if any(g < 0 for g in gains):
            continue

        prop_gains: List[float] = []
        for i in range(len(players)):
            ideal_gain = ideal_payoffs[i] - disagreements[i]
            if ideal_gain > 0:
                prop_gains.append(gains[i] / ideal_gain)
            else:
                prop_gains.append(1.0 if gains[i] == 0 else 0.0)

        mean_pg = sum(prop_gains) / len(prop_gains)
        variance = sum((pg - mean_pg) ** 2 for pg in prop_gains) / len(prop_gains)
        if variance < best_variance:
            best_variance = variance
            best_outcome = x
            best_payoffs = [
                {
                    "playerId": ids[i],
                    "payoff": _round4(payoffs[i]),
                    "idealPayoff": _round4(ideal_payoffs[i]),
                    "proportionalGain": _round4(prop_gains[i]),
                }
                for i in range(len(players))
            ]

    if not best_payoffs:
        payoffs = [_player_utility(p, feasible_outcomes[0]) for p in players]
        best_payoffs = [
            {
                "playerId": ids[i],
                "payoff": _round4(payoffs[i]),
                "idealPayoff": _round4(ideal_payoffs[i]),
                "proportionalGain": 0,
            }
            for i in range(len(players))
        ]
        best_outcome = feasible_outcomes[0]

    p_gains = [p["proportionalGain"] for p in best_payoffs]
    max_pg = max(p_gains)
    min_pg = min(p_gains)
    ratio = _round4(min_pg / max_pg) if max_pg > 0 else 0

    return {
        "outcome": best_outcome,
        "proportionalityRatio": ratio,
        "playerPayoffs": best_payoffs,
    }


def analyze_batna(inputs: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Analyze whether each player should accept a proposal vs. their BATNA."""
    results: List[Dict[str, Any]] = []
    for item in inputs:
        batna_val = item.get("batnaValue", item.get("batna_value", 0.0))
        prop_val = item.get("proposalValue", item.get("proposal_value", 0.0))
        surplus = _round4(float(prop_val) - float(batna_val))
        results.append(
            {
                "playerId": str(item.get("playerId", item.get("player_id", ""))),
                "batnaValue": batna_val,
                "proposalValue": prop_val,
                "shouldAccept": surplus >= 0,
                "surplus": surplus,
            }
        )
    return results


def compute_zopa(ranges: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compute the N-party Zone of Possible Agreement (intersection of acceptable ranges)."""
    normalized = [
        {
            "playerId": str(r.get("playerId", r.get("player_id", ""))),
            "min": float(r["min"]),
            "max": float(r["max"]),
        }
        for r in ranges
    ]
    if not normalized:
        return {
            "exists": False,
            "zopaRange": None,
            "zopaSize": 0,
            "midpoint": None,
            "playerRanges": [],
        }
    if len(normalized) == 1:
        r0 = normalized[0]
        return {
            "exists": True,
            "zopaRange": [r0["min"], r0["max"]],
            "zopaSize": _round4(r0["max"] - r0["min"]),
            "midpoint": _round4((r0["min"] + r0["max"]) / 2.0),
            "playerRanges": list(ranges),
        }

    lower = max(r["min"] for r in normalized)
    upper = min(r["max"] for r in normalized)
    exists = lower <= upper
    return {
        "exists": exists,
        "zopaRange": [_round4(lower), _round4(upper)] if exists else None,
        "zopaSize": _round4(upper - lower) if exists else 0,
        "midpoint": _round4((lower + upper) / 2.0) if exists else None,
        "playerRanges": list(ranges),
    }


# ============================================================================
# Non-Cooperative Game Theory (parity with gameTheory.ts)
# ============================================================================


def analyze_prisoners_dilemma(game: Mapping[str, Any]) -> Dict[str, Any]:
    """Analyze a 2x2 strategic interaction for Nash equilibria and cooperation traps."""
    payoffs = game["payoffs"]
    strategies = game["strategies"]
    cc, cd, dc, dd = payoffs["cc"], payoffs["cd"], payoffs["dc"], payoffs["dd"]
    outcomes = [
        {"row": strategies[0], "col": strategies[0], "payoffs": list(cc)},
        {"row": strategies[0], "col": strategies[1], "payoffs": list(cd)},
        {"row": strategies[1], "col": strategies[0], "payoffs": list(dc)},
        {"row": strategies[1], "col": strategies[1], "payoffs": list(dd)},
    ]

    nash_eq = []
    for o in outcomes:
        row_idx = 0 if o["row"] == strategies[0] else 1
        col_idx = 0 if o["col"] == strategies[0] else 1
        if row_idx == 0:
            row_switch = dc[0] if col_idx == 0 else dd[0]
        else:
            row_switch = cc[0] if col_idx == 0 else cd[0]
        if col_idx == 0:
            col_switch = cd[1] if row_idx == 0 else dd[1]
        else:
            col_switch = cc[1] if row_idx == 0 else dc[1]
        if o["payoffs"][0] >= row_switch and o["payoffs"][1] >= col_switch:
            nash_eq.append(o)

    pareto_opt = [
        o
        for o in outcomes
        if not any(
            other["payoffs"][0] >= o["payoffs"][0]
            and other["payoffs"][1] >= o["payoffs"][1]
            and (other["payoffs"][0] > o["payoffs"][0] or other["payoffs"][1] > o["payoffs"][1])
            for other in outcomes
        )
    ]

    t_val, r_val, p_val, s_val = dc[0], cc[0], dd[0], cd[0]
    if t_val > r_val > p_val > s_val:
        classification = "prisoners-dilemma"
    elif r_val > t_val > p_val > s_val:
        classification = "stag-hunt"
    elif t_val > r_val and s_val > p_val:
        classification = "chicken"
    elif r_val > t_val and r_val > s_val and r_val > p_val:
        classification = "harmony"
    else:
        classification = "deadlock"

    coop_trap = any(p["row"] == strategies[0] and p["col"] == strategies[0] for p in pareto_opt) and not any(
        n["row"] == strategies[0] and n["col"] == strategies[0] for n in nash_eq
    )

    return {
        "nashEquilibria": nash_eq,
        "paretoOptimal": pareto_opt,
        "cooperationTrap": coop_trap,
        "temptationSurplus": [_round4(t_val - r_val), _round4(dc[1] - cc[1])],
        "trustDeficit": [_round4(r_val - s_val), _round4(cc[1] - cd[1])],
        "classification": classification,
    }


def analyze_stag_hunt(game: Mapping[str, Any]) -> Dict[str, Any]:
    """Analyze a coordination game (risk-dominant vs. payoff-dominant equilibrium)."""
    payoffs = game["payoffs"]
    strategies = game["strategies"]
    r_val, s_val, t_val, p_val = payoffs["cc"][0], payoffs["cd"][0], payoffs["dc"][0], payoffs["dd"][0]
    denom = r_val - t_val + p_val - s_val
    trust = _round4((p_val - s_val) / denom) if denom != 0 else 0.5
    return {
        "riskDominant": {"strategy": strategies[1], "payoff": list(payoffs["dd"])},
        "payoffDominant": {"strategy": strategies[0], "payoff": list(payoffs["cc"])},
        "coordinationGap": _round4(r_val - p_val),
        "trustThreshold": _clamp(trust, 0.0, 1.0),
    }


def analyze_chicken_game(game: Mapping[str, Any]) -> Dict[str, Any]:
    """Analyze an escalation (Chicken / Hawk-Dove) game."""
    payoffs = game["payoffs"]
    players = game["players"]
    t_val, r_val, s_val, p_val = payoffs["dc"][0], payoffs["cc"][0], payoffs["cd"][0], payoffs["dd"][0]
    d1 = payoffs["dc"][1] - payoffs["dd"][1] + payoffs["cc"][1] - payoffs["cd"][1]
    d2 = t_val - p_val + r_val - s_val
    p1_hawk = _round4((payoffs["cc"][1] - payoffs["cd"][1]) / d1) if d1 != 0 else 0.5
    p2_hawk = _round4((r_val - s_val) / d2) if d2 != 0 else 0.5
    escalation_premium = _round4(p_val - r_val)
    p1_esc_cost = payoffs["dd"][0] - payoffs["cd"][0]
    p2_esc_cost = payoffs["dd"][1] - payoffs["dc"][1]

    vulnerable: Optional[str] = None
    if abs(p1_esc_cost) != abs(p2_esc_cost):
        vulnerable = players[0] if abs(p1_esc_cost) > abs(p2_esc_cost) else players[1]

    if abs(p1_esc_cost - p2_esc_cost) < 0.1 * max(abs(p1_esc_cost), abs(p2_esc_cost)):
        recommendation = "mutual-yield"
    elif vulnerable:
        recommendation = "asymmetric-yield"
    else:
        recommendation = "commitment-device"

    return {
        "mixedNash": [_clamp(p1_hawk, 0.0, 1.0), _clamp(p2_hawk, 0.0, 1.0)],
        "escalationPremium": escalation_premium,
        "vulnerablePlayer": vulnerable,
        "recommendation": recommendation,
    }


def analyze_repeated_game(game: Mapping[str, Any], discount_factor: float) -> Dict[str, Any]:
    """Analyze sustainability of cooperation in a repeated game (Folk Theorem bound)."""
    payoffs = game["payoffs"]
    t_val, r_val, p_val = payoffs["dc"][0], payoffs["cc"][0], payoffs["dd"][0]
    min_delta = _round4((t_val - r_val) / (t_val - p_val)) if t_val != p_val else 1.0
    sustainable = discount_factor >= min_delta
    if not sustainable:
        strategy = "grim-trigger"
    elif discount_factor > 0.9:
        strategy = "generous-tit-for-tat"
    elif discount_factor > min_delta + 0.1:
        strategy = "tit-for-tat"
    else:
        strategy = "grim-trigger"

    return {
        "cooperationSustainable": sustainable,
        "minDiscountFactor": _clamp(min_delta, 0.0, 1.0),
        "optimalStrategy": strategy,
        "expectedPayoff": r_val if sustainable else p_val,
        "folkTheoremRange": [p_val, r_val],
    }


# ============================================================================
# Fairness Mathematics (parity with fairness.ts)
# ============================================================================


def compute_gini(labels: Sequence[str], values: Sequence[float]) -> Dict[str, Any]:
    """Compute Gini inequality coefficient (shifts negative values to >= 0)."""
    del labels  # retained for signature symmetry with Peacethinking Distribution
    n = len(values)
    if n < 2:
        return {"gini": 0, "interpretation": "equal", "mean": values[0] if values else 0, "n": n}

    min_val = min(values)
    shifted = [v - min_val for v in values] if min_val < 0 else list(values)
    total = sum(shifted)
    if total == 0:
        return {"gini": 0, "interpretation": "equal", "mean": 0, "n": n}

    abs_diff_sum = sum(abs(shifted[i] - shifted[j]) for i in range(n) for j in range(n))
    gini = _round4(abs_diff_sum / (2.0 * n * total))
    if gini < 0.05:
        interp = "equal"
    elif gini < 0.2:
        interp = "low_inequality"
    elif gini < 0.4:
        interp = "moderate_inequality"
    else:
        interp = "high_inequality"

    mean = _round4(sum(values) / n)
    return {"gini": gini, "interpretation": interp, "mean": mean, "n": n}


def compute_maximin(options: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Select the Rawlsian maximin option maximizing the worst-off participant score."""
    if not options:
        return {"maximinOptionId": None, "maximinFloor": 0, "ranking": []}

    ranking: List[Dict[str, Any]] = []
    for opt in options:
        scores = opt.get("participantScores") or opt.get("participant_scores") or []
        if not scores:
            ranking.append({"optionId": opt.get("optionId", opt.get("option_id", "")), "minScore": 0, "minScoreParticipantId": ""})
            continue
        min_score = math.inf
        min_part = ""
        for ps in scores:
            sc = ps["score"]
            if sc < min_score:
                min_score = sc
                min_part = str(ps.get("participantId", ps.get("participant_id", "")))
        ranking.append(
            {
                "optionId": str(opt.get("optionId", opt.get("option_id", ""))),
                "minScore": min_score,
                "minScoreParticipantId": min_part,
            }
        )

    ranking.sort(key=lambda r: r["minScore"], reverse=True)
    return {
        "maximinOptionId": ranking[0]["optionId"],
        "maximinFloor": ranking[0]["minScore"],
        "ranking": ranking,
    }


def compute_envy_freeness(valuations: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Check whether an allocation is envy-free across participant valuations."""
    envy_pairs: List[Dict[str, Any]] = []
    for participant in valuations:
        pid = str(participant.get("participantId", participant.get("participant_id", "")))
        vals = participant.get("valuations") or []
        own_val = 0.0
        for v in vals:
            owner = str(v.get("allocationOwnerId", v.get("allocation_owner_id", "")))
            if owner == pid:
                own_val = float(v["value"])
                break
        for v in vals:
            owner = str(v.get("allocationOwnerId", v.get("allocation_owner_id", "")))
            if owner == pid:
                continue
            val = float(v["value"])
            if val > own_val:
                envy_pairs.append(
                    {
                        "envierParticipantId": pid,
                        "enviedParticipantId": owner,
                        "envyMagnitude": _round4(val - own_val),
                    }
                )

    return {
        "isEnvyFree": len(envy_pairs) == 0,
        "envyCount": len(envy_pairs),
        "envyPairs": envy_pairs,
        "maxEnvy": _round4(max(p["envyMagnitude"] for p in envy_pairs)) if envy_pairs else 0,
    }


def compute_shapley_values(
    participant_ids: Sequence[str],
    value_fn: Callable[[List[str]], float],
    num_samples: int = 1000,
) -> Dict[str, Any]:
    """Compute Shapley values (exact for n <= 5, deterministic Monte Carlo for n > 5)."""
    pids = list(participant_ids)
    n = len(pids)
    if n == 0:
        return {"values": [], "grandCoalitionValue": 0}

    grand = float(value_fn(list(pids)))
    if n == 1:
        return {
            "values": [{"participantId": pids[0], "shapleyValue": _round4(grand), "normalizedShare": 1}],
            "grandCoalitionValue": _round4(grand),
        }

    contributions: Dict[str, float] = {pid: 0.0 for pid in pids}
    if n <= 5:
        perms = list(itertools.permutations(pids))
        for perm in perms:
            coalition: List[str] = []
            prev = 0.0
            for pid in perm:
                coalition.append(pid)
                cur = float(value_fn(list(coalition)))
                contributions[pid] += cur - prev
                prev = cur
        denom = float(len(perms))
        for pid in pids:
            contributions[pid] /= denom
    else:
        for s in range(num_samples):
            copy = list(pids)
            for i in range(len(copy) - 1, 0, -1):
                j = _js_pseudo_random(s * len(copy) + i) % (i + 1)
                copy[i], copy[j] = copy[j], copy[i]
            coalition = []
            prev = 0.0
            for pid in copy:
                coalition.append(pid)
                cur = float(value_fn(list(coalition)))
                contributions[pid] += cur - prev
                prev = cur
        for pid in pids:
            contributions[pid] /= float(num_samples)

    total = sum(contributions.values())
    values = [
        {
            "participantId": pid,
            "shapleyValue": _round4(contributions[pid]),
            "normalizedShare": _round4(contributions[pid] / total) if total != 0 else _round4(1.0 / n),
        }
        for pid in pids
    ]
    values.sort(key=lambda item: item["shapleyValue"], reverse=True)
    return {"values": values, "grandCoalitionValue": _round4(grand)}


# ============================================================================
# Fair Division Mathematics (parity with fairDivision.ts)
# ============================================================================


def compute_adjusted_winner(issues: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compute the Brams & Taylor Adjusted Winner allocation for two parties."""
    if not issues:
        raise ValueError("compute_adjusted_winner requires at least one issue")
    tol = 1e-6
    sum_a = sum(float(i["pointsA"]) for i in issues)
    sum_b = sum(float(i["pointsB"]) for i in issues)
    if abs(sum_a - 100.0) > tol or abs(sum_b - 100.0) > tol:
        raise ValueError(f"Each party's points must sum to 100 (got A={sum_a}, B={sum_b})")
    if any(float(i["pointsA"]) < 0 or float(i["pointsB"]) < 0 for i in issues):
        raise ValueError("Point valuations must be non-negative")

    share_a: Dict[str, float] = {}
    total_a = 0.0
    total_b = 0.0
    for issue in issues:
        iid = str(issue["issueId"])
        pa, pb = float(issue["pointsA"]), float(issue["pointsB"])
        if pa >= pb:
            share_a[iid] = 1.0
            total_a += pa
        else:
            share_a[iid] = 0.0
            total_b += pb

    a_is_winner = total_a >= total_b
    winner_total = total_a if a_is_winner else total_b
    loser_total = total_b if a_is_winner else total_a
    split_issue_id: Optional[str] = None

    transferable = []
    for issue in issues:
        iid = str(issue["issueId"])
        if share_a[iid] == (1.0 if a_is_winner else 0.0):
            wp = float(issue["pointsA"] if a_is_winner else issue["pointsB"])
            lp = float(issue["pointsB"] if a_is_winner else issue["pointsA"])
            ratio = math.inf if lp == 0 else wp / lp
            transferable.append((ratio, iid, wp, lp))
    transferable.sort(key=lambda t: t[0])

    for ratio, iid, wp, lp in transferable:
        if winner_total <= loser_total or math.isinf(ratio):
            break
        after_w = winner_total - wp
        after_l = loser_total + lp
        if after_w >= after_l:
            share_a[iid] = 0.0 if a_is_winner else 1.0
            winner_total, loser_total = after_w, after_l
            continue
        transferred = (winner_total - loser_total) / (wp + lp)
        keeps = 1.0 - transferred
        share_a[iid] = keeps if a_is_winner else transferred
        winner_total -= wp * transferred
        loser_total += lp * transferred
        split_issue_id = iid
        break

    allocations = []
    for issue in issues:
        iid = str(issue["issueId"])
        s = share_a[iid]
        owner = "A" if s == 1.0 else ("B" if s == 0.0 else "split")
        allocations.append({"issueId": iid, "owner": owner, "shareA": _round6(s)})

    final_a = _round6(sum(float(i["pointsA"]) * share_a[str(i["issueId"])] for i in issues))
    final_b = _round6(sum(float(i["pointsB"]) * (1.0 - share_a[str(i["issueId"])]) for i in issues))
    return {
        "allocations": allocations,
        "finalPointsA": final_a,
        "finalPointsB": final_b,
        "splitIssueId": split_issue_id,
        "isEnvyFree": final_a >= 50.0 - tol and final_b >= 50.0 - tol,
    }


def compute_knaster_sealed_bids(bids: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compute the Knaster sealed-bids division of indivisible items among n participants."""
    if len(bids) < 2:
        raise ValueError("compute_knaster_sealed_bids requires at least two participants")
    item_ids = [str(v["itemId"]) for v in bids[0]["itemValuations"]]
    if not item_ids:
        raise ValueError("compute_knaster_sealed_bids requires at least one item")

    valuation: Dict[str, Dict[str, float]] = {}
    for bid in bids:
        pid = str(bid["participantId"])
        by_item: Dict[str, float] = {}
        for v in bid["itemValuations"]:
            val = float(v["value"])
            if val < 0:
                raise ValueError("Item valuations must be non-negative")
            by_item[str(v["itemId"])] = val
        for item_id in item_ids:
            if item_id not in by_item:
                raise ValueError(f"Participant {pid} is missing a valuation for item {item_id}")
        valuation[pid] = by_item

    n = len(bids)
    assignments = []
    for item_id in item_ids:
        winner = str(bids[0]["participantId"])
        winning_bid = valuation[winner][item_id]
        for bid in bids:
            pid = str(bid["participantId"])
            val = valuation[pid][item_id]
            if val > winning_bid:
                winner = pid
                winning_bid = val
        assignments.append({"itemId": item_id, "winnerParticipantId": winner, "winningBid": winning_bid})

    settlements = []
    for bid in bids:
        pid = str(bid["participantId"])
        by_item = valuation[pid]
        fair_share = sum(by_item[i] for i in item_ids) / float(n)
        items_won = [a["itemId"] for a in assignments if a["winnerParticipantId"] == pid]
        value_received = sum(by_item[i] for i in items_won)
        settlements.append(
            {
                "participantId": pid,
                "fairShare": fair_share,
                "itemsWon": items_won,
                "initialMoney": fair_share - value_received,
                "valueReceived": value_received,
            }
        )

    surplus = -sum(p["initialMoney"] for p in settlements)
    surplus_share = surplus / float(n)
    participants = [
        {
            "participantId": p["participantId"],
            "fairShare": _round6(p["fairShare"]),
            "itemsWon": p["itemsWon"],
            "netMoney": _round6(p["initialMoney"] + surplus_share),
            "totalValueReceived": _round6(p["valueReceived"] + _round6(p["initialMoney"] + surplus_share)),
        }
        for p in settlements
    ]
    return {"itemAssignments": assignments, "participants": participants, "surplus": _round6(surplus)}


# ============================================================================
# Claimthinking Rational Extensions (Principal-Agent, Stopping, Deep Uncertainty)
# ============================================================================


def analyze_principal_agent(
    stakeholders: Sequence[Mapping[str, Any]],
    options: Sequence[Mapping[str, Any]],
    payoffs: Mapping[str, Mapping[str, float]],
) -> Dict[str, Any]:
    """Detect principal-agent incentive divergence and veto blockers across stakeholders."""
    if not stakeholders or not options:
        raise ValueError("Principal-agent analysis requires at least one stakeholder and one option.")

    opt_ids = [str(o["id"]) for o in options]
    opt_names = {str(o["id"]): str(o.get("name") or o["id"]) for o in options}
    principals = [s for s in stakeholders if bool(s.get("is_principal"))]
    ref_group = principals if principals else list(stakeholders)

    org_ranking: List[Dict[str, Any]] = []
    for oid in opt_ids:
        vals = [float(payoffs.get(str(s["id"]), {}).get(oid, 0.0)) for s in ref_group]
        mean_val = round(sum(vals) / float(len(vals)), 4) if vals else 0.0
        total_val = round(sum(vals), 4)
        org_ranking.append(
            {
                "option_id": oid,
                "option_name": opt_names[oid],
                "mean_principal_payoff": mean_val,
                "total_principal_payoff": total_val,
            }
        )
    org_ranking.sort(key=lambda r: (r["mean_principal_payoff"], r["option_id"]), reverse=True)
    best_opt_id = org_ranking[0]["option_id"]

    per_stakeholder: List[Dict[str, Any]] = []
    divergent_agents: List[Dict[str, Any]] = []
    veto_risks: List[Dict[str, Any]] = []
    findings: List[Dict[str, str]] = []

    for s in stakeholders:
        sid = str(s["id"])
        sname = str(s.get("name") or sid)
        is_principal = bool(s.get("is_principal"))
        has_veto = bool(s.get("has_veto"))
        status_quo = float(s.get("status_quo_payoff", 0.0))
        sp = payoffs.get(sid, {})
        scores = {oid: float(sp.get(oid, 0.0)) for oid in opt_ids}
        best_s_opt = max(opt_ids, key=lambda oid: (scores[oid], -opt_ids.index(oid)))
        pref_payoff = scores[best_s_opt]
        org_best_payoff = scores[best_opt_id]
        incentive_gap = round(pref_payoff - org_best_payoff, 4)
        aligned = best_s_opt == best_opt_id or incentive_gap <= 1e-9

        entry = {
            "id": sid,
            "name": sname,
            "role": str(s.get("role") or ""),
            "is_principal": is_principal,
            "has_veto": has_veto,
            "status_quo_payoff": round(status_quo, 4),
            "preferred_option_id": best_s_opt,
            "preferred_option_name": opt_names[best_s_opt],
            "preferred_payoff": round(pref_payoff, 4),
            "payoff_at_org_best": round(org_best_payoff, 4),
            "incentive_gap": incentive_gap,
            "aligned": aligned,
        }
        per_stakeholder.append(entry)

        if not aligned:
            divergent_agents.append(entry)
            findings.append(
                {
                    "code": "GT-PRINCIPAL-AGENT-DIVERGENCE",
                    "severity": "warn" if not has_veto else "high",
                    "stakeholder_id": sid,
                    "message": (
                        f"{sname} prefers '{opt_names[best_s_opt]}' (+{incentive_gap:g} above "
                        f"the organization's top choice '{opt_names[best_opt_id]}')."
                    ),
                }
            )
        if has_veto and (org_best_payoff < status_quo or incentive_gap > 0):
            below_sq = round(status_quo - org_best_payoff, 4) if org_best_payoff < status_quo else 0.0
            veto_risks.append({**entry, "below_status_quo_by": below_sq})
            findings.append(
                {
                    "code": "GT-VETO-BLOCKER",
                    "severity": "high" if below_sq > 0 else "warn",
                    "stakeholder_id": sid,
                    "message": (
                        f"{sname} holds a veto and loses {below_sq:g} vs. status quo"
                        if below_sq > 0
                        else f"{sname} holds a veto and faces an incentive gap of {incentive_gap:g} on '{opt_names[best_opt_id]}'."
                    ),
                }
            )

    if any(v["below_status_quo_by"] > 0 for v in veto_risks):
        risk = "high"
    elif veto_risks or len(divergent_agents) >= 2:
        risk = "medium"
    else:
        risk = "low"

    return {
        "best_org_option_id": best_opt_id,
        "best_org_option_name": opt_names[best_opt_id],
        "reference_group": "principals" if principals else "all_stakeholders",
        "organization_ranking": org_ranking,
        "stakeholders": per_stakeholder,
        "divergent_agents": divergent_agents,
        "veto_risks": veto_risks,
        "implementation_risk": risk,
        "findings": findings,
    }


def compute_optimal_stopping(
    total_candidates: int,
    explored_so_far: int = 0,
    best_observed_score: Optional[float] = None,
    candidate_scores: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Compute the exact optimal stopping (secretary / 37% rule) threshold.

    Explores the first `k*` candidates without selecting, then picks the first
    subsequent candidate that strictly beats the best score seen in the explore phase.
    Uses the exact harmonic condition for finite `N` (approaches `N / e` ≈ 36.8%).
    """
    n = int(total_candidates)
    if n < 1:
        raise ValueError("total_candidates must be at least 1.")
    explored = max(0, min(n, int(explored_so_far)))

    if n == 1:
        explore_count = 0
        success_prob = 1.0
    elif n == 2:
        explore_count = 1
        success_prob = 0.5
    else:
        # Exact optimal stopping rule: accept first candidate from index r (1-based)
        # where sum(1/i for i in range(r, n)) <= 1, so reject the first k* = r - 1.
        explore_count = 1
        for r in range(1, n):
            harmonic_tail = sum(1.0 / float(i) for i in range(r, n))
            if harmonic_tail <= 1.0:
                explore_count = max(1, r - 1)
                break
        success_prob = (explore_count / float(n)) * sum(1.0 / float(i) for i in range(explore_count, n))

    asymptotic_37 = round(n / math.e, 2)
    explore_ratio = round(explore_count / float(n), 4)

    if explored < explore_count:
        phase = "explore"
        remaining_explore = explore_count - explored
        rec = (
            f"Keep exploring: review {remaining_explore} more candidate(s) "
            f"(benchmark the first {explore_count} of {n}) before committing."
        )
    elif explored < n:
        phase = "select_next_best"
        if best_observed_score is not None:
            rec = (
                f"Selection phase: commit to the next candidate scoring strictly above "
                f"{best_observed_score:g} (candidates remaining: {n - explored})."
            )
        else:
            rec = (
                f"Selection phase: commit to the next candidate beating the best seen "
                f"in the first {explore_count} (candidates remaining: {n - explored})."
            )
    else:
        phase = "final_candidate"
        rec = "Final candidate reached: commit to the best available option or expand the pool."

    result: Dict[str, Any] = {
        "total_candidates": n,
        "explore_count": explore_count,
        "explore_ratio": explore_ratio,
        "asymptotic_37_count": asymptotic_37,
        "success_probability": round(success_prob, 4),
        "explored_so_far": explored,
        "best_observed_score": best_observed_score,
        "phase": phase,
        "recommendation": rec,
    }

    if candidate_scores:
        scores = [float(x) for x in candidate_scores]
        if len(scores) >= 1:
            cutoff = min(explore_count, len(scores) - 1)
            benchmark = max(scores[:cutoff]) if cutoff > 0 else -math.inf
            selected_idx = len(scores) - 1
            for idx in range(cutoff, len(scores)):
                if scores[idx] > benchmark:
                    selected_idx = idx
                    break
            global_best = max(scores)
            result["simulation"] = {
                "explore_benchmark": None if math.isinf(benchmark) else benchmark,
                "selected_index": selected_idx,
                "selected_position": selected_idx + 1,
                "selected_score": scores[selected_idx],
                "global_best_score": global_best,
                "found_optimum": scores[selected_idx] >= global_best - 1e-12,
            }

    return result


def compute_deep_uncertainty(
    options: Sequence[Mapping[str, Any]],
    states: Sequence[Mapping[str, Any]],
    payoffs: Mapping[str, Mapping[str, float]],
    hurwicz_alpha: float = 0.5,
) -> Dict[str, Any]:
    """Evaluate options under deep uncertainty (no assigned state probabilities)."""
    if not options or not states:
        raise ValueError("Deep uncertainty analysis requires at least one option and one state.")
    alpha = _clamp(float(hurwicz_alpha), 0.0, 1.0)
    opt_ids = [str(o["id"]) for o in options]
    opt_names = {str(o["id"]): str(o.get("name") or o["id"]) for o in options}
    state_ids = [str(s["id"]) for s in states]
    state_names = {str(s["id"]): str(s.get("name") or s["id"]) for s in states}

    matrix: Dict[str, Dict[str, float]] = {
        oid: {sid: float(payoffs.get(oid, {}).get(sid, 0.0)) for sid in state_ids} for oid in opt_ids
    }
    best_per_state = {sid: max(matrix[oid][sid] for oid in opt_ids) for sid in state_ids}
    regret_matrix: Dict[str, Dict[str, float]] = {
        oid: {sid: round(best_per_state[sid] - matrix[oid][sid], 4) for sid in state_ids} for oid in opt_ids
    }

    rows = []
    for oid in opt_ids:
        vals = [matrix[oid][sid] for sid in state_ids]
        regs = [regret_matrix[oid][sid] for sid in state_ids]
        mn, mx = min(vals), max(vals)
        rows.append(
            {
                "option_id": oid,
                "option_name": opt_names[oid],
                "min_payoff": round(mn, 4),
                "max_payoff": round(mx, 4),
                "max_regret": round(max(regs), 4),
                "laplace_mean": round(sum(vals) / float(len(vals)), 4),
                "hurwicz_score": round(alpha * mx + (1.0 - alpha) * mn, 4),
            }
        )

    wald_ranking = sorted(rows, key=lambda r: (r["min_payoff"], r["option_id"]), reverse=True)
    savage_ranking = sorted(rows, key=lambda r: (r["max_regret"], r["option_id"]))
    laplace_ranking = sorted(rows, key=lambda r: (r["laplace_mean"], r["option_id"]), reverse=True)
    hurwicz_ranking = sorted(rows, key=lambda r: (r["hurwicz_score"], r["option_id"]), reverse=True)

    winners = {
        "wald_maximin": wald_ranking[0]["option_id"],
        "savage_minimax_regret": savage_ranking[0]["option_id"],
        "laplace": laplace_ranking[0]["option_id"],
        "hurwicz": hurwicz_ranking[0]["option_id"],
    }
    unique_winners = set(winners.values())
    return {
        "hurwicz_alpha": alpha,
        "states": [{"id": sid, "name": state_names[sid], "best_payoff": best_per_state[sid]} for sid in state_ids],
        "regret_matrix": regret_matrix,
        "winners": winners,
        "unanimous": len(unique_winners) == 1,
        "consensus_option_id": next(iter(unique_winners)) if len(unique_winners) == 1 else None,
        "rankings": {
            "wald_maximin": wald_ranking,
            "savage_minimax_regret": savage_ranking,
            "laplace": laplace_ranking,
            "hurwicz": hurwicz_ranking,
        },
    }


def evaluate_game_model(kind: str, params: Mapping[str, Any]) -> Dict[str, Any]:
    """Dispatch deterministic evaluation by model kind."""
    if kind == "principal_agent":
        return analyze_principal_agent(
            params.get("stakeholders") or [],
            params.get("options") or [],
            params.get("payoffs") or {},
        )
    if kind == "bargaining":
        players = params.get("players") or []
        outcomes = [float(x) for x in (params.get("feasible_outcomes") or params.get("feasibleOutcomes") or [])]
        powers = params.get("bargaining_powers") or params.get("bargainingPowers")
        out: Dict[str, Any] = {
            "nash": compute_nash_bargaining(players, outcomes, powers),
            "kalai_smorodinsky": compute_kalai_smorodinsky(players, outcomes),
        }
        if params.get("batna"):
            out["batna"] = analyze_batna(params["batna"])
        if params.get("zopa_ranges"):
            out["zopa"] = compute_zopa(params["zopa_ranges"])
        return out
    if kind == "strategic_2x2":
        game = params.get("game") or {}
        pd_res = analyze_prisoners_dilemma(game)
        out = {"prisoners_dilemma": pd_res}
        cls = pd_res["classification"]
        if cls == "stag-hunt":
            out["stag_hunt"] = analyze_stag_hunt(game)
        elif cls == "chicken":
            out["chicken"] = analyze_chicken_game(game)
        if "discount_factor" in params or "discountFactor" in params:
            df = float(params.get("discount_factor", params.get("discountFactor", 0.7)))
            out["repeated_game"] = analyze_repeated_game(game, df)
        return out
    if kind == "fair_division":
        sub = str(params.get("method") or "adjusted_winner")
        if sub == "knaster":
            return compute_knaster_sealed_bids(params.get("bids") or [])
        return compute_adjusted_winner(params.get("issues") or [])
    if kind == "optimal_stopping":
        return compute_optimal_stopping(
            int(params.get("total_candidates", 0)),
            int(params.get("explored_so_far", 0)),
            float(params["best_observed_score"]) if params.get("best_observed_score") not in (None, "") else None,
            params.get("candidate_scores"),
        )
    if kind == "deep_uncertainty":
        return compute_deep_uncertainty(
            params.get("options") or [],
            params.get("states") or [],
            params.get("payoffs") or {},
            float(params.get("hurwicz_alpha", 0.5)),
        )
    raise ValueError(f"Unknown game theory model kind: '{kind}'.")
