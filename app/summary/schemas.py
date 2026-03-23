from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from enum import Enum


class VoiceEnum(str, Enum):
    male = "onyx"
    female = "nova"


class LanguageEnum(str, Enum):
    english = "english"
    hindi = "hindi"
    bengali = "bengali"
    tamil = "tamil"
    telugu = "telugu"
    marathi = "marathi"
    gujarati = "gujarati"
    kannada = "kannada"
    malayalam = "malayalam"
    punjabi = "punjabi"
    urdu = "urdu"
    nepali = "nepali"


class CategoryFilterEnum(str, Enum):
    """Category filter options for history endpoint."""
    summary = "summary"  # Matches file_type: pdf, image, topic
    story = "story"      # Matches file_type: story
    podcast = "podcast"  # Matches file_type: podcast


# ============ Request Schemas ============


class SummaryRequest(BaseModel):
    """Request schema for audio summary generation (non-file fields)."""

    language: LanguageEnum = Field(LanguageEnum.english, description="Target language for summary and audio")
    voice: VoiceEnum = Field(VoiceEnum.female, description="TTS voice to use")
    context: Optional[str] = Field(None, max_length=1000, description="Topic or additional context (e.g. 'How LLMs work'). Used as primary input when no file is uploaded.")


# ============ Response Schemas ============


class SummaryResponse(BaseModel):
    """Response schema for audio summary generation."""

    audio_url: str
    summary_text: str
    title: str
    language: str
    voice: str
    file_type: str


# ============ History Response Schemas ============


class AudioSummaryItem(BaseModel):
    """Single audio summary item in history list."""

    id: str
    audio_url: str
    summary_text: str
    title: str
    language: str
    voice: str
    file_type: str
    context: Optional[str] = None
    created_at: datetime


class AudioSummaryDetail(AudioSummaryItem):
    """Detailed audio summary with updated_at timestamp."""

    updated_at: datetime


class HistoryListResponse(BaseModel):
    """Paginated history list response."""

    items: List[AudioSummaryItem]
    total: int
    limit: int
    offset: int
    has_more: bool


class DeleteResponse(BaseModel):
    """Response for delete operation."""

    message: str
    id: str
