# SunoSekho Backend

AI-powered audio learning platform that transforms text, images, PDFs, and topics into high-quality audio content. Built with FastAPI and powered by OpenAI, supporting 12 Indian languages.

## Features

- **Audio Summaries** — Upload PDFs, images, or enter a topic to get a spoken summary
- **Stories** — Generate creative audio stories from prompts
- **Podcasts** — Two-speaker AI podcasts in discussion or debate format
- **Realtime Debates** — Live voice debates with an AI opponent via WebRTC
- **Daily News Feed** — Personalized audio news based on chosen topics
- **Community Feed** — Share and discover content created by other users
- **Multi-language** — English, Hindi, Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Urdu, Nepali

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | FastAPI + Uvicorn |
| Database | MongoDB (Motor async driver) |
| Auth | Phone OTP via MSG91, JWT tokens |
| AI | OpenAI (GPT-5-mini, GPT-4o-mini-tts, Realtime API) |
| Storage | Azure Blob Storage |
| OCR | Azure Document Intelligence |
| Payments | Razorpay |
| Runtime | Python 3.12+, Docker |

## Getting Started

### Prerequisites

- Python 3.12+
- MongoDB instance
- OpenAI API key
- Azure Blob Storage account
- Azure Document Intelligence resource
- MSG91 account (for OTP authentication)
- Razorpay account (for payments, optional)

### Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/your-org/sunosekho-backend.git
   cd sunosekho-backend
   ```

2. **Create a virtual environment and install dependencies**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```
   Or with [uv](https://docs.astral.sh/uv/):
   ```bash
   uv sync
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your actual values
   ```

4. **Run the server**
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

### Docker

```bash
docker build -t sunosekho-backend .
docker run -p 8000:8000 --env-file .env sunosekho-backend
```

## Environment Variables

| Variable | Description |
|----------|-------------|
| `APPNAME` | Application name |
| `MONGO_URI` | MongoDB connection string |
| `MONGO_DB_NAME` | MongoDB database name |
| `JWT_SECRET` | Secret key for signing JWT tokens |
| `OPENAI_API_KEY` | OpenAI API key |
| `AZURE_DOCUMENT_INT` | Azure Document Intelligence API key |
| `AZURE_DOCUMENT_ENDPOINT` | Azure Document Intelligence endpoint URL |
| `BLOB_KEY` | Azure Blob Storage access key |
| `BLOB_ACCOUNT_NAME` | Azure Blob Storage account name |
| `BLOB_CONTAINER` | Azure Blob Storage container name |
| `MSG91_AUTH_KEY` | MSG91 authentication key |
| `MSG91_TEMPLATE_ID` | MSG91 OTP template ID |
| `MSG91_SENDER_ID` | MSG91 sender ID |
| `MSG91_OTP_EXPIRY` | OTP expiry time in minutes |
| `MSG91_OTP_LENGTH` | OTP digit length |
| `RAZORPAY_KEY_ID` | Razorpay key ID |
| `RAZORPAY_KEY_SECRET` | Razorpay key secret |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay webhook verification secret |
| `PRO_PLAN_PRICE` | Pro plan price in INR (default: 99) |
| `PRO_PLAN_DURATION_DAYS` | Pro plan duration in days (default: 30) |
| `ENVIRONMENT` | `development` (shows API docs) or `production` |

## API Endpoints

Base path: `/api/v1`

### Auth (`/auth`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/request-otp` | Send OTP to phone number |
| POST | `/verify-otp` | Verify OTP and get JWT tokens |
| POST | `/resend-otp` | Resend OTP (text or voice) |
| POST | `/refresh` | Refresh access token |
| GET | `/me` | Get current user profile |
| DELETE | `/delete-account` | Delete user account and all data |

### Summary (`/summary`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/generate` | Generate audio summary from text, image, or PDF |
| GET | `/history` | Get paginated summary history |
| GET | `/history/{id}` | Get a specific summary |
| DELETE | `/history/{id}` | Delete a summary |

### Story (`/story`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/generate` | Generate an audio story |

### Podcast (`/podcast`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/generate` | Generate a two-speaker podcast |

### Debate (`/debate`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/session` | Start a realtime AI debate session |

### News (`/news`)
| Method | Path | Description |
|--------|------|-------------|
| GET | `/topics` | Get user's news topics |
| PUT | `/topics` | Set news topics (1-5) |
| GET | `/feed` | Get daily news feed |
| GET | `/feed/{id}` | Get a specific news item |

### Feed (`/feed`)
| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Browse community feed |
| PATCH | `/share/{id}` | Toggle public sharing |
| POST | `/like/{id}` | Like/unlike content |
| GET | `/user/{id}` | Get a user's shared content |

### Tasks (`/tasks`)
| Method | Path | Description |
|--------|------|-------------|
| GET | `/{task_id}` | Poll background task status |

### Payments (`/payments`)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/create-order` | Create a Razorpay payment order |
| POST | `/verify` | Verify payment and activate Pro |

### Other
| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Homepage |
| GET | `/health` | Health check |

API documentation is available at `/docs` (Swagger) and `/redoc` when `ENVIRONMENT=development`.

## Project Structure

```
app/
├── main.py              # FastAPI entry point
├── core/
│   ├── config.py        # Environment configuration
│   ├── database.py      # MongoDB connection (Motor)
│   ├── prompts.py       # All LLM/TTS prompts
│   └── rate_limit.py    # Concurrency semaphores
├── auth/                # Phone OTP authentication
├── services/
│   ├── llm.py           # OpenAI LLM calls
│   ├── tts.py           # Text-to-speech generation
│   ├── storage.py       # Azure Blob Storage
│   └── ocr.py           # PDF text extraction
├── summary/             # Audio summary generation
├── story/               # Story generation
├── podcast/             # Two-speaker podcast generation
├── debate/              # Realtime debate sessions
├── news/                # Daily news feed
├── feed/                # Community feed
├── tasks/               # Background task management
├── payments/            # Razorpay integration
└── errors/              # Error logging (admin)
```

## How Content Generation Works

All content generation runs as background tasks:

1. Client calls a `/generate` endpoint
2. Server returns a `task_id` immediately (HTTP 202)
3. Background task runs: LLM generates text, TTS converts to audio, audio uploads to blob storage
4. Client polls `GET /tasks/{task_id}` until status is `completed`
5. Response includes the audio URL and metadata

## License

MIT
