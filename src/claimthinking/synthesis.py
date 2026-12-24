"""Combine hypotheses and verified findings into proposals for new hypotheses (CT-050).

The researcher picks two or more hypotheses and/or verified findings and may add an idea of
their own. A model proposes new hypotheses that combine them; deterministic code then checks
every proposal before the researcher sees it:

- it may only claim to combine items that were actually given to it;
- it may only cite findings that exist and whose quote was verified word for word;
- it must say what would prove it wrong (falsification condition), or it cannot be accepted;
- a statement that repeats an existing hypothesis is marked.

Proposals are plain Markdown files in `<project>/proposals/` with status pending, accepted or
rejected, so the record of what the AI suggested and what the researcher decided stays in the
research folder. An accepted proposal becomes an ordinary hypothesis with status `untested`
(nobody has searched for counter-evidence yet), credited to the AI as author and to the
researcher as the person who accepted it.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .ai_providers import ModelAnswerUnusable, ask_model_json, strictest_tlp
from .graph import ResearchVault
from .hypotheses_mgr import next_hypothesis_id, save_hypothesis_markdown
from .models import ApprovalStatus, TLPLevel, VerificationStatus
from .utils import dump_frontmatter, parse_frontmatter

MAX_PROPOSALS = 3
PROPOSAL_STATUSES = ("pending", "accepted", "rejected")
_WORD = re.compile(r"[a-z0-9]+")


class SynthesisInputError(ValueError):
    """The selection cannot be combined (too few or unknown items)."""


# ---------------------------------------------------------------- inputs

def is_verified_finding(claim: Any) -> bool:
    """A finding the AI may build on: quote verified word for word, not rejected by the researcher."""
    return (
        claim.verification is not None
        and claim.verification.status == VerificationStatus.VERIFIED
        and claim.status != ApprovalStatus.REJECTED
    )


def collect_inputs(vault: ResearchVault, hypothesis_ids: List[str], claim_ids: List[str]) -> Dict[str, Any]:
    """Resolve the selection; refuse unknown items and anything that is not a verified finding."""
    hyps, claims, problems = [], [], []
    for hid in dict.fromkeys(hypothesis_ids):
        h = vault.hypotheses.get(hid)
        if h is None:
            problems.append(f"Hypothesis {hid} does not exist in this project.")
        else:
            hyps.append(h)
    for cid in dict.fromkeys(claim_ids):
        c = vault.claims.get(cid)
        if c is None:
            problems.append(f"Finding {cid} does not exist in this project.")
        elif not is_verified_finding(c):
            problems.append(f"Finding {cid} is not verified word for word, so the AI may not build on it.")
        else:
            claims.append(c)
    if problems:
        raise SynthesisInputError(" ".join(problems))
    if len(hyps) + len(claims) < 2:
        raise SynthesisInputError("Choose at least two items to combine (hypotheses or verified findings).")
    # A quote is at least as private as the document it comes from.
    sources = [vault.papers[c.source].tlp for c in claims if c.source in vault.papers]
    tlp = strictest_tlp([h.tlp for h in hyps] + [c.tlp for c in claims] + sources)
    return {"hypotheses": hyps, "claims": claims, "tlp": tlp}


# ---------------------------------------------------------------- prompt

SYSTEM_PROMPT = """You help a researcher form NEW hypotheses by combining existing hypotheses and verified findings from papers.

Rules:
- Each proposal must combine at least two of the given items and name them by their IDs in "combines".
- Say which assumption connects them ("bridging_assumption"). This is where the new idea comes from.
- Each proposal must be testable: "falsification_criterion" says which observation would prove it wrong.
- Cite findings only by the IDs given (for example C-003). Never invent IDs, quotes, numbers or papers.
- "missing_evidence" says what nobody has checked yet.
- If the researcher gives an idea, take it seriously: build at least one proposal on it.
- Propose 1 to 3 hypotheses that are genuinely new, not a restatement of one input.

