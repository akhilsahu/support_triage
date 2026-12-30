"""Resolve conversational references against live direct children, never child knowledge."""
import re
from uuid import UUID

from app.yullo.schemas.spaces import SpaceType, TYPE_LABELS
from app.yullo.services.spaces.hierarchy import list_public_child_spaces

_ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1}
_TYPE = {label.lower(): SpaceType(key) for key, label in TYPE_LABELS.items() if key != "other"}
_SWITCH = re.compile(
    r"\b(?:switch|go)\s+(?:back|over)\b|\b(?:other|another|previous)"
    r"(?:\s+(?:one|option|subspace|" + "|".join(_TYPE) + r")\b|(?=[.?!,]|$))", re.I,
)


def _mentions(text, rows, *, prefer_path=False):
    found = []
    for row in rows:
        link = re.search(rf"{re.escape(row['url'])}(?![\w/-])", text, re.I)
        title = re.search(rf"(?<!\w){re.escape(row['title'])}(?!\w)", text, re.I)
        if link or title:
            found.append(((title or link).start(), bool(link), row))
    if prefer_path and any(link for _, link, _ in found):
        found = [match for match in found if match[1]]
    found.sort(key=lambda match: match[0])
    return [item for _, _, item in found]


async def resolve_subspace(db, context, message, history, config):
    active = context.active_subspace_id
    context.active_subspace_id = None
    if not config.enabled or re.search(r"\b(?:back to (?:the )?parent|clear selection)\b", message, re.I):
        return None

    words = re.findall(r"\w+", message.lower())
    kind = next((_TYPE[word] for word in words if word in _TYPE), None)
    ordinal = next((_ORDINALS[word] for word in words if word in _ORDINALS), None)
    # Only consult old answers for an ordered list or a conversation predating selection.
    replies = [] if active and ordinal is None else [
        entry.message[:1800] for entry in reversed(history[-10:])
        if entry.role == "assistant" and isinstance(entry.message, str)
    ]
    result = await list_public_child_spaces(
        db, context.space_id, config=config, active_id=active, limit=20, sort_by="name_asc",
        mentioned_in="\n".join([message[:1000], *replies]).lower(),
    )
    rows = result["subspaces"]
    if result.get("has_more"):
        return {"ambiguous": True}
    explicit = _mentions(message, rows, prefer_path=True)
    current = next((row for row in rows if row["id"] == str(active)), None)
    if active and not current and not explicit:
        return {"unavailable": True}

    previous = [matches for text in replies if (matches := _mentions(text, rows))]
    if not active and previous and len(previous[0]) == 1 and _mentions(replies[0], rows):
        current = previous[0][0]
    listed = next((group for group in previous if len(group) > 1), [])
    if explicit:
        choices = explicit
    elif ordinal is not None and listed and (kind or {"one", "option", "switch"} & set(words)):
        choices = [listed[ordinal]] if ordinal < len(listed) else listed
    elif current and _SWITCH.search(message):
        # A pair is unambiguous only if there are no further live siblings of this type.
        target = kind or SpaceType(current["space_type"])
        siblings = await list_public_child_spaces(
            db, context.space_id, config=config, space_type=target, sort_by="name_asc", limit=3,
        )
        choices = [row for row in siblings["subspaces"] if row["id"] != current["id"]]
    elif current:
        choices = [current]
    else:
        return None
    if not choices:
        return {"unavailable": True}
    if len(choices) != 1:
        return {"ambiguous": True, "choices": [row["title"] for row in choices]}
    selected = choices[0]
    context.active_subspace_id = UUID(selected["id"])
    return {k: v for k, v in selected.items() if k not in ("id", "cover_url") and v is not None}
