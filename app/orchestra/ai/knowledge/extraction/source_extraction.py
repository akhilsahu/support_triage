"""Shared source extraction; product prompts, limits and entity validation are injected."""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import time
from dataclasses import dataclass

import structlog

from app.core.llm_provider import get_async_openai_clients
from app.orchestra.ai.knowledge.extraction.common import batch_chunks, complete_extraction
from app.orchestra.ai.knowledge.extraction.facts.extractor import (
    FactExtractionResult,
    _select_chunks,
    _source_text,
    fact_key,
    validated_fact_candidates,
)
from app.orchestra.ai.knowledge.vector_store import get_vector_store

logger = structlog.get_logger(__name__)


@dataclass
class SourceKnowledgeResult:
    facts: FactExtractionResult | None
    entities: list | None
    fact_error: str | None = None
    entity_error: str | None = None


def merge_partial_facts(previous, current, doc_id):
    """Retrying the same revision must not remove a different batch's candidates."""
    merged = list(current)
    seen = {fact_key(f['subject'], f['label'], f['value']) for f in current}
    for row in previous or ():
        if not isinstance(row, dict) or row.get('source_doc_id') != doc_id:
            continue
        values = [row.get(key) for key in ('subject', 'label', 'value')]
        if all(isinstance(value, str) for value in values) and fact_key(*values) not in seen:
            merged.append(row)
            seen.add(fact_key(*values))
    return merged


def _batches(chunks: list[dict], *, config) -> list[list[dict]]:
    return batch_chunks(chunks, max_characters=config["batch_characters"],
                        max_chunks=config["batch_chunks"],
                        text_of=_source_text, split_oversized=True)


