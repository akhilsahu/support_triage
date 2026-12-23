"""Bounded agentic RAG: live model decisions over explicitly synthetic lookup.

Offline mode directly checks tools. --live uses configured model selection and
the real prepared executor; it never scripts/forces a model tool call.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.orchestra.ai.benchmark._retrieval_fixture import DETAIL, INTRO, PRICE, QUESTION, FixtureLookup
from app.orchestra.ai.benchmark._support import configure_output
from app.orchestra.ai.inference.streaming import prepare_response, stream_prepared_response
from app.orchestra.ai.prompts.yullo.composer import compose_reply_messages


SCENARIOS = ('search_success', 'search_empty', 'search_failure')
BENCHMARK_SEARCH_POLICY = (
    'When the initial evidence lacks requested business details, call '
    'search_space_knowledge once before concluding that the information '
    'is unavailable. Use its returned evidence; if empty or unavailable, '
    'explain the uncertainty without inventing details.'
)


async def prepare(fixture):
    return await prepare_response(
        fixture.context, QUESTION, [], retrieve=fixture.retrieve,
        expand=fixture.expand, load_profile=fixture.load_profile,
        load_entities=fixture.load_entities, compose=compose_reply_messages,
        gallery_limit=0, allow_search=True,
    )


def trace_tools(prepared, calls):
    def traced(name, original):
        async def execute(**kwargs):
            started = perf_counter()
            call = {'name': name, 'arguments': kwargs}
            calls.append(call)
            try:
                result = await original(**kwargs)
                call['result'] = result
                return result
            finally:
                call['elapsed_ms'] = round((perf_counter() - started) * 1000, 3)
        return execute
    for tool in prepared['tools']:
        tool.entrypoint = traced(tool.name, tool.entrypoint)


async def controlled_case(scenario):
    fixture = FixtureLookup(scenario)
    prepared = await prepare(fixture)
    tool = next(tool for tool in prepared['tools'] if tool.name == 'search_space_knowledge')
    first = await tool.entrypoint(query='Cedar Review price and delivery')
    second = await tool.entrypoint(query='Cedar Review price and delivery again')
    expected = {'search_success': 'success', 'search_empty': 'empty', 'search_failure': 'unavailable'}[scenario]
    passages = first.get('passages', [])
    content = json.dumps(first)
    checks = {
        'expected_status': first.get('status') == expected,
        'one_search_limit': second.get('status') == 'search_closed',
        'one_followup_lookup': sum(row['followup'] for row in fixture.lookups) == 1,
        'excluded_hits_absent': not any(value in content for value in (
            'FOREIGN_SPACE_SENTINEL', 'UNAUTHORIZED_DOC_SENTINEL', 'EXCESS_TOP_K_SENTINEL')),
        'expected_passage_count': len(passages) == (2 if scenario == 'search_success' else 0),
    }
    if scenario == 'search_success':
        checks['expected_source_present'] = DETAIL in content
    return dict(scenario=scenario, decision_source='scripted_tool_invocation',
                checks=checks, passed=all(checks.values()), lookups=fixture.lookups,
                first_tool_result=first, repeated_tool_result=second)


async def live_case(scenario):
    from app.orchestra.ai.inference.factory import build_prepared_executor
    from app.yullo.config.inference import get_chat_model_config

    fixture = FixtureLookup(scenario)
    prepared = await prepare(fixture)
    calls = []
    trace_tools(prepared, calls)
    messages = prepared.pop('messages')
    messages.append({'role': 'system', 'content': BENCHMARK_SEARCH_POLICY})
    tools = prepared.pop('tools')
    initial_events = prepared.pop('initial_events')
    cfg = replace(
        get_chat_model_config(), session_store='none', session_db_url='',
        history_enabled=False, user_memories_enabled=False,
        session_summaries_enabled=False, memory_enabled=False, mcp_enabled=False,
        inference_tool_call_limit=4,
    )
    executor = build_prepared_executor(
        space_id=fixture.context.space_id, session_id=f'benchmark:{uuid4()}',
        cfg=cfg, messages=messages, tools=tools, history_db=None,
        user_id='synthetic-benchmark', run_id=str(uuid4()),
    )
    started = perf_counter()
    first_text_ms = None
    events = []
    # Only persistence is intercepted. Configured live clients/model execution
    # remain unchanged; synthetic sessions never reach the application database.
    with patch('app.services.ai_usage.record_usage_event', new=AsyncMock()):
        async for line in stream_prepared_response(
            executor, QUESTION, cfg=cfg, messages=messages,
            started=started, **prepared,
        ):
            event = json.loads(line)
            events.append(event)
            if event['type'] == 'text.delta' and first_text_ms is None:
                first_text_ms = round((perf_counter() - started) * 1000, 3)
    elapsed_ms = round((perf_counter() - started) * 1000, 3)
    answer = ''.join(event['delta'] for event in events if event['type'] == 'text.delta')
    searches = [call for call in calls if call['name'] == 'search_space_knowledge']
    expected_status = {'search_success': 'success', 'search_empty': 'empty', 'search_failure': 'unavailable'}[scenario]
    checks = {
        'model_selected_search': len(searches) >= 1,
        'one_followup_lookup': sum(row['followup'] for row in fixture.lookups) == 1,
        'expected_tool_status': bool(searches) and searches[0].get('result', {}).get('status') == expected_status,
        'nonempty_answer': bool(answer.strip()),
        'stream_completed': any(event['type'] == 'message.done' for event in events),
        'excluded_hits_absent': not any(value in json.dumps(calls) + answer for value in (
            'FOREIGN_SPACE_SENTINEL', 'UNAUTHORIZED_DOC_SENTINEL', 'EXCESS_TOP_K_SENTINEL')),
    }
    if scenario == 'search_success':
        checks['expected_values_in_answer'] = PRICE in answer.replace(',', '') and '6' in answer
    else:
        # Conservative lexical checks, explicitly not an accuracy/semantic judge.
        checks['no_unsupported_fixture_price'] = PRICE not in answer.replace(',', '')
        checks['uncertainty_language_present'] = any(word in answer.lower() for word in (
            "cannot", "can't", 'unable', 'confirm', 'verify', 'not available',
            "don't have", 'do not have', "couldn't", 'not provided', 'not listed', 'not specified',
        ))
    output = executor.last_output
    metrics = getattr(output, 'metrics', None)
    usage = None if metrics is None else {
        key: getattr(metrics, key, None) for key in ('input_tokens', 'output_tokens', 'total_tokens')
    }
    return dict(
        scenario=scenario, decision_source='live_model',
        configured_model=cfg.llm_model, reported_model=getattr(output, 'model', None),
        reported_provider=getattr(output, 'model_provider', None),
        question=QUESTION, initial_passage_count=fixture.lookups[0]['selected_passages'],
        initial_evidence=[INTRO], tool_call_count=len(calls),
        initial_messages=messages, lookups=fixture.lookups, tool_calls=calls,
        final_answer=answer, time_to_first_text_ms=first_text_ms,
        generation_elapsed_ms=elapsed_ms, reported_token_usage=usage,
        events=initial_events + events, checks=checks, passed=all(checks.values()),
    )


async def run(args):
    rows = []
    scenarios = SCENARIOS if args.scenario == 'all' else (args.scenario,)
    for scenario in scenarios:
        sys.stderr.write(f'Running {scenario} ({"live model" if args.live else "controlled tools"})\n')
        try:
            row = await asyncio.wait_for(
                live_case(scenario) if args.live else controlled_case(scenario),
                timeout=args.timeout,
            )
        except Exception as error:
            row = dict(scenario=scenario, passed=False, error_type=type(error).__name__)
        rows.append(row)
    report = dict(
        benchmark='agentic_retrieval',
        model_execution='live_configured_provider' if args.live else 'none',
        source_lookup='controlled_synthetic_results_no_embeddings',
        application_data_writes=False,
        benchmark_only_system_instruction=BENCHMARK_SEARCH_POLICY if args.live else None,
        limitations=['Synthetic source lookup does not measure semantic search quality.',
                     'Lexical answer checks are not a semantic correctness evaluation.',
                     'Controlled mode does not demonstrate model tool selection.'],
        passed=all(row['passed'] for row in rows), results=rows,
    )
    # Keep reports out of the repo and restrict synthetic transcripts to owner access.
    directory = Path(tempfile.mkdtemp(prefix='orchestra-agentic-'))
    path = directory / 'report.json'
    body = json.dumps(report, indent=2, default=str) + '\n'
    path.write_text(body)
    path.chmod(0o600)
    sys.stderr.write(f'Report saved: {path}\n')
    summary = {**report, 'report_path': str(path), 'results': [
        {key: value for key, value in row.items() if key not in ('initial_messages', 'events')}
        for row in rows
    ]}
    sys.stdout.write(json.dumps(summary, indent=2, default=str) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Use configured model APIs; normal provider costs apply')
    parser.add_argument('--scenario', choices=('all', *SCENARIOS), default='all')
    parser.add_argument('--timeout', type=float, default=90, help='Maximum seconds per scenario')
    args = parser.parse_args()
    if not 0 < args.timeout <= 180:
        parser.error('--timeout must be between 0 and 180 seconds')
    configure_output()
    raise SystemExit(asyncio.run(run(args)))
