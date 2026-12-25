"""Select short excerpts from the passages retrieved for this reply."""
import calendar
import json
import math
import re
from collections import Counter
from urllib.parse import urldefrag

from app.orchestra.ai.knowledge.retrieval.images_retrieval import safe_image_url


_LINK = re.compile(r'\[([^\]\n]*)\]\((?:<[^<>\n]+>|(?:[^()\s]|\([^()\s]*\))+)\)')
_SOURCE_PAREN = re.compile(r'\(\s*' + _LINK.pattern + r'\s*\)')
_FOOTNOTE = re.compile(r'\[\[\s*\d+\s*\]\]\(#[^\s)]*\)')
_WORD = re.compile(r'\d+(?:[.,]\d+)*|[^\W\d_]+', re.UNICODE)
_COMMON = set('a an and are as at be been being but by can did do does for from had has have how if in into is it its not of on or so than that the their them then there these they this those to was were what when whether which while who with would'.split())


def _words(text):
    return {word.replace(',', '') for word in _WORD.findall(text.casefold())
            if word not in _COMMON}


# Match compound record keys intact; splitting "03-11" lets unrelated rows share a key.
_RECORD_ID = re.compile(r"(?<!\w)(?:[a-z]+[-_]\d+[a-z\d_-]*|\d+(?:[-_]\d+)+|[a-z]+\d+[a-z\d]*)(?!\w)", re.I)
_SENTENCE = re.compile(r'(?<!\b[A-Za-z]\.)(?<=[.!?。！？])\s+')
_QUALIFIER = re.compile(r'^(?:if|unless|except(?:ion)?|provided that|only if|only after|do not|must not|until)\b', re.I)
_QUOTE_LIMIT = 320
_SOURCE_LABEL = re.compile(r'^(?:cited guide|supporting page|references?|sources?|citations?)\s*:', re.I)

# A statement about what a document does not establish has no positive source quotation.
_ABSENCE = re.compile(
    r"\b(?:guide|documents?|source|notes?|policy|manual)\s+(?:doesn't|doesn’t|does not|do not|don't|don’t)\s+"
    r"(?:document|give|mention|specify|say|establish|identify|state)\b", re.I)
_CLOCK = re.compile(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)')
_NUMBER_WORDS = {word: value for value, word in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen '
    'sixteen seventeen eighteen nineteen twenty'.split()
)}
_OFFSET = re.compile(r'(?<![\w-])(\d{1,4}|' + '|'.join(_NUMBER_WORDS) + r')\s+(minutes?|hours?)\s+(before|after)\b', re.I)


def _derived_clock(excerpt):
    clocks, offsets = _CLOCK.findall(excerpt), _OFFSET.findall(excerpt.casefold())
    if len(clocks) != 1 or len(offsets) != 1:
        return None
    hour, minute = map(int, clocks[0])
    number, unit, direction = offsets[0]
    amount = int(number) if number.isdigit() else _NUMBER_WORDS[number]
    delta = amount * (60 if unit.startswith('hour') else 1)
    value = (60 * hour + minute + (delta if direction == 'after' else -delta)) % 1440
    return f'{value // 60:02}:{value % 60:02}'


def _phrases(text):
    words = re.findall(r"[^\W\d_]+", text.casefold())
    return {(a, b) for a, b in zip(words, words[1:]) if a not in _COMMON and b not in _COMMON}


def _claims(answer):
    plain = _LINK.sub(r'\1', _SOURCE_PAREN.sub('', answer)).replace('**', '')
    for line in plain.splitlines():
        line = line.strip().lstrip('-* ').strip()
        if not line or _SOURCE_LABEL.match(line):
            continue
        keys = set(_RECORD_ID.findall(line.casefold()))
        # In a list, the row label also governs subsequent location and quantity sentences.
        if len(keys) == 1:
            yield line, keys
        else:
            for sentence in _SENTENCE.split(line):
                if sentence.endswith(':') and sentence.lower().startswith(('for ', 'in ', 'from ', 'according to ', 'under ')):
                    continue
                if _ABSENCE.search(sentence):
                    for clause in re.split(r';|,?\s+but\s+|,\s+however\s+', sentence, flags=re.I):
                        if not _ABSENCE.search(clause) and clause.strip():
                            yield clause, set(_RECORD_ID.findall(clause.casefold()))
                    continue
                ids = set(_RECORD_ID.findall(sentence.casefold()))
                for key in sorted(ids):
                    yield sentence, {key}
                if not ids:
                    yield sentence, set()


