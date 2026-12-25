"""Tier-1 Decision Triage (CT-B116) & Hybrid Decision Playbooks (CT-B118).

Pure-stdlib Python algorithms and plain-text Markdown persistence with zero
external dependencies and no AI calls.

- **CT-B116 (Tier-1 Triage):**
  1. 1-Way vs. 2-Way Door reversibility triage (routes low-stakes reversible
     choices away from heavy governance overhead).
  2. Satisficing & KO-Criteria filter (eliminates non-compliant options before
     weighted MCDA scoring).
  3. 10-10-10 / WRAP framing check (detects narrow framing and missing tripwires).
- **CT-B118 (Hybrid Decision Playbooks):**
  - Layer 2 (Pinned Gates): configurable mandatory method gates per project
    template/lens, inspired by Peacethinking's Dialog-Workflow Editor.
  - Layer 1 (Fact-Based Triggers): 9 transparent deterministic rules inspecting
    actual vault/model records (never opaque threshold scores).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..dms import parse_tlp
from ..models import TLPLevel, VerificationStatus
from ..utils import dump_frontmatter, parse_frontmatter

MAX_TITLE = 200
MAX_TEXT = 2000
_TRIAGE_ID_RE = re.compile(r"TRIAGE-\d{3,}")
VALID_TRIAGE_KINDS = frozenset({"door_triage", "ko_satisficing", "wrap_10_10_10"})


class TriageInputError(ValueError):
    """Raised when a Tier-1 triage payload fails validation."""


class PlaybookInputError(ValueError):
    """Raised when a Decision Playbook configuration is invalid."""


# Canonical 15-method catalog across Tiers 1–3 (aligned with docs/DECISION_METHOD_CATALOG.md)
RATIONAL_METHODS: Dict[str, Dict[str, Any]] = {
    "door_triage": {
        "id": "door_triage",
        "name": "1-Way vs. 2-Way Door Triage",
        "tier": 1,
        "effort": "2 min",
        "summary": "Classify reversibility and stakes before investing in heavy analysis.",
    },
    "ko_satisficing": {
        "id": "ko_satisficing",
        "name": "Satisficing & KO Criteria",
        "tier": 1,
        "effort": "5 min",
        "summary": "Eliminate non-compliant options against mandatory thresholds first.",
    },
    "wrap_10_10_10": {
        "id": "wrap_10_10_10",
        "name": "10-10-10 / WRAP Quick Frame",
        "tier": 1,
        "effort": "10 min",
        "summary": "Widen options, check reality, gain time distance, and set a tripwire.",
    },
    "optimal_stopping": {
        "id": "optimal_stopping",
        "name": "Optimal Stopping (37% Rule)",
        "tier": 1,
        "effort": "5 min",
        "summary": "Stop searching sequential candidates at the exact harmonic optimum.",
    },
    "quote_check": {
        "id": "quote_check",
        "name": "Verbatim Quote Verification",
        "tier": 2,
        "effort": "15 min",
        "summary": "Verify factual claims word-for-word against archived source pages.",
    },
    "ach_matrix": {
        "id": "ach_matrix",
        "name": "Competing Hypotheses (ACH)",
        "tier": 2,
        "effort": "30 min",
        "summary": "Compare at least two hypotheses where contradictions outweigh hits.",
    },
    "mcda_lock": {
        "id": "mcda_lock",
        "name": "MCDA / TOPSIS + Criteria Lock",
        "tier": 2,
        "effort": "30 min",
        "summary": "Score options and lock criteria weights with SHA-256 before judging.",
    },
    "cba_knr": {
        "id": "cba_knr",
        "name": "Evidence-Linked CBA / KNR",
        "tier": 2,
        "effort": "1–2 h",
        "summary": "Evaluate monetary NPV, IRR, TCO, worst-case, Tornado, and Monte-Carlo.",
    },
    "deep_uncertainty": {
        "id": "deep_uncertainty",
        "name": "Deep Uncertainty (Minimax Regret)",
        "tier": 2,
        "effort": "20 min",
        "summary": "Rank options under unknown probabilities (Wald, Savage, Laplace, Hurwicz).",
    },
    "bjr_governance": {
        "id": "bjr_governance",
        "name": "BJR Board Dossier & Debt Check",
        "tier": 2,
        "effort": "30 min",
        "summary": "Pass AT/DE BJR documentation checks, dissents, and decision-debt review.",
    },
    "principal_agent": {
        "id": "principal_agent",
        "name": "Principal-Agent & Veto Matrix",
        "tier": 3,
        "effort": "30 min",
        "summary": "Expose stakeholder incentive gaps and veto blockers early.",
    },
    "game_theory_bargaining": {
        "id": "game_theory_bargaining",
        "name": "Bargaining, 2x2 Games & Fair Division",
        "tier": 3,
        "effort": "1–2 h",
        "summary": "Model Nash/Kalai bargaining, BATNA/ZOPA, Shapley, and Adjusted Winner.",
    },
    "committee_voting": {
        "id": "committee_voting",
        "name": "Committee Voting (IRV / Condorcet)",
        "tier": 3,
        "effort": "15 min",
        "summary": "Detect Condorcet cycles and method divergence in group votes.",
    },
    "forecast_calibration": {
        "id": "forecast_calibration",
        "name": "Forecast Calibration (Brier / ECE)",
        "tier": 3,
        "effort": "10 min",
        "summary": "Log probabilistic predictions and track accuracy over time.",
    },
    "peacethinking_handoff": {
        "id": "peacethinking_handoff",
        "name": "Escalate to Peacethinking",
        "tier": 3,
        "effort": "1+ day",
        "summary": "Hand deadlocked high-conflict cases to Peacethinking for mediation.",
    },
}

PLAYBOOK_PRESETS: Dict[str, Dict[str, Any]] = {
    "quick_2way": {
        "id": "quick_2way",
        "name": "Quick 2-Way Door",
        "description": "Minimal overhead for reversible low-stakes choices.",
        "pinned_gates": ["door_triage", "wrap_10_10_10"],
    },
    "research": {
        "id": "research",
        "name": "Scientific Research",
        "description": "Core epistemic verification gates for research projects.",
        "pinned_gates": ["ach_matrix", "quote_check", "forecast_calibration"],
    },
    "investment_bjr": {
        "id": "investment_bjr",
        "name": "Investment & BJR (AT/DE)",
        "description": "Full fiduciary documentation for board-level investments.",
        "pinned_gates": [
            "door_triage",
            "ko_satisficing",
            "mcda_lock",
            "cba_knr",
            "principal_agent",
            "bjr_governance",
        ],
    },
    "procurement_bvergg": {
        "id": "procurement_bvergg",
        "name": "Procurement (BVergG 2026)",
        "description": "KO elimination, locked best-bidder matrix, quote proof, and audit dossier.",
        "pinned_gates": ["ko_satisficing", "mcda_lock", "quote_check", "bjr_governance"],
    },
    "strategy_org": {
        "id": "strategy_org",
        "name": "Strategy & Org Change",
        "description": "Strategic alternatives, incentive checks, group vote, and calibration.",
        "pinned_gates": ["door_triage", "mcda_lock", "principal_agent", "committee_voting", "forecast_calibration"],
    },
    "personal_decision": {
        "id": "personal_decision",
        "name": "Complex Personal Decision",
        "description": "Lightweight framing plus KO rules and a clear fallback check.",
        "pinned_gates": ["door_triage", "wrap_10_10_10", "ko_satisficing"],
    },
}


# ============================================================================
# Tier-1 Triage Evaluators (CT-B116)
# ============================================================================


def evaluate_door_triage(
    reversibility: str,
    stakes: str,
    time_pressure: str = "medium",
    notes: str = "",
) -> Dict[str, Any]:
    """Classify a decision using the 1-Way vs. 2-Way Door reversibility rule."""
    rev = str(reversibility or "").strip().lower()
    st = str(stakes or "").strip().lower()
    tp = str(time_pressure or "medium").strip().lower()
    if rev not in ("two_way", "one_way"):
        raise TriageInputError("Reversibility must be 'two_way' or 'one_way'.")
    if st not in ("low", "medium", "high"):
        raise TriageInputError("Stakes must be 'low', 'medium', or 'high'.")
    if tp not in ("low", "medium", "high"):
        tp = "medium"

    if rev == "two_way" and st == "low":
        tier = 1
        skip_heavy = True
        rec = ["door_triage", "wrap_10_10_10"]
        label = "Tier 1 — Fast reversible choice"
        guidance = "Reversible and low-stakes: decide quickly using 10-10-10 / WRAP and skip heavy CBA/BJR gates."
    elif rev == "one_way" and st == "high":
        tier = 3
        skip_heavy = False
        rec = ["ko_satisficing", "mcda_lock", "cba_knr", "principal_agent", "bjr_governance"]
        label = "Tier 3 — High-stakes irreversible choice"
        guidance = "Hard to reverse with high stakes: run KO rules, lock MCDA weights, verify CBA quotes, check vetoes, and complete BJR documentation."
    else:
        tier = 2
        skip_heavy = False
        rec = ["ko_satisficing", "mcda_lock", "quote_check"]
        label = "Tier 2 — Structured analysis"
        guidance = "Moderate stakes or partial reversibility: apply KO filtering, weighted comparison, and quote verification before committing."

    return {
        "reversibility": rev,
        "stakes": st,
        "time_pressure": tp,
        "recommended_tier": tier,
        "tier_label": label,
        "skip_heavy_models": skip_heavy,
        "recommended_methods": rec,
        "guidance": guidance,
        "notes": str(notes or "").strip(),
    }


def evaluate_ko_criteria(
    options: Sequence[Mapping[str, Any]],
    ko_rules: Sequence[Mapping[str, Any]],
    evaluations: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    """Filter options against mandatory boolean or numeric threshold KO rules."""
    if not options or not ko_rules:
        raise TriageInputError("KO filtering requires at least one option and one KO rule.")

    surviving: List[Dict[str, Any]] = []
    eliminated: List[Dict[str, Any]] = []

    for opt in options:
        oid = str(opt.get("id") or "")
        name = str(opt.get("name") or oid)
        vals = evaluations.get(oid, {})
        failed: List[Dict[str, Any]] = []

        for rule in ko_rules:
            rid = str(rule.get("id") or "")
            rlabel = str(rule.get("label") or rid)
            rtype = str(rule.get("type") or "boolean").lower()
            actual = vals.get(rid)
            if rtype == "min_threshold":
                threshold = float(rule.get("min_threshold", 0.0))
                try:
                    num = float(actual)
                    passed = num >= threshold
                except (TypeError, ValueError):
                    passed = False
                if not passed:
                    failed.append({"rule_id": rid, "label": rlabel, "expected": f">= {threshold:g}", "actual": actual})
            else:
                if isinstance(actual, str):
                    passed = actual.strip().lower() in ("true", "yes", "pass", "1", "ok")
                else:
                    passed = bool(actual)
                if not passed:
                    failed.append({"rule_id": rid, "label": rlabel, "expected": "pass", "actual": actual})

        entry = {"id": oid, "name": name, "failed_rules": failed}
        if failed:
            eliminated.append(entry)
        else:
            surviving.append(entry)

    all_eliminated = len(surviving) == 0
    if all_eliminated:
        summary = "All options failed at least one KO rule — widen your option set or re-check whether a KO rule is truly mandatory."
    else:
        summary = f"{len(surviving)} of {len(options)} option(s) pass all KO rules; {len(eliminated)} eliminated."

    return {
        "surviving_options": surviving,
        "eliminated_options": eliminated,
        "all_eliminated": all_eliminated,
        "summary": summary,
    }


def evaluate_wrap_10_10_10(
    options_count: int,
    ten_minutes: str,
    ten_months: str,
    ten_years: str,
    reality_test: str = "",
    tripwire: str = "",
) -> Dict[str, Any]:
    """Score a decision against Heath's WRAP and 10-10-10 framing checks."""
    cnt = max(0, int(options_count))
    t10m = str(ten_minutes or "").strip()
    t10mo = str(ten_months or "").strip()
    t10y = str(ten_years or "").strip()
    rt = str(reality_test or "").strip()
    tw = str(tripwire or "").strip()

    checks = {
        "widen_options": cnt >= 2,
        "reality_test": bool(rt),
        "attain_distance": bool(t10m and t10mo and t10y),
        "prepare_tripwire": bool(tw),
    }
    missing = [k for k, ok in checks.items() if not ok]
    score = sum(1 for ok in checks.values() if ok)
    narrow = cnt < 2

    if score == 4:
        summary = "All 4 WRAP / 10-10-10 checks are complete."
    elif narrow:
        summary = f"Narrow framing warning: only {cnt} option(s) considered. Add at least one genuine alternative ({score}/4 checks complete)."
    else:
        summary = f"{score}/4 WRAP checks complete. Missing: {', '.join(missing)}."

    return {
        "options_count": cnt,
        "checks": checks,
        "wrap_score": score,
        "max_score": 4,
        "narrow_framing_warning": narrow,
        "missing_checks": missing,
        "summary": summary,
    }


