from enum import Enum
from pydantic import BaseModel, Field

from app.summary.schemas import LanguageEnum


class PodcastModeEnum(str, Enum):
    """Podcast conversation mode."""
    discussion = "discussion"  # Collaborative conversation
    debate = "debate"          # Opposing viewpoints


# ============ Request Schemas ============


class PodcastRequest(BaseModel):
    """Request schema for podcast generation."""

    topic: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Topic for podcast discussion (e.g. 'The future of AI in education')",
    )
    language: LanguageEnum = Field(
        LanguageEnum.english,
        description="Target language for podcast and audio",
    )
    mode: PodcastModeEnum = Field(
        PodcastModeEnum.discussion,
        description="Podcast mode: 'discussion' (collaborative) or 'debate' (opposing views)",
    )


# ============ Response Schemas ============


class PodcastResponse(BaseModel):
    """Response schema for podcast generation."""

    audio_url: str
    dialogue_text: str
    title: str
    language: str
    mode: str
    file_type: str = "podcast"
