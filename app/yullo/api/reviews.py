"""Visitor feedback is separate from Aura knowledge and private conversations."""
from typing import Literal
from unicodedata import category
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.auth import current_user, optional_current_user
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.orchestra.ai.appearance_preview.persistence import _parse_config, set_reviews_enabled
from app.yullo.models.review import Review, ReviewReport
from app.yullo.services.spaces.hierarchy import require_live_branch

router = APIRouter(prefix="/yullo/spaces/{space_id}/reviews", tags=["Yullo reviews"])


class Version(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=1, strict=True)


class ReviewSettings(Version):
    enabled: StrictBool


class Feedback(BaseModel):
    id: UUID | Literal[""] = ""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rating: int = Field(ge=1, le=5, strict=True)
    share_first_name: StrictBool | None = Field(default=None, alias="shareFirstName")
    comment: str = Field(default="", max_length=1500)
    revision: int = Field(default=0, ge=0, strict=True)


def first_name(user) -> str | None:
    parts = (user.full_name or "").split() if user else []
    if not parts or len(parts[0]) > 50:
        return None
    name = parts[0]
    if name.isalpha() or (
        name[0].isalpha() and all(category(c)[0] in ("L", "M") or c in "-'’" for c in name)
    ):
        return name
    return None


class Report(Version):
    reason: Literal["Spam", "Abuse", "Personal information", "Other"]


class Moderation(Version):
    reply: str | None = Field(default=None, max_length=1500)
    hidden: StrictBool | None = None
    resolve: StrictBool = False


async def scope(db, space_id, user, *, manage=False):
    row = (
        await db.execute(
            select(Space, YulloSpace)
            .join(YulloSpace, YulloSpace.space_id == Space.id)
            .where(
                Space.id == space_id,
                Space.product == "yullo",
                Space.active.is_(True),
                Space.status != "archived",
            )
        )
    ).first()
    owner = bool(row and user and row.Space.owner_user_id == user.id)
    if not row or (manage and not owner):
        raise HTTPException(404, "Space unavailable.")
    enabled = _parse_config(row.YulloSpace).reviews_enabled
    if not manage:
        await require_live_branch(db, space_id)
        if not enabled:
            raise HTTPException(404, "Reviews are off.")
    return owner, enabled, row.YulloSpace.context_version, row.Space.owner_user_id


def check_version(review, revision):
    if review.revision != revision:
        raise HTTPException(409, "Review changed. Refresh and try again.")


async def locked(db, space_id, review_id, revision):
    review = await db.scalar(
        select(Review).where(Review.id == review_id, Review.space_id == space_id).with_for_update()
    )
    if not review:
        raise HTTPException(404, "Review unavailable.")
    check_version(review, revision)
    return review