_ASSIGNMENT = re.compile(r'^[\w][\w ()/.-]{0,75}\s*(?<![<>=!])=(?!=)\s*\S')
_MATH_CONTINUATION = re.compile(r'(?:[=+*/×÷−(\[-]|\b(?:x|of|and|or|minus|plus|times))$', re.I)


def _citation_lines(content):
    """Separate a displayed equation from the prose that follows it."""
    equation = ''
    lines = content.splitlines()
    for index, line in enumerate(lines):
        value = line.strip()
        if equation and value:
            continued = (bool(_MATH_CONTINUATION.search(equation)) or
                         equation.count('(') > equation.count(')') or
                         value.startswith(('+', '-', '−', '*', '/', '×', '÷', ')')))
            # Capitalized operands can also wrap. Break only at a prose line,
            # never in a row or before an explicit equation continuation.
            following = lines[index + 1].strip() if index + 1 < len(lines) else ''
            heading = (len(value.split()) <= 5 and value.istitle() and
                       following[:1].isupper() and len(following.split()) > 5)
            prose = re.search(r'\b[a-z]{2,}\b', value) and re.search(r'[,;.!?]', value)
            if not continued and value[0].isupper() and (heading or prose):
                yield ''
                equation = ''
        yield line
        if not value or value.startswith('|') or value.endswith(('.', ':', '!', '?')):
            equation = ''
        elif _ASSIGNMENT.match(value):
            equation = value
        elif equation:
            equation += ' ' + value


def _excerpts(content):
    text = _LINK.sub(r'\1', _FOOTNOTE.sub('', _print_text(content)))
    # A physical newline may be a PDF soft wrap. Do not join across blank lines,
    # table rows or record keys, even when the following record starts lowercase.
    blocks = []
    lines = list(_citation_lines(text))
    for index, line in enumerate(lines):
        line = ' '.join(line.split())
        if (line.startswith('|') and index + 1 < len(lines) and
                re.fullmatch(r'\|[\s:|-]+\|', lines[index + 1].strip())):
            continue  # Column names alone cannot support a value or decision.
        previous = blocks[-1] if blocks else ''
        if (previous and line and '|' not in previous and '|' not in line
                and not _RECORD_ID.search(previous) and not _RECORD_ID.search(line)
                and (previous.endswith((',', ';')) or
                     previous[-1].isalnum() and (line[0].islower() or
                         line[0].isdigit() and previous.endswith((' from', ' on', ' of', ' to')))
                     or _QUALIFIER.match(line) and previous.endswith(('.', '!', '?')))):
            blocks[-1] = previous + ' ' + line
        else:
            blocks.append(line)
    for block in filter(None, blocks):
        if len(block) <= _QUOTE_LIMIT or _RECORD_ID.search(block) or '|' in block:
            yield block
            continue
        # Keep a qualifying sentence beside its rule, even when that means
        # returning a page reference instead of truncating an oversized quote.
        unit = ''
        for sentence in _SENTENCE.split(block):
            if unit and not _QUALIFIER.match(sentence):
                yield unit
                unit = ''
            unit = (unit + ' ' + sentence).strip()
        if unit:
            yield unit


def _print_text(text):
    """Normalize a discretionary hyphen at a PDF line wrap, retaining printed hyphens."""
    return re.sub(r'(?<=\w)\u00ad\s*(?=\w)', '', text)


