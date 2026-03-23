import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth.routes import get_current_user
from app.core.config import settings
from app.core.database import log_error
from app.payments.schemas import (
    CreateOrderResponse,
    VerifyPaymentRequest,
    VerifyPaymentResponse,
    WebhookResponse,
)
from app.payments.utils import (
    create_order,
    is_payment_already_processed,
    log_webhook_event,
    process_payment_captured_webhook,
    verify_and_capture_payment,
    verify_webhook_signature,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/create-order", response_model=CreateOrderResponse)
async def create_payment_order(
    current_user: dict = Depends(get_current_user),
):
    """Create a Razorpay order for Pro plan purchase."""
    try:
        user_id = str(current_user["_id"])
        phone = current_user.get("phone", "")

        order = await create_order(user_id=user_id, phone=phone)

        return CreateOrderResponse(
            order_id=str(order["_id"]),
            razorpay_order_id=order["razorpay_order_id"],
            razorpay_key_id=settings.RAZORPAY_KEY_ID,
            amount=order["amount"],
            currency=order["currency"],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in create_payment_order: {e}")
        await log_error(
            e, "create_payment_order", {"user_id": str(current_user["_id"])}
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create payment order. Please try again.",
        )


@router.post("/verify", response_model=VerifyPaymentResponse)
async def verify_payment(
    request: VerifyPaymentRequest,
    current_user: dict = Depends(get_current_user),
):
    """Verify Razorpay payment signature and upgrade user to Pro."""
    try:
        user_id = str(current_user["_id"])

        result = await verify_and_capture_payment(
            razorpay_order_id=request.razorpay_order_id,
            razorpay_payment_id=request.razorpay_payment_id,
            razorpay_signature=request.razorpay_signature,
            user_id=user_id,
        )

        return VerifyPaymentResponse(
            message="Payment verified successfully. You are now a Pro user!",
            order_id=result["order_id"],
            is_pro=result["is_pro"],
            pro_expires_at=result["pro_expires_at"],
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        if "SignatureVerificationError" in type(e).__name__:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment verification failed. Invalid signature.",
            )
        logger.error(f"Error in verify_payment: {e}")
        await log_error(
            e,
            "verify_payment",
            {
                "user_id": str(current_user["_id"]),
                "razorpay_order_id": request.razorpay_order_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Payment verification failed. Please contact support.",
        )


@router.post("/webhook", response_model=WebhookResponse)
async def razorpay_webhook(request: Request):
    """
    Handle Razorpay webhook events (server-to-server, no auth).
    Verifies HMAC signature, logs event for audit, processes payment.captured.
    """
    try:
        body = await request.body()
        signature = request.headers.get("X-Razorpay-Signature", "")

        if not verify_webhook_signature(body, signature):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook signature",
            )

        event_payload = json.loads(body)
        event_type = event_payload.get("event", "")

        if event_type == "payment.captured":
            payment_entity = (
                event_payload.get("payload", {})
                .get("payment", {})
                .get("entity", {})
            )
            payment_id = payment_entity.get("id", "")

            if payment_id and await is_payment_already_processed(payment_id):
                logger.info(
                    f"Webhook: payment {payment_id} already processed, skipping"
                )
                return WebhookResponse(status="ok")

            if payment_id:
                await log_webhook_event(event_payload, payment_id)

            await process_payment_captured_webhook(event_payload)
        else:
            logger.info(f"Webhook: received event {event_type}, no action needed")

        return WebhookResponse(status="ok")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in razorpay_webhook: {e}")
        await log_error(e, "razorpay_webhook", {})
        return WebhookResponse(status="ok")
