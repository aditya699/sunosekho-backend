"""
Repository module for community feed operations.
Queries the audio_summaries, users, and feed_likes collections.
"""

from datetime import datetime, UTC
from typing import Optional, List, Tuple, Set
from bson import ObjectId
from bson.errors import InvalidId

from app.core.database import get_db

COLLECTION_NAME = "audio_summaries"
LIKES_COLLECTION = "feed_likes"


async def toggle_content_visibility(
    summary_id: str,
    user_id: str,
    is_public: bool,
) -> Optional[dict]:
    """
    Toggle is_public on an audio summary.
    Only updates if user_id matches (ownership check).
    Sets shared_at to now when making public.
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    try:
        now = datetime.now(UTC)

        update_fields = {
            "is_public": is_public,
            "updated_at": now,
        }

        if is_public:
            update_fields["shared_at"] = now

        result = await collection.find_one_and_update(
            {
                "_id": ObjectId(summary_id),
                "user_id": ObjectId(user_id),
                "is_deleted": False,
            },
            {"$set": update_fields},
            return_document=True,
        )
        return result
    except InvalidId:
        return None


async def toggle_like(
    summary_id: str,
    user_id: str,
) -> Optional[dict]:
    """
    Toggle like on a public content item.
    If already liked, removes like. If not liked, adds like.
    Updates like_count on the audio_summaries document.

    Returns dict with {"liked": bool, "like_count": int} or None if content not found.
    """
    db = await get_db()
    likes_col = db[LIKES_COLLECTION]
    summaries_col = db[COLLECTION_NAME]

    try:
        oid = ObjectId(summary_id)
        uid = ObjectId(user_id)
    except InvalidId:
        return None

    # Check content exists and is public
    content = await summaries_col.find_one({
        "_id": oid,
        "is_public": True,
        "is_deleted": False,
    })
    if not content:
        return None

    # Check if already liked
    existing = await likes_col.find_one({
        "summary_id": oid,
        "user_id": uid,
    })

    if existing:
        # Unlike
        await likes_col.delete_one({"_id": existing["_id"]})
        updated = await summaries_col.find_one_and_update(
            {"_id": oid},
            {"$inc": {"like_count": -1}},
            return_document=True,
        )
        like_count = max(0, updated.get("like_count", 0))
        return {"liked": False, "like_count": like_count}
    else:
        # Like
        await likes_col.insert_one({
            "summary_id": oid,
            "user_id": uid,
            "created_at": datetime.now(UTC),
        })
        updated = await summaries_col.find_one_and_update(
            {"_id": oid},
            {"$inc": {"like_count": 1}},
            return_document=True,
        )
        like_count = updated.get("like_count", 1)
        return {"liked": True, "like_count": like_count}


async def get_user_liked_ids(
    user_id: str,
    summary_ids: List[ObjectId],
) -> Set[str]:
    """
    Given a list of summary ObjectIds, return the set of IDs the user has liked.
    """
    if not summary_ids:
        return set()

    db = await get_db()
    likes_col = db[LIKES_COLLECTION]

    cursor = likes_col.find({
        "user_id": ObjectId(user_id),
        "summary_id": {"$in": summary_ids},
    })
    likes = await cursor.to_list(length=len(summary_ids))
    return {str(like["summary_id"]) for like in likes}


async def get_community_feed(
    limit: int = 20,
    offset: int = 0,
    file_type: Optional[str] = None,
    language: Optional[str] = None,
    sort_by: str = "recent",
    current_user_id: Optional[str] = None,
) -> Tuple[List[dict], int]:
    """
    Get paginated community feed (all public, non-deleted content).
    Uses $lookup to join creator_name from users collection.
    Supports sorting by recent (shared_at) or popular (like_count).
    Adds is_liked field for the current user.
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    match_filter = {
        "is_public": True,
        "is_deleted": False,
    }

    if file_type:
        if file_type == "summary":
            match_filter["file_type"] = {"$in": ["pdf", "image", "topic"]}
        else:
            match_filter["file_type"] = file_type

    if language:
        match_filter["language"] = language

    total = await collection.count_documents(match_filter)

    sort_stage = (
        {"$sort": {"like_count": -1, "shared_at": -1}}
        if sort_by == "popular"
        else {"$sort": {"shared_at": -1}}
    )

    pipeline = [
        {"$match": match_filter},
        sort_stage,
        {"$skip": offset},
        {"$limit": limit},
        {
            "$lookup": {
                "from": "users",
                "localField": "user_id",
                "foreignField": "_id",
                "as": "creator",
            }
        },
        {
            "$addFields": {
                "creator_name": {
                    "$ifNull": [
                        {"$arrayElemAt": ["$creator.name", 0]},
                        "Anonymous",
                    ]
                }
            }
        },
        {"$project": {"creator": 0}},
    ]

    cursor = collection.aggregate(pipeline)
    items = await cursor.to_list(length=limit)

    # Batch-check which items the current user has liked
    if current_user_id and items:
        item_ids = [item["_id"] for item in items]
        liked_ids = await get_user_liked_ids(current_user_id, item_ids)
        for item in items:
            item["is_liked"] = str(item["_id"]) in liked_ids

    return items, total


async def get_user_shared_content(
    user_id: str,
) -> Tuple[List[dict], int]:
    """
    Get all content the user has shared (for managing shares).
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]

    query = {
        "user_id": ObjectId(user_id),
        "is_public": True,
        "is_deleted": False,
    }

    total = await collection.count_documents(query)
    cursor = collection.find(query).sort("shared_at", -1)
    items = await cursor.to_list(length=100)

    return items, total


async def ensure_feed_indexes() -> None:
    """
    Create indexes for the community feed and likes.
    Called during application startup. Idempotent.
    """
    db = await get_db()
    collection = db[COLLECTION_NAME]
    likes_col = db[LIKES_COLLECTION]

    # Feed indexes on audio_summaries
    await collection.create_index([
        ("is_public", 1),
        ("is_deleted", 1),
        ("shared_at", -1),
    ])

    await collection.create_index([
        ("is_public", 1),
        ("is_deleted", 1),
        ("file_type", 1),
        ("shared_at", -1),
    ])

    await collection.create_index([
        ("is_public", 1),
        ("is_deleted", 1),
        ("language", 1),
        ("shared_at", -1),
    ])

    await collection.create_index([
        ("is_public", 1),
        ("is_deleted", 1),
        ("like_count", -1),
        ("shared_at", -1),
    ])

    # Likes indexes — unique constraint prevents double-likes
    await likes_col.create_index(
        [("summary_id", 1), ("user_id", 1)],
        unique=True,
    )

    await likes_col.create_index("user_id")
