"""Plain-text persistence for evidence-linked Cost-Benefit Analyses (CT-B105).

Each analysis lives under `<space_dir>/reviews/cba/CBA-001.md` as human-readable
Markdown with YAML frontmatter. Missing or invalid privacy labels default to
`TLP:RED` (CT-B102), and linked hypotheses/claims can only tighten the label.
Static exports (`for_export=True`) omit CBA records so sensitive business cases
never leak into snapshots or the public demo.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..dms import parse_tlp
from ..graph import ResearchVault
from ..models import TLPLevel
from ..privacy import strictest_tlp
from ..utils import dump_frontmatter, parse_frontmatter
from .cba import compute_cba

MAX_OPTIONS = 20
MAX_ITEMS_PER_OPTION = 60
MAX_TITLE = 200
MAX_TEXT = 2000
_ID_RE = re.compile(r"CBA-\d{3,}")
_SLUG_BAD_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class CBAInputError(ValueError):
    """Raised when a Cost-Benefit Analysis payload violates validation rules."""


def cba_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "cba"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _safe_id(raw: Any, fallback: str) -> str:
    cleaned = _SLUG_BAD_RE.sub("-", _clean(raw, 64)).strip("-_")
    return cleaned or fallback


def _path(space_dir: Path, cba_id: str) -> Path:
    if not _ID_RE.fullmatch(cba_id or ""):
        raise KeyError(f"Unknown CBA analysis '{cba_id}'.")
    return cba_dir(space_dir) / f"{cba_id}.md"


def _next_id(space_dir: Path) -> str:
    folder = cba_dir(space_dir)
    if not folder.exists():
        return "CBA-001"
    nums = [
        int(m.group(1))
        for p in folder.glob("CBA-*.md")
        if (m := re.fullmatch(r"CBA-(\d+)", p.stem))
    ]
    return f"CBA-{(max(nums) + 1) if nums else 1:03d}"


def _finite_nonneg(value: Any, field_name: str) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise CBAInputError(f"{field_name} must be a number.") from exc
    if not math.isfinite(num) or num < 0.0:
        raise CBAInputError(f"{field_name} must be zero or positive.")
    return round(num, 4)


def _validate_item(raw: Any, idx: int, horizon: int) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise CBAInputError(f"Line item {idx} is invalid.")
    label = _clean(raw.get("label") or raw.get("name"), MAX_TITLE)
    if not label:
        raise CBAInputError(f"Line item {idx} needs a label.")
    direction = str(raw.get("direction") or "cost").lower()
    if direction not in ("cost", "benefit"):
        raise CBAInputError(f"Line item '{label}' direction must be 'cost' or 'benefit'.")
    recurrence = str(raw.get("recurrence") or "one_time").lower()
    if recurrence not in ("one_time", "annual"):
        raise CBAInputError(f"Line item '{label}' recurrence must be 'one_time' or 'annual'.")

    default_start = 0 if recurrence == "one_time" else 1
    try:
        start_year = int(raw.get("start_year", default_start))
    except (TypeError, ValueError) as exc:
        raise CBAInputError(f"Start year for '{label}' must be an integer.") from exc
    if start_year < 0 or start_year > horizon:
        raise CBAInputError(f"Start year for '{label}' must be between 0 and {horizon}.")

    if recurrence == "one_time":
        end_year = start_year
    else:
        try:
            end_year = int(raw.get("end_year", horizon))
        except (TypeError, ValueError) as exc:
            raise CBAInputError(f"End year for '{label}' must be an integer.") from exc
        if end_year < start_year or end_year > horizon:
            raise CBAInputError(f"End year for '{label}' must be between {start_year} and {horizon}.")

    base = _finite_nonneg(raw.get("base", 0.0), f"Base value for '{label}'")
    low = _finite_nonneg(raw.get("low") if raw.get("low") not in (None, "") else base, f"Low value for '{label}'")
    high = _finite_nonneg(raw.get("high") if raw.get("high") not in (None, "") else base, f"High value for '{label}'")
    if not (low <= base <= high):
        raise CBAInputError(f"Values for '{label}' must satisfy low <= base <= high.")

    raw_claims = raw.get("claim_ids") or []
    if isinstance(raw_claims, str):
        raw_claims = [x.strip() for x in raw_claims.split(",") if x.strip()]
    claim_ids = [_clean(x, 64) for x in raw_claims if _clean(x, 64)][:20] if isinstance(raw_claims, list) else []

    return {
        "id": _safe_id(raw.get("id") or label, f"item-{idx}"),
        "label": label,
        "direction": direction,
        "recurrence": recurrence,
        "start_year": start_year,
        "end_year": end_year,
        "low": low,
        "base": base,
        "high": high,
        "claim_ids": claim_ids,
        "source_author": _clean(raw.get("source_author"), 120),
        "source_note": _clean(raw.get("source_note"), 500),
    }


def _validate_options(raw_options: Any, horizon: int) -> List[Dict[str, Any]]:
    if not isinstance(raw_options, list) or not raw_options:
        raise CBAInputError("Add at least one option to analyze.")
    if len(raw_options) > MAX_OPTIONS:
        raise CBAInputError(f"At most {MAX_OPTIONS} options are allowed per analysis.")
    options: List[Dict[str, Any]] = []
    seen = set()
    for idx, raw in enumerate(raw_options, start=1):
        if not isinstance(raw, dict):
            raise CBAInputError(f"Option {idx} is invalid.")
        label = _clean(raw.get("label") or raw.get("name"), MAX_TITLE)
        if not label:
            raise CBAInputError(f"Option {idx} needs a label.")
        oid = _safe_id(raw.get("id") or label, f"opt-{idx}")
        if oid in seen:
            raise CBAInputError(f"Duplicate option ID '{oid}'.")
        seen.add(oid)
        raw_items = raw.get("items") or []
        if not isinstance(raw_items, list) or not raw_items:
            raise CBAInputError(f"Add at least one cost or benefit line item for '{label}'.")
        if len(raw_items) > MAX_ITEMS_PER_OPTION:
            raise CBAInputError(f"Option '{label}' may have at most {MAX_ITEMS_PER_OPTION} line items.")
        items = [_validate_item(it, i, horizon) for i, it in enumerate(raw_items, start=1)]
        options.append({
            "id": oid,
            "label": label,
            "hypothesis_id": _clean(raw.get("hypothesis_id"), 64),
            "items": items,
        })
    return options


def _enrich(
    meta: Dict[str, Any],
    vault: Optional[ResearchVault] = None,
    mcda_matrices: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    out = dict(meta)
    out["tlp"] = parse_tlp(out.get("tlp"), default=TLPLevel.RED).value
    out["currency"] = str(out.get("currency") or "EUR").upper()
    out["horizon_years"] = max(1, min(30, int(out.get("horizon_years", 5))))
    out["discount_rate"] = max(0.0, min(1.0, float(out.get("discount_rate", 0.08))))
    out["mc_iterations"] = max(100, min(5000, int(out.get("mc_iterations", 2000))))
    out["mc_seed"] = int(out.get("mc_seed", 42))
    out["non_monetary"] = dict(out.get("non_monetary") or {})
    out["analysis"] = compute_cba(out, vault=vault, mcda_matrices=mcda_matrices)
    return out


def _body_text(meta: Dict[str, Any]) -> str:
    lines = [f"# {meta.get('title') or meta.get('id')}", ""]
    if meta.get("question"):
        lines.extend([str(meta["question"]), ""])
    lines.append("NPV, IRR, TCO, Tornado, Monte-Carlo, and quote coverage are computed deterministically on load.")
    return "\n".join(lines) + "\n"


def _write(space_dir: Path, meta: Dict[str, Any]) -> None:
    path = _path(space_dir, meta["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dump_frontmatter(meta, _body_text(meta)), encoding="utf-8")
    tmp.replace(path)


def _read_raw(space_dir: Path, cba_id: str) -> Dict[str, Any]:
    path = _path(space_dir, cba_id)
    if not path.is_file():
        raise KeyError(f"Unknown CBA analysis '{cba_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    meta.setdefault("id", cba_id)
    return meta


def load_cba_analyses(
    space_dir: Path,
    vault: Optional[ResearchVault] = None,
    mcda_matrices: Optional[List[Dict[str, Any]]] = None,
    for_export: bool = False,
) -> List[Dict[str, Any]]:
    """Load all CBA analyses; returns empty list when `for_export=True`."""
    if for_export:
        return []
    folder = cba_dir(space_dir)
    if not folder.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("CBA-*.md")):
        if not _ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            items.append(_enrich(meta, vault=vault, mcda_matrices=mcda_matrices))
        except Exception:
            continue
    return items


def save_cba_analysis(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str,
    vault: Optional[ResearchVault] = None,
    mcda_matrices: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Create or update an evidence-linked Cost-Benefit Analysis record."""
    title = _clean(payload.get("title"), MAX_TITLE)
    if not title:
        raise CBAInputError("Give this cost-benefit analysis a title.")

    currency = _clean(payload.get("currency") or "EUR", 8).upper() or "EUR"
    try:
        horizon = int(payload.get("horizon_years", 5))
    except (TypeError, ValueError) as exc:
        raise CBAInputError("Time horizon must be a whole number of years.") from exc
    if horizon < 1 or horizon > 30:
        raise CBAInputError("Time horizon must be between 1 and 30 years.")

    try:
        discount_rate = float(payload.get("discount_rate", 0.08))
    except (TypeError, ValueError) as exc:
        raise CBAInputError("Discount rate must be a decimal between 0 and 1 (e.g., 0.08 for 8%).") from exc
    if not math.isfinite(discount_rate) or discount_rate < 0.0 or discount_rate > 1.0:
        raise CBAInputError("Discount rate must be between 0 and 1 (e.g., 0.08 for 8%).")

    mc_iterations = max(100, min(5000, int(payload.get("mc_iterations", 2000))))
    mc_seed = int(payload.get("mc_seed", 42))
    options = _validate_options(payload.get("options"), horizon)

    raw_non_mon = payload.get("non_monetary") if isinstance(payload.get("non_monetary"), dict) else {}
    non_monetary = {
        "linked_mcda_id": _clean(raw_non_mon.get("linked_mcda_id"), 64),
        "notes": _clean(raw_non_mon.get("notes"), MAX_TEXT),
    }

    tlp_levels: List[TLPLevel] = [parse_tlp(payload.get("tlp"), default=TLPLevel.RED)]
    if vault is not None:
        for opt in options:
            hid = opt.get("hypothesis_id")
            if hid and hid in vault.hypotheses:
                tlp_levels.append(vault.hypotheses[hid].tlp)
            for item in opt["items"]:
                for cid in item.get("claim_ids") or []:
                    if cid in vault.claims:
                        tlp_levels.append(vault.claims[cid].tlp)
    effective_tlp = strictest_tlp(tlp_levels).value

    existing_id = _clean(payload.get("id"), 64)
    now = _now()
    actor = _clean(researcher, 120) or "researcher"

    if existing_id:
        old = _read_raw(space_dir, existing_id)
        meta: Dict[str, Any] = {
            "id": existing_id,
            "title": title,
            "question": _clean(payload.get("question"), MAX_TEXT),
            "tlp": effective_tlp,
            "currency": currency,
            "horizon_years": horizon,
            "discount_rate": round(discount_rate, 6),
            "mc_iterations": mc_iterations,
            "mc_seed": mc_seed,
            "created_at": str(old.get("created_at") or now),
            "created_by": str(old.get("created_by") or actor),
            "updated_at": now,
            "updated_by": actor,
            "options": options,
            "non_monetary": non_monetary,
        }
        _write(space_dir, meta)
        return _enrich(meta, vault=vault, mcda_matrices=mcda_matrices)

    folder = cba_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(space_dir)
        meta = {
            "id": rec_id,
            "title": title,
            "question": _clean(payload.get("question"), MAX_TEXT),
            "tlp": effective_tlp,
            "currency": currency,
            "horizon_years": horizon,
            "discount_rate": round(discount_rate, 6),
            "mc_iterations": mc_iterations,
            "mc_seed": mc_seed,
            "created_at": now,
            "created_by": actor,
            "updated_at": now,
            "updated_by": actor,
            "options": options,
            "non_monetary": non_monetary,
        }
        path = _path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _body_text(meta)))
            return _enrich(meta, vault=vault, mcda_matrices=mcda_matrices)
        except FileExistsError:
            continue
    raise CBAInputError("Could not allocate a new CBA ID.")


def delete_cba_analysis(space_dir: Path, cba_id: str) -> None:
    path = _path(space_dir, cba_id)
    if not path.is_file():
        raise KeyError(f"Unknown CBA analysis '{cba_id}'.")
    path.unlink()
