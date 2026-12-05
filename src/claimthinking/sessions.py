"""Persistent Multi-Turn Copilot Chat Sessions & Context Window Metering.

Stores conversation sessions safely per Project Space under `<space_dir>/.claimthinking/sessions/`
(gitignored so TLP:RED chats never leak into commits), reconstructs multi-turn message history
for Ollama `/api/chat`, and tracks live token occupancy vs. the active `num_ctx` window.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_SESSION_SEQ = 0


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~4 chars per token) for pre-flight budgets."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _safe_session_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "-", (raw or "").strip()).strip("-")
    return cleaned[:64]


def _sessions_dir(space_dir: Path) -> Path:
    d = Path(space_dir) / ".claimthinking" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _session_path(space_dir: Path, session_id: str) -> Path:
    sid = _safe_session_id(session_id)
    if not sid:
        raise ValueError("Invalid session ID.")
    sdir = _sessions_dir(space_dir).resolve()
    target = (sdir / f"{sid}.json").resolve()
    if sdir not in target.parents:
        raise ValueError("Invalid session path.")
    return target


def list_sessions(space_dir: Path, space_id: str = "default") -> List[Dict[str, Any]]:
    """List persisted chat sessions inside `space_dir`, sorted newest-updated first."""
    sdir = Path(space_dir) / ".claimthinking" / "sessions"
    if not sdir.exists():
        return []
    out: List[Dict[str, Any]] = []
    for f in sdir.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                data.setdefault("space_id", space_id)
                data.setdefault("messages", [])
                out.append(data)
        except Exception:
            continue
    out.sort(key=lambda s: s.get("updated_at") or s.get("created_at") or "", reverse=True)
    return out


def create_session(
    space_dir: Path,
    space_id: str = "default",
    title: str = "New Research Chat",
    model: str = "qwen4:35b-a3b",
) -> Dict[str, Any]:
    """Create and persist a new Copilot chat session."""
    global _SESSION_SEQ
    _SESSION_SEQ += 1
    now = datetime.now(timezone.utc).isoformat()
    sid = f"sess-{int(time.time() * 1000)}-{_SESSION_SEQ}"
    session = {
        "id": sid,
        "space_id": space_id,
        "title": (title or "New Research Chat").strip()[:80],
        "model": model,
        "created_at": now,
        "updated_at": now,
        "messages": [],
        "last_context_metrics": None,
    }
    _session_path(space_dir, sid).write_text(
        json.dumps(session, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return session


def load_session(
    space_dir: Path,
    session_id: Optional[str],
    space_id: str = "default",
    model: str = "qwen4:35b-a3b",
    create_if_missing: bool = True,
) -> Dict[str, Any]:
    """Load an existing session by ID, or fall back to newest / create fresh."""
    sid = _safe_session_id(session_id or "")
    if sid:
        p = _session_path(space_dir, sid)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    existing = list_sessions(space_dir, space_id=space_id)
    if existing and not sid:
        return existing[0]
    if create_if_missing:
        return create_session(space_dir, space_id=space_id, model=model)
    raise KeyError(f"Unknown session: {session_id}")


def delete_session(space_dir: Path, session_id: str) -> bool:
    """Remove a saved chat session file cleanly."""
    p = _session_path(space_dir, session_id)
    if p.exists():
        p.unlink()
        return True
    return False


def select_history_within_budget(
    messages: List[Dict[str, Any]],
    budget_tokens: int,
) -> Tuple[List[Dict[str, str]], int, int]:
    """Return `(recent_turns, used_history_tokens, trimmed_count)` fitting within `budget_tokens`."""
    if not messages or budget_tokens <= 0:
        return [], 0, len(messages or [])

    kept_reversed: List[Dict[str, str]] = []
    used = 0
    trimmed = 0
    for idx in range(len(messages) - 1, -1, -1):
        m = messages[idx]
        role = str(m.get("role") or "user")
        content = str(m.get("content") or m.get("text") or "")
        toks = estimate_tokens(content) + 4
        if kept_reversed and (used + toks > budget_tokens):
            trimmed = idx + 1
            break
        kept_reversed.append({"role": role, "content": content})
        used += toks

    kept_reversed.reverse()
    return kept_reversed, used, trimmed


def build_context_window_metrics(
    system_text: str,
    workspace_context_text: str,
    history_turns: List[Dict[str, str]],
    current_user_text: str,
    reply_text: str,
    ctx_limit: int,
    measured_prompt_tokens: Optional[int] = None,
    measured_eval_tokens: Optional[int] = None,
    trimmed_turns: int = 0,
) -> Dict[str, Any]:
    """Assemble honest live Context Window breakdown (measured by Ollama when available)."""
    sys_est = estimate_tokens(system_text)
    ws_est = estimate_tokens(workspace_context_text)
    hist_est = sum(estimate_tokens(t.get("content", "")) + 4 for t in history_turns)
    cur_est = estimate_tokens(current_user_text)
    est_prompt = sys_est + ws_est + hist_est + cur_est

    prompt_tokens = int(measured_prompt_tokens) if measured_prompt_tokens else est_prompt
    completion_tokens = int(measured_eval_tokens) if measured_eval_tokens else estimate_tokens(reply_text)
    used_tokens = prompt_tokens + completion_tokens
    safe_limit = max(1024, int(ctx_limit or 32768))
    pct = round(min(100.0, (used_tokens / safe_limit) * 100.0), 1)

    return {
        "measured": bool(measured_prompt_tokens),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "used_tokens": used_tokens,
        "ctx_limit": safe_limit,
        "remaining_tokens": max(0, safe_limit - used_tokens),
        "pct_used": pct,
        "trimmed_turns": trimmed_turns,
        "turns_in_window": len(history_turns) + (2 if reply_text else 0),
        "breakdown": {
            "system_tokens_est": sys_est,
            "workspace_tokens_est": ws_est,
            "history_tokens_est": hist_est,
            "current_msg_tokens_est": cur_est,
        },
    }


def append_turn_to_session(
    space_dir: Path,
    space_id: str,
    session_id: str,
    user_message: str,
    assistant_reply: str,
    source_mode: str,
    model: str,
    timing: Dict[str, Any],
    context_window: Dict[str, Any],
) -> Dict[str, Any]:
    """Persist user turn + assistant reply + latest context metrics onto disk."""
    sess = load_session(space_dir, session_id, space_id=space_id, model=model, create_if_missing=True)
    now = datetime.now(timezone.utc).isoformat()
    msgs = list(sess.get("messages") or [])

    if not msgs or sess.get("title") == "New Research Chat":
        clean_title = re.sub(r"\s+", " ", user_message).strip()
        if clean_title:
            sess["title"] = clean_title[:56] + ("…" if len(clean_title) > 56 else "")

    msgs.append({"role": "user", "content": user_message, "ts": now})
    msgs.append(
        {
            "role": "assistant",
            "content": assistant_reply,
            "ts": now,
            "source": source_mode,
            "model": model,
            "timing": timing,
            "context_window": context_window,
        }
    )
    sess["messages"] = msgs
    sess["model"] = model
    sess["updated_at"] = now
    sess["last_context_metrics"] = context_window

    _session_path(space_dir, sess["id"]).write_text(
        json.dumps(sess, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return sess
