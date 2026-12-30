"""Storage contract and PostgreSQL adapter for site-wide traffic, separate from chats."""
from datetime import date
from typing import Protocol

from sqlalchemy import text


class TrafficStore(Protocol):
    async def record(self, view: dict) -> None:
        ...

    async def report(self, start: date, end: date) -> dict:
        ...


class PostgresTraffic:
    def __init__(self, db):
        self.db = db

    async def record(self, view):
        # Repeated visibility updates can arrive out of order. Never double-count a view.
        await self.db.execute(
            text(
                """
            INSERT INTO yullo_site_views AS v
                (id,visitor,page,source,country,region,city,device,browser,platform,seconds)
            VALUES (:id,:visitor,:page,:source,:country,:region,:city,:device,:browser,:platform,:seconds)
            ON CONFLICT(id) DO UPDATE SET
                seconds=greatest(v.seconds, least(excluded.seconds,
                    floor(extract(epoch FROM now()-v.opened))::int + 2)), seen=now()
            WHERE v.visitor=excluded.visitor AND v.page=excluded.page AND v.opened>now()-interval '1 day'
        """
            ),
            view,
        )
        # Bounded cleanup on new visits, without adding a scheduler dependency.
        if not view["seconds"]:
            await self.db.execute(
                text(
                    """
                DELETE FROM yullo_site_views WHERE id IN (
                    SELECT id FROM yullo_site_views WHERE opened < now()-interval '90 days'
                    ORDER BY opened LIMIT 100
                )
            """
                )
            )

    async def report(self, start, end):
        active = await self.db.scalar(
            text(
                """
            SELECT count(distinct visitor) FROM yullo_site_views
            WHERE seen >= now()-interval '5 minutes'
        """
            )
        )
        rows = (
            await self.db.execute(
                text(
                    """
            WITH visits AS (
                SELECT page,visitor,seconds,source,device,browser,platform,
                    coalesce(country,'Unknown') AS country,
                    coalesce(city || ', ' || concat_ws(' · ',region,country),'Unknown') AS city,
                    to_char(opened AT TIME ZONE 'UTC','YYYY-MM-DD') AS day,
                    CASE WHEN opened-lag(opened) OVER w < interval '30 minutes'
                        THEN lag(page) OVER w || ' → ' || page END AS journey
                FROM yullo_site_views
                WHERE opened >= (CAST(:start AS date)::timestamp AT TIME ZONE 'UTC')
                  AND opened < ((CAST(:end AS date)+1)::timestamp AT TIME ZONE 'UTC')
                WINDOW w AS (PARTITION BY visitor ORDER BY opened,id)
            ), top_city AS (
                SELECT DISTINCT ON (page) page, city
                FROM visits WHERE city <> 'Unknown'
                GROUP BY page,city ORDER BY page,count(*) DESC,city
            ), counts AS (
                SELECT dimension, label, count(*) AS views, count(distinct visitor) FILTER (WHERE dimension IN ('pages','total')) AS visitors,
                       round(avg(seconds))::int AS seconds
                FROM visits CROSS JOIN LATERAL (VALUES
                    ('total','All'),('pages',page),('days',day),('countries',country),
                    ('cities',city),('sources',source),('devices',device),('browsers',browser),
                    ('systems',platform),('journeys',journey)
                ) AS breakdown(dimension,label)
                WHERE label IS NOT NULL GROUP BY dimension,label
            ), ranked AS (
                SELECT *,row_number() OVER (PARTITION BY dimension ORDER BY views DESC,label) AS position
                FROM counts
            )
            SELECT ranked.*,top_city.city FROM ranked
            LEFT JOIN top_city ON dimension='pages' AND label=top_city.page
            WHERE dimension IN ('pages','days') OR position<=10
            ORDER BY dimension,position
        """
                ),
                dict(start=start, end=end),
            )
        ).mappings()
        report = {"active": active}
        for row in rows:
            metric = {key: row[key] for key in ("label", "views")}
            if row["dimension"] in ("pages", "total"):
                metric.update(visitors=row["visitors"], seconds=row["seconds"])
            if row["dimension"] == "pages":
                metric["city"] = row["city"]
            report.setdefault(row["dimension"], []).append(metric)
        return report
