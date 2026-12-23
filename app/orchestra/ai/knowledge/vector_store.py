"""
Vector Store — ChromaDB backend for the RAG system.

─────────────────────────────────────────────────────────────
COLLECTION ARCHITECTURE
─────────────────────────────────────────────────────────────

Three persistent collections live in .chroma_db/:

  policy_documents   — global, shared across all clients.
                       Seeded once at startup (refund, credit,
                       compensation, ToS policies).
                       Filter key: doc_type, section

  product_catalog    — global, shared across all clients.
                       Seeded from MOCK_PRODUCTS.
                       Filter key: category, product_id

  client_documents   — ALL client uploads in ONE collection.
                       Isolated at query time by client_id + doc_id.
                       Filter keys: client_id, session_id, doc_id

Why one collection for all clients?
  - ChromaDB performs best with few large collections vs. many small ones.
  - HNSW index scales logarithmically; one index is faster than N indexes.
  - Metadata `where` filters are O(n_results), not O(total_docs).
  - Avoids the "collection explosion" problem when thousands of clients
    each upload multiple documents.

─────────────────────────────────────────────────────────────
METADATA SCHEMA
─────────────────────────────────────────────────────────────

policy_documents chunks:
  {
    "doc_type":    "refund_policy" | "credit_policy" | ...,
    "section":     "1.0",
    "title":       "General Refund Policy",
    "doc":         "refund_policy",   # legacy alias
  }

product_catalog chunks:
  {
    "product_id":  "PROD-001",
    "name":        "Sony WH-1000XM5",
    "category":    "Audio",
    "price":       "349.99",
    "stock":       "12",
    "rating":      "4.8",
  }

client_documents chunks:
  {
    "client_id":    "client_abc",          # tenant / customer ID
    "session_id":   "sess_xyz",            # browser/API session
    "doc_id":       "a1b2c3d4",            # upload identifier
    "filename":     "report.pdf",
    "extension":    ".pdf",
    "chunk_index":  0,                     # int stored as str for Chroma compat
    "page":         1,
    "section":      "Introduction",
    "strategy":     "by_structure",        # chunking strategy used
    "uploaded_at":  "2026-05-10T12:00:00", # ISO timestamp
    "expires_at":   "2026-05-17T12:00:00", # optional TTL (ISO)
  }

ChromaDB only supports str/int/float/bool metadata values.
IDs are globally unique strings.
─────────────────────────────────────────────────────────────
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
from pathlib import Path
import threading
from collections.abc import Iterable, Mapping
from dataclasses import fields
import json
import math
from typing import Any, Dict, List, Optional

import structlog

from app.config import settings
from app.orchestra.ai.core.document_models import Chunk

logger = structlog.get_logger()

# ── Storage path ──────────────────────────────────────────────────────────────

CHROMA_PERSIST_DIR = settings.CHROMA_PERSIST_DIR

# ── Collection names ──────────────────────────────────────────────────────────

COLLECTION_POLICY   = "policy_documents"   # global shared
COLLECTION_PRODUCTS = "product_catalog"    # global shared
COLLECTION_CLIENT   = "client_documents"   # all clients, filtered by client_id
COLLECTION_CUSTOM   = COLLECTION_CLIENT    # backwards-compat alias

# ── Default TTL for client uploads ───────────────────────────────────────────

DEFAULT_TTL_DAYS = settings.RAG_DOC_TTL_DAYS


# ── Metadata helpers ──────────────────────────────────────────────────────────

VALID_DOC_TYPES = {
    "tech_support",   # troubleshooting guides, FAQs, manuals
    "policy",         # internal policies
    "faq",            # general FAQs
    "manual",         # product/user manuals
    "contract",       # agreements, T&Cs
    "catalog",        # product catalogs
    "general",        # catch-all
}


def _storage_metadata(extra: Mapping[str, Any], reserved: set[str]) -> Dict[str, Any]:
    """Serialize public metadata once; storage-owned fields cannot be overridden."""
    if not isinstance(extra, Mapping):
        raise TypeError("Chunk metadata must be a mapping")
    result: Dict[str, Any] = {}
    for key, value in extra.items():
        if not isinstance(key, str):
            raise TypeError("Chunk metadata keys must be strings")
        if key in reserved or key.startswith("_") or value is None:
            continue
        target = key
        if isinstance(value, (dict, list)):
            target = key if key.endswith("_json") else f"{key}_json"
            value = json.dumps(value, allow_nan=False)
        elif not isinstance(value, (str, int, float, bool)):
            raise TypeError(f"Unsupported chunk metadata type for {key}: {type(value).__name__}")
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"Chunk metadata must be finite: {key}")
        if target in reserved:
            continue
        if target in result and result[target] != value:
            raise ValueError(f"Conflicting chunk metadata fields: {target}")
        result[target] = value
    return result


def _local_chunk_assets(chunk: Chunk, key: str, source_text: str) -> list[dict]:
    """Preserve the existing parser-local asset selection and twenty-asset cap."""
    values = chunk.metadata.get(key)
    if isinstance(values, list):
        return [value for value in values if isinstance(value, dict) and value.get("url")][:20]
    if key == "links":
        from app.orchestra.ai.ingestion.parsers.markdown_links import markdown_links
        return list(markdown_links(source_text))[:20]
    return []


def _chunk_payload(chunk: Chunk | Mapping[str, Any]) -> Mapping[str, Any]:
    """Accept current Chunk objects and the existing dictionary write contract."""
    if isinstance(chunk, Mapping):
        return chunk
    if not isinstance(chunk, Chunk):
        raise TypeError("Expected a Chunk or chunk mapping")
    # Future dataclass fields and metadata automatically reach the same storage
    # boundary. Position/text/identity are handled by upsert_client_chunks.
    separate = {"text", "page", "chunk_index", "section", "metadata", "chunk_id"}
    extra = {**chunk.metadata, **{field.name: getattr(chunk, field.name)
                                for field in fields(chunk) if field.name not in separate}}
    extra["source_text"] = chunk.source_text or chunk.text
    for key, default in (("page_end", chunk.page), ("record_index", -1),
                         ("record_fragment", False), ("repeated_header_omitted", False),
                         ("block_type", "")):
        extra.setdefault(key, default)
    for key in ("source_spans", "heading_path"):
        if key not in extra and f"{key}_json" not in extra:
            extra[key] = []
    for key in ("links", "images"):
        if key in chunk.metadata or f"{key}_json" not in extra:
            extra[key] = _local_chunk_assets(chunk, key, extra["source_text"])
    return {"text": chunk.text, "page": chunk.page, "chunk_index": chunk.chunk_index,
            "section": chunk.section, "extra": extra}


def build_client_metadata(
    client_id: str,
    session_id: str,
    doc_id: str,
    filename: str,
    extension: str,
    chunk_index: int,
    page: int,
    section: str = "",
    strategy: str = "recursive",
    doc_type: str = "general",
    ttl_days: Optional[int] = DEFAULT_TTL_DAYS,
    kb_name: str = "",
    kb_id: str = "",
    space_id: str = "",
    org_name: str = "",
    description: str = "",
    semantic_summary: str = "",
    topic: str = "",
    doc_label: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a validated metadata dict for a client_documents chunk.

    Public nested metadata is JSON-encoded; scalar metadata is stored directly.
    """
    if doc_type not in VALID_DOC_TYPES:
        doc_type = "general"

    now = datetime.utcnow()
    meta: Dict[str, Any] = {
        # Identity
        "client_id":   str(client_id),
        "session_id":  str(session_id),
        "doc_id":      str(doc_id),
        # File
        "filename":    str(filename),
        "extension":   str(extension).lower(),
        "doc_type":    str(doc_type),
        # Position
        "chunk_index": int(chunk_index),
        "page":        int(page),
        "section":     str(section),
        # Processing
        "strategy":    str(strategy),
        # Org / KB metadata
        "space_id":    str(space_id),
        "org_name":    str(org_name),
        "kb_id":       str(kb_id),
        "kb_name":     str(kb_name),
        # User-typed grouping. `topic` collects the several documents describing
        # one thing (a card's brochure, its T&C, the shared fee schedule) so an
        # agent can scope to it; "" means ungrouped, which every pre-existing
        # chunk is. `doc_name` was a pure duplicate of `filename` — it is now the
        # user's label, falling back to the filename. Safe to repurpose because
        # every reader already does `doc_name or filename`.
        "topic":       str(topic),
        "doc_name":    str(doc_label or filename),
        "description": str(description),
        "semantic_summary": str(semantic_summary),
        # Timestamps
        "uploaded_at": now.isoformat(),
        "expires_at":  (now + timedelta(days=ttl_days)).isoformat() if ttl_days else "",
    }
    if extra is not None:
        meta.update(_storage_metadata(extra, set(meta) | {"chunk_id"}))
    return meta


