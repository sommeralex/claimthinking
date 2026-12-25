"""Evidence-linked Cost-Benefit Analysis (CBA / KNR) engine (CT-B105).

Strictly separates monetary cashflows (TCO, NPV, BCR, IRR, payback with
`[low, base, high]` intervals, Tornado sensitivity, and deterministic-seed
Monte-Carlo) from non-monetary criteria (linked MCDA scores and notes).

Every monetary line item carries an explicit evidence status verified against
the ResearchVault when available:
- `verified_quote`: all cited `claim_ids` exist and are mechanically verified
- `claim_linked_unchecked`: `claim_ids` present, no vault passed to verify
- `attributed_estimate`: no claim IDs, but `source_author` or `source_note` set
- `unverified`: no source, no author, no note
- `broken_claim_ref`: one or more cited `claim_ids` are missing or unverified

Pure Python stdlib only. Zero network, zero AI, zero database dependencies.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Tuple

from ..graph import ResearchVault
from ..models import VerificationStatus


def _round2(value: float) -> float:
    rounded = math.floor(value * 100.0 + 0.5) / 100.0
    return 0.0 if rounded == 0.0 else rounded


def _round4(value: float) -> float:
    rounded = math.floor(value * 10000.0 + 0.5) / 10000.0
    return 0.0 if rounded == 0.0 else rounded


def _active_years(item: Dict[str, Any], horizon_years: int) -> List[int]:
    recurrence = str(item.get("recurrence") or "one_time")
    if recurrence == "one_time":
        yr = int(item.get("start_year", 0))
        yr = max(0, min(horizon_years, yr))
        return [yr]
    start = max(0, min(horizon_years, int(item.get("start_year", 1))))
    end = max(start, min(horizon_years, int(item.get("end_year", horizon_years))))
    return list(range(start, end + 1))


def _scenario_value(item: Dict[str, Any], scenario: str) -> float:
    """Return scenario magnitude: worst pairs high cost with low benefit; best reverses it."""
    direction = str(item.get("direction") or "cost")
    if scenario == "base":
        return float(item["base"])
    if scenario == "worst":
        return float(item["high"]) if direction == "cost" else float(item["low"])
    if scenario == "best":
        return float(item["low"]) if direction == "cost" else float(item["high"])
    return float(item["base"])


def classify_item_evidence(
    item: Dict[str, Any],
    vault: Optional[ResearchVault] = None,
) -> Dict[str, Any]:
    """Classify the evidentiary backing of one monetary line item."""
    claim_ids = [str(cid).strip() for cid in (item.get("claim_ids") or []) if str(cid).strip()]
    source_author = str(item.get("source_author") or "").strip()
    source_note = str(item.get("source_note") or "").strip()

    if claim_ids:
        if vault is None:
            return {"status": "claim_linked_unchecked", "bad_claim_ids": []}
        bad_ids: List[str] = []
        for cid in claim_ids:
            claim = vault.claims.get(cid)
            if claim is None or claim.verification is None or claim.verification.status != VerificationStatus.VERIFIED:
                bad_ids.append(cid)
        if bad_ids:
            return {"status": "broken_claim_ref", "bad_claim_ids": bad_ids}
        return {"status": "verified_quote", "bad_claim_ids": []}

    if source_author or source_note:
        return {"status": "attributed_estimate", "bad_claim_ids": []}
    return {"status": "unverified", "bad_claim_ids": []}


def _npv_at_rate(cashflows: List[float], rate: float) -> float:
    return sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(cashflows))


def _compute_irr(cashflows: List[float]) -> Optional[float]:
    """Deterministic bisection IRR in [-0.95, 10.0]; returns None when undefined."""
    has_pos = any(cf > 0.0 for cf in cashflows)
    has_neg = any(cf < 0.0 for cf in cashflows)
    if not (has_pos and has_neg):
        return None

    # Scan coarse grid first so we bracket the smallest economically relevant root.
    grid = [
        -0.95, -0.75, -0.5, -0.25, -0.1, 0.0, 0.05, 0.1, 0.15, 0.2,
        0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0,
    ]
    prev_r = grid[0]
    prev_v = _npv_at_rate(cashflows, prev_r)
    if abs(prev_v) < 1e-9:
        return _round4(prev_r)

    bracket: Optional[Tuple[float, float]] = None
    for cur_r in grid[1:]:
        cur_v = _npv_at_rate(cashflows, cur_r)
        if abs(cur_v) < 1e-9:
            return _round4(cur_r)
        if (prev_v < 0.0 < cur_v) or (prev_v > 0.0 > cur_v):
            bracket = (prev_r, cur_r)
            break
        prev_r, prev_v = cur_r, cur_v

    if bracket is None:
        return None

    lo, hi = bracket
    f_lo = _npv_at_rate(cashflows, lo)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        f_mid = _npv_at_rate(cashflows, mid)
        if abs(f_mid) < 1e-10:
            return _round4(mid)
        if (f_lo < 0.0 < f_mid) or (f_lo > 0.0 > f_mid):
            hi = mid
        else:
            lo = mid
            f_lo = f_mid
    return _round4(0.5 * (lo + hi))


def _compute_payback(cashflows: List[float]) -> Optional[float]:
    """Fractional year when cumulative cashflow reaches >= 0 and stays positive."""
    if not cashflows:
        return None
    cumulative = 0.0
    if cashflows[0] >= 0.0 and all(cf >= 0.0 for cf in cashflows):
        return 0.0
    for t, cf in enumerate(cashflows):
        prev = cumulative
        cumulative += cf
        if prev < 0.0 <= cumulative and cf > 0.0:
            frac = (-prev) / cf
            return _round2((t - 1) + frac) if t > 0 else 0.0
    return None


def _evaluate_schedule(
    items: List[Dict[str, Any]],
    horizon_years: int,
    discount_rate: float,
    scenario: str,
) -> Dict[str, Any]:
    costs = [0.0] * (horizon_years + 1)
    benefits = [0.0] * (horizon_years + 1)
    for item in items:
        val = _scenario_value(item, scenario)
        sign_list = costs if str(item.get("direction") or "cost") == "cost" else benefits
        for yr in _active_years(item, horizon_years):
            sign_list[yr] += val

    net = [benefits[t] - costs[t] for t in range(horizon_years + 1)]
    discount_factors = [1.0 / ((1.0 + discount_rate) ** t) for t in range(horizon_years + 1)]
    pv_costs = [costs[t] * discount_factors[t] for t in range(horizon_years + 1)]
    pv_benefits = [benefits[t] * discount_factors[t] for t in range(horizon_years + 1)]
    pv_net = [net[t] * discount_factors[t] for t in range(horizon_years + 1)]

    total_cost = sum(costs)
    total_benefit = sum(benefits)
    pv_cost_sum = sum(pv_costs)
    pv_benefit_sum = sum(pv_benefits)
    npv = pv_benefit_sum - pv_cost_sum
    bcr = (pv_benefit_sum / pv_cost_sum) if pv_cost_sum > 0.0 else None

    return {
        "total_cost_undiscounted": _round2(total_cost),
        "total_benefit_undiscounted": _round2(total_benefit),
        "pv_cost": _round2(pv_cost_sum),
        "pv_benefit": _round2(pv_benefit_sum),
        "npv": _round2(npv),
        "bcr": _round2(bcr) if bcr is not None else None,
        "irr": _compute_irr(net),
        "payback_years": _compute_payback(net),
        "discounted_payback_years": _compute_payback(pv_net),
        "annual_net": [_round2(x) for x in net],
    }


def compute_tornado(
    items: List[Dict[str, Any]],
    horizon_years: int,
    discount_rate: float,
) -> List[Dict[str, Any]]:
    """One-at-a-time NPV swing per line item with `high > low`, sorted largest first."""
    df = [1.0 / ((1.0 + discount_rate) ** t) for t in range(horizon_years + 1)]
    multipliers: List[float] = []
    base_npv = 0.0
    for item in items:
        sign = 1.0 if str(item.get("direction") or "cost") == "benefit" else -1.0
        mult = sign * sum(df[yr] for yr in _active_years(item, horizon_years))
        multipliers.append(mult)
        base_npv += float(item["base"]) * mult

    rows: List[Dict[str, Any]] = []
    for item, mult in zip(items, multipliers):
        low = float(item["low"])
        high = float(item["high"])
        if high <= low:
            continue
        base = float(item["base"])
        npv_low = base_npv + (low - base) * mult
        npv_high = base_npv + (high - base) * mult
        rows.append({
            "item_id": str(item["id"]),
            "label": str(item["label"]),
            "direction": str(item.get("direction") or "cost"),
            "npv_at_low": _round2(npv_low),
            "npv_at_high": _round2(npv_high),
            "swing": _round2(abs(npv_high - npv_low)),
        })
    rows.sort(key=lambda r: r["swing"], reverse=True)
    return rows


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * pct
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def compute_monte_carlo(
    items: List[Dict[str, Any]],
    horizon_years: int,
    discount_rate: float,
    iterations: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Deterministic-seed triangular Monte-Carlo over item `[low, base, high]` bounds."""
    n = max(100, min(5000, int(iterations)))
    df = [1.0 / ((1.0 + discount_rate) ** t) for t in range(horizon_years + 1)]
    specs: List[Tuple[float, float, float, float]] = []
    const_npv = 0.0
    for item in items:
        sign = 1.0 if str(item.get("direction") or "cost") == "benefit" else -1.0
        mult = sign * sum(df[yr] for yr in _active_years(item, horizon_years))
        lo = float(item["low"])
        base = float(item["base"])
        hi = float(item["high"])
        if hi > lo:
            specs.append((lo, hi, base, mult))
        else:
            const_npv += base * mult

    rng = random.Random(int(seed))
    samples: List[float] = []
    positive = 0
    for _ in range(n):
        total = const_npv
        for lo, hi, mode, mult in specs:
            total += rng.triangular(lo, hi, mode) * mult
        samples.append(total)
        if total > 0.0:
            positive += 1

    samples.sort()
    mean_val = sum(samples) / len(samples)
    return {
        "iterations": n,
        "seed": int(seed),
        "mean_npv": _round2(mean_val),
        "p10_npv": _round2(_percentile(samples, 0.10)),
        "p50_npv": _round2(_percentile(samples, 0.50)),
        "p90_npv": _round2(_percentile(samples, 0.90)),
        "min_npv": _round2(samples[0]),
        "max_npv": _round2(samples[-1]),
        "prob_positive_npv": _round2((positive / len(samples)) * 100.0),
    }


