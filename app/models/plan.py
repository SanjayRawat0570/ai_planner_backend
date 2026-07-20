"""Plan model — one plan per user per calendar date."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Enum, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, GUID, generate_uuid
from app.models.enums import PlanSource


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_plan_user_date"),)

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    summary: Mapped[str] = mapped_column(String(500), default="")
    source: Mapped[PlanSource] = mapped_column(
        Enum(PlanSource, native_enum=False), default=PlanSource.generated
    )
    completion_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="plans")
    tasks = relationship(
        "Task",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="Task.order_index",
    )
    review = relationship(
        "DailyReview", back_populates="plan", uselist=False, cascade="all, delete-orphan"
    )
