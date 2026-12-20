"""Paragraph-exact text from PDFs (CT-B61): reading order, columns and paragraphs from positions.

A PDF stores glyphs at positions, not paragraphs. pypdf returns the words of a page without the
gaps between paragraphs, so every page became one paragraph, and a hypothesis could only point at
a page. Here pypdfium2 (BSD/Apache, optional) gives each character with its box, and plain rules
put them back together:

1. characters -> line pieces (split at line ends and at wide gaps);
2. line pieces -> flows: columns are read top to bottom, left to right; a line across the whole
   page (title, wide caption) ends the columns above it;
3. lines -> paragraphs: a larger gap, another font size, a first-line indent, a hanging indent, or
   a line that ends although the next word would still have fitted.

The rules only decide order and breaks. They never add, drop or change a word: quotes are checked
against this text. Everything below `page_segments` works on plain numbers and needs no library.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from typing import Any, List, Sequence, Tuple

try:
    import pypdfium2 as pdfium  # type: ignore
    import pypdfium2.raw as pdfium_c  # type: ignore
except ImportError:  # pragma: no cover - optional, pypdf is the fallback
    pdfium = None
    pdfium_c = None

RULES_VERSION = 1
# PDFium is not thread-safe and the app answers requests in threads: one document at a time.
_PDFIUM_LOCK = threading.Lock()
_LIGATURES = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl", 0xFB05: "st", 0xFB06: "st"}
_LINE_END_HYPHEN = 0x02  # PDFium's mark for a hyphen at the end of a line
_SENTENCE_END = re.compile(r"[.!?:;][\"'”’)\]]*$")
_LIST_MARK = re.compile(r"^(?:[•▪◦‣●■]|[–—-]\s|\(?(?:\d{1,3}|[a-zA-Z]|[ivx]{1,4})[.)]\s|\[\d{1,3}\])")
_BULLET = re.compile(r"^[•▪◦‣●■]")


@dataclass
class Segment:
    """A piece of one line. x grows to the right, y grows upwards (PDF coordinates)."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float = 0.0  # height of a typical character, stands for the font size
    first_word: float = 0.0  # width of the first word
    rotated: bool = False

    def __post_init__(self) -> None:
        self.size = self.size or (self.y1 - self.y0)
        if not self.first_word:
            first = self.text.split(" ", 1)[0]
            self.first_word = (self.x1 - self.x0) * len(first) / max(1, len(self.text))

    @property
    def width(self) -> float:
        return self.x1 - self.x0


# ---------------------------------------------------------------- 1. characters -> line pieces

def _turn(box: Tuple[float, float, float, float], rotation: int) -> Tuple[float, float, float, float]:
    """Box as the reader sees it on a page with a /Rotate entry (only relative positions matter)."""
    x0, y0, x1, y1 = box
    if rotation == 90:
        return y0, -x1, y1, -x0
    if rotation == 180:
        return -x1, -y1, -x0, -y0
    if rotation == 270:
        return -y1, x0, -y0, x1
    return box


def segments_from_chars(chars: Sequence[Tuple[str, Tuple[float, float, float, float]]]) -> List[Segment]:
    """Group characters in reading order into line pieces; `"\\n"` ends a line."""
    out: List[Segment] = []
    text: List[str] = []
    boxes: List[Tuple[float, float, float, float]] = []
    first_word_end = None

    def flush() -> None:
        nonlocal text, boxes, first_word_end
        joined = "".join(text).strip()
        if joined and boxes:
            x0, x1 = min(b[0] for b in boxes), max(b[2] for b in boxes)
            size = median(b[3] - b[1] for b in boxes)
            # A typical character sets the line's height: one tall symbol must not glue two lines.
            mid = median((b[1] + b[3]) / 2 for b in boxes)
            out.append(Segment(joined, x0, mid - size / 2, x1, mid + size / 2, size, (first_word_end or x1) - x0))
        text, boxes, first_word_end = [], [], None

    for ch, box in chars:
        if ch == "\n":
            flush()
            continue
        if ch.isspace():
            if text and not text[-1].isspace():
                text.append(" ")
                if first_word_end is None and boxes:
                    first_word_end = max(b[2] for b in boxes)
            continue
        if boxes:
            last = boxes[-1]
            height = max(last[3] - last[1], box[3] - box[1], 0.1)
            apart = min(last[3], box[3]) - max(last[1], box[1]) < -0.2 * height
            back = box[0] < last[0] - 2 * height  # next line, although no line end was reported
            if apart or back or box[0] - last[2] > 0.9 * height:
                flush()
        text.append(ch)
        boxes.append(box)
    flush()
    return out


