"""Challenge hypotheses, ask other people to review them, and record decisions (CT-B99).

Three things a researcher or a decision-maker needs after writing hypotheses:

1. **AI challenge.** A model plays the critic of one hypothesis: the strongest objection, other
   explanations, a test that would settle it, weak points, questions for reviewers. Code
   checks the answer before anyone sees it: findings it cites must exist in the project (cited IDs
   that do not are removed and listed), empty points are dropped, lengths are capped. The result is
   AI synthesis, never evidence; it is stored with model, place of processing and privacy level, and
   the researcher can write an answer to it.

2. **Review by other people, without accounts and without opening the app to the network.** The
   app has no sign-in, so a link into a running app would expose the whole project. Instead the
   researcher creates an *invitation*: a self-contained review file (one HTML page with the chosen
   hypotheses, their verified quotes and the archived text of the places they point at). The
   reviewer opens it in any browser, offline, judges each hypothesis, comments and may add own
   hypotheses, and saves an answer file. The researcher imports that file. Code checks it (the
   invitation exists and is open, the answer key matches, only invited hypotheses, only allowed
   kinds of answers, sizes, duplicates); every answer then waits in a quarantine until the
   researcher accepts or rejects it. Nothing a reviewer writes enters the project on its own.

   Privacy (AGENTS.md section 2.4): private items (TLP:RED) never go into a review file, neither
   hypotheses nor quotes or text from private documents. Lab-level items (TLP:AMBER) go in only by
   an explicit decision of the researcher for that invitation and that named person, recorded in
   the invitation.

3. **Decision record.** What was decided, which hypotheses it rests on, why, which risks stay open
   and what happens next, with a snapshot of each hypothesis' status at that moment, so the
   decision can be revisited when the evidence changes.

All records are Markdown files with YAML frontmatter under `<project>/reviews/`. The answer key of
an invitation is stored only as a SHA-256 hash there; the key itself is kept in the project's
`.claimthinking/` folder (never committed) so the researcher can download the file again.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .ai_providers import ModelAnswerUnusable, ask_model_json, strictest_tlp
from .graph import ResearchVault
from .hypotheses_mgr import next_hypothesis_id, save_hypothesis_markdown
from .hypothesis_provenance import resolve_source_refs
from .models import ApprovalStatus, TLPLevel, VerificationStatus
from .utils import dump_frontmatter, parse_frontmatter

ANSWER_FORMAT = "claimthinking-review-answers"
ANSWER_VERSION = 1
VERDICTS = ("holds", "doubtful", "fails", "cannot_judge")
VERDICT_LABEL = {
    "holds": "Holds up",
    "doubtful": "Doubtful",
    "fails": "Does not hold up",
    "cannot_judge": "Cannot judge",
}
ALLOW = ("assess", "comment", "propose")
POINT_KINDS = ("objection", "alternative", "change_mind", "weak_point", "question")
MAX_TEXT = 4000
MAX_SHORT = 300
MAX_NEW_HYPOTHESES = 10
MAX_POINTS = 12
_ID = {
    "challenge": re.compile(r"CH-\d{3,}"),
    "invitation": re.compile(r"INV-\d{3,}"),
    "response": re.compile(r"RSP-\d{3,}"),
    "decision": re.compile(r"D-\d{3,}"),
}
_FOLDER = {"challenge": "challenges", "invitation": "invitations", "response": "responses", "decision": "decisions"}
_PREFIX = {"challenge": "CH", "invitation": "INV", "response": "RSP", "decision": "D"}


class ReviewInputError(ValueError):
    """The request cannot be carried out as given; the message says why in plain words."""


# ---------------------------------------------------------------- files

def reviews_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _path(space_dir: Path, kind: str, rec_id: str) -> Path:
    if not _ID[kind].fullmatch(rec_id or ""):
        raise KeyError(f"Unknown {kind} '{rec_id}'.")
    return reviews_dir(space_dir) / _FOLDER[kind] / f"{rec_id}.md"


def _next_id(space_dir: Path, kind: str) -> str:
    folder = reviews_dir(space_dir) / _FOLDER[kind]
    prefix = _PREFIX[kind]
    nums = [int(m.group(1)) for p in folder.glob(f"{prefix}-*.md") if (m := re.fullmatch(rf"{prefix}-(\d+)", p.stem))]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def _write(space_dir: Path, kind: str, meta: Dict[str, Any], body: str) -> None:
    path = _path(space_dir, kind, meta["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    tmp.replace(path)


def _create(space_dir: Path, kind: str, meta: Dict[str, Any], body: str) -> Dict[str, Any]:
    """Write a new record under the next free number; two saves at once get different numbers."""
    folder = reviews_dir(space_dir) / _FOLDER[kind]
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(space_dir, kind)
        path = _path(space_dir, kind, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                meta = {"id": rec_id, **{k: v for k, v in meta.items() if k != "id"}}
                fh.write(dump_frontmatter(meta, body))
            return meta
        except FileExistsError:
            continue
    raise RuntimeError("Could not find a free record number.")


def _load(space_dir: Path, kind: str) -> List[Dict[str, Any]]:
    folder = reviews_dir(space_dir) / _FOLDER[kind]
    out: List[Dict[str, Any]] = []
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob(f"{_PREFIX[kind]}-*.md")):
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - one broken file must not hide the others
            continue
        if isinstance(meta, dict) and _ID[kind].fullmatch(str(meta.get("id") or "")):
            out.append(meta)
    return out


def _read(space_dir: Path, kind: str, rec_id: str) -> Dict[str, Any]:
    path = _path(space_dir, kind, rec_id)
    if not path.exists():
        raise KeyError(f"Unknown {kind} '{rec_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    return meta


def _clean(val: Any, limit: int = MAX_TEXT) -> str:
    """Plain text from untrusted input: no control characters, normalised, capped."""
    if val is None:
        return ""
    text = unicodedata.normalize("NFC", str(val))
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+\n", "\n", text).strip()
    return text[:limit]


def _tlp(val: Any) -> TLPLevel:
    try:
        return val if isinstance(val, TLPLevel) else TLPLevel(str(val))
    except ValueError:
        return TLPLevel.RED  # unknown labels count as private


# ---------------------------------------------------------------- evidence context

def _is_verified(claim: Any) -> bool:
    return (
        claim.verification is not None
        and claim.verification.status == VerificationStatus.VERIFIED
        and claim.status != ApprovalStatus.REJECTED
    )


def hypothesis_context(vault: ResearchVault, hid: str, allowed: Optional[set] = None) -> Dict[str, Any]:
    """Statement, quotes for and against, and archived text at its places, filtered by privacy.

    `allowed` is the set of TLP levels that may appear (None = all). Quotes from documents or
    claims outside it are left out, and so are places in such documents.
    """
    h = vault.hypotheses.get(hid)
    if h is None:
        raise ReviewInputError(f"Hypothesis {hid} is not in this project.")
    ok = (lambda lvl: True) if allowed is None else (lambda lvl: _tlp(lvl) in allowed)
    evidence = []
    for relation, ids in (("supports", h.supporting_claims), ("contradicts", h.contradicting_claims)):
        for cid in ids:
            c = vault.claims.get(cid)
            if c is None or not ok(c.tlp):
                continue
            paper = vault.papers.get(c.source)
            if paper is not None and not ok(paper.tlp):
                continue
            evidence.append({
                "claim_id": c.id,
                "relation": relation,
                "statement": c.statement or c.title,
                "quote": c.quote,
                "verified": _is_verified(c),
                "source_id": c.source,
                "source_title": paper.title if paper is not None else c.source,
                "page": c.page,
            })
    visible_papers = {k: p for k, p in vault.papers.items() if ok(p.tlp)}
    places = [
        {
            "paper_id": r["paper_id"],
            "paper_title": r["paper_title"],
            "page": r["page"],
            "paragraph": r["paragraph"],
            "note": r["note"],
            "excerpt": r["excerpt"],
        }
        for r in resolve_source_refs(list(h.source_refs), visible_papers, excerpt_chars=700)
        if r["found"]
    ]
    return {
        "id": h.id,
        "title": h.title,
        "statement": h.statement,
        "falsification_criterion": h.falsification_criterion,
        "status": h.status.value if h.counter_evidence_checked else "untested",
        "competing_group": h.competing_group,
        "tlp": h.tlp.value,
        "evidence": evidence,
        "places": places,
    }


def _context_tlp(vault: ResearchVault, hid: str) -> TLPLevel:
    """Strictest privacy level of everything the AI would see about `hid`."""
    h = vault.hypotheses[hid]
    levels = [h.tlp]
    for cid in list(h.supporting_claims) + list(h.contradicting_claims):
        c = vault.claims.get(cid)
        if c is not None:
            levels.append(c.tlp)
            if c.source in vault.papers:
                levels.append(vault.papers[c.source].tlp)
    for r in resolve_source_refs(list(h.source_refs), vault.papers):
        if r["found"]:
            levels.append(vault.papers[r["paper_id"]].tlp)
    return strictest_tlp(levels)


# ---------------------------------------------------------------- 1. AI challenge

CHALLENGE_PROMPT = """You are a sharp, fair critic. Your task is to challenge ONE hypothesis so that its author can make a better decision. Do not agree with it; look for what could make it wrong.

