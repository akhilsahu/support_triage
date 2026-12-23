"""Resolve model-selected evidence to complete units of authorized source text."""
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal

from app.orchestra.ai.ui_render.calculations import CALCULATION_HELP, calculate as calculate
from app.orchestra.ai.ui_render.citations import _QUALIFIER, _citation_lines, _citation_target, _claims, _pdf_page, _print_text, _words, requested_document_ids


VERIFY_DOCUMENT_TOOL = {
    'type': 'function', 'function': {
        'name': 'verify_document_answer',
        'description': 'Before answering a precise document question, choose a short verbatim anchor for each required source sentence or data row. Include both sides of comparisons, exceptions, and each formula premise. For a table use distinctive adjacent cell values. Reuse one anchor when a single sentence proves several claims. Also use for all calculations, including follow-ups without passages (anchors=[]). Returns whole matched quotations and calculated values.',
        'parameters': {
            'type': 'object', 'additionalProperties': False,
            'properties': {
                'anchors': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 10},
                'calculations': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 8,
                                 'description': CALCULATION_HELP},
            }, 'required': ['anchors', 'calculations'],
        },
    },
}

def _tokens(text):
    return tuple(re.findall(r'\d+(?:[.,]\d+)*|[^\W\d_]+|[%<>≤≥=+−-]',
                            unicodedata.normalize('NFKC', _print_text(text)).casefold()))


_BOUND = re.compile(r'\b(?:must|shall|required|cannot|may not)\b', re.I)
_NEGATED = re.compile(r'\b(?:not|cannot|never|prohibited|forbidden)\b', re.I)
_MEASURE = re.compile(r'\b(\d+(?:[.,]\d+)*)\s+([^\W\d_]{2,})\b', re.I)


def _linked_limits(first, second):
    """Adjacent obligations can express the same threshold in complementary ways."""
    # Percentage rules often put the exclusions in a short follow-on sentence.
    if ('%' in first and len(first) + len(second) < 650
            and re.search(r'\b(?:are|is) excluded(?: from [^.]+)?\.$', second, re.I)
            and not re.search(r'\d', second)):
        return True
    if (re.search(r'\b(?:limit|maximum|minimum|threshold)\b', first, re.I)
            and re.match(r'(?:Heavier|Lighter|Larger|Smaller|Above|Below|Beyond|Overweight)\b', second)
            and re.search(r'\b(?:need|require|must|cannot|excluded)\w*\b', second, re.I)):
        return True
    if not (_BOUND.search(first) and _BOUND.search(second)):
        return False
    if bool(_NEGATED.search(first)) == bool(_NEGATED.search(second)):
        return False
    shared = set(_MEASURE.findall(first.casefold())) & set(_MEASURE.findall(second.casefold()))
    if not shared:
        return False
    context = _words(first) & _words(second)
    context.difference_update(word for measure in shared for word in measure)
    context.difference_update(('must', 'shall', 'required', 'cannot', 'may'))
    return len(context) >= 2


def _units(content):
    # Keep explicit row boundaries, blank paragraphs and standalone headings.
    # Within prose a PDF line break can occur in the middle of any condition.
    # Some PDFs paint bullets and trademark signs as independent blocks.
    # Remove isolated layout marks only inside a grammatically unfinished line
    # with a lowercase continuation. Inline signs and sentence breaks survive.
    content = re.sub(r'(?<=[\w,]) *\n(?:[ \t]*[®™•][ \t]*\n)+(?=[ \t]*[a-z])', '\n', content)
    lines = list(_citation_lines(_print_text(content)))
    paragraph = []

    def sentences():
        text = ' '.join(' '.join(paragraph).split())
        # A period in an abbreviation (e.g. p.a.) is not a sentence break
        # before a lowercase continuation such as "compounded annually".
        if not text:
            return []
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z(•\uF0A1])|(?<=[.!?]\))\s+(?=[A-Z])', text)
        if text.startswith(('•', '\uF0A1')) and len(text) <= 750 and len(parts) <= 3:
            return [text]
        rules = []
        for sentence in parts:
            if rules and (_QUALIFIER.match(sentence) or sentence.startswith('(Note ') or _linked_limits(rules[-1], sentence)):
                rules[-1] += ' ' + sentence
            else:
                rules.append(sentence)
        return rules

    for i, line in enumerate(lines):
        line = line.strip()
        # A PDF can put the next section immediately after a bullet. A title
        # or a distinct note closes the previous rule even without a blank line.
        if paragraph and (re.match(r'^(?:note|warning|important):', line, re.I) or
                          paragraph[-1].rstrip('”"’').endswith(('.', '!', '?')) and
                          (line.isdigit() or line[:1].isupper() and
                           len(line.split()) <= 9 and
                           all(w[:1].isupper() or w in ('the','of','for','and','in','to','a')
                               for w in line.split()))):
            yield from sentences()
            paragraph.clear()
        if re.match(r'^§\s*\d', line):
            yield from sentences()
            paragraph.clear()
            continue
        labeled_value = re.fullmatch(r'[^|:]{1,60}:\s*[^:]{1,40}', line)
        if labeled_value and i+1 < len(lines) and lines[i+1].lstrip()[:1].islower() and not line.endswith(('.', '!', '?')):
            labeled_value = None
        if not line.startswith('|') and _MONEY.search(line) and re.search(r'\d(?:[.,]\d+)?(?:/-)?$', line):
            yield from sentences()
            paragraph.clear()
            yield line
            continue
        if line.startswith('|') or not line or line.endswith(':') or labeled_value or re.match(r'^[•\uF0A1]', line):
            yield from sentences()
            paragraph.clear()
            if line.startswith('|'):
                if (not re.fullmatch(r'[|:\s-]+', line) and
                        not (i + 1 < len(lines) and '-' in lines[i + 1] and
                             re.fullmatch(r'[|:\s-]+', lines[i + 1].strip()))):
                    yield line
                continue
            if labeled_value or line.endswith(':'):
                if labeled_value or len(line.split()) >= 6:
                    yield line
                continue
            if not line:
                continue
        paragraph.append(line)
    yield from sentences()


