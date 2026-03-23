from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class TopicsUpdateRequest(BaseModel):
    """Request schema for updating user's news topics."""

    topics: List[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="List of 1-5 news topics",
    )

    @field_validator("topics")
    @classmethod
    def validate_topics(cls, v: List[str]) -> List[str]:
        # Remove duplicates (case-insensitive) while preserving order
        seen = set()
        unique_topics = []
        for topic in v:
            topic_stripped = topic.strip()
            topic_lower = topic_stripped.lower()
            if topic_lower not in seen and len(topic_stripped) >= 2:
                seen.add(topic_lower)
                unique_topics.append(topic_stripped)

        if len(unique_topics) < 1:
            raise ValueError("At least 1 valid topic required (min 2 characters each)")
        if len(unique_topics) > 5:
            unique_topics = unique_topics[:5]

        return unique_topics


class TopicsResponse(BaseModel):
    """Response schema for user's topics."""

    topics: List[str]
    updated_at: Optional[datetime] = None


class NewsSummaryItem(BaseModel):
    """Single news summary in the feed."""

    topic: str
    title: Optional[str] = None
    summary_text: Optional[str] = None
    audio_url: Optional[str] = None
    success: bool = True
    error: Optional[str] = None


class DailyFeedResponse(BaseModel):
    """Response schema for daily news feed."""

    feed_date: str  # ISO date string (YYYY-MM-DD)
    summaries: List[NewsSummaryItem]
    total_topics: int
    successful_count: int
    created_at: datetime


class FeedGenerationResponse(BaseModel):
    """Response for feed generation endpoint."""

    message: str
    feed: DailyFeedResponse
    was_cached: bool = False
