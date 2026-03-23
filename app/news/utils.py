import asyncio
import logging
from datetime import UTC, datetime
from typing import List, Optional

from bson import ObjectId

from app.core.database import get_db, log_error
from app.core.prompts import get_news_topic_prompt
from app.services.llm import generate_summary, generate_title, ContentPolicyViolationError
from app.services.tts import stream_audio_to_blob

logger = logging.getLogger(__name__)

USER_TOPICS_COLLECTION = "user_topics"
DAILY_NEWS_FEED_COLLECTION = "daily_news_feed"


async def get_user_topics(user_id: str) -> Optional[dict]:
    """
    Get user's saved topics.

    Returns:
        Document with topics array and updated_at, or None if not found
    """
    db = await get_db()
    collection = db[USER_TOPICS_COLLECTION]

    return await collection.find_one({"user_id": ObjectId(user_id)})


async def update_user_topics(user_id: str, topics: List[str]) -> dict:
    """
    Create or update user's topics.
    Uses upsert to handle both new and existing records.

    Returns:
        The updated/inserted document
    """
    db = await get_db()
    collection = db[USER_TOPICS_COLLECTION]

    now = datetime.now(UTC)

    result = await collection.find_one_and_update(
        {"user_id": ObjectId(user_id)},
        {
            "$set": {
                "topics": topics,
                "updated_at": now,
            },
            "$setOnInsert": {
                "user_id": ObjectId(user_id),
                "created_at": now,
            },
        },
        upsert=True,
        return_document=True,
    )

    return result


async def get_today_feed(user_id: str, feed_date: str) -> Optional[dict]:
    """
    Get existing feed for today (if already generated).

    Args:
        user_id: User's ID
        feed_date: Date string in YYYY-MM-DD format

    Returns:
        Feed document or None
    """
    db = await get_db()
    collection = db[DAILY_NEWS_FEED_COLLECTION]

    return await collection.find_one(
        {
            "user_id": ObjectId(user_id),
            "feed_date": feed_date,
        }
    )


async def save_daily_feed(
    user_id: str,
    feed_date: str,
    summaries: List[dict],
) -> dict:
    """
    Save a newly generated daily feed.

    Args:
        user_id: User's ID
        feed_date: Date string in YYYY-MM-DD format
        summaries: List of summary objects

    Returns:
        The inserted document
    """
    db = await get_db()
    collection = db[DAILY_NEWS_FEED_COLLECTION]

    now = datetime.now(UTC)
    document = {
        "user_id": ObjectId(user_id),
        "feed_date": feed_date,
        "summaries": summaries,
        "created_at": now,
    }

    result = await collection.insert_one(document)
    document["_id"] = result.inserted_id
    return document


async def generate_single_topic_summary(
    topic: str,
    language: str = "english",
    voice: str = "nova",
) -> dict:
    """
    Generate a single topic summary with audio.

    Returns dict with:
        - topic, title, summary_text, audio_url, success=True on success
        - topic, success=False, error=str on failure
    """
    try:
        # Generate summary with web search (for latest news)
        summary_text = await generate_summary(
            language=language,
            text=get_news_topic_prompt(topic),
        )

        # Generate title
        title = await generate_title(summary_text)

        # Generate audio and upload to blob
        audio_url = await stream_audio_to_blob(
            text=summary_text,
            language=language,
            voice=voice,
            folder="news-feeds",
        )

        return {
            "topic": topic,
            "title": title,
            "summary_text": summary_text,
            "audio_url": audio_url,
            "success": True,
            "error": None,
        }

    except ContentPolicyViolationError:
        return {
            "topic": topic,
            "title": None,
            "summary_text": None,
            "audio_url": None,
            "success": False,
            "error": "This topic contains inappropriate content",
        }
    except Exception as e:
        logger.error(f"Failed to generate summary for topic '{topic}': {e}")
        await log_error(e, "news.generate_single_topic_summary", {"topic": topic})
        return {
            "topic": topic,
            "title": None,
            "summary_text": None,
            "audio_url": None,
            "success": False,
            "error": str(e),
        }


async def generate_feed_for_topics(
    topics: List[str],
    language: str = "english",
    voice: str = "nova",
) -> List[dict]:
    """
    Generate summaries for all topics in parallel.

    Uses asyncio.gather with return_exceptions=True to handle partial failures.

    Returns:
        List of summary results (mix of successful and failed)
    """
    tasks = [generate_single_topic_summary(topic, language, voice) for topic in topics]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Process results (handle any unexpected exceptions from gather)
    processed_results = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            # Unexpected exception from gather itself
            processed_results.append(
                {
                    "topic": topics[i],
                    "title": None,
                    "summary_text": None,
                    "audio_url": None,
                    "success": False,
                    "error": str(result),
                }
            )
        else:
            processed_results.append(result)

    return processed_results


async def ensure_news_indexes() -> None:
    """
    Create indexes for news-related collections.
    Called during application startup. Idempotent.
    """
    db = await get_db()

    # user_topics collection
    topics_collection = db[USER_TOPICS_COLLECTION]
    await topics_collection.create_index("user_id", unique=True)

    # daily_news_feed collection
    feed_collection = db[DAILY_NEWS_FEED_COLLECTION]
    await feed_collection.create_index("user_id")
    await feed_collection.create_index("feed_date")

    # Compound unique index for one feed per user per day
    await feed_collection.create_index(
        [("user_id", 1), ("feed_date", 1)],
        unique=True,
    )