def _labeled_table_rows(content):
    """Map an original Markdown row to its headers only inside the same table."""
    lines = content.splitlines()
    headers = []
    for index, line in enumerate(lines):
        row = line.strip()
        if not row.startswith('|'):
            headers = []
            continue
        if index + 1 < len(lines) and re.fullmatch(r'[|:\s-]+', lines[index + 1].strip()) and '---' in lines[index + 1]:
            headers = [cell.strip() for cell in row.strip('|').split('|')]
            continue
        cells = [cell.strip() for cell in row.strip('|').split('|')]
        if (headers and all(headers) and len(set(headers)) == len(headers) == len(cells)
                and not re.fullmatch(r'[|:\s-]+', row) and all(': ' not in c for c in cells)):
            yield row, '| ' + ' | '.join(f'{h}: {v}' for h, v in zip(headers, cells)) + ' |'


def _choices(passages, question):
    passages = list(passages)
    scoped = requested_document_ids(passages, question)
    choices = {}
    for p in passages:
        meta = p.get('meta') or {}
        if scoped is not None and meta.get('doc_id') not in scoped:
            continue
        # Do not quote index summaries, prepended headings, or raw metadata
        # omitted from the passage supplied to the visitor's model.
        content = p['content']
        source = meta.get('source_text')
        if source and source in content:
            content = source
        for unit in _units(content):
            if not unit or len(unit) > 1100 or unit.startswith('[TABLE]'):
                continue
            target = _citation_target(p, unit)
            if meta.get('_pdf_citation') and not _pdf_page(meta, unit):
                continue
            choices[(target, unit)] = _tokens(unit)
        for raw, labeled in _labeled_table_rows(content):
            target = _citation_target(p, raw)
            if (target, raw) in choices and len(labeled) <= 1100:
                choices[target, labeled] = _tokens(labeled)
    return choices


def _events(keys):
    events = []
    for (label, url), excerpt in keys:
        citation = {'id': f'pass_{len(events)}', 'label': label, 'snippet': excerpt}
        if url:
            citation['sourceUrl'] = url
        events.append({'type': 'citation.add', 'citation': citation})
    return events


def verified_excerpts(passages, question, anchors):
    passages = list(passages)
    choices = _choices(passages, question)
    aliases = _scan_row_aliases(passages, choices)
    header_rows = defaultdict(set)
    for passage in passages:
        for raw, labeled in _labeled_table_rows(passage['content']):
            target = _citation_target(passage, raw)
            if (target, labeled) in choices:
                header_rows[target, raw].add((target, labeled))
    aliases.update({key: next(iter(rows)) for key, rows in header_rows.items() if len(rows) == 1})
    found, missing = {}, []
    for anchor in anchors:
        tokens = _tokens(anchor)
        if not tokens:
            missing.append(anchor)
            continue
        matches = [key for key, words in choices.items()
                   if any(words[i:i+len(tokens)] == tokens for i, w in enumerate(words) if w == tokens[0])]
        # Overlapping retrieved fragments can contain a partial and a complete
        # copy on the same page. Use the complete one only if they are nested.
        matches = list(dict.fromkeys(aliases.get(key, key) for key in matches))
        matches.sort(key=lambda k: len(k[1]), reverse=True)
        if matches and all(k[0] == matches[0][0] and k[1] in matches[0][1] for k in matches):
            found[matches[0]] = None
        else:
            # A verbatim anchor can itself contain several sentences. Require
            # every component to resolve uniquely to the same destination.
            parts = list(_units(anchor))
            group = []
            if len(parts) > 1:
                for part in parts:
                    candidates = [k for k, words in choices.items() if words == _tokens(part)]
                    if len(candidates) != 1:
                        break
                    group.append(candidates[0])
            if group and len(group) == len(parts) and len({k[0] for k in group}) == 1:
                found.update(dict.fromkeys(group))
            else:
                missing.append(anchor)
    return _events(found), missing


