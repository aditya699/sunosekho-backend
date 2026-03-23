import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from starlette.responses import JSONResponse

from app.auth.routes import get_current_user
from app.core.database import log_error
from app.news.schemas import (
    DailyFeedResponse,
    FeedGenerationResponse,
    NewsSummaryItem,
    TopicsResponse,
    TopicsUpdateRequest,
)
from app.news.utils import (
    get_today_feed,
    get_user_topics,
    update_user_topics,
)
from app.tasks.schemas import TaskCreatedResponse
from app.tasks.utils import create_task
from app.tasks.runners import run_news_feed_generation

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/topics",
    response_model=TopicsResponse,
    summary="Get User Topics",
    description="Get the authenticated user's saved news topics.",
)
async def get_topics(
    current_user: dict = Depends(get_current_user),
):
    """
    Get the current user's saved news topics.

    Returns empty list if no topics have been set yet.
    """
    try:
        user_id = str(current_user["_id"])

        result = await get_user_topics(user_id)

        if not result:
            return TopicsResponse(topics=[], updated_at=None)

        return TopicsResponse(
            topics=result.get("topics", []),
            updated_at=result.get("updated_at"),
        )

    except Exception as e:
        logger.error(f"Failed to get topics: {e}")
        await log_error(
            e,
            "news.get_topics",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve topics. Please try again.",
        )


@router.put(
    "/topics",
    response_model=TopicsResponse,
    summary="Update User Topics",
    description="Update the authenticated user's news topics (1-5 topics, min 2 chars each).",
)
async def update_topics(
    request: TopicsUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Update the current user's news topics.

    - Accepts 1-5 topics
    - Each topic must be at least 2 characters
    - Duplicates are automatically removed (case-insensitive)
    """
    try:
        user_id = str(current_user["_id"])

        result = await update_user_topics(user_id, request.topics)

        return TopicsResponse(
            topics=result.get("topics", []),
            updated_at=result.get("updated_at"),
        )

    except Exception as e:
        logger.error(f"Failed to update topics: {e}")
        await log_error(
            e,
            "news.update_topics",
            {"user_id": str(current_user["_id"]), "topics": request.topics},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update topics. Please try again.",
        )


@router.post(
    "/feed/generate",
    summary="Generate Daily Feed",
    description="Generate personalized daily news feed based on user's topics. Returns cached feed (200) or creates background task (202).",
)
async def generate_daily_feed(
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    """
    Generate the daily news feed.

    - Returns cached feed directly if already generated today (200)
    - Creates a background task for new generation (202)
    - Requires at least 1 topic to be set
    """
    try:
        user_id = str(current_user["_id"])
        today = datetime.now(UTC).date().isoformat()  # YYYY-MM-DD

        # Check for existing feed today — return directly if cached
        existing_feed = await get_today_feed(user_id, today)

        if existing_feed:
            return FeedGenerationResponse(
                message="Today's feed already generated",
                feed=DailyFeedResponse(
                    feed_date=existing_feed["feed_date"],
                    summaries=[
                        NewsSummaryItem(**s) for s in existing_feed["summaries"]
                    ],
                    total_topics=len(existing_feed["summaries"]),
                    successful_count=sum(
                        1 for s in existing_feed["summaries"] if s.get("success", True)
                    ),
                    created_at=existing_feed["created_at"],
                ),
                was_cached=True,
            )

        # Get user's topics
        topics_doc = await get_user_topics(user_id)

        if not topics_doc or not topics_doc.get("topics"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No topics configured. Please set topics first using PUT /api/v1/news/topics",
            )

        topics = topics_doc["topics"]

        # No cache — create background task
        task_id = await create_task(user_id, "news_feed")

        background_tasks.add_task(
            run_news_feed_generation,
            task_id=task_id,
            user_id=user_id,
            user_phone=current_user.get("phone", ""),
            topics=topics,
            today=today,
        )

        return JSONResponse(
            status_code=202,
            content=TaskCreatedResponse(task_id=task_id).model_dump(),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate daily feed: {e}")
        await log_error(
            e,
            "news.generate_daily_feed",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate daily feed. Please try again.",
        )


@router.get(
    "/feed/today",
    response_model=DailyFeedResponse,
    summary="Get Today's Feed",
    description="Get today's generated news feed (404 if not yet generated).",
)
async def get_today_news_feed(
    current_user: dict = Depends(get_current_user),
):
    """
    Get today's news feed.

    Returns 404 if feed hasn't been generated yet today.
    """
    try:
        user_id = str(current_user["_id"])
        today = datetime.now(UTC).date().isoformat()

        feed = await get_today_feed(user_id, today)

        if not feed:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No feed generated for today. Use POST /api/v1/news/feed/generate to create one.",
            )

        return DailyFeedResponse(
            feed_date=feed["feed_date"],
            summaries=[NewsSummaryItem(**s) for s in feed["summaries"]],
            total_topics=len(feed["summaries"]),
            successful_count=sum(
                1 for s in feed["summaries"] if s.get("success", True)
            ),
            created_at=feed["created_at"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get today's feed: {e}")
        await log_error(
            e,
            "news.get_today_news_feed",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve today's feed. Please try again.",
        )