def _pdf_page(meta, snippet):
    """Use a page anchor only when the stored provenance identifies one page."""
    spans = meta.get('source_spans_json') or meta.get('source_spans') or []
    if isinstance(spans, str):
        try:
            spans = json.loads(spans)
        except ValueError:
            return None
    if not isinstance(spans, list) or any(not isinstance(span, dict) for span in spans):
        return None
    pages = {span.get('page') for span in spans if type(span.get('page')) is int}
    if len(pages) == 1 and all(span.get('page') in pages for span in spans):
        return next(iter(pages))
    if not spans and meta.get('page_end') == meta.get('page'):
        return meta.get('page')
    # Normal prose fragments are joined with two newlines. Validate the full
    # reconstruction before using a match in a multi-page chunk.
    source = meta.get('source_text')
    if not snippet or not isinstance(source, str) or meta.get('repeated_header'):
        return None
    cursor, matches = 0, set()
    for index, span in enumerate(spans):
        if index:
            if source[cursor:cursor + 2] != '\n\n':
                return None
            cursor += 2
        start, end = span.get('start'), span.get('end')
        if type(start) is not int or type(end) is not int or end <= start:
            return None
        block = source[cursor:cursor + end - start]
        if _print_text(snippet) in ' '.join(_print_text(block).split()):
            matches.add(span.get('page'))
        cursor += end - start
    return next(iter(matches)) if cursor == len(source) and len(matches) == 1 else None


def _citation_target(passage, snippet=None):
    meta = passage.get('meta') or {}
    locator = meta.get('source_locator') or meta.get('url')
    url = safe_image_url(locator)
    if (isinstance(locator, str) and locator.startswith('/api/v1/yullo/public/')
            and not re.search(r'[\s\\\x00-\x1f]', locator)):
        url = locator
    label = meta.get('title') or url or 'Document'
    if meta.get('_pdf_citation'):
        page = _pdf_page(meta, snippet)
        if type(page) is int and page > 0:
            label = f'{label}, page {page}'
            if url:
                url = f'{urldefrag(url).url}#page={page}'
    return label, url


_MONTH_NAMES = {name.lower() for name in (*calendar.month_name, *calendar.month_abbr) if name}
_SOURCE_MENTION = re.compile(
    r"\b(?:from|in|using|according to|and|versus|vs\.?|compared with|compared to)\s+(?:the|that|this)\s+"
    r"((?:[\w-]+\s+){0,6}?)(infographic|brochure|handbook|manual|article|pdf|guide|report)\b", re.I)
_SCHEDULE_MENTION = re.compile(
    r'\b(?:the|that|this)\s+(?:same\s+)?((?:[\w-]+\s+){1,5}?)'
    r'(?:price|pricing|rate)\s+(?:sheet|list|schedule|card)\b', re.I)
_SCHEDULE_TITLE = {'price', 'prices', 'pricing', 'rate', 'rates', 'tariff', 'tariffs'}