_COMPARISON = re.compile(r'\b(higher|lower|greater|lesser|larger|smaller|earlier|later|maximum|minimum) of\b', re.I)


_OPEN_CLAUSE = re.compile(r'\b(?:with|of|from|at|to|than|the|and|or|by|is|be|that)\s*$', re.I)


def _row_parts(row):
    labels, values = [], []
    for cell in row.strip().strip('|').split('|'):
        label, colon, value = cell.strip().partition(': ')
        labeled = colon and any(ch.isalpha() for ch in label)
        labels.append(_tokens(label) if labeled else ())
        values.append(_tokens(value if labeled else cell))
    return tuple(labels), tuple(values)


def _scan_row_aliases(passages, choices):
    """Resolve a vision duplicate only to a unique same-page, physically read row."""
    physical = defaultdict(set)
    descriptions = set()
    for passage in passages:
        meta = passage.get('meta') or {}
        origin = meta.get('pdf_transcription')
        if origin not in ('grid_ocr', 'page_vision') or not meta.get('_pdf_citation'):
            continue
        for line in passage['content'].splitlines():
            row = line.strip()
            if not row.startswith('|'):
                continue
            key = (_citation_target(passage, row), row)
            if key not in choices:
                continue
            if origin == 'page_vision':
                descriptions.add(key)
            else:
                labels, values = _row_parts(row)
                if all(labels) and values[0]:
                    physical[(key[0], values[0], len(values))].add(key)

    aliases = {}
    for key in descriptions:
        labels, values = _row_parts(key[1])
        rows = physical[key[0], values[0], len(values)]
        # Repeated row labels in different subtables are ambiguous. An
        # independently matching data cell corroborates the row identity.
        if len(rows) != 1:
            continue
        original = next(iter(rows))
        headers, cells = _row_parts(original[1])
        if (all(not label or label == header for label, header in zip(labels, headers))
                and any(a == b and a for a, b in zip(values[1:], cells[1:]))):
            aliases[key] = original
    return aliases


def _preceding_clause(passage, target, unit):
    meta = passage.get('meta') or {}
    source = meta.get('source_text') or ''
    if not meta.get('_pdf_citation') or not source or source not in passage['content']:
        return
    blocks = source.split('\n\n')
    for before, after in zip(blocks, blocks[1:]):
        if not ' '.join(_print_text(after).split()).startswith(unit):
            continue
        lines = before.strip().splitlines()
        # A physical page number can be preceded by one running footer.
        if lines and lines[-1].strip().isdigit():
            lines.pop()
            if len(lines) > 1 and not _OPEN_CLAUSE.search(lines[-1]) and _OPEN_CLAUSE.search(lines[-2]):
                lines.pop()
        if not lines or not _OPEN_CLAUSE.search(lines[-1]):
            continue
        parts = list(_units('\n'.join(lines)))
        if not parts:
            continue
        opening = parts[-1]
        left = _citation_target(passage, opening)
        page = re.search(r'#page=(\d+)$', left[1] or '')
        if (_citation_target(passage, unit) == target and page and
                target[1] == left[1][:page.start()] + f'#page={int(page[1])+1}'):
            yield left, opening


def _contains_words(sequence, part):
    return bool(part) and any(sequence[i:i+len(part)] == part for i in range(len(sequence)-len(part)+1))


