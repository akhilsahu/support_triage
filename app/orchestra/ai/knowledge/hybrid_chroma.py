"""Semantic retrieval with bounded full-query term support, without SDK patches."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import re
from threading import local

from agno.vectordb.chroma import ChromaDb
import structlog

from app.orchestra.ai.config import get_retrieval_config

logger = structlog.get_logger()
_WORDS = re.compile(r"\w+(?:[-./]\w+)*", re.UNICODE)
_STOP_WORDS = frozenset(
    "a an the is are was were be been do does did can could would should "
    "i me my we our you your it its this that these those what which who "
    "where when why how please tell about of for to in on at and or with".split()
)
_QUERY_CONTEXT = local()


class HybridChromaDb(ChromaDb):
    """Keep Agno's search/reranking API; replace its first-word hybrid branch."""

    def last_query_embedding(self, query):
        # Read by the caller on the same search worker; never share query state across requests.
        if getattr(_QUERY_CONTEXT, 'owner', None) == id(self) and getattr(_QUERY_CONTEXT, 'query', None) == query:
            return getattr(_QUERY_CONTEXT, 'embedding', None)
        return None

    def search(self, query, limit=5, filters=None):
        _QUERY_CONTEXT.query = None
        _QUERY_CONTEXT.embedding = None
        # Agno silently drops unsupported list filters. Never broaden scope.
        if filters is not None and not isinstance(filters, dict):
            raise ValueError("Chroma retrieval requires dictionary scope filters")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Retrieval limit must be a positive integer")
        if not isinstance(query, str) or not query.strip():
            return []
        ranked = super().search(query, limit, filters)
        # Broad OR matches and a reranker can both miss the one named provision.
        # Reserve at most one slot when an emphasized term is absent after reranking.
        embedding = self.last_query_embedding(query)
        if not ranked or embedding is None or not filters:
            return ranked
        ranked = self._recover_table_rows(query, ranked, embedding, filters)
        ranked = self._recover_scan_rows(query, ranked, embedding, filters)
        ranked = self._recover_requested_condition(query, ranked, embedding, filters)
        counts = Counter(w.casefold() for w in _WORDS.findall(query)
                         if len(w) >= 3 and w.casefold() not in _STOP_WORDS)
        repeated = [word for word, count in counts.most_common() if count > 1]
        if not repeated:
            return ranked
        visible = {w.casefold() for doc in ranked for w in _WORDS.findall(doc.content or '')}
        missing = next((word for word in repeated if not {word, word + 's'} & visible), None)
        if not missing:
            return ranked
        variants = dict.fromkeys((missing, missing.title(), missing.upper()))
        try:
            where = self._convert_filters(filters)
            if not where:
                return ranked
            result = self._collection.query(
                query_embeddings=[embedding], n_results=min(limit, get_retrieval_config()['max_candidates']),
                where=where,
                where_document={'$or': [{'$contains': v} for v in variants]} if len(variants) > 1 else {'$contains': missing},
                include=['documents', 'metadatas', 'distances'],
            )
            hits = []
            topic = {missing, missing + 's'}
            for doc in self._build_search_results(result):
                words = {w.casefold() for w in _WORDS.findall(doc.content or '')}
                if not topic & words:
                    continue
                # A titled provision is stronger evidence than an incidental use
                # of its name. Keep semantic ordering when heading support ties.
                heading_score = 0
                for line in doc.content.splitlines():
                    if line.rstrip().endswith(':') and len(line) <= 100:
                        heading = {w.casefold() for w in _WORDS.findall(line)}
                        if topic & heading:
                            heading_score = max(heading_score, len(heading & counts.keys()))
                hits.append((heading_score, doc))
            if hits:
                recovered = max(hits, key=lambda hit: hit[0])[1]
                logger.info('knowledge.hybrid.term_recovered', candidate_count=len(ranked))
                return [recovered, *ranked][:len(ranked)]
        except Exception as error:
            logger.warning('knowledge.hybrid.term_lookup_failed', error_type=type(error).__name__)
        return ranked

    def _recover_scan_rows(self, query, ranked, embedding, filters):
        """Keep literal grid rows available when the reranker favors the page description."""
        def row_keys(doc):
            for line in (doc.content or '').splitlines():
                if line.startswith('|') and line.count('|') >= 3:
                    first = line.split('|', 2)[1].rsplit(': ', 1)[-1]
                    key = ' '.join(re.findall(r'\w+', first.casefold()))
                    if len(key) >= 3:
                        yield key

        question = ' ' + ' '.join(re.findall(r'\w+', query.casefold())) + ' '
        requested = {}
        retained = {}
        for doc in ranked:
            meta = doc.meta_data or {}
            origin = meta.get('pdf_transcription')
            scope = meta.get('doc_id'), meta.get('page')
            if origin not in ('grid_ocr', 'page_vision') or not scope[0] or type(scope[1]) is not int:
                continue
            keys = {k for k in row_keys(doc) if f' {k} ' in question}
            if keys:
                groups = retained if origin == 'grid_ocr' else requested
                groups.setdefault(scope, set()).update(keys)
        for scope, keys in requested.items():
            missing = keys - retained.get(scope, set())
            if not missing:
                continue
            try:
                where = self._convert_filters(filters)
                if not where:
                    return ranked
                result = self._collection.query(
                    query_embeddings=[embedding], n_results=get_retrieval_config()['max_candidates'],
                    where={'$and': [where, {'doc_id': scope[0]}, {'page': scope[1]},
                                    {'pdf_transcription': 'grid_ocr'}]},
                    include=['documents', 'metadatas', 'distances'],
                )
                candidates = self._build_search_results(result)
                best = max(candidates, key=lambda d: len(missing.intersection(row_keys(d))), default=None)
                if best and missing.intersection(row_keys(best)):
                    ranked = [best, *ranked[:-1]]
            except Exception as error:
                logger.warning('knowledge.hybrid.scan_lookup_failed', error_type=type(error).__name__)
            break  # One supplementary lookup per search.
        # An overview can outrank the table entirely. Search physical rows only
        # inside the already ranked document, with both a row key and header
        # vocabulary required before changing the visible order.
        leaders = ranked[:3]
        scopes = {(d.meta_data or {}).get('doc_id') for d in leaders}
        terms = set(question.split()) - _STOP_WORDS
        if (len(scopes) != 1 or None in scopes or not any(
                (d.meta_data or {}).get('pdf_transcription') == 'page_vision' for d in leaders)
                or not terms.intersection({'row', 'rows', 'table', 'column', 'columns'})):
            return ranked
        where = self._convert_filters(filters)
        if not where:
            return ranked
        try:
            doc_id = next(iter(scopes))
            result = self._collection.query(query_embeddings=[embedding],
                n_results=get_retrieval_config()['max_candidates'],
                where={'$and': [where, {'doc_id': doc_id}, {'pdf_transcription': 'grid_ocr'}]},
                include=['documents', 'metadatas', 'distances'])
            hits = {}
            for doc in self._build_search_results(result):
                for row in (doc.content or '').splitlines():
                    if not row.startswith('|'):
                        continue
                    cells = [c.strip().partition(': ') for c in row.strip('|').split('|')]
                    stub = cells[0][-1].casefold()
                    if not stub or not all(sep for _, sep, _ in cells):
                        continue
                    key_matches = f' {stub} ' in question or (stub.isalpha() and len(stub) >= 4
                                  and any(word.startswith(stub) for word in terms))
                    headers = set(re.findall(r'\w+', ' '.join(c[0] for c in cells).casefold())) - _STOP_WORDS
                    coverage = len(headers & terms)
                    if key_matches and coverage >= 2:
                        priority = (stub.isalpha(), coverage)
                        if stub not in hits or priority > hits[stub][0]:
                            hits[stub] = priority, doc
            recovered = []
            for _, doc in sorted(hits.values(), key=lambda hit: hit[0], reverse=True):
                if all(other.id != doc.id for other in recovered):
                    recovered.append(doc)
            if recovered:
                chosen = recovered[:2]
                ids = {doc.id for doc in chosen}
                return (chosen + [doc for doc in ranked if doc.id not in ids])[:len(ranked)]
        except Exception as error:
            logger.warning('knowledge.hybrid.scan_header_lookup_failed', error_type=type(error).__name__)
        return ranked

    def _recover_requested_condition(self, query, ranked, embedding, filters):
        """Find the clause for a requested measured limit or combination in the scoped document."""
        doc_ids = {(doc.meta_data or {}).get('doc_id') for doc in ranked[:3]}
        if len(doc_ids) != 1 or None in doc_ids:
            return ranked
        doc_id = next(iter(doc_ids))
        terms = []
        unit = re.search(r'\b\d+(?:[.,]\d+)?[-‐‑]([a-z]{2,})\b', query, re.I)
        pair = re.search(r'\b(?:mix|combine|combining|mixing|combination of)\s+([\w-]+)\s+(?:and|with|or)\s+([\w-]+)', query, re.I)
        if unit:
            terms = [unit[1].casefold()]
        elif pair:
            terms = [term.casefold() for term in pair.groups()]
        if not terms or any(term in _STOP_WORDS for term in terms):
            return ranked

        def supported(doc):
            if (doc.meta_data or {}).get('doc_id') != doc_id:
                return False
            for part in re.split(r'[.!?]\s+|\n\s*\n', doc.content or ''):
                words = set(re.findall(r'\w+', part.casefold()))
                if not all({term, term + 's'} & words for term in terms):
                    continue
                if unit and re.search(r'\d', part):
                    return True
                if pair and re.search(r'\b(?:must|shall|required|permitted|allowed|may not|cannot|prohibited)\b', part, re.I):
                    return True
            return False

        for index, doc in enumerate(ranked):
            if supported(doc):
                # The response pack may expose fewer hits than the reranker.
                return ranked if index < 3 else [doc, *ranked[:index], *ranked[index+1:]]
        try:
            scope = self._convert_filters(filters)
            if not scope:
                return ranked
            clauses = [{'$or': [{'$contains': v} for v in (term, term.title(), term.upper())]} for term in terms]
            result = self._collection.query(
                query_embeddings=[embedding], n_results=get_retrieval_config()['max_candidates'],
                where={'$and': [scope, {'doc_id': doc_id}]},
                where_document=clauses[0] if len(clauses) == 1 else {'$and': clauses},
                include=['documents', 'metadatas', 'distances'],
            )
            match = next((doc for doc in self._build_search_results(result) if supported(doc)), None)
            if match:
                logger.info('knowledge.hybrid.condition_recovered', term_count=len(terms))
                return [match, *ranked[:-1]]
        except Exception as error:
            logger.warning('knowledge.hybrid.condition_lookup_failed', error_type=type(error).__name__)
        return ranked

    def _recover_table_rows(self, query, ranked, embedding, filters):
        """Resolve a named first-column key within an already retrieved table."""
        requests = {}
        for doc in ranked:
            meta = doc.meta_data or {}
            header = re.search(r'^(\|[^\n]+\|)\s*\n\|[-: |]+\|', doc.content or '', re.M)
            if not header or not meta.get('doc_id'):
                continue
            column = header[1].split('|')[1].strip().casefold()
            if not column or len(column) > 80:
                continue
            for key in re.findall(r'\b' + re.escape(column) + r'\s+([\w.-]+)', query, flags=re.I):
                if not any(ch.isdigit() for ch in key):
                    continue
                requests[(meta['doc_id'], meta.get('page'), header[1], key.rstrip('.'))] = None
        for (doc_id, page, header, key) in list(requests)[:2]:
            marker = f'| {key} |'.casefold()
            def matches(doc):
                meta = doc.meta_data or {}
                lines = (doc.content or '').splitlines()
                return (meta.get('doc_id') == doc_id and meta.get('page') == page and header in lines
                        and any(line.casefold().startswith(marker) for line in lines))
            if any(matches(doc) for doc in ranked):
                continue
            try:
                scope = self._convert_filters(filters)
                if not scope:
                    break
                conditions = [scope, {'doc_id': doc_id}]
                if type(page) is int:
                    conditions.append({'page': page})
                variants = list(dict.fromkeys(f'| {v} |' for v in (key, key.lower(), key.upper())))
                row_filter = ({'$or': [{'$contains': v} for v in variants]} if len(variants) > 1
                              else {'$contains': variants[0]})
                result = self._collection.query(
                    query_embeddings=[embedding], n_results=min(len(ranked), get_retrieval_config()['max_candidates']),
                    where={'$and': conditions}, where_document=row_filter,
                    include=['documents', 'metadatas', 'distances'],
                )
                hit = next((d for d in self._build_search_results(result) if matches(d)), None)
                if hit is not None:
                    ranked = [hit, *ranked[:-1]]
            except Exception as error:
                logger.warning('knowledge.hybrid.table_lookup_failed', error_type=type(error).__name__)
        return ranked

    def _hybrid_search(self, query, limit=5, filters=None):
        cfg = get_retrieval_config()
        fetch_k = min(limit * 3, cfg['max_candidates'])
        # Semantic search always embeds the entire question, including words
        # omitted from the supplementary lexical branch. One provider call.
        embedding = self.embedder.get_embedding(query)
        if embedding is None or len(embedding) == 0:
            raise RuntimeError("Configured query embedding is unavailable")
        _QUERY_CONTEXT.owner = id(self)
        _QUERY_CONTEXT.query = query
        _QUERY_CONTEXT.embedding = embedding
        if self._collection is None:
            self._collection = self.client.get_collection(name=self.collection_name)
        where = self._convert_filters(filters) if filters else None

        terms = {}
        for word in _WORDS.findall(query):
            key = word.casefold()
            if key not in _STOP_WORDS:
                terms.setdefault(key, word)
            if len(terms) >= cfg['max_terms']:
                break

        def retrieve(document_filter=None):
            args = dict(
                query_embeddings=[embedding], n_results=fetch_k, where=where,
                include=['documents', 'metadatas', 'distances'],
            )
            if document_filter is not None:
                args['where_document'] = document_filter
            return self._build_search_results(self._collection.query(**args))

        # Chroma contains is case-sensitive. Common variants improve exact-name
        # recall; semantic retrieval remains independent of every term filter.
        variants = list(dict.fromkeys(
            variant for word in terms.values()
            for variant in (word, word.lower(), word.upper(), word.title())
        ))
        clauses = [{'$contains': word} for word in variants]
        if not clauses:
            return retrieve()[:limit]
        document_filter = clauses[0] if len(clauses) == 1 else {'$or': clauses}
        with ThreadPoolExecutor(max_workers=2) as executor:
            dense_future = executor.submit(retrieve)
            lexical_future = executor.submit(retrieve, document_filter)
            # Dense failures propagate; a failed lexical supplement can still
            # return genuine semantic evidence without widening authorization.
            dense = dense_future.result()
            try:
                lexical = lexical_future.result()
            except Exception as error:
                logger.warning('knowledge.hybrid.lexical_failed', error_type=type(error).__name__)
                lexical = []

        def overlap(doc):
            words = {word.casefold() for word in _WORDS.findall(doc.content or '')}
            return len(terms.keys() & words)

        # Candidates in both branches were selected by vector similarity.
        # Stable sort keeps semantic order when lexical coverage is tied.
        lexical = sorted((doc for doc in lexical if overlap(doc)), key=overlap, reverse=True)
        documents, scores = {}, {}
        for ranking in (dense, lexical):
            seen = set()
            for rank, doc in enumerate(ranking, 1):
                if not doc.id or doc.id in seen:
                    continue
                seen.add(doc.id)
                documents.setdefault(doc.id, doc)
                scores[doc.id] = scores.get(doc.id, 0.0) + 1.0 / (self.hybrid_rrf_k + rank)
        ordered = sorted(scores, key=scores.get, reverse=True)[:limit]
        for doc_id in ordered:
            doc = documents[doc_id]
            doc.meta_data = {**(doc.meta_data or {}), 'rrf_score': scores[doc_id]}
        return [documents[doc_id] for doc_id in ordered]

    def _keyword_search(self, query, limit=5, filters=None):
        # Do not reintroduce the SDK first-word implementation for callers that
        # switch search_type; semantic matching remains available in that mode.
        return self._hybrid_search(query, limit, filters)
