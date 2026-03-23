import httpx
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import jwt, JWTError
from bson import ObjectId
import logging

from app.core.config import settings
from app.core.database import get_db, log_error

logger = logging.getLogger(__name__)

MSG91_FLOW_URL = "https://api.msg91.com/api/v5/flow/"

# Google Play review test account — hardcoded, bypasses MSG91 entirely
TEST_PHONE = "918010740750"
TEST_OTP = "123456"


# ============ OTP Helpers ============

def generate_otp(length: int = None) -> str:
    """Generate a cryptographically secure numeric OTP."""
    length = length or settings.MSG91_OTP_LENGTH
    lower = 10 ** (length - 1)
    upper = 10**length - 1
    return str(secrets.randbelow(upper - lower + 1) + lower)


async def _store_otp(phone: str, otp: str) -> None:
    """Store OTP in MongoDB with expiry. Upserts by phone."""
    db = await get_db()
    await db["otp_codes"].update_one(
        {"phone": phone},
        {"$set": {
            "otp": otp,
            "expires_at": datetime.now(timezone.utc) + timedelta(minutes=settings.MSG91_OTP_EXPIRY),
            "attempts": 0,
            "created_at": datetime.now(timezone.utc),
        }},
        upsert=True,
    )


async def _verify_stored_otp(phone: str, otp: str) -> dict:
    """Verify OTP against our MongoDB store. 5 attempt limit."""
    db = await get_db()
    collection = db["otp_codes"]
    record = await collection.find_one({"phone": phone})

    if not record:
        return {"success": False, "message": "No OTP found. Please request a new one."}

    if record["expires_at"].replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        await collection.delete_one({"phone": phone})
        return {"success": False, "message": "OTP expired. Please request a new one."}

    if record["attempts"] >= 5:
        await collection.delete_one({"phone": phone})
        return {"success": False, "message": "Too many attempts. Please request a new OTP."}

    if record["otp"] != otp:
        await collection.update_one({"phone": phone}, {"$inc": {"attempts": 1}})
        return {"success": False, "message": "Invalid OTP"}

    await collection.delete_one({"phone": phone})
    return {"success": True, "message": "OTP verified successfully"}


# ============ MSG91 Flow API Functions ============

