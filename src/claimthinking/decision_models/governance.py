"""Board governance, BJR completeness linter, Decision Debt & Dissenting Opinions (CT-B106, CT-B107).

Plain-text persistence under `<space_dir>/reviews/governance/`:
- `debt/DEBT-001.md`: Open decisions with owner, due date, weekly delay cost, and
  permanent deferral log (mandatory written reason per deferral).
- `dissents/DIS-001.md`: Tamper-evident dissenting opinions carrying an immutable
  `objection_sha256`. Overriding a documented objection requires a written
  `override_reason` while preserving the original text and hash intact.

Privacy: missing or invalid TLP labels default to `TLP:RED` (CT-B102). Static exports
(`for_export=True`) omit debt items, dissenting opinions, and board dossiers.

Legal note: supports structured documentation aligned with AT § 84 Abs. 1a AktG /
§ 25 Abs. 1a GmbHG and DE § 93 Abs. 1 S. 2 AktG. Does not constitute legal advice.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import places
from ..dms import parse_tlp
from ..graph import ResearchVault
from ..i18n import get_ui_pack, normalize_lang
from ..models import TLPLevel, VerificationStatus
from ..privacy import strictest_tlp
from ..utils import dump_frontmatter, parse_frontmatter

BJR_DISCLAIMER = (
    "Supports structured documentation under AT § 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG "
    "and DE § 93 Abs. 1 S. 2 AktG. Does not constitute legal advice."
)
MAX_TITLE = 300
MAX_TEXT = 3000
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID_RE = {
    "debt": re.compile(r"DEBT-\d{3,}"),
    "dissent": re.compile(r"DIS-\d{3,}"),
}
_PREFIX = {"debt": "DEBT", "dissent": "DIS"}
_FOLDER = {"debt": "debt", "dissent": "dissents"}


class GovernanceInputError(ValueError):
    """Raised when a governance record or state transition violates rules."""


def governance_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "governance"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _parse_date(raw: Any, field_name: str = "Due date") -> str:
    text = _clean(raw, 20)
    if not _DATE_RE.fullmatch(text):
        raise GovernanceInputError(f"{field_name} must be in YYYY-MM-DD format.")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise GovernanceInputError(f"{field_name} is not a valid calendar date.") from exc
    return text


def _path(space_dir: Path, kind: str, rec_id: str) -> Path:
    if not _ID_RE[kind].fullmatch(rec_id or ""):
        raise KeyError(f"Unknown {kind} '{rec_id}'.")
    return governance_dir(space_dir) / _FOLDER[kind] / f"{rec_id}.md"


def _next_id(space_dir: Path, kind: str) -> str:
    folder = governance_dir(space_dir) / _FOLDER[kind]
    prefix = _PREFIX[kind]
    if not folder.exists():
        return f"{prefix}-001"
    nums = [
        int(m.group(1))
        for p in folder.glob(f"{prefix}-*.md")
        if (m := re.fullmatch(rf"{prefix}-(\d+)", p.stem))
    ]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def _write(space_dir: Path, kind: str, meta: Dict[str, Any], body: str) -> None:
    path = _path(space_dir, kind, meta["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    tmp.replace(path)


def _create(space_dir: Path, kind: str, meta: Dict[str, Any], body: str) -> Dict[str, Any]:
    folder = governance_dir(space_dir) / _FOLDER[kind]
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(space_dir, kind)
        path = _path(space_dir, kind, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                full = {"id": rec_id, **{k: v for k, v in meta.items() if k != "id"}}
                fh.write(dump_frontmatter(full, body))
            return full
        except FileExistsError:
            continue
    raise GovernanceInputError(f"Could not allocate a new {kind} ID.")


def _read_raw(space_dir: Path, kind: str, rec_id: str) -> Dict[str, Any]:
    path = _path(space_dir, kind, rec_id)
    if not path.is_file():
        raise KeyError(f"Unknown {kind} '{rec_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    meta.setdefault("id", rec_id)
    return meta


def _load_all(space_dir: Path, kind: str) -> List[Dict[str, Any]]:
    folder = governance_dir(space_dir) / _FOLDER[kind]
    if not folder.exists():
        return []
    out: List[Dict[str, Any]] = []
    for path in sorted(folder.glob(f"{_PREFIX[kind]}-*.md")):
        if not _ID_RE[kind].fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            out.append(meta)
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------
# CT-B107: Decision Debt & "Under-the-Rug" Tracker
# ---------------------------------------------------------------------------

def _enrich_debt(meta: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
    ref_day = today or _today_utc()
    out = dict(meta)
    out["tlp"] = parse_tlp(out.get("tlp"), default=TLPLevel.RED).value
    status = str(out.get("status") or "open")
    out["status"] = status
    due_str = str(out.get("due_date") or "")
    weekly_cost = float(out.get("weekly_delay_cost") or 0.0)
    out["weekly_delay_cost"] = round(max(0.0, weekly_cost), 2)
    out["currency"] = str(out.get("currency") or "EUR").upper()
    history = list(out.get("deferral_history") or [])
    out["deferral_history"] = history
    out["deferral_count"] = len(history)

    days_overdue = 0
    if status != "decided" and _DATE_RE.fullmatch(due_str):
        try:
            due = date.fromisoformat(due_str)
            days_overdue = max(0, (ref_day - due).days)
        except ValueError:
            days_overdue = 0
    out["days_overdue"] = days_overdue
    out["is_overdue"] = days_overdue > 0
    out["estimated_delay_cost"] = round((days_overdue / 7.0) * out["weekly_delay_cost"], 2)
    return out


def save_decision_debt(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str,
    vault: Optional[ResearchVault] = None,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    question = _clean(payload.get("question"), MAX_TITLE)
    if not question:
        raise GovernanceInputError("State the open decision question.")
    owner = _clean(payload.get("owner") or researcher, 120) or "owner"
    due_date = _parse_date(payload.get("due_date"), "Due date")
    status = str(payload.get("status") or "open").lower()
    if status not in ("open", "deferred", "decided"):
        raise GovernanceInputError("Status must be 'open', 'deferred', or 'decided'.")
    try:
        weekly_cost = float(payload.get("weekly_delay_cost") or 0.0)
    except (TypeError, ValueError) as exc:
        raise GovernanceInputError("Weekly delay cost must be a number.") from exc
    if not math.isfinite(weekly_cost) or weekly_cost < 0.0:
        raise GovernanceInputError("Weekly delay cost must be zero or positive.")

    currency = _clean(payload.get("currency") or "EUR", 8).upper() or "EUR"
    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    now = _now_iso()
    actor = _clean(researcher, 120) or "researcher"
    existing_id = _clean(payload.get("id"), 40)

    if existing_id:
        old = _read_raw(space_dir, "debt", existing_id)
        meta: Dict[str, Any] = {
            **old,
            "id": existing_id,
            "question": question,
            "owner": owner,
            "due_date": due_date,
            "status": status,
            "weekly_delay_cost": round(weekly_cost, 2),
            "currency": currency,
            "tlp": tlp,
            "linked_mcda_id": _clean(payload.get("linked_mcda_id"), 64),
            "linked_cba_id": _clean(payload.get("linked_cba_id"), 64),
            "linked_decision_id": _clean(payload.get("linked_decision_id"), 64),
            "updated_at": now,
            "updated_by": actor,
            "deferral_history": list(old.get("deferral_history") or []),
        }
        _write(space_dir, "debt", meta, f"Open decision: {question}\n")
        return _enrich_debt(meta, today=today)

    meta = {
        "question": question,
        "owner": owner,
        "due_date": due_date,
        "status": status,
        "weekly_delay_cost": round(weekly_cost, 2),
        "currency": currency,
        "tlp": tlp,
        "linked_mcda_id": _clean(payload.get("linked_mcda_id"), 64),
        "linked_cba_id": _clean(payload.get("linked_cba_id"), 64),
        "linked_decision_id": _clean(payload.get("linked_decision_id"), 64),
        "created_at": now,
        "created_by": actor,
        "updated_at": now,
        "updated_by": actor,
        "deferral_history": [],
    }
    created = _create(space_dir, "debt", meta, f"Open decision: {question}\n")
    return _enrich_debt(created, today=today)


def defer_decision_debt(
    space_dir: Path,
    debt_id: str,
    new_due_date: str,
    reason: str,
    researcher: str,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    clean_reason = _clean(reason, MAX_TEXT)
    if not clean_reason:
        raise GovernanceInputError("Deferring a decision requires a recorded reason.")
    parsed_new_due = _parse_date(new_due_date, "New due date")
    old = _read_raw(space_dir, "debt", debt_id)
    now = _now_iso()
    actor = _clean(researcher, 120) or "researcher"
    history = list(old.get("deferral_history") or [])
    history.append({
        "deferred_at": now,
        "deferred_by": actor,
        "previous_due_date": str(old.get("due_date") or ""),
        "new_due_date": parsed_new_due,
        "reason": clean_reason,
    })
    old["due_date"] = parsed_new_due
    old["status"] = "deferred"
    old["deferral_history"] = history
    old["updated_at"] = now
    old["updated_by"] = actor
    _write(space_dir, "debt", old, f"Open decision: {old.get('question', '')}\n")
    return _enrich_debt(old, today=today)


def delete_decision_debt(space_dir: Path, debt_id: str) -> None:
    path = _path(space_dir, "debt", debt_id)
    if not path.is_file():
        raise KeyError(f"Unknown debt '{debt_id}'.")
    path.unlink()


# ---------------------------------------------------------------------------
# CT-B106: Tamper-Evident Dissenting Opinions (§ 84 Abs. 2 AktG)
# ---------------------------------------------------------------------------

def _dissent_canonical_hash(meta: Dict[str, Any]) -> str:
    payload = {
        "author": str(meta.get("author") or ""),
        "target_id": str(meta.get("target_id") or ""),
        "summary": str(meta.get("summary") or ""),
        "rationale": str(meta.get("rationale") or ""),
        "claim_ids": sorted(str(c) for c in (meta.get("claim_ids") or [])),
        "recorded_at": str(meta.get("recorded_at") or ""),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def verify_dissent_integrity(dissent: Dict[str, Any]) -> bool:
    stored = str(dissent.get("objection_sha256") or "")
    if not stored:
        return False
    return stored == _dissent_canonical_hash(dissent)


def _enrich_dissent(meta: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(meta)
    out["tlp"] = parse_tlp(out.get("tlp"), default=TLPLevel.RED).value
    out["integrity_ok"] = verify_dissent_integrity(out)
    out["resolution"] = dict(out.get("resolution") or {})
    return out


def record_dissent(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str,
    vault: Optional[ResearchVault] = None,
) -> Dict[str, Any]:
    summary = _clean(payload.get("summary"), MAX_TITLE)
    if not summary:
        raise GovernanceInputError("Write a short summary of the objection.")
    author = _clean(payload.get("author") or researcher, 120) or "objector"
    role = _clean(payload.get("role"), 120)
    target_id = _clean(payload.get("target_id"), 64)
    rationale = _clean(payload.get("rationale"), MAX_TEXT)

    raw_claims = payload.get("claim_ids") or []
    if isinstance(raw_claims, str):
        raw_claims = [x.strip() for x in raw_claims.split(",") if x.strip()]
    claim_ids = [_clean(x, 64) for x in raw_claims if _clean(x, 64)][:20] if isinstance(raw_claims, list) else []

    levels: List[TLPLevel] = [parse_tlp(payload.get("tlp"), default=TLPLevel.RED)]
    if vault is not None:
        if target_id and target_id in vault.hypotheses:
            levels.append(vault.hypotheses[target_id].tlp)
        for cid in claim_ids:
            if cid in vault.claims:
                levels.append(vault.claims[cid].tlp)

    now = _now_iso()
    meta: Dict[str, Any] = {
        "author": author,
        "role": role,
        "target_id": target_id,
        "summary": summary,
        "rationale": rationale,
        "claim_ids": claim_ids,
        "tlp": strictest_tlp(levels).value,
        "recorded_at": now,
        "recorded_by": _clean(researcher, 120) or author,
        "status": "open",
        "resolution": {},
    }
    meta["objection_sha256"] = _dissent_canonical_hash(meta)
    created = _create(space_dir, "dissent", meta, f"Dissenting opinion by {author}: {summary}\n")
    return _enrich_dissent(created)


def resolve_dissent(
    space_dir: Path,
    dissent_id: str,
    action: str,
    reason: str,
    researcher: str,
) -> Dict[str, Any]:
    act = str(action or "").lower().strip()
    if act not in ("addressed", "overridden"):
        raise GovernanceInputError("Action must be 'addressed' or 'overridden'.")
    clean_reason = _clean(reason, MAX_TEXT)
    if act == "overridden" and not clean_reason:
        raise GovernanceInputError("Overriding a documented objection requires a written override_reason.")
    old = _read_raw(space_dir, "dissent", dissent_id)
    now = _now_iso()
    actor = _clean(researcher, 120) or "decision-maker"
    old["status"] = act
    old["resolution"] = {
        "action": act,
        "override_reason": clean_reason,
        "decided_by": actor,
        "decided_at": now,
    }
    _write(space_dir, "dissent", old, f"Dissenting opinion by {old.get('author', '')}: {old.get('summary', '')}\n")
    return _enrich_dissent(old)


# ---------------------------------------------------------------------------
# BJR Completeness Linter & EU AI Act Art. 50 Provenance
# ---------------------------------------------------------------------------

def evaluate_bjr_readiness(
    vault: ResearchVault,
    reviews_data: Optional[Dict[str, Any]] = None,
    mcda_list: Optional[List[Dict[str, Any]]] = None,
    cba_list: Optional[List[Dict[str, Any]]] = None,
    dissents: Optional[List[Dict[str, Any]]] = None,
    debt_items: Optional[List[Dict[str, Any]]] = None,
    decision: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministic Business Judgment Rule documentation checklist (AT/DE)."""
    reviews_data = reviews_data or {}
    mcda_list = mcda_list or []
    cba_list = cba_list or []
    dissents = dissents or []
    debt_items = debt_items or []
    decisions = list(reviews_data.get("decisions") or [])
    active_dec = decision if decision is not None else (decisions[-1] if decisions else None)

    checks: List[Dict[str, Any]] = []

    # 1. Alternatives considered
    has_alts = (
        len(vault.hypotheses) >= 2
        or any(len(m.get("options") or []) >= 2 for m in mcda_list)
        or any(len(c.get("options") or []) >= 2 for c in cba_list)
    )
    checks.append({
        "code": "BJR-ALTERNATIVES",
        "label": "Alternatives compared",
        "passed": has_alts,
        "severity": "error",
        "detail": (
            "At least two options or competing hypotheses are documented."
            if has_alts else
            "Add at least two hypotheses or MCDA/CBA options to document alternative paths."
        ),
    })

    # 2. Counter-evidence / falsification checked
    has_counter = (
        any(h.counter_evidence_checked and bool(h.falsification_criterion.strip()) for h in vault.hypotheses.values())
        or (not vault.hypotheses and bool(cba_list))
    )
    checks.append({
        "code": "BJR-COUNTER-EVIDENCE",
        "label": "Counter-evidence & falsification checked",
        "passed": has_counter,
        "severity": "warning",
        "detail": (
            "At least one hypothesis has a falsification criterion and counter-evidence check."
            if has_counter else
            "Define falsification conditions and check counter-evidence before deciding."
        ),
    })

    # 3. Verified key figures / quotes
    cba_broken = any(
        f.get("code") == "CBA-UNVERIFIED-CLAIM-REF"
        for c in cba_list
        for f in ((c.get("analysis") or {}).get("findings") or [])
    )
    cba_unsourced = any(
        f.get("code") == "CBA-MAJORITY-UNSOURCED"
        for c in cba_list
        for f in ((c.get("analysis") or {}).get("findings") or [])
    )
    unverified_linked_claims = sum(
        1 for c in vault.claims.values()
        if (c.supports or c.contradicts) and (c.verification is None or c.verification.status != VerificationStatus.VERIFIED)
    )
    if cba_broken:
        checks.append({
            "code": "BJR-VERIFIED-FIGURES",
            "label": "Key figures & quotes verified",
            "passed": False,
            "severity": "error",
            "detail": "One or more CBA figures cite missing or unverified quotes.",
        })
    elif cba_unsourced or unverified_linked_claims > 0:
        checks.append({
            "code": "BJR-VERIFIED-FIGURES",
            "label": "Key figures & quotes verified",
            "passed": False,
            "severity": "warning",
            "detail": (
                "Majority of a CBA option lacks verified quotes."
                if cba_unsourced else
                f"{unverified_linked_claims} linked quote(s) are not verified word for word."
            ),
        })
    else:
        checks.append({
            "code": "BJR-VERIFIED-FIGURES",
            "label": "Key figures & quotes verified",
            "passed": True,
            "severity": "error",
            "detail": "No broken or majority-unsourced financial figures or linked quotes detected.",
        })

    # 4. Worst-case / risk review
    has_risks = bool(cba_list) or bool(active_dec and str(active_dec.get("open_risks") or "").strip())
    checks.append({
        "code": "BJR-WORST-CASE-RISKS",
        "label": "Worst-case & open risks recorded",
        "passed": has_risks,
        "severity": "warning",
        "detail": (
            "Worst-case scenarios or open risks are documented."
            if has_risks else
            "Add a CBA (worst-case NPV) or record open risks on the decision."
        ),
    })

    # 5. Conflict-of-interest declaration
    coi_ok = bool(active_dec and active_dec.get("conflict_of_interest_declared"))
    checks.append({
        "code": "BJR-CONFLICT-OF-INTEREST",
        "label": "Conflict-of-interest declaration",
        "passed": coi_ok,
        "severity": "warning",
        "detail": (
            "Explicit conflict-of-interest declaration recorded on the decision."
            if coi_ok else
            "Record a conflict-of-interest declaration when saving the decision."
        ),
    })

    # 6. Dissenting opinions resolved or formally overridden
    open_dissents = [d for d in dissents if d.get("status") == "open"]
    checks.append({
        "code": "BJR-OPEN-DISSENTS",
        "label": "Dissenting opinions answered",
        "passed": len(open_dissents) == 0,
        "severity": "error",
        "detail": (
            "No unanswered dissenting opinions."
            if not open_dissents else
            f"{len(open_dissents)} documented objection(s) still await resolution or an override reason."
        ),
    })

    # 7. Overdue decision debt
    overdue = [d for d in debt_items if d.get("is_overdue")]
    checks.append({
        "code": "BJR-OVERDUE-DEBT",
        "label": "No overdue open decisions",
        "passed": len(overdue) == 0,
        "severity": "warning",
        "detail": (
            "No open decisions are past their due date."
            if not overdue else
            f"{len(overdue)} open decision(s) are overdue."
        ),
    })

    post_lock_mcda = [m["id"] for m in mcda_list if m.get("post_lock_changes")]
    info_notes: List[Dict[str, str]] = []
    if post_lock_mcda:
        info_notes.append({
            "code": "BJR-POST-LOCK-WEIGHT-EDIT",
            "message": f"MCDA weights were changed after lock (with recorded reason) in: {', '.join(post_lock_mcda)}.",
        })

    passed = sum(1 for c in checks if c["passed"])
    errors = sum(1 for c in checks if not c["passed"] and c["severity"] == "error")
    warnings = sum(1 for c in checks if not c["passed"] and c["severity"] == "warning")

    return {
        "passed_count": passed,
        "total_checks": len(checks),
        "ready": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "info_notes": info_notes,
        "disclaimer": BJR_DISCLAIMER,
    }