Rules:
- Use only the material given. Cite findings only by the IDs given (for example C-003). Never invent IDs, quotes, numbers, documents or authors.
- Be concrete and short: one or two sentences per point.
- "strongest_objection": the single best reason the hypothesis may be wrong.
- "alternative_explanations": other explanations for the same observations (1 to 3).
- "decisive_test": one observation or test that would settle the question. Say first which result would count AGAINST the hypothesis, then which result would support it.
- "weak_points": gaps in the evidence, each with the finding IDs it concerns (may be empty).
- "questions_for_reviewers": questions an outside expert should answer (1 to 3).

Answer with JSON only, in this form:
{"strongest_objection": "...", "alternative_explanations": ["..."], "decisive_test": "Against: ... For: ...", "weak_points": [{"text": "...", "cited_claims": ["C-001"]}], "questions_for_reviewers": ["..."]}"""


def build_challenge_messages(ctx: Dict[str, Any], rivals: List[Tuple[str, str]]) -> List[Dict[str, str]]:
    lines = [f"HYPOTHESIS {ctx['id']}: {ctx['title']}", f"Statement: {ctx['statement']}"]
    lines.append(f"Would be wrong if: {ctx['falsification_criterion'] or '(the author has not said)'}")
    if ctx["evidence"]:
        lines.append("\nEVIDENCE LINKED BY THE AUTHOR")
        for e in ctx["evidence"]:
            page = f", p.{e['page']}" if e["page"] else ""
            check = "verified word for word" if e["verified"] else "NOT verified"
            lines.append(f"[{e['claim_id']}] {e['relation']} the hypothesis. {e['source_title']}{page}: {e['statement']}")
            lines.append(f'  Quote ({check}): "{e["quote"]}"')
    else:
        lines.append("\nNo quoted evidence is linked yet.")
    if ctx["places"]:
        lines.append("\nTEXT AT THE PLACES THE HYPOTHESIS IS BASED ON")
        for p in ctx["places"]:
            loc = f"p.{p['page']}" + (f" paragraph {p['paragraph']}" if p["paragraph"] else "") if p["page"] else "whole document"
            lines.append(f"- {p['paper_title']} ({loc}): {p['excerpt'] or '(no text)'}")
    if rivals:
        lines.append("\nCOMPETING HYPOTHESES IN THE SAME PROJECT")
        for rid, rtitle in rivals:
            lines.append(f"- {rid}: {rtitle}")
    return [{"role": "system", "content": CHALLENGE_PROMPT}, {"role": "user", "content": "\n".join(lines)}]


def _answer_problems(data: Any) -> List[str]:
    if not isinstance(data, dict):
        return ["The answer must be one JSON object."]
    objection = data.get("strongest_objection")
    if not isinstance(objection, str) or not objection.strip():
        return ['"strongest_objection" is missing.']
    return []


def check_challenge(data: Dict[str, Any], vault: ResearchVault, allowed_ids: set) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Turn the model's answer into checked points. Returns (points, notes on what was removed)."""
    notes: List[str] = []
    points: List[Dict[str, Any]] = []

    def cited(ids: Any) -> List[str]:
        out = []
        for raw in ids if isinstance(ids, list) else ([ids] if ids else []):
            cid = str(raw).strip()
            if not cid:
                continue
            if cid in allowed_ids:
                out.append(cid)
            else:
                notes.append(f"Removed a citation of {cid[:40]}: it is not a finding linked to this hypothesis.")
        return sorted(set(out))

    def add(kind: str, text: Any, ids: Any = None) -> None:
        t = _clean(text, 600)
        if t and len(points) < MAX_POINTS:
            for m in set(re.findall(r"\bC-\d{3,}\b", t)):
                if m not in allowed_ids:
                    notes.append(f"The text mentions {m}, which is not a finding linked to this hypothesis.")
            points.append({"kind": kind, "text": t, "cited_claims": cited(ids)})

    add("objection", data.get("strongest_objection"))
    for alt in (data.get("alternative_explanations") or [])[:3] if isinstance(data.get("alternative_explanations"), list) else [data.get("alternative_explanations")]:
        add("alternative", alt)
    add("change_mind", data.get("decisive_test"))
    weak = data.get("weak_points") or []
    for w in weak[:4] if isinstance(weak, list) else []:
        if isinstance(w, dict):
            add("weak_point", w.get("text"), w.get("cited_claims"))
        else:
            add("weak_point", w)
    qs = data.get("questions_for_reviewers") or []
    for q in qs[:3] if isinstance(qs, list) else [qs]:
        add("question", q)
    return points, sorted(set(notes))