async def send_otp_sms(phone: str) -> dict:
    """Generate OTP, store in DB, and send via MSG91 Flow API."""
    if phone == TEST_PHONE:
        return {"success": True, "message": "OTP sent successfully"}

    otp = generate_otp()
    await _store_otp(phone, otp)

    payload = {
        "flow_id": settings.MSG91_TEMPLATE_ID,
        "sender": settings.MSG91_SENDER_ID,
        "recipients": [{"mobiles": phone, "numeric": otp}],
    }
    headers = {
        "authkey": settings.MSG91_AUTH_KEY,
        "content-type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(MSG91_FLOW_URL, json=payload, headers=headers)
            data = response.json()
            logger.info(f"MSG91 Flow response for {phone}: {data}")

            if data.get("type") == "success":
                return {"success": True, "message": "OTP sent successfully"}
            else:
                return {"success": False, "message": data.get("message", str(data))}
    except Exception as e:
        logger.error(f"Failed to send OTP to {phone}: {e}")
        await log_error(e, "send_otp_sms", {"phone": phone})
        return {"success": False, "message": "Failed to send OTP. Please try again."}


async def verify_otp_sms(phone: str, otp: str) -> dict:
    """Verify OTP against our MongoDB store."""
    if phone == TEST_PHONE:
        if otp == TEST_OTP:
            return {"success": True, "message": "OTP verified successfully"}
        return {"success": False, "message": "Invalid OTP"}

    try:
        return await _verify_stored_otp(phone, otp)
    except Exception as e:
        logger.error(f"OTP verification error for {phone}: {e}")
        await log_error(e, "verify_otp_sms", {"phone": phone})
        return {"success": False, "message": "Verification failed. Please try again."}


async def resend_otp_sms(phone: str, retry_type: str = "text") -> dict:
    """Resend OTP by generating a fresh one and sending via Flow API."""
    return await send_otp_sms(phone)


# ============ JWT Functions ============


def create_access_token(user_id: str, phone: str) -> str:
    """Create a JWT access token."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": user_id,
        "phone": phone,
        "type": "access",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: str, phone: str) -> str:
    """Create a JWT refresh token."""
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload = {
        "sub": user_id,
        "phone": phone,
        "type": "refresh",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    """
    Decode and validate a JWT token.
    Returns payload dict or None if invalid.
    """
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError as e:
        logger.warning(f"JWT decode error: {e}")
        return None


def verify_access_token(token: str) -> Optional[dict]:
    """Verify an access token and return payload."""
    payload = decode_token(token)
    if payload and payload.get("type") == "access":
        return payload
    return None


def verify_refresh_token(token: str) -> Optional[dict]:
    """Verify a refresh token and return payload."""
    payload = decode_token(token)
    if payload and payload.get("type") == "refresh":
        return payload
    return None


# ============ User Functions ============


async def get_or_create_user(phone: str, preferred_name: Optional[str] = None) -> dict:
    """Get existing user or create a new one."""
    db = await get_db()
    users_collection = db["users"]
    user = await users_collection.find_one({"phone": phone})
    now = datetime.now(timezone.utc)

    if user:
        await users_collection.update_one(
            {"_id": user["_id"]}, {"$set": {"last_login": now}}
        )
        user["last_login"] = now
        return user

    new_user = {
        "phone": phone,
        "name": preferred_name,
        "created_at": now,
        "last_login": now,
        "active": True,
    }
    result = await users_collection.insert_one(new_user)
    new_user["_id"] = result.inserted_id
    return new_user


async def get_user_by_id(user_id: str) -> Optional[dict]:
    """Get user by ID."""
    db = await get_db()
    users_collection = db["users"]

    try:
        user = await users_collection.find_one({"_id": ObjectId(user_id)})
        return user
    except Exception:
        return None


# ============ Account Deletion ============


async def delete_user_account(user_id: str, phone: str) -> dict:
    """
    Permanently delete a user account and all associated data.
    Payment records (orders, webhook_events) are retained for audit.
    Azure blobs are cleaned up on a best-effort basis.
    """
    from app.services.storage import delete_blob_by_url

    db = await get_db()
    oid = ObjectId(user_id)
    deleted_counts = {}

    try:
        # 1. Collect audio URLs for blob cleanup, then delete audio_summaries
        audio_docs = await db["audio_summaries"].find(
            {"user_id": oid}, {"audio_url": 1}
        ).to_list(length=None)

        blob_urls = [doc["audio_url"] for doc in audio_docs if doc.get("audio_url")]

        result = await db["audio_summaries"].delete_many({"user_id": oid})
        deleted_counts["audio_summaries"] = result.deleted_count

        # 2. Delete feed_likes and decrement like_count on affected summaries
        liked_docs = await db["feed_likes"].find(
            {"user_id": oid}, {"summary_id": 1}
        ).to_list(length=None)

        liked_summary_ids = [doc["summary_id"] for doc in liked_docs if doc.get("summary_id")]
        if liked_summary_ids:
            await db["audio_summaries"].update_many(
                {"_id": {"$in": liked_summary_ids}},
                {"$inc": {"like_count": -1}},
            )

        result = await db["feed_likes"].delete_many({"user_id": oid})
        deleted_counts["feed_likes"] = result.deleted_count

        # 3. Delete generation tasks
        result = await db["generation_tasks"].delete_many({"user_id": oid})
        deleted_counts["generation_tasks"] = result.deleted_count

        # 4. Delete user topics
        result = await db["user_topics"].delete_many({"user_id": oid})
        deleted_counts["user_topics"] = result.deleted_count

        # 5. Delete daily news feeds
        result = await db["daily_news_feed"].delete_many({"user_id": oid})
        deleted_counts["daily_news_feed"] = result.deleted_count

        # 6. Delete debate sessions (uses string user_id, not ObjectId)
        result = await db["debate_sessions"].delete_many({"user_id": user_id})
        deleted_counts["debate_sessions"] = result.deleted_count

        # 7. Delete any pending OTP codes
        result = await db["otp_codes"].delete_many({"phone": phone})
        deleted_counts["otp_codes"] = result.deleted_count

        # 8. Delete user record (last)
        result = await db["users"].delete_one({"_id": oid})
        deleted_counts["users"] = result.deleted_count

        # 9. Best-effort blob cleanup (don't block on failures)
        blobs_deleted = 0
        for url in blob_urls:
            if await delete_blob_by_url(url):
                blobs_deleted += 1
        deleted_counts["blobs"] = blobs_deleted

        logger.info(f"Account deleted for user {user_id} ({phone}): {deleted_counts}")
        return {
            "success": True,
            "message": "Account and all associated data have been permanently deleted.",
            "deleted_counts": deleted_counts,
        }

    except Exception as e:
        logger.error(f"Account deletion failed for user {user_id}: {e}")
        await log_error(e, "delete_user_account", {"user_id": user_id, "phone": phone})
        return {
            "success": False,
            "message": "Account deletion failed. Please try again.",
            "deleted_counts": deleted_counts,
        }