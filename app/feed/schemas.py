from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from enum import Enum

from app.summary.schemas import LanguageEnum, CategoryFilterEnum


class FeedSortEnum(str, Enum):
    """Sort options for the community feed."""
    recent = "recent"
    popular = "popular"


# ============ Request Schemas ============


class TogglePublicRequest(BaseModel):
    """Request schema for toggling content visibility."""
    is_public: bool = Field(..., description="Set to true to share, false to unshare")


# ============ Response Schemas ============


class TogglePublicResponse(BaseModel):
    """Response schema for toggle operation."""
    id: str
    is_public: bool
    message: str


class LikeResponse(BaseModel):
    """Response schema for like/unlike operation."""
    id: str
    liked: bool
    like_count: int


class FeedItem(BaseModel):
    """Single item in the community feed."""
    id: str
    audio_url: str
    summary_text: str
    title: str
    language: str
    voice: str
    file_type: str
    context: Optional[str] = None
    created_at: datetime
    shared_at: datetime
    creator_name: Optional[str] = None
    like_count: int = 0
    is_liked: bool = False


class FeedListResponse(BaseModel):
    """Paginated community feed response."""
    items: List[FeedItem]
    total: int
    limit: int
    offset: int
    has_more: bool


class UserSharedItem(BaseModel):
    """Item in user's own shared content list."""
    id: str
    title: str
    file_type: str
    language: str
    is_public: bool
    shared_at: Optional[datetime] = None
    created_at: datetime


class UserSharedListResponse(BaseModel):
    """Response for user's own shared content."""
    items: List[UserSharedItem]
    total: int
