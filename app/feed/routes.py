from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional
import logging

from app.auth.routes import get_current_user
from app.core.database import log_error
from app.summary.schemas import LanguageEnum, CategoryFilterEnum
from app.feed.schemas import (
    FeedItem,
    FeedListResponse,
    FeedSortEnum,
    LikeResponse,
    TogglePublicRequest,
    TogglePublicResponse,
    UserSharedItem,
    UserSharedListResponse,
)
from app.feed.utils import (
    toggle_content_visibility,
    toggle_like,
    get_community_feed,
    get_user_shared_content,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.patch(
    "/share/{summary_id}",
    response_model=TogglePublicResponse,
    summary="Toggle Content Visibility",
    description="Share or unshare your audio content to/from the community feed.",
)
async def toggle_share(
    summary_id: str,
    request: TogglePublicRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Toggle an audio content item's public/private visibility.
    Only the content owner can toggle.
    """
    try:
        user_id = str(current_user["_id"])

        result = await toggle_content_visibility(
            summary_id=summary_id,
            user_id=user_id,
            is_public=request.is_public,
        )

        if not result:
            raise HTTPException(
                status_code=404,
                detail="Content not found or you don't have permission to modify it.",
            )

        action = "shared to" if request.is_public else "removed from"
        return TogglePublicResponse(
            id=summary_id,
            is_public=request.is_public,
            message=f"Content {action} community feed.",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to toggle share for {summary_id}: {e}")
        await log_error(
            e,
            "feed.toggle_share",
            {"summary_id": summary_id, "user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to update sharing status. Please try again.",
        )


@router.post(
    "/like/{summary_id}",
    response_model=LikeResponse,
    summary="Like / Unlike Content",
    description="Toggle like on a public content item.",
)
async def like_content(
    summary_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Toggle like on a public feed item. If already liked, unlikes it."""
    try:
        user_id = str(current_user["_id"])

        result = await toggle_like(
            summary_id=summary_id,
            user_id=user_id,
        )

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Content not found or is not public.",
            )

        return LikeResponse(
            id=summary_id,
            liked=result["liked"],
            like_count=result["like_count"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to toggle like for {summary_id}: {e}")
        await log_error(
            e,
            "feed.like_content",
            {"summary_id": summary_id, "user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to update like. Please try again.",
        )


@router.get(
    "/",
    response_model=FeedListResponse,
    summary="Browse Community Feed",
    description="Browse public audio content shared by the community.",
)
async def browse_feed(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=50, description="Items per page"),
    offset: int = Query(0, ge=0, description="Items to skip"),
    file_type: Optional[CategoryFilterEnum] = Query(None, description="Filter by content type"),
    language: Optional[LanguageEnum] = Query(None, description="Filter by language"),
    sort_by: FeedSortEnum = Query(FeedSortEnum.recent, description="Sort by recent or popular"),
):
    """
    Get the community feed - paginated list of public audio content.
    Sorted by most recently shared (default) or most liked.
    Shows creator name and like status for current user.
    """
    try:
        user_id = str(current_user["_id"])

        items, total = await get_community_feed(
            limit=limit,
            offset=offset,
            file_type=file_type.value if file_type else None,
            language=language.value if language else None,
            sort_by=sort_by.value,
            current_user_id=user_id,
        )

        return FeedListResponse(
            items=[
                FeedItem(
                    id=str(item["_id"]),
                    audio_url=item["audio_url"],
                    summary_text=item["summary_text"],
                    title=item.get("title", "Untitled"),
                    language=item["language"],
                    voice=item["voice"],
                    file_type=item["file_type"],
                    context=item.get("context"),
                    created_at=item["created_at"],
                    shared_at=item["shared_at"],
                    creator_name=item.get("creator_name", "Anonymous"),
                    like_count=item.get("like_count", 0),
                    is_liked=item.get("is_liked", False),
                )
                for item in items
            ],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + limit) < total,
        )

    except Exception as e:
        logger.error(f"Failed to get community feed: {e}")
        await log_error(
            e,
            "feed.browse_feed",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve community feed. Please try again.",
        )


@router.get(
    "/my-shares",
    response_model=UserSharedListResponse,
    summary="My Shared Content",
    description="View content you have shared to the community feed.",
)
async def get_my_shared_content(
    current_user: dict = Depends(get_current_user),
):
    """Get list of content the current user has shared publicly."""
    try:
        user_id = str(current_user["_id"])
        items, total = await get_user_shared_content(user_id)

        return UserSharedListResponse(
            items=[
                UserSharedItem(
                    id=str(item["_id"]),
                    title=item.get("title", "Untitled"),
                    file_type=item["file_type"],
                    language=item["language"],
                    is_public=item.get("is_public", False),
                    shared_at=item.get("shared_at"),
                    created_at=item["created_at"],
                )
                for item in items
            ],
            total=total,
        )

    except Exception as e:
        logger.error(f"Failed to get shared content: {e}")
        await log_error(
            e,
            "feed.get_my_shared_content",
            {"user_id": str(current_user["_id"])},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve your shared content. Please try again.",
        )
