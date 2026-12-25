from sqlalchemy import String, and_, cast, func, select
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from app.yullo.services.home.repository import HomeSnapshotRepository
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.auth import current_user
from app.models.user import User
from app.models.chat import ChatSession
from app.models.space import ConversationLog
from app.yullo.models.chat_access import YulloChatAccess
from app.yullo.services.conversations.access import latest_chat_access
from app.yullo.adapters.home_events import append_domain_event
from app.yullo.services.spaces.hierarchy import require_live_branch
from app.yullo.services.spaces.qr import qr_opens
from app.orchestra.ai.appearance_preview.persistence import _owned_space
from app.yullo.services.home.service import get_yullo_home
from app.yullo.services.home.preferences import update_home_preferences
from app.schemas.yullo_home import YulloHomeResponse, HomePreferencePatch, HomeSectionPatch
from app.yullo.schemas.nearby import NearbyOrigin, NearbyRequest, NearbyResponse
from app.yullo.services.home.nearby.repository import load_origins
from app.yullo.services.home.nearby.service import browse_nearby
from app.core.rate_limit import client_ip
from app.yullo.schemas.nearby import NearbyArea
from app.yullo.schemas.user_location import LocationObservation
from app.yullo.services.home.nearby.user_location import save_user_location

router = APIRouter(prefix="/yullo/home", tags=["yullo-home"])


@router.get("/spaces/{space_id}/qr-opens")
async def read_qr_opens(space_id: UUID, response: Response, user: User = Depends(current_user),
                        db: AsyncSession = Depends(get_db)):
    await _owned_space(db, user_id=user.id, space_id=space_id)
    response.headers["Cache-Control"] = "no-store"
    return {"opens": await qr_opens(space_id)}


@router.get("/spaces/{space_id}/conversations")
async def read_space_conversation_activity(space_id: UUID, response: Response,
                                           user: User = Depends(current_user),
                                           db: AsyncSession = Depends(get_db)):
    space, _, _ = await _owned_space(db, user_id=user.id, space_id=space_id)
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    since = now - timedelta(days=7)
    events = HomeSnapshotRepository.visitor_session_events([space_id], now, since).subquery()
    active_sessions = select(events.c.session_id).distinct().subquery()
    unique_visitors, guest_sessions = (await db.execute(
        select(
            func.count(ChatSession.yullo_user_id.distinct()),
            func.count().filter(ChatSession.yullo_user_id.is_(None)),
        ).select_from(active_sessions).join(
            ChatSession, and_(cast(ChatSession.id, String) == active_sessions.c.session_id,
                              ChatSession.space_id == space_id)
        )
    )).one()
    exchanges = await db.scalar(
        select(func.count(ConversationLog.id)).where(
            ConversationLog.space_id == space_id,
            ConversationLog.runtime_type == "aura",
            ConversationLog.role == "assistant",
            ConversationLog.timestamp.between(since, now),
            ConversationLog.session_id.in_(select(active_sessions.c.session_id)),
        )
    )
    latest = func.max(events.c.at)
    recent = (select(events.c.session_id, latest.label("last_active"), func.count().over().label("total"))
              .group_by(events.c.session_id).order_by(latest.desc(), events.c.session_id).limit(100).subquery())
    latest_sign_in = (latest_chat_access(cast(recent.c.session_id, PGUUID(as_uuid=True)))
                      .with_only_columns(YulloChatAccess.logged_in).correlate(recent).scalar_subquery())
    rows = (await db.execute(
        select(recent.c.last_active, recent.c.total, latest_sign_in.label("logged_in"))
        .order_by(recent.c.last_active.desc(), recent.c.session_id)
    )).all()
    return {
        "spaceName": space.display_name,
        "total": rows[0].total if rows else 0,
        "uniqueVisitors": unique_visitors,
        "guestSessions": guest_sessions,
        "totalExchanges": exchanges or 0,
        "items": [{"lastActive": row.last_active.replace(tzinfo=timezone.utc), "loggedIn": row.logged_in}
                  for row in rows],
    }


@router.post("/spaces/{space_id}/link-copy", status_code=204, response_class=Response)
async def record_link_copy(
    space_id: UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """One owner copy signal per live profile per UTC day. Never infer a recipient."""
    await require_live_branch(db, space_id, owner_id=user.id)
    now = datetime.now(timezone.utc)
    await append_domain_event(
        db, space_id=space_id, event_type="space.link_copied",
        subject_type="space", subject_id=str(space_id),
        operation_key=f"space.link_copied:{space_id}:{now.date()}",
        occurred_at=now, metadata={},
    )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/location", response_model=NearbyArea)
async def record_user_location(
    observation: LocationObservation,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return await save_user_location(db, user.id, observation, client_ip(request), datetime.now(timezone.utc))


@router.get("/nearby/locations", response_model=list[NearbyOrigin])
async def read_nearby_locations(
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return await load_origins(db, user.id)


@router.post("/nearby", response_model=NearbyResponse)
async def read_nearby(
    request: NearbyRequest,
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    # Read-only POST keeps precise browsing coordinates out of URLs/access logs.
    response.headers["Cache-Control"] = "no-store"
    return await browse_nearby(db, user.id, request, datetime.now(timezone.utc))

@router.get("", response_model=YulloHomeResponse)
async def read_yullo_home(
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns the strict, isolated Yullo Home dashboard payload.
    Bypasses standard client-side caching to ensure UI reflects fresh data upon navigation.
    """
    response.headers["Cache-Control"] = "no-store"
    
    now = datetime.now(timezone.utc)
    return await get_yullo_home(db, user, now)

@router.patch("/preferences", response_model=list[HomeSectionPatch])
async def patch_home_preferences(
    patch: HomePreferencePatch,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Updates the logged-in user's Home section preferences.
    Returns the normalized, effective configuration.
    """
    return await update_home_preferences(db, user.id, patch)
