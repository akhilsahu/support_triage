"""Request-local citation events and validated response tools from authorized evidence."""
import asyncio
import json
import re
import time
import structlog

from app.orchestra.ai.ui_render.entity_cards import SHOW_UI_CARD_TOOL, build_validated_ui_node
from app.orchestra.ai.ui_render.citations import passage_citations, requested_document_ids
from app.orchestra.ai.ui_render.calculations import calculation_result
from app.orchestra.ai.ui_render.document_evidence import VERIFY_DOCUMENT_TOOL, _amounts, complete_citations, verified_excerpts
from app.orchestra.ai.ui_render.source_images import SHOW_SOURCE_IMAGES_TOOL, image_manifest, matches_medium, validated_image_node
from app.orchestra.ai.knowledge.retrieval.retrieve_chunks import EXPAND_CHUNKS_TOOL, SEARCH_KNOWLEDGE_TOOL, passage_context

logger = structlog.get_logger()


def _scope_warning(question, events):
    """A shared noun alone does not establish membership in a restricted class."""
    snippets = [e['citation']['snippet'] for e in events]
    for text in snippets:
        match = re.search(r'\b([a-z]{3,}) ([a-z]{4,}?)s? (?:are|is) (?:excluded|exempt|prohibited|required)\b', text, re.I)
        if not match:
            continue
        modifier, noun = match.groups()
        for other in re.findall(r'\b([a-z]{3,}) ' + re.escape(noun) + r's?\b', question, re.I):
            if other.lower() == modifier.lower() or other.lower() in {'the', 'any', 'all', 'these', 'those'}:
                continue
            if any(re.search(r'\b' + re.escape(other + ' ' + noun) + r's?\b', s, re.I) for s in snippets):
                return (f'The question concerns "{other} {noun}", but the rule names "{modifier} {noun}". '
                        'Unless separate evidence explicitly connects them, status is unknown. '
                        'Answer conditionally and do not apply the rule categorically. ')
    return ''


def _comparison_gap(results, question, compute, passages):
    """Supply the gap when a comparison tool call only computes the two prices."""
    if len(results) != 2 or not re.search(
            r'\b(compare|comparison|difference|lower|higher|cheaper|more expensive|versus|vs)\b',
            question, re.I):
        return None
    shapes = set()
    for result in results:
        if result.get('value') is None:
            return None
        expr = ''.join(result['expression'].lower().split())
        # Require the same units and identical optional percentage operation.
        shape = re.sub(r'^price\(\d+(?:\.\d+)?,([a-z]+),\d+(?:\.\d+)?,([a-z]+)\)',
                       r'price(\1,\2)', expr)
        if shape == expr or not re.fullmatch(r'price\([a-z]+,[a-z]+\)(?:\*\d+(?:\.\d+)?(?:%|/100)?)?', shape):
            return None
        shapes.add(shape)
    if len(shapes) == 1 and len({currency for p in passages for currency, _ in _amounts(p['content'])}) == 1:
        expression = f"abs({results[0]['value']}-{results[1]['value']})"
        if len(expression) <= 120:
            return compute(expression)


