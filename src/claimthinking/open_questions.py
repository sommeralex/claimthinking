"""Find places in the checked evidence where a new hypothesis is missing (CT-B40).

No AI takes part. Four rules look at quotes that were found word for word on their page and at the
links between quotes and hypotheses:

- ``numbers``:    two sources give numbers for the same quantity that cannot both be right;
- ``conflict``:   quotes speak for and against the same hypothesis, and no other standing hypothesis
                  accounts for both sides;
- ``bridge``:     quotes from different documents share a phrase, but no hypothesis and no page of the
                  project connects them (the open triangle of Swanson's literature-based discovery);
- ``one_source``: every quote that supports a hypothesis comes from one document.

A candidate is a question with its quoted basis, never a hypothesis. The researcher turns it into one,
alone or with the checked AI proposals of ``synthesis.py``. What a hypothesis already connects is
listed separately with the reason, so the rules can be followed and nothing disappears silently.

Phrases, not single words, form a bridge: on the demo projects single shared words were mostly noise
("sigma", "percent", "reveals"). The researcher's own concept files count as phrases too.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .ai_providers import strictest_tlp
from .graph import ResearchVault
from .linter import lint_vault
from .models import HypothesisStatus
from .search import search_terms
from .synthesis import is_verified_finding, proposals_dir
from .utils import dump_frontmatter, parse_frontmatter

KINDS = ("numbers", "conflict", "bridge", "one_source")
MAX_BRIDGE_QUOTES = 6  # a phrase in more quotes than this is the topic of the project, not a bridge
SET_ASIDE_FILE = "_set_aside.md"  # in proposals/; load_proposals() reads only P-*.md
_ID_TOKEN = re.compile(r"[\w:-]+")


# ---------------------------------------------------------------- phrases

@lru_cache(maxsize=100_000)
def _stem(word: str) -> str:
    """The form under which a word is compared; empty for small words, numbers and single letters."""
    terms = search_terms(word)
    if len(terms) != 1 or terms[0].word.isdigit() or len(terms[0].word) < 3:
        return ""
    return terms[0].stem or terms[0].word


def phrases(text: str) -> Dict[str, str]:
    """Phrases of a text: comparison key -> wording as written.

    Two topic words next to each other ("transit depth"), an abbreviation ("TESS"), or a long word
    written with a capital inside a sentence, which covers German compound nouns ("Lichtschwerpunkt").
    """
    out: Dict[str, str] = {}
    for part in re.split(r"[.,;:()\[\]!?\"“”„\n]+", text):
        words = re.findall(r"\w+", part)
        stems = [_stem(w) for w in words]
        for i, (word, stem) in enumerate(zip(words, stems)):
            if not stem:
                continue
            if (len(word) >= 3 and word.isupper()) or (i > 0 and word[0].isupper() and len(word) >= 9):
                out.setdefault(stem, word)
            if i + 1 < len(words) and stems[i + 1]:
                out.setdefault(f"{stem} {stems[i + 1]}", f"{word} {words[i + 1]}")
    return out


# ---------------------------------------------------------------- what is linked already

class _Evidence:
    """The usable quotes of a project and what every hypothesis already does with them."""

    def __init__(self, vault: ResearchVault) -> None:
        self.vault = vault
        self.claims = {cid: c for cid, c in sorted(vault.claims.items()) if is_verified_finding(c)}
        self.supports: Dict[str, Set[str]] = defaultdict(set)     # hypothesis -> quotes for it
        self.contradicts: Dict[str, Set[str]] = defaultdict(set)  # hypothesis -> quotes against it
        self.uses: Dict[str, Set[str]] = defaultdict(set)         # hypothesis -> quotes linked in any way
        for cid, c in self.claims.items():
            for hid in c.supports:
                self.supports[hid].add(cid)
            for hid in c.contradicts:
                self.contradicts[hid].add(cid)
            for hid in [*c.supports, *c.contradicts, *c.requires]:
                self.uses[hid].add(cid)
        # A hypothesis written from quotes (by hand or from an AI proposal) names them in its text.
        self.names: Dict[str, Set[str]] = {}
        for hid, h in vault.hypotheses.items():
            text = " ".join([*h.toulmin.grounds, *h.source_refs, h.author_context])
            self.names[hid] = {t for t in _ID_TOKEN.findall(text) if t in self.claims}
            self.uses[hid] |= self.names[hid] | (set(h.neutral_claims) & set(self.claims))
        self.standing = [
            hid for hid, h in sorted(vault.hypotheses.items()) if h.status != HypothesisStatus.REFUTED
        ]

    def accounted_for_by(self, a: str, b: str, but_not: str = "") -> List[str]:
        """Standing hypotheses that both quotes support, or that were written from both."""
        return [
            hid for hid in self.standing
            if hid != but_not and {a, b} <= (self.supports[hid] | self.names[hid])
        ]

    def judged_together_by(self, a: str, b: str) -> List[str]:
        """Any hypothesis, also a refuted one, that already deals with both quotes."""
        return [hid for hid in sorted(self.vault.hypotheses) if {a, b} <= self.uses[hid]]


def _question(ev: _Evidence, kind: str, about: str, title: str, question: str, found: str,
              claims: Iterable[str], hypotheses: Iterable[str] = (), against: Iterable[str] = (),
              connected: str = "") -> Dict[str, Any]:
    cids, hids = sorted(set(claims)), sorted(set(hypotheses))
    items = [ev.claims[c].tlp for c in cids] + [ev.vault.hypotheses[h].tlp for h in hids]
    # The id follows from the basis: a question that was set aside comes back when its evidence changes.
    key = "|".join([kind, about, *cids])
    return {
        "id": f"Q-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]}",
        "kind": kind,
        "title": title,
        "question": question,
        "found": found,
        "claims": cids,
        "against": sorted(set(against)),
        "hypotheses": hids,
        "tlp": strictest_tlp(items).value,
        "connected": connected,  # empty: open; otherwise what already connects the quotes
    }


def _and(items: Iterable[str]) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _named(ev: _Evidence, hid: str) -> str:
    return f"{hid} “{ev.vault.hypotheses[hid].title}”"


# ---------------------------------------------------------------- the four rules

def _numbers(ev: _Evidence) -> List[Dict[str, Any]]:
    out = []
    for quantity, data in sorted((lint_vault(ev.vault).get("quantity_intervals") or {}).items()):
        name = quantity.replace("_", " ")
        for clash in data["conflicts"]:
            a, b = clash.get("claim_a"), clash.get("claim_b")
            if a not in ev.claims or b not in ev.claims:
                continue  # a unit problem, or a quote that was not found on its page: Check reports those
            by = ev.accounted_for_by(a, b)
            out.append(_question(
                ev, "numbers", quantity,
                f"Two numbers for “{name}” do not fit together",
                "What would have to be true for both measurements to be right?",
                f"The ranges in {a} and {b} do not overlap.",
                [a, b], connected=f"{_and(by)} is supported by both." if by else "",
            ))
    return out


def _conflicts(ev: _Evidence) -> List[Dict[str, Any]]:
    out = []
    for hid in ev.standing:
        pros, cons = ev.supports[hid], ev.contradicts[hid]
        if not pros or not cons:
            continue
        open_pairs, by = [], set()
        for a in sorted(pros):
            for b in sorted(cons - {a}):
                others = ev.accounted_for_by(a, b, but_not=hid)
                by.update(others)
                if not others:
                    open_pairs.append((a, b))
        pairs = open_pairs or [(a, b) for a in pros for b in cons if a != b]
        if not pairs:
            continue
        against = {b for _, b in pairs}
        out.append(_question(
            ev, "conflict", hid,
            f"Quotes speak for and against {_named(ev, hid)}",
            "What else could be true, so that all of these quotes hold?",
            "No other hypothesis accounts for both sides (refuted ones do not count)." if open_pairs
            else "Other hypotheses account for both sides.",
            {a for a, _ in pairs} | against, [hid], against=against,
            connected="" if open_pairs else f"{_and(sorted(by))} account{'s' if len(by) == 1 else ''} for both sides.",
        ))
    for cid, c in ev.claims.items():  # one quote recorded as contradicting another
        for other in c.contradicts:
            if other != cid and other in ev.claims and not (cid > other and cid in ev.claims[other].contradicts):
                by = ev.accounted_for_by(cid, other)
                out.append(_question(
                    ev, "conflict", "", f"{cid} contradicts {other}",
                    "Under which condition could both quotes hold?",
                    "You recorded that one quote contradicts the other.",
                    [cid, other], against=[other], connected=f"{_and(by)} accounts for both." if by else "",
                ))
    return out


def _pages_naming(vault: ResearchVault, wanted: Set[str]) -> Dict[str, Set[Tuple[str, int]]]:
    """Wanted phrase -> the pages it occurs on."""
    where: Dict[str, Set[Tuple[str, int]]] = defaultdict(set)
    if not wanted:
        return where
    for p in vault.papers.values():
        for page in p.pages:
            for key in wanted & phrases(page.text).keys():
                where[key].add((p.id, page.page))
    return where


def _bridges(ev: _Evidence) -> Tuple[List[Dict[str, Any]], List[str]]:
    said = {cid: phrases(c.quote) for cid, c in ev.claims.items()}
    for concept in ev.vault.concepts.values():  # a concept the researcher named is a phrase as well
        stems = {s for s in map(_stem, re.findall(r"\w+", concept["title"])) if s}
        for cid, c in ev.claims.items():
            if stems and stems <= {_stem(w) for w in re.findall(r"\w+", c.quote)}:
                said[cid].setdefault(" ".join(sorted(stems)) if len(stems) > 1 else next(iter(stems)), concept["title"])

    users: Dict[str, List[str]] = defaultdict(list)
    for cid, found in said.items():
        for key in found:
            users[key].append(cid)
    pairs: Dict[str, List[Tuple[str, str]]] = {}
    too_common = []
    for key, cids in sorted(users.items()):
        if len({ev.claims[c].source for c in cids}) < 2:
            continue
        if len(cids) > MAX_BRIDGE_QUOTES:
            too_common.append(said[cids[0]][key])
            continue
        loose = [
            (a, b) for a, b in combinations(cids, 2)
            if ev.claims[a].source != ev.claims[b].source
            and ev.claims[a].quote.strip() != ev.claims[b].quote.strip()  # the same text filed twice
            and not ev.judged_together_by(a, b)
        ]
        if loose:
            pairs[key] = loose

    def own(a: str, b: str) -> Set[str]:
        return set(said[a]) - set(said[b])

    pages = _pages_naming(ev.vault, {k for ps in pairs.values() for a, b in ps for k in own(a, b) | own(b, a)})
    groups: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    for key, loose in pairs.items():
        open_pairs, met_on = [], set()
        for a, b in loose:
            on_a = set().union(*(pages[k] for k in own(a, b)))
            on_b = set().union(*(pages[k] for k in own(b, a)))
            if on_a & on_b:
                met_on |= on_a & on_b
            else:
                open_pairs.append((a, b))
        quotes = tuple(sorted({c for pair in (open_pairs or loose) for c in pair}))
        group = groups.setdefault(quotes, {"names": [], "met_on": set(), "open": False})
        group["names"].append(said[quotes[0]][key])
        group["open"] = group["open"] or bool(open_pairs)
        group["met_on"] |= met_on
    out = []
    for quotes, group in groups.items():
        name = _and([f"“{n}”" for n in group["names"][:3]])
        on = sorted(group["met_on"])[:1]
        out.append(_question(
            ev, "bridge", "",
            f"{name} appear{'s' if len(group['names']) == 1 else ''} in quotes that are not connected yet",
            "Do these findings have something to do with each other?",
            "They come from different documents. No hypothesis deals with them together, and no page of this "
            "project uses the wording of both.",
            quotes, connected="" if group["open"] else f"{on[0][0]} p.{on[0][1]} already uses the wording of both.",
        ))
    return sorted(out, key=lambda q: (len(q["claims"]), q["claims"])), sorted(too_common)


def _one_source(ev: _Evidence) -> List[Dict[str, Any]]:
    out = []
    for hid in ev.standing:
        pros = sorted(ev.supports[hid])
        sources = {ev.claims[c].source for c in pros}
        if len(sources) != 1:
            continue
        source = next(iter(sources))
        out.append(_question(
            ev, "one_source", hid,
            f"Support for {_named(ev, hid)} comes from one document",
            "Does it hold in general, or only under the conditions of this document?",
            f"{_and(pros)} {'is' if len(pros) == 1 else 'are'} all from {source}." if len(pros) > 1
            else f"{pros[0]} from {source} is the only quote that supports it.",
            pros, [hid],
        ))
    return out


# ---------------------------------------------------------------- set aside

def load_set_aside(space_dir: Path) -> Dict[str, Dict[str, str]]:
    path = proposals_dir(space_dir) / SET_ASIDE_FILE
    if not path.is_file():
        return {}
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    rows = meta.get("set_aside")
    out = {}
    for row in rows if isinstance(rows, list) else []:
        qid, _, rest = str(row).partition(" | ")
        when, _, who = rest.partition(" | ")
        out[qid.strip()] = {"when": when.strip(), "who": who.strip()}
    return out


def set_aside(space_dir: Path, question_id: str, researcher: str, undo: bool = False) -> None:
    """Remember that the researcher does not want to see a question now (or take that back)."""
    if not re.fullmatch(r"Q-[0-9a-f]{10}", question_id or ""):
        raise ValueError("Unknown question.")
    rows = load_set_aside(space_dir)
    if undo:
        rows.pop(question_id, None)
    else:
        who = re.sub(r"[\s|]+", " ", researcher).strip() or "researcher"
        rows[question_id] = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "who": who}
    path = proposals_dir(space_dir) / SET_ASIDE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"set_aside": [f"{qid} | {r['when']} | {r['who']}" for qid, r in sorted(rows.items())]}
    path.write_text(
        dump_frontmatter(meta, "Open questions the researcher set aside. Delete a line to see it again.\n"),
        encoding="utf-8",
    )


# ---------------------------------------------------------------- all together

def find_open_questions(vault: ResearchVault, space_dir: Optional[Path] = None) -> Dict[str, Any]:
    ev = _Evidence(vault)
    bridges, too_common = _bridges(ev)
    found = [*_numbers(ev), *_conflicts(ev), *bridges, *_one_source(ev)]
    aside = load_set_aside(space_dir) if space_dir else {}
    return {
        "open": [q for q in found if not q["connected"] and q["id"] not in aside],
        "connected": [q for q in found if q["connected"]],
        "set_aside": [q for q in found if not q["connected"] and q["id"] in aside],
        "too_common": too_common,
        "checked_quotes": len(ev.claims),
        "left_out_quotes": len(vault.claims) - len(ev.claims),
        "documents": len({c.source for c in ev.claims.values()}),
    }
