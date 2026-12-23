"""Bounded recall from the authorized conversation. No second store of Space facts."""
import json
import re

_FOLLOWUP = re.compile(
    r"\b(it|its|them|these|those|that|both|same|former|latter|previous|earlier|original|"
    r"shortlist\w*|revised|chosen|instead|again|recalculate|my choice|my selection)\b", re.I)
_DECISION = re.compile(
    r"\b(my|i|we|our|choose|prefer\w*|switch\w*|replace|correct\w*|instead|forget|"
    r"cancel|drop|keep|reserve|budget|limit|cap|only|assume|hypothetical\w*)\b", re.I)
_IDENTIFIER = re.compile(r"(?<!\w)[a-z]{1,12}[-_]?\d{1,12}(?:[-_]\w+)?\b", re.I)


def recall(history, question, *, preview, native_runs):
    """Return retrieval hints and verbatim, chronological excerpts with turn provenance."""
    turns = []
    for entry in history:
        if not isinstance(entry.message, str) or not entry.message.strip():
            continue
        if entry.role == 'user':
            turns.append({'turn': len(turns) + 1, 'user': entry.message[:500]})
        elif entry.role == 'assistant' and turns:
            turns[-1]['reply'] = entry.message[:800]
    if not turns:
        return question, ''

    last_reference = re.search(
        r"\b(?:last|prior|previous|preceding) (?:reply|response|answer|message|table)\b|\byou just (?:said|gave|showed)\b",
        question, re.I)
    if last_reference and turns[-1].get('reply'):
        # An explicit reference to a reply must not compete with stale alternatives
        # from older replies. Keep visitor constraints in chronological order.
        return question, json.dumps({
            'visitor_context': [t['user'] for t in turns[-12:]],
            'referenced_answer_only': turns[-1]['reply'],
        }, ensure_ascii=False)

    query = question
    if _FOLLOWUP.search(question) and not _IDENTIFIER.search(question):
        # Only visitor text may influence the search. An answer is never source evidence.
        prior = next((t['user'] for t in reversed(turns) if _IDENTIFIER.search(t['user'])), turns[-1]['user'])
        query = f"{question}\nPrior visitor reference: {prior[:240]}"

    terms = set(re.findall(r'\w{4,}', question.casefold()))
    recent = turns[-5:] if preview else []
    older = turns[:-5] if preview else (turns[:-native_runs] if native_runs else turns)
    def priority(turn):
        text = turn['user']
        return (int(bool(_DECISION.search(text))) + int(bool(_IDENTIFIER.search(text))),
                len(terms.intersection(re.findall(r'\w{4,}', text.casefold()))), turn['turn'])

    selected = []
    remaining = 3600
    for turn in sorted(older, key=priority, reverse=True):
        if len(turn['user']) <= remaining:
            selected.append({'turn': turn['turn'], 'user': turn['user']})
            remaining -= len(turn['user'])
        if len(selected) == 16:
            break
    records = sorted(selected, key=lambda t: t['turn']) + recent
    if not records:
        return query, ''
    # Highlight the immediately preceding response for ordered references. The
    # visitor may be referring to alternatives, not the first number mentioned.
    if recent and 'reply' in recent[-1]:
        recent[-1]['last_assistant_reply'] = recent[-1].pop('reply')
    return query, json.dumps(records, ensure_ascii=False)