def _complete_source_units(passages, question, selected):
    """Restore cell labels and a split rule's opening clause from the same cited source."""
    labeled = defaultdict(dict)
    choices = _choices(passages, question)
    aliases = _scan_row_aliases(passages, choices)
    if any(e['citation'].get('snippet', '').startswith('|') for e in selected):
        for target, unit in choices:
            if unit.startswith('|'):
                names, values = _row_parts(unit)
                if len(names) > 1 and all(names):
                    labeled[target, values][names] = unit

    result = {}
    changed = False
    for event in selected:
        citation = event['citation']
        target = citation['label'], citation.get('sourceUrl')
        unit = citation.get('snippet', '')
        if (target, unit) in aliases:
            _, unit = aliases[target, unit]
            changed = True
        elif unit.startswith('|'):
            names, values = _row_parts(unit)
            compatible = [row for labels, row in labeled[target, values].items()
                          if all(not name or name == label for name, label in zip(names, labels))]
            if not all(names) and len(compatible) == 1:
                unit = compatible[0]
                changed = True
        elif _BOUND.search(unit) and _MEASURE.search(unit):
            # A fallback selector may have returned only one of two adjacent limits.
            candidates = {full for (dest, full) in choices if dest == target and full != unit
                          and (full.startswith(unit + ' ') and _linked_limits(unit, full[len(unit):]) or
                               full.endswith(' ' + unit) and _linked_limits(full[:-len(unit)], unit))}
            if len(candidates) == 1:
                unit = next(iter(candidates))
                changed = True
        elif unit.rstrip().endswith((',', '-', '‐', '‑')):
            # Fallback excerpts can stop at a physical line or chunk boundary.
            # Restore an exact continuation only on the same verified page.
            tail = _tokens(unit)
            matches = set()
            for (dest, full), words in choices.items():
                if dest != target or full == unit or full.startswith('|') or len(words) < 6:
                    continue
                if not full.rstrip('”"’)').endswith(('.', '!', '?')):
                    continue
                shared_prefix = any(words[:n] == tail[-n:]
                                    for n in range(6, min(len(words), len(tail))+1))
                if len(tail) >= 6 and (_contains_words(words, tail) or shared_prefix):
                    matches.add(full)
            if len(matches) == 1:
                full = next(iter(matches))
                # Preserve complete source sentences already present before
                # the partial tail, without copying an index heading.
                for (dest, other), words in choices.items():
                    if dest == target and len(words) >= 5 and other != full and _contains_words(tail, words):
                        result[(dest, other)] = None
                unit = full
                changed = True
        elif unit and unit[0].islower():
            fragments = {whole for (dest, whole), words in choices.items()
                         if dest == target and whole != unit and not whole.startswith('|')
                         and _NEGATED.search(whole) and whole.endswith(unit) and len(_tokens(unit)) >= 5}
            if len(fragments) == 1:
                unit = next(iter(fragments))
                changed = True
            openings = {part for p in passages for part in _preceding_clause(p, target, unit)}
            if len(openings) == 1:
                result[next(iter(openings))] = None
                changed = True
        result[target, unit] = None
    return _events(result) if changed else selected


_RULE = re.compile(r'\b(?:must|shall|may not|required|only if|as long as|provided that|cannot)\b', re.I)


def _missing_rules(choices, answer, proven, question):
    """Only recover a rule when a final claim identifies one distinctive source unit."""
    documents = {url.split('#')[0] for (_, url), _ in proven if url}
    if len(documents) != 1:
        return
    visible = set().union(*(_words(u) for _, u in proven))
    for claim, _ in _claims(answer):
        words = _words(claim)
        if len(words) < 4 or len(words - visible) < 2:
            continue
        tokens = _tokens(claim)
        triples = set(zip(tokens, tokens[1:], tokens[2:]))
        hits = set()
        for key, source_tokens in choices.items():
            unit = key[1]
            if (key[0][1] or '').split('#')[0] not in documents or unit.startswith('|') or not _RULE.search(unit):
                continue
            overlap = words & _words(unit)
            if len(overlap) < max(4, len(words) * .55) or len(overlap - visible) < 2:
                continue
            sequences = triples.intersection(zip(source_tokens, source_tokens[1:], source_tokens[2:]))
            if len(sequences) >= 2:
                hits.add(key)
        if len(hits) == 1:
            yield next(iter(hits))
            continue
        # A rule with an exception can also make a positive eligibility claim.
        # Recover it only for a subject named in both question and answer that
        # the selected evidence omitted, with independent predicate agreement.
        qtokens = _tokens(question)
        bigrams = set(zip(tokens,tokens[1:])) & set(zip(qtokens,qtokens[1:]))
        anchors = {pair for pair in bigrams if all(len(w) >= 4 and w.isalpha() and w not in visible for w in pair)}
        if not anchors:
            continue
        supported = []
        for key, source in choices.items():
            unit = key[1]
            if (key[0][1] or '').split('#')[0] not in documents or unit.startswith('|'):
                continue
            if not re.search(r'\b(?:can|may|must|should|shall)\b',unit,re.I):
                continue
            shared = anchors.intersection(zip(source,source[1:]))
            if shared:
                predicate = (_words(unit) & words) - {w for pair in shared for w in pair}
                if len(predicate) >= 3:
                    supported.append((len(predicate),key))
        if supported:
            best = max(score for score,_ in supported)
            leaders = {key for score,key in supported if score == best}
            if len(leaders) == 1:
                yield next(iter(leaders))