def client_where(
    client_id: str,
    doc_id: Optional[str] = None,
    session_id: Optional[str] = None,
    kb_ids: Optional[List[str]] = None,
    topics: Optional[List[str]] = None,
    doc_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build a ChromaDB `where` filter for client_documents queries.

    Examples:
        # All docs for a client:
        client_where("client_abc")

        # Specific doc:
        client_where("client_abc", doc_id="a1b2c3d4")

        # All docs in a session:
        client_where("client_abc", session_id="sess_xyz")

        # Only the KnowledgeBases one chatbot's agents are linked to:
        client_where("client_abc", kb_ids=["83117a0c-...", "18ab39ee-..."])

        # Only the topics one agent answers for (a shared reference doc can
        # carry a topic both agents list, so it is visible to both):
        client_where("client_abc", topics=["sbi_prime_cc", "sbi_cards_common"])
    """
    conditions: List[Dict[str, Any]] = [{"client_id": {"$eq": client_id}}]
    if doc_id:
        conditions.append({"doc_id": {"$eq": doc_id}})
    if session_id:
        conditions.append({"session_id": {"$eq": session_id}})
    if kb_ids:
        # kb_id is the KnowledgeBase uuid stamped on every chunk at ingestion.
        # A space can hold several brands' KBs, so this is what narrows a query
        # from "everything this tenant owns" to "what this chatbot can see".
        conditions.append({"kb_id": {"$in": list(kb_ids)}})
    if topics:
        conditions.append({"topic": {"$in": list(topics)}})
    if doc_name:
        conditions.append({"doc_name": {"$eq": doc_name}})

    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def client_doc_type_where(client_id: str, doc_type: str, doc_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Filter client_documents by client_id AND doc_type.
    Optionally narrow to a specific doc_id.
    """
    conditions: List[Dict[str, Any]] = [
        {"client_id": {"$eq": client_id}},
        {"doc_type":  {"$eq": doc_type}},
    ]
    if doc_id:
        conditions.append({"doc_id": {"$eq": doc_id}})
    return {"$and": conditions}


def policy_where(doc_type: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Filter policy_documents by doc_type (e.g. 'refund_policy')."""
    if doc_type:
        return {"doc_type": {"$eq": doc_type}}
    return None


def product_where(category: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Filter product_catalog by category."""
    if category:
        return {"category": {"$eq": category}}
    return None


# ── VectorStore ───────────────────────────────────────────────────────────────

class EmbeddingCompatibilityError(ValueError):
    """Semantic operations cannot establish a compatible vector namespace."""


_EMBEDDING_MODEL_KEY = "orchestra_embedding_model"
_EMBEDDING_DIMENSIONS_KEY = "orchestra_embedding_dimensions"
_WRITE_LOCKS: dict[tuple[str, str], Any] = {}
_WRITE_LOCKS_GUARD = threading.Lock()


class VectorStore:
    """
    ChromaDB-backed vector store with multi-client support.

    Features:
    - Persistent storage (survives restarts)
    - Three named collections (policy, products, client_documents)
    - Cosine similarity search with metadata filtering
    - Typed metadata builders for consistent schemas
    - Batch upsert with deduplication (ChromaDB upsert is idempotent)
    - Client isolation via where-filter, not separate collections
    """

    def __init__(self, persist_dir: str = CHROMA_PERSIST_DIR):
        self.persist_dir = persist_dir
        self._client = None
        self._collections: Dict[str, Any] = {}

    # ── Init ──────────────────────────────────────────────────────────────────

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import chromadb
            if settings.CHROMA_SERVER_HOST:
                self._client = chromadb.HttpClient(host=settings.CHROMA_SERVER_HOST,
                    port=settings.CHROMA_SERVER_PORT, ssl=settings.CHROMA_SERVER_SSL)
            else:
                self._client = chromadb.PersistentClient(path=self.persist_dir)
            logger.info("ChromaDB client ready", path=self.persist_dir)
        except ImportError:
            raise RuntimeError("chromadb not installed. Run: pip install chromadb")
        return self._client

    def _get_chroma_ef(self, cfg=None):
        from app.orchestra.ai.embedding import build_chroma_embedding_function
        return build_chroma_embedding_function(cfg)

    @staticmethod
    def _embedding_identity(cfg):
        model, dimensions = cfg.get("model"), cfg.get("dimensions")
        if not isinstance(model, str) or not model.strip() or type(dimensions) is not int or dimensions < 1:
            raise EmbeddingCompatibilityError("Invalid embedding model/dimensions configuration")
        model = model.strip()
        if model.startswith("openai/text-embedding-"):
            model = model[len("openai/"):]
        return model, dimensions

    def _collection(self, name: str, *, create: bool = True, refresh: bool = False, embedding_config=None):
        """Open without a callable EF: get/count/update/delete never embed text."""
        if name not in self._collections or refresh:
            if not create and not settings.CHROMA_SERVER_HOST and self._client is None and not Path(self.persist_dir).exists():
                return None
            from chromadb import errors
            client = self._get_client()
            try:
                col = client.get_collection(name=name, embedding_function=None)
            except Exception as exc:
                missing = tuple(getattr(errors, key) for key in ("NotFoundError", "InvalidCollectionException")
                                if isinstance(getattr(errors, key, None), type))
                if not missing or not isinstance(exc, missing):
                    raise
                if not create:
                    self._collections.pop(name, None)
                    return None
                from app.orchestra.ai.config import get_embedding_config
                model, dimensions = self._embedding_identity(embedding_config or get_embedding_config())
                col = client.get_or_create_collection(
                    name=name, embedding_function=None,
                    metadata={"hnsw:space": "cosine", _EMBEDDING_MODEL_KEY: model,
                              _EMBEDDING_DIMENSIONS_KEY: dimensions},
                )
            self._collections[name] = col
        return self._collections[name]

    @contextmanager
    def _embedding_write_lock(self, name):
        """Serialize compatibility recheck + upsert across local POSIX workers."""
        import fcntl
        path = Path(self.persist_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        key = (str(path), name)
        with _WRITE_LOCKS_GUARD:
            lock = _WRITE_LOCKS.setdefault(key, threading.RLock())
        filename = ".orchestra-embedding-" + hashlib.sha256(name.encode()).hexdigest() + ".lock"
        with lock, (path / filename).open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _stored_dimension(col, count):
        model = getattr(col, "_model", None)
        dimension = model.get("dimension") if isinstance(model, dict) else getattr(model, "dimension", None)
        if type(dimension) is int and dimension > 0:
            return dimension
        if count:
            # Older SDKs do not expose collection dimension; inspect vectors only.
            sample = col.get(limit=1, include=["embeddings"]).get("embeddings")
            if sample is not None and len(sample):
                return len(sample[0])
            raise EmbeddingCompatibilityError("Cannot inspect existing vector dimensions")
        return None

    def _assert_embedding_compatible(self, col, name, cfg):
        expected = self._embedding_identity(cfg)
        metadata = col.metadata or {}
        # Legacy collections may lack identity labels. Validate every recorded
        # field, but never stamp today's model onto unknown historical vectors.
        missing = [key for key in (_EMBEDDING_MODEL_KEY, _EMBEDDING_DIMENSIONS_KEY)
                   if key not in metadata]
        recorded = self._embedding_identity({
            "model": metadata.get(_EMBEDDING_MODEL_KEY, expected[0]),
            "dimensions": metadata.get(_EMBEDDING_DIMENSIONS_KEY, expected[1]),
        })
        if recorded != expected:
            raise EmbeddingCompatibilityError(
                f"Collection {name!r} embedding model/dimensions changed. Reset the collection and re-ingest its sources"
            )
        dimension = self._stored_dimension(col, col.count())
        if dimension is not None and dimension != expected[1]:
            raise EmbeddingCompatibilityError(
                f"Collection {name!r} has dimension {dimension}, configured {expected[1]}. Reset and re-ingest"
            )
        if missing:
            logger.warning("embedding.legacy_identity_missing", collection=name,
                           missing_fields=missing, stored_dimensions=dimension,
                           configured_dimensions=expected[1],
                           model_identity_verified=_EMBEDDING_MODEL_KEY not in missing)

    def ensure_embedding_compatible(self, name: str, cfg=None):
        from app.orchestra.ai.config import get_embedding_config
        cfg = cfg if cfg is not None else get_embedding_config()
        col = self._collection(name, refresh=True)
        self._assert_embedding_compatible(col, name, cfg)
        return cfg

    def _embed_vectors(self, texts, cfg):
        ef = self._get_chroma_ef(cfg)
        if ef is None:
            raise EmbeddingCompatibilityError("Configured embedding provider is unavailable; no default model was substituted")
        vectors = ef(input=texts)
        expected = self._embedding_identity(cfg)[1]
        if vectors is None or len(vectors) != len(texts) or any(len(vector) != expected for vector in vectors):
            raise EmbeddingCompatibilityError("Embedding provider returned unexpected vector count/dimensions")
        return vectors

    # ── Upsert ────────────────────────────────────────────────────────────────

    def upsert_visual(self, *, client_id, doc_id, vector, metadata, cfg):
        """Explicit vectors only; never invoke or alter the text embedding adapter."""
        import math
        from app.orchestra.ai.embedding.multimodal import visual_collection
        if (not client_id or not doc_id or len(vector) != cfg['dimensions']
                or any(not math.isfinite(value) for value in vector)):
            raise ValueError('Invalid visual vector scope/dimensions')
        name = visual_collection(cfg)
        self._collection(name, embedding_config=cfg)
        with self._embedding_write_lock(name):
            col = self._collection(name, refresh=True, embedding_config=cfg)
            self._assert_embedding_compatible(col, name, cfg)
            col.upsert(ids=[doc_id], embeddings=[vector],
                       metadatas=[{**metadata, 'client_id': client_id, 'doc_id': doc_id}])

    def query_visual(self, *, client_id, doc_ids, vector, limit, cfg):
        from app.orchestra.ai.embedding.multimodal import visual_collection
        if not client_id or not doc_ids or limit < 1:
            return []
        name = visual_collection(cfg)
        col = self._collection(name, create=False, refresh=True)
        if col is None or not col.count():
            return []
        self._assert_embedding_compatible(col, name, cfg)
        result = col.query(query_embeddings=[vector], n_results=min(limit, col.count()),
            where={'$and': [{'client_id': client_id}, {'doc_id': {'$in': list(doc_ids)}}]},
            include=['metadatas', 'distances'])
        return result.get('metadatas', [[]])[0]

    def delete_visual_doc(self, client_id, doc_id):
        from app.orchestra.ai.embedding.multimodal import visual_collection, visual_config
        col = self._collection(visual_collection(visual_config()), create=False, refresh=True)
        if col is not None:
            col.delete(where={'$and': [{'client_id': str(client_id)}, {'doc_id': doc_id}]})

    def upsert(
        self,
        collection: str,
        ids: List[str],
        documents: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """
        Upsert documents into a collection. Idempotent — safe to call
        multiple times with the same IDs (updates in place).
        """
        if not documents:
            return 0
        if (len(ids) != len(documents) or len(set(ids)) != len(ids)
                or (metadatas is not None and len(metadatas) != len(documents))):
            raise ValueError("Vector upsert IDs/documents/metadata must align and IDs must be unique")
        cfg = self.ensure_embedding_compatible(collection)
        vectors = self._embed_vectors(documents, cfg)
        # The provider call happens outside the lock. Recheck before committing
        # so another worker cannot mix a different model into an empty index.
        with self._embedding_write_lock(collection):
            col = self._collection(collection, refresh=True)
            self._assert_embedding_compatible(col, collection, cfg)
            col.upsert(ids=ids, documents=documents, embeddings=vectors,
                       metadatas=metadatas or [{} for _ in documents])
        logger.info("Upserted", collection=collection, count=len(documents))
        return len(documents)

    def upsert_client_chunks(
        self,
        client_id: str,
        session_id: str,
        doc_id: str,
        filename: str,
        extension: str,
        strategy: str,
        chunks: Iterable[Chunk | Mapping[str, Any]],
        doc_type: str = "general",
        ttl_days: Optional[int] = DEFAULT_TTL_DAYS,
        kb_name: str = "",
        kb_id: str = "",
        space_id: str = "",
        org_name: str = "",
        description: str = "",
        semantic_summary: str = "",
        topic: str = "",
        doc_label: str = "",
    ) -> int:
        """
        High-level upsert for client document chunks.
        Builds IDs and metadata automatically.

        Args:
            chunks: Chunk objects with automatically serialized metadata, or
                    existing dictionaries with text/page/chunk_index/section
                    and optional extra metadata. Nested values retain the
                    existing *_json storage convention.
        """
        ids, texts, metas = [], [], []
        for chunk in chunks:
            c = _chunk_payload(chunk)
            ids.append(f"{client_id}:{doc_id}:{c['chunk_index']}")
            texts.append(c["text"])
            metas.append(build_client_metadata(
                client_id=client_id,
                session_id=session_id,
                doc_id=doc_id,
                filename=filename,
                extension=extension,
                chunk_index=c["chunk_index"],
                page=c.get("page", 1),
                section=c.get("section", ""),
                strategy=strategy,
                doc_type=doc_type,
                ttl_days=ttl_days,
                kb_name=kb_name,
                kb_id=kb_id,
                space_id=space_id,
                org_name=org_name,
                description=description,
                semantic_summary=semantic_summary,
                topic=topic,
                doc_label=doc_label,
                extra=c.get("extra"),
            ))
        return self.upsert(COLLECTION_CLIENT, ids, texts, metas)

    # ── Query ─────────────────────────────────────────────────────────────────

    def query(
        self,
        collection: str,
        query_text: str,
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """
        Semantic search. Returns [{id, document, metadata, score}] sorted by score desc.
        score is cosine similarity 0–1 (higher = more similar).
        """
        if type(top_k) is not int or top_k < 1:
            raise ValueError("Vector query top_k must be positive")
        col = self._collection(collection, refresh=True)
        n = col.count()
        if n == 0:
            return []

        from app.orchestra.ai.config import get_embedding_config
        cfg = get_embedding_config()
        self._assert_embedding_compatible(col, collection, cfg)
        kwargs: Dict[str, Any] = {
            "query_embeddings": self._embed_vectors([query_text], cfg),
            "n_results": min(top_k, n),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = col.query(**kwargs)

        hits = []
        for doc_id, doc, meta, dist in zip(
            results["ids"][0],
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            score = max(0.0, 1.0 - dist / 2.0)  # cosine distance → similarity
            if score >= min_score:
                hits.append({"id": doc_id, "document": doc, "metadata": meta, "score": round(score, 4)})

        hits.sort(key=lambda x: x["score"], reverse=True)
        return hits

    def query_client(
        self,
        client_id: str,
        query_text: str,
        doc_id: Optional[str] = None,
        session_id: Optional[str] = None,
        top_k: int = 5,
        min_score: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """
        Semantic search scoped to a specific client (and optionally a doc/session).
        Convenience wrapper around query() + client_where().
        """
        return self.query(
            COLLECTION_CLIENT,
            query_text,
            top_k=top_k,
            where=client_where(client_id, doc_id=doc_id, session_id=session_id),
            min_score=min_score,
        )

    # ── Metadata fetch ────────────────────────────────────────────────────────

    def get_client_docs(self, client_id: str) -> List[Dict[str, Any]]:
        """
        Return deduplicated doc-level metadata for all documents a client has uploaded.
        (Scans chunk metadata and deduplicates by doc_id.)
        """
        col = self._collection(COLLECTION_CLIENT)
        total = col.count()
        logger.info("get_client_docs", client_id=client_id, total_chunks=total)
        if total == 0:
            return []
        results = col.get(where={"client_id": {"$eq": client_id}}, include=["metadatas"])
        logger.info("get_client_docs filter result", client_id=client_id, matched=len(results.get("metadatas", [])))
        seen: Dict[str, Dict] = {}
        for meta in results.get("metadatas", []):
            did = meta.get("doc_id", "")
            if did and did not in seen:
                seen[did] = {
                    "doc_id":      did,
                    "client_id":   meta.get("client_id"),
                    "space_id":      meta.get("space_id", ""),
                    "org_name":    meta.get("org_name", ""),
                    "kb_name":     meta.get("kb_name", ""),
                    "description": meta.get("description", ""),
                    "semantic_summary": meta.get("semantic_summary", ""),
                    "filename":    meta.get("filename"),
                    "doc_name":    meta.get("doc_name", meta.get("filename", "")),
                    "extension":   meta.get("extension"),
                    "doc_type":    meta.get("doc_type", "general"),
                    "strategy":    meta.get("strategy"),
                    "uploaded_at": meta.get("uploaded_at"),
                    "expires_at":  meta.get("expires_at"),
                    "chunks":      0,   # filled below
                }
            seen[did]["chunks"] = seen[did].get("chunks", 0) + 1
        return list(seen.values())

    def get_doc_meta(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch metadata for a single doc by doc_id — no client_id needed.
        Used by rag_chat to resolve client_id + filename without _rag_docs.
        Returns None if doc not found in ChromaDB.
        """
        col = self._collection(COLLECTION_CLIENT)
        results = col.get(
            where={"doc_id": {"$eq": doc_id}},
            include=["metadatas"],
        )
        metas = results.get("metadatas") or []
        if not metas:
            return None
        first = metas[0]
        return {
            "doc_id":     doc_id,
            "client_id":  first.get("client_id", ""),
            "session_id": first.get("session_id", ""),
            "filename":   first.get("filename", ""),
            "doc_type":   first.get("doc_type", "general"),
            "semantic_summary": first.get("semantic_summary", ""),
            "chunks":     len(metas),
        }

    def update_org_name(self, client_id: str, new_org_name: str) -> int:
        """
        Update org_name in all chunk metadata for a given org (client_id = org UUID).
        Called whenever the org's display_name changes so metadata stays in sync.
        """
        col = self._collection(COLLECTION_CLIENT)
        results = col.get(
            where={"client_id": {"$eq": client_id}},
            include=["metadatas"],
        )
        ids = results.get("ids", [])
        metas = results.get("metadatas", [])
        if not ids:
            return 0
        # Patch org_name in every metadata dict and update in bulk
        updated_metas = [{**m, "org_name": new_org_name} for m in metas]
        col.update(ids=ids, metadatas=updated_metas)
        logger.info("org_name updated in chunks", client_id=client_id, chunks=len(ids), new_org_name=new_org_name)
        return len(ids)

    def retag_doc(
        self,
        client_id: str,
        doc_id: str,
        topic: Optional[str] = None,
        doc_label: Optional[str] = None,
        description: Optional[str] = None,
    ) -> int:
        """
        Re-stamp `topic` / `doc_name` / `description` on an already-indexed document's chunks.

        Topics & descriptions are set on the KB item in Postgres, but retrieval filters on the
        copy in chunk metadata. Without this, tagging a document that was
        ingested earlier leaves every chunk at topic="" — a topic-scoped agent
        then matches nothing and the symptom looks like a missing document
        rather than a stale tag. Every write of a topic/description must call this.

        Metadata-only, like update_org_name: no re-embedding, so it is cheap
        enough to run on every edit.
        """
        if topic is None and doc_label is None and description is None:
            return 0

        col = self._collection(COLLECTION_CLIENT)
        results = col.get(where=client_where(client_id, doc_id=doc_id), include=["metadatas"])
        ids   = results.get("ids", [])
        metas = results.get("metadatas", [])
        if not ids:
            return 0

        patch: Dict[str, Any] = {}
        if topic is not None:
            patch["topic"] = str(topic)
        if doc_label is not None:
            # Falls back to the filename already on the chunk, so clearing a
            # label restores the old display value rather than blanking it.
            patch["doc_name"] = str(doc_label)
        if description is not None:
            patch["description"] = str(description)

        col.update(ids=ids, metadatas=[{**m, **(
            patch if patch.get("doc_name") else {**patch, "doc_name": m.get("doc_name") or m.get("filename", "")}
        )} for m in metas])
        logger.info("chunks retagged", doc_id=doc_id, chunks=len(ids),
                    topic=topic, doc_label=doc_label, description=description)
        return len(ids)

    def get_chunks_by_indices(self, client_id: str, doc_id: str, indices: List[int], *, content: bool = True, collection: str = COLLECTION_CLIENT) -> List[Dict[str, Any]]:
        """Read bounded exact IDs, enforcing the tenant and document filter too."""
        if not indices:
            return []
        if len(indices) > 20 or any(type(index) is not int or index < 0 for index in indices):
            raise ValueError("Invalid exact chunk lookup")
        col = self._collection(collection, create=False, refresh=True)
        if col is None:
            return []
        results = col.get(
            ids=[f"{client_id}:{doc_id}:{index}" for index in set(indices)],
            where=client_where(client_id, doc_id=doc_id),
            include=["metadatas", "documents"] if content else ["metadatas"],
        )
        texts = results.get("documents") or []
        return [
            {"id": identifier, "metadata": meta or {}, "text": texts[i] if content else ""}
            for i, (identifier, meta) in enumerate(zip(results.get("ids", []), results.get("metadatas", [])))
        ]

    def read_client_chunks(self, client_id: str, *, doc_id: Optional[str] = None,
                           doc_ids: Optional[List[str]] = None,
                           limit: Optional[int] = 600, content: bool = True) -> dict:
        """Scoped inspection; limit=None reads all rows, content=False reads metadata only."""
        if not isinstance(client_id, str) or not client_id.strip():
            raise ValueError('A client scope is required')
        if doc_id is not None and (not isinstance(doc_id, str) or not doc_id.strip()):
            raise ValueError('A document scope cannot be empty')
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
            raise ValueError('Chunk read limit must be a positive integer')
        where = client_where(client_id, doc_id=doc_id)
        if doc_ids is not None:
            if doc_id is not None:
                raise ValueError('Use either one document or a document list')
            if not isinstance(doc_ids, list) or any(not isinstance(value, str) or not value.strip() for value in doc_ids):
                raise ValueError('Document scopes must be nonempty strings')
            if not doc_ids:
                return {'ids': [], 'documents': [], 'metadatas': []}
            where = {'$and': [where, {'doc_id': {'$in': list(dict.fromkeys(doc_ids))}}]}
        col = self._collection(COLLECTION_CLIENT, create=False, refresh=True)
        if col is None:
            return {'ids': [], 'documents': [], 'metadatas': []}
        options = {'limit': limit} if limit is not None else {}
        return col.get(where=where,
                       include=['documents', 'metadatas'] if content else ['metadatas'], **options)

    def get_doc_chunks(self, client_id: str, doc_id: str) -> List[Dict[str, Any]]:
        """Return all chunks for a specific document, ordered by chunk_index."""
        col = self._collection(COLLECTION_CLIENT)
        where = client_where(client_id, doc_id=doc_id)
        results = col.get(where=where, include=["documents", "metadatas"])
        chunks = []
        for id, text, meta in zip(
            results.get("ids", []),
            results.get("documents", []),
            results.get("metadatas", []),
        ):
            chunks.append({
                "id":          id,
                "chunk_index": meta.get("chunk_index", 0),
                "page":        meta.get("page", 1),
                "section":     meta.get("section", ""),
                "text":        text,
                # The full metadata, for callers that need more than position —
                # fact extraction selects on is_table_row and cites filename.
                # Additive: existing callers read the named keys above.
                "metadata":    dict(meta),
            })
        chunks.sort(key=lambda c: (c["page"], c["chunk_index"]))
        return chunks

    def get_org_doc_types(self, client_id: str) -> List[str]:
        """Return distinct doc_types used across all docs uploaded by this org."""
        col = self._collection(COLLECTION_CLIENT)
        if col.count() == 0:
            return []
        results = col.get(where={"client_id": {"$eq": client_id}}, include=["metadatas"])
        seen: set = set()
        for meta in results.get("metadatas", []):
            dt = meta.get("doc_type", "general")
            if dt:
                seen.add(dt)
        return sorted(seen)

    def delete_client_doc(self, client_id: str, doc_id: str) -> int:
        """Delete all chunks for a specific client document."""
        col = self._collection(COLLECTION_CLIENT)
        where = client_where(client_id, doc_id=doc_id)
        # Get IDs first (ChromaDB delete requires explicit IDs)
        results = col.get(where=where, include=[])
        ids = results.get("ids", [])
        if ids:
            col.delete(ids=ids)
        logger.info("Client doc deleted", client_id=client_id, doc_id=doc_id, chunks=len(ids))
        return len(ids)

    def purge_expired(self) -> int:
        """Delete all chunks whose expires_at is in the past."""
        col = self._collection(COLLECTION_CLIENT)
        now_iso = datetime.utcnow().isoformat()
        try:
            results = col.get(
                where={"expires_at": {"$lt": now_iso}},
                include=[],
            )
            ids = results.get("ids", [])
            if ids:
                col.delete(ids=ids)
                logger.info("Purged expired chunks", count=len(ids))
            return len(ids)
        except Exception as e:
            logger.warning("Purge failed", error=str(e))
            return 0

    # ── Generic helpers ───────────────────────────────────────────────────────

    def count(self, collection: str) -> int:
        return self._collection(collection).count()

    def delete(self, collection: str, ids: List[str]):
        self._collection(collection).delete(ids=ids)

    def list_collections(self) -> List[str]:
        return [c.name for c in self._get_client().list_collections()]

    def reset_collection(self, collection: str):
        client = self._get_client()
        try:
            client.delete_collection(collection)
        except Exception:
            pass
        self._collections.pop(collection, None)
        logger.info("Collection reset", collection=collection)

    def stats(self) -> Dict[str, Any]:
        """Summary counts across all collections."""
        return {
            "policy_documents": self.count(COLLECTION_POLICY),
            "product_catalog":  self.count(COLLECTION_PRODUCTS),
            "client_documents": self.count(COLLECTION_CLIENT),
            "persist_dir":      self.persist_dir,
        }


# ── Seeders ───────────────────────────────────────────────────────────────────

POLICY_DOCS: List[Dict[str, Any]] = [
    {"id": "refund-1",  "text": "All products can be returned within 30 days of purchase for a full refund. Products must be in original condition with all packaging and accessories.", "meta": {"doc_type": "refund_policy", "doc": "refund_policy", "section": "1.0", "title": "General Refund Policy"}},
    {"id": "refund-2",  "text": "Electronics can be returned within 30 days of purchase. Items must be unopened and in original packaging for full refund. Opened electronics may be subject to a 15% restocking fee.", "meta": {"doc_type": "refund_policy", "doc": "refund_policy", "section": "2.0", "title": "Electronics Refund Policy"}},
    {"id": "refund-3",  "text": "Items damaged during shipping are eligible for full refund or replacement within 30 days of delivery. Customer must provide photos of damage. No restocking fee applies.", "meta": {"doc_type": "refund_policy", "doc": "refund_policy", "section": "3.0", "title": "Damaged Items"}},
    {"id": "refund-4",  "text": "Defective products are eligible for full refund or replacement regardless of purchase date, up to manufacturer warranty period.", "meta": {"doc_type": "refund_policy", "doc": "refund_policy", "section": "4.0", "title": "Defective Products"}},
    {"id": "refund-5",  "text": "Refunds are processed within 3-5 business days after receiving returned item. Refund will be issued to original payment method. Allow 5-10 business days for refund to appear.", "meta": {"doc_type": "refund_policy", "doc": "refund_policy", "section": "5.0", "title": "Refund Processing Time"}},
    {"id": "credit-1",  "text": "Store credit can be issued in lieu of refund at customer's request. Store credit never expires and can be used for any purchase.", "meta": {"doc_type": "credit_policy", "doc": "credit_policy", "section": "1.0", "title": "Store Credit Basics"}},
    {"id": "credit-2",  "text": "Store credit is issued for full purchase price including taxes. Shipping costs not included unless shipping was defective.", "meta": {"doc_type": "credit_policy", "doc": "credit_policy", "section": "2.0", "title": "Credit Amount"}},
    {"id": "credit-3",  "text": "Customers may receive store credit for late deliveries: 5% credit for 1-3 days late, 10% for 4-7 days late, 15% for 8+ days late.", "meta": {"doc_type": "credit_policy", "doc": "credit_policy", "section": "3.0", "title": "Credit for Late Deliveries"}},
    {"id": "credit-4",  "text": "Promotional store credit may be issued for service issues or as goodwill gestures. Amount determined by customer service manager.", "meta": {"doc_type": "credit_policy", "doc": "credit_policy", "section": "4.0", "title": "Promotional Credit"}},
    {"id": "comp-1",    "text": "Compensation should be fair, prompt, and appropriate to the issue experienced.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "1.0", "title": "Compensation Philosophy"}},
    {"id": "comp-2",    "text": "Delivery delays: 1-3 days late = 5% credit, 4-7 days late = 10% credit, 8-14 days late = 15% credit, 15+ days late = 20% credit or full refund.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "2.0", "title": "Delivery Delays"}},
    {"id": "comp-3",    "text": "Damaged items: Full refund or replacement plus 10% store credit for inconvenience. Expedited shipping on replacement at no charge.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "3.0", "title": "Damaged Items Compensation"}},
    {"id": "comp-4",    "text": "Wrong item shipped: Full refund or correct item shipped with expedited shipping. 15% store credit for inconvenience. Return shipping prepaid.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "4.0", "title": "Wrong Item Shipped"}},
    {"id": "comp-5",    "text": "Poor service experience: $10-$50 store credit depending on severity. Multiple issues: escalate to manager for additional compensation.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "5.0", "title": "Service Issues"}},
    {"id": "comp-6",    "text": "Goodwill gestures for frustrated customers: $25-$100 store credit at agent discretion. Requires manager approval for amounts over $50.", "meta": {"doc_type": "compensation_guidelines", "doc": "compensation_guidelines", "section": "6.0", "title": "Goodwill Gestures"}},
    {"id": "tos-1",     "text": "By making a purchase, customer agrees to all terms and conditions. All sales are final unless covered by refund policy.", "meta": {"doc_type": "terms_of_service", "doc": "terms_of_service", "section": "1.0", "title": "Purchase Agreement"}},
    {"id": "tos-2",     "text": "Estimated delivery dates are not guaranteed. We are not liable for carrier delays beyond our control. Customer may request refund for significant delays.", "meta": {"doc_type": "terms_of_service", "doc": "terms_of_service", "section": "2.0", "title": "Shipping Terms"}},
    {"id": "tos-3",     "text": "Our liability is limited to purchase price of product. We are not liable for consequential damages, lost profits, or indirect damages.", "meta": {"doc_type": "terms_of_service", "doc": "terms_of_service", "section": "3.0", "title": "Limitation of Liability"}},
]


def seed_policy_docs(store: VectorStore, force: bool = False) -> int:
    if not force and store.count(COLLECTION_POLICY) >= len(POLICY_DOCS):
        return 0
    ids   = [d["id"] for d in POLICY_DOCS]
    texts = [d["text"] for d in POLICY_DOCS]
    metas = [d["meta"] for d in POLICY_DOCS]
    count = store.upsert(COLLECTION_POLICY, ids, texts, metas)
    logger.info("Policy docs seeded", count=count)
    return count


def seed_product_catalog(store: VectorStore, force: bool = False) -> int:
    try:
        from app.mock.products import MOCK_PRODUCTS
    except ImportError:
        return 0
    if not force and store.count(COLLECTION_PRODUCTS) >= len(MOCK_PRODUCTS):
        return 0
    ids, texts, metas = [], [], []
    for pid, p in MOCK_PRODUCTS.items():
        ids.append(pid)
        texts.append(f"{p['name']}. {p['description']}. Category: {p['category']}. Tags: {', '.join(p['tags'])}.")
        metas.append({
            "product_id": pid,
            "name":       p["name"],
            "category":   p["category"],
            "price":      str(p["price"]),
            "stock":      str(p["stock"]),
            "rating":     str(p["rating"]),
        })
    count = store.upsert(COLLECTION_PRODUCTS, ids, texts, metas)
    logger.info("Product catalog seeded", count=count)
    return count


# ── Singleton ─────────────────────────────────────────────────────────────────

_store: Optional[VectorStore] = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
