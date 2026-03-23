from enum import Enum
from pydantic import BaseModel, Field


class AIPositionEnum(str, Enum):
    """AI's position in the debate."""
    for_ = "for"
    against = "against"


class VoiceGenderEnum(str, Enum):
    """Voice gender choice — mapped to an OpenAI voice server-side."""
    male = "male"
    female = "female"


VOICE_GENDER_MAP = {
    VoiceGenderEnum.male: "echo",
    VoiceGenderEnum.female: "alloy",
}


class DebateLanguageEnum(str, Enum):
    """Supported languages for realtime debate."""
    english = "english"
    hindi = "hindi"
    hinglish = "hinglish"
    tamil = "tamil"
    telugu = "telugu"
    bengali = "bengali"
    marathi = "marathi"
    urdu = "urdu"
    kannada = "kannada"
    nepali = "nepali"


LANGUAGE_INSTRUCTION_MAP = {
    DebateLanguageEnum.english: "Speak in English.",
    DebateLanguageEnum.hindi: "Speak in Hindi.",
    DebateLanguageEnum.hinglish: "Speak in Hinglish (Hindi-English mix).",
    DebateLanguageEnum.tamil: "Speak in Tamil.",
    DebateLanguageEnum.telugu: "Speak in Telugu.",
    DebateLanguageEnum.bengali: "Speak in Bengali.",
    DebateLanguageEnum.marathi: "Speak in Marathi.",
    DebateLanguageEnum.urdu: "Speak in Urdu.",
    DebateLanguageEnum.kannada: "Speak in Kannada.",
    DebateLanguageEnum.nepali: "Speak in Nepali.",
}


# ============ Request Schemas ============


class DebateSessionRequest(BaseModel):
    """Request schema for creating a realtime debate session."""

    topic: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Debate topic (e.g. 'AI will replace doctors in 10 years')",
    )
    ai_position: AIPositionEnum = Field(
        ...,
        description="AI's position: 'for' or 'against'",
    )
    voice_gender: VoiceGenderEnum = Field(
        VoiceGenderEnum.male,
        description="Voice gender: 'male' or 'female'",
    )
    language: DebateLanguageEnum = Field(
        DebateLanguageEnum.hinglish,
        description="Language for the debate",
    )


# ============ Response Schemas ============


class DebateSessionResponse(BaseModel):
    """Response schema with ephemeral key for WebRTC connection."""

    client_secret: str
    topic: str
    ai_position: str
