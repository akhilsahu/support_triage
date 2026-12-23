"""Operator-only pilot summary for explicitly selected, consenting root profiles.

Run with a read-only database role. No profile IDs or messages in output.
"""
import argparse
import asyncio
import json
import sys
from uuid import UUID

from sqlalchemy import text

from app.core.database import engine


# Anchor each profile to its first recorded publication. Editing a live profile
# changes published_at. A missing publication event must stay unmeasured.
_REPORT = text("""
WITH pilot AS (
    SELECT s.id, s.owner_user_id AS owner_id,
           s.active AND s.status = 'live' AND y.lifecycle_status = 'live' AS live,
           min(e.occurred_at) AS published
    FROM spaces s JOIN yullo_spaces y ON y.space_id = s.id
    LEFT JOIN yullo_home_events e ON e.space_id = s.id AND e.event_type = 'space.published'
        AND e.occurred_at <= now()
    WHERE s.id = ANY(CAST(:ids AS uuid[])) AND s.product = 'yullo'
        AND s.owner_user_id IS NOT NULL AND y.parent_space_id IS NULL
    GROUP BY s.id, y.lifecycle_status
), copies AS (
    SELECT DISTINCT p.id FROM pilot p JOIN yullo_home_events e ON e.space_id = p.id
    WHERE e.event_type = 'space.link_copied' AND e.occurred_at >= p.published
      AND e.occurred_at < p.published + interval '7 days' AND e.occurred_at <= now()
), replies AS (
    SELECT p.id,
        bool_or(l.timestamp < p.published + interval '7 days') AS week_one,
        bool_or(l.timestamp >= p.published + interval '7 days') AS week_two,
        bool_or(l.timestamp < p.published + interval '7 days' AND c.yullo_user_id IS NOT NULL)
            AS signed_in_week_one
    FROM pilot p JOIN chat_sessions c ON c.space_id = p.id AND c.runtime_type = 'aura'
        AND c.yullo_user_id IS DISTINCT FROM p.owner_id
    JOIN conversation_logs l ON l.space_id = p.id AND l.session_id = CAST(c.id AS text)
        AND l.runtime_type = 'aura' AND l.role = 'assistant'
    WHERE l.timestamp >= p.published AND l.timestamp < p.published + interval '14 days'
        AND l.timestamp <= now()
    GROUP BY p.id
), usage_summary AS (
    SELECT count(*) AS recorded_chat_calls_7d,
           count(*) FILTER (WHERE NOT a.ok) AS recorded_failures_7d,
           count(*) FILTER (WHERE a.cost_usd IS NULL) AS unpriced_calls_7d,
           count(*) FILTER (WHERE a.estimated) AS estimated_calls_7d,
           sum(a.cost_usd) AS known_cost_usd_7d,
           percentile_disc(0.95) WITHIN GROUP (ORDER BY a.latency_ms) AS p95_ms_7d
    FROM ai_usage_events a JOIN pilot p ON p.id = a.space_id
    WHERE a.product = 'yullo' AND a.runtime_kind = 'yullo_aura' AND a.kind = 'chat'
        AND a.created_at BETWEEN now() - interval '7 days' AND now()
), owners AS (
    SELECT count(*) AS matched_profiles, count(DISTINCT p.owner_id) AS matched_owners,
        count(DISTINCT p.owner_id) FILTER (WHERE p.live) AS live_owners,
        count(*) FILTER (WHERE p.live AND p.published IS NULL) AS live_profiles_missing_publication,
        count(DISTINCT p.owner_id) FILTER (WHERE p.published IS NOT NULL) AS published_owners,
        count(DISTINCT p.owner_id) FILTER (WHERE c.id IS NOT NULL) AS copied_week_one,
        count(DISTINCT p.owner_id) FILTER (WHERE r.week_one) AS visitor_reply_week_one,
        count(DISTINCT p.owner_id) FILTER (WHERE r.signed_in_week_one) AS signed_in_reply_week_one,
        count(DISTINCT p.owner_id) FILTER (WHERE p.published <= now() - interval '7 days') AS full_week_observed,
        count(DISTINCT p.owner_id) FILTER (WHERE p.published <= now() - interval '14 days'
            AND r.week_one) AS week_one_with_followup_window,
        count(DISTINCT p.owner_id) FILTER (WHERE p.published <= now() - interval '14 days'
            AND r.week_one AND r.week_two) AS visitor_reply_both_weeks
    FROM pilot p LEFT JOIN copies c ON c.id = p.id LEFT JOIN replies r ON r.id = p.id
)
SELECT * FROM owners CROSS JOIN usage_summary
""")


async def report(ids: list[UUID]) -> dict:
    async with engine.begin() as conn:
        await conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        await conn.exec_driver_sql("SET LOCAL statement_timeout = '15s'")
        await conn.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
        result = await conn.execute(_REPORT, {"ids": list(set(ids))})
        return {"requested_profiles": len(set(ids)), **result.mappings().one()}


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space-id", type=UUID, action="append", required=True)
    args = parser.parse_args()
    try:
        sys.stdout.write(json.dumps(await report(args.space_id), default=str, indent=2) + "\n")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
