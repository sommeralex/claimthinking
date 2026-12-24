"""What an AI program connected over MCP may read (CT-B101, AGENTS.md section 2.4).

The MCP server cannot see where the program's AI runs, and many run in the cloud. So every program
gets public items (`TLP:CLEAR`) only, until the researcher allows more for that program. The
decision says who made it, when, up to which level and where the program's AI runs; it can be
withdrawn at any time and then counts from the next request on.

A program is known by the name it gives when it connects. That name is not proof: the rule keeps a
program from being handed private text without a decision, it does not stop a hostile program that
runs on this computer and could read the files itself.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Set, Tuple

from .collab import record_agent_event
from .graph import ResearchVault, _build_graph_topology
from .models import TLPLevel
from .privacy import strictest_tlp
from .sessions import _atomic_write_json

PUBLIC = TLPLevel.CLEAR
_LOOSEST_FIRST = [TLPLevel.CLEAR, TLPLevel.GREEN, TLPLevel.AMBER, TLPLevel.RED]


class AccessInputError(ValueError):
    """The decision is not complete. The message is a plain sentence for the researcher."""


def may_read(allowed: TLPLevel, level: Any) -> bool:
    return _LOOSEST_FIRST.index(strictest_tlp([level])) <= _LOOSEST_FIRST.index(allowed)


# ---------------------------------------------------------------- decisions

# Two files, because two programs write: the MCP server notes who connected, the Studio or the
# command line keeps the decisions. With one file, a note could bring back a withdrawn decision.
def _decisions_file(vault_dir: Path) -> Path:
    return Path(vault_dir) / ".claimthinking" / "mcp_access.json"


def _seen_file(vault_dir: Path) -> Path:
    return Path(vault_dir) / ".claimthinking" / "mcp_seen.json"


def _read(path: Path) -> Dict[str, Dict[str, Any]]:
    """An unreadable file means: nothing was allowed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def clean_client_name(raw: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(raw or ""))).strip()[:80]


def allowed_level(vault_dir: Path, client: str) -> TLPLevel:
    raw = (_read(_decisions_file(vault_dir)).get(client) or {}).get("level") if client else None
    return next((lvl for lvl in TLPLevel if lvl.value == raw), PUBLIC)


def note_connection(vault_dir: Path, client: str) -> None:
    if not client:
        return
    seen = _read(_seen_file(vault_dir))
    seen[client] = {"last_connected": datetime.now(timezone.utc).isoformat()}
    try:
        _atomic_write_json(_seen_file(vault_dir), seen)
    except OSError:
        pass  # a folder that cannot be written must not stop the connection; only the list misses it


def list_access(vault_dir: Path) -> List[Dict[str, Any]]:
    """Every program that connected or has a decision, with what it may read."""
    seen, decisions = _read(_seen_file(vault_dir)), _read(_decisions_file(vault_dir))
    return [
        {
            "client": name,
            "last_connected": (seen.get(name) or {}).get("last_connected", ""),
            **{k: (decisions.get(name) or {}).get(k, "") for k in ("place", "allowed_by", "allowed_at")},
            "level": allowed_level(vault_dir, name).value,
        }
        for name in sorted(set(seen) | set(decisions), key=str.lower)
    ]


def allow(vault_dir: Path, client: str, level: str, place: str, researcher: str) -> None:
    client, place = clean_client_name(client), clean_client_name(place)
    if not client:
        raise AccessInputError("Say which program this decision is for.")
    if level not in {lvl.value for lvl in TLPLevel}:
        raise AccessInputError("Choose what the program may read.")
    if level == PUBLIC.value:
        revoke(vault_dir, client, researcher)
        return
    if not place:
        raise AccessInputError("Say where the AI of this program runs, for example: this computer, or the name of the provider.")
    decisions = _read(_decisions_file(vault_dir))
    decisions[client] = {
        "level": level, "place": place, "allowed_by": researcher or "researcher",
        "allowed_at": datetime.now(timezone.utc).isoformat(),
    }
    _atomic_write_json(_decisions_file(vault_dir), decisions)
    record_agent_event(vault_dir, researcher, "mcp_access_allowed", f"{client} may read up to {level}. Its AI runs: {place}",
                       agent_client=client, tlp=level)


