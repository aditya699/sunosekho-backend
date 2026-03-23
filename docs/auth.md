# Auth Planning - SunoSekho

## Overview
Phone OTP based authentication for +91 numbers only.

---

## Flow

```
1. User enters phone + name
2. Backend generates 6-digit OTP
3. Backend stores OTP (60s expiry)
4. MSG91 sends SMS
5. User enters OTP
6. Backend verifies → returns JWT tokens
7. User is logged in
```

---

## Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/send-otp` | Send OTP to phone |
| POST | `/auth/verify-otp` | Verify OTP, return tokens |
| POST | `/auth/resend-otp` | Resend OTP (30s cooldown) |
| POST | `/auth/refresh` | Get new access token |
| GET | `/auth/me` | Get current user (protected) |
| POST | `/auth/logout` | Invalidate refresh token |

---

## Request/Response

### POST /auth/send-otp
```json
// Request
{
  "phone": "+919876543210",
  "name": "Aditya"
}

// Response
{
  "message": "OTP sent",
  "expires_in": 60
}
```

### POST /auth/verify-otp
```json
// Request
{
  "phone": "+919876543210",
  "otp": "482910",
  "platform": "mobile"  // or "web"
}

// Response
{
  "access_token": "eyJhbG...",
  "refresh_token": "abc123...",
  "user": {
    "id": "...",
    "phone": "+919876543210",
    "name": "Aditya"
  }
}
```

### POST /auth/refresh
```json
// Request
{
  "refresh_token": "abc123..."
}

// Response
{
  "access_token": "eyJhbG..."
}
```

---

## Database Collections

### otps (temporary)
```json
{
  "phone": "+919876543210",
  "otp": "482910",
  "expires_at": "2026-01-19T10:01:00Z",
  "attempts": 0,
  "created_at": "2026-01-19T10:00:00Z"
}
```

### users
```json
{
  "_id": "ObjectId",
  "phone": "+919876543210",
  "name": "Aditya",
  "created_at": "2026-01-19T10:00:00Z",
  "last_login": "2026-01-19T10:00:00Z"
}
```

### refresh_tokens
```json
{
  "_id": "ObjectId",
  "token": "abc123...",
  "user_id": "ObjectId",
  "platform": "mobile",
  "expires_at": "2026-02-18T10:00:00Z",
  "is_revoked": false,
  "created_at": "2026-01-19T10:00:00Z"
}
```

---

## Security Rules

### OTP
- 6 digits
- 60 second expiry
- Max 3 wrong attempts
- 30 second cooldown for resend
- Max 5 OTPs per phone per hour

### Tokens
- Access token: 15 minutes
- Refresh token: 30 days
- Refresh token stored in DB (can revoke)

---

## Folder Structure

```
app/
├── main.py
├── core/
│   ├── config.py
│   ├── database.py
│   └── security.py      # JWT encode/decode
└── auth/
    ├── __init__.py
    ├── routes.py        # endpoints
    ├── schemas.py       # pydantic models
    ├── services.py      # business logic
    └── utils.py         # OTP generation, MSG91
```

---

## External Dependencies

### MSG91 (SMS Provider)
- Status: DLT registration pending (24-48 hrs)
- Need: Sender ID + Template ID after approval

### Environment Variables
```
MONGO_URI=
MONGO_DB_NAME=sunosekho
JWT_SECRET=
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=30
MSG91_AUTH_KEY=
MSG91_TEMPLATE_ID=
```

---

## Platform Handling

| Platform | Access Token | Refresh Token |
|----------|--------------|---------------|
| Mobile | Response body | Response body → secure_storage |
| Web | Response body | httpOnly cookie |

---

## Dev Mode (Before MSG91 Ready)

For testing without real SMS:
- Generate OTP
- Log to console instead of sending SMS
- Everything else works same

```python
if settings.DEV_MODE:
    logger.info(f"OTP for {phone}: {otp}")
else:
    await send_sms_msg91(phone, otp)
```

---

## Checklist

### Backend
- [ ] `app/core/security.py` - JWT functions
- [ ] `app/auth/schemas.py` - Pydantic models
- [ ] `app/auth/services.py` - OTP + user logic
- [ ] `app/auth/utils.py` - MSG91 integration
- [ ] `app/auth/routes.py` - All endpoints
- [ ] Test with mock OTP

### Flutter
- [ ] Phone input screen
- [ ] OTP input screen
- [ ] Secure storage for tokens
- [ ] Auth state management
- [ ] Protected route handling

### After DLT Approval
- [ ] Register Sender ID (SUNOSE)
- [ ] Register OTP template
- [ ] Get Template ID
- [ ] Add to MSG91 dashboard
- [ ] Update environment variables
- [ ] Test real SMS