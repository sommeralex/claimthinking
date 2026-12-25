"""Check the quotes in a free-text AI answer against the archived pages (CT-B120, AGENTS.md §2.2).

A model that is asked to cite writes sentences in quotation marks that look verbatim and are not:
words changed, shortened or taken from another page. This module finds every quoted passage in an
answer, works out which source and page the answer names for it, and compares it with the archived
page text. Code decides, never the model.

A passage counts as word for word only if the page holds exactly these words. Three things may
differ, because they do not change what the page says: line breaks and hyphenation of the PDF, the
case of the first letter, and punctuation at the end. A gap that the answer shows ("...") is
accepted if every part stands on the same page in the same order; the result then says `elided`.

Status of a passage:
- `verified`: these words stand at the place the answer names (or, if it names none, at the place
  the result names).
- `unverified`, with a `reason`: `altered`, `wrong_page`, `wrong_source`, `not_found`,
  `unknown_source`, `no_text`, `no_source`, `project_text`.
- `project`: words of the researcher's own question or of a hypothesis or claim, not of a document.

One or two words in quotation marks are a term, not a quote, and are left out, unless they hold a
number or the source stands directly behind them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

from .graph import ResearchVault
from .models import PaperDocument
from .utils import normalize_for_quote_match

MIN_WORDS = 3
MIN_WORDS_SINGLE_MARKS = 4  # 'single marks' are mostly apostrophes and terms
SIMILAR_ENOUGH = 0.6
MAX_PAGE_TEXT = 400

_CLOSERS = {"“": "”", "„": "“”", "«": "»", "»": "«", '"': '"', "‘": "’", "‚": "‘’", "'": "'"}
_SINGLE = "‘‚'"
_WORD = re.compile(r"\w+(?:[.,'’-]\w+)*")
_GAP = re.compile(r"\s*(?:[\[(]\s*(?:…|\.{3,})\s*[\])]|…|\.{3,}|\.\s\.\s\.)\s*")
_PAGE_WORD = r"(?:(?:pages|page|pp|p|seiten|seite|sections?|abschnitte?)\.?|s\.)"
_PAGES = re.compile(
    rf"(?<!\w){_PAGE_WORD}\s*(\d{{1,5}}(?:\s*[-–—]\s*\d{{1,5}})?)((?:\s*(?:,|;|&|and|und)\s*{_PAGE_WORD}\s*\d{{1,5}})*)(?!\w)",
    re.IGNORECASE,
)
_UNKNOWN_SOURCE = re.compile(rf"[\[(]\s*([A-Za-z][\w:-]*\d[\w:-]*)\s*,?\s*{_PAGE_WORD}\s*(\d{{1,5}})", re.IGNORECASE)


@dataclass
class _Citation:
    start: int
    end: int
    source: str  # paper ID, or the name the answer uses for a source that is not in the project
    pages: List[int] = field(default_factory=list)
    known: bool = True


@dataclass
class _Passage:
    start: int
    end: int
    text: str  # without its quotation marks
    single: bool = False


def check_reply_quotes(reply: str, vault: ResearchVault, question: str = "") -> Dict[str, Any]:
    """Check every quoted passage of `reply`. Positions count UTF-16 units, as JavaScript does."""
    names = _source_names(vault)
    passages, titles = [], []
    for p in _find_passages(reply, vault, names):
        # A document title in quotation marks names a source; it is not a quote from it.
        (titles if _clean(p.text).lower() in names else passages).append(p)
    citations = _find_citations(reply, vault, names, passages)
    pages = _Pages(vault)
    results: List[Dict[str, Any]] = []
    for p in passages:
        cited, strength = _cited_by(p, citations, passages, reply)
        n_words = len(_WORD.findall(p.text))
        if n_words < (MIN_WORDS_SINGLE_MARKS if p.single else MIN_WORDS):
            has_number = any(ch.isdigit() for ch in p.text)
            if not n_words or not (strength == "next" or (cited and has_number)):
                continue
        res = _check(p.text, cited, strength in ("next", "before"), citations, pages, vault, question)
        res.update(start=_utf16(reply[: p.start]), end=_utf16(reply[: p.end]), text=reply[p.start : p.end])
        if cited:
            res["cited_source"] = cited[0].source
            res["cited_page"] = cited[0].pages[0] if cited[0].pages else None
        results.append(res)
    return {
        "quotes": results,
        "verified": sum(1 for r in results if r["status"] == "verified"),
        "unverified": sum(1 for r in results if r["status"] == "unverified"),
    }


def _utf16(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


# ---------------------------------------------------------------- finding the quoted passages


def _find_passages(reply: str, vault: ResearchVault, names: Dict[str, str]) -> List[_Passage]:
    code = [m.span() for m in re.finditer(r"```.*?(?:```|\Z)|`[^`\s]+`", reply, re.DOTALL)]

    def in_code(i: int) -> bool:
        return any(a <= i < b for a, b in code)

    out: List[_Passage] = []
    for block in re.finditer(r"(?:[^\n]|\n(?!\s*\n))+", reply):
        i, stop = block.start(), block.end()
        for quoted in re.finditer(r"(?m)^[ \t]*>.*(?:\n[ \t]*>.*)*", block.group()):
            a, b = block.start() + quoted.start(), block.start() + quoted.end()
            body = re.match(r"[\s>*_]*", reply[a:b])
            first = a + (body.end() if body else 0)
            if first >= b or reply[first] in _CLOSERS or in_code(first):
                continue  # empty, or quotation marks inside: found below
            end = _before_trailing_citation(reply, first, b, vault, names)
            if end > first:
                out.append(_Passage(first, end, reply[first:end]))
        taken = [(p.start, p.end) for p in out]
        while i < stop:
            hit = next((b for a, b in taken if a <= i < b), None)
            if hit is not None:
                i = hit
                continue
            if reply[i] not in _CLOSERS or in_code(i) or (i and reply[i - 1].isalnum()):
                i += 1
                continue
            limit = min([a for a, _ in taken if a > i], default=stop)
            end = _closing_mark(reply, i, limit)
            if end is None and reply[i] not in _SINGLE and i + 1 < limit and not reply[i + 1].isspace():
                # Never closed, for example because the answer was cut off: check what is there.
                end = _before_trailing_citation(reply, i + 1, limit, vault, names)
                if end > i + 1 and len(_WORD.findall(reply[i + 1 : end])) >= MIN_WORDS:
                    out.append(_Passage(i, end, reply[i + 1 : end]))
                    i = end
                    continue
                end = None
            if end is None:
                i += 1
                continue
            out.append(_Passage(i, end + 1, reply[i + 1 : end], single=reply[i] in _SINGLE))
            i = end + 1
    return sorted(out, key=lambda p: p.start)


def _closing_mark(text: str, start: int, stop: int) -> Optional[int]:
    mark = text[start]
    if start + 1 >= stop or (mark not in "«" and text[start + 1].isspace()):
        return None

    def closes(j: int) -> bool:
        return (mark == "«" or not text[j - 1].isspace()) and (j + 1 >= stop or not text[j + 1].isalnum())

    for closers in (_CLOSERS[mark], {"„": '"', "“": '“"'}.get(mark, "")):  # models mix the marks
        for j in range(start + 2, stop):
            if text[j] in closers and closes(j):
                return j
    return None


def _before_trailing_citation(reply: str, start: int, stop: int, vault: ResearchVault, names: Dict[str, str]) -> int:
    """End of a passage without closing mark: in front of the citation that follows it, if any."""
    first = next(iter(_find_citations(reply[start:stop], vault, names, [])), None)
    end = start + first.start if first else stop
    return start + len(reply[start:end].rstrip(" \t\n>[(—–-*_"))


# ---------------------------------------------------------------- finding what they cite


def _source_names(vault: ResearchVault) -> Dict[str, str]:
    """Lower-case ID or title -> paper ID."""
    names = {p.title.strip().lower(): pid for pid, p in vault.papers.items() if len(p.title.strip()) >= 12 and " " in p.title.strip()}
    names.update({pid.lower(): pid for pid in vault.papers})
    return names


def _page_numbers(match: "re.Match[str]") -> List[int]:
    found = [int(x) for x in re.findall(r"\d+", match.group(1))]
    if len(found) == 2 and 0 <= found[1] - found[0] <= 50:
        found = list(range(found[0], found[1] + 1))
    return found + [int(x) for x in re.findall(r"\d+", match.group(2) or "")]


def _find_citations(reply: str, vault: ResearchVault, names: Dict[str, str], passages: List[_Passage]) -> List[_Citation]:
    def quoted(i: int) -> bool:
        return any(p.start <= i < p.end for p in passages)

    out: List[_Citation] = []
    claims = {cid.lower(): c for cid, c in vault.claims.items()}
    keys = sorted({*names, *claims}, key=len, reverse=True)
    used: List[Tuple[int, int]] = []
    if keys:
        pattern = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, keys)) + r")(?![\w-])", re.IGNORECASE)
        for m in pattern.finditer(reply):
            if quoted(m.start()):
                continue
            key = m.group().lower()
            claim = claims.get(key)
            cit = _Citation(m.start(), m.end(), names.get(key) or (claim.source if claim else ""))
            gap = re.compile(r"[\s,;:()\[\]*_|\"“”]{0,6}").match(reply, m.end())
            after = _PAGES.match(reply, gap.end() if gap else m.end())
            before = re.search(rf"(?<!\w){_PAGE_WORD}\s*(\d{{1,5}})()\s*(?:of|in|from|von|aus|in der|des)?\s*(?:the\s+)?[\[(\"“„*_]*$", reply[max(0, m.start() - 40) : m.start()], re.IGNORECASE)
            if after and not quoted(after.start()):
                cit.pages, cit.end = _page_numbers(after), after.end()
            elif before:
                shift = max(0, m.start() - 40)
                cit.pages, cit.start = _page_numbers(before), shift + before.start()
            elif claim:
                cit.pages = [claim.page] if claim.page else []
            used.append((cit.start, cit.end))
            out.append(cit)
    for m in _UNKNOWN_SOURCE.finditer(reply):
        if not quoted(m.start(1)) and not any(a < m.end() and m.start(1) < b for a, b in used):
            used.append((m.start(1), m.end()))
            out.append(_Citation(m.start(1), m.end(), m.group(1), [int(m.group(2))], known=False))
    # "p. 12" alone means the source named last, or the only one the answer names.
    named = sorted(out, key=lambda c: c.start)
    for m in _PAGES.finditer(reply):
        if quoted(m.start()) or any(a < m.end() and m.start() < b for a, b in used):
            continue
        earlier = [c for c in named if c.end <= m.start()]
        base = earlier[-1] if earlier else named[0] if len({c.source for c in named}) == 1 else None
        if base:
            out.append(_Citation(m.start(), m.end(), base.source, _page_numbers(m), base.known))
    return sorted(out, key=lambda c: c.start)


# Between a quote and "its" citation stand at most a comma, brackets, a dash or a word such as "from".
_NEXT = re.compile(r"[\s>*_]*[,.;:]?[\s>*_]*(?:(?:[\[(|—–-]|\b(?:from|in|see|source|aus|siehe|quelle)\b:?)[\s*_]*)*", re.IGNORECASE)
_CHAIN = re.compile(r"[\s,;&()\[\]*_]*(?:and|und)?[\s\[(]*", re.IGNORECASE)


def _cited_by(p: _Passage, citations: List[_Citation], passages: List[_Passage], reply: str) -> Tuple[List[_Citation], str]:
    """The citation(s) the answer gives for a passage, and how clearly it does so.

    `next`: directly behind it. `before` / `after`: in the same sentence. `near`: in the same
    paragraph or in the heading above it. When it is not clear, the first of these counts; the
    result names the place where the words really stand, so a wrong guess stays visible.
    """
    others = [q for q in passages if q is not p]
    line_start = reply.rfind("\n", 0, p.start) + 1
    line_end = reply.find("\n", p.end)
    line_end = len(reply) if line_end < 0 else line_end

    def attached(a: _Passage) -> Optional[int]:
        """Index of the citation that stands directly behind passage `a`."""
        for k, c in enumerate(citations):
            if c.start < a.end:
                continue
            gap = reply[a.end : c.start]
            if len(gap) > 60 or not _NEXT.fullmatch(gap):
                return None
            marked = re.search(r"[\[(|—–]", gap)
            if "." in gap and not marked:
                return None  # a new sentence starts with this citation
            if "\n" in gap:
                own_start = reply.rfind("\n", 0, a.start) + 1
                if not marked or any(own_start <= d.start < a.start for d in citations):
                    return None
            return k
        return None

    k = attached(p)
    if k is not None:
        chain = [citations[k]]
        for c in citations[k + 1 :]:
            if not _CHAIN.fullmatch(reply[chain[-1].end : c.start]) or "\n" in reply[chain[-1].end : c.start]:
                break
            chain.append(c)
        return chain, "next"

    masked = list(reply)
    for a, b in [(q.start, q.end) for q in passages] + [(c.start, c.end) for c in citations]:
        masked[a:b] = "x" * (b - a)
    text = "".join(masked)
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)|\n", text)]
    s_start = max([e for e in ends if e <= p.start], default=0)
    s_end = min([e for e in ends if e >= p.end], default=len(reply))
    taken = {attached(q) for q in others if q.end <= p.start}
    free = [c for i, c in enumerate(citations) if i not in taken]

    before = [c for c in free if s_start <= c.start and c.end <= p.start]
    if before:
        return [before[-1]], "before"
    after = [c for c in free if p.end <= c.start and c.end <= s_end]
    if after:
        return [after[0]], "after"
    block_start = max([m.end() for m in re.finditer(r"\n[ \t]*\n", reply[: p.start])], default=0)
    head_end = len(reply[:block_start].rstrip())
    head_start = reply.rfind("\n", 0, head_end) + 1
    head = reply[head_start:head_end].strip("*_ ")
    from_heading = head_start if head.endswith(":") or head.startswith("#") else block_start
    near = [c for c in citations if from_heading <= c.start and c.end <= p.start]
    near += [c for c in free if p.end <= c.start and c.end <= line_end and line_start <= c.start]
    return ([near[-1] if near[-1].end <= p.start else near[0]], "near") if near else ([], "")


# ---------------------------------------------------------------- comparing with the pages


_SAME_MARKS = str.maketrans(
    {"‐": "-", "‑": "-", "‒": "-", "−": "-", "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
     '"': "'", "«": "'", "»": "'", "‚": "'", "*": None}  # fmt: skip
)


def _clean(text: str) -> str:
    text = _readable(text).translate(_SAME_MARKS)
    # "light-\ncurve" may be "lightcurve" or "light-curve", so hyphens between letters do not count.
    return re.sub(r"(?<=[^\W\d_])-\s?(?=[^\W\d_])", "", text)


def _readable(text: str) -> str:
    text = re.sub(r"\n[ \t]*>[ \t]?", "\n", text)  # a quote block that runs over several lines
    return normalize_for_quote_match(re.sub(r"(?<=\w)-[ \t]*\n\s*", "-", text))


def _exact(part: str) -> str:
    """Pattern for exactly these words: "8 percent" is not in "0.8 percent", "planet" not in "non-planet"."""
    head = part[0]
    first = f"[{re.escape(head.lower())}{re.escape(head.upper())}]" if len(head.upper()) == len(head.lower()) == 1 and head.isalpha() else re.escape(head)
    left = r"(?<!\w)(?<!\w-)" + (r"(?<!\d[.,])(?<![-+±<>≤≥~≈])" if head.isdigit() else "")
    right = r"(?!\w)(?!-\w)" + (r"(?![.,]\d)" if part[-1].isdigit() else "")
    return left + first + re.escape(part[1:]) + right


class _Quote:
    """What to look for: the whole passage, or its parts when the answer shows a gap."""

    def __init__(self, text: str) -> None:
        readable = _readable(text).replace("*", "")
        self.words = _WORD.findall(_clean(readable))
        self.ways: List[List[str]] = []
        whole = self._trim(readable)
        if whole:
            self.ways.append([whole])
        parts = [x for x in (self._trim(x) for x in _GAP.split(readable)) if x]
        if parts and parts != [whole] and all(len(_WORD.findall(x)) >= 2 for x in parts):
            self.ways.append(parts)
        self._patterns = [[re.compile(_exact(_clean(x))) for x in way] for way in self.ways]
        self.rare = [w.lower() for w in sorted(set(re.findall(r"[^\W_]+", readable)), key=len, reverse=True)[:3]]

    @staticmethod
    def _trim(text: str) -> str:
        return text.strip(" _").rstrip(".,;: ").lstrip(".,;: ")

    def find(self, page: str) -> Optional[Tuple[str, bool]]:
        """(longest stretch that stands on the page, whether words were left out)"""
        for way, patterns in zip(self.ways, self._patterns):
            pos = 0
            for pattern in patterns:
                m = pattern.search(page, pos)
                if not m:
                    break
                pos = m.end()
            else:
                return max(way, key=len), len(way) > 1
        return None


class _Pages:
    """Archived page texts, prepared once per answer."""

    def __init__(self, vault: ResearchVault) -> None:
        self.vault = vault
        self._ready: Dict[Tuple[str, int], str] = {}

    def text(self, paper: PaperDocument, index: int) -> str:
        key = (paper.id, index)
        if key not in self._ready:
            self._ready[key] = _clean(paper.pages[index].text or "")
        return self._ready[key]

    def find(self, quote: _Quote, source: str, pages: Optional[List[int]] = None) -> Optional[Dict[str, Any]]:
        paper = self.vault.papers.get(source)
        for index, page in enumerate(paper.pages if paper else []):
            if pages and page.page not in pages:
                continue
            hit = quote.find(self.text(paper, index))
            if hit:
                return {"source": source, "page": page.page, "sha256": paper.sha256, "page_text": hit[0], "elided": hit[1]}
        return None

    def find_anywhere(self, quote: _Quote, skip: str = "") -> Optional[Dict[str, Any]]:
        for pid in sorted(self.vault.papers):
            if pid == skip:
                continue
            # Preparing every page of a large library takes seconds; most pages lack even one long word.
            candidates = [p.page for p in self.vault.papers[pid].pages if any(w in (p.text or "").lower() for w in quote.rare)]
            hit = self.find(quote, pid, candidates) if candidates else None
            if hit:
                return hit
        return None

    def has_text(self, source: str, pages: List[int]) -> bool:
        """False if a cited page exists but holds no text, for example a scan without text recognition."""
        paper = self.vault.papers.get(source)
        cited = [p for p in (paper.pages if paper else []) if not pages or p.page in pages]
        return any((p.text or "").strip() for p in cited) if cited else bool(paper and paper.pages)

    def closest(self, quote: _Quote, source: str, pages: List[int]) -> Optional[Dict[str, Any]]:
        """The sentence (or two) of the cited page that comes closest, in the page's own words."""
        paper = self.vault.papers.get(source)
        wanted = [w.lower() for w in quote.words]
        best: Tuple[float, int, int, str] = (0.0, 0, 0, "")
        for page in paper.pages if paper else []:
            if pages and page.page not in pages:
                continue
            for para in re.split(r"\n\s*\n", page.text or ""):
                sentences = re.split(r"(?<=[.!?])\s+(?=[^a-zà-ÿ\s])", normalize_for_quote_match(para))
                for size in (1, 2):
                    for k in range(len(sentences) - size + 1):
                        text = " ".join(sentences[k : k + size])
                        words = [w.lower() for w in _WORD.findall(_clean(text))]
                        blocks = SequenceMatcher(None, wanted, words, autojunk=False).get_matching_blocks()
                        same = sum(b.size for b in blocks)
                        score = same / max(1, len(wanted))
                        if same >= 3 and (score, -len(text)) > best[:2]:
                            best = (score, -len(text), page.page, text)
        if best[0] < SIMILAR_ENOUGH:
            return None
        text = best[3] if len(best[3]) <= MAX_PAGE_TEXT else best[3][:MAX_PAGE_TEXT].rsplit(" ", 1)[0] + " …"
        return {"source": source, "page": best[2], "sha256": paper.sha256 if paper else "", "page_text": text}


