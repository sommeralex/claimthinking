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


# Themes follow the research process (CLAUDE.md §4.5), then the areas outside it.
ROADMAP_THEMES = [
    "Collect & Read",
    "Hypotheses",
    "Evidence Map",
    "Check",
    "Challenge & Team",
    "Local AI & Privacy",
    "App & Delivery",
    "Project & Website",
]
PRIORITY_WORDS = {"P1": "Next", "P2": "Soon", "P3": "Later"}
DONE_STATUSES = {"verified", "released", "built_local"}
# Older rows without these columns (positional layout before the Theme column existed).
_LEGACY_FEATURE_COLS = ["id", "feature", "modules", "status", "notes"]
_LEGACY_BACKLOG_COLS = ["id", "task", "status", "notes"]
_HEADER_KEYS = {
    "id": "id", "feature": "feature", "task": "task", "theme": "theme", "priority": "priority",
    "module(s)": "modules", "status": "status", "verification / notes": "notes", "why / notes": "notes",
}


def _clean(cell: str) -> str:
    return re.sub(r"[*`]", "", cell).strip()


def roadmap_state(status: str) -> str:
    """Map a tracker status to the three words the roadmap shows: done, in_progress, backlog."""
    if status in DONE_STATUSES:
        return "done"
    return "in_progress" if status == "in_progress" else "backlog"


def parse_feature_rows(features_path: Path) -> List[Dict[str, Any]]:
    """Parse every feature and backlog row of `docs/FEATURES.md`, reading columns by header name.

    Built features (`CT-012`) and backlog tasks (`CT-B05`) come back in file order with
    `theme`, `priority` (backlog only), `status`, `state` and `category` (the section heading).
    A backlog row that only records that it was built as another feature (`... as **CT-054**`)
    carries `built_as`, so views can skip the duplicate.
    """
    if not features_path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    current_category = "General"
    header: List[str] = []
    order = 0
    for line in features_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        heading_m = re.match(r"^###\s+(?:\d+\.\s*)?(.+)$", stripped)
        if heading_m:
            current_category = heading_m.group(1).strip()
            header = []
            continue
        if not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        if parts and parts[0] == "ID":
            header = [_HEADER_KEYS.get(p.lower(), p.lower()) for p in parts]
            continue
        fid = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^CT-B?\d+$", fid):
            continue
        backlog = fid.startswith("CT-B")
        cols = header if len(header) == len(parts) else (_LEGACY_BACKLOG_COLS if backlog else _LEGACY_FEATURE_COLS)
        if len(cols) != len(parts):
            continue
        cell = dict(zip(cols, parts))
        status = _clean(cell.get("status", "")).lower()
        notes = cell.get("notes", "")
        built_as = re.search(r"\bas \*\*(CT-\d+)\*\*", notes) if backlog and status in DONE_STATUSES else None
        priority = _clean(cell.get("priority", "")).upper()
        order += 1
        rows.append(
            {
                "id": fid,
                "backlog": backlog,
                "category": current_category,
                "feature": cell.get("feature") or cell.get("task") or "",
                "theme": _clean(cell.get("theme", "")),
                "priority": priority if priority in PRIORITY_WORDS else "",
                "modules": [m.strip(" `") for m in cell.get("modules", "").split(",") if m.strip()],
                "status": status,
                "state": roadmap_state(status),
                "notes": notes,
                "built_as": built_as.group(1) if built_as else "",
                "order": order,
            }
        )
    return rows


def parse_features_markdown(features_path: Path) -> List[Dict[str, Any]]:
    """Built features only (`CT-012`), grouped by the section they sit in."""
    return [r for r in parse_feature_rows(features_path) if not r["backlog"]]


