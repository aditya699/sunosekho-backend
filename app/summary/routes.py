from datetime import datetime
from fastapi import APIRouter, BackgroundTasks, UploadFile, File, Form, Depends, HTTPException, Query
from typing import Optional
import logging

from app.auth.routes import get_current_user
from app.core.database import log_error
from app.summary.schemas import (
    SummaryRequest,
    VoiceEnum,
    LanguageEnum,
    CategoryFilterEnum,
    AudioSummaryItem,
    AudioSummaryDetail,
    HistoryListResponse,
    DeleteResponse,
)
from app.summary.utils import (
    get_user_history,
    get_audio_summary_by_id,
    soft_delete_audio_summary,
)
from app.tasks.schemas import TaskCreatedResponse
from app.tasks.utils import create_task
from app.tasks.runners import run_summary_generation

logger = logging.getLogger(__name__)

router = APIRouter()

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


async def parse_summary_request(
    language: LanguageEnum = Form(LanguageEnum.english),
    voice: VoiceEnum = Form(VoiceEnum.female),
    context: Optional[str] = Form(None),
) -> SummaryRequest:
    """Parse and validate form fields into SummaryRequest schema."""
    return SummaryRequest(language=language, voice=voice, context=context)


@router.post("/generate", response_model=TaskCreatedResponse, status_code=202)
async def generate_audio_summary(
    background_tasks: BackgroundTasks,
    request: SummaryRequest = Depends(parse_summary_request),
    current_user: dict = Depends(get_current_user),
    file: Optional[UploadFile] = File(None),
):
    """
    Generate an audio summary (background task).

    Returns a task_id immediately. Poll GET /api/v1/tasks/{task_id} for status and result.

    Two modes:
    - **With file**: Upload an image/PDF → OCR/Vision → LLM Summary → TTS
    - **Topic only**: Send context (e.g. "How LLMs work") → LLM Summary → TTS
    """
    if not file and not request.context:
        raise HTTPException(
            status_code=400,
            detail="Provide either a file or context (topic). Both cannot be empty.",
        )

    file_bytes = None
    file_name = None
    content_type = None

    if file:
        content_type = file.content_type or ""
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{content_type}'. Allowed: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}",
            )

        file_bytes = await file.read()
        if len(file_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024)}MB.",
            )
        file_name = file.filename

    user_id = str(current_user["_id"])
    task_id = await create_task(user_id, "summary")

    background_tasks.add_task(
        run_summary_generation,
        task_id=task_id,
        user_id=user_id,
        user_phone=current_user.get("phone", ""),
        language=request.language.value,
        voice=request.voice.value,
        context=request.context,
        file_bytes=file_bytes,
        file_name=file_name,
        content_type=content_type,
    )

    return TaskCreatedResponse(task_id=task_id)


@router.get("/history", response_model=HistoryListResponse)
async def get_history(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(10, ge=1, le=50, description="Items per page"),
    offset: int = Query(0, ge=0, description="Items to skip"),
    language: Optional[LanguageEnum] = Query(None, description="Filter by language"),
    category: Optional[CategoryFilterEnum] = Query(None, description="Filter by category: 'summary' or 'story'"),
    start_date: Optional[datetime] = Query(None, description="Filter from date (UTC)"),
    end_date: Optional[datetime] = Query(None, description="Filter to date (UTC)"),
):
    """
    Get paginated audio summary history for the authenticated user.

    - Sorted by created_at descending (newest first)
    - Optional filters: language, file_type, date range
    - Pagination: limit (1-50), offset
    """
    try:
        user_id = str(current_user["_id"])

        items, total = await get_user_history(
            user_id=user_id,
            limit=limit,
            offset=offset,
            language=language.value if language else None,
            category=category.value if category else None,
            start_date=start_date,
            end_date=end_date,
        )

        return HistoryListResponse(
            items=[
                AudioSummaryItem(
                    id=str(item["_id"]),
                    audio_url=item["audio_url"],
                    summary_text=item["summary_text"],
                    title=item.get("title", "Untitled"),
                    language=item["language"],
                    voice=item["voice"],
                    file_type=item["file_type"],
                    context=item.get("context"),
                    created_at=item["created_at"],
                )
                for item in items
            ],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + limit) < total,
        )
    except Exception as e:
        logger.error(f"Failed to get history: {e}")
        await log_error(
            e,
            "summary.get_history",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve history. Please try again.",
        )


@router.get("/history/{summary_id}", response_model=AudioSummaryDetail)
async def get_history_item(
    summary_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Get a single audio summary by ID.

    - Only returns summaries owned by the authenticated user
    - Returns 404 if not found or deleted
    """
    try:
        user_id = str(current_user["_id"])

        item = await get_audio_summary_by_id(
            summary_id=summary_id,
            user_id=user_id,
        )

        if not item:
            raise HTTPException(
                status_code=404,
                detail="Summary not found",
            )

        return AudioSummaryDetail(
            id=str(item["_id"]),
            audio_url=item["audio_url"],
            summary_text=item["summary_text"],
            title=item.get("title", "Untitled"),
            language=item["language"],
            voice=item["voice"],
            file_type=item["file_type"],
            context=item.get("context"),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get summary {summary_id}: {e}")
        await log_error(
            e,
            "summary.get_history_item",
            {"summary_id": summary_id},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve summary. Please try again.",
        )


@router.delete("/history/{summary_id}", response_model=DeleteResponse)
async def delete_history_item(
    summary_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Soft delete an audio summary.

    - Sets is_deleted=True (does not remove from database)
    - Does NOT delete Azure blob (audio file remains accessible)
    - Only the owner can delete their summaries
    """
    try:
        user_id = str(current_user["_id"])

        success = await soft_delete_audio_summary(
            summary_id=summary_id,
            user_id=user_id,
        )

        if not success:
            raise HTTPException(
                status_code=404,
                detail="Summary not found",
            )

        return DeleteResponse(
            message="Summary deleted successfully",
            id=summary_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete summary {summary_id}: {e}")
        await log_error(
            e,
            "summary.delete_history_item",
            {"summary_id": summary_id},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to delete summary. Please try again.",
        )
