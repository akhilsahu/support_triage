"""Space authorization and HTTP contract for replaceable community Q&A boards."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import current_user, optional_current_user
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.services.qa import Board
from app.yullo.services.qa.postgres import PostgresBoard
from app.yullo.services.spaces.hierarchy import require_live_branch

router = APIRouter(prefix="/yullo/spaces/{space_id}/qa", tags=["Yullo Q&A"])


def get_board(db: AsyncSession = Depends(get_db)) -> Board:
    return PostgresBoard(db)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Settings(Input):
    enabled: StrictBool
    ranking: Literal["likes", "owner"]
    revision: int = Field(strict=True, ge=0)


class Post(Input):
    id: UUID
    parent: UUID | None = None
    kind: Literal["question", "answer", "reply"]
    body: str = Field(min_length=1, max_length=1500)


class Vote(Input):
    value: int = Field(strict=True, ge=-1, le=1)


class Change(Input):
    revision: int = Field(strict=True, ge=1)
    action: Literal["edit", "hide", "publish", "delete"]
    body: str | None = Field(default=None, min_length=1, max_length=1500)


async def scope(db, space_id, user, *, manage=False):
    owner = await db.scalar(
        select(Space.owner_user_id)
        .join(YulloSpace, YulloSpace.space_id == Space.id)
        .where(
            Space.id == space_id,
            Space.product == "yullo",
            Space.active.is_(True),
            Space.status != "archived",
        )
    )
    if not owner or (manage and (not user or owner != user.id)):
        raise HTTPException(404, "Space unavailable.")
    if not manage:
        await require_live_branch(db, space_id)
    return owner


@router.get("")
async def feed(
    space_id: UUID,
    response: Response,
    manage: bool = False,
    preview: bool = False,
    settings_only: bool = False,
    offset: int = Query(0, ge=0),
    search: str = Query("", max_length=100),
    user=Depends(optional_current_user),
    db=Depends(get_db),
    board: Board = Depends(get_board),
):
    response.headers["Cache-Control"] = "private, no-store"
    owner = await scope(db, space_id, user, manage=manage or preview)
    settings = await board.settings(space_id)
    if not manage and not settings["enabled"]:
        return dict(enabled=False, items=[], more=False)
    if manage and settings_only:
        return {**settings, "items": [], "more": False, "owner": True}
    result = await board.threads(
        space_id,
        user.id if user else None,
        owner,
        manage,
        settings["ranking"],
        offset,
        search.strip(),
    )
    return {**settings, **result, "owner": bool(user and owner == user.id)}


@router.put("/settings")
async def configure(
    space_id: UUID,
    body: Settings,
    user=Depends(current_user),
    db=Depends(get_db),
    board: Board = Depends(get_board),
):
    await scope(db, space_id, user, manage=True)
    await board.configure(space_id, body.revision, body.enabled, body.ranking)
    await db.commit()
    return {"ok": True}


async def writable(db, board, space, user, manage=False):
    owner = await scope(db, space, user, manage=manage)
    settings = await board.settings(space, lock=True)
    if not settings["enabled"] and not manage:
        raise HTTPException(404, "Q&A is off.")
    return owner


@router.post("")
async def create(
    space_id: UUID,
    body: Post,
    user=Depends(current_user),
    db=Depends(get_db),
    board: Board = Depends(get_board),
):
    if (body.kind == "question") != (body.parent is None):
        raise HTTPException(422, "Invalid parent.")
    await enforce_rate_limit("qa_post", str(user.id), 40, 3600)
    owner = await writable(db, board, space_id, user)
    await board.create(space_id, user.id, owner, body.id, body.parent, body.kind, body.body)
    await db.commit()
    return {"published": user.id == owner}


@router.put("/{post_id}/vote")
async def vote(
    space_id: UUID,
    post_id: UUID,
    body: Vote,
    user=Depends(current_user),
    db=Depends(get_db),
    board: Board = Depends(get_board),
):
    await enforce_rate_limit("qa_vote", str(user.id), 240, 3600)
    await writable(db, board, space_id, user)
    await board.vote(space_id, user.id, post_id, body.value)
    await db.commit()
    return {"ok": True}


@router.patch("/{post_id}")
async def change(
    space_id: UUID,
    post_id: UUID,
    body: Change,
    user=Depends(current_user),
    db=Depends(get_db),
    board: Board = Depends(get_board),
):
    if (body.action == "edit") != (body.body is not None):
        raise HTTPException(422, "Provide text only for edits.")
    await enforce_rate_limit("qa_change", str(user.id), 120, 3600)
    owner = await writable(db, board, space_id, user, manage=body.action != "edit")
    await board.change(space_id, user.id, owner, post_id, body.revision, body.action, body.body)
    await db.commit()
    return {"ok": True}
