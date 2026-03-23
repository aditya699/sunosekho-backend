from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import logging

from app.auth.schemas import (
    OTPRequest,
    OTPVerify,
    OTPResponse,
    TokenResponse,
    UserResponse,
    RefreshTokenRequest,
    DeleteAccountResponse,
)
from app.auth.utils import (
    send_otp_sms,
    verify_otp_sms,
    resend_otp_sms,
    create_access_token,
    create_refresh_token,
    verify_access_token,
    verify_refresh_token,
    get_or_create_user,
    get_user_by_id,
    delete_user_account,
)
from app.core.config import settings
from app.core.database import log_error
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


# ============ Dependencies ============


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """
    Dependency to get current authenticated user from JWT token.
    """
    token = credentials.credentials
    payload = verify_access_token(token)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    user = await get_user_by_id(user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    return user


# ============ Endpoints ============


@router.post("/request-otp", response_model=OTPResponse)
async def request_otp(request: OTPRequest):
    """Send OTP to the provided phone number via MSG91."""
    try:
        if settings.DEV_MODE:
            logger.info(f"[DEV_MODE] Skipping OTP send for {request.phone}")
            return OTPResponse(
                message="DEV_MODE: OTP skipped. Use any 6-digit code to verify.",
                phone=request.phone,
                expires_in_minutes=settings.MSG91_OTP_EXPIRY,
            )

        result = await send_otp_sms(request.phone)

        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result["message"],
            )

        return OTPResponse(
            message="OTP sent successfully",
            phone=request.phone,
            expires_in_minutes=settings.MSG91_OTP_EXPIRY,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in request_otp: {e}")
        await log_error(e, "request_otp", {"phone": request.phone})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your request.",
        )


@router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp(request: OTPVerify):
    """Verify OTP and return JWT tokens."""
    try:
        if not settings.DEV_MODE:
            result = await verify_otp_sms(request.phone, request.otp)

            if not result["success"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result["message"],
                )

        user = await get_or_create_user(request.phone, request.name)
        user_id = str(user["_id"])

        access_token = create_access_token(user_id, request.phone)
        refresh_token = create_refresh_token(user_id, request.phone)

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in verify_otp: {e}")
        await log_error(e, "verify_otp", {"phone": request.phone})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while verifying OTP.",
        )


@router.post("/resend-otp", response_model=OTPResponse)
async def resend_otp(request: OTPRequest):
    """Resend OTP via MSG91 retry."""
    try:
        result = await resend_otp_sms(request.phone)

        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=result["message"],
            )

        return OTPResponse(
            message="OTP resent successfully",
            phone=request.phone,
            expires_in_minutes=settings.MSG91_OTP_EXPIRY,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in resend_otp: {e}")
        await log_error(e, "resend_otp", {"phone": request.phone})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while resending OTP.",
        )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshTokenRequest):
    """Exchange a valid refresh token for a new access token."""
    try:
        payload = verify_refresh_token(request.refresh_token)

        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
            )

        user_id = payload.get("sub")
        phone = payload.get("phone")

        user = await get_user_by_id(user_id)

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        if not user.get("active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is deactivated",
            )

        access_token = create_access_token(user_id, phone)

        return TokenResponse(
            access_token=access_token,
            refresh_token=request.refresh_token,
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in refresh_token: {e}")
        await log_error(e, "refresh_token", {})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while refreshing token.",
        )


@router.delete("/delete-account", response_model=DeleteAccountResponse)
async def delete_account(current_user: dict = Depends(get_current_user)):
    """Permanently delete the authenticated user's account and all associated data."""
    try:
        user_id = str(current_user["_id"])
        phone = current_user.get("phone", "")

        result = await delete_user_account(user_id, phone)

        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result["message"],
            )

        return DeleteAccountResponse(
            message=result["message"],
            deleted_counts=result["deleted_counts"],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in delete_account: {e}")
        await log_error(e, "delete_account", {"user_id": str(current_user.get("_id"))})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting your account.",
        )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get the current authenticated user's profile."""
    pro_expires_at = current_user.get("pro_expires_at")
    is_pro = (
        current_user.get("is_pro", False)
        and pro_expires_at is not None
        and pro_expires_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)
    )

    return UserResponse(
        id=str(current_user["_id"]),
        phone=current_user.get("phone") or current_user.get("email", ""),
        name=current_user.get("name"),
        created_at=current_user["created_at"],
        last_login=current_user.get("last_login"),
        active=current_user.get("active", True),
        is_pro=is_pro,
        pro_expires_at=pro_expires_at,
    )
