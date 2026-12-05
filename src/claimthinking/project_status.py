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
    """Parse structured feature rows and thematic categories from `docs/FEATURES.md`."""
    if not features_path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    current_category = "General"
    for line in features_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        heading_m = re.match(r"^###\s+(?:\d+\.\s*)?(.+)$", stripped)
        if heading_m:
            current_category = heading_m.group(1).strip()
            continue
        if not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        if len(parts) < 5:
            continue
        fid = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^CT-\d+$", fid):
            continue
        rows.append(
            {
                "id": fid,
                "category": current_category,
                "feature": parts[1],
                "modules": [m.strip(" `") for m in parts[2].split(",") if m.strip()],
                "status": re.sub(r"[*_`]", "", parts[3]).strip().lower(),
                "notes": parts[4],
            }
        )
    return rows


def parse_home_sync_status(features_path: Path, repo_root: Path, threshold: int = 20) -> Dict[str, Any]:
    """Check how many commits have landed since the last semantic Home narrative refresh."""
    anchor_commit = ""
    anchor_date = ""
    if features_path.exists():
        m = re.search(
            r"<!--\s*home-narrative-sync:\s*([a-fA-F0-9]+)\s+(\d{4}-\d{2}-\d{2})\s*-->",
            features_path.read_text(encoding="utf-8"),
        )
        if m:
            anchor_commit = m.group(1)
            anchor_date = m.group(2)

    commits_since = 0
    if anchor_commit and (repo_root / ".git").exists():
        cnt_raw = _run_git(repo_root, "rev-list", "--count", f"{anchor_commit}..HEAD")
        if cnt_raw.isdigit():
            commits_since = int(cnt_raw)

    refresh_due = commits_since >= threshold
    return {
        "anchor_commit": anchor_commit or "HEAD",
        "anchor_date": anchor_date,
        "commits_since_sync": commits_since,
        "threshold": threshold,
        "refresh_due": refresh_due,
        "status_label": (
            f"Narrative refresh due ({commits_since}/{threshold} commits)"
            if refresh_due
            else f"Home synced ({commits_since}/{threshold} commits until next LLM refresh)"
        ),
        "refresh_prompt": (
            "Review recent Git commits and docs/FEATURES.md since "
            f"{anchor_commit or 'HEAD'}, rewrite the plain-language Home narrative & USPs for domain researchers, "
            "and advance the `<!-- home-narrative-sync: <HEAD> <YYYY-MM-DD> -->` anchor."
        ),
    }


def get_competitive_usp_matrix() -> Dict[str, Any]:
    """Return concise, self-explanatory comparison of Claimthinking vs. research tools."""
    return {
        "columns": [
            "Zotero",
            "Obsidian",
            "Elicit",
            "NotebookLM",
            "PaperQA2",
            "Claimthinking",
        ],
        "rows": [
            {
                "dimension": "Keep Unpublished Work Offline (TLP:RED)",
                "feature_detail": "Marks sensitive pre-publication papers and hypotheses as TLP:RED and blocks them from leaving localhost, preventing cloud models or third-party platforms from absorbing unreleased ideas.",
                "values": ["Partial", "Plugins", "Cloud", "Cloud", "API", "Localhost TLP:RED"],
            },
            {
                "dimension": "Verify Quotes Character-by-Character",
                "feature_detail": "Every factual claim links to an exact PDF page and substring checked deterministically by Python (including line-break and encoding repair) so AI hallucinations cannot pass as verified evidence.",
                "values": ["Manual", "Manual", "Opaque AI", "Link only", "LLM check", "Checksum Proof"],
            },
            {
                "dimension": "Test Competing Hypotheses (ACH & Popper)",
                "feature_detail": "Ranks alternative explanations strictly by fewest contradictions rather than confirming hits, enforces a Popper falsification criterion, and flags unchallenged hypotheses as UNTESTED.",
                "values": ["-", "Templates", "-", "Summary", "-", "ACH + Counter-Probe"],
            },
            {
                "dimension": "Catch Hidden Unit & Error-Bar Clashes (SI)",
                "feature_detail": "Mathematically converts measurements across units (e.g., 1120 +/- 45 ppm vs. 0.091 +/- 0.0025 %) into canonical SI base units to spot incompatible intervals even when LLMs miss them.",
                "values": ["-", "-", "-", "-", "-", "Zero-AI SI Solver"],
            },
            {
                "dimension": "Self-Aware Local vs. Frontier Model Guide",
                "feature_detail": "Benchmarks free local models (qwen4:35b-a3b) head-to-head against your Frontier subscription via MCP on real research tasks, advising researchers when local suffices vs. when to escalate.",
                "values": ["-", "-", "Fixed Cloud", "Fixed Cloud", "Config", "Local vs. Frontier"],
            },
            {
                "dimension": "Jump Graph -> PDF Page & Safe AI Copilot",
                "feature_detail": "Click any graph node or claim to jump directly to its archived source page, brainstorm hypotheses with a self-aware local Copilot, or save code feature drafts safely on isolated ai-draft/* branches.",
                "values": ["Folders", "Hairball", "Tables", "Chat", "CLI", "Page Jump + Copilot"],
            },
        ],
    }


