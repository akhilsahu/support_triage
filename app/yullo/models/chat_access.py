"""Persistent observations of authorized Aura session access."""
from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import INET, UUID

from app.core.database import Base


class YulloChatAccess(Base):
    __tablename__ = "yullo_chat_access"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    ip_address = Column(INET, nullable=True)
    observed_at = Column(DateTime(timezone=True), nullable=False)
    logged_in = Column(Boolean, nullable=False)

    __table_args__ = (Index("ix_yullo_chat_access_latest", "session_id", "observed_at", "id"),)
