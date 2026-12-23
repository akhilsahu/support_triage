"""Source preparation and extraction without persisting business records.

Authorization, indexing, publication and owner review remain the ingestion
service's responsibility. This workflow returns candidates, never approvals.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from time import perf_counter

import anyio

from app.orchestra.ai.ingestion.preparation import PreparedDocument, prepare_source
from app.orchestra.ai.knowledge.extraction.source_extraction import (
    SourceKnowledgeResult,
    extract_chunk_knowledge,
)


@dataclass
class DocumentProcessingResult:
    prepared: PreparedDocument
    knowledge: SourceKnowledgeResult
    preparation_ms: float
    extraction_ms: float


async def process_document(
    raw_bytes: bytes,
    filename: str,
    *,
    space_name: str,
    extraction_options: dict,
) -> DocumentProcessingResult:
    """Prepare supplied bytes and extract candidates without storing the source.

    Callers must authorize source access before supplying bytes. Product policy
    and configured provider selection are retained by the extraction service.
    Ordinary model usage telemetry is retained; source publication is not.
    """
    if not raw_bytes or not filename.strip():
        raise ValueError("Document bytes and filename are required")
    started = perf_counter()
    prepared = await anyio.to_thread.run_sync(prepare_source, raw_bytes, filename)
    preparation_ms = (perf_counter() - started) * 1000
    # Content identity is local to this operation; it grants no retrieval access.
    doc_id = "prepared:" + hashlib.sha256(raw_bytes).hexdigest()
    chunks = [
        {
            "id": f"{doc_id}:{index}",
            "text": item.text,
            "metadata": {
                **item.metadata,
                "source_text": item.source_text or item.text,
                "page": item.page,
                "filename": filename,
                "section": item.section,
                "is_table": item.is_table,
                "is_table_row": item.is_table_row,
                "row_label": item.row_label,
                "chunk_index": item.chunk_index,
            },
        }
        for index, item in enumerate(prepared.chunks)
    ]
    started = perf_counter()
    knowledge = await extract_chunk_knowledge(
        chunks=chunks, doc_id=doc_id, space_name=space_name,
        config=extraction_options,
    )
    return DocumentProcessingResult(
        prepared, knowledge, preparation_ms, (perf_counter() - started) * 1000,
    )