def challenge_hypothesis(
    vault: ResearchVault,
    space_dir: Path,
    hypothesis_id: str,
    model: str = "",
    requested_by: str = "",
    asker: Any = None,
    route: Any = None,
) -> Dict[str, Any]:
    """Ask the model to challenge one hypothesis, check the answer, store it as CH-xxx."""
    hid = str(hypothesis_id or "").strip()
    if hid not in vault.hypotheses:
        raise ReviewInputError(f"Hypothesis {hid or '(none)'} is not in this project.")
    ctx = hypothesis_context(vault, hid)
    tlp = _context_tlp(vault, hid)
    h = vault.hypotheses[hid]
    rivals = [
        (o.id, o.title)
        for o in sorted(vault.hypotheses.values(), key=lambda x: x.id)
        if o.id != hid and (not h.competing_group or o.competing_group == h.competing_group)
        and _tlp(o.tlp) in _allowed_for(tlp)
    ][:8]
    try:
        data, reply = ask_model_json(
            build_challenge_messages(ctx, rivals), tlp=tlp, find_problems=_answer_problems,
            model=model, max_tokens=1200, asker=asker, temperature=0.4, route=route,
        )
    except ModelAnswerUnusable as exc:
        return {"challenge": None, "unusable_answer": True, "reason": str(exc), "model": exc.model,
                "seconds": exc.seconds, "tlp": tlp.value}
    allowed_ids = {e["claim_id"] for e in ctx["evidence"]}
    points, notes = check_challenge(data, vault, allowed_ids)
    meta = _create(space_dir, "challenge", {
        "hypothesis_id": hid,
        "hypothesis_version": h.version,
        "status": "open",
        "points": points,
        "check_notes": notes,
        "tlp": tlp.value,
        "model": reply.model,
        "provider": reply.provider,
        "model_on_this_computer": reply.endpoint_is_local,
        "processed_at": reply.place,
        "requested_by": requested_by or "researcher",
        "created_at": _now(),
        "answer": "",
        "answered_by": "",
        "answered_at": "",
    }, f"AI challenge of {hid}. Written by an AI ({reply.model}); it is not evidence. "
       "Each point is a question to check, not a finding.\n")
    return {"challenge": meta, "unusable_answer": False, "model": reply.model, "seconds": reply.seconds, "tlp": tlp.value}


