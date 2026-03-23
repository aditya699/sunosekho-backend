from datetime import datetime
from pydantic import BaseModel, Field


# ============ Request Schemas ============


class VerifyPaymentRequest(BaseModel):
    """Request schema for payment verification after Razorpay checkout."""

    razorpay_order_id: str = Field(..., description="Razorpay order ID")
    razorpay_payment_id: str = Field(..., description="Razorpay payment ID")
    razorpay_signature: str = Field(
        ..., description="Razorpay signature for verification"
    )


# ============ Response Schemas ============


class CreateOrderResponse(BaseModel):
    """Response for order creation — sent to client to open Razorpay checkout."""

    order_id: str = Field(..., description="Internal order ID")
    razorpay_order_id: str = Field(
        ..., description="Razorpay order ID for checkout"
    )
    razorpay_key_id: str = Field(
        ..., description="Razorpay publishable key for the client"
    )
    amount: int = Field(..., description="Amount in paise")
    currency: str = Field(default="INR")


class VerifyPaymentResponse(BaseModel):
    """Response for successful payment verification."""

    message: str
    order_id: str
    is_pro: bool
    pro_expires_at: datetime


class WebhookResponse(BaseModel):
    """Response for webhook acknowledgement."""

    status: str = "ok"
