"""When does a page hold exactly these words? One answer for claims and for AI replies (CT-B121).

A plain substring search is not enough: it finds "0.8 percent" in "10.8 percent" and "planetary" in
"non-planetary". On the other hand the same words can look different on a page: a PDF breaks
"light-curve" at the line end, uses one sign for "fi", or sets a longer minus.

`comparable()` removes the differences that do not change the words; `exact_words()` finds a
passage only where it begins and ends with a whole word and a whole number.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .utils import normalize_for_quote_match

_HYPHENS = str.maketrans("‐‑‒–−", "-----")  # also the minus sign
_SAME_MARKS = str.maketrans(
    {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
     '"': "'", "«": "'", "»": "'", "‚": "'"}  # fmt: skip
)
# An em dash joins two parts of a sentence ("a dip—caused by dust"); a hyphen joins one word.
_SENTENCE_DASH = re.compile(r"[ \t]*(?:—|-{2,})[ \t]*")


def readable(text: str) -> str:
    """The text on one line, as shown to people."""
    return normalize_for_quote_match(_SENTENCE_DASH.sub(" - ", (text or "").translate(_HYPHENS)))


def comparable(text: str) -> str:
    """The text in the form in which it is compared."""
    text = readable(text).translate(_SAME_MARKS)
    text = re.sub(r"(?<=\w)- (?=\w)", "-", text)  # broken at the line end
    # "light-\ncurve" may be "lightcurve" or "light-curve", so hyphens between letters do not count.
    return re.sub(r"(?<=[^\W\d_])-(?=[^\W\d_])", "", text)


def exact_words(part: str, first_letter_free: bool = False) -> str:
    """Pattern for exactly these words, from a whole word or number to a whole word or number."""
    head, tail = part[0], part[-1]
    first = re.escape(head)
    if first_letter_free and head.isalpha() and len(head.upper()) == len(head.lower()) == 1:
        first = f"[{re.escape(head.lower())}{re.escape(head.upper())}]"
    left = r"(?<!\w)(?<!\w-)" if re.match(r"\w", head) else ""
    if head.isdigit():
        left += r"(?<!\d[.,])(?<![-+±<>≤≥~≈])"  # a sign in front belongs to the number
    right = r"(?!\w)(?!-\w)" if re.match(r"\w", tail) else ""
    if tail.isdigit():
        right += r"(?![.,]\d)"
    return left + first + re.escape(part[1:]) + right


def find_passage(quote: str, page: str) -> Optional[Tuple[int, int]]:
    """Where `quote` stands in `readable(page)`, or None. Case and punctuation must agree."""
    wanted = readable(quote)
    if not wanted:
        return None
    text = readable(page)
    m = re.search(exact_words(wanted), text)  # the usual case, without any conversion
    if m:
        return m.span()
    m = re.search(exact_words(comparable(quote)), comparable(page)) if comparable(quote) else None
    if not m:
        return None
    positions = _positions(text)
    return positions[m.start()], positions[m.end() - 1] + 1


def _positions(text: str) -> List[int]:
    """For every character of `comparable(text)` its place in `text`, which must be `readable()`."""
    out: List[int] = []
    i, n = 0, len(text)
    word = re.compile(r"\w")
    while i < n:
        ch = text[i].translate(_SAME_MARKS)
        if ch == "-" and i and word.match(text[i - 1]):
            j = i + 1
            if text[j : j + 1] == " " and word.match(text, j + 1):
                j += 1
            if word.match(text, j):
                if not (_letter(text[i - 1]) and _letter(text[j])):
                    out.append(i)
                i = j
                continue
        out.extend([i] * len(ch))
        i += 1
    return out


def _letter(ch: str) -> bool:
    return bool(re.match(r"[^\W\d_]", ch))
