import base64
import logging
from openai import AsyncOpenAI, BadRequestError
from app.core.config import settings
from app.core.database import log_error
from app.core.rate_limit import LLM_CONTENT_SEMAPHORE, LLM_TITLE_SEMAPHORE
from app.core.prompts import (
    TITLE_INSTRUCTIONS,
    get_summary_instructions,
    get_story_instructions,
    get_podcast_base_instructions,
    get_podcast_debate_format,
    get_podcast_discussion_format,
    get_podcast_style_instructions,
    get_podcast_user_prompt,
)

logger = logging.getLogger(__name__)


class ContentPolicyViolationError(Exception):
    """Raised when OpenAI rejects content due to policy violation."""
    def __init__(self, message: str = "This is not an appropriate query"):
        self.message = message
        super().__init__(self.message)

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


async def generate_summary(
    language: str,
    text: str | None = None,
    image_bytes: bytes | None = None,
    content_type: str | None = None,
    context: str | None = None,
) -> str:
    """
    Generate an audio-friendly summary using GPT-5 mini (Responses API).
    Accepts either text or image input (or both).
    """
    try:
        client = _get_client()
        instructions = get_summary_instructions(language, context)

        # Build input based on what was provided
        content_parts: list[dict] = []

        if text:
            content_parts.append({
                "type": "input_text",
                "text": f"Summarize the following content:\n\n{text}",
            })

        if image_bytes and content_type:
            image_base64 = base64.b64encode(image_bytes).decode("utf-8")
            image_prompt = "Analyze and summarize the content of this image."
            if context:
                image_prompt = f"The user uploaded this image with the following context: \"{context}\". Use this context to guide your summary of the image."
            content_parts.append({
                "type": "input_text",
                "text": image_prompt,
            })
            content_parts.append({
                "type": "input_image",
                "image_url": f"data:{content_type};base64,{image_base64}",
            })

        if not content_parts:
            raise ValueError("Either text or image_bytes must be provided")

        async with LLM_CONTENT_SEMAPHORE:
            response = await client.responses.create(
                model="gpt-5-mini",
                instructions=instructions,
                input=[{"role": "user", "content": content_parts}],
                reasoning={"effort": "low"},
                text={"verbosity": "medium"},
                tools=[{"type": "web_search"}],
                tool_choice="required",
            )

        return response.output_text

    except BadRequestError as e:
        if "content_policy_violation" in str(e) or (hasattr(e, 'code') and e.code == 'content_policy_violation'):
            logger.warning(f"Content policy violation in generate_summary: {e}")
            raise ContentPolicyViolationError()
        logger.error(f"OpenAI BadRequest in generate_summary: {e}")
        await log_error(e, "llm.generate_summary")
        raise
    except Exception as e:
        logger.error(f"LLM summarization failed: {e}")
        await log_error(e, "llm.generate_summary")
        raise


async def generate_title(summary_text: str) -> str:
    """
    Generate a short, crisp title for a summary.
    """
    try:
        client = _get_client()

        async with LLM_TITLE_SEMAPHORE:
            response = await client.responses.create(
                model="gpt-5-nano",
                instructions=TITLE_INSTRUCTIONS,
                input=[{"role": "user", "content": summary_text}],
                reasoning={"effort": "low"},
            )

        return response.output_text.strip()

    except BadRequestError as e:
        if "content_policy_violation" in str(e) or (hasattr(e, 'code') and e.code == 'content_policy_violation'):
            logger.warning(f"Content policy violation in generate_title: {e}")
            raise ContentPolicyViolationError()
        logger.error(f"OpenAI BadRequest in generate_title: {e}")
        await log_error(e, "llm.generate_title")
        raise
    except Exception as e:
        logger.error(f"Title generation failed: {e}")
        await log_error(e, "llm.generate_title")
        raise


async def generate_story_text(prompt: str, language: str) -> str:
    """
    Generate a creative story using GPT-5 mini with structured generation.
    The story follows a 5-part structure with specific paragraph counts
    to ensure predictable audio length (~10-12 minutes).
    Output uses <p> tags for reliable paragraph parsing.
    """
    try:
        client = _get_client()

        instructions = get_story_instructions(language)

        async with LLM_CONTENT_SEMAPHORE:
            response = await client.responses.create(
                model="gpt-5-mini",
                instructions=instructions,
                input=[{"role": "user", "content": f"Write a story about: {prompt}"}],
                reasoning={"effort": "medium"},
                text={"verbosity": "high"},
            )

        return response.output_text

    except BadRequestError as e:
        if "content_policy_violation" in str(e) or (hasattr(e, 'code') and e.code == 'content_policy_violation'):
            logger.warning(f"Content policy violation in generate_story_text: {e}")
            raise ContentPolicyViolationError()
        logger.error(f"OpenAI BadRequest in generate_story_text: {e}")
        await log_error(e, "llm.generate_story_text")
        raise
    except Exception as e:
        logger.error(f"Story generation failed: {e}")
        await log_error(e, "llm.generate_story_text")
        raise


async def generate_podcast_dialogue(topic: str, language: str, mode: str = "discussion") -> str:
    """
    Generate a two-speaker podcast dialogue using GPT-5 mini with web search.
    Uses <speaker1> and <speaker2> tags for reliable parsing.
    Speaker 1 = male voice (onyx), Speaker 2 = female voice (nova).
    Target: ~20-25 exchanges for ~15-20 minutes of audio.

    Args:
        topic: The topic for the podcast
        language: Target language for the podcast
        mode: "discussion" (collaborative) or "debate" (opposing views)
    """
    try:
        client = _get_client()

        base_instructions = get_podcast_base_instructions(language)
        format_instructions = get_podcast_debate_format() if mode == "debate" else get_podcast_discussion_format()
        style_instructions = get_podcast_style_instructions()
        instructions = base_instructions + format_instructions + style_instructions

        user_prompt = get_podcast_user_prompt(topic, mode)

        async with LLM_CONTENT_SEMAPHORE:
            response = await client.responses.create(
                model="gpt-5-mini",
                instructions=instructions,
                input=[{"role": "user", "content": user_prompt}],
                reasoning={"effort": "medium"},
                text={"verbosity": "high"},
                tools=[{"type": "web_search"}],
                tool_choice="required",
            )

        return response.output_text

    except BadRequestError as e:
        if "content_policy_violation" in str(e) or (hasattr(e, 'code') and e.code == 'content_policy_violation'):
            logger.warning(f"Content policy violation in generate_podcast_dialogue: {e}")
            raise ContentPolicyViolationError()
        logger.error(f"OpenAI BadRequest in generate_podcast_dialogue: {e}")
        await log_error(e, "llm.generate_podcast_dialogue")
        raise
    except Exception as e:
        logger.error(f"Podcast dialogue generation failed: {e}")
        await log_error(e, "llm.generate_podcast_dialogue")
        raise
