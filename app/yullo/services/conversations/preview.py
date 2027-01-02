"""Single-question previews. No chat session, transcript or visitor events."""
import asyncio
import json
import logging
from dataclasses import replace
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
    "yullo": SpaceChatProfile(
        name="Yullo", category="Product guide",
        description=(
            "Yullo gives people, businesses and communities one shareable profile at yullo.co/yourname. "
            "Visitors can open links directly or ask Aura, the profile's AI assistant, without signing in. "
            "Aura answers from the information the owner chooses to share. It does not reply to social DMs. "
            "Creating and sharing a profile is currently free. Use Start free or Claim my link to sign in, "
            "choose an available handle and add a short introduction. Keep existing social, portfolio, store "
            "or booking links. Add notes, FAQs, website links or documents in Knowledge. Select Use as knowledge "
            "to allow answers from a source. A file can supply answers even if downloading it is disabled. "
            "Keep private details out of shared knowledge. Check the answers, then publish and put the link "
            "in a bio, email signature or résumé. Anyone with a published link can visit. Discoverable "
            "also lists a profile in Explore. Profile guides show how different people use Yullo."
        ),
    ),
    "creator": SpaceChatProfile(
        name="Nia Kapoor", category="Street style",
        description=(
            "Nia is a street style creator. In her city reel she wears the Cherry Racer Jacket "
            "from Rue Nine, a red leather jacket with cream racing stripes, a white T-shirt and loose blue jeans. "
            "Nia lists the jacket under Shop my look. Watch the reel opens Yullo's Instagram video. "
            "The guide has no purchase link or stock information."
        ),
    ),
    "restaurant": SpaceChatProfile(
        name="Olive Terrace", category="Restaurant",
        description=(
            "Olive Terrace is a restaurant in Lucknow. It has open-air rooftop seating and an "
            "indoor dining room. Dinner runs from 6 pm to 10 pm Tuesday through Sunday. It closes on Mondays. "
            "The rooftop has tables for two and four. The dinner menu highlights two vegetarian dishes, paneer tikka and mushroom "
            "flatbread. The full menu and prices are not listed. Seating requests need confirmation from the restaurant."
        ),
    ),
    "traveller": SpaceChatProfile(
        name="Kai", category="Travel",
        description=(
            "Kai is a travel photographer. His white rocky beach photo was taken at Sarakiniko "
            "Beach on Milos, Greece. His travel guide links to the location under View map. He spent "
            "three days on Milos, visiting Sarakiniko on the first morning, the fishing village of Klima "
            "on day two and Plaka at sunset on day three. He took the beach photo with a 35 mm lens."
        ),
    ),
    # https://en.wikipedia.org/wiki/Scrooge_McDuck
    "scrooge-mcduck": SpaceChatProfile(
        name="Scrooge McDuck", category="Comic book character",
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
        description="Northstar is a portrait studio in London. A 45-minute outdoor session for one person costs £160 and includes six edited digital photos. A 90-minute team session for up to four people costs £420 and includes twelve edited photos. Delivery takes seven working days. Dates must be confirmed with the studio.",
    ),
    "student": SpaceChatProfile(
        name="Mira Chen", category="Student",
        description="Mira is a computer science student looking for a summer internship in accessibility. For a campus navigation project, she interviewed wheelchair users and built a step-free route planner in Python using OpenStreetMap data. Two teammates built the mobile interface. She also runs a weekly beginner Python study group.",
    ),
    "designer": SpaceChatProfile(
        name="Alex Rivera", category="Product design",
        description="Alex is a freelance product designer working remotely with small teams. For a library app, Alex interviewed readers, prototyped a simpler book renewal flow in Figma and tested it with five readers. Alex offers a one-week usability review with an annotated prototype and a prioritized list of fixes. Development is outside the scope.",
    ),
}


async def owner_preview_answer(db, space, user_id, body, *, include_cards=False):
    """Use a caller-authorized Space without creating a visitor session."""
    from app.core.rate_limit import enforce_rate_limit
    from app.orchestra.ai.db_utils.source_loader import resolve_space_kb_ids
    from app.yullo.api.public import build_aura_preparation
    from app.yullo.services.conversations.limits import reserve_question
    await enforce_rate_limit("yullo_draft_preview", str(user_id), limit=5, window_sec=60)
    await reserve_question("aura")
    context = YulloExecutionContext(
        space_id=space.id, is_preview=True,
        active_subspace_id=getattr(body, "active_subspace_id", None),
        kb_ids=await resolve_space_kb_ids(db, space.id, product="yullo"),
    )
    history = []
    for turn in body.exchanges:
        history.append(SimpleNamespace(role="user", message=turn.question))
        if turn.answer:
            history.append(SimpleNamespace(role="assistant", message=turn.answer))
    if not history:
        history = [SimpleNamespace(role="user", message=q) for q in body.previous_questions]
    return await preview_answer(body.question, context=context, history_entries=history,
                                prepare=build_aura_preparation(db, get_chat_model_config()),
                                include_cards=include_cards)


async def preview_answer(question: str, *, context: YulloExecutionContext, prepare, demo=False, history_entries=(), include_cards=False):
    # A fresh, non-persistent executor for each question. Only the caller can
    # supply retrieval callbacks, never parameters from the HTTP request.
    cfg = get_chat_model_config()
    cfg = replace(cfg, history_enabled=False, max_tokens=min(cfg.max_tokens, 768))
    run = str(uuid4())
    history = SimpleNamespace(session_id=run, db=None, user_id=run)
    text = []
    cards = []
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
                        cards.append(event["node"])
                    elif event["type"] == "message.done" and (text or cards):
                        logger.info("yullo.preview.completed", extra={"demo": demo})
                        from app.yullo.services.conversations.history import _public_blocks
                        return {"answer": "".join(text).strip(), "has_cards": bool(cards),
                                **({"active_subspace_id": str(context.active_subspace_id)} if context.active_subspace_id and include_cards and not demo else {}),
                                **({"ui": _public_blocks(cards)} if include_cards and not demo else {}),
                                **({"citations": citations} if citations else {})}
        raise ValueError("No complete reply")
    except Exception as error:
        logger.warning("yullo.preview.failed", extra={"demo": demo, "error_type": type(error).__name__})
        detail = "Aura couldn’t answer right now. Please try again." if demo else "A preview is unavailable right now."
        raise HTTPException(503, detail) from None


async def example_answer(example: str, question: str):
    profile = EXAMPLES.get(example)
    if not profile:
        raise HTTPException(404, "Example unavailable")

    async def prepare(context, message, history):
        # No tools, knowledge stores or accounts are reachable from the demo.
        evidence = RetrievedContext()
        prepared = prepare_response_tools([], evidence, expand=None, gallery_limit=0)
        prepared["messages"] = compose_reply_messages(profile, evidence, [], [])
        if example == "yullo":
            scope = "You are Aura on Yullo's product guide. Explain Yullo in plain language."
        elif example == "search-guide":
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
            scope = "Answer directly about this example profile. Do not introduce or label the guide."
        prepared["messages"].append({"role": "system", "content": scope + (
            " Answer directly without labeling the experience as a demo, fictional or an AI preview. "
            "If asked about authenticity, explain that this is a guide. Answer only from the description. Say when it lacks the requested information. "
            "Keep replies under 80 words. Never claim to check availability, book or contact anyone."
        )})
        return prepared

    return await preview_answer(
        question, context=YulloExecutionContext(space_id=uuid4(), kb_ids=[], is_preview=True),
        prepare=prepare, demo=True,
    )