def _quantities(text):
    return {(number.lstrip('0') or '0', unit.lower().removesuffix('s'))
            for number, unit in re.findall(r'(?<![\w.])(\d+(?:[.,]\d+)*)[\s-]+([a-zA-Z]{2,})\b', text)}


def _measured_rows(choices, question, answer):
    """A dimension or capacity can identify a row just as a first-column ID can."""
    requested, reported = _quantities(question), _quantities(answer)
    if not requested or not reported:
        return
    matches = defaultdict(set)
    for key in choices:
        row = key[1]
        if not row.startswith('|'):
            continue
        cells = [cell.partition(': ') for cell in row.strip('|').split('|')]
        if len(cells) < 2 or not all(sep for _, sep, _ in cells):
            continue
        quantities = [_quantities(value) for _, _, value in cells]
        for index, values in enumerate(quantities):
            independent = set().union(*(terms for j, terms in enumerate(quantities) if j != index))
            for anchor in values & requested:
                if (independent & reported) - {anchor}:
                    matches[anchor].add(key)
    for keys in matches.values():
        if len(keys) == 1:
            yield next(iter(keys))


def _cited_scan_cells(events, passages, question, answer):
    """Quote the row identity and the printed cells used in a numeric answer."""
    scoped = requested_document_ids(passages, question)
    physical = {(_citation_target(p, row), row) for p in passages
                if p.get('meta', {}).get('pdf_transcription') == 'grid_ocr'
                and (scoped is None or p['meta'].get('doc_id') in scoped)
                for row in p['content'].splitlines() if row.startswith('|') and row.count('|') >= 7}
    if not physical:
        return events
    number = r'(?<![\w.])[+-]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)'
    def values(text):
        return {Decimal(n.replace(',', '')) for n in re.findall(number, text)}
    reported = values(answer)
    for n, scale in re.findall('('+number+r')\s*(thousand|million|billion)\b', answer, re.I):
        reported.add(Decimal(n.replace(',', '')) * {'thousand':1000,'million':10**6,'billion':10**9}[scale.lower()])
    for n in re.findall('('+number+r')\s*(?:¢|cents?\b)', answer, re.I):
        reported.add(Decimal(n.replace(',', ''))/100)
    topics = _words(question) | _words(answer)
    years = set(re.findall(r'\b(?:19|20)\d{2}\b', question))
    projected = {}
    anchors = defaultdict(set)
    for key in sorted(physical, key=lambda k: k[1]):
        target,row = key
        if not (target[1] or '').partition('#')[2].startswith('page='):
            continue
        cells = [cell.strip() for cell in row.strip('|').split('|')]
        keep = [cells[0]]
        for cell in cells[1:]:
            label, sep, value = cell.partition(': ')
            if not sep or not topics.intersection(_words(label)):
                continue
            column_years = set(re.findall(r'\b(?:19|20)\d{2}\b', label))
            if years and column_years and not years.intersection(column_years):
                continue
            printed = values(value)
            if re.search(r'\b(?:1,000|1000|thousands?)\b', label, re.I):
                printed.update(n*1000 for n in list(printed))
            if printed & reported:
                keep.append(cell)
        if len(keep) >= 2:
            projected[key] = '| ' + ' | '.join(keep) + ' |'
            stub = cells[0].partition(': ')[2].casefold()
            query = _words(question)
            identified = stub in query or (len(stub)>=4 and stub.isalpha() and any(w.startswith(stub) for w in query))
            if identified and len(keep) >= 3:
                anchors[stub].add(key)
    emitted = set()
    for event in events:
        cite = event['citation']
        key = ((cite['label'],cite.get('sourceUrl')),cite.get('snippet',''))
        if key in projected:
            cite['snippet'] = projected[key]
            emitted.add(key)
    if re.search(r'\b(?:rows?|tables?|columns?)\b',question,re.I):
        for alternatives in anchors.values():
            if len(alternatives) == 1 and not emitted.intersection(alternatives):
                key = next(iter(alternatives))
                event = _events([(key[0], projected[key])])[0]
                event['citation']['id'] = f'pass_{len(events)}'
                events.append(event)
                emitted.add(key)
    if emitted:
        # A vision transcript may have dropped a cell but retained the stub and
        # several values. Suppress that duplicate once the checked row is cited.
        descriptions = {(_citation_target(p, row.strip()), row.strip()) for p in passages
                        if p.get('meta', {}).get('pdf_transcription') == 'page_vision'
                        for row in p['content'].splitlines() if row.lstrip().startswith('|')}
        def duplicate(event):
            cite = event['citation']
            raw = cite.get('snippet', '')
            target = cite['label'],cite.get('sourceUrl')
            if (target,raw) not in descriptions:
                return False
            _, cells = _row_parts(raw)
            for dest, row in emitted:
                _, checked = _row_parts(row)
                if (dest == target and cells[0] == checked[0]
                        and len(set(cells[1:]).intersection(checked[1:])) >= 2):
                    return True
            return False
        events = [event for event in events if not duplicate(event)]
    return events


