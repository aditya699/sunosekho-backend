import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone

import razorpay
from bson import ObjectId

from app.core.config import settings
from app.core.database import get_db, log_error

logger = logging.getLogger(__name__)

ORDERS_COLLECTION = "orders"
WEBHOOK_EVENTS_COLLECTION = "webhook_events"

razorpay_client = razorpay.Client(
    auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
)


async def create_order(user_id: str, phone: str) -> dict:
    """Create a Razorpay order and persist it to MongoDB."""
    amount_paise = settings.PRO_PLAN_PRICE * 100

    razorpay_order = razorpay_client.order.create(
        {
            "amount": amount_paise,
            "currency": "INR",
            "receipt": f"rcpt_{user_id[-8:]}_{int(datetime.now(timezone.utc).timestamp())}",
        }
    )

    now = datetime.now(timezone.utc)
    order_doc = {
        "user_id": ObjectId(user_id),
        "phone": phone,
        "razorpay_order_id": razorpay_order["id"],
        "amount": amount_paise,
        "currency": "INR",
        "status": "created",
        "razorpay_payment_id": None,
        "created_at": now,
        "updated_at": now,
    }

    db = await get_db()
    result = await db[ORDERS_COLLECTION].insert_one(order_doc)
    order_doc["_id"] = result.inserted_id
    return order_doc


async def verify_and_capture_payment(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    user_id: str,
) -> dict:
    """
    Verify Razorpay payment signature and upgrade user to Pro.

    Raises:
        ValueError: If order not found or not owned by user.
        razorpay.errors.SignatureVerificationError: If signature invalid.
    """
    db = await get_db()

    order = await db[ORDERS_COLLECTION].find_one(
        {
            "razorpay_order_id": razorpay_order_id,
            "user_id": ObjectId(user_id),
        }
    )

    if not order:
        raise ValueError("Order not found or does not belong to this user")

    # Raises SignatureVerificationError on failure
    razorpay_client.utility.verify_payment_signature(
        {
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": razorpay_payment_id,
            "razorpay_signature": razorpay_signature,
        }
    )

    now = datetime.now(timezone.utc)
    pro_expires_at = now + timedelta(days=settings.PRO_PLAN_DURATION_DAYS)

    await db[ORDERS_COLLECTION].update_one(
        {"_id": order["_id"]},
        {
            "$set": {
                "status": "captured",
                "razorpay_payment_id": razorpay_payment_id,
                "updated_at": now,
            }
        },
    )

    await db["users"].update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"is_pro": True, "pro_expires_at": pro_expires_at}},
    )

    return {
        "order_id": str(order["_id"]),
        "is_pro": True,
        "pro_expires_at": pro_expires_at,
    }


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    """Verify Razorpay webhook signature using HMAC SHA256."""
    expected = hmac.new(
        key=settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        msg=body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


async def is_payment_already_processed(payment_id: str) -> bool:
    """Check if a payment_id has already been recorded (idempotency)."""
    db = await get_db()
    existing = await db[WEBHOOK_EVENTS_COLLECTION].find_one(
        {"payment_id": payment_id}
    )
    return existing is not None


async def log_webhook_event(event_payload: dict, payment_id: str) -> None:
    """Log the full webhook event payload to MongoDB for financial audit."""
    db = await get_db()
    await db[WEBHOOK_EVENTS_COLLECTION].insert_one(
        {
            "payment_id": payment_id,
            "event": event_payload.get("event"),
            "payload": event_payload,
            "processed_at": datetime.now(timezone.utc),
        }
    )


async def process_payment_captured_webhook(event_payload: dict) -> None:
    """
    Handle payment.captured webhook event.
    Finds order by razorpay_order_id, updates status, upgrades user to Pro.
    Idempotent — skips if order already captured.
    """
    payment_entity = (
        event_payload.get("payload", {}).get("payment", {}).get("entity", {})
    )
    razorpay_order_id = payment_entity.get("order_id")
    razorpay_payment_id = payment_entity.get("id")

    if not razorpay_order_id or not razorpay_payment_id:
        logger.warning("Webhook payment.captured missing order_id or payment id")
        return

    db = await get_db()

    order = await db[ORDERS_COLLECTION].find_one(
        {"razorpay_order_id": razorpay_order_id}
    )

    if not order:
        logger.warning(
            f"Webhook: order not found for razorpay_order_id={razorpay_order_id}"
        )
        return

    if order.get("status") == "captured":
        logger.info(
            f"Webhook: order {razorpay_order_id} already captured, skipping"
        )
        return

    now = datetime.now(timezone.utc)
    pro_expires_at = now + timedelta(days=settings.PRO_PLAN_DURATION_DAYS)

    await db[ORDERS_COLLECTION].update_one(
        {"_id": order["_id"]},
        {
            "$set": {
                "status": "captured",
                "razorpay_payment_id": razorpay_payment_id,
                "updated_at": now,
            }
        },
    )

    await db["users"].update_one(
        {"_id": order["user_id"]},
        {"$set": {"is_pro": True, "pro_expires_at": pro_expires_at}},
    )

    logger.info(
        f"Webhook: upgraded user {order['user_id']} to Pro via order {razorpay_order_id}"
    )


async def ensure_payment_indexes() -> None:
    """Create indexes for orders and webhook_events collections."""
    db = await get_db()

    orders_col = db[ORDERS_COLLECTION]
    await orders_col.create_index("user_id")
    await orders_col.create_index("razorpay_order_id", unique=True)

    webhook_col = db[WEBHOOK_EVENTS_COLLECTION]
    await webhook_col.create_index("payment_id", unique=True)