def evaluate_cba_option(
    option: Dict[str, Any],
    horizon_years: int,
    discount_rate: float,
    mc_iterations: int = 2000,
    mc_seed: int = 42,
    vault: Optional[ResearchVault] = None,
) -> Dict[str, Any]:
    """Evaluate all scenarios, evidence coverage, Tornado, and Monte-Carlo for one option."""
    items = list(option.get("items") or [])
    base = _evaluate_schedule(items, horizon_years, discount_rate, "base")
    worst = _evaluate_schedule(items, horizon_years, discount_rate, "worst")
    best = _evaluate_schedule(items, horizon_years, discount_rate, "best")

    item_statuses: List[Dict[str, Any]] = []
    total_mag = 0.0
    verified_mag = 0.0
    attributed_mag = 0.0
    unverified_mag = 0.0
    for item in items:
        ev = classify_item_evidence(item, vault=vault)
        mag = float(item["base"]) * len(_active_years(item, horizon_years))
        total_mag += mag
        if ev["status"] == "verified_quote":
            verified_mag += mag
        elif ev["status"] in ("attributed_estimate", "claim_linked_unchecked"):
            attributed_mag += mag
        else:
            unverified_mag += mag
        item_statuses.append({
            **item,
            "evidence_status": ev["status"],
            "bad_claim_ids": ev["bad_claim_ids"],
            "undiscounted_base_total": _round2(mag),
        })

    if total_mag > 0.0:
        verified_share = _round2((verified_mag / total_mag) * 100.0)
        attributed_share = _round2((attributed_mag / total_mag) * 100.0)
        unverified_share = _round2((unverified_mag / total_mag) * 100.0)
    else:
        verified_share = 0.0
        attributed_share = 0.0
        unverified_share = 0.0

    return {
        "id": str(option["id"]),
        "label": str(option["label"]),
        "hypothesis_id": str(option.get("hypothesis_id") or ""),
        "scenarios": {"worst": worst, "base": base, "best": best},
        "evidence": {
            "total_base_volume": _round2(total_mag),
            "verified_share_pct": verified_share,
            "attributed_share_pct": attributed_share,
            "unverified_share_pct": unverified_share,
        },
        "items": item_statuses,
        "tornado": compute_tornado(items, horizon_years, discount_rate),
        "monte_carlo": compute_monte_carlo(items, horizon_years, discount_rate, mc_iterations, mc_seed),
    }