_MONEY = re.compile(
    r'([₹$€£]|\b(?:rs\.?|inr|usd|eur|gbp)\s*)\s*(\d[\d,]*(?:\.\d+)?)', re.I)
_PRICE_TERMS = re.compile(r'\b(?:price|pricing|charges?|tax|fees?|cost|rate|bsp|gst|vat|discount|payment|deposit|installments?|levy|levies|surcharges?|commission|duty|interest)\b', re.I)


def _amounts(text):
    currencies = {'rs': '₹', 'inr': '₹', 'usd': '$', 'eur': '€', 'gbp': '£'}
    return {(currencies.get(currency.strip().lower().rstrip('.'), currency), Decimal(value.replace(',', '')))
            for currency, value in _MONEY.findall(text)}


def _schedule(target):
    return target[0].rsplit(', page ', 1)[0], (target[1] or '').split('#page=')[0]


def _price_inputs(choices, calculations, amounts):
    # A computed total often omits the underlying quantity and rate from the prose.
    # Only restore a unique source row with both verified inputs together.
    inputs = {}
    for result in calculations:
        if result.get('value') is None:
            continue
        # For a displayed sum, recover omitted line items only when every
        # addend resolves uniquely in the same currency and document.
        expression = result['expression'].strip()
        if re.fullmatch(r'\d+(?:\.\d+)?(?:\s*\+\s*\d+(?:\.\d+)?)+', expression):
            for currency, total in amounts:
                if total != Decimal(result['value']):
                    continue
                rows = []
                for term in expression.split('+'):
                    matches = [key for key in choices if (currency, Decimal(term)) in _amounts(key[1])]
                    if len(matches) != 1:
                        break
                    rows.append(matches[0])
                else:
                    if len({_schedule(target) for target, _ in rows}) == 1:
                        inputs.update(dict.fromkeys(rows))
        for quantity, rate in re.findall(
                r'\bprice\(\s*(\d+(?:\.\d+)?)\s*,\s*\w+\s*,\s*(\d+(?:\.\d+)?)\s*,',
                result['expression'], re.I):
            matches = []
            for target, row in choices:
                for line in row.splitlines():
                    if (Decimal(rate) in {v for _, v in _amounts(line)}
                            and re.search(r'(?<![\d.])' + re.escape(quantity) + r'\s*[a-zA-Z]', line)):
                        matches.append((target, row))
            if len(matches) == 1:
                inputs[matches[0]] = None
    return inputs