def revoke(vault_dir: Path, client: str, researcher: str) -> None:
    client = clean_client_name(client)
    decisions = _read(_decisions_file(vault_dir))
    if decisions.pop(client, None) is None:
        return
    _atomic_write_json(_decisions_file(vault_dir), decisions)
    record_agent_event(vault_dir, researcher, "mcp_access_withdrawn", f"{client} may read public items only", agent_client=client)


# ---------------------------------------------------------------- the view a program gets

def restrict_vault(vault: ResearchVault, allowed: TLPLevel) -> Tuple[ResearchVault, Dict[str, int]]:
    """A copy of the project without the items above `allowed`, and how many of each kind are left out.

    Whatever is built from the copy cannot show a private item. References to left-out items are
    removed as well; a reference to something that never existed stays, so the linter still finds it.
    """
    papers = {k: p for k, p in vault.papers.items() if may_read(allowed, p.tlp)}
    claims = {
        k: c for k, c in vault.claims.items()
        if may_read(allowed, c.tlp) and (c.source in papers or c.source not in vault.papers)  # a quote is as private as its document
    }
    hypotheses = {k: h for k, h in vault.hypotheses.items() if may_read(allowed, h.tlp)}
    concepts = {k: c for k, c in vault.concepts.items() if may_read(allowed, c.get("tlp"))}
    rules_ok = may_read(allowed, vault.maxims_tlp)
    withheld = {
        "documents": len(vault.papers) - len(papers),
        "quotes": len(vault.claims) - len(claims),
        "hypotheses": len(vault.hypotheses) - len(hypotheses),
        "concepts": len(vault.concepts) - len(concepts),
        "research rules": 0 if rules_ok else len(vault.maxims),
    }
    hidden: Set[str] = (
        (set(vault.papers) - set(papers)) | (set(vault.claims) - set(claims))
        | (set(vault.hypotheses) - set(hypotheses)) | (set(vault.concepts) - set(concepts))
    )

    def known(ids: Iterable[str]) -> List[str]:
        return [i for i in ids if i not in hidden]

    def names_hidden(text: str) -> bool:
        return any(re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", text) for i in hidden)

    new = ResearchVault(root=vault.root, maxims=list(vault.maxims) if rules_ok else [], maxims_tlp=vault.maxims_tlp, project_id=vault.project_id, space_kind=vault.space_kind)
    new.papers = {k: copy.copy(p) for k, p in papers.items()}
    new.claims = {
        k: replace(c, supports=known(c.supports), contradicts=known(c.contradicts), requires=known(c.requires), measures=known(c.measures))
        for k, c in claims.items()
    }
    new.hypotheses = {
        k: replace(
            h,
            supporting_claims=known(h.supporting_claims), contradicting_claims=known(h.contradicting_claims),
            neutral_claims=known(h.neutral_claims), depends_on=known(h.depends_on), conflicts_with=known(h.conflicts_with),
            derived_from=known(h.derived_from), source_refs=[r for r in h.source_refs if not names_hidden(r)],
            toulmin=replace(h.toulmin, grounds=[g for g in h.toulmin.grounds if not names_hidden(str(g))]),
        )
        for k, h in hypotheses.items()
    }
    new.concepts = {k: {**c, "links": known(c.get("links") or [])} for k, c in concepts.items()}
    _build_graph_topology(new)
    return new, withheld


def withheld_notice(withheld: Dict[str, int]) -> str:
    """Said with every answer: without it, an AI would take a partial view for the whole project."""
    parts = [f"{n} {kind if n != 1 else {'hypotheses': 'hypothesis'}.get(kind, kind[:-1])}" for kind, n in withheld.items() if n]
    if not parts:
        return ""
    return (
        "PRIVACY: this connection may not read everything. Left out: " + ", ".join(parts) + ". Rankings, checks and "
        "'nothing found' only cover the rest, and something you cannot find may be among the items left out. Say so in your answer. "
        "The researcher can allow more for this program in Claimthinking under Settings."
    )
