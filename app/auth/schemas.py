from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


# ============ Request Schemas ============


class OTPRequest(BaseModel):
    """Request schema for OTP generation."""

    phone: str = Field(..., pattern=r"^91\d{10}$")
    name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=100,
        description="User's preferred name for personalization",
    )


class OTPVerify(BaseModel):
    """Request schema for OTP verification."""

    phone: str = Field(..., pattern=r"^91\d{10}$")
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    name: Optional[str] = Field(
        None,
        min_length=1,
        max_length=100,
        description="User's preferred name (saved on first login)",
    )


class RefreshTokenRequest(BaseModel):
    """Request schema for token refresh."""

    refresh_token: str


# ============ Response Schemas ============


class OTPResponse(BaseModel):
    """Response schema for OTP request."""

    message: str
    phone: str
    expires_in_minutes: int = 10


class TokenResponse(BaseModel):
    """Response schema for successful authentication."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class UserResponse(BaseModel):
    """Response schema for user data."""

    id: str
    phone: str
    name: Optional[str] = None
    created_at: datetime
    last_login: Optional[datetime] = None
    active: bool = True
    is_pro: bool = False
    pro_expires_at: Optional[datetime] = None


class DeleteAccountResponse(BaseModel):
    """Response schema for account deletion."""

    message: str
    deleted_counts: dict
