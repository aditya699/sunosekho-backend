import logging
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.auth.routes import get_current_user
from app.core.config import settings
from app.core.database import get_db, log_error
from app.core.rate_limit import REALTIME_SEMAPHORE
from app.core.prompts import get_debate_session_instructions
from app.debate.schemas import (
    DebateSessionRequest,
    DebateSessionResponse,
    VOICE_GENDER_MAP,
    LANGUAGE_INSTRUCTION_MAP,
)

logger = logging.getLogger(__name__)

router = APIRouter()

OPENAI_REALTIME_URL = "https://api.openai.com/v1/realtime/client_secrets"


@router.post("/session", response_model=DebateSessionResponse)
async def create_debate_session(
    request: DebateSessionRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Create a realtime debate session.

    Generates an ephemeral key from OpenAI so the Flutter app
    can connect directly to OpenAI's Realtime API via WebRTC.
    The backend is NOT involved in audio streaming.
    """
    try:
        # --- Build session config ---
        language_instruction = LANGUAGE_INSTRUCTION_MAP[request.language]
        voice = VOICE_GENDER_MAP[request.voice_gender]

        instructions = get_debate_session_instructions(
            request.ai_position.value.upper(), request.topic, language_instruction
        )

        session_config = {
            "session": {
                "type": "realtime",
                "model": "gpt-realtime",
                "instructions": instructions,
                "audio": {
                    "output": {
                        "voice": voice,
                    }
                },
            }
        }

        # --- Call OpenAI Realtime API ---
        async with REALTIME_SEMAPHORE:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    OPENAI_REALTIME_URL,
                    headers={
                        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json=session_config,
                )

        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="OpenAI rate limit reached. Please try again shortly.",
            )

        if response.status_code != 200:
            logger.error(
                f"OpenAI realtime API error: {response.status_code} - {response.text}"
            )
            raise HTTPException(
                status_code=502,
                detail="Failed to create debate session. Please try again.",
            )

        data = response.json()
        client_secret = data.get("value")

        if not client_secret:
            logger.error(f"Unexpected OpenAI response structure: {data}")
            raise HTTPException(
                status_code=502,
                detail="Failed to create debate session. Please try again.",
            )

        # --- Log session for cost tracking (non-blocking on failure) ---
        try:
            db = await get_db()
            await db.debate_sessions.insert_one({
                "user_id": str(current_user["_id"]),
                "user_phone": current_user.get("phone"),
                "topic": request.topic,
                "ai_position": request.ai_position.value,
                "voice_gender": request.voice_gender.value,
                "language": request.language.value,
                "created_at": datetime.now(timezone.utc),
            })
        except Exception as log_err:
            logger.error(f"Failed to log debate session: {log_err}")
            await log_error(
                log_err,
                "debate.log_session",
                {"user_phone": current_user.get("phone")},
            )

        return DebateSessionResponse(
            client_secret=client_secret,
            topic=request.topic,
            ai_position=request.ai_position.value,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Debate session creation failed: {e}")
        await log_error(
            e,
            "debate.create_session",
            {"user_phone": current_user.get("phone"), "topic": request.topic},
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to create debate session. Please try again.",
        )