def _price_evidence(passages, question, answer, events, calculations):
    """Recover priced rows by amount and row identity, independently of link visibility."""
    amounts = _amounts(answer)
    if not amounts and '%' not in answer:
        return events
    claims = _words(answer)
    rows = {}
    related = []
    amount_context = defaultdict(set)
    # Unit abbreviations such as "sq. ft." belong to the same price claim.
    normalized = re.sub(r'\b(sq|ft|yd|rs)\.', r'\1', answer, flags=re.I)
    percentages = set(re.findall(r'\b\d+(?:\.\d+)?\s*%', answer.replace(' %', '%')))
    for claim, _ in _claims(normalized):
        for amount in _amounts(claim):
            amount_context[amount].update(_words(claim))
    choices = _choices(passages, question)
    # Identical fees may occur on multiple schedules. Prefer the one that
    # uniquely contains the visitor's quoted price, without narrowing comparisons.
    quoted = _amounts(question) & amounts
    schedules = {_schedule(t) for t, row in choices if quoted & _amounts(row)}
    primary = next(iter(schedules)) if len(schedules) == 1 else None
    for target, unit in choices:
        common = _amounts(unit) & amounts
        if percentages and percentages.intersection(re.findall(r'\b\d+(?:\.\d+)?%', unit.replace(' %', '%'))):
            shared = _words(unit) & claims
            if any(_PRICE_TERMS.fullmatch(w) for w in shared):
                related.append((target, unit))
        if not common:
            continue
        # A calculated total can coincide with an unrelated catalog item's price.
        # Require words identifying the row in the same claim as the amount.
        names = {w for w in _words(unit) if w.isalpha() and len(w) > 2}
        names -= {'per', 'square', 'feet', 'from', 'price', 'total', 'charges', 'rate',
                  'usd', 'inr', 'eur', 'gbp', 'cost', 'each'}
        for amount in common:
            labels = names & amount_context[amount]
            if not labels:
                continue
            score = (_schedule(target) == primary, len(labels), len(common), unit.count(': '))
            for label in labels:
                rows.setdefault((amount, label), {})[target, unit] = score

    supported = _price_inputs(choices, calculations, amounts)
    for candidates in rows.values():
        best = max(candidates.values())
        keys = [key for key, score in candidates.items() if score == best]
        if len(keys) == 1:
            supported[keys[0]] = None
    if not supported and not related:
        return events

    targets = {key[0] for key in supported} or {
        (e['citation']['label'], e['citation'].get('sourceUrl')) for e in events
    }
    for target, unit in related:
        if _schedule(target) in {_schedule(dest) for dest in targets}:
            supported[target, unit] = None
    if not supported:
        return events
    def terms(text):
        return _amounts(text) | set(re.findall(r'\b\d+(?:\.\d+)?%', text.replace(' %', '%')))

    primary_terms = set()
    if primary:
        for target, row in supported:
            if _schedule(target) == primary:
                primary_terms.update(terms(row))
    # Keep evidence for separate claims, including applicable conditions and calculations.
    for event in events:
        cite = event['citation']
        text = cite.get('snippet', '')
        target = cite['label'], cite.get('sourceUrl')
        if not text:
            continue
        if primary_terms and _schedule(target) != primary and terms(text) and terms(text) <= primary_terms:
            continue
        if any(target == dest and text in row for dest, row in supported):
            continue
        numbers = {w for w in _words(text) if w[0].isdigit()}
        if numbers and not numbers & claims and not _PRICE_TERMS.search(text):
            continue
        if (text.startswith('|') and not _amounts(text) and not _PRICE_TERMS.search(text)
                and not _BOUND.search(text) and '%' not in text and not (numbers & (claims - _words(question)))):
            continue
        if text.startswith('|') and not numbers and target not in targets:
            continue
        supported[target, text] = None
    return _events(list(supported)[:12])



def _missing_names(passages, question, answer, events):
    """Cover named identifiers left out when verification found only another clause."""
    # Technical abbreviations and model numbers often appear in a separate caption.
    names = re.findall(r'\b(?=[A-Za-z0-9-]{3,32}\b)(?:[A-Z]{2,}[a-z][A-Za-z]*|[A-Za-z]+-\d+[A-Za-z]*)\b', answer)
    if not names or not events:
        return events
    cited = {e['citation']['label'] for e in events}
    covered = ' '.join(e['citation'].get('snippet', '') for e in events)
    choices = _choices(passages, question)
    additions = {}
    for name in dict.fromkeys(names):
        pattern = re.compile(r'\b' + re.escape(name) + r'\b', re.I)
        if pattern.search(covered):
            continue
        matches = {}
        for (target, unit), words in choices.items():
            if target[0] not in cited or not pattern.search(unit) or len(unit) > 700:
                continue
            overlap = _words(unit) & _words(answer)
            if len(overlap) >= 2:
                matches[target, unit] = (len(overlap), -len(unit))
        if matches:
            best = max(matches.values())
            winners = [key for key in matches if matches[key] == best]
            if len(winners) == 1:
                additions[winners[0]] = None
    for event in _events(list(additions)[:3]):
        event['citation']['id'] = f'pass_{len(events)}'
        events.append(event)
    return events



_EXCLUSION = re.compile(
    r'\b(?:exclud(?:e[ds]?|ing)|prohibit(?:s|ed)?|not (?:allowed|covered|permitted)|does not cover|'
    r'no (?:\w+ ){1,5}(?:information|data|details|evidence|records))\b', re.I)