def _allowed_for(tlp: TLPLevel) -> set:
    """Levels that may appear next to material at level `tlp` (never stricter than it)."""
    order = [TLPLevel.CLEAR, TLPLevel.GREEN, TLPLevel.AMBER, TLPLevel.RED]
    return set(order[: order.index(tlp) + 1])


def answer_challenge(space_dir: Path, challenge_id: str, answer: str, researcher: str) -> Dict[str, Any]:
    meta = _read(space_dir, "challenge", challenge_id)
    text = _clean(answer)
    meta["answer"] = text
    meta["status"] = "answered" if text else "open"
    meta["answered_by"] = (researcher or "researcher") if text else ""
    meta["answered_at"] = _now() if text else ""
    _write(space_dir, "challenge", meta, f"AI challenge of {meta.get('hypothesis_id')}. Written by an AI; it is not evidence.\n")
    return meta


# ---------------------------------------------------------------- 2. invitations

def _token_store(space_dir: Path) -> Path:
    return Path(space_dir) / ".claimthinking" / "review_keys.json"


def _save_token(space_dir: Path, inv_id: str, token: str) -> None:
    path = _token_store(space_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except json.JSONDecodeError:
        data = {}
    data[inv_id] = token
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _load_token(space_dir: Path, inv_id: str) -> str:
    path = _token_store(space_dir)
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get(inv_id) or "")
    except (OSError, json.JSONDecodeError):
        return ""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def invitation_scope(vault: ResearchVault, hypothesis_ids: List[str]) -> Dict[str, Any]:
    """Which of the chosen hypotheses may go into a review file, and what needs a decision."""
    chosen, private, lab, missing = [], [], [], []
    for hid in dict.fromkeys(str(x).strip() for x in hypothesis_ids if str(x).strip()):
        h = vault.hypotheses.get(hid)
        if h is None:
            missing.append(hid)
        elif h.tlp == TLPLevel.RED:
            private.append(hid)
        else:
            chosen.append(hid)
            if h.tlp == TLPLevel.AMBER:
                lab.append(hid)
    return {"included": chosen, "private_left_out": private, "lab_level": lab, "missing": missing}