def evaluate_triage(kind: str, params: Mapping[str, Any]) -> Dict[str, Any]:
    """Dispatch Tier-1 triage evaluation by kind."""
    if kind == "door_triage":
        return evaluate_door_triage(
            str(params.get("reversibility") or ""),
            str(params.get("stakes") or ""),
            str(params.get("time_pressure") or "medium"),
            str(params.get("notes") or ""),
        )
    if kind == "ko_satisficing":
        return evaluate_ko_criteria(
            params.get("options") or [],
            params.get("ko_rules") or [],
            params.get("evaluations") or {},
        )
    if kind == "wrap_10_10_10":
        return evaluate_wrap_10_10_10(
            int(params.get("options_count", 0)),
            str(params.get("ten_minutes") or ""),
            str(params.get("ten_months") or ""),
            str(params.get("ten_years") or ""),
            str(params.get("reality_test") or ""),
            str(params.get("tripwire") or ""),
        )
    raise TriageInputError(f"Unsupported triage kind '{kind}'.")


# ============================================================================
# Plain-Text Persistence (TRIAGE-001.md & PLAYBOOK.md)
# ============================================================================


def triage_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "triage"


def playbook_path(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "playbooks" / "PLAYBOOK.md"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _next_triage_id(folder: Path) -> str:
    if not folder.exists():
        return "TRIAGE-001"
    nums = [
        int(m.group(1))
        for p in folder.glob("TRIAGE-*.md")
        if (m := re.fullmatch(r"TRIAGE-(\d+)", p.stem))
    ]
    return f"TRIAGE-{(max(nums) + 1) if nums else 1:03d}"


def _triage_path(space_dir: Path, triage_id: str) -> Path:
    if not _TRIAGE_ID_RE.fullmatch(triage_id or ""):
        raise KeyError(f"Unknown triage record '{triage_id}'.")
    return triage_dir(space_dir) / f"{triage_id}.md"


def _triage_body(meta: Dict[str, Any]) -> str:
    lines = [
        f"# {meta['id']}: {meta['title']}",
        "",
        f"Kind: `{meta['kind']}` · Privacy: `{meta['tlp']}`",
        "",
        "## Parameters (JSON)",
        "",
        "```json",
        json.dumps(meta.get("params") or {}, indent=2),
        "```",
        "",
    ]
    return "\n".join(lines)


def load_triages(space_dir: Path, for_export: bool = False) -> List[Dict[str, Any]]:
    folder = triage_dir(space_dir)
    if not folder.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("TRIAGE-*.md")):
        if not _TRIAGE_ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
            if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
                continue
            meta["tlp"] = tlp.value
            kind = str(meta.get("kind") or "door_triage")
            params = meta.get("params") if isinstance(meta.get("params"), dict) else {}
            meta["kind"] = kind
            meta["params"] = params
            try:
                meta["evaluation"] = evaluate_triage(kind, params)
            except Exception as exc:
                meta["evaluation"] = {"error": str(exc)}
            items.append(meta)
        except Exception:
            continue
    return items