def requested_document_ids(passages, question):
    """Narrow explicit, unambiguous source references within the authorized turn."""
    if not question:
        return None
    passages = list(passages)
    by_doc = {}
    for passage in passages:
        meta = passage.get('meta') or {}
        identifier = meta.get('doc_id')
        if identifier:
            by_doc[identifier] = meta
    query = ' '.join(_WORD.findall(question.casefold()))
    named = set()
    for identifier, meta in by_doc.items():
        title = ' '.join(_WORD.findall(str(meta.get('title') or '').casefold()))
        locator = meta.get('source_locator')
        if (title and f' {title} ' in f' {query} '
                or isinstance(locator, str) and locator and locator in question):
            named.add(identifier)
    mentions = _SOURCE_MENTION.findall(question.casefold())
    schedules = [_words(descriptor) - {'same'}
                 for descriptor in _SCHEDULE_MENTION.findall(question.casefold())]
    schedules = [qualifier for qualifier in schedules if qualifier]
    for qualifier in schedules:
        for identifier, meta in by_doc.items():
            title = _words(str(meta.get('title') or ''))
            if qualifier <= title and title & _SCHEDULE_TITLE:
                named.add(identifier)
    for descriptor, kind in mentions:
        matches = set()
        for identifier, meta in by_doc.items():
            title = _words(str(meta.get('title') or ''))
            extension = str(meta.get('extension') or '').lower()
            if ((_words(descriptor) - {"uploaded", "attached", "provided"}) <= title and
                    (kind in title or kind == 'pdf' and meta.get('_pdf_citation')
                     or kind == 'article' and extension in ('.html', '.htm'))):
                matches.add(identifier)
        if not matches and descriptor.strip() and kind in ('guide', 'report', 'manual', 'handbook'):
            # A descriptive reference may use the subject instead of the filename.
            # Require every descriptor token plus corroborating question terms in
            # the same authorized document. Ambiguous references stay unresolved.
            topic = _words(descriptor)
            details = _words(question) - topic - {kind}
            candidates = set()
            for identifier, meta in by_doc.items():
                if not meta.get('_pdf_citation'):
                    continue
                body = set().union(*(_words(p['content']) for p in passages
                                     if p.get('meta', {}).get('doc_id') == identifier))
                identity = body | _words(str(meta.get('title') or ''))
                filename = str(meta.get('title') or '').rsplit('.', 1)[0]
                stem = _words(filename)
                # Dates are often descriptive additions to a filename. Keep
                # every non-date qualifier and require the entire named stem.
                dated_name = (len(stem) >= 2 and stem <= topic and any(w.isdigit() for w in stem)
                              and topic - identity <= _MONTH_NAMES)
                if topic and (topic <= identity or dated_name) and len(details & body) >= 3:
                    candidates.add(identifier)
            if len(candidates) == 1:
                matches = candidates
        named.update(matches)
    # An explicitly named but unavailable source must not borrow another source's quote.
    if not named and not mentions and not schedules:
        return None
    if re.search(r'\b(?:both sources|other (?:source|document))\b', question, re.I):
        return None
    return named


def _supporting_clauses(claim, best, candidates):
    target, excerpt = best
    if not re.search(r';|,\s*(?:including|which includes?)\s+|\s(?:but|while|whereas)\s', claim, re.I):
        return
    if excerpt.startswith('|'):
        subject = excerpt.strip('|').split('|', 1)[0].strip()
        alternatives = [key for key in candidates if key[0] == target
                        and key[1].startswith('|') and key[1].strip('|').split('|', 1)[0].strip() == subject]
        clauses = re.split(r';|,?\s+(?:but|while|whereas)\s+', claim, flags=re.I)
        if len(clauses) < 2:
            return
    else:
        # An example can establish that a named channel is covered by the quoted rule.
        clauses = re.split(r',\s*(?:including|which includes?)\s+', claim, maxsplit=1, flags=re.I)[1:]
        alternatives = [key for key in candidates if key[0] == target
                        and re.search(r'\b(?:refers to|includes?|such as|for example)\b', key[1], re.I)]
    for clause in clauses:
        missing = _words(clause) - _words(excerpt)
        if not missing:
            continue
        ranked = [(len(_words(claim) & candidates[key][0]), key) for key in alternatives
                  if missing & candidates[key][0] and len(_words(clause) & candidates[key][0]) >= (2 if excerpt.startswith('|') else 1)]
        if ranked:
            high = max(score for score, _ in ranked)
            winners = [key for score, key in ranked if score == high and score >= 2]
            if len(winners) == 1:
                yield winners[0]


_RANGE = re.compile(r'\b(\d+)\s*(?:[-–—]|to\s+|and\s+)(\d+)\s+(days?|months?|years?)\b', re.I)
_MEASURE = re.compile(r'\b(\d+)\s+(days?|months?|years?)\b', re.I)


