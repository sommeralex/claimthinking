"""Plain-text persistence and timestamped criteria/weight lock for MCDA evaluations (CT-B104).

Each matrix lives as a human-readable Markdown file with YAML frontmatter under
`<space_dir>/reviews/mcda/MCDA-001.md`. Missing or invalid privacy labels default
to `TLP:RED` (CT-B102). Static exports omit MCDA records (`for_export=True`) just
like decisions and reviewer comments in `reviews.py`.

Anti-manipulation safeguard: once criteria and weights are locked, any change to
criterion IDs, names, weights, or benefit/cost directions requires a non-empty
reason and is appended permanently to `weight_history` with before/after diffs
and SHA-256 fingerprints.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..dms import parse_tlp
from ..graph import ResearchVault
from ..models import TLPLevel
from ..privacy import strictest_tlp
from ..utils import dump_frontmatter, parse_frontmatter
from .mcda import compute_mcda

MAX_OPTIONS = 30
MAX_CRITERIA = 30
MAX_TITLE = 200
MAX_TEXT = 2000
_ID_RE = re.compile(r"MCDA-\d{3,}")
_SLUG_BAD_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class MCDAInputError(ValueError):
    """Raised when an MCDA matrix payload or lock change violates rules."""


def mcda_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "mcda"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _safe_id(raw: Any, fallback: str) -> str:
    cleaned = _SLUG_BAD_RE.sub("-", _clean(raw, 64)).strip("-_")
    return cleaned or fallback


def _path(space_dir: Path, matrix_id: str) -> Path:
    if not _ID_RE.fullmatch(matrix_id or ""):
        raise KeyError(f"Unknown MCDA matrix '{matrix_id}'.")
    return mcda_dir(space_dir) / f"{matrix_id}.md"


def _next_id(space_dir: Path) -> str:
    folder = mcda_dir(space_dir)
    if not folder.exists():
        return "MCDA-001"
    nums = [
        int(m.group(1))
        for p in folder.glob("MCDA-*.md")
        if (m := re.fullmatch(r"MCDA-(\d+)", p.stem))
    ]
    return f"MCDA-{(max(nums) + 1) if nums else 1:03d}"


def criteria_fingerprint(criteria: List[Dict[str, Any]]) -> str:
    """Canonical SHA-256 fingerprint of criteria IDs, names, weights, and directions."""
    canonical = sorted(
        [
            {
                "id": str(c["id"]),
                "name": str(c["name"]),
                "weight": round(float(c["weight"]), 10),
                "is_benefit": bool(c["is_benefit"]),
            }
            for c in criteria
        ],
        key=lambda item: item["id"],
    )
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _diff_criteria(
    old_criteria: List[Dict[str, Any]],
    new_criteria: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    old_map = {c["id"]: c for c in old_criteria}
    new_map = {c["id"]: c for c in new_criteria}
    diffs: List[Dict[str, Any]] = []
    for cid in sorted(set(old_map) | set(new_map)):
        before = old_map.get(cid)
        after = new_map.get(cid)
        if before is None:
            diffs.append({"criterion_id": cid, "field": "added", "before": None, "after": after})
            continue
        if after is None:
            diffs.append({"criterion_id": cid, "field": "removed", "before": before, "after": None})
            continue
        for field in ("name", "weight", "is_benefit"):
            if before.get(field) != after.get(field):
                diffs.append({
                    "criterion_id": cid,
                    "field": field,
                    "before": before.get(field),
                    "after": after.get(field),
                })
    return diffs


def _validate_options(raw_options: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_options, list) or not raw_options:
        raise MCDAInputError("Add at least one option to compare.")
    if len(raw_options) > MAX_OPTIONS:
        raise MCDAInputError(f"At most {MAX_OPTIONS} options are allowed per comparison.")
    options: List[Dict[str, Any]] = []
    seen = set()
    for idx, raw in enumerate(raw_options, start=1):
        if not isinstance(raw, dict):
            raise MCDAInputError(f"Option {idx} is invalid.")
        label = _clean(raw.get("label") or raw.get("name"), MAX_TITLE)
        oid = _safe_id(raw.get("id") or label, f"opt-{idx}")
        if not label:
            raise MCDAInputError(f"Option {idx} needs a label.")
        if oid in seen:
            raise MCDAInputError(f"Duplicate option ID '{oid}'.")
        seen.add(oid)
        options.append({
            "id": oid,
            "label": label,
            "hypothesis_id": _clean(raw.get("hypothesis_id"), 64),
        })
    return options


def _validate_criteria(raw_criteria: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_criteria, list) or not raw_criteria:
        raise MCDAInputError("Add at least one criterion.")
    if len(raw_criteria) > MAX_CRITERIA:
        raise MCDAInputError(f"At most {MAX_CRITERIA} criteria are allowed per comparison.")
    criteria: List[Dict[str, Any]] = []
    seen = set()
    for idx, raw in enumerate(raw_criteria, start=1):
        if not isinstance(raw, dict):
            raise MCDAInputError(f"Criterion {idx} is invalid.")
        name = _clean(raw.get("name") or raw.get("label"), MAX_TITLE)
        cid = _safe_id(raw.get("id") or name, f"crit-{idx}")
        if not name:
            raise MCDAInputError(f"Criterion {idx} needs a name.")
        if cid in seen:
            raise MCDAInputError(f"Duplicate criterion ID '{cid}'.")
        try:
            weight = float(raw.get("weight", 0.0))
        except (TypeError, ValueError) as exc:
            raise MCDAInputError(f"Weight for '{name}' must be a number.") from exc
        if not math.isfinite(weight) or weight < 0.0:
            raise MCDAInputError(f"Weight for '{name}' must be zero or positive.")
        is_benefit_raw = raw.get("is_benefit")
        if is_benefit_raw is None:
            is_benefit_raw = raw.get("isBenefit", True)
        seen.add(cid)
        criteria.append({
            "id": cid,
            "name": name,
            "weight": round(weight, 6),
            "is_benefit": bool(is_benefit_raw),
            "unit": _clean(raw.get("unit"), 40),
            "description": _clean(raw.get("description"), 500),
        })
    if sum(c["weight"] for c in criteria) <= 0.0:
        raise MCDAInputError("At least one criterion must have a weight greater than zero.")
    return criteria


def _validate_cells(
    raw_cells: Any,
    option_ids: List[str],
    criterion_ids: List[str],
) -> List[Dict[str, Any]]:
    opt_set = set(option_ids)
    crit_set = set(criterion_ids)
    indexed: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if isinstance(raw_cells, list):
        for raw in raw_cells:
            if not isinstance(raw, dict):
                continue
            oid = str(raw.get("option_id") if raw.get("option_id") is not None else raw.get("optionId") or "")
            cid = str(raw.get("criterion_id") if raw.get("criterion_id") is not None else raw.get("criterionId") or "")
            if oid not in opt_set or cid not in crit_set:
                continue
            raw_score = raw.get("score")
            if raw_score is None:
                raw_score = raw.get("avgScore", 0.0)
            try:
                score = float(raw_score)
            except (TypeError, ValueError) as exc:
                raise MCDAInputError(f"Score for ({oid}, {cid}) must be a number.") from exc
            if not math.isfinite(score):
                raise MCDAInputError(f"Score for ({oid}, {cid}) must be finite.")
            raw_claims = raw.get("claim_ids") or []
            claim_ids = [_clean(x, 64) for x in raw_claims if _clean(x, 64)][:20] if isinstance(raw_claims, list) else []
            indexed[(oid, cid)] = {
                "option_id": oid,
                "criterion_id": cid,
                "score": round(score, 6),
                "claim_ids": claim_ids,
                "note": _clean(raw.get("note"), 500),
            }
    cells: List[Dict[str, Any]] = []
    for oid in option_ids:
        for cid in criterion_ids:
            cells.append(
                indexed.get((oid, cid)) or {
                    "option_id": oid,
                    "criterion_id": cid,
                    "score": 0.0,
                    "claim_ids": [],
                    "note": "",
                }
            )
    return cells


def _enrich(meta: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(meta)
    tlp_level = parse_tlp(out.get("tlp"), default=TLPLevel.RED)
    out["tlp"] = tlp_level.value
    options = list(out.get("options") or [])
    criteria = list(out.get("criteria") or [])
    cells = list(out.get("cells") or [])
    history = list(out.get("weight_history") or [])
    lock = dict(out.get("criteria_lock") or {})
    out["criteria_lock"] = {
        "locked": bool(lock.get("locked")),
        "locked_at": str(lock.get("locked_at") or ""),
        "locked_by": str(lock.get("locked_by") or ""),
        "first_locked_at": str(lock.get("first_locked_at") or lock.get("locked_at") or ""),
        "criteria_sha256": str(lock.get("criteria_sha256") or ""),
        "lock_note": str(lock.get("lock_note") or ""),
    }
    out["weight_history"] = history
    out["post_lock_changes"] = len(history) > 0
    out["analysis"] = compute_mcda({
        "option_ids": [o["id"] for o in options],
        "criteria": criteria,
        "cells": cells,
    })
    return out


def _body_text(meta: Dict[str, Any]) -> str:
    q = meta.get("question") or ""
    lines = [f"# {meta.get('title') or meta.get('id')}", ""]
    if q:
        lines.extend([q, ""])
    lines.append("Computed scores and sensitivity are derived deterministically on load from the YAML frontmatter above.")
    return "\n".join(lines) + "\n"


def _write(space_dir: Path, meta: Dict[str, Any]) -> None:
    path = _path(space_dir, meta["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dump_frontmatter(meta, _body_text(meta)), encoding="utf-8")
    tmp.replace(path)


def _read_raw(space_dir: Path, matrix_id: str) -> Dict[str, Any]:
    path = _path(space_dir, matrix_id)
    if not path.is_file():
        raise KeyError(f"Unknown MCDA matrix '{matrix_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    meta.setdefault("id", matrix_id)
    return meta


def load_mcda_matrices(
    space_dir: Path,
    for_export: bool = False,
    max_tlp: Optional[TLPLevel] = None,
) -> List[Dict[str, Any]]:
    """Load all MCDA matrices in a project space.

    When `for_export=True`, returns an empty list so decision matrices never leak
    into static HTML snapshots or the public Vercel demo.
    """
    if for_export:
        return []
    folder = mcda_dir(space_dir)
    if not folder.exists():
        return []
    order = {TLPLevel.CLEAR: 0, TLPLevel.GREEN: 1, TLPLevel.AMBER: 2, TLPLevel.RED: 3}
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("MCDA-*.md")):
        if not _ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            enriched = _enrich(meta)
        except Exception:
            continue
        if max_tlp is not None and order[parse_tlp(enriched["tlp"])] > order[max_tlp]:
            continue
        items.append(enriched)
    return items


def save_mcda_matrix(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str,
    vault: Optional[ResearchVault] = None,
) -> Dict[str, Any]:
    """Create or update an MCDA matrix, enforcing the timestamped criteria lock."""
    title = _clean(payload.get("title"), MAX_TITLE)
    if not title:
        raise MCDAInputError("Give this weighted comparison a title.")
    question = _clean(payload.get("question"), MAX_TEXT)
    options = _validate_options(payload.get("options"))
    criteria = _validate_criteria(payload.get("criteria"))
    cells = _validate_cells(
        payload.get("cells"),
        [o["id"] for o in options],
        [c["id"] for c in criteria],
    )

    tlp_levels: List[TLPLevel] = [parse_tlp(payload.get("tlp"), default=TLPLevel.RED)]
    if vault is not None:
        for opt in options:
            hid = opt.get("hypothesis_id")
            if hid and hid in vault.hypotheses:
                tlp_levels.append(vault.hypotheses[hid].tlp)
    effective_tlp = strictest_tlp(tlp_levels).value

    existing_id = _clean(payload.get("id"), 64)
    now = _now()
    actor = _clean(researcher, 120) or "researcher"

    if existing_id:
        old = _read_raw(space_dir, existing_id)
        old_lock = dict(old.get("criteria_lock") or {})
        old_criteria = list(old.get("criteria") or [])
        history = list(old.get("weight_history") or [])
        new_fp = criteria_fingerprint(criteria)
        old_fp = str(old_lock.get("criteria_sha256") or criteria_fingerprint(old_criteria))

        if old_lock.get("locked") and new_fp != old_fp:
            reason = _clean(payload.get("change_reason"), MAX_TEXT)
            if not reason:
                raise MCDAInputError(
                    "Criteria and weights are locked. Give a reason for changing them so it is recorded in the history."
                )
            history.append({
                "changed_at": now,
                "changed_by": actor,
                "reason": reason,
                "previous_criteria_sha256": old_fp,
                "new_criteria_sha256": new_fp,
                "changes": _diff_criteria(old_criteria, criteria),
            })
            old_lock["criteria_sha256"] = new_fp
            old_lock["locked_at"] = now
            old_lock["locked_by"] = actor
            old_lock.setdefault("first_locked_at", str(old_lock.get("first_locked_at") or now))

        meta: Dict[str, Any] = {
            "id": existing_id,
            "title": title,
            "question": question,
            "tlp": effective_tlp,
            "created_at": str(old.get("created_at") or now),
            "created_by": str(old.get("created_by") or actor),
            "updated_at": now,
            "updated_by": actor,
            "options": options,
            "criteria": criteria,
            "cells": cells,
            "criteria_lock": old_lock,
            "weight_history": history,
        }
        _write(space_dir, meta)
        return _enrich(meta)

    # Create new record atomically under the next free ID.
    folder = mcda_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(space_dir)
        meta = {
            "id": rec_id,
            "title": title,
            "question": question,
            "tlp": effective_tlp,
            "created_at": now,
            "created_by": actor,
            "updated_at": now,
            "updated_by": actor,
            "options": options,
            "criteria": criteria,
            "cells": cells,
            "criteria_lock": {
                "locked": False,
                "locked_at": "",
                "locked_by": "",
                "first_locked_at": "",
                "criteria_sha256": "",
                "lock_note": "",
            },
            "weight_history": [],
        }
        path = _path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _body_text(meta)))
            return _enrich(meta)
        except FileExistsError:
            continue
    raise MCDAInputError("Could not allocate a new MCDA ID.")


def lock_mcda_criteria(
    space_dir: Path,
    matrix_id: str,
    researcher: str,
    note: str = "",
) -> Dict[str, Any]:
    """Freeze current criteria and weights with a UTC timestamp and SHA-256 hash."""
    meta = _read_raw(space_dir, matrix_id)
    criteria = list(meta.get("criteria") or [])
    if not criteria:
        raise MCDAInputError("Cannot lock a comparison with no criteria.")
    now = _now()
    actor = _clean(researcher, 120) or "researcher"
    existing_lock = dict(meta.get("criteria_lock") or {})
    meta["criteria_lock"] = {
        "locked": True,
        "locked_at": now,
        "locked_by": actor,
        "first_locked_at": str(existing_lock.get("first_locked_at") or existing_lock.get("locked_at") or now),
        "criteria_sha256": criteria_fingerprint(criteria),
        "lock_note": _clean(note, 500),
    }
    meta["updated_at"] = now
    meta["updated_by"] = actor
    _write(space_dir, meta)
    return _enrich(meta)


def simulate_mcda(
    space_dir: Path,
    matrix_id: str,
    weight_overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Non-destructive what-if recomputation with temporary criterion weights."""
    meta = _read_raw(space_dir, matrix_id)
    options = list(meta.get("options") or [])
    criteria = [dict(c) for c in (meta.get("criteria") or [])]
    cells = list(meta.get("cells") or [])
    overrides = weight_overrides if isinstance(weight_overrides, dict) else {}

    for crit in criteria:
        cid = crit["id"]
        if cid in overrides:
            try:
                val = float(overrides[cid])
            except (TypeError, ValueError) as exc:
                raise MCDAInputError(f"Simulated weight for '{crit['name']}' must be a number.") from exc
            if not math.isfinite(val) or val < 0.0:
                raise MCDAInputError(f"Simulated weight for '{crit['name']}' must be zero or positive.")
            crit["weight"] = val

    return compute_mcda({
        "option_ids": [o["id"] for o in options],
        "criteria": criteria,
        "cells": cells,
    })


def delete_mcda_matrix(space_dir: Path, matrix_id: str) -> None:
    """Remove an MCDA matrix file from the project space."""
    path = _path(space_dir, matrix_id)
    if not path.is_file():
        raise KeyError(f"Unknown MCDA matrix '{matrix_id}'.")
    path.unlink()
