"""Run real text parsing/chunking/extraction; model output is controlled.

No indexing, embeddings, source publication or database writes are performed.
"""
import asyncio
import json

from app.orchestra.ai.benchmark._support import (
    SOURCE_TEXT, ControlledClient, configure_output, controlled_providers,
    extraction_options, grounded_payload, report,
)
from app.orchestra.ai.workflows.document_processing import process_document


async def run():
    client = ControlledClient([json.dumps(grounded_payload())])
    with controlled_providers([("controlled", client, "controlled")]):
        result = await process_document(
            SOURCE_TEXT.encode(), "synthetic-business.txt",
            space_name="Northstar Studio", extraction_options=extraction_options(),
        )
    facts = len(result.knowledge.facts or [])
    entities = len(result.knowledge.entities or [])
    rows = [dict(
        scenario="text_preparation_and_extraction",
        pages=result.prepared.document.page_count,
        chunks=len(result.prepared.chunks), accepted_facts=facts, accepted_entities=entities,
        preparation_ms=round(result.preparation_ms, 3),
        extraction_ms=round(result.extraction_ms, 3), provider_calls=client.calls,
        passed=(result.prepared.document.full_text.strip() == SOURCE_TEXT
                and len(result.prepared.chunks) == 1 and facts == 1 and entities == 1
                and result.knowledge.fact_error is None
                and result.knowledge.entity_error is None and client.calls == 1),
    )]
    return report("document_pipeline", rows)


if __name__ == "__main__":
    configure_output()
    raise SystemExit(asyncio.run(run()))