def page_segments(page: Any) -> List[Segment]:
    """Line pieces of one PDFium page."""
    import ctypes

    textpage = page.get_textpage()
    try:
        raw, count, rotation = textpage.raw, textpage.count_chars(), page.get_rotation()
        rect = pdfium_c.FS_RECTF()
        ref = ctypes.byref(rect)
        level: List[Tuple[str, Tuple[float, float, float, float]]] = []
        turned: List[Tuple[str, Tuple[float, float, float, float]]] = []
        target = level
        high = 0
        at_start = True
        for i in range(count):
            code = pdfium_c.FPDFText_GetUnicode(raw, i)
            if 0xD800 <= code < 0xDC00:  # first half of a character outside the basic plane
                high = code
                continue
            if 0xDC00 <= code < 0xE000:
                code = 0x10000 + ((high - 0xD800) << 10) + (code - 0xDC00) if high else 0
                high = 0
            if code in (10, 13):
                target.append(("\n", (0, 0, 0, 0)))
                at_start = True
                continue
            if code == _LINE_END_HYPHEN or code == 0xFFFE:
                code = 0x2D
            if code < 32 and code != 9 or code == 0xFFFF:
                continue
            if at_start and not chr(code).isspace():
                angle = pdfium_c.FPDFText_GetCharAngle(raw, i)  # 0 .. 2 pi, -1 = unknown
                upright = angle < 0 or min(angle, abs(6.2832 - angle)) < 0.2 or rotation != 0
                target, at_start = (level if upright else turned), False
            if not pdfium_c.FPDFText_GetLooseCharBox(raw, i, ref):
                continue
            box = _turn((rect.left, rect.bottom, rect.right, rect.top), rotation)
            target.append((_LIGATURES.get(code) or chr(code), box))
    finally:
        textpage.close()
    out = segments_from_chars(level)
    side = re.sub(r"\s+", " ", "".join(c for c, _ in turned)).strip()
    if side:  # text printed sideways in the margin (arXiv stamp): kept, after everything else
        out.append(Segment(side, 0, 0, 1, 1, 1, 1, rotated=True))
    return out


# ---------------------------------------------------------------- 2. line pieces -> flows

def _is_column(side: Sequence[Segment], text_width: float) -> bool:
    """Lines of running text, not table cells, axis labels or equation numbers."""
    if len(side) < 2:
        return False
    extent = max(s.x1 for s in side) - min(s.x0 for s in side)
    if extent < 0.2 * text_width:
        return False
    if sum(s.width >= 0.8 * extent and len(s.text) >= 25 for s in side) >= 3:
        return True  # full lines of text, perhaps with a table in the same column
    return median(s.width for s in side) >= 0.5 * extent and median(len(s.text) for s in side) >= 12


def _bands(segs: Sequence[Segment], x: float, size: float) -> List[Tuple[str, List[Segment]]]:
    """Cut the page at the height of every line that crosses `x`; between them lie the columns.

    `x` is the left edge of the right column. A page number centred in the gap belongs to neither.
    """
    out: List[Tuple[str, List[Segment]]] = []
    for s in sorted(segs, key=lambda s: -s.y1):
        in_gap = len(s.text) <= 6 and x - 0.8 * size < s.x1 <= x
        kind = "across" if s.x0 < x < s.x1 or in_gap else "columns"
        if not out or out[-1][0] != kind:
            out.append((kind, []))
        out[-1][1].append(s)
    return out


def _find_gutter(segs: Sequence[Segment]) -> float:
    """Left edge of the right column where the page splits best into two columns of text, or 0."""
    text_width = max(s.x1 for s in segs) - min(s.x0 for s in segs)
    size = median(s.size for s in segs)
    best, best_x = float("-inf"), 0.0
    for left_edge in sorted({round(s.x0, 1) for s in segs}):
        x, inside, across = left_edge - 0.1, 0, 0
        for kind, band in _bands(segs, x, size):
            if kind == "across":
                across += len(band)
                continue
            left, right = [s for s in band if s.x1 <= x], [s for s in band if s.x0 >= x]
            if not (_is_column(left, text_width) and _is_column(right, text_width)):
                continue
            ends = sorted(s.x1 for s in left)  # one overfull line may reach into the gap
            if min(s.x0 for s in right) - ends[int(0.9 * (len(ends) - 1))] < 0.6 * size:
                continue
            if min(max(s.y1 for s in left), max(s.y1 for s in right)) <= max(min(s.y0 for s in left), min(s.y0 for s in right)):
                continue  # one below the other, not side by side
            inside += len(band)
        if inside and inside - across > best:
            best, best_x = inside - across, x
    return best_x


def reading_flows(segs: Sequence[Segment], depth: int = 0) -> List[List[Segment]]:
    """Line pieces grouped into flows, in reading order. Each flow is one column of one band."""
    if len(segs) < 4 or depth > 3:
        return [list(segs)] if segs else []
    x = _find_gutter(segs)
    if not x:
        return [list(segs)]
    flows: List[List[Segment]] = []
    for kind, band in _bands(segs, x, median(s.size for s in segs)):
        if kind == "across":
            flows.append(band)
        else:
            flows += reading_flows([s for s in band if s.x1 <= x], depth + 1)
            flows += reading_flows([s for s in band if s.x0 >= x], depth + 1)
    return flows


