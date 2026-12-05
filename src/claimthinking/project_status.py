"""Live project feature tracker and Git repository progress parser.

Reads `docs/FEATURES.md`, `docs/IDEA_LOG.md`, and live Git history (`git log`,
`git status`, ahead/behind counts) so researchers and collaborators can inspect
verified capabilities vs. prototypes directly inside the Visualization Studio.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


def find_repo_root(start: Path) -> Optional[Path]:
    """Walk upward from `start` to locate the Claimthinking git/docs root."""
    cur = Path(start).resolve()
    for candidate in [cur] + list(cur.parents):
        if (candidate / "docs" / "FEATURES.md").exists():
            return candidate
    return None


def parse_features_markdown(features_path: Path) -> List[Dict[str, Any]]:
    """Parse structured feature rows from `docs/FEATURES.md`."""
    if not features_path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    for line in features_path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if len(parts) < 5:
            continue
        fid = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^CT-\d+$", fid):
            continue
        rows.append(
            {
                "id": fid,
                "feature": parts[1],
                "modules": [m.strip(" `") for m in parts[2].split(",") if m.strip()],
                "status": re.sub(r"[*_`]", "", parts[3]).strip().lower(),
                "notes": parts[4],
            }
        )
    return rows


def parse_idea_log_headings(idea_path: Path) -> List[Dict[str, str]]:
    """Extract concise entry headers & summaries from `docs/IDEA_LOG.md`."""
    if not idea_path.exists():
        return []
    text = idea_path.read_text(encoding="utf-8")
    entries: List[Dict[str, str]] = []
    pattern = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s+[—-]\s+(.+)$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        section = text[start:end].strip()
        tags_m = re.search(r"\*\*Topic / Tags:\*\*\s*(.+)", section)
        model_m = re.search(r"\*\*Active Model:\*\*\s*(.+)", section)
        entries.append(
            {
                "date": m.group(1),
                "title": m.group(2).strip(),
                "model": model_m.group(1).strip() if model_m else "",
                "tags": tags_m.group(1).strip() if tags_m else "",
                "excerpt": section[:420],
            }
        )
    return list(reversed(entries))


def _run_git(repo_root: Path, *args: str) -> str:
    try:
        res = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def get_git_progress(repo_root: Path, max_commits: int = 20) -> Dict[str, Any]:
    """Read live Git branch, sync counts, working tree status, and recent commits."""
    if not (repo_root / ".git").exists():
        return {
            "available": False,
            "branch": "unknown",
            "remote_url": "",
            "ahead": 0,
            "behind": 0,
            "dirty_files": [],
            "commits": [],
        }

    branch = _run_git(repo_root, "rev-parse", "--abbrev-ref", "HEAD") or "main"
    remote_url = _run_git(repo_root, "remote", "get-url", "origin")
    ahead_behind = _run_git(repo_root, "rev-list", "--left-right", "--count", f"HEAD...origin/{branch}")
    ahead, behind = 0, 0
    if ahead_behind and "\t" in ahead_behind:
        a_str, b_str = ahead_behind.split("\t", 1)
        ahead = int(a_str) if a_str.isdigit() else 0
        behind = int(b_str) if b_str.isdigit() else 0

    status_raw = _run_git(repo_root, "status", "-s")
    dirty_files = [ln.strip() for ln in status_raw.splitlines() if ln.strip()]

    log_raw = _run_git(
        repo_root,
        "log",
        f"-n{max_commits}",
        "--shortstat",
        "--format=__COMMIT__%h|%an|%ad|%s",
        "--date=short",
    )
    commits: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for line in log_raw.splitlines():
        if line.startswith("__COMMIT__"):
            if current is not None:
                commits.append(current)
            parts = line[len("__COMMIT__") :].split("|", 3)
            current = {
                "hash": parts[0] if len(parts) > 0 else "",
                "author": parts[1] if len(parts) > 1 else "",
                "date": parts[2] if len(parts) > 2 else "",
                "subject": parts[3] if len(parts) > 3 else "",
                "stat": "",
            }
        elif line.strip() and current is not None:
            current["stat"] = line.strip()
    if current is not None:
        commits.append(current)

    return {
        "available": True,
        "branch": branch,
        "remote_url": remote_url,
        "ahead": ahead,
        "behind": behind,
        "dirty_files": dirty_files,
        "commits": commits,
    }


def get_project_metadata() -> Dict[str, Any]:
    """Return canonical open-source repository and author attribution links."""
    return {
        "repository_url": "https://github.com/sommeralex/claimthinking",
        "repository_label": "sommeralex/claimthinking",
        "authors": [
            {
                "name": "Alexander Sommer",
                "role": "Initiator & Architecture",
                "linkedin": "https://www.linkedin.com/in/sommeralex/",
            },
            {
                "name": "Matthias Frenzl",
                "role": "Research Concept & Physics Domain",
                "linkedin": "https://www.linkedin.com/in/matthiasfrenzl/",
            },
        ],
    }


def get_project_status_payload(vault_dir: Path) -> Dict[str, Any]:
    """Assemble combined Feature Tracker, Idea Log, and Git Progress payload."""
    meta = get_project_metadata()
    root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
    if root is None:
        return {
            **meta,
            "features": [],
            "counts": {},
            "ideas": [],
            "git": {"available": False, "commits": []},
        }

    features = parse_features_markdown(root / "docs" / "FEATURES.md")
    counts: Dict[str, int] = {}
    for f in features:
        st = f["status"]
        counts[st] = counts.get(st, 0) + 1

    return {
        **meta,
        "repo_root": str(root),
        "features": features,
        "counts": counts,
        "ideas": parse_idea_log_headings(root / "docs" / "IDEA_LOG.md"),
        "git": get_git_progress(root),
    }