def parse_pdf_coverage_markdown(doc_path: Path) -> Dict[str, Any]:
    """Parse original `paper-bibliothek.pdf` requirement coverage rows and counts."""
    empty = {
        "items": [],
        "counts": {"implemented": 0, "partial": 0, "missing": 0, "total": 0},
        "themes": [],
    }
    if not doc_path.exists():
        return empty
    text = doc_path.read_text(encoding="utf-8")
    in_part_ii = False
    items: List[Dict[str, str]] = []
    themes: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## Part II"):
            in_part_ii = True
            continue
        if in_part_ii and stripped.startswith("## Part III"):
            break
        if not in_part_ii or not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        if len(parts) < 5:
            continue
        ref = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^[A-Z]\d+\.\d+$", ref):
            continue
        theme = parts[2].strip()
        status = re.sub(r"[*_`]", "", parts[3]).strip().lower()
        if theme and theme not in themes:
            themes.append(theme)
        items.append(
            {
                "ref": ref,
                "requirement": parts[1],
                "theme": theme,
                "status": status,
                "detail": parts[4],
            }
        )
    counts = {"implemented": 0, "partial": 0, "missing": 0, "total": len(items)}
    for it in items:
        if it["status"] in counts:
            counts[it["status"]] += 1
    return {"items": items, "counts": counts, "themes": themes}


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

    branches_raw = _run_git(repo_root, "branch", "--list")
    branches = [ln.lstrip("* ").strip() for ln in branches_raw.splitlines() if ln.strip()]

    return {
        "available": True,
        "branch": branch,
        "branches": branches,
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
                "role": "Architect and Developer",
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
    """Assemble combined Feature Tracker, PDF Coverage Matrix, Idea Log, and Git Progress payload."""
    meta = get_project_metadata()
    root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
    if root is None:
        return {
            **meta,
            "features": [],
            "categories": [],
            "category_counts": {},
            "counts": {},
            "pdf_coverage": {"items": [], "counts": {"implemented": 0, "partial": 0, "missing": 0, "total": 0}, "themes": []},
            "updated_guide_pdf": {
                "available": False,
                "filename": "claimthinking-updated-guide-en.pdf",
                "size_kb": 0.0,
                "repo_rel_path": "docs/assets/claimthinking-updated-guide-en.pdf",
                "github_url": f"{meta['repository_url']}/blob/main/docs/assets/claimthinking-updated-guide-en.pdf",
            },
            "home_sync_status": parse_home_sync_status(Path("/nonexistent"), Path("/nonexistent")),
            "usp_comparison": get_competitive_usp_matrix(),
            "ideas": [],
            "git": {"available": False, "branches": [], "commits": []},
        }

    features = parse_features_markdown(root / "docs" / "FEATURES.md")
    counts: Dict[str, int] = {}
    categories: List[str] = []
    category_counts: Dict[str, Dict[str, int]] = {}
    for f in features:
        st = f["status"]
        counts[st] = counts.get(st, 0) + 1
        cat = f.get("category") or "General"
        if cat not in categories:
            categories.append(cat)
            category_counts[cat] = {"total": 0, "verified": 0}
        category_counts[cat]["total"] += 1
        if st == "verified":
            category_counts[cat]["verified"] += 1

    pdf_file = root / "docs" / "assets" / "claimthinking-updated-guide-en.pdf"
    updated_guide_pdf = {
        "available": pdf_file.exists(),
        "filename": pdf_file.name,
        "size_kb": round(pdf_file.stat().st_size / 1024.0, 1) if pdf_file.exists() else 0.0,
        "repo_rel_path": "docs/assets/claimthinking-updated-guide-en.pdf",
        "github_url": f"{meta['repository_url']}/blob/main/docs/assets/claimthinking-updated-guide-en.pdf",
    }

    features_path = root / "docs" / "FEATURES.md"
    return {
        **meta,
        "repo_root": str(root),
        "features": features,
        "categories": categories,
        "category_counts": category_counts,
        "counts": counts,
        "pdf_coverage": parse_pdf_coverage_markdown(root / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md"),
        "updated_guide_pdf": updated_guide_pdf,
        "home_sync_status": parse_home_sync_status(features_path, root),
        "usp_comparison": get_competitive_usp_matrix(),
        "ideas": parse_idea_log_headings(root / "docs" / "IDEA_LOG.md"),
        "git": get_git_progress(root),
    }