def save_triage(space_dir: Path, payload: Dict[str, Any], researcher: str = "researcher") -> Dict[str, Any]:
    title = _clean(payload.get("title"), MAX_TITLE)
    if not title:
        raise TriageInputError("Give this triage check a title.")
    kind = _clean(payload.get("kind") or "door_triage", 32)
    if kind not in VALID_TRIAGE_KINDS:
        raise TriageInputError(f"Unsupported triage kind '{kind}'.")
    params = payload.get("params")
    if not isinstance(params, dict):
        raise TriageInputError("Triage parameters must be an object.")
    evaluation = evaluate_triage(kind, params)
    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    now = _now()
    actor = _clean(researcher, 120) or "researcher"
    folder = triage_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_triage_id(folder)
        meta: Dict[str, Any] = {
            "id": rec_id,
            "title": title,
            "kind": kind,
            "tlp": tlp,
            "created_at": now,
            "created_by": actor,
            "params": params,
        }
        path = _triage_path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _triage_body(meta)))
            return {**meta, "evaluation": evaluation}
        except FileExistsError:
            continue
    raise TriageInputError("Could not allocate a new triage ID.")


def delete_triage(space_dir: Path, triage_id: str) -> None:
    path = _triage_path(space_dir, triage_id)
    if not path.is_file():
        raise KeyError(f"Unknown triage record '{triage_id}'.")
    path.unlink()


