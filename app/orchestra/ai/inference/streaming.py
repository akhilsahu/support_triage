"""Prepared-response event streaming shared by product inference adapters."""
import asyncio
import json
import time
import structlog

from app.orchestra.ai.ui_render.source_images import ChatImagePresentation, matches_medium, requests_physical_object, validated_image_node


logger = structlog.get_logger()

async def stream_prepared_response(
    executor, message, *, cfg, messages, images, gallery_limit,
    pending_events, nodes, displayed_images, add_node, deferred, started,
    reset_buffer_on_event=None, check_text=None,
    references=None,
    input_images=None, finish_citations=None, attached_ids=None, physical_object=False,
):
    """Stream text/UI events using request-local state shared with validated tools.

    Completion here means generation finished. The caller must persist the turn
    before forwarding message.done to its public client.
    """
    from app.orchestra.ai.ui_render.source_assets import LinkReferencePresentation
    presentation = ChatImagePresentation(images, references=references)
    links = LinkReferencePresentation(references) if references is not None else None
    if attached_ids is not None:
        attached_ids.update(image.id for image in input_images or [])
    buffered, generated, model_text = '', '', ''
    checked_parts = []
    final_started = False
    success, error_type = False, None
    try:
        async for kind, value in executor.stream(message, **({'images': input_images} if input_images else {})):
            if check_text is not None and kind == 'tool.start':
                checked_parts.clear()
                final_started = False
            elif reset_buffer_on_event is not None and reset_buffer_on_event(kind, value):
                # The adapter decides which events invalidate buffered text.
                buffered = ''
            elif kind in ('content', 'final_content'):
                model_text += value
                if check_text is not None:
                    if kind == 'final_content' and not final_started:
                        checked_parts.clear()
                        final_started = True
                    checked_parts.append(value)
                elif kind == 'content' and (deferred() if callable(deferred) else deferred):
                    buffered += value
                else:
                    if kind == 'final_content':
                        buffered = ''  # Discard any provisional preamble before the final answer.
                    visible = presentation.feed(value)
                    if links is not None:
                        visible = links.feed(visible)
                    generated += visible
                    if visible:
                        yield json.dumps({'type': 'text.delta', 'delta': visible}) + '\n'
            while pending_events:
                yield json.dumps(pending_events.pop(0)) + '\n'
        if check_text is not None:
            buffered = check_text(''.join(checked_parts))
        visible = presentation.feed(buffered, final=True)
        if links is not None:
            visible = links.feed(visible, final=True)
        generated += visible
        if visible:
            yield json.dumps({'type': 'text.delta', 'delta': visible}) + '\n'
        remaining = gallery_limit - len(displayed_images)
        allowed_images = {image['id'] for image in images if not physical_object
                          or matches_medium(image, 'photograph', attached_ids or ())}
        add_node(validated_image_node([key for key in presentation.image_ids
                                     if key not in displayed_images and key in allowed_images][:max(0, remaining)], images, max_images=gallery_limit))
        while pending_events:
            yield json.dumps(pending_events.pop(0)) + '\n'
        if not generated.strip() and not nodes:
            raise RuntimeError('Empty model response')

        if finish_citations is not None:
            for citation in finish_citations(generated):
                yield json.dumps(citation) + '\n'
        success = True
    except Exception as error:
        error_type = type(error).__name__
        raise
    finally:
        from app.services.ai_usage import build_usage_event, estimate_tokens, record_usage_event
        output = executor.last_output
        metrics = getattr(output, 'metrics', None)
        usage = {'prompt_tokens': getattr(metrics, 'input_tokens', 0),
                 'completion_tokens': getattr(metrics, 'output_tokens', 0)}
        if metrics is None:
            usage = {'prompt_tokens': estimate_tokens(json.dumps(messages)),
                     'completion_tokens': estimate_tokens(model_text)}
        event = build_usage_event(
            kind='chat', provider=(getattr(output, 'model_provider', None) or cfg.llm_provider).lower(),
            model=getattr(output, 'model', None) or cfg.llm_model, usage=usage,
            latency_ms=int((time.monotonic() - started) * 1000),
            estimated=metrics is None, ok=success, error_type=error_type,
        )
        asyncio.get_running_loop().create_task(record_usage_event(event))
    yield json.dumps({'type': 'message.done'}) + '\n'