async def _complete(body: str, space_name: str, *, config, providers=None, log_context=None) -> dict:
    entities_enabled = config['entities_enabled']
    prompt = config['prompt']
    if config.get("prompt_for_batch"):
        prompt = config["prompt_for_batch"](prompt, space_name, body)
    def parse_output(raw):
        raw = raw.strip()
        if raw.startswith('```'):
            raw = raw.split('\n', 1)[-1].rsplit('```', 1)[0]
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('Expected extraction object')
        return data

    if providers is None:
        providers = get_async_openai_clients(override_model=config["model"], max_retries=0)
    result, ordered_providers = await complete_extraction(
        providers,
        [{'role': 'system', 'content': prompt},
         {'role': 'user', 'content': f'Space identity: {space_name}\nFact extraction enabled: {config["facts_enabled"]}\nEntity extraction enabled: {entities_enabled}\nSource chunks:\n{body}'}],
        max_tokens=config["max_tokens"],
        timeout=config["timeout"],
        reasoning_tokens=True, require_complete=True, parse=parse_output,
        log_context=log_context, cooldown=config.get('cooldown', 0),
        # Size is known after chunking, before sending any request. Dense tables
        # and long batches need more generation time than short prose.
        fast_timeouts={name: seconds * (1 + len(body) // 6000 + int(body.count('|') >= 20))
                       for name, seconds in config.get('fast_timeouts', {}).items()},
    )
    # Keep the last successful provider first, retaining every fallback for this job.
    providers[:] = ordered_providers
    return result


# Price lists and catalogs often put the amount in an unlabeled last column.
# Keep each literal row intact for the same evidence checks as model candidates.
_LISTED_AMOUNT = re.compile(
    r"^([^$€£¥₹|\n]{2,180}?)\s+(?:\|\s*)?([$€£¥₹]\s*\d[\d,]*(?:\.\d{1,2})?)\s*\|?$"
)


def _structured_candidates(chunks, fields=None):
    for index, chunk in enumerate(chunks):
        if fields:
            for candidate in fields(_source_text(chunk)):
                yield {**candidate, 'chunk_index': index}
        for line in _source_text(chunk).splitlines():
            match = _LISTED_AMOUNT.fullmatch(line.strip().strip("|").strip())
            if match:
                subject, value = match.groups()
                if fields and re.search(r'\bcashback\b|\bbooking fee\b|\bbooking offer\b', subject, re.I):
                    # A fee without its booking terms is not a standalone item price.
                    continue
                yield {"subject": subject.strip(), "label": "Listed amount", "value": value,
                       "chunk_index": index, "evidence_excerpt": line.strip()}


def _bind_quotes(candidates, chunks):
    """Repair a missing/bad index only for a unique literal quote in this batch."""
    texts = [_source_text(chunk) for chunk in chunks]
    for raw in candidates:
        if not isinstance(raw, dict):
            yield raw
            continue
        quote = str(raw.get('evidence_excerpt') or '').strip()
        index = raw.get('chunk_index')
        if type(index) is not int or not 0 <= index < len(chunks):
            matches = [i for i, text in enumerate(texts) if quote and quote in text]
            if len(matches) != 1:
                yield raw
                continue
            index = matches[0]
            raw = {**raw, 'chunk_index': index}
        # A named form record can cite its own heading, never a supplied Space name.
        text = texts[index]
        heading = text.partition('\n')[0].strip()
        subject = str(raw.get('subject') or '').strip()
        if (not raw.get('subject_evidence_excerpt') and subject
                and heading.casefold() == f'Name: {subject}'.casefold()
                and len(re.findall(r'^Name:', text, re.I | re.M)) == 1
                and text.startswith(heading + '\nType: ')):
            raw = {**raw, 'subject_evidence_excerpt': heading}
        yield raw


def _validate_batch(data: dict, chunks: list[dict], doc_id: str, space_name: str = "", *, config) -> SourceKnowledgeResult:
    facts = FactExtractionResult()
    entities = []
    fact_error = entity_error = None
    seen = set()
    if not isinstance(data.get('facts'), list):
        fact_error = 'invalid_facts_response'
    if config['facts_enabled'] and (not fact_error or config.get('field_candidates')):
        candidates = [] if fact_error else data['facts']
        if config.get('bind_quotes'):
            candidates = _bind_quotes(candidates, chunks)
        for fact, raw, chunk, _ in validated_fact_candidates(
            [*candidates, *_structured_candidates(chunks, config.get('field_candidates'))],
            chunks, seen=seen, diagnostics=facts.diagnostics,
        ):
            meta = chunk.get('metadata') or {}
            facts.append({**fact, 'topic': None, 'source_doc_id': doc_id,
                          'evidence_excerpt': str(raw.get('evidence_excerpt') or '').strip(),
                          'source_filename': meta.get('filename', ''),
                          'source_page': meta.get('page', chunk.get('page'))})
    if not isinstance(data.get('entities'), list):
        entity_error = 'invalid_entities_response'
    else:
        for raw in data['entities']:
            if not isinstance(raw, dict):
                continue
            index = raw.get('chunk_index')
            if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(chunks):
                continue
            chunk = chunks[index]
            candidate = config["validate_entity"](raw, _source_text(chunk), space_name=space_name)
            if candidate is None:
                continue
            meta = chunk.get('metadata') or {}
            for loc in candidate.evidence_locators:
                loc.update(source_chunk_id=chunk.get('id'), page=meta.get('page', chunk.get('page')),
                           section=meta.get('section', chunk.get('section')))
            entities.append(candidate)
    return SourceKnowledgeResult(None if fact_error and not facts else facts,
                                 None if entity_error else entities, fact_error, entity_error)


async def extract_source_knowledge(*, space_id: str, doc_id: str, space_name: str, config, progress_cb=None) -> SourceKnowledgeResult:
    facts_enabled = config['facts_enabled']
    entities_enabled = config['entities_enabled']
    if not facts_enabled and not entities_enabled:
        return SourceKnowledgeResult(None, None, 'disabled', 'disabled')
    chunks = await asyncio.to_thread(get_vector_store().get_doc_chunks, space_id, doc_id)
    if not chunks:
        raise RuntimeError('No indexed source chunks available')
    return await extract_chunk_knowledge(chunks=chunks, doc_id=doc_id, space_name=space_name,
                                         config=config, progress_cb=progress_cb)


def _expand_line_facts(data, lines):
    """Expand batch-local line references. Normal subject and value validation still runs."""
    if not isinstance(data.get('facts'), list):
        return
    for i, row in enumerate(data['facts']):
        if not isinstance(row, list) or len(row) not in (4, 5):
            continue
        # Some providers omit the heading for a self-contained row.
        evidence, subject, label, value = row[0], *row[-3:]
        heading = row[1] if len(row) == 5 else evidence
        if not isinstance(evidence, str) or not isinstance(heading, str) or evidence not in lines:
            continue
        index, quote, parsed = lines[evidence]
        if parsed and value == parsed['value']:
            # The exact value of a single parsed field already has canonical evidence.
            # Discard the proposed attribution and let the validator count the repeat.
            data['facts'][i] = {**parsed, 'chunk_index': index}
            continue
        subject_index, subject_quote, _ = lines.get(heading, (None, '', None))
        data['facts'][i] = dict(chunk_index=index, evidence_excerpt=quote, subject=subject,
                                label=label, value=value,
                                subject_evidence_excerpt=subject_quote if subject_index == index else '')


async def extract_chunk_knowledge(*, chunks: list[dict], doc_id: str, space_name: str,
                                  config, progress_cb=None) -> SourceKnowledgeResult:
    """Extract all supplied source chunks without requiring a published vector index."""
    facts_enabled = config['facts_enabled']
    entities_enabled = config['entities_enabled']
    if not facts_enabled and not entities_enabled:
        return SourceKnowledgeResult(None, None, 'disabled', 'disabled')
    if not chunks:
        raise ValueError('No source chunks available')
    form = config.get('form_candidates')
    if (form and facts_enabled and not config.get('field_candidates') and len(chunks) == 1
            and any(form(_source_text(chunks[0])))):
        config = {**config, 'field_candidates': form, 'line_refs': True}
    chunks, _ = _select_chunks(chunks)
    batches = _batches(chunks, config=config)
    started = time.monotonic()
    providers = get_async_openai_clients(override_model=config["model"], max_retries=0)
    extraction_logger = logger.bind(doc_id=doc_id, batches=len(batches))
    extraction_logger.info('knowledge.started', chunks=len(chunks), timeout_seconds=config['timeout'])
    facts, entities = FactExtractionResult(), []
    facts.diagnostics.update(chunks=len(chunks), batches=len(batches))
    seen_facts, seen_entities = set(), {}
    fact_failures, entity_failures = [], []

    async def run_batch(i, batch):
        routes = providers.copy()
        batch_started = time.monotonic()
        context = dict(doc_id=doc_id, batch=i + 1, batches=len(batches))
        logger.info('knowledge.batch_started', **context, chunks=len(batch))
        lines = {}

        def passage(j, chunk):
            meta = chunk.get('metadata') or {}
            section = meta.get('section') or chunk.get('section', '')
            page = meta.get('page', chunk.get('page'))
            ref = f'chunk_index={j}' if config.get('bind_quotes') else f'page={page}'
            text = _source_text(chunk)
            # Do not pay the model to transcribe rows already handled by the
            # structured reader. Keep original chunks and indexes for validation.
            if facts_enabled and config.get('field_candidates'):
                rows = {item['evidence_excerpt']: item for item in config['field_candidates'](text)}
                if config.get('line_refs'):
                    annotated = []
                    for line in text.splitlines():
                        if not line.strip():
                            continue
                        key = f'L{len(lines)}'
                        lines[key] = j, line.strip(), rows.get(line.strip())
                        kind = 'parsed' if line.strip() in rows else 'source'
                        annotated.append(f'{key} {kind} {line}')
                    text = '\n'.join(annotated)
                else:
                    text = '\n'.join(line for line in text.splitlines() if line not in rows)
            return f'[{j}] {ref} section={section}\n{text}'
        body = '\n\n'.join(passage(j, c) for j, c in enumerate(batch))
        try:
            try:
                options = config
                if lines:
                    options = {**config, 'prompt': config.get('line_prompt', config['prompt']) + """
FINAL output format for this structured import: {"facts":[],"entities":[]}.
Rows marked parsed are already recorded facts. Use these rows for entities only.
Only include NEW factual details from source lines. If no additional details exist,
return an empty facts array. Never emit descriptions as facts. Ignore repetitions in
ticket widgets, navigation and promotional copy. For facts use compact arrays only:
["L3","L1","literal subject","attribute","literal value"]. First reference is the
value line, second the subject line. Both must be in the SAME chunk. No proof means
omit the candidate. No long excerpts in facts. The L identifiers and parsed/source
markers are not part of the evidence. Keep the original entity schema and exact
entity quotes for all lines including parsed rows."""}
                data = await _complete(body, space_name, config=options, providers=routes, log_context=context)
                if lines:
                    _expand_line_facts(data, lines)
                providers[:] = routes
            except RuntimeError:
                if not config.get('field_candidates'):
                    raise
                # The listing fields still have to pass the same quote and chunk checks.
                logger.warning('knowledge.model_unavailable', **context)
                data = {}
            # Disabled features never validate or persist unsolicited model output.
            if not facts_enabled:
                data = {**data, 'facts': []}
            if not entities_enabled:
                data = {**data, 'entities': []}
            result = _validate_batch(data, batch, doc_id, space_name, config=config)
        except Exception as exc:
            # Cancellation and progress/storage failures must still stop the job.
            logger.warning('knowledge.batch_failed', **context, error_type=type(exc).__name__,
                           elapsed_ms=int((time.monotonic() - batch_started) * 1000))
            result = SourceKnowledgeResult(None, None, 'failed', 'failed')
        logger.info('knowledge.batch_completed', **context,
                    elapsed_ms=int((time.monotonic() - batch_started) * 1000),
                    facts=len(result.facts or []), entities=len(result.entities or []),
                    rejected_facts=result.facts.diagnostics['rejected'] if result.facts is not None else None,
                    fact_error=result.fact_error, entity_error=result.entity_error)
        return i, result

    async def report(done):
        if progress_cb:
            progress = progress_cb('understanding', done, len(batches))
            if inspect.isawaitable(progress):
                await progress

    # Only model calls overlap. One coordinator owns progress and aggregates
    # in source order, including when a later batch finishes first.
    await report(0)
    width = max(1, min(3, config.get('concurrency', 1)))
    pending = set()
    next_batch = done = 0
    results = {}
    try:
        while next_batch < len(batches) or pending:
            while next_batch < len(batches) and len(pending) < width:
                task = asyncio.create_task(run_batch(next_batch, batches[next_batch]))
                pending.add(task)
                next_batch += 1
            finished, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                i, result = task.result()
                results[i] = result
                done += 1
                await report(done)
    finally:
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    for i in range(len(batches)):
        result = results[i]
        if facts_enabled and result.fact_error:
            fact_failures.append(i + 1)
        if entities_enabled and result.entity_error:
            entity_failures.append(i + 1)
        if result.facts is not None:
            for key in ('candidates', 'rejected', 'duplicates'):
                facts.diagnostics[key] += result.facts.diagnostics[key]
            for reason, count in result.facts.diagnostics.get('rejection_reasons', {}).items():
                counts = facts.diagnostics.setdefault('rejection_reasons', {})
                counts[reason] = counts.get(reason, 0) + count
            for fact in result.facts:
                key = fact_key(fact['subject'], fact['label'], fact['value'])
                if key not in seen_facts:
                    facts.append(fact)
                    seen_facts.add(key)
                else:
                    facts.diagnostics['duplicates'] += 1
            facts.diagnostics['accepted'] = len(facts)
        if result.entities is not None:
            for entity in result.entities:
                key = (entity.entity_type, json.dumps(entity.payload_json, sort_keys=True))
                if key not in seen_entities:
                    entities.append(entity)
                    seen_entities[key] = entity
                else:
                    existing = seen_entities[key]
                    for locator in entity.evidence_locators:
                        if locator not in existing.evidence_locators:
                            existing.evidence_locators.append(locator)
    if config.get('consolidate') and facts:
        from .facts.consolidation import consolidate
        consolidate(facts)
    extraction_logger.info('knowledge.extracted', chunks=len(chunks), facts=len(facts),
                           entities=len(entities), rejected_facts=facts.diagnostics['rejected'],
                           elapsed_ms=int((time.monotonic() - started) * 1000))
    facts.diagnostics.update(failed_fact_batches=fact_failures, failed_entity_batches=entity_failures)

    def outcome(enabled, values, failures):
        if not enabled:
            return None, 'disabled'
        if not failures:
            return values, None
        if len(failures) == len(batches) and not values:
            return None, 'failed'
        return values, 'partial'

    facts, fact_error = outcome(facts_enabled, facts, fact_failures)
    entities, entity_error = outcome(entities_enabled, entities, entity_failures)
    return SourceKnowledgeResult(facts, entities, fact_error, entity_error)
