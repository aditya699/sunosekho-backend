import logging
from fastapi import APIRouter, BackgroundTasks, Depends

from app.auth.routes import get_current_user
from app.podcast.schemas import PodcastRequest
from app.tasks.schemas import TaskCreatedResponse
from app.tasks.utils import create_task
from app.tasks.runners import run_podcast_generation

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/generate", response_model=TaskCreatedResponse, status_code=202)
async def generate_podcast(
    background_tasks: BackgroundTasks,
    request: PodcastRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate a two-speaker podcast on the given topic (background task).

    Returns a task_id immediately. Poll GET /api/v1/tasks/{task_id} for status and result.

    - AI generates natural conversation between two hosts
    - Speaker 1 (male voice) and Speaker 2 (female voice)
    - Modes: "discussion" (collaborative) or "debate" (opposing views)
    """
    user_id = str(current_user["_id"])
    task_id = await create_task(user_id, "podcast")

    background_tasks.add_task(
        run_podcast_generation,
        task_id=task_id,
        user_id=user_id,
        user_phone=current_user.get("phone", ""),
        topic=request.topic,
        language=request.language.value,
        mode=request.mode.value,
    )

    return TaskCreatedResponse(task_id=task_id)
