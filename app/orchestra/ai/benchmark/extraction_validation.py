"""Exercise the real extraction boundary using controlled model output."""
import asyncio
import copy
import json
from time import perf_counter

from app.orchestra.ai.benchmark._support import (
    SOURCE_TEXT, ControlledClient, configure_output, controlled_providers,
    extraction_options, grounded_payload, report,
)
from app.orchestra.ai.knowledge.extraction.source_extraction import extract_chunk_knowledge


async def run():
    valid = grounded_payload()
    unsupported = copy.deepcopy(valid)
    unsupported["facts"][0]["value"] = "INR 9999"
    unsupported["entities"][0]["evidence_locators"][0]["evidence_excerpt"] = "An invented source quote."
    invalid_schema = copy.deepcopy(valid)
    invalid_schema["entities"][0]["payload_json"]["price_amount"] = "-1"
    bad_chunk = copy.deepcopy(valid)
    bad_chunk["facts"][0]["chunk_index"] = 99
    bad_chunk["entities"][0]["chunk_index"] = 99
    scenarios = [
        ("grounded_candidates", valid, 1, 1, None, None),
        ("unsupported_value_and_quote", unsupported, 0, 0, None, None),
        ("invalid_entity_schema", invalid_schema, 1, 0, None, None),
        ("invalid_chunk_reference", bad_chunk, 0, 0, None, None),
        ("invalid_response_structure", {"facts": {}, "entities": {}},
         0, 0, "invalid_facts_response", "invalid_entities_response"),
    ]
    rows = []
    for name, payload, facts, entities, fact_error, entity_error in scenarios:
        client = ControlledClient([json.dumps(payload)])
        started = perf_counter()
        with controlled_providers([("controlled", client, "controlled")]):
            result = await extract_chunk_knowledge(
                chunks=[{"id": "synthetic:0", "text": SOURCE_TEXT,
                         "metadata": {"page": 1, "filename": "synthetic.txt"}}],
                doc_id="synthetic", space_name="Northstar Studio",
                config=extraction_options(),
            )
        actual = (len(result.facts or []), len(result.entities or []),
                  result.fact_error, result.entity_error)
        rows.append(dict(
            scenario=name, accepted_facts=actual[0], accepted_entities=actual[1],
            fact_error=actual[2], entity_error=actual[3], provider_calls=client.calls,
            elapsed_ms=round((perf_counter() - started) * 1000, 3),
            passed=actual == (facts, entities, fact_error, entity_error) and client.calls == 1,
        ))
    return report("extraction_validation", rows)


if __name__ == "__main__":
    configure_output()
    raise SystemExit(asyncio.run(run()))
