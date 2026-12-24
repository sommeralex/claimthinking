"""Items without a privacy label (CT-B102).

`parse_tlp` reads a missing label as private, so nothing leaves this computer because somebody
forgot one line. This module finds those items and writes the label the researcher chose.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .collab import record_agent_event
from .dms import parse_tlp
from .models import TLPLevel
from .utils import parse_frontmatter

_FOLDERS = {"papers": "document", "claims": "quote", "hypotheses": "hypothesis", "concepts": "concept"}
_cache: Dict[str, Tuple[int, int, str, Any]] = {}  # path -> (mtime, size, id, label as written)


def _id_and_label(path: Path) -> Tuple[str, Any]:
    st = path.stat()
    hit = _cache.get(str(path))
    if hit is None or hit[:2] != (st.st_mtime_ns, st.st_size):
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        hit = (st.st_mtime_ns, st.st_size, str(meta.get("id") or path.stem), meta.get("tlp"))
        _cache[str(path)] = hit
    return hit[2], hit[3]


def _files(space_dir: Path) -> List[Tuple[Path, str]]:
    space_dir = Path(space_dir)
    files = [(p, kind) for folder, kind in _FOLDERS.items() for p in sorted((space_dir / folder).glob("*.md"))]
    if (space_dir / "maxims.md").is_file():
        files.append((space_dir / "maxims.md", "research rules"))
    return files


def private_files(space_dir: Path) -> List[Path]:
    """The files of this project that hold private items. The research rules alone do not count."""
    return [p for p, kind in _files(space_dir) if kind != "research rules" and parse_tlp(_id_and_label(p)[1]) == TLPLevel.RED]


def unlabelled_items(space_dir: Path) -> List[Dict[str, Any]]:
    """Every item of this project whose file names no privacy level."""
    out = []
    for path, kind in _files(space_dir):
        item_id, labelled = _id_and_label(path)
        if not labelled:
            out.append({"id": item_id, "kind": kind, "path": str(path)})
    return out


def _with_label(text: str, level: str) -> str:
    """`text` with one `tlp:` line in its frontmatter; every other line stays as it is."""
    line = f'tlp: "{level}"'
    head = re.match(r"\A(---[ \t]*\r?\n)(.*?\n)?(---[ \t]*(?:\r?\n|\Z))", text, re.S)
    if not head:
        return f"---\n{line}\n---\n\n{text}"
    fields = re.sub(r"(?m)^tlp[ \t]*:[ \t]*\r?\n", "", head.group(2) or "")  # an empty label
    return f"{head.group(1)}{fields}{line}\n{head.group(3)}{text[head.end():]}"


def label_missing(space_dir: Path, level: str, researcher: str) -> int:
    """Give every unlabelled item of this project `level`. Labels that exist are never changed."""
    if level not in {lvl.value for lvl in TLPLevel}:
        raise ValueError("Choose who may read these items.")
    items = unlabelled_items(space_dir)
    for item in items:
        path = Path(item["path"])
        text = path.read_bytes().decode("utf-8")  # keeps the line ends; a file that is not UTF-8 is not rewritten
        tmp = path.with_suffix(".md.tmp")
        tmp.write_bytes(_with_label(text, level).encode("utf-8"))
        tmp.replace(path)
    if items:
        names = ", ".join(i["id"] for i in items[:8]) + (", …" if len(items) > 8 else "")
        record_agent_event(
            space_dir, researcher, "label_missing",
            f"{len(items)} item{'' if len(items) == 1 else 's'} without a privacy level set to {level}: {names}", tlp=level,
        )
    return len(items)