def load_playbook_config(space_dir: Path, for_export: bool = False) -> Optional[Dict[str, Any]]:
    path = playbook_path(space_dir)
    if not path.is_file():
        return None
    try:
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
        if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
            return None
        meta["tlp"] = tlp.value
        gates = [str(g) for g in (meta.get("pinned_gates") or []) if str(g) in RATIONAL_METHODS]
        meta["pinned_gates"] = gates
        return meta
    except Exception:
        return None


def save_playbook_config(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str = "researcher",
) -> Dict[str, Any]:
    preset_id = _clean(payload.get("preset_id") or "custom", 40)
    raw_gates = payload.get("pinned_gates")
    if isinstance(raw_gates, list):
        gates: List[str] = []
        for g in raw_gates:
            gid = str(g).strip()
            if gid not in RATIONAL_METHODS:
                raise PlaybookInputError(f"Unknown method ID '{gid}'.")
            if gid not in gates:
                gates.append(gid)
    elif preset_id in PLAYBOOK_PRESETS:
        gates = list(PLAYBOOK_PRESETS[preset_id]["pinned_gates"])
    else:
        raise PlaybookInputError("Provide pinned_gates or a valid preset_id.")

    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    now = _now()
    actor = _clean(researcher, 120) or "researcher"
    meta: Dict[str, Any] = {
        "preset_id": preset_id,
        "pinned_gates": gates,
        "tlp": tlp,
        "updated_at": now,
        "updated_by": actor,
        "notes": _clean(payload.get("notes"), MAX_TEXT),
    }
    path = playbook_path(space_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(
        [
            f"# Decision Playbook ({preset_id})",
            "",
            f"Privacy: `{tlp}` · Pinned gates: {', '.join(gates) if gates else 'none'}",
            "",
        ]
    )
    path.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    return meta


# ============================================================================
# Hybrid Decision Playbook Evaluator (CT-B118)
# ============================================================================


def _default_preset_for_lens(lens: str) -> str:
    if lens == "business":
        return "investment_bjr"
    if lens == "personal":
        return "personal_decision"
    return "research"


def _gate_status(
    method_id: str,
    *,
    vault: Any,
    triage_list: Sequence[Mapping[str, Any]],
    mcda_list: Sequence[Mapping[str, Any]],
    cba_list: Sequence[Mapping[str, Any]],
    game_theory_list: Sequence[Mapping[str, Any]],
    voting_list: Sequence[Mapping[str, Any]],
    calibration_data: Optional[Mapping[str, Any]],
    governance_data: Optional[Mapping[str, Any]],
) -> Tuple[bool, str]:
    if method_id == "door_triage":
        ok = any(t.get("kind") == "door_triage" for t in triage_list)
        return ok, "Completed" if ok else "Run 1-Way vs. 2-Way Door triage"
    if method_id == "ko_satisficing":
        ok = any(t.get("kind") == "ko_satisficing" for t in triage_list)
        return ok, "Completed" if ok else "Filter options with KO rules"
    if method_id == "wrap_10_10_10":
        ok = any(t.get("kind") == "wrap_10_10_10" for t in triage_list)
        return ok, "Completed" if ok else "Complete 10-10-10 / WRAP framing"
    if method_id == "optimal_stopping":
        ok = any(g.get("kind") == "optimal_stopping" for g in game_theory_list)
        return ok, "Completed" if ok else "Set optimal stopping rule"
    if method_id == "quote_check":
        claims = list(getattr(vault, "claims", {}).values()) if vault is not None else []
        verified = sum(
            1 for c in claims if getattr(c, "verification", None) is not None and c.verification.status == VerificationStatus.VERIFIED
        )
        ok = bool(claims) and verified == len(claims)
        return ok, f"{verified}/{len(claims)} verified" if claims else "No claims yet"
    if method_id == "ach_matrix":
        hyps = len(getattr(vault, "hypotheses", {})) if vault is not None else 0
        return hyps >= 2, f"{hyps} hypotheses"
    if method_id == "mcda_lock":
        locked = sum(1 for m in mcda_list if bool((m.get("criteria_lock") or {}).get("locked") or m.get("locked")))
        return locked > 0, f"{locked} locked" if mcda_list else "No MCDA matrix yet"
    if method_id == "cba_knr":
        ok = len(cba_list) > 0
        return ok, f"{len(cba_list)} saved" if ok else "Add a cost-benefit analysis"
    if method_id == "deep_uncertainty":
        ok = any(g.get("kind") == "deep_uncertainty" for g in game_theory_list)
        return ok, "Completed" if ok else "Run Minimax Regret check"
    if method_id == "bjr_governance":
        bjr = (governance_data or {}).get("bjr") or {}
        ok = bool(bjr.get("ready"))
        return ok, f"BJR {bjr.get('passed_count', 0)}/{bjr.get('total_checks', 7)}"
    if method_id == "principal_agent":
        ok = any(g.get("kind") == "principal_agent" for g in game_theory_list)
        return ok, "Completed" if ok else "Check stakeholder incentives"
    if method_id == "game_theory_bargaining":
        ok = any(g.get("kind") in ("bargaining", "strategic_2x2", "fair_division") for g in game_theory_list)
        return ok, "Completed" if ok else "No bargaining/2x2 analysis yet"
    if method_id == "committee_voting":
        ok = len(voting_list) > 0
        return ok, f"{len(voting_list)} vote(s)" if ok else "No committee vote yet"
    if method_id == "forecast_calibration":
        cal = calibration_data or {}
        total = int(cal.get("open_count", 0)) + int(cal.get("resolved_count", 0))
        return total > 0, f"{total} forecast(s)" if total else "Track at least one forecast"
    return False, "Optional escalation when deadlocked"


def evaluate_decision_playbook(
    vault: Any,
    *,
    lens: str = "research",
    triage_list: Sequence[Mapping[str, Any]] = (),
    playbook_config: Optional[Mapping[str, Any]] = None,
    mcda_list: Sequence[Mapping[str, Any]] = (),
    cba_list: Sequence[Mapping[str, Any]] = (),
    game_theory_list: Sequence[Mapping[str, Any]] = (),
    voting_list: Sequence[Mapping[str, Any]] = (),
    calibration_data: Optional[Mapping[str, Any]] = None,
    governance_data: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Combine Layer-2 pinned workflow gates with Layer-1 deterministic fact triggers."""
    custom_pinned = playbook_config is not None
    preset_id = str((playbook_config or {}).get("preset_id") or _default_preset_for_lens(lens))
    if playbook_config is not None:
        pinned_ids = [str(g) for g in (playbook_config.get("pinned_gates") or []) if str(g) in RATIONAL_METHODS]
        tlp = str(playbook_config.get("tlp") or "TLP:RED")
    else:
        pinned_ids = list(PLAYBOOK_PRESETS.get(preset_id, PLAYBOOK_PRESETS["research"])["pinned_gates"])
        tlp = "TLP:RED"

    pinned_gates = []
    for mid in pinned_ids:
        meta = RATIONAL_METHODS[mid]
        done, detail = _gate_status(
            mid,
            vault=vault,
            triage_list=triage_list,
            mcda_list=mcda_list,
            cba_list=cba_list,
            game_theory_list=game_theory_list,
            voting_list=voting_list,
            calibration_data=calibration_data,
            governance_data=governance_data,
        )
        pinned_gates.append(
            {
                "method_id": mid,
                "name": meta["name"],
                "tier": meta["tier"],
                "effort": meta["effort"],
                "status": "done" if done else "pending",
                "detail": detail,
            }
        )

    pinned_set = set(pinned_ids)
    triggers: List[Dict[str, Any]] = []

    def add_trigger(code: str, method_id: str, reason: str) -> None:
        meta = RATIONAL_METHODS[method_id]
        triggers.append(
            {
                "code": code,
                "method_id": method_id,
                "method_name": meta["name"],
                "tier": meta["tier"],
                "reason": reason,
                "already_pinned": method_id in pinned_set,
            }
        )

    # Layer 1 — 9 transparent deterministic fact-based triggers
    has_2way_low = any(
        t.get("kind") == "door_triage" and (t.get("evaluation") or {}).get("skip_heavy_models")
        for t in triage_list
    )
    if has_2way_low:
        add_trigger("TRIG-2WAY-FAST", "wrap_10_10_10", "A 2-Way Door / low-stakes triage recommends fast framing over heavy models.")

    has_1way_high = any(
        t.get("kind") == "door_triage" and (t.get("evaluation") or {}).get("recommended_tier") == 3
        for t in triage_list
    )
    if has_1way_high:
        add_trigger("TRIG-1WAY-GATE", "bjr_governance", "A 1-Way Door / high-stakes triage calls for full Tier-3 documentation.")

    narrow_wrap = any(
        t.get("kind") == "wrap_10_10_10" and (t.get("evaluation") or {}).get("narrow_framing_warning")
        for t in triage_list
    )
    hyp_count = len(getattr(vault, "hypotheses", {})) if vault is not None else 0
    if narrow_wrap or hyp_count == 1:
        add_trigger("TRIG-NARROW-FRAME", "wrap_10_10_10", "Fewer than 2 alternatives are currently framed; add a real competing option.")

    has_ko = any(t.get("kind") == "ko_satisficing" for t in triage_list)
    if not has_ko and any(len(m.get("options") or []) >= 4 for m in mcda_list):
        add_trigger("TRIG-KO-FILTER", "ko_satisficing", "An MCDA matrix has 4+ options — eliminate non-compliant ones with KO rules first.")

    if any(not ((m.get("criteria_lock") or {}).get("locked") or m.get("locked")) for m in mcda_list):
        add_trigger("TRIG-UNLOCKED-MCDA", "mcda_lock", "At least one MCDA matrix has unlocked criteria weights.")

    if any(
        any(f.get("code") in ("CBA-UNVERIFIED-CLAIM-REF", "CBA-UNVERIFIED-KEY-FIGURE", "CBA-MAJORITY-UNSOURCED") for f in (c.get("findings") or []))
        for c in cba_list
    ):
        add_trigger("TRIG-UNVERIFIED-CBA", "quote_check", "A CBA analysis contains unsourced or unverified figures.")

    if any(
        g.get("kind") == "principal_agent"
        and ((g.get("evaluation") or {}).get("implementation_risk") == "high" or (g.get("evaluation") or {}).get("veto_risks"))
        for g in game_theory_list
    ):
        add_trigger("TRIG-HIGH-VETO-RISK", "peacethinking_handoff", "High veto risk detected in stakeholder incentives — consider mediation via Peacethinking if deadlocked.")

    if any(
        any(f.get("code") in ("VOTE-CONDORCET-CYCLE", "VOTE-METHOD-DIVERGENCE") for f in ((v.get("evaluation") or {}).get("findings") or []))
        for v in voting_list
    ):
        add_trigger("TRIG-VOTE-PARADOX", "committee_voting", "A committee vote flagged a Condorcet cycle or IRV/Condorcet divergence.")

    cal_total = int((calibration_data or {}).get("open_count", 0)) + int((calibration_data or {}).get("resolved_count", 0))
    if cal_total == 0 and (mcda_list or cba_list):
        add_trigger("TRIG-NO-FORECAST", "forecast_calibration", "Active decision models exist with zero tracked probability forecasts yet.")

    pinned_done = sum(1 for g in pinned_gates if g["status"] == "done")
    return {
        "preset_id": preset_id,
        "custom_pinned": custom_pinned,
        "tlp": tlp,
        "pinned_gates": pinned_gates,
        "pinned_done": pinned_done,
        "pinned_total": len(pinned_gates),
        "triggered_recommendations": triggers,
        "triage_count": len(triage_list),
        "presets": list(PLAYBOOK_PRESETS.values()),
        "catalog": list(RATIONAL_METHODS.values()),
    }
