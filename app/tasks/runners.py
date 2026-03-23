import asyncio
import logging
import re

from app.core.database import log_error
from app.core.rate_limit import TTS_SEMAPHORE
from app.services.llm import (
    ContentPolicyViolationError,
    generate_podcast_dialogue,
    generate_story_text,
    generate_summary,
    generate_title,
)
from app.services.ocr import extract_text_from_pdf
from app.services.storage import upload_file
from app.services.tts import stream_audio_to_blob, stream_podcast_to_blob
from app.tasks.utils import update_task_error, update_task_progress, update_task_result

logger = logging.getLogger(__name__)


# --- Helpers (moved from route files) ---

def _clean_story_text(text: str) -> str:
    text = re.sub(r"</para>\s*<para>", "\n\n", text)
    text = re.sub(r"</?para>", "", text)
    return text.strip()


def _clean_dialogue_text(raw_text: str) -> str:
    def _replace_speaker(match: re.Match) -> str:
        speaker = match.group(1)
        text = match.group(2)
        prefix = "Host 1: " if speaker == "speaker1" else "\nHost 2: "
        return f"{prefix}{text}"

    text = re.sub(
        r"<(speaker[12])>(.*?)</speaker[12]>",
        _replace_speaker,
        raw_text,
        flags=re.DOTALL,
    )
    return text.strip()


# --- Background Runners ---

async def run_summary_generation(
    task_id: str,
    user_id: str,
    user_phone: str,
    language: str,
    voice: str,
    context: str | None,
    file_bytes: bytes | None,
    file_name: str | None,
    content_type: str | None,
):
    from app.summary.utils import create_audio_summary

    try:
        file_type = "topic"

        if file_bytes:
            await update_task_progress(task_id, "processing", "Uploading file...")
            await upload_file(
                file_bytes,
                filename=file_name or "upload",
                content_type=content_type,
                folder="uploads",
            )

            is_pdf = content_type == "application/pdf"
            file_type = "pdf" if is_pdf else "image"

            if is_pdf:
                await update_task_progress(task_id, "processing", "Extracting text from PDF...")
                extracted_text = await extract_text_from_pdf(file_bytes)
                if not extracted_text.strip():
                    await update_task_error(task_id, "Could not extract any text from the PDF.")
                    return
                await update_task_progress(task_id, "processing", "Generating summary...")
                summary_text = await generate_summary(
                    language=language, text=extracted_text, context=context
                )
            else:
                await update_task_progress(task_id, "processing", "Analyzing image and generating summary...")
                summary_text = await generate_summary(
                    language=language, image_bytes=file_bytes,
                    content_type=content_type, context=context,
                )
        else:
            await update_task_progress(task_id, "processing", "Generating summary...")
            summary_text = await generate_summary(language=language, text=context)

        if TTS_SEMAPHORE._value == 0:
            await update_task_progress(task_id, "queued", "Server is busy. You're in queue...")
        await update_task_progress(task_id, "processing", "Creating title and audio...")
        title, audio_url = await asyncio.gather(
            generate_title(summary_text),
            stream_audio_to_blob(summary_text, language, voice),
        )

        await update_task_progress(task_id, "processing", "Almost done...")

        summary_doc = None
        try:
            summary_doc = await create_audio_summary(
                user_id=user_id, audio_url=audio_url, summary_text=summary_text,
                title=title, language=language, voice=voice,
                file_type=file_type, context=context,
            )
        except Exception as save_error:
            logger.error(f"Failed to save summary to history: {save_error}")
            await log_error(save_error, "task.summary.save_to_history", {"user_phone": user_phone})

        result = {
            "audio_url": audio_url,
            "summary_text": summary_text,
            "title": title,
            "language": language,
            "voice": voice,
            "file_type": file_type,
        }
        if summary_doc:
            result["id"] = str(summary_doc["_id"])

        await update_task_result(task_id, result)

    except ContentPolicyViolationError:
        await update_task_error(task_id, "This is not an appropriate query. Please try a different topic.")
    except Exception as e:
        logger.error(f"Summary background task failed: {e}")
        await log_error(e, "task.summary.run", {"user_phone": user_phone, "task_id": task_id})
        await update_task_error(task_id, "Failed to generate audio summary. Please try again.")