def _exclusions(passages, question, answer, events):
    """Recover a distinct restriction even when the question only asked about price."""
    if not events or not _EXCLUSION.search(answer):
        return events
    schedules = {_schedule((c['label'], c.get('sourceUrl'))) for c in (e['citation'] for e in events)}
    if len(schedules) != 1:
        return events
    choices = _choices(passages, question)
    covered = ' '.join(e['citation'].get('snippet', '') for e in events)
    for claim, _ in _claims(answer):
        if not _EXCLUSION.search(claim) or len(events) >= 12:
            continue
        tokens = _tokens(claim)
        phrases = set(zip(tokens, tokens[1:], tokens[2:]))
        matches = [(target, unit) for (target, unit), words in choices.items()
                   if _schedule(target) in schedules and _EXCLUSION.search(unit)
                   and len(_words(claim) & _words(unit)) >= 4
                   and len(phrases.intersection(zip(words, words[1:], words[2:]))) >= 2]
        if len(matches) == 1 and matches[0][1] not in covered:
            event = _events(matches)[0]
            event['citation']['id'] = f'pass_{len(events)}'
            events.append(event)
            covered += ' ' + matches[0][1]
    return events


def complete_citations(passages, question, answer, selected, calculations=()):
    passages = list(passages)
    events = _complete_claims(passages, question, answer, selected)
    events = _price_evidence(passages, question, answer, events, calculations)
    events = _exclusions(passages, question, answer, events)
    return _missing_names(passages, question, answer, events)


def _complete_claims(passages, question, answer, selected):
    """Recover unique source rows and explicit comparisons present in the final claims."""
    passages = list(passages)
    if any((text := e['citation'].get('snippet', '')) and (text.startswith('|') or text[0].islower() or _BOUND.search(text) and _MEASURE.search(text) or text.rstrip().endswith((',', '-', '‐', '‑')))
           for e in selected):
        selected = _complete_source_units(passages, question, selected)
    question_tokens = set(_tokens(question))
    answer_tokens = set(_tokens(answer))
    rule_question = re.search(r'\b(?:conditions?|exceptions?|restrictions?|eligibility|requirements?)\b', question, re.I)
    if not (rule_question or _COMPARISON.search(answer) or
            any(t[0].isdigit() for t in question_tokens) and sum(t[0].isdigit() for t in answer_tokens) >= 2):
        return _cited_scan_cells(selected, passages, question, answer)
    choices = _choices(passages, question)
    proven = {}
    for event in selected:
        citation = event['citation']
        proven[((citation['label'], citation.get('sourceUrl')), citation.get('snippet', ''))] = None
    extra = dict.fromkeys(_missing_rules(choices, answer, proven, question)) if rule_question else {}
    for key in _measured_rows(choices, question, answer):
        if key not in proven:
            extra[key] = None
    for claim, _ in _claims(answer):
        numbers = {w for w in _tokens(claim) if w[0].isdigit()}
        # A claim may give only one of several cells. Use the whole answer for
        # additional cells only after a value from this claim identifies the row.
        rows = defaultdict(set)
        relation = _COMPARISON.search(claim)
        operands = re.split(r'\s+(?:and|or)\s+', claim[relation.end():], maxsplit=1, flags=re.I) if relation else []
        comparisons = set()
        for key in choices:
            unit = key[1]
            if unit.startswith('|') and numbers:
                cells = [c.strip() for c in unit.strip('|').split('|')]
                if len(cells) < 2 or not cells[0]:
                    continue
                row_numbers = {w for c in cells[1:] for w in _tokens(c) if w[0].isdigit()}
                if not numbers & row_numbers:
                    continue
                # Require both the requested row key and independent matching
                # values, so an incidental year or stock count cannot select it.
                first_value = cells[0].partition(': ')[2] or cells[0]
                if (set(_tokens(first_value)) <= question_tokens and
                        len(row_numbers & answer_tokens) >= 2):
                    rows[cells[0]].add(key)
            elif len(operands) == 2 and relation[0].lower() in unit.lower():
                words = _words(unit)
                left, right = (_words(operand) & words for operand in operands)
                if left and right and len(left | right) >= 2:
                    comparisons.add(key)
        for alternatives in (*rows.values(), comparisons):
            if len(alternatives) == 1:
                key = next(iter(alternatives))
                # The fallback and explicit verifier sometimes quote different
                # contiguous extents of the very same supporting sentence.
                if not any(k[0] == key[0] and key[1] in k[1] for k in proven):
                    extra[key] = None
    if not extra:
        return _cited_scan_cells(selected, passages, question, answer)
    # Bound extra evidence without removing sources already selected.
    additions = list(extra)[:4]
    events = _events(additions)
    for i, event in enumerate(events, len(selected)):
        event['citation']['id'] = f'pass_{i}'
    completed = _complete_source_units(passages, question, [*selected, *events])
    return _cited_scan_cells(completed, passages, question, answer)
