"""Multi-researcher collaboration, standardized agent prompt logging, and ToS-safe routing.

Provides cross-platform (Windows, Linux, macOS, Docker) user attribution, ISO 15489
prompt/verification audit logging, a multiplayer epistemic whiteboard, and policy checks
that steer teams away from risky single-seat credential sharing toward legal local-cluster
or per-user API-key pooling.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import TLPLevel


# `tlp_red_safe`: private items may be used without a further decision. Only true if the text stays on this computer.
VALID_ACCESS_MODES = {
    "local_ollama": {
        "legal_tos": True,
        "multi_user_safe": True,
        "tlp_red_safe": True,
        "summary": "Open-weight model with Ollama on this computer. Private items stay here.",
    },
    "local_ollama_cluster": {
        "legal_tos": True,
        "multi_user_safe": True,
        "tlp_red_safe": False,
        "summary": "Open-weight model on a server of the lab. That is another computer: more than public items only after a recorded decision.",
    },
    "official_api_key_pool": {
        "legal_tos": True,
        "multi_user_safe": True,
        "tlp_red_safe": False,
        "summary": "Official pay-per-token API key (Anthropic/Gemini/OpenRouter/LibreChat) with per-researcher ledger quotas (TLP:CLEAR only).",
    },
    "individual_ide_seat": {
        "legal_tos": True,
        "multi_user_safe": False,
        "tlp_red_safe": False,
        "summary": "Personal Claude/Gemini subscription bound strictly to one named individual; others run their own seat or local models.",
    },
    "shared_personal_vm_seat": {
        "legal_tos": False,
        "multi_user_safe": False,
        "tlp_red_safe": False,
        "summary": "DISCOURAGED: Sharing one personal subscription across multiple users on a VM violates typical provider ToS and blurs accountability.",
    },
}


@dataclass
class AgentAuditEvent:
    """Single attributed prompt/action audit entry across Windows/Linux/macOS."""

    timestamp: str
    researcher: str
    os_platform: str
    in_docker: bool
    agent_client: str             # e.g., antigravity | claude-code | cursor | web-ui | mcp
    model_id: str                 # e.g., ollama:qwen4:35b-a3b | api:claude | deterministic
    access_mode: str              # one of VALID_ACCESS_MODES keys
    action: str                   # search | verify_quote | ach | lint | note | prompt
    tlp: str
    prompt_summary: str
    estimated_tokens: int = 0
    estimated_cost_eur: float = 0.0
    verified_outcome: str = "deterministic"


def detect_runtime_environment() -> Dict[str, Any]:
    """Detect current OS (Windows/Linux/macOS), container state, and default git identity."""
    sys_name = platform.system() or "Unknown"
    in_docker = Path("/.dockerenv").exists() or os.environ.get("CLAIMTHINKING_DOCKER") == "1"
    default_user = (
        os.environ.get("CLAIMTHINKING_USER")
        or os.environ.get("USER")
        or os.environ.get("USERNAME")
        or _git_user_name()
        or "researcher"
    )
    return {
        "os": sys_name,
        "release": platform.release(),
        "arch": platform.machine(),
        "in_docker": in_docker,
        "default_user": default_user,
        "ollama_base_url": os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
    }


def _git_user_name() -> str:
    try:
        res = subprocess.run(
            ["git", "config", "user.name"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def check_access_mode_policy(access_mode: str, tlp: TLPLevel = TLPLevel.CLEAR) -> Dict[str, Any]:
    """Validate whether a multi-user access mode is ToS-compliant and TLP-safe."""
    info = VALID_ACCESS_MODES.get(access_mode)
    if info is None:
        return {
            "allowed": False,
            "reason": f"Unknown access mode '{access_mode}'.",
            "policy": {},
        }
    if not info["legal_tos"]:
        return {
            "allowed": False,
            "reason": (
                "Policy block: sharing a single personal subscription across users via a VM "
                "conflicts with single-seat license terms. Use 'local_ollama_cluster' or "
                "'official_api_key_pool' with per-user ledger attribution instead."
            ),
            "policy": info,
        }
    if not tlp.allows_cloud_llm and not info["tlp_red_safe"]:
        return {
            "allowed": False,
            "reason": (
                f"Privacy block: {tlp.value} items stay on this computer ('local_ollama') "
                "until someone allows another place for this project under Settings."
            ),
            "policy": info,
        }
    return {"allowed": True, "reason": "Compliant.", "policy": info}


def record_agent_event(
    vault_dir: Path,
    researcher: str,
    action: str,
    prompt_summary: str,
    agent_client: str = "web-ui",
    model_id: str = "deterministic",
    access_mode: str = "local_ollama",
    tlp: str = "TLP:CLEAR",
    estimated_tokens: int = 0,
    estimated_cost_eur: float = 0.0,
    verified_outcome: str = "ok",
) -> AgentAuditEvent:
    """Append an attributed prompt/action audit event to `.claimthinking/collab_audit.jsonl`."""
    env = detect_runtime_environment()
    event = AgentAuditEvent(
        timestamp=datetime.now(timezone.utc).isoformat(),
        researcher=(researcher or env["default_user"]).strip(),
        os_platform=env["os"],
        in_docker=bool(env["in_docker"]),
        agent_client=agent_client,
        model_id=model_id,
        access_mode=access_mode,
        action=action,
        tlp=tlp,
        # Truncate raw prompt summary to avoid bloating audit index while keeping traceability
        prompt_summary=prompt_summary.strip()[:280],
        estimated_tokens=int(estimated_tokens),
        estimated_cost_eur=round(float(estimated_cost_eur), 5),
        verified_outcome=verified_outcome,
    )
    audit_dir = Path(vault_dir) / ".claimthinking"
    audit_dir.mkdir(parents=True, exist_ok=True)
    log_path = audit_dir / "collab_audit.jsonl"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
    return event


def load_agent_audit(vault_dir: Path, limit: int = 100) -> Dict[str, Any]:
    """Load recent attributed prompt/action audit records and per-researcher totals."""
    log_path = Path(vault_dir) / ".claimthinking" / "collab_audit.jsonl"
    events: List[Dict[str, Any]] = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    by_user: Dict[str, Dict[str, Any]] = {}
    for ev in events:
        user = ev.get("researcher", "unknown")
        bucket = by_user.setdefault(
            user,
            {
                "researcher": user,
                "events": 0,
                "tokens": 0,
                "cost_eur": 0.0,
                "platforms": set(),
                "models": set(),
            },
        )
        bucket["events"] += 1
        bucket["tokens"] += int(ev.get("estimated_tokens", 0))
        bucket["cost_eur"] = round(bucket["cost_eur"] + float(ev.get("estimated_cost_eur", 0.0)), 4)
        bucket["platforms"].add(ev.get("os_platform", "Unknown"))
        bucket["models"].add(ev.get("model_id", "unknown"))

    summary = [
        {
            "researcher": b["researcher"],
            "events": b["events"],
            "tokens": b["tokens"],
            "cost_eur": b["cost_eur"],
            "platforms": sorted(b["platforms"]),
            "models": sorted(b["models"]),
        }
        for b in sorted(by_user.values(), key=lambda x: x["events"], reverse=True)
    ]

    return {
        "total_events": len(events),
        "by_researcher": summary,
        "recent_events": list(reversed(events[-limit:])),
        "access_modes": VALID_ACCESS_MODES,
    }


def add_whiteboard_note(
    vault_dir: Path,
    researcher: str,
    target_id: str,
    note_type: str,
    text: str,
) -> Dict[str, Any]:
    """Add an attributed collaborative whiteboard note linked to a hypothesis/claim."""
    env = detect_runtime_environment()
    note = {
        "id": f"WB-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "researcher": (researcher or env["default_user"]).strip(),
        "os_platform": env["os"],
        "target_id": target_id.strip() or "general",
        "note_type": note_type.strip() or "observation",  # observation | challenge | question | action
        "text": text.strip(),
    }
    notes_dir = Path(vault_dir) / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    wb_file = notes_dir / "whiteboard.jsonl"
    with wb_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(note, ensure_ascii=False) + "\n")

    record_agent_event(
        vault_dir=vault_dir,
        researcher=note["researcher"],
        action="whiteboard_note",
        prompt_summary=f"[{note['target_id']}] {note['text']}",
        agent_client="whiteboard-ui",
        model_id="human",
        access_mode="local_ollama",
    )
    return note


def load_whiteboard_notes(vault_dir: Path) -> List[Dict[str, Any]]:
    """Read collaborative whiteboard annotations in reverse chronological order."""
    wb_file = Path(vault_dir) / "notes" / "whiteboard.jsonl"
    if not wb_file.exists():
        return []
    items: List[Dict[str, Any]] = []
    for line in wb_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(items))
