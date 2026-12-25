"""Bounded, verbatim evidence for questions asking for a list, condition or subject."""
import asyncio
import re

import structlog

logger = structlog.get_logger()
_NUMBERED = re.compile(r"(?m)^\s*\d{1,2}[.)]\s+([^\n]{2,240})")
_LIST = re.compile(r"\b(?:following|available|these)\s+(?:\w+\s+){0,2}(?:options|types|variants|categories)\b", re.I)


def _request(query):
    question = query.split("\n", 1)[0].lower()
    if re.search(r"\b(?:separate|extra|excluded|additional)\b", question) and re.search(r"\b(?:fees?|charges?|tax(?:es)?)\b", question):
        return "charge", "extra"
    if re.search(r"\b(?:listed|available|list)\b", question):
        match = re.search(r"\b(options|types|variants|categories)\b", question)
        if match:
            return "list", match[1]
    match = re.search(r"\b(?:for|of) (?:the |a |an )?(\w+) (?:benefit|provision|exception|rule)s?\b", question)
    if match:
        return "conditions", match[1]
    match = re.search(r"\b(?:payable|paid|due|eligible) (?:at|on|upon) (\w+)", question)
    if match:
        return "trigger", match[1]
    match = re.search(r"\b(?:what|which) (\w+) does (?:the|this) (?:document|report|brochure) describe", question)
    if match:
        return "subject", match[1]
    return None


def _quotes(text, mode, term):
    if mode == "charge":
        for row in text.splitlines():
            if "|" not in row or not re.search(r"\d", row):
                continue
            tax = re.search(r"\b(?:GST|VAT|tax(?:es)?)\b", row, re.I)
            if tax and re.search(r"\b(?:extra|additional|excluded|separate)\b", row, re.I):
                yield tax[0], row.strip()
        return
    if mode == "list":
        if not _LIST.search(text):
            return
        for match in _NUMBERED.finditer(text):
            body = text[match.start(1):]
            entry = re.split(r"(?<=[.!?])\s+|\n\s*\d{1,2}[.)]\s|\n\s*\n", body, maxsplit=1)[0].strip()
            # A list item may wrap after the definition starts. Keep its name as printed.
            name = re.split(r"\s+[–—-]\s+|:\s+", entry, maxsplit=1)[0]
            if len(name.split()) <= 12:
                yield name, entry
        return
    if mode == "conditions":
        for match in _NUMBERED.finditer(text):
            title = match[1].split(" (page ", 1)[0].strip()
            if term in title.lower() and not re.search(r"[|=]|chars=|section=", title):
                yield title, title
        return
    if mode == "trigger":
        # Source exports often place the governing clause in the paragraph after
        # the heading. Preserve both, even when the clause uses a synonym.
        blocks = re.split(r"\n\s*\n", text)
        for heading, body in zip(blocks, blocks[1:]):
            lines = heading.strip().splitlines()
            if not lines:
                continue
            title = lines[-1].strip()
            if term not in title.lower() or len(title) > 140 or not re.search(r"\b(?:only|applicable|eligible|provided)\b", title, re.I):
                continue
            clause = re.split(r"(?<=[.!?])\s", body.strip(), maxsplit=1)[0]
            if 8 <= len(clause.split()) <= 120 and not re.search(r"={3}|CHUNK #", clause):
                yield term, title + "\n\n" + clause
    # Split on sentence endings, preserving original word order across wrapped lines.
    for paragraph in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text):
        if mode == "subject":
            if term not in paragraph.lower() or len(paragraph.split()) < 9 or not re.search(r"[.!?]$", paragraph.strip()):
                continue
            sentence = paragraph.strip()
            if len(sentence) > 820:
                # Quote a contiguous window around the match without treating it as a whole sentence.
                words = sentence.split()
                at = next(i for i, w in enumerate(words) if term in w.lower())
                sentence = " ".join(words[max(0, at - 20):at + 20])
            yield term, sentence
        elif term in paragraph.lower() and re.search(r"\b(?:applicable only|on survival|upon|provided that|subject to)\b", paragraph, re.I):
            clause = re.search(r"\b(?:on|upon)\s+(?:survival|death|expiry|completion)\b[^.]{12,480}\.", paragraph, re.I)
            if clause:
                yield term, clause[0]
            for line in re.split(r"\n(?=[A-Z#=])", paragraph.strip()):
                if 8 <= len(line.split()) <= 110 and not re.search(r"={3}|CHUNK #|chars=|\.pdf >|section=", line):
                    yield term, line


async def include_section_evidence(backend, context, query, pack, sources):
    request = _request(query)
    lookup = getattr(backend, "find_phrase_chunks", None)
    if not request or not lookup or len(sources) != 1 or not pack.passages:
        return
    mode, term = request
    doc, source = next(iter(sources.items()))
    try:
        rows = []
        if mode == "list":
            rows = await asyncio.to_thread(lookup, str(context.space_id), doc, "following " + term)
        if not rows:
            rows = await asyncio.to_thread(lookup, str(context.space_id), doc, term)
    except Exception as exc:
        logger.warning("knowledge.section_lookup_failed", error_type=type(exc).__name__)
        return
    passages = {p["meta"].get("chunk_index"): p for p in pack.passages}
    seen = set()
    for content, meta in sorted(rows, key=lambda row: row[1].get("chunk_index", 0)):
        if meta.get("doc_id") != doc or str(meta.get("client_id")) != str(context.space_id):
            continue
        body = meta.get("source_text") or content
        if mode in ("conditions", "charge"):
            # Native PDF section titles live in the indexed display content;
            # the source span itself may start with "If this option is chosen".
            body = content
        for name, excerpt in _quotes(body, mode, term):
            key = " ".join((name if mode in ("list", "conditions") else excerpt).lower().split())
            if key in seen or len(excerpt) > 840:
                continue
            idx = meta.get("chunk_index")
            if idx not in passages:
                passages[idx] = {"content": content, "meta": {**meta, "title": source.title,
                                  "source_locator": source.source_locator}}
                pack.passages.append(passages[idx])
            passages[idx].setdefault("section_quotes", []).append({"kind": mode, "name": name, "text": excerpt})
            seen.add(key)
            if len(seen) >= 8:
                return