async def generate_response(context, message, history, request_model=None, execution=None, *, prepare):
    """Execute a reply using evidence and tools injected by the product adapter."""
    if execution is None:
        raise RuntimeError('Prepared execution context is required')
    import uuid
    from app.orchestra.ai.inference.factory import build_prepared_executor

    prepared = await prepare(context, message, history)
    message = prepared.pop('turn_input', message)
    messages = prepared.pop('messages')
    tools = prepared.pop('tools')
    initial_events = prepared.pop('initial_events')
    message_id = str(uuid.uuid4())
    yield json.dumps({'type': 'message.start', 'messageId': message_id}) + '\n'

    cfg, native = execution['cfg'], execution['history']
    started = time.monotonic()
    executor = build_prepared_executor(
        space_id=context.space_id, session_id=native.session_id, cfg=cfg,
        messages=messages, tools=tools, history_db=native.db,
        user_id=native.user_id, run_id=message_id, model_override=request_model,
    )
    async for event in stream_prepared_response(
        executor, message, cfg=cfg, messages=messages, started=started, **prepared,
    ):
        payload = json.loads(event)
        if payload['type'] == 'citation.add':
            initial_events.append(payload)
            continue
        if payload['type'] == 'message.done':
            # Include search/continuation references after all answer text/UI.
            # The product adapter still persists them before forwarding done.
            for citation in initial_events:
                yield json.dumps(citation) + '\n'
        yield event


async def prepare_response(context, message, history, *, retrieve, expand, load_profile,
                           load_entities, compose, gallery_limit, select_records=None, allow_search=False,
                           format_passage=None, references=None, extra_tools=None, load_images=None,
                           retrieval_query=None, calculation_check=None):
    """Prepare one response from product callbacks; execute no product-specific queries."""
    from app.orchestra.ai.knowledge.base import prepare_retrieval_query
    from app.orchestra.ai.knowledge.retrieval.retrieve_chunks import passage_context
    from app.orchestra.ai.ui_render.response import prepare_response_tools

    profile = await load_profile(context)

    async def load_context(query, *, refresh=False):
        retrieved = await retrieve(context, query, **({'refresh': True} if refresh else {}))
        entities = await load_entities(context)
        if select_records is not None:
            entities = await select_records(context, query, retrieved, entities)
        return retrieved, entities

    # The existing Agent history resolves follow-ups through the same retrieval tool.
    query = message if allow_search else prepare_retrieval_query(message, [entry for entry in history if entry.role == 'user'])
    retrieved, entities = await load_context(retrieval_query or query)
    prepared = prepare_response_tools(
        entities, retrieved, question=message, calculation_check=calculation_check, expand=lambda ids: expand(context, retrieved, ids),
        gallery_limit=gallery_limit, physical_object=requests_physical_object(message),
        search=(lambda query: load_context(query, refresh=True)) if allow_search else None,
        format_passage=format_passage or passage_context,
        references=references,
        load_images=(lambda images: load_images(context, images)) if load_images else None,
    )
    if extra_tools is not None:
        prepared['tools'].extend(extra_tools(context))
    tool_names = [tool.name for tool in prepared['tools']]
    prepared['messages'] = compose(profile, retrieved, entities, tool_names)
    if load_images is not None:
        prepared['input_images'] = await load_images(context, retrieved.images)
        if prepared['input_images']:
            labels = [{'id': image.id, 'caption': image.alt_text} for image in prepared['input_images']]
            label_context = references.compact(labels) if references is not None else labels
            prepared['messages'].append({'role': 'system', 'content':
                'Attached source images, in attachment order (source data): ' + json.dumps(label_context)})
    logger.info('inference.context_prepared', space_id=str(context.space_id), tools=tool_names,
                passages=len(retrieved.passages), source_links=len(retrieved.links),
                images=len(retrieved.images), cards=len(entities),
                compact_references=len(references.destinations) if references else 0,
                prompt_version='common-v4-asset-refs')
    return prepared