def _project_text(quote: _Quote, vault: ResearchVault, question: str) -> Optional[str]:
    """Where the project itself uses these words: "question", or the ID of a hypothesis or claim."""
    if question and quote.find(_clean(question)):
        return "question"
    for hid in sorted(vault.hypotheses):
        h = vault.hypotheses[hid]
        if any(quote.find(_clean(t)) for t in (h.title, h.statement, h.falsification_criterion) if t):
            return hid
    for cid in sorted(vault.claims):
        if vault.claims[cid].statement and quote.find(_clean(vault.claims[cid].statement)):
            return cid
    return None


def _check(
    text: str,
    cited: List[_Citation],
    clearly_cited: bool,
    all_citations: List[_Citation],
    pages: _Pages,
    vault: ResearchVault,
    question: str,
) -> Dict[str, Any]:
    quote = _Quote(text)
    for c in cited:
        hit = pages.find(quote, c.source, c.pages) if c.known else None
        if hit:
            return {"status": "verified", **hit}

    project = _project_text(quote, vault, question)
    if project and not clearly_cited:
        return {"status": "project", "ref": project}

    if not cited:
        hit = pages.find_anywhere(quote)
        if hit:
            return {"status": "verified", **hit}
        for c in all_citations:
            close = pages.closest(quote, c.source, c.pages) if c.known else None
            if close:
                return {"status": "unverified", "reason": "altered", **close}
        return {"status": "unverified", "reason": "no_source"}

    first = cited[0]
    if first.known:
        hit = pages.find(quote, first.source)
        if hit:
            return {"status": "unverified", "reason": "wrong_page", **hit}
    hit = pages.find_anywhere(quote, skip=first.source)
    if hit:
        return {"status": "unverified", "reason": "wrong_source", **hit}
    if not first.known:
        return {"status": "unverified", "reason": "unknown_source"}
    for c in cited:
        close = pages.closest(quote, c.source, c.pages) if c.known else None
        if close:
            return {"status": "unverified", "reason": "altered", **close}
    if project:
        return {"status": "unverified", "reason": "project_text", "ref": project}
    if not pages.has_text(first.source, first.pages):
        return {"status": "unverified", "reason": "no_text"}
    return {"status": "unverified", "reason": "not_found"}