def build_ai_provenance_block(
    vault: ResearchVault,
    reviews_data: Optional[Dict[str, Any]] = None,
    vault_dir: Optional[Path] = None,
    space_id: str = "default",
) -> Dict[str, Any]:
    """Build EU AI Act Art. 50 provenance metadata block."""
    reviews_data = reviews_data or {}
    challenges = list(reviews_data.get("challenges") or [])
    models_used = sorted({str(c.get("model") or "").strip() for c in challenges if str(c.get("model") or "").strip()})
    verified_quotes = sum(
        1 for c in vault.claims.values()
        if c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
    )
    place_label = "This computer (local)"
    if vault_dir is not None:
        try:
            route = places.current_route(vault_dir, space_id)
            place_label = f"{route.place.label} ({route.place.kind})"
        except Exception:
            place_label = "Unknown (check Settings)"
    return {
        "standard": "EU AI Act Art. 50 (in force since 2026-08-02)",
        "processing_place": place_label,
        "verified_quote_count": verified_quotes,
        "total_quote_count": len(vault.claims),
        "ai_challenge_count": len(challenges),
        "models_used": models_used,
        "human_oversight_statement": (
            "All quoted evidence is verified deterministically against archived source pages by code. "
            "AI outputs are stored separately as synthesis and never counted as evidence."
        ),
        "generated_at": _now_iso(),
    }


