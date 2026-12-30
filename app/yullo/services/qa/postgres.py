"""PostgreSQL implementation. Writes are serialized on the board settings row."""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

PAGE = 10


class PostgresBoard:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def settings(self, space, *, lock=False):
        stmt = "SELECT enabled,ranking,revision FROM yullo_qa_settings WHERE space_id=:space"
        if lock:
            stmt += " FOR UPDATE"
        row = (await self.db.execute(text(stmt), dict(space=space))).mappings().first()
        return dict(row) if row else dict(enabled=False, ranking="likes", revision=0)

    async def configure(self, space, revision, enabled, ranking):
        params = dict(space=space, revision=revision, enabled=enabled, ranking=ranking)
        stmt = (
            """UPDATE yullo_qa_settings SET enabled=:enabled, ranking=:ranking,
            revision=revision+1 WHERE space_id=:space AND revision=:revision"""
            if revision
            else """
            INSERT INTO yullo_qa_settings(space_id,enabled,ranking)
            VALUES (:space,:enabled,:ranking) ON CONFLICT DO NOTHING"""
        )
        if not await self.db.scalar(text(stmt + " RETURNING revision"), params):
            raise HTTPException(409, "Settings changed. Refresh and try again.")

    async def threads(self, space, actor, owner, manage, ranking, offset, search):
        # Only recurse through visible ancestors, including for search and vote counts.
        params = dict(
            space=space,
            actor=actor,
            owner=owner,
            manage=manage,
            offset=offset,
            size=PAGE,
            search=search.lower(),
        )
        rows = (
            await self.db.execute(
                text(
                    """
            WITH RECURSIVE visible AS (
                SELECT p.*, p.id AS root FROM yullo_qa_posts p
                WHERE p.space_id=:space AND p.parent_id IS NULL AND (:manage OR p.status='public')
                UNION ALL
                SELECT p.*, v.root FROM visible v JOIN yullo_qa_posts p
                ON p.parent_id=v.id AND p.space_id=:space WHERE (:manage OR p.status='public')
            ), roots AS (
                SELECT root, bool_or(status='pending') pending, min(created_at) first_post
                FROM visible GROUP BY root
                HAVING bool_or(strpos(lower(body),lower(:search))>0)
                ORDER BY pending DESC, first_post DESC, root LIMIT :size + 1 OFFSET :offset
            )
            SELECT p.id,p.parent_id,p.kind,p.body,p.status,p.revision,p.created_at,
                   coalesce(p.author_id=:owner,false) AS owner,coalesce(p.author_id=:actor,false) AS mine,
                   votes.up,votes.down,votes.vote
            FROM roots r JOIN visible p ON p.root=r.root
            CROSS JOIN LATERAL (
                SELECT count(*) FILTER (WHERE value=1) AS up,count(*) FILTER (WHERE value=-1) AS down,
                    coalesce(max(value) FILTER (WHERE voter_id=:actor),0) AS vote
                FROM yullo_qa_votes WHERE post_id=p.id
            ) votes
            ORDER BY r.pending DESC,r.first_post DESC,r.root,p.created_at,p.id
        """
                ),
                params,
            )
        ).mappings()
        posts = {row["id"]: dict(row, children=[]) for row in rows}
        roots = []
        for item in posts.values():
            parent = item.pop("parent_id")
            if parent:
                posts[parent]["children"].append(item)
            else:
                roots.append(item)

        def priority(item):
            likes, by_owner = item["up"], item["owner"]
            return (by_owner, likes) if ranking == "owner" else (likes, by_owner)

        for root in roots:
            root["children"].sort(key=priority, reverse=True)
        return dict(items=roots[:PAGE], more=len(roots) > PAGE)

    async def _post(self, space: UUID, post: UUID, *, public=False):
        row = (
            (
                await self.db.execute(
                    text(
                        """
            SELECT p.* FROM yullo_qa_posts p
            LEFT JOIN yullo_qa_posts a ON a.id=p.parent_id
            LEFT JOIN yullo_qa_posts q ON q.id=a.parent_id
            WHERE p.id=:post AND p.space_id=:space AND
              (NOT :public OR (p.status='public' AND (a.id IS NULL OR a.status='public')
                AND (q.id IS NULL OR q.status='public')))
        """
                    ),
                    dict(space=space, post=post, public=public),
                )
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "Post unavailable.")
        return row

    async def create(self, space, actor, owner, post, parent, kind, body):
        if parent:
            target = await self._post(space, parent, public=True)
            if target["kind"] != ("question" if kind == "answer" else "answer"):
                raise HTTPException(422, "Invalid reply target.")
        params = dict(
            space=space,
            actor=actor,
            post=post,
            parent=parent,
            kind=kind,
            body=body,
            status="public" if actor == owner else "pending",
        )
        saved = await self.db.scalar(
            text(
                """
            INSERT INTO yullo_qa_posts (id,space_id,author_id,parent_id,kind,body,status)
            VALUES (:post,:space,:actor,:parent,:kind,:body,:status)
            ON CONFLICT (id) DO NOTHING RETURNING id
        """
            ),
            params,
        )
        if not saved:
            old = await self._post(space, post)
            if (old["author_id"], old["parent_id"], old["kind"], old["body"]) != (
                actor,
                parent,
                kind,
                body,
            ):
                raise HTTPException(409, "Post already exists.")

    async def vote(self, space, actor, post, value):
        row = await self._post(space, post, public=True)
        if row["author_id"] == actor:
            raise HTTPException(403, "You cannot vote on your own post.")
        stmt = (
            """INSERT INTO yullo_qa_votes(post_id,voter_id,value) VALUES (:post,:actor,:value)
                  ON CONFLICT(post_id,voter_id) DO UPDATE SET value=excluded.value"""
            if value
            else """
                  DELETE FROM yullo_qa_votes WHERE post_id=:post AND voter_id=:actor"""
        )
        await self.db.execute(text(stmt), dict(post=post, actor=actor, value=value))

    async def change(self, space, actor, owner, post, revision, action, body):
        row = await self._post(space, post, public=actor != owner)
        if row["revision"] != revision:
            raise HTTPException(409, "Post changed. Refresh and try again.")
        if action == "edit":
            if row["author_id"] != actor or not body:
                raise HTTPException(403, "Only the author can edit this post.")
            status = "pending" if actor != owner else row["status"]
        else:
            if actor != owner:
                raise HTTPException(403, "Only the owner can moderate.")
            if action == "delete":
                await self.db.execute(
                    text("DELETE FROM yullo_qa_posts WHERE space_id=:space AND id=:post"),
                    dict(space=space, post=post),
                )
                return
            status = "public" if action == "publish" else "hidden"
            body = row["body"]
        await self.db.execute(
            text(
                """UPDATE yullo_qa_posts SET status=:status, body=:body,
            revision=revision+1 WHERE id=:post AND space_id=:space"""
            ),
            dict(space=space, post=post, status=status, body=body),
        )
