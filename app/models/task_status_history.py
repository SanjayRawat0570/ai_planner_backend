"""Audit trail of every task status change.

Powers analytics like "best productive hours" by recording *when* a task
was marked done, independent of when it was scheduled.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, GUID, generate_uuid
from app.models.enums import TaskStatus


class TaskStatusHistory(Base):
    __tablename__ = "task_status_history"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=generate_uuid)
    task_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[TaskStatus] = mapped_column(Enum(TaskStatus, native_enum=False))
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    task = relationship("Task", back_populates="status_history")