def _check_pareto_2d(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Mark Pareto-optimality on (base_npv, mcda_score) when MCDA scores are available."""
    comparable = [r for r in rows if r.get("mcda_score") is not None]
    for row in rows:
        row["pareto_optimal"] = None
    for b in comparable:
        dominated = any(
            a["option_id"] != b["option_id"]
            and a["base_npv"] >= b["base_npv"]
            and a["mcda_score"] >= b["mcda_score"]
            and (a["base_npv"] > b["base_npv"] or a["mcda_score"] > b["mcda_score"])
            for a in comparable
        )
        b["pareto_optimal"] = not dominated
    return rows


def compute_cba(
    case: Dict[str, Any],
    vault: Optional[ResearchVault] = None,
    mcda_matrices: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Evaluate a complete Cost-Benefit Analysis case with strict evidence checks."""
    horizon = max(1, min(30, int(case.get("horizon_years", 5))))
    rate = max(0.0, min(1.0, float(case.get("discount_rate", 0.08))))
    mc_iters = max(100, min(5000, int(case.get("mc_iterations", 2000))))
    mc_seed = int(case.get("mc_seed", 42))
    currency = str(case.get("currency") or "EUR").upper()

    evaluated: List[Dict[str, Any]] = [
        evaluate_cba_option(
            opt,
            horizon_years=horizon,
            discount_rate=rate,
            mc_iterations=mc_iters,
            mc_seed=mc_seed + idx,
            vault=vault,
        )
        for idx, opt in enumerate(case.get("options") or [])
    ]

    # Rank options by base NPV (descending) without mutating source order.
    ranking = sorted(evaluated, key=lambda o: o["scenarios"]["base"]["npv"], reverse=True)
    for rank_idx, opt in enumerate(ranking, start=1):
        opt["npv_rank"] = rank_idx
    winner_id = ranking[0]["id"] if ranking else None

    # Build deterministic findings.
    findings: List[Dict[str, Any]] = []
    non_mon = case.get("non_monetary") if isinstance(case.get("non_monetary"), dict) else {}
    linked_mcda_id = str(non_mon.get("linked_mcda_id") or "").strip()
    non_mon_notes = str(non_mon.get("notes") or "").strip()

    for opt in evaluated:
        oid = opt["id"]
        broken = [it for it in opt["items"] if it["evidence_status"] == "broken_claim_ref"]
        if broken:
            bad_refs = sorted({cid for it in broken for cid in it["bad_claim_ids"]})
            findings.append({
                "code": "CBA-UNVERIFIED-CLAIM-REF",
                "severity": "error",
                "option_id": oid,
                "message": f"Option '{opt['label']}' cites missing or unverified claim(s): {', '.join(bad_refs)}.",
            })
        unverified_items = [it for it in opt["items"] if it["evidence_status"] == "unverified"]
        if unverified_items:
            findings.append({
                "code": "CBA-UNVERIFIED-KEY-FIGURE",
                "severity": "warning",
                "option_id": oid,
                "message": f"Option '{opt['label']}' has {len(unverified_items)} unsourced monetary figure(s).",
            })
        if opt["evidence"]["total_base_volume"] > 0.0 and opt["evidence"]["verified_share_pct"] < 50.0:
            findings.append({
                "code": "CBA-MAJORITY-UNSOURCED",
                "severity": "warning",
                "option_id": oid,
                "message": (
                    f"Only {opt['evidence']['verified_share_pct']}% of '{opt['label']}' financial volume "
                    "is backed by verified quotes."
                ),
            })
        if opt["scenarios"]["base"]["npv"] > 0.0 and opt["scenarios"]["worst"]["npv"] < 0.0:
            findings.append({
                "code": "CBA-NEGATIVE-WORST-CASE",
                "severity": "warning",
                "option_id": oid,
                "message": (
                    f"{opt['label']}: positive in the normal case ({opt['scenarios']['base']['npv']:,.0f} {currency}), "
                    f"but a loss in the worst case ({opt['scenarios']['worst']['npv']:,.0f} {currency})."
                ),
            })

    if not linked_mcda_id and not non_mon_notes:
        findings.append({
            "code": "CBA-NO-NON-MONETARY-LINK",
            "severity": "info",
            "option_id": "",
            "message": "No non-monetary criteria (MCDA link or qualitative notes) are attached yet.",
        })

    # Optional monetary vs. non-monetary comparison table (never converts units!).
    mcda_match: Optional[Dict[str, Any]] = None
    if linked_mcda_id and mcda_matrices:
        mcda_match = next((m for m in mcda_matrices if m.get("id") == linked_mcda_id), None)

    mcda_ws_map: Dict[str, float] = {}
    mcda_topsis_map: Dict[str, float] = {}
    if mcda_match and isinstance(mcda_match.get("analysis"), dict):
        for r in (mcda_match["analysis"].get("weighted_sum") or {}).get("ranking") or []:
            mcda_ws_map[str(r["option_id"])] = float(r["weighted_score"])
        for r in (mcda_match["analysis"].get("topsis") or {}).get("ranking") or []:
            mcda_topsis_map[str(r["option_id"])] = float(r["closeness_coefficient"])

    monetary_vs_non_monetary: List[Dict[str, Any]] = []
    for opt in evaluated:
        oid = opt["id"]
        hid = opt["hypothesis_id"]
        score = mcda_ws_map.get(oid)
        if score is None and hid:
            score = mcda_ws_map.get(hid)
        topsis_val = mcda_topsis_map.get(oid)
        if topsis_val is None and hid:
            topsis_val = mcda_topsis_map.get(hid)
        monetary_vs_non_monetary.append({
            "option_id": oid,
            "label": opt["label"],
            "base_npv": opt["scenarios"]["base"]["npv"],
            "pv_cost": opt["scenarios"]["base"]["pv_cost"],
            "mcda_score": score,
            "topsis_score": topsis_val,
        })
    _check_pareto_2d(monetary_vs_non_monetary)

    if ranking:
        top = ranking[0]
        summary = (
            f"Highest base NPV: '{top['label']}' ({top['scenarios']['base']['npv']} {currency}, "
            f"worst–best {top['scenarios']['worst']['npv']} to {top['scenarios']['best']['npv']} {currency}, "
            f"{top['evidence']['verified_share_pct']}% backed by verified quotes)."
        )
    else:
        summary = "No options to evaluate."

    return {
        "currency": currency,
        "horizon_years": horizon,
        "discount_rate": rate,
        "winner_option_id": winner_id,
        "options": evaluated,
        "findings": findings,
        "monetary_vs_non_monetary": monetary_vs_non_monetary,
        "linked_mcda_title": str(mcda_match.get("title") or "") if mcda_match else "",
        "summary": summary,
    }
