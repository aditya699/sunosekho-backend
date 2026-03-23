from pydantic import BaseModel, Field

from app.summary.schemas import VoiceEnum, LanguageEnum


# ============ Request Schemas ============


class StoryRequest(BaseModel):
    """Request schema for audio story generation."""

    prompt: str = Field(..., min_length=1, max_length=500, description="Story prompt (e.g. 'A detective story in Mumbai')")
    language: LanguageEnum = Field(LanguageEnum.english, description="Target language for story and audio")
    voice: VoiceEnum = Field(VoiceEnum.female, description="TTS voice to use")


# ============ Response Schemas ============


class StoryResponse(BaseModel):
    """Response schema for audio story generation."""

    audio_url: str
    story_text: str
    title: str
    language: str
    voice: str
    file_type: str