async def run_story_generation(
    task_id: str,
    user_id: str,
    user_phone: str,
    prompt: str,
    language: str,
    voice: str,
):
    from app.summary.utils import create_audio_summary

    try:
        await update_task_progress(task_id, "processing", "Writing your story...")
        raw_story = await generate_story_text(prompt=prompt, language=language)
        story_text = _clean_story_text(raw_story)

        if TTS_SEMAPHORE._value == 0:
            await update_task_progress(task_id, "queued", "Server is busy. You're in queue...")
        await update_task_progress(task_id, "processing", "Creating title and recording audio...")
        title, audio_url = await asyncio.gather(
            generate_title(story_text),
            stream_audio_to_blob(raw_story, language, voice, folder="stories"),
        )

        await update_task_progress(task_id, "processing", "Almost done...")

        story_doc = None
        try:
            story_doc = await create_audio_summary(
                user_id=user_id, audio_url=audio_url, summary_text=story_text,
                title=title, language=language, voice=voice,
                file_type="story", context=prompt,
            )
        except Exception as save_error:
            logger.error(f"Failed to save story to history: {save_error}")
            await log_error(save_error, "task.story.save_to_history", {"user_phone": user_phone})

        result = {
            "audio_url": audio_url,
            "story_text": story_text,
            "title": title,
            "language": language,
            "voice": voice,
            "file_type": "story",
        }
        if story_doc:
            result["id"] = str(story_doc["_id"])

        await update_task_result(task_id, result)

    except ContentPolicyViolationError:
        await update_task_error(task_id, "This is not an appropriate query. Please try a different topic.")
    except Exception as e:
        logger.error(f"Story background task failed: {e}")
        await log_error(e, "task.story.run", {"user_phone": user_phone, "task_id": task_id})
        await update_task_error(task_id, "Failed to generate audio story. Please try again.")


async def run_podcast_generation(
    task_id: str,
    user_id: str,
    user_phone: str,
    topic: str,
    language: str,
    mode: str,
):
    from app.summary.utils import create_audio_summary

    try:
        await update_task_progress(task_id, "processing", "Researching topic and writing podcast script...")
        raw_dialogue = await generate_podcast_dialogue(topic=topic, language=language, mode=mode)
        dialogue_text = _clean_dialogue_text(raw_dialogue)

        if TTS_SEMAPHORE._value == 0:
            await update_task_progress(task_id, "queued", "Server is busy. You're in queue...")
        await update_task_progress(task_id, "processing", "Creating title and recording audio...")
        title, audio_url = await asyncio.gather(
            generate_title(dialogue_text[:1000]),
            stream_podcast_to_blob(raw_dialogue, language),
        )

        await update_task_progress(task_id, "processing", "Almost done...")

        podcast_doc = None
        try:
            podcast_doc = await create_audio_summary(
                user_id=user_id, audio_url=audio_url, summary_text=dialogue_text,
                title=title, language=language, voice="multi",
                file_type="podcast", context=f"[{mode}] {topic}",
            )
        except Exception as save_error:
            logger.error(f"Failed to save podcast to history: {save_error}")
            await log_error(save_error, "task.podcast.save_to_history", {"user_phone": user_phone})

        result = {
            "audio_url": audio_url,
            "dialogue_text": dialogue_text,
            "title": title,
            "language": language,
            "mode": mode,
            "file_type": "podcast",
        }
        if podcast_doc:
            result["id"] = str(podcast_doc["_id"])

        await update_task_result(task_id, result)

    except ContentPolicyViolationError:
        await update_task_error(task_id, "This topic is not appropriate. Please try a different topic.")
    except Exception as e:
        logger.error(f"Podcast background task failed: {e}")
        await log_error(e, "task.podcast.run", {"user_phone": user_phone, "task_id": task_id})
        await update_task_error(task_id, "Failed to generate podcast. Please try again.")


async def run_news_feed_generation(
    task_id: str,
    user_id: str,
    user_phone: str,
    topics: list[str],
    today: str,
):
    from app.news.utils import generate_feed_for_topics, save_daily_feed

    try:
        await update_task_progress(
            task_id, "processing",
            f"Generating news for {len(topics)} topics...",
        )

        summaries = await generate_feed_for_topics(topics)

        successful_count = sum(1 for s in summaries if s.get("success"))

        if successful_count == 0:
            await update_task_error(task_id, "Failed to generate any summaries. Please try again later.")
            return

        await update_task_progress(task_id, "processing", "Saving your feed...")

        saved_feed = await save_daily_feed(user_id, today, summaries)

        await update_task_result(task_id, {
            "message": f"Generated {successful_count}/{len(topics)} topic summaries",
            "feed": {
                "feed_date": today,
                "summaries": summaries,
                "total_topics": len(topics),
                "successful_count": successful_count,
                "created_at": saved_feed["created_at"].isoformat(),
            },
            "was_cached": False,
        })

    except Exception as e:
        logger.error(f"News feed background task failed: {e}")
        await log_error(e, "task.news_feed.run", {"user_phone": user_phone, "task_id": task_id})
        await update_task_error(task_id, "Failed to generate daily feed. Please try again.")