# ---------------------------------------------------------------- 3. lines -> paragraphs

def _lines(flow: Sequence[Segment]) -> List[Segment]:
    """Join pieces on the same height (equation and its number, table cells) into one line."""
    rows: List[List[Segment]] = []
    for s in sorted(flow, key=lambda s: -(s.y0 + s.y1)):
        row = rows[-1] if rows else None
        if row:
            anchor = max(row, key=lambda r: r.size)
            overlap = min(anchor.y1, s.y1) - max(anchor.y0, s.y0)
            if overlap > 0.5 * min(anchor.size, s.size):
                row.append(s)
                continue
        rows.append([s])
    out = []
    for row in rows:
        row.sort(key=lambda s: s.x0)
        main = max(row, key=lambda s: len(s.text))
        out.append(replace(main, text=" ".join(s.text for s in row), x0=row[0].x0, x1=max(s.x1 for s in row),
                           first_word=row[0].first_word))
    return out


def _paragraphs(flow: Sequence[Segment]) -> List[List[Segment]]:
    lines = _lines(flow)
    if not lines:
        return []
    body = [s for s in lines if len(s.text) >= 12] or lines
    size = median(s.size for s in body)
    steps = sorted(a.y0 - b.y0 for a, b in zip(lines, lines[1:])) or [size]
    pitch = max(steps[int(0.3 * (len(steps) - 1))], 0.8 * size)

    # Breaks that need no knowledge of the neighbourhood: a gap, another font size, a bullet.
    starts = [0]
    for i in range(1, len(lines)):
        prev, cur = lines[i - 1], lines[i]
        low, high = min(prev.size, cur.size), max(prev.size, cur.size)
        usual = pitch if low <= 1.12 * size else max(pitch * low / size, 1.2 * low)
        gap = prev.y0 - cur.y0 > 1.3 * usual
        if gap or high > 1.12 * low or _BULLET.match(cur.text):
            starts.append(i)

    # Inside such a block, indents and early line ends show where a paragraph begins.
    out: List[List[Segment]] = []
    for start, end in zip(starts, starts[1:] + [len(lines)]):
        block = lines[start:end]
        left = min(s.x0 for s in block)
        indented = [s.x0 - left > 0.6 * size for s in block]
        hanging = not indented[0] and len(block) > 1 and (
            (len(block) > 2 and sum(indented) >= 0.5 * len(block))
            or (bool(_LIST_MARK.match(block[0].text)) and all(indented[1:]))
        )
        out.append([block[0]])
        for i in range(1, len(block)):
            prev, cur = block[i - 1], block[i]
            right = max(s.x1 for s in lines[max(0, start + i - 4): start + i + 4])
            centred = abs((prev.x0 + prev.x1) - (cur.x0 + cur.x1)) < size and abs(prev.x0 - cur.x0) > 0.5 * size
            # The next word would still have fitted: the author ended the line on purpose.
            early = prev.x1 + 0.3 * size + cur.first_word < right - 0.5 * size and not centred
            starts_new = not cur.text[:1].islower()
            under_heading = (
                abs((prev.x0 + prev.x1) - (cur.x0 + cur.x1)) < 2 * size
                and prev.x0 - cur.x0 > size and right - prev.x1 > size and cur.x1 > right - 0.5 * size
            )
            ended = bool(_SENTENCE_END.search(prev.text))
            if hanging:
                new = not indented[i] and (indented[i - 1] or early)
            else:
                goes_back = i + 1 >= len(block) or not indented[i + 1]
                first_line = indented[i] and not indented[i - 1] and goes_back and not centred
                new = starts_new and (under_heading or (first_line and (ended or early)) or (early and (ended or bool(_LIST_MARK.match(cur.text)))))
            if new:
                out.append([])
            out[-1].append(cur)
    return out


def page_paragraphs(segs: Sequence[Segment]) -> List[str]:
    """Paragraphs of one page in reading order; line breaks inside a paragraph are kept.

    A paragraph that goes on in the next column counts as two, as it does at a page break: each
    part is then one box on the page.
    """
    paras = [p for flow in reading_flows([s for s in segs if not s.rotated]) for p in _paragraphs(flow)]
    texts = ["\n".join(s.text for s in p) for p in paras] + [s.text for s in segs if s.rotated]
    return [unicodedata.normalize("NFC", t) for t in texts if t.strip()]


def available() -> bool:
    return pdfium is not None


def engine_name() -> str:
    return f"pypdfium2 {pdfium.version.PYPDFIUM_INFO}, paragraph rules {RULES_VERSION}"


def extract_paragraph_pages(path: Path) -> List[List[str]]:
    """Paragraphs of every page. Raises when PDFium is missing or cannot open the file."""
    if pdfium is None:
        raise RuntimeError("pypdfium2 is not installed (pip install pypdfium2).")
    with _PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            pages = []
            for page in doc:
                try:
                    pages.append(page_segments(page))
                finally:
                    page.close()
        finally:
            doc.close()
    return [page_paragraphs(segs) for segs in pages]
