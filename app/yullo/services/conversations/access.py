"""Record request observations after the caller authorizes the session."""
from datetime import datetime, timezone
from ipaddress import ip_address
from uuid import UUID

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import client_ip
from app.yullo.models.chat_access import YulloChatAccess


def record_chat_access(db: AsyncSession, *, session_id: UUID, request: Request | None, logged_in: bool):
    if request is None:
        return
    try:
        address = str(ip_address(client_ip(request)))
    except ValueError:
        address = None
    db.add(YulloChatAccess(session_id=session_id, ip_address=address,
                           observed_at=datetime.now(timezone.utc), logged_in=logged_in))


def latest_chat_access(session_id):
    return (select(YulloChatAccess).where(YulloChatAccess.session_id == session_id)
            .order_by(YulloChatAccess.observed_at.desc(), YulloChatAccess.id.desc()).limit(1))
