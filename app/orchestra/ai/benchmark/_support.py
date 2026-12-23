"""Synthetic provider responses and process-local isolation for benchmarks only."""
from __future__ import annotations

import json
import logging
import sys
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import structlog


SOURCE_TEXT = "Northstar Studio offers Brand Audit for INR 2500."


class ControlledClient:
    """OpenAI-shaped transport; no sockets, sleeps, embeddings or credentials."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **kwargs):
        self.calls += 1
        if not self.outcomes:
            raise RuntimeError("Controlled provider response sequence exhausted")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        content, finish_reason = outcome if isinstance(outcome, tuple) else (outcome, "stop")
        return SimpleNamespace(
            usage=None,
            choices=[SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content),
            )],
        )


@contextmanager
def controlled_providers(providers):
    # Canonical telemetry persists independently; intercept it to ensure these
    # synthetic calls never write to an inherited production database.
    with patch(
        "app.orchestra.ai.knowledge.extraction.source_extraction.get_async_openai_clients",
        side_effect=lambda **kwargs: list(providers),
    ), patch("app.orchestra.ai.knowledge.extraction.common.track_usage"):
        yield


def extraction_options():
    from app.yullo.services.entities.extraction import validate_entity_candidate

    return dict(
        facts_enabled=True, entities_enabled=True,
        batch_characters=8000, batch_chunks=8,
        model="controlled", max_tokens=512, timeout=1,
        prompt="Extract source-grounded facts and entities as JSON.",
        validate_entity=validate_entity_candidate,
    )


def grounded_payload():
    return {
        "facts": [{
            "subject": "Brand Audit", "label": "Price", "value": "INR 2500",
            "chunk_index": 0, "evidence_excerpt": SOURCE_TEXT,
        }],
        "entities": [{
            "entity_type": "offering", "schema_version": 1,
            "payload_json": {
                "name": "Brand Audit", "price_amount": "2500", "currency": "INR",
            },
            "chunk_index": 0,
            "evidence_locators": [{"evidence_excerpt": SOURCE_TEXT}],
        }],
    }


def configure_output():
    structlog.configure(
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )


def report(benchmark, rows):
    passed = all(row["passed"] for row in rows)
    # stdout is a single JSON document; internal logs go to stderr.
    sys.stdout.write(json.dumps({
        "benchmark": benchmark,
        "mode": "controlled_provider_responses",
        "timing_scope": "local code execution; excludes network and model inference",
        "application_data_writes": False,
        "passed": passed,
        "results": rows,
    }, indent=2) + "\n")
    return 0 if passed else 1
