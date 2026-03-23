from pymongo import DESCENDING
from app.core.database import get_db


async def ensure_error_indexes():
    db = await get_db()
    collection = db["error_logs_sunosekho"]
    await collection.create_index([("timestamp", DESCENDING)])
    await collection.create_index("location")
    await collection.create_index("error_type")
