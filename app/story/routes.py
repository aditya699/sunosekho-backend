import logging
from fastapi import APIRouter, BackgroundTasks, Depends

from app.auth.routes import get_current_user
from app.story.schemas import StoryRequest
from app.tasks.schemas import TaskCreatedResponse
from app.tasks.utils import create_task
from app.tasks.runners import run_story_generation

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/generate", response_model=TaskCreatedResponse, status_code=202)
async def generate_audio_story(
    background_tasks: BackgroundTasks,
    request: StoryRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate an audio story from a prompt (background task).

    Returns a task_id immediately. Poll GET /api/v1/tasks/{task_id} for status and result.

    - User provides a creative prompt (e.g. "A detective story in Mumbai")
    - AI generates a structured story (~10-12 minutes audio)
    """
    user_id = str(current_user["_id"])
    task_id = await create_task(user_id, "story")

    background_tasks.add_task(
        run_story_generation,
        task_id=task_id,
        user_id=user_id,
        user_phone=current_user.get("phone", ""),
        prompt=request.prompt,
        language=request.language.value,
        voice=request.voice.value,
    )

    return TaskCreatedResponse(task_id=task_id)
