"""Shared extraction mechanics; callers retain prompts, grounding and review policy."""
from __future__ import annotations

import asyncio
import time

import structlog

from app.services.ai_usage import track_usage

logger = structlog.get_logger(__name__)


def batch_chunks(chunks, *, max_characters, max_chunks, text_of, split_oversized=False):
    if max_characters < 1 or max_chunks < 1:
        raise ValueError('Extraction batch budgets must be positive')
    batches, batch, size = [], [], 0
    for chunk in chunks:
        text = text_of(chunk)
        if split_oversized and len(text) > max_characters:
            if batch:
                batches.append(batch)
                batch, size = [], 0
            for start in range(0, len(text), max_characters):
                part = dict(chunk)
                part['metadata'] = {**chunk.get('metadata', {}),
                                    'source_text': text[start:start + max_characters]}
                batches.append([part])
            continue
        if batch and (size + len(text) > max_characters or len(batch) >= max_chunks):
            batches.append(batch)
            batch, size = [], 0
        batch.append(chunk)
        size += len(text)
    if batch:
        batches.append(batch)
    return batches


# Process-local health only. No Space, source or prompt data is shared.
_provider_health: dict[tuple[str, str], tuple[int, float]] = {}


def _cooling(route):
    count, until = _provider_health.get((route[0], route[2]), (0, 0))
    return count >= 2 and until > time.monotonic()


async def complete_extraction(providers, messages, *, max_tokens, timeout,
                              reasoning_tokens=False, require_complete=False, parse=None,
                              log_context=None, fast_timeouts=None, cooldown=0):
    if cooldown:
        # Retain cooling providers as a last resort during a wider outage.
        providers = sorted(providers, key=_cooling)
    event_logger = logger.bind(**(log_context or {}))
    for index, (provider, client, model) in enumerate(providers):
        started = time.monotonic()
        response = None
        key = (provider, model)
        budget = timeout
        if index + 1 < len(providers):
            budget = min(timeout, (fast_timeouts or {}).get(provider, timeout))
        try:
            kwargs = dict(model=model, messages=messages, timeout=budget,
                          response_format={'type': 'json_object'})
            if reasoning_tokens and any(name in model.lower() for name in ('gpt-5', 'o1', 'o3', 'o4')):
                kwargs['max_completion_tokens'] = max_tokens
            else:
                kwargs.update(temperature=0.0, max_tokens=max_tokens)
            # A transport read timeout can restart on every incoming chunk.
            async with asyncio.timeout(budget if require_complete else None):
                response = await client.chat.completions.create(**kwargs)
            usage = getattr(response, 'usage', None)
            track_usage(kind='ingestion', provider=provider, model=model,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        usage=usage)
            choice = response.choices[0]
            if require_complete and choice.finish_reason != 'stop':
                raise ValueError('Incomplete extraction response')
            raw = choice.message.content or ''
            result = parse(raw) if parse else raw
            if cooldown:
                _provider_health.pop(key, None)
            event_logger.info('extraction.provider_succeeded', provider=provider, model=model,
                              elapsed_ms=int((time.monotonic() - started) * 1000))
            return result, providers[index:] + providers[:index]
        except Exception as error:
            if cooldown and response is None:
                failures, until = _provider_health.get(key, (0, 0))
                _provider_health[key] = (1 + (failures if until > time.monotonic() else 0),
                                         time.monotonic() + cooldown)
            if response is None:
                track_usage(kind='ingestion', provider=provider, model=model,
                            latency_ms=int((time.monotonic() - started) * 1000),
                            ok=False, error_type=type(error).__name__)
            event_logger.warning('extraction.provider_failed', provider=provider, model=model,
                                 timeout_seconds=budget,
                                 error_type=type(error).__name__,
                                 elapsed_ms=int((time.monotonic() - started) * 1000),
                                 next_provider=providers[index + 1][0] if index + 1 < len(providers) else None)
    raise RuntimeError('Extraction providers unavailable or returned invalid output') from None
