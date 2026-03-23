# SunoSekho Backend

## Structure

```
app/
├── main.py              # FastAPI entry point
├── core/
│   ├── config.py        # Pydantic Settings (env vars)
│   ├── database.py      # MongoDB connection
│   └── prompts.py       # All LLM/TTS prompts (single source of truth)
├── auth/
│   ├── routes.py        # Auth endpoints
│   ├── schemas.py       # Auth models
│   └── utils.py         # Auth utilities
├── services/
│   ├── llm.py           # LLM calls (OpenAI)
│   ├── tts.py           # Text-to-speech generation
│   ├── storage.py       # Blob storage
│   └── ocr.py           # OCR processing
├── summary/
│   ├── routes.py        # Summary endpoints
│   ├── schemas.py       # Summary models
│   └── utils.py         # Summary utilities
├── story/
│   ├── routes.py        # Story endpoints
│   └── schemas.py       # Story models
├── podcast/
│   ├── routes.py        # Podcast endpoints
│   └── schemas.py       # Podcast models
├── debate/
│   ├── routes.py        # Realtime debate sessions
│   └── schemas.py       # Debate models & voice/language maps
├── news/
│   ├── routes.py        # News feed endpoints
│   ├── schemas.py       # News models
│   └── utils.py         # News feed generation
├── feed/
│   ├── routes.py        # Community feed endpoints
│   ├── schemas.py       # Feed models
│   └── utils.py         # Feed utilities
└── tasks/
    ├── routes.py        # Background task endpoints
    ├── schemas.py       # Task models
    ├── runners.py       # Background task runners
    └── utils.py         # Task utilities
```

## Core Files

### `app/core/database.py`
MongoDB client using Motor. **YOU MUST use these functions:**
- `get_db()` - Get database instance
- `get_client()` - Get/initialize client (connection pool: 50)
- `close_client()` - Cleanup on shutdown
- `log_error()` - Log errors to `error_logs_sunosekho` collection

### `app/core/config.py`
Pydantic Settings loading from `.env`:
- `APPNAME` (also accessible as `APP_NAME` property)
- `APP_VERSION`
- `MONGO_URI`
- `MONGO_DB_NAME`

### `app/core/prompts.py`
Single source of truth for all LLM and TTS prompts. **Always define new prompts here** and import where needed. Never inline prompts in service/route files.

### `app/auth/`
Phone-based authentication via MSG91 SMS OTP.
- `/auth/request-otp` — sends OTP to Indian mobile number via MSG91
- `/auth/verify-otp` — verifies OTP via MSG91, returns JWT tokens
- `/auth/resend-otp` — resends OTP via text or voice (MSG91 retry)
- `/auth/refresh` — exchanges refresh token for new access token
- `/auth/me` — returns authenticated user profile

User identifier is `phone` (format: `919876543210`, no `+` prefix). JWT payload contains `phone` field.
MSG91 handles OTP generation, delivery, rate limiting, and verification. Backend only manages JWT tokens and user creation.
Dependency: `httpx` for async HTTP calls to MSG91.

## Rules

- Always use `await get_db()` for database access
- Always use `await log_error()` for exception logging
- Never create new MongoDB clients
- Always define prompts in `app/core/prompts.py` — never inline in services or routes

## Docker & Deployment

- `Dockerfile` at project root — Python 3.13-slim, installs from `requirements.txt`, runs `uvicorn app.main:app`
- `.dockerignore` excludes `.env`, `.venv`, `__pycache__`, `.git`, `uv.lock`
- Build: `docker build -t sunosekho-backend .`
- Run locally: `docker run -p 8000:8000 --env-file .env sunosekho-backend`
- Entry point: `app.main:app` (NOT the root `main.py` — that's unused)
- `ENVIRONMENT` env var controls docs visibility: `development` shows `/docs` and `/redoc`, `production` hides them
- Environment variables are passed via `.env` locally, via Azure App Settings in production