from fastapi import APIRouter, Depends, HTTPException

from app.auth.routes import get_current_user
from app.tasks.schemas import TaskResponse
from app.tasks.utils import get_task

router = APIRouter()


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task_status(
    task_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Poll task status.

    Returns current status, progress message, and result when completed.
    Only returns tasks belonging to the authenticated user.
    """
    user_id = str(current_user["_id"])
    task = await get_task(task_id, user_id)

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return TaskResponse(
        task_id=str(task["_id"]),
        task_type=task["task_type"],
        status=task["status"],
        progress_message=task.get("progress_message"),
        result=task.get("result"),
        error=task.get("error"),
        created_at=task["created_at"],
        updated_at=task["updated_at"],
    )
