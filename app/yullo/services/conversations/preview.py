"""Single-question previews. No chat session, transcript or visitor events."""
import asyncio
from dataclasses import replace
import json
import logging
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException

from app.orchestra.ai.inference.streaming import generate_response
from app.orchestra.ai.prompts.yullo.composer import compose_reply_messages
from app.orchestra.ai.ui_render.response import prepare_response_tools
from app.services.ai_usage_context import ai_usage_scope
from app.yullo.config.inference import get_chat_model_config
from app.yullo.schemas.inference import SpaceChatProfile
from app.yullo.schemas.retrieval import RetrievedContext, YulloExecutionContext

logger = logging.getLogger(__name__)

# Editorial examples. No lookup by a real owner’s handle or Space ID.
EXAMPLES = {
    # https://en.wikipedia.org/wiki/Scrooge_McDuck
    "scrooge-mcduck": SpaceChatProfile(
        name="Scrooge McDuck", category="Fictional character",
        description=(
            "Carl Barks created Scrooge McDuck for Disney. His debut was in the 1947 comic "
            "Christmas on Bear Mountain. He got his own series, Uncle Scrooge, in 1952. "
            "Scrooge comes from Scotland and lives in Duckburg, where he keeps his fortune "
            "in a building called the Money Bin. Donald and Della Duck are his nephew and niece. "
            "That makes him the great-uncle of Huey, Dewey and Louie. He stars in both versions "
            "of the animated show DuckTales, which premiered in 1987 and 2017."
        ),
    ),
    # https://en.wikipedia.org/wiki/Mount_Everest
    "mount-everest": SpaceChatProfile(
        name="Mount Everest", category="Geography",
        description=(
            "Everest has the highest summit above sea level on Earth. A joint survey by Nepal "
            "and China in 2020 put it at 8,848.86 metres. The summit sits on their shared border "
            "in the Himalayas. Its names include Sagarmatha in Nepali and Qomolangma in Tibetan. "
            "George Mallory and Andrew Irvine vanished during a summit attempt in 1924. Whether "
            "they reached the top remains unknown. In 1953 Tenzing Norgay and Edmund Hillary "
            "made the first documented ascent via the Southeast Ridge."
        ),
    ),
    # https://en.wikipedia.org/wiki/Voyager_Golden_Record
    "voyager-golden-record": SpaceChatProfile(
        name="Voyager Golden Record", category="Space exploration",
        description=(
            "Voyager 1 and Voyager 2 each left Earth in 1977 carrying a copy of the same record. "
            "A team led by Carl Sagan chose material for NASA to introduce Earth to any intelligent "
            "life that might find it. The record includes 116 images, one for calibration, and "
            "greetings in 55 languages. Humpback whale songs, thunder and waves represent the "
            "natural world. Human sounds include laughter, footsteps and music such as Chuck "
            "Berry’s Johnny B. Goode. The audio plays at 16⅔ revolutions per minute."
        ),
    ),
    # https://support.google.com/websearch/answer/2466433?hl=en
    "search-guide": SpaceChatProfile(
        name="Yullo guide to Google Search", category="Independent guide",
        description=(
            "Yullo created this unofficial guide using Google Search Help. "
            "Use double quotes around a phrase for an exact match. "
            "To limit results to a domain, put site: immediately before the domain, "
            "as in site:example.com portfolio. Exclude a term with a minus sign, "
            "as in portrait photography -weddings. There is no space after the operator. "
            "The before: and after: operators filter by the date a document was updated."
        ),
    ),
    "studio": SpaceChatProfile(
        name="Northstar Studio", category="Photography",
        description="Northstar is a fictional portrait studio in London. A 45-minute outdoor session for one person costs £160 and includes six edited digital photos. A 90-minute team session for up to four people costs £420 and includes twelve edited photos. Delivery takes seven working days. Dates must be confirmed with the studio.",
    ),
    "student": SpaceChatProfile(
        name="Mira Chen", category="Student",
        description="Mira is a fictional computer science student looking for a summer internship in accessibility. For a campus navigation project, she interviewed wheelchair users and built a step-free route planner in Python using OpenStreetMap data. Two teammates built the mobile interface. She also runs a weekly beginner Python study group.",
    ),
    "designer": SpaceChatProfile(
        name="Alex Rivera", category="Product design",
        description="Alex is a fictional freelance product designer working remotely with small teams. For a library app, Alex interviewed readers, prototyped a simpler book renewal flow in Figma and tested it with five readers. Alex offers a one-week usability review with an annotated prototype and a prioritized list of fixes. Development is outside the scope.",
    ),
}


async def preview_answer(question: str, *, context: YulloExecutionContext, prepare, demo=False, history_entries=()):
    # A fresh, non-persistent executor for each question. Only the caller can
    # supply retrieval callbacks, never parameters from the HTTP request.
    cfg = get_chat_model_config()
    cfg = replace(cfg, history_enabled=False, max_tokens=min(cfg.max_tokens, 768))
    run = str(uuid4())
    history = SimpleNamespace(session_id=run, db=None, user_id=run)
    text = []
    cards = False
    citations = []
    try:
        with ai_usage_scope(independent=True, product="yullo", runtime_kind="yullo_aura",
                            space_id=None if demo else context.space_id):
            async with asyncio.timeout(45):
                async for chunk in generate_response(
                    context, question, list(history_entries), cfg.llm_model, prepare=prepare,
                    execution={"cfg": cfg, "history": history},
                ):
                    event = json.loads(chunk)
                    if event["type"] == "text.delta":
                        text.append(event["delta"])
                    elif event["type"] == "citation.add" and not demo:
                        citations.append(event["citation"])
                    elif event["type"] == "ui.add":
                        cards = True
                    elif event["type"] == "message.done" and (text or cards):
                        logger.info("yullo.preview.completed", extra={"demo": demo})
                        return {"answer": "".join(text).strip(), "has_cards": cards,
                                **({"citations": citations} if citations else {})}
        raise ValueError("No complete reply")
    except Exception as error:
        logger.warning("yullo.preview.failed", extra={"demo": demo, "error_type": type(error).__name__})
        raise HTTPException(503, "A preview is unavailable right now.") from None


async def example_answer(example: str, question: str):
    profile = EXAMPLES.get(example)
    if not profile:
        raise HTTPException(404, "Example unavailable")

    async def prepare(context, message, history):
        # No tools, knowledge stores or accounts are reachable from the demo.
        evidence = RetrievedContext()
        prepared = prepare_response_tools([], evidence, expand=None, gallery_limit=0)
        prepared["messages"] = compose_reply_messages(profile, evidence, [], [])
        if example == "search-guide":
            scope = (
                "This is an independent Yullo guide. Never speak for Google, imply affiliation, "
                "claim to run searches, or offer account support."
            )
        elif example in {"scrooge-mcduck", "mount-everest", "voyager-golden-record"}:
            scope = (
                "This is an independent Yullo summary based on a Wikipedia article. "
                "Speak about the subject in third person. Do not imply endorsement, "
                "claim to browse Wikipedia or give climbing advice."
            )
        else:
            scope = "This is a fictional profile."
        prepared["messages"].append({"role": "system", "content": scope + (
            " Answer only from the description. Say when it lacks the requested information. "
            "Keep replies under 80 words. Never claim to check availability, book or contact anyone."
        )})
        return prepared

    return await preview_answer(
        question, context=YulloExecutionContext(space_id=uuid4(), kb_ids=[], is_preview=True),
        prepare=prepare, demo=True,
    )
