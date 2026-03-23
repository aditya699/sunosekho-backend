"""
Repository module for audio_summaries collection.
Handles all database operations for summary history.
"""

from datetime import datetime, UTC
from typing import Optional, List, Tuple
from bson import ObjectId
from bson.errors import InvalidId

from app.core.database import get_db

COLLECTION_NAME = "audio_summaries"


async def create_audio_summary(
    user_id: str,
    audio_url: str,
    summary_text: str,
    title: str,
    language: str,
    voice: str,
    file_type: str,
    context: Optional[str] = None,
) -> dict:
    """
    Create a new audio summary record.

    Args:
        user_id: The user's ID (string representation of ObjectId)
        audio_url: URL to the audio blob
        summary_text: Generated summary text
        title: Short title for the summary
        language: Language code used
        voice: Voice used for TTS
        file_type: Type of source ("pdf", "image", or "topic")
        context: Optional user-provided context

    Returns:
        The inserted document with _id
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    now = datetime.now(UTC)
    document = {
        "user_id": ObjectId(user_id),
        "audio_url": audio_url,
        "summary_text": summary_text,
        "title": title,
        "language": language,
        "voice": voice,
        "file_type": file_type,
        "context": context,
        "is_deleted": False,
        "is_public": False,
        "shared_at": None,
        "like_count": 0,
        "created_at": now,
        "updated_at": now,
    }

    result = await collection.insert_one(document)
    document["_id"] = result.inserted_id
    return document


async def get_user_history(
    user_id: str,
    limit: int = 10,
    offset: int = 0,
    language: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    category: Optional[str] = None,
) -> Tuple[List[dict], int]:
    """
    Get paginated history for a user.

    Args:
        user_id: The user's ID
        limit: Number of items to return (1-50)
        offset: Number of items to skip
        language: Optional filter by language
        start_date: Optional filter from date
        end_date: Optional filter to date
        category: Optional filter - "summary" (pdf/image/topic) or "story"

    Returns:
        Tuple of (list of summaries, total count)
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    # Build query filter
    query = {
        "user_id": ObjectId(user_id),
        "is_deleted": False,
    }

    if language:
        query["language"] = language

    if category:
        # "summary" category matches file_type: pdf, image, topic
        if category == "summary":
            query["file_type"] = {"$in": ["pdf", "image", "topic"]}
        else:
            query["file_type"] = category

    if start_date or end_date:
        query["created_at"] = {}
        if start_date:
            query["created_at"]["$gte"] = start_date
        if end_date:
            query["created_at"]["$lte"] = end_date

    # Get total count for pagination
    total = await collection.count_documents(query)

    # Get paginated results sorted by created_at descending
    cursor = collection.find(query).sort("created_at", -1).skip(offset).limit(limit)
    items = await cursor.to_list(length=limit)

    return items, total


async def get_audio_summary_by_id(
    summary_id: str,
    user_id: str,
) -> Optional[dict]:
    """
    Get a single audio summary by ID.

    Only returns if user_id matches (security check).
    Returns None if not found or is_deleted=True.

    Args:
        summary_id: The summary's ID
        user_id: The user's ID (for ownership verification)

    Returns:
        The summary document or None
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    try:
        result = await collection.find_one({
            "_id": ObjectId(summary_id),
            "user_id": ObjectId(user_id),
            "is_deleted": False,
        })
        return result
    except InvalidId:
        return None


async def soft_delete_audio_summary(
    summary_id: str,
    user_id: str,
) -> bool:
    """
    Soft delete a summary (set is_deleted=True).

    Args:
        summary_id: The summary's ID
        user_id: The user's ID (for ownership verification)

    Returns:
        True if updated, False if not found or not owned
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    try:
        result = await collection.update_one(
            {
                "_id": ObjectId(summary_id),
                "user_id": ObjectId(user_id),
                "is_deleted": False,
            },
            {
                "$set": {
                    "is_deleted": True,
                    "updated_at": datetime.now(UTC),
                }
            }
        )
        return result.modified_count > 0
    except InvalidId:
        return False


async def ensure_indexes() -> None:
    """
    Create indexes for the audio_summaries collection.
    Called during application startup. Idempotent.
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    # Index for user queries
    await collection.create_index("user_id")

    # Index for sorting by created_at
    await collection.create_index([("created_at", -1)])

    # Index for filtering deleted records
    await collection.create_index("is_deleted")

    # Compound index for the most common query pattern:
    # Get user's non-deleted summaries sorted by date
    await collection.create_index([
        ("user_id", 1),
        ("is_deleted", 1),
        ("created_at", -1),
    ])