def create_invitation(
    vault: ResearchVault,
    space_dir: Path,
    reviewer_name: str,
    hypothesis_ids: List[str],
    allow: List[str],
    researcher: str,
    message: str = "",
    reviewer_role: str = "",
    lab_level_ok: bool = False,
) -> Dict[str, Any]:
    name = _clean(reviewer_name, 120)
    if not name:
        raise ReviewInputError("Write the name of the person you invite, so their answers can be told apart.")
    scope = invitation_scope(vault, hypothesis_ids)
    if scope["missing"]:
        raise ReviewInputError(f"Not in this project: {', '.join(scope['missing'])}.")
    if not scope["included"]:
        if scope["private_left_out"]:
            raise ReviewInputError(
                "All chosen hypotheses are private (TLP:RED). Private items never go into a review file. "
                "Change a hypothesis' privacy level in its editor if it may be shared."
            )
        raise ReviewInputError("Choose at least one hypothesis to review.")
    allowed = [a for a in ALLOW if a in set(allow or [])]
    if not allowed:
        raise ReviewInputError("Allow at least one thing: judge, comment or add own hypotheses.")
    decision = None
    if scope["lab_level"]:
        if not lab_level_ok:
            raise ReviewInputError(
                f"{', '.join(scope['lab_level'])} {'is' if len(scope['lab_level']) == 1 else 'are'} marked "
                f"'My lab' (TLP:AMBER). Confirm that {name} may see {'it' if len(scope['lab_level']) == 1 else 'them'}, "
                "or leave them out."
            )
        decision = {
            "decided_by": researcher or "researcher",
            "decided_at": _now(),
            "items": scope["lab_level"],
            "recipient": name,
            "text": f"{researcher or 'The researcher'} decided that {name} may see lab-level items {', '.join(scope['lab_level'])} in this review file.",
        }
    allowed_levels = {TLPLevel.CLEAR, TLPLevel.GREEN} | ({TLPLevel.AMBER} if decision else set())
    shared = strictest_tlp([vault.hypotheses[h].tlp for h in scope["included"]])
    token = secrets.token_urlsafe(24)
    meta = _create(space_dir, "invitation", {
        "reviewer_name": name,
        "reviewer_role": _clean(reviewer_role, 160),
        "message": _clean(message, 2000),
        "hypothesis_ids": scope["included"],
        "private_left_out": scope["private_left_out"],
        "allow": allowed,
        "status": "open",
        "shared_level": shared.value,
        "allowed_levels": sorted(level.value for level in allowed_levels),
        "lab_level_decision": decision,
        "answer_key_sha256": _hash(token),
        "created_by": researcher or "researcher",
        "created_at": _now(),
        "closed_at": "",
    }, f"Invitation for {name} to review {', '.join(scope['included'])}. The review file holds only these "
       "hypotheses, their quotes and the text at their places; private items are never included.\n")
    _save_token(space_dir, meta["id"], token)
    return meta


