"""Background Jobs with progress, cancellation and on-disk records.

Long-running corpus work (re-indexing thousands of pages, building document digests with a local
model, computing thematic links, deep searches that drill into page ranges) must not block an HTTP
request or the browser. A job runs in a small thread pool, reports `done / total` progress, can be
cancelled cooperatively, and is persisted under `<vault>/.claimthinking/jobs/<id>.json` so the UI
can show it again after a page reload. Results stay on this machine (same TLP rules as the vault).

Plain keyword search stays synchronous: on an indexed corpus it answers in ~0.1 s and does not
need a progress bar. Jobs are for work whose duration grows with the corpus or with model calls.
"""

from __future__ import annotations

import json
import os
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

JobFn = Callable[["JobContext"], Dict[str, Any]]


class JobCancelled(Exception):
    """Raised by `JobContext.check_cancel()` to stop a job early."""


class JobContext:
    """Handed to a job function: report progress and poll for cancellation."""

    def __init__(self, manager: "JobManager", job_id: str):
        self._manager = manager
        self.job_id = job_id

    def progress(self, done: int, total: int, message: str = "") -> None:
        self._manager._update(self.job_id, done=done, total=total, message=message)

    def should_cancel(self) -> bool:
        return self._manager._is_cancel_requested(self.job_id)

    def check_cancel(self) -> None:
        if self.should_cancel():
            raise JobCancelled()


class JobManager:
    """Thread-pool job runner with persisted job records (one manager per vault root)."""

    def __init__(self, vault_dir: Path, max_workers: int = 2):
        self.jobs_dir = Path(vault_dir) / ".claimthinking" / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="ct-job")
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._cancel: set = set()
        self._last_persist: Dict[str, float] = {}
        self._load_existing()

    # ---------------------------------------------------------------- persistence
    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def _persist(self, job: Dict[str, Any], force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_persist.get(job["id"], 0.0) < 0.5:
            return  # throttle disk writes during fast progress updates
        self._last_persist[job["id"]] = now
        tmp = self._path(job["id"]).with_suffix(".json.tmp")
        tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self._path(job["id"]))

    def _load_existing(self) -> None:
        for f in sorted(self.jobs_dir.glob("*.json")):
            try:
                job = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if job.get("status") in ("queued", "running"):
                # The process that ran it is gone; say so instead of showing a frozen progress bar.
                job["status"] = "interrupted"
                job["message"] = "Server restarted while this job was running. Start it again."
                job["finished_at"] = job.get("finished_at") or _now()
                tmp = f.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, f)
            self._jobs[job["id"]] = job

    # ---------------------------------------------------------------- API
    def submit(self, kind: str, fn: JobFn, title: str = "", space_id: str = "default", params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        job_id = f"job-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        job = {
            "id": job_id,
            "kind": kind,
            "title": title or kind,
            "space_id": space_id,
            "params": params or {},
            "status": "queued",
            "done": 0,
            "total": 0,
            "message": "Waiting for a free worker…",
            "result": None,
            "error": None,
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._persist(job, force=True)
        self._pool.submit(self._run, job_id, fn)
        return dict(job)

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def list(self, space_id: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            jobs = [dict(j) for j in self._jobs.values() if space_id is None or j.get("space_id") == space_id]
        jobs.sort(key=lambda j: j.get("created_at") or "", reverse=True)
        for j in jobs:  # listings stay light; full results via get()
            j.pop("result", None)
            j.pop("trace", None)
        return jobs[:limit]

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] not in ("queued", "running"):
                return False
            self._cancel.add(job_id)
            job["message"] = "Cancelling…"
            self._persist(job, force=True)
            return True

    def wait(self, job_id: str, timeout: float = 30.0) -> Optional[Dict[str, Any]]:
        """Block until a job finishes (tests / CLI)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = self.get(job_id)
            if job and job["status"] not in ("queued", "running"):
                return job
            time.sleep(0.05)
        return self.get(job_id)

    # ---------------------------------------------------------------- internals
    def _is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._cancel

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            self._persist(job)

    def _run(self, job_id: str, fn: JobFn) -> None:
        ctx = JobContext(self, job_id)
        with self._lock:
            job = self._jobs[job_id]
            if job_id in self._cancel:
                job.update(status="cancelled", message="Cancelled before it started.", finished_at=_now())
                self._persist(job, force=True)
                return
            job.update(status="running", started_at=_now(), message="Running…")
            self._persist(job, force=True)
        try:
            result = fn(ctx)
            status = "cancelled" if ctx.should_cancel() else "done"
            note = str(result.get("note") or "Done.") if isinstance(result, dict) else "Done."
            final = {"status": status, "result": result, "message": "Cancelled; partial result kept." if status == "cancelled" else note}
        except JobCancelled:
            final = {"status": "cancelled", "message": "Cancelled."}
        except Exception as exc:  # report, never crash the worker thread
            final = {"status": "failed", "error": f"{type(exc).__name__}: {exc}", "message": "Failed.", "trace": traceback.format_exc()[-1500:]}
        with self._lock:
            job = self._jobs[job_id]
            job.update(final)
            job["finished_at"] = _now()
            if job["status"] == "done" and job.get("total"):
                job["done"] = job["total"]
            self._cancel.discard(job_id)
            self._persist(job, force=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


_MANAGERS: Dict[str, JobManager] = {}
_MANAGERS_LOCK = threading.Lock()


def get_job_manager(vault_dir: Path) -> JobManager:
    key = str(Path(vault_dir).resolve())
    with _MANAGERS_LOCK:
        if key not in _MANAGERS:
            _MANAGERS[key] = JobManager(Path(vault_dir))
        return _MANAGERS[key]
