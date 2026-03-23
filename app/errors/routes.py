from fastapi import APIRouter, HTTPException, Header, Query, status
from datetime import datetime, timedelta, UTC
from typing import Optional

from app.core.config import settings
from app.core.database import get_db
from app.errors.schemas import (
    ErrorLogResponse,
    ErrorListResponse,
    ErrorStatsResponse,
    ErrorTypeCount,
    LocationCount,
)

router = APIRouter()


async def verify_admin_secret(x_admin_secret: str = Header(...)):
    if not settings.ADMIN_SECRET or x_admin_secret != settings.ADMIN_SECRET:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin secret",
        )


@router.get("", response_model=ErrorListResponse)
async def get_errors(
    x_admin_secret: str = Header(...),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    error_type: Optional[str] = Query(None),
    location: Optional[str] = Query(None),
    from_date: Optional[datetime] = Query(None),
    to_date: Optional[datetime] = Query(None),
):
    await verify_admin_secret(x_admin_secret)
    db = await get_db()
    collection = db["error_logs_sunosekho"]

    query = {}
    if error_type:
        query["error_type"] = error_type
    if location:
        query["location"] = {"$regex": location, "$options": "i"}
    if from_date or to_date:
        query["timestamp"] = {}
        if from_date:
            query["timestamp"]["$gte"] = from_date
        if to_date:
            query["timestamp"]["$lte"] = to_date

    total = await collection.count_documents(query)
    cursor = collection.find(query).sort("timestamp", -1).skip(skip).limit(limit)
    docs = await cursor.to_list(length=limit)

    errors = [
        ErrorLogResponse(
            id=str(doc["_id"]),
            timestamp=doc["timestamp"],
            error_type=doc.get("error_type", ""),
            error_message=doc.get("error_message", ""),
            location=doc.get("location", ""),
            traceback=doc.get("traceback", ""),
            additional_info=doc.get("additional_info", {}),
        )
        for doc in docs
    ]

    return ErrorListResponse(errors=errors, total=total, skip=skip, limit=limit)


@router.get("/stats", response_model=ErrorStatsResponse)
async def get_error_stats(x_admin_secret: str = Header(...)):
    await verify_admin_secret(x_admin_secret)
    db = await get_db()
    collection = db["error_logs_sunosekho"]

    total_errors = await collection.count_documents({})

    now = datetime.now(UTC)
    errors_last_24h = await collection.count_documents(
        {"timestamp": {"$gte": now - timedelta(hours=24)}}
    )

    by_type_pipeline = [
        {"$group": {"_id": "$error_type", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]
    by_type_cursor = collection.aggregate(by_type_pipeline)
    by_type = [
        ErrorTypeCount(error_type=doc["_id"] or "Unknown", count=doc["count"])
        async for doc in by_type_cursor
    ]

    by_location_pipeline = [
        {"$group": {"_id": "$location", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]
    by_location_cursor = collection.aggregate(by_location_pipeline)
    by_location = [
        LocationCount(location=doc["_id"] or "Unknown", count=doc["count"])
        async for doc in by_location_cursor
    ]

    return ErrorStatsResponse(
        total_errors=total_errors,
        errors_last_24h=errors_last_24h,
        by_type=by_type,
        by_location=by_location,
    )
