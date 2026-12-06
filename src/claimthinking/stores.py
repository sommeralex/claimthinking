"""Pluggable NoSQL document store and Vector DB abstractions.

Preserves plain-text Git Markdown files as the canonical source of truth while
allowing disposable search/vector indices and structured operational metadata
(audit logs, thematic links, task inbox) to run on zero-setup SQLite/JSONL OR
dedicated external Vector/NoSQL engines (Qdrant, LanceDB, Mongo-style stores).
"""

from __future__ import annotations

import json
import os
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .search import cosine_similarity

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


class VectorStore(ABC):
    """Abstract Vector DB interface for semantic research retrieval."""

    backend_name: str = "abstract"

    @abstractmethod
    def reset(self) -> None:
        """Clear all stored vectors before a deterministic rebuild."""

    @abstractmethod
    def upsert(self, item_id: str, vector: List[float], model_name: str, payload: Dict[str, Any]) -> None:
        """Store or update one vector with its producing model name and payload."""

    @abstractmethod
    def query(
        self,
        query_vector: List[float],
        model_name: str,
        top_k: int = 10,
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        """Return top-k `(item_id, cosine_score, payload)` matches for `model_name`."""

    @abstractmethod
    def count(self) -> int:
        """Return total indexed vector count."""


class SQLiteVectorStore(VectorStore):
    """Zero-dependency local SQLite-backed vector store (default)."""

    backend_name = "sqlite-vector-json"

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vector_items (
                    item_id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )

    def reset(self) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("DELETE FROM vector_items")
            conn.commit()

    def upsert_many(self, items: List[Tuple[str, List[float], str, Dict[str, Any]]]) -> None:
        """Insert many `(item_id, vector, model_name, payload)` rows in one transaction."""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO vector_items (item_id, model_name, vector_json, payload_json) VALUES (?, ?, ?, ?)",
                [(i, m, json.dumps(v), json.dumps(p)) for i, v, m, p in items],
            )
            conn.commit()

    def upsert(self, item_id: str, vector: List[float], model_name: str, payload: Dict[str, Any]) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO vector_items (item_id, model_name, vector_json, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (item_id, model_name, json.dumps(vector), json.dumps(payload)),
            )
            conn.commit()

    def query(
        self,
        query_vector: List[float],
        model_name: str,
        top_k: int = 10,
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        with sqlite3.connect(str(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT item_id, vector_json, payload_json FROM vector_items WHERE model_name = ?",
                (model_name,),
            ).fetchall()
        scored: List[Tuple[str, float, Dict[str, Any]]] = []
        for item_id, vec_json, payload_json in rows:
            sim = cosine_similarity(query_vector, json.loads(vec_json))
            scored.append((item_id, round(sim, 4), json.loads(payload_json)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    def count(self) -> int:
        with sqlite3.connect(str(self.db_path)) as conn:
            row = conn.execute("SELECT COUNT(*) FROM vector_items").fetchone()
            return int(row[0]) if row else 0


class QdrantVectorStore(VectorStore):
    """Modular adapter for a local/self-hosted Qdrant Vector DB (`http://localhost:6333`)."""

    backend_name = "qdrant"

    def __init__(
        self,
        url: str = "http://localhost:6333",
        collection: str = "claimthinking_chunks",
        dim: int = 128,
    ):
        self.url = url.rstrip("/")
        self.collection = collection
        self.dim = dim

    def _req(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if requests is None:  # pragma: no cover
            raise RuntimeError("requests package required for QdrantVectorStore.")
        resp = requests.request(method, f"{self.url}{path}", json=body, timeout=10)
        resp.raise_for_status()
        return resp.json() if resp.content else {}

    def reset(self) -> None:
        try:
            self._req("DELETE", f"/collections/{self.collection}")
        except Exception:
            pass
        self._req(
            "PUT",
            f"/collections/{self.collection}",
            {"vectors": {"size": self.dim, "distance": "Cosine"}},
        )

    def upsert(self, item_id: str, vector: List[float], model_name: str, payload: Dict[str, Any]) -> None:
        point_id = abs(hash(item_id)) % (2**63 - 1)
        merged = dict(payload)
        merged["_item_id"] = item_id
        merged["_model_name"] = model_name
        self._req(
            "PUT",
            f"/collections/{self.collection}/points",
            {"points": [{"id": point_id, "vector": vector, "payload": merged}]},
        )

    def query(
        self,
        query_vector: List[float],
        model_name: str,
        top_k: int = 10,
    ) -> List[Tuple[str, float, Dict[str, Any]]]:
        res = self._req(
            "POST",
            f"/collections/{self.collection}/points/search",
            {
                "vector": query_vector,
                "limit": top_k,
                "with_payload": True,
                "filter": {"must": [{"key": "_model_name", "match": {"value": model_name}}]},
            },
        )
        out: List[Tuple[str, float, Dict[str, Any]]] = []
        for hit in res.get("result") or []:
            pl = hit.get("payload") or {}
            out.append((str(pl.get("_item_id", hit.get("id"))), round(float(hit.get("score", 0.0)), 4), pl))
        return out

    def count(self) -> int:
        res = self._req("GET", f"/collections/{self.collection}")
        return int((res.get("result") or {}).get("points_count") or 0)


class NoSQLDocumentStore(ABC):
    """Abstract schema-flexible NoSQL document store for operational vault collections."""

    backend_name: str = "abstract-nosql"

    @abstractmethod
    def put(self, collection: str, doc_id: str, document: Dict[str, Any]) -> None:
        """Insert or replace a JSON document inside `collection`."""

    @abstractmethod
    def get(self, collection: str, doc_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single document by ID."""

    @abstractmethod
    def list_all(self, collection: str) -> List[Dict[str, Any]]:
        """Return all documents inside `collection`."""


class JsonFileNoSQLStore(NoSQLDocumentStore):
    """Embedded zero-config JSON-document NoSQL store (TinyDB/Mongo-compatible schema)."""

    backend_name = "embedded-json-nosql"

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _col_path(self, collection: str) -> Path:
        safe = "".join(ch for ch in collection if ch.isalnum() or ch in ("_", "-"))
        return self.base_dir / f"{safe}.json"

    def _load(self, collection: str) -> Dict[str, Dict[str, Any]]:
        p = self._col_path(collection)
        if not p.exists():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _save(self, collection: str, docs: Dict[str, Dict[str, Any]]) -> None:
        self._col_path(collection).write_text(
            json.dumps(docs, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def replace_collection(self, collection: str, documents: Dict[str, Dict[str, Any]]) -> None:
        """Replace a whole collection in one atomic write (O(n), instead of n rewrites via put())."""
        stored = {k: {**v, "_id": k} for k, v in documents.items()}
        target = self._col_path(collection)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target)

    def put(self, collection: str, doc_id: str, document: Dict[str, Any]) -> None:
        docs = self._load(collection)
        stored = dict(document)
        stored["_id"] = doc_id
        docs[doc_id] = stored
        self._save(collection, docs)

    def get(self, collection: str, doc_id: str) -> Optional[Dict[str, Any]]:
        return self._load(collection).get(doc_id)

    def list_all(self, collection: str) -> List[Dict[str, Any]]:
        return list(self._load(collection).values())


def get_store_capabilities(vault_dir: Path) -> Dict[str, Any]:
    """Report active and pluggable NoSQL / Vector DB backends with live storage stats."""
    vdir = Path(vault_dir)
    ct_dir = vdir / ".claimthinking"
    qdrant_installed = False
    lancedb_installed = False
    pymongo_installed = False
    for pkg, flag in (("qdrant_client", "qdrant"), ("lancedb", "lancedb"), ("pymongo", "pymongo")):
        try:
            __import__(pkg)
            if flag == "qdrant":
                qdrant_installed = True
            elif flag == "lancedb":
                lancedb_installed = True
            elif flag == "pymongo":
                pymongo_installed = True
        except ImportError:
            pass

    fts_db = ct_dir / "index.sqlite"
    vec_db = ct_dir / "vectors.sqlite"
    nosql_dir = ct_dir / "nosql"

    fts_chunks = 0
    if fts_db.exists():
        try:
            with sqlite3.connect(str(fts_db)) as conn:
                row = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
                fts_chunks = int(row[0]) if row else 0
        except Exception:
            pass

    vec_count = 0
    if vec_db.exists():
        try:
            with sqlite3.connect(str(vec_db)) as conn:
                row = conn.execute("SELECT COUNT(*) FROM vector_items").fetchone()
                vec_count = int(row[0]) if row else 0
        except Exception:
            pass

    nosql_collections: Dict[str, int] = {}
    if nosql_dir.exists():
        for jf in sorted(nosql_dir.glob("*.json")):
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    nosql_collections[jf.stem] = len(data)
            except Exception:
                pass

    return {
        "source_of_truth": "Plain-text Git Markdown + YAML frontmatter",
        "active_fts_backend": "SQLite FTS5 (unicode61)",
        "active_vector_backend": "SQLiteVectorStore (cosine + embedding_model tag)",
        "active_nosql_backend": "JsonFileNoSQLStore (.claimthinking/nosql/*.json)",
        "stats": {
            "fts_db_path": ".claimthinking/index.sqlite",
            "fts_db_kb": round(fts_db.stat().st_size / 1024.0, 1) if fts_db.exists() else 0.0,
            "fts_chunks": fts_chunks,
            "vector_db_path": ".claimthinking/vectors.sqlite",
            "vector_db_kb": round(vec_db.stat().st_size / 1024.0, 1) if vec_db.exists() else 0.0,
            "vector_count": vec_count,
            "nosql_dir": ".claimthinking/nosql/",
            "nosql_collections": nosql_collections,
        },
        "pluggable_adapters": {
            "qdrant_rest": {"ready": True, "sdk_installed": qdrant_installed, "default_url": "http://localhost:6333"},
            "lancedb": {"ready": lancedb_installed, "sdk_installed": lancedb_installed},
            "mongodb_nosql": {"ready": pymongo_installed, "sdk_installed": pymongo_installed},
        },
        "vault_index_exists": fts_db.exists(),
    }
