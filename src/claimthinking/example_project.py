"""The example project lives inside the program folder; private documents must not (CT-B53).

Two directions are guarded here:

- **in**: `is_example_project()` tells the app and the CLI that the open vault is an example inside
  a program folder (a Git working tree), so uploads there need an explicit confirmation.
- **out**: `copy_example_project()` is the one way to copy the example. It copies the files that
  belong to the example, never documents, chats or indices somebody left there.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

PROGRAM_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_VAULT = PROGRAM_ROOT / "examples" / "exoplanet_vault"

UPLOAD_CONFIRM_CODE = "example_project"
UPLOAD_CONFIRM_MESSAGE = (
    "This is the example project inside the program folder. Files added here lie next to the public "
    "program code and could be published by mistake. Use your own folder, or confirm that you want "
    "to add them here."
)


def is_example_project(vault_dir: Path) -> bool:
    """True when the vault lies in the `examples/` folder of any Claimthinking program folder.

    Any program folder, not only the one this code runs from: with several Git worktrees, the app of
    one may open the example of another.
    """
    here = Path(vault_dir).expanduser().resolve()
    return any(
        p.name == "examples" and (p.parent / "src" / "claimthinking").is_dir() for p in (here, *here.parents)
    )


def committed_files(folder: Path) -> Optional[List[Path]]:
    """Files under `folder` that Git knows (committed or staged), relative to it; None without Git."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--", "."],
            cwd=folder, capture_output=True, check=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    files = [Path(raw.decode("utf-8", "surrogateescape")) for raw in out.split(b"\0") if raw]
    return files or None


def _is_uploaded_document(paper: Path) -> bool:
    """The app stamps `ingested_at` on every document it adds; the example's own files have none."""
    return "\ningested_at:" in paper.read_text(encoding="utf-8", errors="replace")[:4000]


def _files_without_git(folder: Path) -> List[Path]:
    """Program folder from a ZIP file: leave out local data and every document added by the app."""
    kept: List[Path] = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = path.relative_to(folder)
        if ".claimthinking" in rel.parts:
            continue
        if path.parent.name == "papers" and path.suffix == ".md" and _is_uploaded_document(path):
            continue
        if path.parent.name in ("_pdfs", "_files") and path.parent.parent.name == "papers":
            paper = path.parent.parent / f"{path.stem}.md"
            if not paper.is_file() or _is_uploaded_document(paper):
                continue
        kept.append(rel)
    return kept


def copy_example_project(dest: Path, source: Path = EXAMPLE_VAULT) -> Path:
    """Copy the example project to `dest` without uploads, chats or indices left in it."""
    if not source.is_dir():
        raise FileNotFoundError(
            f"The example project is not installed here ({source}). It comes with the program folder from GitHub."
        )
    files = committed_files(source)
    if files is None:
        files = _files_without_git(source)
    for rel in files:
        if not (source / rel).is_file():  # deleted on disk, still in the index
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, target)
    return dest