_DEFINITION = re.compile(r'^([\w -]{2,70}?)\s+(?:refers? to|means?|is defined as|includes?)\b', re.I)
_EXAMPLES = re.compile(r'\b(?:such as|including|includes?|for example)\b', re.I)
_DURATION = re.compile(r'\b(\d+|' + '|'.join(_NUMBER_WORDS) + r')[ -](year|month|day)s?\b', re.I)
_MINIMUM = re.compile(r'\b(?:at least|minimum|no (?:less|fewer) than)\b', re.I)


def _durations(text):
    return {(int(n) if n.isdigit() else _NUMBER_WORDS[n], unit)
            for n, unit in _DURATION.findall(text.casefold())}


def _range_values(text):
    return {(a, b, unit.lower().rstrip('s')) for a, b, unit in _RANGE.findall(text)}


def passage_citations(passages, answer, limit=4, *, question=""):
    """Select evidence per claim from this turn's authorized passages."""
    passages = list(passages)
    requested = requested_document_ids(passages, question)
    if requested is not None:
        passages = [p for p in passages if (p.get("meta") or {}).get("doc_id") in requested]
    if limit <= 0:
        return []
    candidates = {}
    neighbors = {}
    definitions = {}
    source_docs = {}
    minimums = {}
    for passage in passages:
        units = []
        for excerpt in _excerpts(passage['content']):
            if (excerpt.startswith('[TABLE]') or excerpt.endswith(':') or
                    len(excerpt.split()) <= 5 and re.search(r'\b(?:from|under|between|of|for|with|to)\s*$', excerpt, re.I)):
                continue  # Index summaries and incomplete heading fragments are not quotations.
            target = _citation_target(passage, excerpt)
            key = (target, excerpt)
            units.append(key)
            if key not in candidates:
                words = _words(excerpt)
                if words:
                    candidates[key] = (words, set(_RECORD_ID.findall(excerpt.casefold())), _derived_clock(excerpt))
                    source_docs[key] = (passage.get('meta') or {}).get('doc_id') or target
                    definition = _DEFINITION.match(excerpt)
                    example = _EXAMPLES.search(excerpt, definition.end(1)) if definition else None
                    if example:
                        example_list = re.split(r'[();.!?]', excerpt[example.end():], maxsplit=1)[0]
                        definitions[key] = (_words(definition[1]), _words(example_list))
                    if _MINIMUM.search(excerpt):
                        minimums[key] = _durations(excerpt)
        unkeyed = tuple(k for k in units if k in candidates and not candidates[k][1])
        for key in units:
            if key in candidates and candidates[key][1]:
                neighbors.setdefault(key, []).append(unkeyed)

    counts = Counter(word for words, _, _ in candidates.values() for word in words)
    weights = {word: 1 + math.log(len(candidates) / count) for word, count in counts.items()}
    winners = {}
    visitor_terms = _words(question)
    answer_terms = _words(answer)
    for claim, required_ids in _claims(answer):
        terms = _words(claim)
        precise_value = len(terms) == 1 and any(
            w[0].isdigit() and ('.' in w or len(w) >= 3) for w in terms
        )
        best, best_score = None, 0
        time_premise, time_score = None, 0
        claim_times = {f'{int(h):02}:{m}' for h, m in _CLOCK.findall(claim)}
        ranges = _range_values(claim)
        amounts = _durations(claim)
        # A payment schedule that merely mentions 5 cannot prove a minimum of 5 years.
        bound_claim = amounts and (_MINIMUM.search(claim) or re.search(r'\b(?:alone|necessary|suffic\w*)\b', claim, re.I))
        bound_sources = {k for k, values in minimums.items() if amounts & values
                         and required_ids <= candidates[k][1]} if bound_claim else set()
        labeled_decision = re.fullmatch(r'([^:]{1,90}):\s*(yes|no)[.!]?', claim, re.I)
        duration = re.search(r'\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)[ -](year|month|day)s?\b', claim, re.I)
        for key, (words, identifiers, derived_time) in candidates.items():
            if (duration and re.match(r'^\d+[.)]\s', key[1]) and not key[1].endswith(('.', '!', '?'))
                    and not words & {duration[1].lower(), duration[1].lower() + 's'}):
                continue
            if bound_sources and key not in bound_sources:
                continue
            if labeled_decision:
                if (not key[1].startswith('|') or labeled_decision[2].lower() not in words
                        or not _words(labeled_decision[1]).issubset(words)):
                    continue
            if ranges and _range_values(key[1]) and not ranges.intersection(_range_values(key[1])):
                continue
            if not required_ids.issubset(identifiers):
                continue
            matched = terms & words
            if not matched:
                continue
            if not required_ids and not precise_value:
                if len(matched) < 2 or not any(word.isalpha() for word in matched):
                    continue
            overlap = sum(weights[word] for word in matched)
            if key in bound_sources:
                overlap += sum(weights.get(w, 1) for w in (answer_terms & words) - matched) * .5
            score = overlap / math.sqrt(len(words) * max(1, len(terms)))
            if derived_time in claim_times and sum(w.isalpha() for w in matched) >= 2 and score > time_score:
                time_premise, time_score = key, score
            if score > best_score:
                best, best_score = key, score
        if best is not None and (required_ids or precise_value or best_score >= 0.85):
            winners[best] = max(winners.get(best, 0), best_score)
            # A rule using a defined category and its example may need two separate quotes.
            for definition, (subject, examples) in definitions.items():
                if (source_docs[definition] == source_docs[best] and subject and subject <= candidates[best][0]
                        and (examples - candidates[best][0]) & visitor_terms & answer_terms):
                    winners.setdefault(definition, best_score)
            for supporting in _supporting_clauses(claim, best, candidates):
                winners.setdefault(supporting, best_score)
            measures = set(_MEASURE.findall(claim.casefold()))
            if len(measures) > 1:
                # A comparative rule needs evidence for each stated duration.
                for value in measures - set(_MEASURE.findall(best[1].casefold())):
                    others = [k for k, (w, _, _) in candidates.items() if k[0] == best[0]
                              and value in _MEASURE.findall(k[1].casefold()) and len(terms & w) >= 2]
                    if len(others) == 1:
                        winners.setdefault(others[0], best_score)
            if time_premise is not None:
                winners[time_premise] = max(winners.get(time_premise, 0), time_score)
            if required_ids:
                # A keyed row can establish a rate while a separate sentence in
                # the same passage establishes how to apply it (e.g. whole units).
                missing = _phrases(claim) - _phrases(best[1])
                same_passage = {k for group in neighbors.get(best, ()) for k in group}
                related = [(len(missing & _phrases(k[1])), k) for k in same_passage]
                # Add a premise only when the same wording points to one distinct excerpt.
                strongest = max((count for count, _ in related), default=0)
                supported = [k for count, k in related if count and count == strongest]
                if len(supported) == 1:
                    winners.setdefault(supported[0], best_score * 0.8)

    events = []
    selected = sorted(winners, key=winners.get, reverse=True)[:limit]
    for (label, url), snippet in winners:
        if ((label, url), snippet) not in selected:
            continue
        payload = {'id': f'pass_{len(events)}', 'label': label}
        if len(snippet) <= _QUOTE_LIMIT:
            payload['snippet'] = snippet
        if url:
            payload['sourceUrl'] = url
        events.append({'type': 'citation.add', 'citation': payload})
    if not events:
        # A card-only or translated answer may have no literal text match.
        # Keep its retrieved sources accessible without choosing an arbitrary quote.
        seen = set()
        for passage in passages:
            label, url = _citation_target(passage)
            if (url, label) in seen:
                continue
            seen.add((url, label))
            citation = {'id': f'pass_{len(events)}', 'label': label}
            if url:
                citation['sourceUrl'] = url
            events.append({'type': 'citation.add', 'citation': citation})
            if len(events) >= limit:
                break
    return events
