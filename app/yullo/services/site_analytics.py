"""Storage contract and PostgreSQL adapter for site-wide traffic, separate from chats."""
from datetime import date
from typing import Protocol

from sqlalchemy import text


class TrafficStore(Protocol):
    async def record(self, view: dict) -> None:
        ...

    async def report(self, start: date, end: date, session_page: int = 1) -> dict:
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
                (id,visitor,page,source,country,region,city,device,browser,platform,seconds,signed_in,account_id,network)
            VALUES (:id,:visitor,:page,:source,:country,:region,:city,:device,:browser,:platform,:seconds,:signed_in,:account_id,CAST(CAST(:network AS text) AS cidr))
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

    async def report(self, start, end, session_page=1):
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
                SELECT page,visitor,seconds,source,device,browser,platform,opened,signed_in,
                    first_value(opened) OVER w AS entry_time,
                    first_value(source) OVER w AS entry_source,
                    first_value(signed_in) OVER w AS entry_signed_in,
                    coalesce(country,'Unknown') AS country,
                    coalesce(city || ', ' || concat_ws(' · ',region,country),'Unknown') AS city,
                    to_char(opened AT TIME ZONE 'UTC','YYYY-MM-DD') AS day,
                    CASE WHEN opened-lag(opened) OVER w < interval '30 minutes'
                        THEN lag(page) OVER w || ' → ' || page END AS journey
                FROM yullo_site_views
                WHERE opened >= (CAST(:start AS date)::timestamp AT TIME ZONE 'UTC')
                  AND opened < ((CAST(:end AS date)+1)::timestamp AT TIME ZONE 'UTC')
                WINDOW w AS (PARTITION BY visitor ORDER BY opened,id)
            ), entrances AS (
                -- One first observed visit per tab in the report range. Referrers can
                -- disappear on login or persist across several client-side routes.
                SELECT visitor, CASE
                    WHEN entry_source ~ '(^|[.])(x[.]com|twitter[.]com|t[.]co)$' THEN 'X'
                    WHEN entry_source ~ '(^|[.])(instagram[.]com|instagr[.]am)$' THEN 'Instagram'
                    WHEN entry_source ~ '(^|[.])(facebook[.]com|fb[.]com|fb[.]me)$' THEN 'Facebook'
                    WHEN entry_source ~ '(^|[.])(linkedin[.]com|lnkd[.]in)$' THEN 'LinkedIn'
                    WHEN entry_source IN ('Direct','') OR entry_source IS NULL THEN 'Direct or unknown'
                    ELSE 'Other referrals' END AS channel,
                    bool_or(page='/yullo/features/profile-guides') AS guide,
                    bool_or(page='/yullo/auth') AS auth_page,
                    bool_or(entry_signed_in IS FALSE AND signed_in IS TRUE
                            AND opened > entry_time) AS login
                FROM visits WHERE opened < entry_time + interval '30 minutes'
                GROUP BY visitor,entry_source
            ), country_city AS (
                SELECT DISTINCT ON (country) country,city
                FROM visits WHERE city <> 'Unknown'
                GROUP BY country,city ORDER BY country,count(*) DESC,city
            ), top_city AS (
                SELECT DISTINCT ON (page) page, city
                FROM visits WHERE city <> 'Unknown'
                GROUP BY page,city ORDER BY page,count(*) DESC,city
            ), counts AS (
                SELECT dimension, label, count(*) AS views, count(distinct visitor) FILTER (WHERE dimension IN ('pages','total','countries')) AS visitors,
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
            SELECT dimension,label,views,visitors,seconds,position,
                coalesce(top_city.city,country_city.city) AS city,
                NULL::bigint AS guides,NULL::bigint AS auth_pages,NULL::bigint AS logins
            FROM ranked
            LEFT JOIN top_city ON dimension='pages' AND label=top_city.page
            LEFT JOIN country_city ON dimension='countries' AND label=country_city.country
            WHERE dimension IN ('pages','days','countries') OR position<=10
            UNION ALL
            SELECT 'channels',channel,count(*),NULL,NULL,0,NULL,
                count(*) FILTER (WHERE guide),count(*) FILTER (WHERE auth_page),
                count(*) FILTER (WHERE login)
            FROM entrances GROUP BY channel
            ORDER BY dimension,position,views DESC,label
        """
                ),
                dict(start=start, end=end),
            )
        ).mappings()
        report = {"active": active}
        for row in rows:
            if row["dimension"] == "channels":
                report.setdefault("channels", []).append({
                    "label": row["label"], "tabs": row["views"], "guides": row["guides"],
                    "auth_pages": row["auth_pages"], "logins": row["logins"],
                })
                continue
            metric = {key: row[key] for key in ("label", "views")}
            if row["dimension"] in ("pages", "total", "countries"):
                metric.update(visitors=row["visitors"], seconds=row["seconds"])
            if row["dimension"] in ("pages", "countries"):
                metric["city"] = row["city"]
            report.setdefault(row["dimension"], []).append(metric)
        sessions = await self._sessions(start, end, session_page)
        report["sessions"] = sessions[:20]
        report["has_more_sessions"] = len(sessions) > 20
        return report

    async def _sessions(self, start, end, page):
        # Split at identity boundaries, including login/logout within one tab.
        result = await self.db.execute(text("""
            WITH marked AS (
                SELECT id,visitor,opened,seen,seconds,page,signed_in,account_id,
                    country,region,city,network,device,browser,platform,
                    CASE WHEN opened - lag(seen) OVER w < interval '30 minutes'
                         AND signed_in IS NOT DISTINCT FROM lag(signed_in) OVER w
                         AND account_id IS NOT DISTINCT FROM lag(account_id) OVER w
                    THEN 0 ELSE 1 END AS boundary
                FROM yullo_site_views
                WHERE opened >= (CAST(:start AS date)::timestamp AT TIME ZONE 'UTC')
                  AND opened < ((CAST(:end AS date)+1)::timestamp AT TIME ZONE 'UTC')
                WINDOW w AS (PARTITION BY visitor ORDER BY opened,id)
            ), visits AS (
                SELECT *,sum(boundary) OVER (
                    PARTITION BY visitor ORDER BY opened,id ROWS UNBOUNDED PRECEDING
                ) AS session_no FROM marked
            ), recent AS (
                SELECT visitor,session_no,signed_in,account_id,min(opened) AS started,max(seen) AS last_seen
                FROM visits GROUP BY visitor,session_no,signed_in,account_id
                ORDER BY started DESC,visitor,session_no LIMIT 21 OFFSET :skip
            )
            SELECT r.started,r.last_seen,r.signed_in,r.account_id,u.full_name,
                floor(extract(epoch FROM r.last_seen-r.started))::int AS elapsed,
                timeline.pages
            FROM recent r
            LEFT JOIN users u ON u.id=r.account_id
            JOIN (
                SELECT visitor,session_no,jsonb_agg(jsonb_build_object(
                    'path',page,'opened',opened,'seconds',seconds,
                    'country',country,'region',region,'city',city,'network',network::text,
                    'device',device,'browser',browser,'platform',platform
                ) ORDER BY opened,id) AS pages
                FROM visits JOIN recent USING(visitor,session_no)
                GROUP BY visitor,session_no
            ) timeline USING(visitor,session_no)
            ORDER BY r.started DESC,r.visitor,r.session_no
        """), dict(start=start, end=end, skip=(page-1)*20))
        return [dict(row) for row in result.mappings()]