def prepare_response_tools(available_entities, retrieved, *, expand, gallery_limit, search=None, physical_object=False,
                           format_passage=passage_context, references=None, load_images=None, question="", calculation_check=None):
    """Build UI/continuation callbacks; callers own authorization of the supplied evidence."""
    from agno.tools.function import Function
    tools = ([SHOW_UI_CARD_TOOL] if available_entities or search else []) + (
        [SHOW_SOURCE_IMAGES_TOOL] if retrieved.images or search else []
    )
    if retrieved.continuations or search:
        tools.append(EXPAND_CHUNKS_TOOL)
    if search:
        tools.append(SEARCH_KNOWLEDGE_TOOL)
    if retrieved.passages or search or retrieved.structured_facts or available_entities:
        tools.append(VERIFY_DOCUMENT_TOOL)
    cited_facts = set()
    passages = {}
    verified = []

    def citations(pack):
        if calculation_check is not None:
            calculation_check.observe(pack)
        # A follow-up search can replace the evidence pack. Retain the authorized
        # passages actually supplied during this turn until the answer is complete.
        for passage in pack.passages:
            meta = passage.get('meta') or {}
            key = (meta.get('doc_id'), meta.get('chunk_index'), passage['content'])
            passages.setdefault(key, passage)
        events = []
        scoped = requested_document_ids(passages.values(), question) if pack.structured_facts else None
        allowed_items = {p['meta'].get('_source_item_id') for p in passages.values()
                         if scoped is not None and p['meta'].get('doc_id') in scoped}
        if pack.passages:
            return events  # Document citations are selected after the answer is available.
        for fact in pack.structured_facts:
            if scoped is not None and (not fact.get('source_item_id') or fact['source_item_id'] not in allowed_items):
                continue
            key = json.dumps(fact, sort_keys=True, default=str)
            if key in cited_facts:
                continue
            identifier = f'fact_{len(cited_facts)}'
            cited_facts.add(key)
            events.append({'type': 'citation.add', 'citation': {
                'id': identifier, 'label': fact['subject'], 'snippet': fact['value'],
            }})
        return events

    initial_events = citations(retrieved)
    initial_passages = tuple(retrieved.passages)
    pending_events, nodes = ([], set())
    displayed_images = set()
    attached_ids = set()
    expansion_used = False
    search_used = False
    retrieval_lock = asyncio.Lock()

    def add_node(node):
        if not node:
            return {"status": "rejected"}
        key = json.dumps(node, sort_keys=True)
        if key not in nodes:
            nodes.add(key)
            displayed_images.update(node.get("imageIds", []))
            pending_events.append({"type": "ui.add", "node": node})
        return {"status": "displayed"}

    async def show_ui_card(card_type: str, entity_ids: list[str]):
        return add_node(build_validated_ui_node(card_type, entity_ids, available_entities))

    async def verify_document_answer(anchors: list[str], calculations: list[str]):
        if (not isinstance(anchors, list) or len(anchors) > 10 or
                any(not isinstance(s, str) or not 1 <= len(s) <= 500 for s in anchors) or
                not isinstance(calculations, list) or len(calculations) > 8 or
                any(not isinstance(s, str) or len(s) > 120 for s in calculations)):
            return {'status': 'invalid_arguments'}
        # A follow-up calculation must not erase already verified citations.
        events, missing = verified_excerpts(passages.values(), question, anchors) if anchors else ([], [])
        compute = calculation_check.calculate if calculation_check is not None else calculation_result
        results = [compute(expr) for expr in calculations]
        gap = _comparison_gap(results, question, compute, passages.values())
        if gap is not None and gap['value'] is not None:
            results.append(gap)
        if calculation_check is not None:
            calculation_check.results.extend(results)
        if anchors:
            verified[:] = events
        logger.info('ui.document_evidence_checked', quotes=len(events), unmatched=len(missing),
                    calculations=len(results), invalid_calculations=sum(r['value'] is None for r in results))
        invalid = any(r['value'] is None for r in results)
        guidance = ('Invalid expression or incompatible units. Correct null results before answering. ' if invalid else '')
        scope = _scope_warning(question, events)
        guidance += scope
        return {'status': 'partial' if missing or invalid or scope else 'verified',
                'evidence': [{'source': e['citation']['label'], 'quote': e['citation']['snippet']} for e in events],
                'unmatched': missing,
                'calculations': results, 'instruction': guidance + 'Arithmetic checks expressions only. Confirm operands and units against sources or explicit assumptions. Use the calculated values. Omit intermediate amounts unless computed. Preserve the exact scope of conditions. For unmatched claims, retry with a distinctive shorter exact phrase or search for missing evidence. Include all final anchors together.'}

    async def show_source_images(image_ids: list[str], requested_medium: str = "any"):
        if requested_medium not in ('any', 'photograph', 'illustration'):
            return {'status': 'invalid_medium'}
        if physical_object:
            requested_medium = 'photograph'
        if references is not None and isinstance(image_ids, list):
            image_ids = [references.image_id(identifier) for identifier in image_ids]
        node = validated_image_node(image_ids, retrieved.images, max_images=gallery_limit)
        if node and requested_medium != 'any':
            for image in retrieved.images:
                if image['id'] not in node['imageIds']:
                    continue
                if matches_medium(image, requested_medium, attached_ids):
                    continue
                logger.info('ui.image_medium_unverified', requested=requested_medium)
                return {'status': 'unverified_medium', 'instruction':
                        'The selected asset does not establish the requested medium. Choose a matching asset or explain the limitation.'}
        return add_node(node)

    async def expand_chunk_context(continuation_ids: list[str]):
        nonlocal expansion_used
        # Both retrieval tools share the request's DB session; serialize their reads.
        async with retrieval_lock:
            if expansion_used:
                return {"status": "expansion_closed", "passages": [], "expansion_closed": True}
            expansion_used = True
            try:
                result = await expand(continuation_ids)
            except Exception as error:
                logger.warning("ui.expansion_failed", error_type=type(error).__name__)
                return {"status": "retrieval_failed", "passages": [], "expansion_closed": True}
            for passage in result["passages"]:
                retrieved.passages.append(passage)
            pending_events.extend(citations(retrieved))
            return {**result, "passages": [json.loads(format_passage(p)) for p in result["passages"]]}

    async def search_space_knowledge(query: str):
        nonlocal search_used
        if not isinstance(query, str) or not query.strip() or len(query) > 1000:
            return {'status': 'invalid_query'}
        async with retrieval_lock:
            if search_used:
                return {'status': 'search_closed'}
            search_used = True
            started = time.monotonic()
            try:
                result, entities = await search(query)
            except Exception as error:
                logger.warning('knowledge.followup_search_unavailable', error_type=type(error).__name__)
                return {'status': 'unavailable', 'instruction': 'Continue using the authorized evidence already available. Explain uncertainty for details you cannot verify.'}
            finally:
                logger.info('knowledge.followup_search_duration', elapsed_ms=round((time.monotonic() - started) * 1000))
            available_entities[:] = entities
            verified.clear()
            # Keep shared list identities so streaming/image tools see refreshed evidence.
            for field in ('structured_facts', 'passages', 'images', 'links', 'continuations'):
                getattr(retrieved, field)[:] = getattr(result, field)
            retrieved.retrieval_status = result.retrieval_status
            retrieved.record_ranking_status = result.record_ranking_status
            retrieved.sufficiency = result.sufficiency
            retrieved.query_embedding = result.query_embedding
            if expansion_used:
                retrieved.continuations.clear()
                for passage in retrieved.passages:
                    passage['continuation'] = {'status': 'expansion_closed', 'previous': None, 'next': None}
            pending_events.extend(citations(retrieved))
            payload = {
                'status': retrieved.retrieval_status,
                'facts': retrieved.structured_facts,
                'passages': [json.loads(format_passage(p)) for p in retrieved.passages],
                'links': retrieved.links,
                'entities': available_entities,
                'images': image_manifest(retrieved.images, references),
                'instruction': 'Answer using supporting authorized evidence. If a requested detail is unsupported, explain what you cannot verify and offer a useful next step.',
            }
            payload = references.compact(payload) if references is not None else payload
            if load_images is not None:
                from agno.tools.function import ToolResult
                media = await load_images(retrieved.images)
                if media:
                    identifiers = [image.id for image in media]
                    attached_ids.update(identifiers)
                    payload['attached_image_ids'] = references.compact(identifiers) if references is not None else identifiers
                    return ToolResult(content=json.dumps(payload), images=media)
            return payload

    handlers = {
        "show_ui_card": show_ui_card,
        "show_source_images": show_source_images,
        "expand_chunk_context": expand_chunk_context,
        "search_space_knowledge": search_space_knowledge,
        "verify_document_answer": verify_document_answer,
    }
    functions = [
        Function(
            **tool["function"],
            entrypoint=handlers[tool["function"]["name"]],
            skip_entrypoint_processing=True,
        )
        for tool in tools
    ]

    def reset_buffer_on_event(kind, value):
        return kind == "tool.start" and getattr(value, "tool_name", None) in ('expand_chunk_context', 'search_space_knowledge')

    def finish_citations(answer):
        selected = verified or passage_citations(passages.values(), answer, question=question)
        events = complete_citations(passages.values(), question, answer, selected,
                                    calculation_check.results if calculation_check is not None else ())
        if re.search(r'\b(?:cite|citations?|pages?|sections?)\b', question, re.I):
            from .citations import _citation_target
            seen = {' '.join(e['citation'].get('snippet', '').split()) for e in events}
            for passage in retrieved.passages:
                if not passage.get('requested_provision'):
                    continue
                snippet = ' '.join(passage['content'].split())
                if snippet in seen:
                    continue
                seen.add(snippet)
                label, url = _citation_target(passage, passage['content'])
                events.append({'type': 'citation.add', 'citation': {
                    'id': f'provision_{len(events)}', 'label': label, 'snippet': snippet,
                    **({'sourceUrl': url} if url else {}),
                }})
        # A verified tool result can omit a later quotation from the final answer.
        # Add it only when the words and the stated page match a retrieved source.
        from .citations import _citation_target, _pdf_page
        mentioned_pages = {int(n) for n in re.findall(r"\bpage\s+(\d+)\b", answer, re.I)}
        for excerpt in re.findall(r'["“]([^"“”\n]{16,600})["”]', answer)[:8]:
            excerpt = " ".join(excerpt.split())
            matches = {}
            for passage in passages.values():
                meta = passage["meta"]
                if not meta.get("_pdf_citation"):
                    continue
                source = " ".join((meta.get("source_text") or passage["content"]).split())
                if excerpt.casefold() not in source.casefold() or _pdf_page(meta, excerpt) not in mentioned_pages:
                    continue
                label, url = _citation_target(passage, excerpt)
                if url:
                    matches[url] = label
            if len(matches) == 1:
                url, label = next(iter(matches.items()))
                if not any(e["citation"].get("sourceUrl") == url and excerpt.casefold() in
                           e["citation"].get("snippet", "").casefold() for e in events):
                    events.append({"type": "citation.add", "citation": {"id": f"quote_{len(events)}",
                                   "sourceUrl": url, "label": label, "snippet": excerpt}})
        for p in (*initial_passages, *retrieved.passages):
            from .citations import _citation_target
            for quote in p.get('section_quotes', []):
                tokens = set(re.findall(r"[^\W_]{3,}", quote['name'].casefold()))
                if quote['kind'] == 'conditions':
                    matches = len(tokens.intersection(re.findall(r"[^\W_]{3,}", answer.casefold()))) >= 2
                else:
                    matches = quote['name'].casefold() in answer.casefold()
                if not matches:
                    continue
                excerpt = quote['text']
                label, url = _citation_target(p, excerpt)
                if url and not any(e['citation'].get('snippet') == ' '.join(excerpt.split()) for e in events):
                    events.append({'type': 'citation.add', 'citation': {
                        'id': f'section_{len(events)}', 'label': label, 'sourceUrl': url,
                        'snippet': ' '.join(excerpt.split())}})
            subject = p.get('subject_evidence')
            if not subject or subject['name'].casefold() not in answer.casefold():
                continue
            from .citations import _citation_target
            excerpt = subject['excerpt']
            label, url = _citation_target(p, excerpt)
            if url and not any(e['citation'].get('snippet') == excerpt for e in events):
                events.append({'type': 'citation.add', 'citation': {
                    'id': 'document_subject', 'label': label, 'sourceUrl': url, 'snippet': excerpt}})
        for event in events:
            citation = event['citation']
            row = citation.get('snippet', '')
            if row.startswith('|') and row.endswith('|'):
                # A PDF table's spanning header is carried in brackets for retrieval.
                # Keep the printed cells in order; inferred context is not part of the quote.
                cells = [cell.strip() for cell in row.strip('|').split('|') if cell.strip()]
                if cells:
                    heading = re.match(r'^\[([^\]]+)\] (.+)$', cells[0])
                    if heading:
                        cells[0] = heading[2]
                    citation['snippet'] = ' | '.join(cells)
        return events

    return dict(
        tools=functions, initial_events=initial_events, images=retrieved.images,
        finish_citations=finish_citations,
        attached_ids=attached_ids,
        gallery_limit=gallery_limit, pending_events=pending_events, nodes=nodes,
        displayed_images=displayed_images, add_node=add_node,
        deferred=lambda: bool(retrieved.continuations), reset_buffer_on_event=reset_buffer_on_event,
        references=references, physical_object=physical_object,
    )
