"""Fold redundant readings of a single cited field without guessing equivalence."""
import re
from collections import defaultdict

# Preserve decimal separators, ranges, units, currency, signs and qualifiers.
_GROUPING = re.compile(r'(?<=\d),(?=\d{3}(?!\d)|(?:\d{2},)+\d{3}(?!\d))')


def _value(text):
    text = _GROUPING.sub('', ' '.join(text.casefold().split()))
    return re.sub(r'([₹$€£¥])\s+(?=\d)', r'\1', text)


def _field(row):
    label = ' '.join(row['label'].casefold().split())
    return label.removesuffix(' (confirm availability)')


def _covers(long, short):
    full, part = _value(long['value']), _value(short['value'])
    if short.get('note') and long.get('note') != short['note']:
        # Some models split a field at a separator and return the tail as a note.
        if full != f"{part} · {_value(short['note'])}":
            return False
    quote = _value(long['evidence_excerpt'])
    other = _value(short['evidence_excerpt'])
    if not other or other not in quote:
        return False
    if full == part:
        return True
    # Only extend a shortened reading from a complete, single named field.
    # Free prose may contain unrelated amounts or multiple variants.
    named = _value(f"{long['subject']} · {long['label']}: {long['value']}")
    return (named == quote and full.startswith(part + ' ')
            and '\n' not in long['evidence_excerpt'])


def consolidate(facts):
    """Only compare candidates in this extraction, before any owner decisions."""
    groups = defaultdict(list)
    retained = []
    for row in facts:
        chunk = row.get('source_chunk_id')
        if not chunk:
            retained.append(row)
            continue
        key = (row['source_doc_id'], chunk, row['subject'].casefold(), _field(row))
        indices = groups[key]
        for idx in indices:
            prior = retained[idx]
            if _covers(row, prior):
                retained[idx] = row
                break
            if _covers(prior, row):
                break
        else:
            indices.append(len(retained))
            retained.append(row)
    merged = len(facts) - len(retained)
    facts[:] = retained
    facts.diagnostics['consolidated'] = merged
    facts.diagnostics['duplicates'] += merged
    facts.diagnostics['accepted'] = len(facts)
