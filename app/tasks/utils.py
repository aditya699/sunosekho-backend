from datetime import UTC, datetime
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId

from app.core.database import get_db

COLLECTION_NAME = "generation_tasks"


async def create_task(user_id: str, task_type: str) -> str:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    now = datetime.now(UTC)
    document = {
        "user_id": ObjectId(user_id),
        "task_type": task_type,
        "status": "pending",
        "progress_message": "Queued...",
        "result": None,
        "error": None,
        "created_at": now,
        "updated_at": now,
    }

    result = await collection.insert_one(document)
    return str(result.inserted_id)


async def get_task(task_id: str, user_id: str) -> Optional[dict]:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    try:
        return await collection.find_one({
            "_id": ObjectId(task_id),
            "user_id": ObjectId(user_id),
        })
    except InvalidId:
        return None


async def update_task_progress(task_id: str, status: str, progress_message: str) -> None:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    await collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {
            "status": status,
            "progress_message": progress_message,
            "updated_at": datetime.now(UTC),
        }},
    )


async def update_task_result(task_id: str, result: dict) -> None:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    await collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {
            "status": "completed",
            "result": result,
            "progress_message": "Done!",
            "updated_at": datetime.now(UTC),
        }},
    )


async def update_task_error(task_id: str, error_message: str) -> None:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    await collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {
            "status": "failed",
            "error": error_message,
            "progress_message": None,
            "updated_at": datetime.now(UTC),
        }},
    )


async def ensure_task_indexes() -> None:
    db = await get_db()
    collection = db[COLLECTION_NAME]

    await collection.create_index("user_id")
    await collection.create_index([("created_at", -1)])
