"""Task model — a single time block within a plan."""
from __future__ import annotations

from datetime import time

from sqlalchemy import Enum, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, GUID, generate_uuid
from app.models.enums import AiTag, Category, Priority, TaskStatus


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=generate_uuid)
    plan_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    priority: Mapped[Priority] = mapped_column(
        Enum(Priority, native_enum=False), default=Priority.medium
    )
    category: Mapped[Category] = mapped_column(
        Enum(Category, native_enum=False), default=Category.other
    )
    ai_tag: Mapped[AiTag | None] = mapped_column(
        Enum(AiTag, native_enum=False), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, native_enum=False), default=TaskStatus.pending
    )
    order_index: Mapped[int] = mapped_column(Integer, default=0)

    plan = relationship("Plan", back_populates="tasks")
    status_history = relationship(
        "TaskStatusHistory", back_populates="task", cascade="all, delete-orphan"
    )