@router.get("")
async def listing(
    space_id: UUID,
    response: Response,
    view: Literal["public", "owner", "preview"] = "public",
    offset: int = Query(0, ge=0),
    user=Depends(optional_current_user),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "private, no-store"
    owner, enabled, revision, owner_id = await scope(db, space_id, user, manage=view != "public")
    manage = view == "owner"
    base = Review.space_id == space_id
    visible = Review.hidden.is_(False)
    total, average = (
        await db.execute(
            select(func.count(Review.id), func.avg(Review.rating)).where(base, visible)
        )
    ).one()
    reported = select(ReviewReport.review_id).where(ReviewReport.review_id == Review.id).exists()
    query = select(Review).where(base)
    if manage:
        query = query.order_by(reported.desc(), Review.hidden.asc())
    else:
        query = query.where(visible)
    rows = list(
        await db.scalars(
            query.order_by(Review.created_at.desc(), Review.id.desc()).offset(offset).limit(11)
        )
    )
    reports = {}
    if rows and (manage or user):
        flags = (
            select(ReviewReport.review_id, ReviewReport.reason, func.count())
            .where(ReviewReport.review_id.in_([r.id for r in rows]))
            .group_by(ReviewReport.review_id, ReviewReport.reason)
        )
        if not manage:
            flags = flags.where(ReviewReport.reporter_id == user.id)
        for review_id, reason, count in await db.execute(flags):
            reports.setdefault(review_id, {})[reason] = count

    def present(r):
        item = dict(
            id=r.id,
            rating=r.rating,
            comment=r.comment,
            reply=r.reply,
            created=r.created_at,
            revision=r.revision,
            mine=bool(user and r.author_id == user.id),
            firstName=r.first_name,
            byOwner=r.author_id == owner_id,
        )
        if manage:
            item.update(hidden=r.hidden, reports=reports.get(r.id, {}))
        else:
            item.update(reported=r.id in reports)
        return item

    mine = None
    if user and view == "public":
        own = await db.scalar(select(Review).where(base, Review.author_id == user.id))
        if own:
            mine = {**present(own), "hidden": own.hidden}
    return dict(
        owner=owner,
        enabled=enabled,
        availableFirstName=first_name(user) if view == "public" else None,
        settingsRevision=revision if manage else None,
        mine=mine,
        count=total,
        average=round(float(average), 1) if total else None,
        items=[present(r) for r in rows[:10]],
        more=len(rows) > 10,
    )


@router.patch("")
async def configure(
    space_id: UUID, body: ReviewSettings, user=Depends(current_user), db=Depends(get_db)
):
    await set_reviews_enabled(
        db, user_id=user.id, space_id=space_id, revision=body.revision, enabled=body.enabled
    )
    await db.commit()
    return {"enabled": body.enabled}


@router.put("/mine")
async def write(space_id: UUID, body: Feedback, user=Depends(current_user), db=Depends(get_db)):
    await scope(db, space_id, user)
    if bool(body.id) != bool(body.revision):
        raise HTTPException(422, "Provide the review and revision together.")
    await enforce_rate_limit("space_review", str(user.id), 12, 3600)
    name = first_name(user) if body.share_first_name else None
    if not body.id:
        created = await db.scalar(
            insert(Review)
            .values(
                space_id=space_id,
                author_id=user.id,
                rating=body.rating,
                comment=body.comment,
                first_name=name,
            )
            .on_conflict_do_nothing(index_elements=["space_id", "author_id"])
            .returning(Review.id)
        )
        if not created:
            raise HTTPException(409, "You already reviewed this Space. Refresh to edit it.")
    else:
        row = await db.scalar(
            select(Review)
            .where(Review.space_id == space_id, Review.author_id == user.id, Review.id == body.id)
            .with_for_update()
        )
        if not row:
            raise HTTPException(404, "Review unavailable.")
        check_version(row, body.revision)
        row.rating, row.comment = body.rating, body.comment
        if body.share_first_name is not None:
            row.first_name = name
        row.revision += 1
    await db.commit()
    return {"ok": True}


@router.delete("/{review_id}")
async def remove(
    space_id: UUID,
    review_id: UUID,
    revision: int = Query(ge=1),
    user=Depends(current_user),
    db=Depends(get_db),
):
    await scope(db, space_id, user)
    removed = await db.scalar(
        delete(Review)
        .where(
            Review.space_id == space_id,
            Review.id == review_id,
            Review.author_id == user.id,
            Review.revision == revision,
        )
        .returning(Review.id)
    )
    if not removed:
        raise HTTPException(409, "Review unavailable or changed.")
    await db.commit()
    return {"ok": True}


@router.post("/{review_id}/reports")
async def report(
    space_id: UUID, review_id: UUID, body: Report, user=Depends(current_user), db=Depends(get_db)
):
    owner, _, _, _ = await scope(db, space_id, user)
    await enforce_rate_limit("review_report", str(user.id), 20, 3600)
    row = await locked(db, space_id, review_id, body.revision)
    if owner or row.hidden or row.author_id == user.id:
        raise HTTPException(403, "This review cannot be reported.")
    await db.execute(
        insert(ReviewReport)
        .values(review_id=row.id, reporter_id=user.id, reason=body.reason)
        .on_conflict_do_nothing()
    )
    await db.commit()
    return {"ok": True}


@router.patch("/{review_id}")
async def moderate(
    space_id: UUID,
    review_id: UUID,
    body: Moderation,
    user=Depends(current_user),
    db=Depends(get_db),
):
    await scope(db, space_id, user, manage=True)
    row = await locked(db, space_id, review_id, body.revision)
    if body.reply is not None:
        row.reply = body.reply
    if body.hidden is not None:
        row.hidden = body.hidden
    if body.resolve:
        await db.execute(delete(ReviewReport).where(ReviewReport.review_id == row.id))
    row.revision += 1
    await db.commit()
    return {"ok": True}
