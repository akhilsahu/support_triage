from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.database import Base


class Review(Base):
    __tablename__ = "yullo_reviews"
    __table_args__ = (UniqueConstraint("space_id", "author_id"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    space_id = Column(
        UUID(as_uuid=True), ForeignKey("yullo_spaces.space_id", ondelete="CASCADE"), nullable=False
    )
    author_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    first_name = Column(String(50), nullable=True)
    rating = Column(SmallInteger, nullable=False)
    comment = Column(String(1500), nullable=False)
    reply = Column(String(1500), nullable=False, default="")
    hidden = Column(Boolean, nullable=False, default=False)
    revision = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReviewReport(Base):
    __tablename__ = "yullo_review_reports"
    review_id = Column(
        UUID(as_uuid=True), ForeignKey("yullo_reviews.id", ondelete="CASCADE"), primary_key=True
    )
    reporter_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    reason = Column(String(40), nullable=False)
