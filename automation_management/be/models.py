from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.core.database import Base


class Bot(Base):
    __tablename__ = "yullo_bots"
    id = Column(UUID, ForeignKey("yullo_spaces.space_id"), primary_key=True)
    owner_id = Column(UUID, ForeignKey("users.id"), nullable=False)
    kind = Column(Text, nullable=False)
    config = Column(JSONB, nullable=False)
    revision = Column(Integer, default=1)
    active = Column(Boolean, default=False)
    next_run = Column(DateTime(timezone=True), server_default=func.now())


class Run(Base):
    __tablename__ = "yullo_bot_runs"
    id = Column(UUID, primary_key=True, default=uuid4)
    bot_id = Column(UUID, ForeignKey("yullo_bots.id"), nullable=False)
    created = Column(DateTime(timezone=True), server_default=func.now())
    started = Column(DateTime(timezone=True))
    finished = Column(DateTime(timezone=True))
    state = Column(Text, default="queued")
    message = Column(Text)
    evidence = Column(JSONB)
    fingerprint = Column(Text)
    draft = Column(JSONB)
    model = Column(Text)
    tokens = Column(Integer)
    revision = Column(Integer, default=1)
    post_id = Column(UUID, ForeignKey("yullo_spaces.space_id"))
