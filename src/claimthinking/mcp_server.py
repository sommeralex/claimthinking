"""Pure-Python JSON-RPC 2.0 MCP Server (stdio) for Claimthinking.

Zero external MCP SDK requirement on Python 3.9+ so any IDE/agent (Antigravity,
Claude Code, Cursor, local Ollama tool-use agents) receives deterministic citation
verification, knowledge linting, hypothesis navigation, ACH matrices, and Agent
Traffic Light governance over standard MCP tools, resources, and prompts.

Privacy: `self.vault` and `self.index` hold only what the connected program may read
(`mcp_access.py`), so a tool built on them cannot hand out more. Tools that read anything else from
the project folder must filter it themselves (tasks, own radar topics, audit totals).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, IO, List, Optional

from .agents import evaluate_agent_traffic_light, run_maxim_counter_probe
from .benchmark import (
    evaluate_and_save_external_run,
    get_benchmark_prompts_for_agent,
    get_reference_model_profiles,
    list_ollama_models,
    merge_saved_benchmarks,
)
from .collab import check_access_mode_policy, detect_runtime_environment, load_agent_audit, record_agent_event
from .dms import build_dms_manifest, parse_tlp
from .graph import ResearchVault, load_vault
from .inbox import complete_inbox_task, list_inbox_tasks, task_levels
from .linter import export_shacl_shapes_ttl, lint_vault
from .mcp_access import (
    allowed_level,
    clean_client_name,
    may_read,
    note_connection,
    restrict_vault,
    withheld_notice,
)
from .models import TLPLevel
from .radar import evaluate_potential_radar
from .corpus import MEANING_SECONDS_WHILE_WAITING, open_index
from .thematic import build_thematic_links
from .verifier import verify_quote_against_paper


MCP_PROTOCOL_VERSION = "2024-11-05"


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_evidence",
        "description": "Search papers and approved claims with strict Evidence vs. Synthesis separation and zero-guess threshold refusal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Research query or technical terms."},
                "limit": {"type": "integer", "default": 6},
                "include_candidates": {"type": "boolean", "default": False},
                "apply_maxims": {"type": "boolean", "default": True},
            },
            "required": ["query"],
        },
    },
    {
        "name": "verify_quote",
        "description": "Deterministically verify whether a verbatim quote appears on the cited page of a vault paper.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citation_key": {"type": "string"},
                "quote": {"type": "string"},
                "page": {"type": "integer"},
            },
            "required": ["citation_key", "quote"],
        },
    },
    {
        "name": "navigate_hypothesis",
        "description": "Return a hypothesis neighborhood (supporting, contradicting, candidate claims, Toulmin tree, and papers).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hypothesis_id": {"type": "string"},
            },
            "required": ["hypothesis_id"],
        },
    },
    {
        "name": "get_ach_matrix",
        "description": "Evaluate competing hypotheses in a Heuer ACH Matrix ranked by fewest hard contradictions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "competing_group": {"type": "string"},
            },
        },
    },
    {
        "name": "lint_knowledge_graph",
        "description": "Run the deterministic Knowledge Linter (provenance, SHACL rules, Popper falsification, SI units, numeric contradictions, TLP privacy).",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "maxim_counter_probe",
        "description": "Compare search rankings with vs. without maxims to detect methodological bias.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "agent_traffic_light",
        "description": "Evaluate task scale, TLP privacy constraints, and multi-agent cost/verifier guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_items": {"type": "integer"},
                "has_machine_verifier": {"type": "boolean"},
                "tlp": {"type": "string", "default": "TLP:CLEAR"},
                "requires_frontier_reasoning": {"type": "boolean", "default": False},
                "max_spend_eur": {"type": "number", "default": 0.0},
            },
            "required": ["num_items", "has_machine_verifier"],
        },
    },
    {
        "name": "potential_radar",
        "description": "Rank open research problems across 5 cited criteria and propose smallest verifiable contributions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "model_benchmarks",
        "description": "Return local vs. frontier epistemic benchmark profiles, saved Ollama runs, and available local Ollama models.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "log_agent_prompt",
        "description": "Record a standardized, researcher-attributed prompt/action audit entry across Windows/Linux/macOS with ToS & TLP compliance check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "researcher": {"type": "string"},
                "agent_client": {"type": "string", "default": "mcp"},
                "model_id": {"type": "string", "default": "ollama:qwen4:35b-a3b"},
                "access_mode": {"type": "string", "default": "local_ollama_cluster"},
                "tlp": {"type": "string", "default": "TLP:CLEAR"},
                "prompt_summary": {"type": "string"},
                "estimated_tokens": {"type": "integer", "default": 0},
            },
            "required": ["prompt_summary"],
        },
    },
    {
        "name": "suggest_thematic_links",
        "description": "Compute cross-document thematic similarity links across papers and hypotheses using the pluggable Vector/NoSQL stores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "use_ollama_embeddings": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "list_pending_tasks",
        "description": "List tasks queued in Claimthinking's Hybrid MCP Task Inbox for execution with your active subscription or local agent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "default": "pending"},
            },
        },
    },
    {
        "name": "submit_task_result",
        "description": "Submit verified output for a queued Hybrid MCP Inbox task back to the Claimthinking workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "result_text": {"type": "string"},
                "completed_by": {"type": "string", "default": "claude-subscription-mcp"},
                "citations_verified": {"type": "boolean", "default": False},
            },
            "required": ["task_id", "result_text"],
        },
    },
    {
        "name": "get_benchmark_suite",
        "description": "Retrieve the 6 standardized epistemic benchmark prompts (BM-01..BM-06) so the active Frontier or local model can run a self-benchmark.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "submit_frontier_benchmark",
        "description": "Grade and persist a Frontier/IDE model's own responses to BM-01..BM-06 alongside measured local Ollama runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_label": {"type": "string", "description": "Human-readable model name (e.g. 'Gemini 4 Hydrogen', 'Claude Opus 4.5')"},
                "agent_client": {"type": "string", "default": "mcp-agent"},
                "responses": {"type": "object", "description": "Map of case_id (BM-01..BM-06) -> raw model response"},
                "notes": {"type": "string", "default": ""},
            },
            "required": ["model_label", "responses"],
        },
    },
]


PROMPT_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "adversarial-falsify",
        "description": "Challenge a hypothesis using verified counter-evidence and Heuer ACH prioritization.",
        "arguments": [
            {"name": "hypothesis_id", "description": "Target hypothesis ID (e.g. H-001)", "required": True}
        ],
    },
    {
        "name": "toulmin-extract",
        "description": "Extract a candidate claim with verbatim quote, page locator, and Toulmin role.",
        "arguments": [
            {"name": "citation_key", "description": "Paper ID in vault", "required": True}
        ],
    },
]


class ClaimthinkingMCPServer:
    """Stateful MCP JSON-RPC 2.0 handler bound to a Claimthinking vault."""

    def __init__(self, vault_dir: Path):
        self.vault_dir = Path(vault_dir)
        self.client = ""  # the name the program gives when it connects
        self._loaded: Any = None
        self.refresh_vault()

    def _files_now(self) -> tuple:
        """Changes when a file of the project changes, for example when its privacy label does."""
        found = []
        for pattern in ("maxims.md", "papers/*.md", "claims/*.md", "hypotheses/*.md", "concepts/*.md"):
            for f in sorted(self.vault_dir.glob(pattern)):
                st = f.stat()
                found.append((pattern, f.name, st.st_mtime_ns, st.st_size))
        return tuple(found)

    def refresh_vault(self) -> None:
        """Load what this program may read now, if the project or the researcher's decision changed."""
        allowed = allowed_level(self.vault_dir, self.client)
        state = (allowed, self._files_now())
        if state == self._loaded:
            return
        self.allowed = allowed
        self.vault, self.withheld = restrict_vault(load_vault(self.vault_dir), allowed)
        # A restricted view has an index of its own: syncing the shared one with it would throw the
        # private pages out of the researcher's search.
        self.index = open_index(self.vault_dir, f"mcp-{allowed.name.lower()}" if any(self.withheld.values()) else "")
        self.index.sync(
            list(self.vault.papers.values()), list(self.vault.claims.values()), meaning_seconds=MEANING_SECONDS_WHILE_WAITING
        )
        self._loaded = state

    def _tasks(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """The tasks this program may read."""
        tasks = list_inbox_tasks(self.vault_dir, status=status)
        levels = task_levels(self.vault_dir, tasks)
        return [t for t in tasks if may_read(self.allowed, levels[t["id"]])]

    def _notice(self) -> str:
        tasks = list_inbox_tasks(self.vault_dir)
        return withheld_notice({**self.withheld, "tasks": len(tasks) - len(self._tasks())})

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single JSON-RPC 2.0 message and return a response dict (or None for notifications)."""
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications have no id and expect no reply
        if req_id is None and method.startswith("notifications/"):
            return None

        try:
            if method == "initialize":
                self.client = clean_client_name((params.get("clientInfo") or {}).get("name"))
                note_connection(self.vault_dir, self.client)
            self.refresh_vault()  # a new label or a withdrawn decision counts at once
            if method == "initialize":
                return self._ok(
                    req_id,
                    {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {
                            "tools": {"listChanged": False},
                            "resources": {"subscribe": False, "listChanged": False},
                            "prompts": {"listChanged": False},
                        },
                        "serverInfo": {
                            "name": "claimthinking-mcp",
                            "version": "0.1.0",
                        },
                        **({"instructions": notice} if (notice := self._notice()) else {}),
                    },
                )
            if method == "ping":
                return self._ok(req_id, {})
            if method == "tools/list":
                return self._ok(req_id, {"tools": TOOL_DEFINITIONS})
            if method == "tools/call":
                return self._ok(req_id, self._call_tool(params.get("name", ""), params.get("arguments") or {}))
            if method == "resources/list":
                return self._ok(req_id, {"resources": self._list_resources()})
            if method == "resources/read":
                return self._ok(req_id, self._read_resource(params.get("uri", "")))
            if method == "prompts/list":
                return self._ok(req_id, {"prompts": PROMPT_DEFINITIONS})
            if method == "prompts/get":
                return self._ok(req_id, self._get_prompt(params.get("name", ""), params.get("arguments") or {}))
            return self._err(req_id, -32601, f"Method not found: {method}")
        except KeyError as exc:
            # "Unknown" may mean "left out": without the notice, the AI would report that it does not exist.
            return self._err(req_id, -32602, " ".join(x for x in (str(exc.args[0] if exc.args else exc), self._notice()) if x))
        except Exception as exc:
            return self._err(req_id, -32000, str(exc))

    def _call_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        payload: Any
        if name == "search_evidence":
            res = self.index.search(
                query=str(args.get("query", "")),
                limit=int(args.get("limit", 6)),
                include_candidates=bool(args.get("include_candidates", False)),
                maxims=self.vault.maxims if args.get("apply_maxims", True) else [],
            )
            payload = {
                "query": res.query,
                "found": res.found,
                "message": res.message,
                "evidenced_hits": [asdict(h) for h in res.evidenced_hits],
                "unverified_hits": [asdict(h) for h in res.unverified_hits],
                "synthesis": res.synthesis,
                "maxims_applied": res.maxims_applied,
                "method": res.method,
            }
        elif name == "verify_quote":
            ckey = str(args.get("citation_key", ""))
            paper = self.vault.papers.get(ckey)
            vres = verify_quote_against_paper(
                quote=str(args.get("quote", "")),
                paper=paper,
                cited_page=args.get("page"),
                citation_key=ckey,
            )
            payload = {
                "status": vres.status.value,
                "citation_key": vres.citation_key,
                "cited_page": vres.page,
                "matched_page": vres.matched_page,
                "similarity": vres.similarity,
                "context_excerpt": vres.context_excerpt,
                "reason": vres.reason,
            }
        elif name == "navigate_hypothesis":
            payload = self.vault.get_hypothesis_neighborhood(str(args["hypothesis_id"]))
        elif name == "get_ach_matrix":
            payload = self.vault.get_ach_matrix(group=args.get("competing_group"))
        elif name == "lint_knowledge_graph":
            payload = lint_vault(self.vault)
        elif name == "maxim_counter_probe":
            payload = run_maxim_counter_probe(
                query=str(args.get("query", "")),
                maxims=self.vault.maxims,
                search_fn=self.index.search,
            )
        elif name == "agent_traffic_light":
            dec = evaluate_agent_traffic_light(
                num_items=int(args.get("num_items", 1)),
                has_machine_verifier=bool(args.get("has_machine_verifier", False)),
                tlp=parse_tlp(args.get("tlp"), TLPLevel.CLEAR),
                requires_frontier_reasoning=bool(args.get("requires_frontier_reasoning", False)),
                max_spend_eur=float(args.get("max_spend_eur", 0.0)),
            )
            payload = asdict(dec)
        elif name == "potential_radar":
            # Topics the researcher wrote down carry no privacy label, so they count as private.
            own = (self.vault_dir / "radar" / "potential_radar.json").exists()
            hide = own and not may_read(self.allowed, TLPLevel.RED)
            payload = evaluate_potential_radar(self.vault, problems_override=[] if hide else None)
            if hide:
                payload["note"] = "The researcher's own topics are left out, because they have no privacy label."
        elif name == "model_benchmarks":
            payload = {
                "reference_profiles": get_reference_model_profiles(),
                "saved_local_runs": merge_saved_benchmarks(
                    self.vault_dir / "benchmarks",
                    self.vault_dir / ".claimthinking" / "benchmarks",
                ),
                "ollama_models": list_ollama_models(),
            }
        elif name == "get_benchmark_suite":
            payload = {"cases": get_benchmark_prompts_for_agent()}
        elif name == "submit_frontier_benchmark":
            report = evaluate_and_save_external_run(
                model_label=str(args["model_label"]),
                responses_by_id=dict(args["responses"]),
                origin="measured_frontier_run",
                agent_client=str(args.get("agent_client") or "mcp-agent"),
                save_dir=self.vault_dir / ".claimthinking" / "benchmarks",
                notes=str(args.get("notes") or ""),
            )
            payload = report
        elif name == "log_agent_prompt":
            tlp_lvl = parse_tlp(args.get("tlp"), TLPLevel.CLEAR)
            access_mode = str(args.get("access_mode") or "local_ollama_cluster")
            policy = check_access_mode_policy(access_mode, tlp_lvl)
            env_info = detect_runtime_environment()
            ev = record_agent_event(
                vault_dir=self.vault_dir,
                researcher=str(args.get("researcher") or env_info["default_user"]),
                action="mcp_prompt",
                prompt_summary=str(args.get("prompt_summary") or ""),
                agent_client=str(args.get("agent_client") or "mcp"),
                model_id=str(args.get("model_id") or "ollama:qwen4:35b-a3b"),
                access_mode=access_mode,
                tlp=tlp_lvl.value,
                estimated_tokens=int(args.get("estimated_tokens") or 0),
                verified_outcome="allowed" if policy["allowed"] else "policy_blocked",
            )
            payload = {
                "logged": asdict(ev),
                "policy": policy,
            }
            if may_read(self.allowed, TLPLevel.RED):  # names, use and cost of everyone on the team carry no label
                payload["audit_totals"] = load_agent_audit(self.vault_dir, limit=10)["by_researcher"]
        elif name == "suggest_thematic_links":
            payload = build_thematic_links(
                self.vault,
                use_ollama_embeddings=bool(args.get("use_ollama_embeddings", False)),
                store=not any(self.withheld.values()),  # a partial result must not replace the researcher's
            )
        elif name == "list_pending_tasks":
            status_filter = args.get("status")
            payload = {"tasks": self._tasks(status_filter)}
        elif name == "submit_task_result":
            if str(args["task_id"]) not in {t["id"] for t in self._tasks()}:
                raise KeyError(f"No task {args['task_id']} for this connection")  # the answer would hold its text
            payload = complete_inbox_task(
                vault_dir=self.vault_dir,
                task_id=str(args["task_id"]),
                result_text=str(args.get("result_text") or ""),
                completed_by=str(args.get("completed_by") or "claude-subscription-mcp"),
                citations_verified=bool(args.get("citations_verified", False)),
            )
        else:
            raise KeyError(f"Unknown MCP tool: {name}")

        notice = self._notice()
        return {
            "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}]
            + ([{"type": "text", "text": notice}] if notice else []),
            "isError": False,
        }

    def _list_resources(self) -> List[Dict[str, Any]]:
        resources = [
            {
                "uri": "claimthinking://vault/dms-manifest",
                "name": "DMS Inventory Manifest (ISO 15489 / Dublin Core)",
                "mimeType": "application/json",
            },
            {
                "uri": "claimthinking://vault/shacl-shapes",
                "name": "W3C SHACL Epistemic Graph Shapes",
                "mimeType": "text/turtle",
            },
            {
                "uri": "claimthinking://vault/maxims",
                "name": "Active Methodological Maxims",
                "mimeType": "text/markdown",
            },
            {
                "uri": "claimthinking://inbox/pending",
                "name": "Pending Hybrid MCP Inbox Tasks",
                "mimeType": "application/json",
            },
        ]
        for hid in sorted(self.vault.hypotheses):
            resources.append(
                {
                    "uri": f"claimthinking://hypotheses/{hid}",
                    "name": f"Hypothesis {hid}: {self.vault.hypotheses[hid].title}",
                    "mimeType": "application/json",
                }
            )
        return resources

    def _read_resource(self, uri: str) -> Dict[str, Any]:
        if uri == "claimthinking://vault/dms-manifest":
            text = json.dumps(build_dms_manifest(list(self.vault.papers.values())), indent=2)
            mime = "application/json"
        elif uri == "claimthinking://vault/shacl-shapes":
            text = export_shacl_shapes_ttl()
            mime = "text/turtle"
        elif uri == "claimthinking://vault/maxims":
            text = "\n".join(f"- {m}" for m in self.vault.maxims)
            mime = "text/markdown"
        elif uri == "claimthinking://inbox/pending":
            text = json.dumps(self._tasks("pending"), indent=2)
            mime = "application/json"
        elif uri.startswith("claimthinking://hypotheses/"):
            hid = uri.split("claimthinking://hypotheses/", 1)[1]
            text = json.dumps(self.vault.get_hypothesis_neighborhood(hid), indent=2)
            mime = "application/json"
        else:
            raise KeyError(f"Unknown resource URI: {uri}")
        contents = [{"uri": uri, "mimeType": mime, "text": text}]
        notice = self._notice()
        if notice:
            contents.append({"uri": "claimthinking://privacy", "mimeType": "text/plain", "text": notice})
        return {"contents": contents}

    def _get_prompt(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if name == "adversarial-falsify":
            hid = str(args.get("hypothesis_id", "H-001"))
            hood = self.vault.get_hypothesis_neighborhood(hid)
            return {
                "description": f"Adversarial falsification prompt for {hid}",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"Review hypothesis {hid} ({hood['hypothesis']['title']}) and its "
                                f"falsification criterion: '{hood['hypothesis']['falsification_criterion']}'. "
                                "Use verify_quote and get_ach_matrix to surface the strongest counter-evidence."
                            ),
                        },
                    }
                ],
            }
        if name == "toulmin-extract":
            ckey = str(args.get("citation_key", ""))
            return {
                "description": f"Toulmin claim extraction prompt for {ckey}",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": (
                                f"Inspect paper '{ckey}', extract candidate claims with exact verbatim quotes "
                                "and page numbers, verify each via verify_quote, and classify its Toulmin role."
                            ),
                        },
                    }
                ],
            }
        raise KeyError(f"Unknown prompt: {name}")

    @staticmethod
    def _ok(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def run_stdio_server(
    vault_dir: Path,
    stdin: Optional[IO[str]] = None,
    stdout: Optional[IO[str]] = None,
) -> None:
    """Run line-delimited JSON-RPC 2.0 MCP loop over stdio."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    server = ClaimthinkingMCPServer(vault_dir=vault_dir)

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            out_stream.write(json.dumps(err) + "\n")
            out_stream.flush()
            continue

        resp = server.handle_request(req)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()
