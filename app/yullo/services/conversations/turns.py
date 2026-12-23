"""Replay a saved Aura turn and let an accepted generation finish after disconnect."""
import asyncio
import json
import uuid

from fastapi import HTTPException
from sqlalchemy import select
import structlog

from app.core.database import AsyncSessionLocal
from app.models.space import ConversationLog
from app.orchestra.ai.db_utils.source_loader import resolve_space_kb_ids
from app.yullo.services.conversations.history import authorize_session, stored_citation, _public_blocks
from app.yullo.services.conversations.limits import reserve_question
from app.yullo.services.spaces.hierarchy import require_live_branch

logger = structlog.get_logger()
_running = set()


def turn_log_ids(session_id, request_id):
    # Existing primary keys make both halves of the turn unique without a second ledger.
    return tuple(uuid.uuid5(session_id, f'aura:{request_id}:{role}') for role in ('user', 'assistant'))


def replay_events(reply):
    yield {'type': 'message.start', 'messageId': str(reply.id)}
    if reply.message:
        yield {'type': 'text.delta', 'delta': reply.message}
    for node in _public_blocks(reply.blocks):
        yield {'type': 'ui.add', 'node': node}
    for raw in reply.citations or []:
        citation = stored_citation(raw)
        if citation:
            yield {'type': 'citation.add', 'citation': citation}
    yield {'type': 'message.done'}


async def start_turn(request, *, user_id, guest_token, build_chat, session_factory=AsyncSessionLocal):
    """A concurrent duplicate waits on the conversation lock, then replays the commit."""
    ready = asyncio.get_running_loop().create_future()
    queue = asyncio.Queue()
    attached = True

    async def produce():
        try:
            async with session_factory() as db:
                sid = uuid.UUID(request.session_id)
                await require_live_branch(db, request.space_id)
                await authorize_session(db, space_id=request.space_id, session_id=sid,
                                        user_id=user_id, guest_token=guest_token, lock=True)
                user_log, reply_log = turn_log_ids(sid, request.request_id)
                rows = (await db.scalars(select(ConversationLog).where(
                    ConversationLog.id.in_([user_log, reply_log]),
                    ConversationLog.space_id == request.space_id, ConversationLog.session_id == str(sid),
                    ConversationLog.runtime_type == 'aura',
                ))).all()
                if rows:
                    by_id = {row.id: row for row in rows}
                    if user_log not in by_id or by_id[user_log].message != request.message or reply_log not in by_id:
                        raise HTTPException(409, 'This request ID cannot be reused for this question.')
                    ready.set_result(None)
                    for event in replay_events(by_id[reply_log]):
                        queue.put_nowait(json.dumps(event))
                    return
                request.kb_ids = await resolve_space_kb_ids(db, request.space_id, product='yullo')
                request.published_version = None
                await reserve_question('aura', turn_id=user_log, message=request.message)
                ready.set_result(None)
                async for chunk in build_chat(db)(request, user_id=user_id, guest_token=guest_token):
                    if attached:
                        queue.put_nowait(chunk)
        except Exception as exc:
            if not ready.done():
                ready.set_exception(exc)
            else:
                logger.warning('aura.turn_failed', error_type=type(exc).__name__)
                queue.put_nowait(json.dumps({'type': 'error', 'message': 'Aura could not complete the response.'}))
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(produce())
    _running.add(task)
    task.add_done_callback(_running.discard)
    try:
        await asyncio.shield(ready)
    except asyncio.CancelledError:
        if not ready.done():
            task.cancel()
        raise

    async def frames():
        nonlocal attached
        try:
            while (chunk := await queue.get()) is not None:
                yield f'data: {chunk.strip()}\n\n'
        finally:
            attached = False
    return frames()