def build_roadmap(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Roadmap payload: every feature and task with theme, state and priority, plus counts per theme."""
    items = [r for r in rows if not r["built_as"]]
    themes = [t for t in ROADMAP_THEMES if any(i["theme"] == t for i in items)]
    themes += sorted({i["theme"] or "No theme yet" for i in items} - set(themes))
    for i in items:
        i["theme"] = i["theme"] or "No theme yet"
    per_theme = {
        t: {s: sum(1 for i in items if i["theme"] == t and i["state"] == s) for s in ("done", "in_progress", "backlog")}
        for t in themes
    }
    return {
        "items": items,
        "themes": themes,
        "per_theme": per_theme,
        "priorities": PRIORITY_WORDS,
        "unrated_open": [i["id"] for i in items if i["state"] != "done" and not i["priority"]],
    }


def build_guide_comparison(rows: List[Dict[str, Any]], coverage: Dict[str, Any]) -> Dict[str, Any]:
    """Original guide items vs. features added beyond it.

    A feature counts as part of the guide when a guide row names it in its Features column;
    every other platform feature counts as new. Items about this project's own website and
    documents (theme "Project & Website") are not platform features and are reported apart.
    """
    linked = {fid for it in coverage.get("items", []) for fid in it.get("features", [])}
    items = [r for r in rows if not r["built_as"]]
    new_items = [r for r in items if r["id"] not in linked]
    platform = [r for r in new_items if r["theme"] != "Project & Website"]
    new_counts = {s: sum(1 for r in platform if r["state"] == s) for s in ("done", "in_progress", "backlog")}
    by_theme: Dict[str, int] = {}
    for r in platform:
        if r["state"] == "done":
            by_theme[r["theme"] or "No theme yet"] = by_theme.get(r["theme"] or "No theme yet", 0) + 1
    theme_order = [t for t in ROADMAP_THEMES if t in by_theme] + sorted(set(by_theme) - set(ROADMAP_THEMES))
    return {
        "guide_counts": coverage.get("counts", {}),
        "new_counts": {**new_counts, "total": len(platform)},
        "new_done_by_theme": [{"theme": t, "count": by_theme[t]} for t in theme_order],
        "not_counted_project_items": len(new_items) - len(platform),
        "linked_feature_ids": sorted(linked),
    }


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


USP_HEADING = "Comparison With Research Tools"
AVAILABLE_STATUSES = {"verified", "released", "built_local"}
STATUS_WORDS = {"planned", "in_progress", "built_local", "verified", "released"}


def parse_feature_statuses(features_text: str) -> Dict[str, str]:
    """Map every feature and backlog ID (`CT-012`, `CT-B05`) in FEATURES.md to its status."""
    statuses: Dict[str, str] = {}
    for line in features_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        parts = [re.sub(r"[*`]", "", c).strip() for c in stripped.strip("|").split("|")]
        if not parts or not re.match(r"^CT-B?\d+$", parts[0]):
            continue
        status = next((c.lower() for c in parts[1:] if c.lower() in STATUS_WORDS), "")
        if status:
            statuses[parts[0]] = status
    return statuses


def parse_usp_matrix(features_path: Path) -> Dict[str, Any]:
    """Read the Home comparison table from FEATURES.md and derive each row's release state.

    Rows name the feature IDs they rely on. A row is 'available' when all of them are built
    (verified / released / built_local); otherwise it is shown as 'next release'. So the table
    follows the feature tracker automatically. The other tools' columns are human judgment and
    are maintained by hand in the same table.
    """
    empty: Dict[str, Any] = {"columns": [], "rows": [], "exempt": [], "source": "docs/FEATURES.md"}
    if not features_path.exists():
        return empty
    text = features_path.read_text(encoding="utf-8")
    statuses = parse_feature_statuses(text)
    m = re.search(r"<!--\s*usp-exempt:([^>]*)-->", text)
    exempt = re.findall(r"CT-B?\d+", m.group(1)) if m else []

    lines = text.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.lstrip().startswith("###") and USP_HEADING in ln)
    except StopIteration:
        return empty
    # Rows are grouped by `<!-- usp-group: Name -->` lines placed before them; the groups are
    # shown in the order they appear, so the table leads with what we want to stress.
    table = []
    groups: List[str] = []
    group = ""
    for ln in lines[start + 1:]:
        if ln.lstrip().startswith("###"):
            break
        gm = re.match(r"\s*<!--\s*usp-group:\s*(.*?)\s*-->", ln)
        if gm:
            group = gm.group(1)
            if group not in groups:
                groups.append(group)
            continue
        if ln.strip().startswith("|"):
            table.append([c.strip() for c in ln.strip().strip("|").split("|")] + [group])
    if len(table) < 3:
        return empty
    header = table[0][:-1]
    columns = header[2:-1]
    rows: List[Dict[str, Any]] = []
    for row_cells in table[2:]:
        cells, row_group = row_cells[:-1], row_cells[-1]
        if len(cells) != len(header):
            continue
        # A "basic" row states plain facts (licence, platforms) and needs no feature behind it.
        basic = cells[-1].strip().lower() == "basic"
        ids = re.findall(r"CT-B?\d+", cells[-1])
        missing = [i for i in ids if i not in statuses]
        pending = [i for i in ids if statuses.get(i) not in AVAILABLE_STATUSES]
        rows.append(
            {
                "dimension": re.sub(r"[*_`]", "", cells[0]),
                "feature_detail": cells[1],
                "values": cells[2:-1],
                "feature_ids": ids,
                "unknown_ids": missing,
                "release": "available" if basic or (ids and not pending) else "next_release",
                "group": row_group,
                "basic": basic,
            }
        )
    return {
        "columns": columns,
        "groups": groups,
        "rows": rows,
        "exempt": exempt,
        "source": "docs/FEATURES.md",
        "available_count": sum(1 for r in rows if r["release"] == "available"),
        "next_release_count": sum(1 for r in rows if r["release"] == "next_release"),
    }


def parse_peacethinking_comparison(doc_path: Path) -> Dict[str, Any]:
    """The Claimthinking vs. Peacethinking table for the Home page, with its German rows."""
    table = _comparison_table(doc_path, "Comparison Table (Claimthinking Home)")
    table["rows_de"] = _comparison_table(doc_path, "German Table (Claimthinking Home)")["rows"]
    return table


def _comparison_table(doc_path: Path, heading: str) -> Dict[str, Any]:
    empty: Dict[str, Any] = {"columns": [], "rows": [], "source": "docs/CLAIMTHINKING_VS_PEACETHINKING.md"}
    if not doc_path.exists():
        return empty
    lines = doc_path.read_text(encoding="utf-8").splitlines()
    try:
        start = next(
            i for i, ln in enumerate(lines)
            if ln.lstrip().startswith("##") and heading in ln
        )
    except StopIteration:
        return empty
    table: List[List[str]] = []
    for ln in lines[start + 1:]:
        if ln.lstrip().startswith("##"):
            break
        if ln.strip().startswith("|"):
            table.append([c.strip() for c in ln.strip().strip("|").split("|")])
    if len(table) < 3:
        return empty
    columns = table[0]
    rows: List[Dict[str, str]] = []
    for cells in table[2:]:
        if len(cells) != len(columns) or len(cells) < 3:
            continue
        rows.append(
            {
                "dimension": re.sub(r"[*_`]", "", cells[0]),
                "claimthinking": cells[1].replace("`", ""),
                "peacethinking": cells[2].replace("`", ""),
            }
        )
    return {
        "columns": columns,
        "rows": rows,
        "source": "docs/CLAIMTHINKING_VS_PEACETHINKING.md",
    }


def get_competitive_usp_matrix(features_path: Optional[Path] = None) -> Dict[str, Any]:
    """Comparison of Claimthinking with research tools, read from docs/FEATURES.md."""
    if features_path is None:
        root = find_repo_root(Path(__file__))
        features_path = (root / "docs" / "FEATURES.md") if root else Path("/nonexistent")
    return parse_usp_matrix(features_path)


def parse_pdf_coverage_markdown(doc_path: Path) -> Dict[str, Any]:
    """Parse original `paper-bibliothek.pdf` requirement coverage rows and counts.

    Columns are read by header name; the optional "Features" column names the
    Claimthinking features (`CT-005`, `CT-B60`) that carry each guide item.
    """
    statuses = ("implemented", "partial", "missing", "not_planned")
    empty = {
        "items": [],
        "counts": {**{s: 0 for s in statuses}, "total": 0},
        "themes": [],
    }
    if not doc_path.exists():
        return empty
    text = doc_path.read_text(encoding="utf-8")
    in_part_ii = False
    header: List[str] = []
    items: List[Dict[str, Any]] = []
    themes: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if in_part_ii and stripped.startswith("## "):
            break  # Part II-b (later ideas) and Part III are not guide items
        if stripped.startswith("## Part II ") or stripped == "## Part II":
            in_part_ii = True
            continue
        if not in_part_ii or not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        if parts and parts[0] == "Ref":
            header = [p.lower() for p in parts]
            continue
        ref = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^[A-Z]\d+\.\d+$", ref) or len(parts) < 5:
            continue
        cell = dict(zip(header, parts)) if len(header) == len(parts) else {}
        theme = cell.get("theme", parts[2]).strip()
        status = re.sub(r"[*`]", "", cell.get("status", parts[3])).strip().lower()
        if theme and theme not in themes:
            themes.append(theme)
        items.append(
            {
                "ref": ref,
                "requirement": cell.get("pdf requirement", parts[1]),
                "theme": theme,
                "status": status,
                "detail": cell.get("implementation / remaining gap", parts[4]),
                "features": re.findall(r"CT-B?\d+", cell.get("features", "")),
            }
        )
    counts = {**{s: 0 for s in statuses}, "total": len(items)}
    for it in items:
        if it["status"] in counts:
            counts[it["status"]] += 1
    return {"items": items, "counts": counts, "themes": themes}


def parse_guide_ideas(doc_path: Path, rows: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Ideas Matthias added after the guide (Part II-b), each with the features that carry it.

    An idea's progress is read from its features in `docs/FEATURES.md`: done when all are done,
    in progress when any is started or done, otherwise planned.
    """
    if not doc_path.exists():
        return []
    by_id = {r["id"]: r for r in (rows or [])}
    header: List[str] = []
    ideas: List[Dict[str, Any]] = []
    in_part = False
    for line in doc_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("## Part II-b"):
            in_part = True
            continue
        if in_part and stripped.startswith("## "):
            break
        if not in_part or not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        if parts and parts[0] == "Ref":
            header = [p.lower() for p in parts]
            continue
        ref = re.sub(r"[*_`]", "", parts[0]).strip()
        if not re.match(r"^M\d+$", ref) or len(parts) != len(header):
            continue
        cell = dict(zip(header, parts))
        fids = re.findall(r"CT-B?\d+", cell.get("features", ""))
        feats = [
            {"id": f, "feature": by_id[f]["feature"] if f in by_id else "", "state": by_id[f]["state"] if f in by_id else "backlog"}
            for f in fids
        ]
        states = {f["state"] for f in feats}
        state = "done" if feats and states == {"done"} else "in_progress" if states & {"in_progress", "done"} else "backlog"
        ideas.append(
            {
                "ref": ref,
                "idea": cell.get("idea", ""),
                "wish": cell.get("matthias's wish", ""),
                "build": cell.get("what we build", ""),
                "not_build": cell.get("what we do not build", ""),
                "features": feats,
                "state": state,
            }
        )
    return ideas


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
            "pdf_coverage": {"items": [], "counts": {"implemented": 0, "partial": 0, "missing": 0, "not_planned": 0, "total": 0}, "themes": []},
            "roadmap": build_roadmap([]),
            "guide_comparison": build_guide_comparison([], {}),
            "guide_ideas": [],
            "updated_guide_pdf": {
                "available": False,
                "filename": "claimthinking-updated-guide-en.pdf",
                "size_kb": 0.0,
                "repo_rel_path": "docs/assets/claimthinking-updated-guide-en.pdf",
                "github_url": f"{meta['repository_url']}/blob/main/docs/assets/claimthinking-updated-guide-en.pdf",
            },
            "home_sync_status": parse_home_sync_status(Path("/nonexistent"), Path("/nonexistent")),
            "usp_comparison": get_competitive_usp_matrix(),
            "peacethinking_comparison": parse_peacethinking_comparison(Path("/nonexistent")),
            "ideas": [],
            "git": {"available": False, "branches": [], "commits": []},
        }

    all_rows = parse_feature_rows(root / "docs" / "FEATURES.md")
    features = [r for r in all_rows if not r["backlog"]]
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
    pdf_coverage = parse_pdf_coverage_markdown(root / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md")
    return {
        **meta,
        "repo_root": str(root),
        "features": features,
        "categories": categories,
        "category_counts": category_counts,
        "counts": counts,
        "pdf_coverage": pdf_coverage,
        "roadmap": build_roadmap(all_rows),
        "guide_comparison": build_guide_comparison(all_rows, pdf_coverage),
        "guide_ideas": parse_guide_ideas(root / "docs" / "UPDATED_GUIDE_AND_COMPARISON.md", all_rows),
        "updated_guide_pdf": updated_guide_pdf,
        "home_sync_status": parse_home_sync_status(features_path, root),
        "usp_comparison": get_competitive_usp_matrix(features_path),
        "peacethinking_comparison": parse_peacethinking_comparison(root / "docs" / "CLAIMTHINKING_VS_PEACETHINKING.md"),
        "ideas": parse_idea_log_headings(root / "docs" / "IDEA_LOG.md"),
        "git": get_git_progress(root),
    }
