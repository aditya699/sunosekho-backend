from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel


class TaskStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class TaskCreatedResponse(BaseModel):
    task_id: str
    message: str = "Task created. Poll GET /api/v1/tasks/{task_id} for status."


class TaskResponse(BaseModel):
    task_id: str
    task_type: str
    status: TaskStatus
    progress_message: Optional[str] = None
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
