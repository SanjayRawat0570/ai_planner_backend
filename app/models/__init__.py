"""Import all models here so Alembic's autogenerate and Base.metadata
see them in one place.
"""
from app.models.user import User  # noqa: F401
from app.models.plan import Plan  # noqa: F401
from app.models.task import Task  # noqa: F401
from app.models.task_status_history import TaskStatusHistory  # noqa: F401
from app.models.daily_review import DailyReview  # noqa: F401
from app.models.chat_message import ChatMessage  # noqa: F401
from app.models.refresh_token import RefreshToken  # noqa: F401