Answer with JSON only, in this form:
{"proposals": [{"title": "...", "statement": "...", "combines": ["H-001", "C-003"], "bridging_assumption": "...", "falsification_criterion": "...", "missing_evidence": "...", "cited_claims": ["C-003"]}]}"""


def build_messages(inputs: Dict[str, Any], researcher_idea: str = "") -> List[Dict[str, str]]:
    lines = ["ITEMS TO COMBINE"]
    for h in inputs["hypotheses"]:
        lines.append(f"\n[{h.id}] Hypothesis: {h.title}\nStatement: {h.statement}")
        if h.falsification_criterion:
            lines.append(f"Would be wrong if: {h.falsification_criterion}")
    for c in inputs["claims"]:
        page = f", p.{c.page}" if c.page else ""
        lines.append(f"\n[{c.id}] Verified finding from {c.source}{page}: {c.statement or c.title}")
        lines.append(f'Quote (verified word for word): "{c.quote}"')
    if researcher_idea.strip():
        lines.append(f"\nRESEARCHER'S IDEA OR QUESTION\n{researcher_idea.strip()}")
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "\n".join(lines)}]


# ---------------------------------------------------------------- parse & check

def parse_candidates(data: Any) -> List[Dict[str, Any]]:
    """The proposals in an answer that `ask_model_json()` has already read."""
    if isinstance(data, dict):
        items = data.get("proposals") or data.get("hypotheses") or ([data] if "statement" in data else [])
    else:
        items = data
    return [i for i in items if isinstance(i, dict)][:MAX_PROPOSALS] if isinstance(items, list) else []


def _answer_problems(data: Any) -> List[str]:
    if any(_text(c.get("statement")) for c in parse_candidates(data)):
        return []
    return ['"proposals" must contain at least one proposal with a "statement".']


def _text(val: Any) -> str:
    if isinstance(val, list):
        val = "; ".join(str(v) for v in val)
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _ids(val: Any) -> List[str]:
    if isinstance(val, str):
        val = re.split(r"[,;\s]+", val)
    if not isinstance(val, list):
        return []
    return list(dict.fromkeys(str(v).strip().strip("[]") for v in val if str(v).strip()))


def _words(text: str) -> set:
    return set(_WORD.findall(text.lower()))


def _similar_hypothesis(statement: str, vault: ResearchVault) -> Optional[str]:
    mine = _words(statement)
    if len(mine) < 3:
        return None
    for h in vault.hypotheses.values():
        theirs = _words(h.statement)
        if theirs and len(mine & theirs) / len(mine | theirs) >= 0.8:
            return h.id
    return None


def check_candidate(raw: Dict[str, Any], inputs: Dict[str, Any], vault: ResearchVault) -> Optional[Dict[str, Any]]:
    """Deterministic checks on one proposal. Returns None when it has no title or statement."""
    title = _text(raw.get("title"))[:160]
    statement = _text(raw.get("statement"))
    if not statement:
        return None
    if not title:
        title = statement[:80]
    given = [h.id for h in inputs["hypotheses"]] + [c.id for c in inputs["claims"]]
    notes: List[str] = []

    claimed = _ids(raw.get("combines"))
    combines = [i for i in claimed if i in given]
    unknown = [i for i in claimed if i not in given]
    if unknown:
        notes.append(f"The AI named items that were not given to it ({', '.join(unknown)}); they were removed.")
    if len(combines) < 2:
        notes.append("The AI did not say which two or more of your items it combines. Check before accepting.")

    cited, removed = [], []
    for cid in _ids(raw.get("cited_claims")):
        c = vault.claims.get(cid)
        (cited if c is not None and is_verified_finding(c) else removed).append(cid)
    if removed:
        notes.append(
            f"The AI cited {', '.join(removed)}, which {'is' if len(removed) == 1 else 'are'} not a verified "
            "finding of this project; removed."
        )

    falsification = _text(raw.get("falsification_criterion"))
    if not falsification:
        notes.append("No test given. Write what would prove it wrong before you accept it.")
    similar = _similar_hypothesis(statement, vault)
    if similar:
        notes.append(f"Very similar to the existing hypothesis {similar}.")

    return {
        "title": title,
        "statement": statement,
        "combines": combines,
        "bridging_assumption": _text(raw.get("bridging_assumption")),
        "falsification_criterion": falsification,
        "missing_evidence": _text(raw.get("missing_evidence")),
        "cited_claims": cited,
        "check_notes": notes,
    }


# ---------------------------------------------------------------- storage

def proposals_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "proposals"


def _next_proposal_id(space_dir: Path) -> str:
    nums = [
        int(m.group(1))
        for p in proposals_dir(space_dir).glob("P-*.md")
        if (m := re.match(r"P-(\d+)$", p.stem))
    ]
    return f"P-{(max(nums) + 1) if nums else 1:03d}"


def _proposal_path(space_dir: Path, proposal_id: str) -> Path:
    if not re.fullmatch(r"P-\d{3,}", proposal_id or ""):
        raise KeyError(f"Unknown proposal '{proposal_id}'.")
    return proposals_dir(space_dir) / f"{proposal_id}.md"


def load_proposals(space_dir: Path, status: Optional[str] = None, exclude_tlp_red: bool = False) -> List[Dict[str, Any]]:
    out = []
    folder = proposals_dir(space_dir)
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("P-*.md")):
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        if not meta.get("id"):
            continue
        if status and meta.get("status") != status:
            continue
        if exclude_tlp_red and meta.get("tlp") == TLPLevel.RED.value:
            continue
        for key in ("combines", "cited_claims", "check_notes", "input_hypotheses", "input_claims"):
            meta[key] = list(meta.get(key) or [])
        out.append(meta)
    return out


def _write_proposal(space_dir: Path, meta: Dict[str, Any]) -> Path:
    path = _proposal_path(space_dir, meta["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    body = (
        f"{meta['statement']}\n\n"
        "Proposed by an AI. It is not evidence: accept it only after reading it, and test it like any "
        "other hypothesis.\n"
    )
    path.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    return path


def propose(
    vault: ResearchVault,
    space_dir: Path,
    hypothesis_ids: List[str],
    claim_ids: List[str],
    researcher_idea: str = "",
    model: str = "",
    requested_by: str = "",
    asker: Any = None,
    route: Any = None,
) -> Dict[str, Any]:
    """Ask the model for proposals, check them, store the ones that survive as pending files."""
    inputs = collect_inputs(vault, hypothesis_ids, claim_ids)
    try:
        data, reply = ask_model_json(
            build_messages(inputs, researcher_idea),
            tlp=inputs["tlp"],
            find_problems=_answer_problems,
            model=model,
            max_tokens=1400,
            asker=asker,
            route=route,
        )
    except ModelAnswerUnusable as exc:
        return {
            "proposals": [],
            "tlp": inputs["tlp"].value,
            "model": exc.model,
            "seconds": exc.seconds,
            "unusable_answer": True,
            "reason": str(exc),
        }
    checked = [c for c in (check_candidate(r, inputs, vault) for r in parse_candidates(data)) if c]
    now = datetime.now(timezone.utc).isoformat()
    saved = []
    for cand in checked:
        meta = {
            "id": _next_proposal_id(space_dir),
            "status": "pending",
            "title": cand["title"],
            "statement": cand["statement"],
            "combines": cand["combines"],
            "bridging_assumption": cand["bridging_assumption"],
            "falsification_criterion": cand["falsification_criterion"],
            "missing_evidence": cand["missing_evidence"],
            "cited_claims": cand["cited_claims"],
            "check_notes": cand["check_notes"],
            "input_hypotheses": [h.id for h in inputs["hypotheses"]],
            "input_claims": [c.id for c in inputs["claims"]],
            "researcher_idea": researcher_idea.strip(),
            "tlp": inputs["tlp"].value,
            "model": reply.model,
            "provider": reply.provider,
            "model_on_this_computer": reply.endpoint_is_local,
            "processed_at": reply.place,
            "requested_by": requested_by or "researcher",
            "created_at": now,
            "decided_by": "",
            "decided_at": "",
            "hypothesis_id": "",
        }
        _write_proposal(space_dir, meta)
        saved.append(meta)
    return {
        "proposals": saved,
        "tlp": inputs["tlp"].value,
        "model": reply.model,
        "seconds": reply.seconds,
        "unusable_answer": not saved,
    }


def _context_text(meta: Dict[str, Any]) -> str:
    parts = [
        f"Proposed by AI ({meta.get('model')}) in {meta.get('id')}, combining "
        f"{', '.join(meta.get('combines') or meta.get('input_hypotheses', []) + meta.get('input_claims', []))}."
    ]
    if meta.get("researcher_idea"):
        parts.append(f"Researcher's idea: {meta['researcher_idea']}")
    if meta.get("bridging_assumption"):
        parts.append(f"Connecting assumption: {meta['bridging_assumption']}")
    if meta.get("missing_evidence"):
        parts.append(f"Not yet checked: {meta['missing_evidence']}")
    return "\n".join(parts)


def decide(
    vault: ResearchVault,
    space_dir: Path,
    proposal_id: str,
    decision: str,
    researcher: str,
    edits: Optional[Dict[str, Any]] = None,
    space_id: str = "default",
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Accept (creates the hypothesis) or reject a pending proposal. Returns (proposal, saved hypothesis)."""
    if decision not in ("accept", "reject"):
        raise ValueError("Decision must be 'accept' or 'reject'.")
    path = _proposal_path(space_dir, proposal_id)
    if not path.exists():
        raise KeyError(f"Unknown proposal '{proposal_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    if meta.get("status") != "pending":
        raise ValueError(f"Proposal {proposal_id} was already {meta.get('status')}.")
    for key in ("combines", "cited_claims", "input_hypotheses", "input_claims", "check_notes"):
        meta[key] = list(meta.get(key) or [])
    edits = edits or {}
    edited = False
    for key in ("title", "statement", "falsification_criterion"):
        new_val = str(edits.get(key) or "").strip()
        if new_val and new_val != str(meta.get(key) or "").strip():
            meta[key] = new_val
            edited = True

    saved = None
    if decision == "accept":
        if not str(meta.get("falsification_criterion") or "").strip():
            raise ValueError("Write what would prove it wrong (falsification condition) before accepting.")
        claims = [vault.claims[c] for c in meta["cited_claims"] if c in vault.claims]
        derived = [i for i in meta["combines"] if i in vault.hypotheses] or [
            i for i in meta["input_hypotheses"] if i in vault.hypotheses
        ]
        prefix = "BX" if vault.space_kind == "bridge" else "H"
        payload = {
            "id": next_hypothesis_id(vault, prefix=prefix),
            "title": meta["title"],
            "statement": meta["statement"],
            "status": "untested",
            "tlp": meta.get("tlp") or TLPLevel.RED.value,
            "falsification_criterion": meta["falsification_criterion"],
            "toulmin": {
                "claim": meta["statement"],
                "grounds": [c.id for c in claims],
                "warrant": meta.get("bridging_assumption") or "",
            },
            "derived_from": derived,
            "source_refs": [{"paper_id": c.source, "page": c.page, "note": f"{c.id}"} for c in claims if c.source in vault.papers],
            "author_context": _context_text(meta),
            "created_by": f"AI ({meta.get('model') or 'unknown model'})",
            "researcher": researcher,
            "change_note": f"Accepted AI proposal {proposal_id}" + (" after editing it" if edited else ""),
        }
        saved = save_hypothesis_markdown(space_dir, payload, vault=vault, space_id=space_id)
        meta["hypothesis_id"] = saved["id"]
    meta["status"] = "accepted" if decision == "accept" else "rejected"
    meta["decided_by"] = researcher or "researcher"
    meta["decided_at"] = datetime.now(timezone.utc).isoformat()
    _write_proposal(space_dir, meta)
    return meta, saved
