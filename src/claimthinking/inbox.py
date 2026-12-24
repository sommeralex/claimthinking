"""Hybrid MCP Task Inbox for Subscription-Native & Local-LLM Execution.

Solves the economic research dilemma cleanly and 100% legally:
- Researchers who already pay for Claude Pro/Max, Claude Desktop, Antigravity, or
  Cursor can queue epistemic tasks directly from the local Web Visualization Studio.
- Their OWN active local AI session reads those pending tasks via Claimthinking's
  MCP server (`list_pending_tasks`) using their existing subscription tokens (EUR 0
  extra API fees!) and writes verified outputs back (`submit_task_result`).
- A program connected over MCP only sees tasks it may read: public ones, unless the researcher
  allowed more for it (`mcp_access.py`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .dms import parse_tlp
from .models import TLPLevel
from .privacy import strictest_tlp
from .spaces import list_spaces, load_space_vault
from .stores import JsonFileNoSQLStore


COLLECTION = "mcp_task_inbox"


def create_inbox_task(
    vault_dir: Path,
    title: str,
    task_type: str,
    prompt: str,
    execution_mode: str = "mcp_subscription_handoff",  # mcp_subscription_handoff | local_ollama | api_key_frontier
    tlp: str = "TLP:CLEAR",
    target_id: str = "",
    created_by: str = "researcher",
) -> Dict[str, Any]:
    """Queue a structured task in the local NoSQL MCP inbox with TLP policy enforcement."""
    tlp_level = parse_tlp(tlp, TLPLevel.CLEAR)  # a label that cannot be read becomes TLP:RED
    if execution_mode == "api_key_frontier" and not tlp_level.allows_cloud_llm:
        raise PermissionError(
            f"Privacy Firewall: cannot assign {tlp_level.value} task to 'api_key_frontier'. "
            "Use 'local_ollama' instead."
        )

    now = datetime.now(timezone.utc)
    task_id = f"TASK-{int(now.timestamp() * 1000)}"
    task = {
        "id": task_id,
        "created_at": now.isoformat(),
        "completed_at": None,
        "status": "pending",
        "title": title.strip(),
        "task_type": task_type.strip(),
        "target_id": target_id.strip(),
        "tlp": tlp_level.value,
        "execution_mode": execution_mode,
        "created_by": created_by.strip() or "researcher",
        "completed_by": None,
        "prompt": prompt.strip(),
        "handoff_instruction": (
            f"In your active Claude Code / Antigravity / Cursor session, run MCP tool "
            f"`list_pending_tasks`, execute task {task_id} using `verify_quote` & `lint_knowledge_graph`, "
            f"and submit the answer with `submit_task_result`."
        ),
        "result": None,
    }
    store = JsonFileNoSQLStore(Path(vault_dir) / ".claimthinking" / "nosql")
    store.put(COLLECTION, task_id, task)
    return task


def list_inbox_tasks(vault_dir: Path, status: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return queued/completed hybrid tasks ordered newest-first."""
    store = JsonFileNoSQLStore(Path(vault_dir) / ".claimthinking" / "nosql")
    tasks = store.list_all(COLLECTION)
    if status:
        tasks = [t for t in tasks if t.get("status") == status]
    tasks.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    return tasks


def task_levels(vault_dir: Path, tasks: List[Dict[str, Any]]) -> Dict[str, TLPLevel]:
    """How private each task is: its own label, or that of the item it is about if that is stricter."""
    levels: Dict[str, List[Any]] = {t["id"]: [t.get("tlp") or TLPLevel.RED] for t in tasks}
    targets = {t["id"]: str(t["target_id"]) for t in tasks if t.get("target_id") not in (None, "", "general")}
    if targets:  # a task does not say which project it belongs to
        for space in list_spaces(vault_dir):
            vault, _, _ = load_space_vault(vault_dir, space["id"])
            for task_id, target in targets.items():
                levels[task_id] += [items[target].tlp for items in (vault.hypotheses, vault.papers, vault.claims) if target in items]
    return {task_id: strictest_tlp(found) for task_id, found in levels.items()}


def complete_inbox_task(
    vault_dir: Path,
    task_id: str,
    result_text: str,
    completed_by: str = "claude-subscription-mcp",
    citations_verified: bool = False,
) -> Dict[str, Any]:
    """Record a task result submitted by an active MCP agent or local Ollama runner."""
    store = JsonFileNoSQLStore(Path(vault_dir) / ".claimthinking" / "nosql")
    task = store.get(COLLECTION, task_id)
    if task is None:
        raise KeyError(f"Unknown inbox task: {task_id}")
    task["status"] = "completed"
    task["completed_at"] = datetime.now(timezone.utc).isoformat()
    task["completed_by"] = completed_by
    task["result"] = {
        "text": result_text.strip(),
        "citations_verified": bool(citations_verified),
    }
    store.put(COLLECTION, task_id, task)
    return task
