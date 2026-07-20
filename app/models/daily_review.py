"""AI-generated end-of-day review (Phase 3). Schema defined now so the
table exists from the first migration."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, GUID, generate_uuid


class DailyReview(Base):
    __tablename__ = "daily_reviews"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=generate_uuid)
    plan_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("plans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    went_well: Mapped[str] = mapped_column(Text, default="")
    to_improve: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    plan = relationship("Plan", back_populates="review")