def close_invitation(space_dir: Path, inv_id: str, researcher: str) -> Dict[str, Any]:
    meta = _read(space_dir, "invitation", inv_id)
    meta["status"] = "closed"
    meta["closed_at"] = _now()
    meta["closed_by"] = researcher or "researcher"
    _write(space_dir, "invitation", meta, f"Invitation for {meta.get('reviewer_name')} (closed).\n")
    return meta


def build_review_package(vault: ResearchVault, space_dir: Path, inv_id: str, project_name: str = "") -> Dict[str, Any]:
    """Everything the review file shows, already filtered by privacy. Includes the answer key."""
    meta = _read(space_dir, "invitation", inv_id)
    if meta.get("status") != "open":
        raise ReviewInputError(f"Invitation {inv_id} is closed. Create a new one to ask again.")
    token = _load_token(space_dir, inv_id)
    if not token or not hmac.compare_digest(_hash(token), str(meta.get("answer_key_sha256") or "")):
        raise ReviewInputError(
            f"The answer key of {inv_id} is not on this computer (it is never stored in the project files). "
            "Create a new invitation for this person."
        )
    allowed = {_tlp(x) for x in meta.get("allowed_levels") or []} or {TLPLevel.CLEAR, TLPLevel.GREEN}
    hyps = []
    for hid in meta.get("hypothesis_ids") or []:
        h = vault.hypotheses.get(hid)
        if h is None or _tlp(h.tlp) not in allowed or h.tlp == TLPLevel.RED:
            continue
        hyps.append(hypothesis_context(vault, hid, allowed=allowed - {TLPLevel.RED}))
    return {
        "format": "claimthinking-review-request",
        "version": ANSWER_VERSION,
        "invitation_id": meta["id"],
        "answer_key": token,
        "project": project_name,
        "from": meta.get("created_by") or "",
        "to": meta.get("reviewer_name") or "",
        "role": meta.get("reviewer_role") or "",
        "message": meta.get("message") or "",
        "allow": list(meta.get("allow") or []),
        "created_at": meta.get("created_at") or "",
        "verdicts": [{"value": v, "label": VERDICT_LABEL[v]} for v in VERDICTS],
        "hypotheses": hyps,
    }