def load_governance_payload(
    space_dir: Path,
    vault: ResearchVault,
    reviews_data: Optional[Dict[str, Any]] = None,
    mcda_list: Optional[List[Dict[str, Any]]] = None,
    cba_list: Optional[List[Dict[str, Any]]] = None,
    vault_dir: Optional[Path] = None,
    space_id: str = "default",
    for_export: bool = False,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    if for_export:
        return {"local_only": True, "debt": [], "dissents": [], "bjr": None, "ai_provenance": None}
    debt = [_enrich_debt(d, today=today) for d in _load_all(space_dir, "debt")]
    dissents = [_enrich_dissent(d) for d in _load_all(space_dir, "dissent")]
    bjr = evaluate_bjr_readiness(
        vault=vault,
        reviews_data=reviews_data,
        mcda_list=mcda_list,
        cba_list=cba_list,
        dissents=dissents,
        debt_items=debt,
    )
    ai_prov = build_ai_provenance_block(vault, reviews_data=reviews_data, vault_dir=vault_dir, space_id=space_id)
    return {
        "local_only": False,
        "debt": debt,
        "dissents": dissents,
        "bjr": bjr,
        "ai_provenance": ai_prov,
    }


# ---------------------------------------------------------------------------
# 1-Click Self-Contained Board Decision Dossier HTML Export
# ---------------------------------------------------------------------------

def render_board_dossier_html(
    space_name: str,
    vault: ResearchVault,
    reviews_data: Optional[Dict[str, Any]] = None,
    mcda_list: Optional[List[Dict[str, Any]]] = None,
    cba_list: Optional[List[Dict[str, Any]]] = None,
    dissents: Optional[List[Dict[str, Any]]] = None,
    debt_items: Optional[List[Dict[str, Any]]] = None,
    decision_id: str = "",
    vault_dir: Optional[Path] = None,
    space_id: str = "default",
    lang: str = "en",
) -> Tuple[str, str]:
    """Render a zero-external-request, print-ready Board Decision Dossier HTML + SHA-256."""
    eff_lang = normalize_lang(lang)
    tr = get_ui_pack(eff_lang)["dossier"]
    reviews_data = reviews_data or {}
    mcda_list = mcda_list or []
    cba_list = cba_list or []
    dissents = dissents or []
    debt_items = debt_items or []
    decisions = list(reviews_data.get("decisions") or [])
    active_dec = None
    if decision_id:
        active_dec = next((d for d in decisions if d.get("id") == decision_id), None)
    if active_dec is None and decisions:
        active_dec = decisions[-1]

    bjr = evaluate_bjr_readiness(
        vault=vault,
        reviews_data=reviews_data,
        mcda_list=mcda_list,
        cba_list=cba_list,
        dissents=dissents,
        debt_items=debt_items,
        decision=active_dec,
    )
    ai_prov = build_ai_provenance_block(vault, reviews_data=reviews_data, vault_dir=vault_dir, space_id=space_id)

    canonical_obj = {
        "space": space_name,
        "decision": active_dec,
        "bjr_checks": bjr["checks"],
        "hypotheses": {hid: h.status.value for hid, h in sorted(vault.hypotheses.items())},
        "mcda_ids": [m["id"] for m in mcda_list],
        "cba_ids": [c["id"] for c in cba_list],
        "dissents": [{"id": d["id"], "sha256": d.get("objection_sha256"), "status": d.get("status")} for d in dissents],
        "debt": [{"id": d["id"], "due_date": d.get("due_date"), "status": d.get("status")} for d in debt_items],
        "ai_provenance": ai_prov,
    }
    dossier_sha = hashlib.sha256(
        json.dumps(canonical_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    e = html.escape

    tlp_levels = [h.tlp for h in vault.hypotheses.values()] + [p.tlp for p in vault.papers.values()]
    overall_tlp = strictest_tlp(tlp_levels).value if tlp_levels else TLPLevel.RED.value

    dec_html = (
        f"<p><strong>Question:</strong> {e(str(active_dec.get('question') or ''))}</p>"
        f"<p><strong>Decision:</strong> {e(str(active_dec.get('decision') or ''))}</p>"
        f"<p><strong>Recorded:</strong> {e(str(active_dec.get('decided_at') or ''))} by {e(str(active_dec.get('decided_by') or ''))}</p>"
        f"<p><strong>Conflict-of-interest declaration:</strong> "
        f"{'Declared' if active_dec.get('conflict_of_interest_declared') else 'Not yet declared'}"
        f"{(' — ' + e(str(active_dec.get('conflict_of_interest_note')))) if active_dec.get('conflict_of_interest_note') else ''}</p>"
        f"<p><strong>Open risks:</strong> {e(str(active_dec.get('open_risks') or '(none recorded)'))}</p>"
        if active_dec else "<p>No formal decision recorded yet.</p>"
    )

    bjr_rows = "".join(
        f"<tr><td><code>{e(c['code'])}</code></td><td>{e(c['label'])}</td>"
        f"<td class=\"{'ok' if c['passed'] else ('bad' if c['severity'] == 'error' else 'warn')}\">"
        f"{'PASS' if c['passed'] else c['severity'].upper()}</td><td>{e(c['detail'])}</td></tr>"
        for c in bjr["checks"]
    )

    verified_claims_html = "".join(
        f"<li><strong>{e(c.id)}</strong> ({e(c.source)}, p. {e(str(c.page or 1))}): &ldquo;{e(c.quote)}&rdquo;</li>"
        for c in sorted(vault.claims.values(), key=lambda x: x.id)
        if c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
    ) or "<li>No verified quotes recorded.</li>"

    ai_synth_html = "".join(
        f"<li><strong>{e(str(ch.get('hypothesis_id') or ''))}</strong> ({e(str(ch.get('model') or 'AI'))}): "
        f"{len(ch.get('points') or [])} critique point(s)</li>"
        for ch in (reviews_data.get("challenges") or [])
    ) or "<li>No AI challenges recorded.</li>"

    mcda_html = "".join(
        f"<h3>{e(m['id'])} · {e(m.get('title', ''))}</h3>"
        f"<p>Criteria lock: {'locked (' + e(str((m.get('criteria_lock') or {}).get('criteria_sha256') or '')[:12]) + '…)' if (m.get('criteria_lock') or {}).get('locked') else 'unlocked'}"
        f" · Post-lock edits: {len(m.get('weight_history') or [])}</p>"
        f"<table><thead><tr><th>Rank</th><th>Option</th><th>Weighted score</th><th>TOPSIS</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td>#{r['rank']}</td><td>{e(str(r['option_id']))}</td>"
            f"<td>{next((str(w['weighted_score']) for w in ((m.get('analysis') or {}).get('weighted_sum') or {}).get('ranking', []) if w['option_id'] == r['option_id']), '–')}</td>"
            f"<td>{r['closeness_coefficient']:.3f}</td></tr>"
            for r in (((m.get("analysis") or {}).get("topsis") or {}).get("ranking") or [])
        )
        + "</tbody></table>"
        for m in mcda_list
    ) or "<p>No weighted comparisons (MCDA) recorded.</p>"

    cba_html = "".join(
        f"<h3>{e(c['id'])} · {e(c.get('title', ''))}</h3>"
        f"<table><thead><tr><th>Option</th><th>TCO (PV)</th><th>Base NPV</th><th>Worst – Best NPV</th><th>P(NPV&gt;0)</th><th>Verified quotes</th></tr></thead><tbody>"
        + "".join(
            f"<tr><td>{e(str(o['label']))}</td><td>{o['scenarios']['base']['pv_cost']} {e(c['currency'])}</td>"
            f"<td>{o['scenarios']['base']['npv']} {e(c['currency'])}</td>"
            f"<td>{o['scenarios']['worst']['npv']} – {o['scenarios']['best']['npv']}</td>"
            f"<td>{o['monte_carlo']['prob_positive_npv']}%</td>"
            f"<td>{o['evidence']['verified_share_pct']}%</td></tr>"
            for o in ((c.get("analysis") or {}).get("options") or [])
        )
        + "</tbody></table>"
        for c in cba_list
    ) or "<p>No cost-benefit analyses (CBA) recorded.</p>"

    dissent_html = "".join(
        f"<li><strong>{e(d['id'])}</strong> · {e(str(d.get('author') or ''))} "
        f"[{e(str(d.get('status') or 'open'))}] — {e(str(d.get('summary') or ''))}"
        f" <small>(SHA-256: <code>{e(str(d.get('objection_sha256') or '')[:12])}…</code>, integrity: {'OK' if d.get('integrity_ok') else 'MISMATCH'})</small>"
        + (f"<br/><em>Resolution ({e(str((d.get('resolution') or {}).get('action') or ''))}):</em> {e(str((d.get('resolution') or {}).get('override_reason') or ''))}"
           if (d.get("resolution") or {}).get("action") else "")
        + "</li>"
        for d in dissents
    ) or "<li>No dissenting opinions recorded.</li>"

    debt_html = "".join(
        f"<li><strong>{e(d['id'])}</strong> · {e(str(d.get('question') or ''))} "
        f"(owner: {e(str(d.get('owner') or ''))}, due: {e(str(d.get('due_date') or ''))}, "
        f"status: {e(str(d.get('status') or ''))}, overdue: {d.get('days_overdue', 0)} d, "
        f"est. delay cost: {d.get('estimated_delay_cost', 0)} {e(str(d.get('currency') or 'EUR'))}, "
        f"deferrals: {d.get('deferral_count', 0)})</li>"
        for d in debt_items
    ) or "<li>No tracked open decisions.</li>"

    page = f"""<!DOCTYPE html>
<html lang="{e(eff_lang)}">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';" />
<title>{e(tr['title'])} — {e(space_name)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #111827; max-width: 960px; margin: 24px auto; padding: 0 20px; line-height: 1.5; }}
  h1, h2, h3 {{ margin-top: 24px; margin-bottom: 8px; }}
  .meta {{ background: #f3f4f6; padding: 12px 16px; border-radius: 8px; font-size: 13px; }}
  .disclaimer {{ border-left: 3px solid #2563eb; background: #eff6ff; padding: 10px 14px; font-size: 13px; margin: 16px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 13px; }}
  th, td {{ border: 1px solid #d1d5db; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f9fafb; }}
  .ok {{ color: #15803d; font-weight: 600; }}
  .warn {{ color: #b45309; font-weight: 600; }}
  .bad {{ color: #b91c1c; font-weight: 600; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; font-size: 12px; }}
  @media print {{ body {{ margin: 0; max-width: none; }} }}
</style>
</head>
<body>
  <h1>{e(tr['title'])}: {e(space_name)}</h1>
  <div class="meta">
    <strong>{e(tr['generated'])}:</strong> {e(ai_prov['generated_at'])} ·
    <strong>{e(tr['classification'])}:</strong> {e(overall_tlp)} ·
    <strong>{e(tr['hash'])}:</strong> <code>{e(dossier_sha)}</code>
  </div>
  <div class="disclaimer">{e(tr['disclaimer'] if eff_lang == 'de' else BJR_DISCLAIMER)}</div>

  <h2>{e(tr['s1'])}</h2>
  {dec_html}

  <h2>{e(tr['s2'])} ({bjr['passed_count']}/{bjr['total_checks']})</h2>
  <table><thead><tr><th>{e(tr['col_rule'])}</th><th>{e(tr['col_check'])}</th><th>{e(tr['col_status'])}</th><th>{e(tr['col_detail'])}</th></tr></thead><tbody>{bjr_rows}</tbody></table>

  <h2>{e(tr['s3'])}</h2>
  <h3>{e(tr['s3_verified'])}</h3>
  <ul>{verified_claims_html}</ul>
  <h3>{e(tr['s3_synth'])}</h3>
  <ul>{ai_synth_html}</ul>

  <h2>{e(tr['s4'])}</h2>
  {mcda_html}

  <h2>{e(tr['s5'])}</h2>
  {cba_html}

  <h2>{e(tr['s6'])}</h2>
  <ul>{dissent_html}</ul>

  <h2>{e(tr['s7'])}</h2>
  <ul>{debt_html}</ul>

  <h2>{e(tr['s8'])}</h2>
  <div class="meta">
    <strong>{e(tr['standard'])}:</strong> {e(ai_prov['standard'])}<br/>
    <strong>{e(tr['processing_place'])}:</strong> {e(ai_prov['processing_place'])}<br/>
    <strong>{e(tr['verified_quotes'])}:</strong> {ai_prov['verified_quote_count']} / {ai_prov['total_quote_count']}<br/>
    <strong>{e(tr['models_used'])}:</strong> {e(', '.join(ai_prov['models_used']) if ai_prov['models_used'] else tr['none'])}<br/>
    <strong>{e(tr['human_oversight'])}:</strong> {e(ai_prov['human_oversight_statement'])}
  </div>
</body>
</html>
"""
    return page, dossier_sha