def render_review_file(package: Dict[str, Any], template: str) -> str:
    """Put the package into the review page. `</` is escaped so no text can end the script block."""
    data = json.dumps(package, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return template.replace("__REVIEW_DATA__", data, 1)


# ---------------------------------------------------------------- 2b. answers

def import_answers(vault: ResearchVault, space_dir: Path, answers: Any, researcher: str) -> Dict[str, Any]:
    """Check an answer file and keep its items in quarantine (status pending) as RSP-xxx."""
    if not isinstance(answers, dict) or answers.get("format") != ANSWER_FORMAT:
        raise ReviewInputError("This is not a Claimthinking answer file. It should end in .json and come from a review file.")
    if int(answers.get("version") or 0) != ANSWER_VERSION:
        raise ReviewInputError("This answer file was made by another version of the review file.")
    inv_id = str(answers.get("invitation_id") or "")
    try:
        inv = _read(space_dir, "invitation", inv_id)
    except KeyError:
        raise ReviewInputError(f"The answer file belongs to invitation {inv_id[:20] or '(none)'}, which is not in this project.") from None
    if not hmac.compare_digest(_hash(str(answers.get("answer_key") or "")), str(inv.get("answer_key_sha256") or "")):
        raise ReviewInputError(f"The answer key does not match invitation {inv_id}. The file was changed or belongs to another copy.")
    if inv.get("status") != "open":
        raise ReviewInputError(f"Invitation {inv_id} was closed, so its answers are no longer taken in.")
    digest = hashlib.sha256(json.dumps(answers, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    for old in _load(space_dir, "response"):
        if old.get("answers_sha256") == digest:
            raise ReviewInputError(f"This answer file was already imported as {old['id']}.")

    allow = set(inv.get("allow") or [])
    invited = list(inv.get("hypothesis_ids") or [])
    reviewer = answers.get("reviewer") if isinstance(answers.get("reviewer"), dict) else {}
    items: List[Dict[str, Any]] = []
    notes: List[str] = []
    seen = set()
    for a in (answers.get("assessments") or [])[:50] if isinstance(answers.get("assessments"), list) else []:
        if not isinstance(a, dict):
            continue
        hid = str(a.get("hypothesis_id") or "")
        if hid not in invited:
            notes.append(f"Left out an answer about {hid[:20] or '(none)'}: it was not part of the invitation.")
            continue
        if hid in seen:
            notes.append(f"Left out a second answer about {hid}.")
            continue
        verdict = str(a.get("verdict") or "")
        verdict = verdict if verdict in VERDICTS and "assess" in allow else ""
        comment = _clean(a.get("comment")) if "comment" in allow else ""
        source = _clean(a.get("source_hint"), MAX_SHORT) if "comment" in allow else ""
        if not (verdict or comment or source):
            continue
        seen.add(hid)
        items.append({
            "n": len(items) + 1, "kind": "assessment", "hypothesis_id": hid, "verdict": verdict,
            "comment": comment, "source_hint": source, "status": "pending",
        })
    new_list = answers.get("new_hypotheses") if isinstance(answers.get("new_hypotheses"), list) else []
    if new_list and "propose" not in allow:
        notes.append("Left out new hypotheses: this invitation did not ask for them.")
        new_list = []
    for nh in new_list[:MAX_NEW_HYPOTHESES]:
        if not isinstance(nh, dict):
            continue
        statement = _clean(nh.get("statement"), 2000)
        if not statement:
            continue
        items.append({
            "n": len(items) + 1, "kind": "new_hypothesis",
            "title": _clean(nh.get("title"), 160) or statement[:80],
            "statement": statement,
            "falsification_criterion": _clean(nh.get("falsification_criterion"), 1000),
            "why": _clean(nh.get("why"), 2000),
            "status": "pending",
        })
    general = _clean(answers.get("general_comment")) if "comment" in allow else ""
    if not items and not general:
        raise ReviewInputError("The answer file contains no answers yet.")
    name = _clean(reviewer.get("name"), 120) or inv.get("reviewer_name") or "Reviewer"
    meta = _create(space_dir, "response", {
        "invitation_id": inv_id,
        "reviewer_name": name,
        "invited_name": inv.get("reviewer_name") or "",
        "reviewer_role": _clean(reviewer.get("role"), 160),
        "submitted_at": _clean(answers.get("submitted_at"), 40),
        "imported_at": _now(),
        "imported_by": researcher or "researcher",
        "general_comment": general,
        "items": items,
        "check_notes": notes,
        "shared_level": inv.get("shared_level") or TLPLevel.GREEN.value,
        "answers_sha256": digest,
    }, f"Answers from {name} to invitation {inv_id}. Every item waits until the researcher accepts or rejects it.\n")
    return meta


def decide_item(
    vault: ResearchVault,
    space_dir: Path,
    response_id: str,
    n: int,
    decision: str,
    researcher: str,
    edits: Optional[Dict[str, Any]] = None,
    space_id: str = "default",
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Accept or reject one item of an answer. An accepted new hypothesis becomes an untested hypothesis."""
    if decision not in ("accept", "reject"):
        raise ReviewInputError("Decision must be 'accept' or 'reject'.")
    meta = _read(space_dir, "response", response_id)
    items = list(meta.get("items") or [])
    item = next((i for i in items if int(i.get("n") or 0) == int(n)), None)
    if item is None:
        raise KeyError(f"{response_id} has no item {n}.")
    if item.get("status") != "pending":
        raise ReviewInputError(f"Item {n} of {response_id} was already {item.get('status')}.")
    saved = None
    if decision == "accept" and item.get("kind") == "new_hypothesis":
        edits = edits or {}
        for key in ("title", "statement", "falsification_criterion"):
            val = _clean(edits.get(key), 2000)
            if val:
                item[key] = val
        if not str(item.get("falsification_criterion") or "").strip():
            raise ReviewInputError("Write what would prove it wrong (falsification condition) before accepting it.")
        level = _tlp(meta.get("shared_level") or TLPLevel.GREEN.value)
        prefix = "BX" if vault.space_kind == "bridge" else "H"
        saved = save_hypothesis_markdown(space_dir, {
            "id": next_hypothesis_id(vault, prefix=prefix),
            "title": item["title"],
            "statement": item["statement"],
            "status": "untested",
            "tlp": level.value,
            "falsification_criterion": item["falsification_criterion"],
            "toulmin": {"claim": item["statement"], "grounds": [], "warrant": item.get("why") or ""},
            "author_context": (
                f"Proposed by {meta.get('reviewer_name')} (external reviewer) in answer {response_id} to invitation "
                f"{meta.get('invitation_id')}." + (f" Why: {item['why']}" if item.get("why") else "")
            ),
            "created_by": f"{meta.get('reviewer_name')} (external reviewer)",
            "researcher": researcher,
            "change_note": f"Accepted from review answer {response_id}, item {n}",
        }, vault=vault, space_id=space_id)
        item["hypothesis_id"] = saved["id"]
    item["status"] = "accepted" if decision == "accept" else "rejected"
    item["decided_by"] = researcher or "researcher"
    item["decided_at"] = _now()
    meta["items"] = items
    _write(space_dir, "response", meta, f"Answers from {meta.get('reviewer_name')} to invitation {meta.get('invitation_id')}.\n")
    return meta, saved


# ---------------------------------------------------------------- 3. decisions

def record_decision(
    vault: ResearchVault,
    space_dir: Path,
    question: str,
    decision: str,
    researcher: str,
    rests_on: Optional[List[str]] = None,
    rationale: str = "",
    open_risks: str = "",
    next_steps: str = "",
    revisit_if: str = "",
    conflict_of_interest_declared: bool = False,
    conflict_of_interest_note: str = "",
    linked_mcda_id: str = "",
    linked_cba_id: str = "",
    linked_debt_id: str = "",
) -> Dict[str, Any]:
    q = _clean(question, 500)
    d = _clean(decision, 2000)
    if not q or not d:
        raise ReviewInputError("Write the question and what you decided.")
    ids = [h for h in dict.fromkeys(str(x) for x in (rests_on or [])) if h in vault.hypotheses]
    snapshot = {
        h.id: (h.status.value if h.counter_evidence_checked else "untested")
        for h in sorted(vault.hypotheses.values(), key=lambda x: x.id)
    }
    levels = [vault.hypotheses[h].tlp for h in ids] or [TLPLevel.GREEN]
    decided_at = _now()
    coi_declared = bool(conflict_of_interest_declared)
    coi_note = _clean(conflict_of_interest_note, 1000)
    canonical = json.dumps(
        {
            "question": q,
            "decision": d,
            "rests_on": ids,
            "status_snapshot": snapshot,
            "conflict_of_interest_declared": coi_declared,
            "conflict_of_interest_note": coi_note,
            "decided_at": decided_at,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return _create(space_dir, "decision", {
        "question": q,
        "decision": d,
        "rests_on": ids,
        "rationale": _clean(rationale),
        "open_risks": _clean(open_risks),
        "next_steps": _clean(next_steps),
        "revisit_if": _clean(revisit_if, 1000),
        "conflict_of_interest_declared": coi_declared,
        "conflict_of_interest_note": coi_note,
        "linked_mcda_id": _clean(linked_mcda_id, 64),
        "linked_cba_id": _clean(linked_cba_id, 64),
        "linked_debt_id": _clean(linked_debt_id, 64),
        "status_snapshot": snapshot,
        "snapshot_sha256": hashlib.sha256(canonical).hexdigest(),
        "tlp": strictest_tlp(levels).value,
        "decided_by": researcher or "researcher",
        "decided_at": decided_at,
    }, f"Decision: {d}\n")


# ---------------------------------------------------------------- payload

def load_reviews(space_dir: Path, vault: ResearchVault, for_export: bool = False) -> Dict[str, Any]:
    """Records for the app. Exports that leave this computer carry only AI challenges of shared
    hypotheses: names, comments of reviewers and decisions stay in the local app."""
    visible = set(vault.hypotheses)
    challenges = [c for c in _load(space_dir, "challenge") if c.get("hypothesis_id") in visible]
    if for_export:
        challenges = [c for c in challenges if c.get("tlp") != TLPLevel.RED.value]
        return {"challenges": challenges, "invitations": [], "responses": [], "decisions": [], "local_only": True}
    invitations = []
    for inv in _load(space_dir, "invitation"):
        inv = {k: v for k, v in inv.items() if k != "answer_key_sha256"}
        inv["file_available"] = inv.get("status") == "open" and bool(_load_token(space_dir, inv["id"]))
        invitations.append(inv)
    return {
        "challenges": challenges,
        "invitations": invitations,
        "responses": _load(space_dir, "response"),
        "decisions": _load(space_dir, "decision"),
        "local_only": False,
    }
