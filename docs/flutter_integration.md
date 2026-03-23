# SunoSekho — Flutter Integration Guide

## What's Live

### Audio Summary (Live)
Upload an image, PDF, or just type a topic — get back an AI-generated audio summary.

### Coming Soon
- Generate Podcast
- Generate Debate Podcast
- Live Debate

---

## Auth (Prerequisite)

All feature endpoints require a JWT Bearer token. The auth flow:

```
POST /api/v1/auth/request-otp   →  { "email": "user@mail.com" }
POST /api/v1/auth/verify-otp    →  { "email": "user@mail.com", "otp": "123456" }
                                 ←  { "access_token": "...", "refresh_token": "..." }
POST /api/v1/auth/refresh        →  { "refresh_token": "..." }
```

Store `access_token` and send it as:
```
Authorization: Bearer <access_token>
```

---

## Audio Summary Endpoint

### `POST /api/v1/summary/generate`

**Content-Type:** `multipart/form-data`
**Auth:** Bearer token required

### Request Fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `file` | File | No | — | Image (jpg/png/webp) or PDF. Max 20MB |
| `language` | String | No | `"english"` | Target language (see list below) |
| `voice` | String | No | `"female"` | `"male"` or `"female"` |
| `context` | String | No | — | Topic or extra context. Max 1000 chars |

> **Rule:** At least one of `file` or `context` must be provided.

### Two Modes

**Mode 1 — File Upload:**
User uploads an image or PDF. Backend extracts content, summarizes it, converts to audio.
```
file: document.pdf
language: "hindi"
voice: "male"
context: "focus on the key dates"    ← optional extra guidance
```

**Mode 2 — Topic Only:**
No file. User just types a topic. Backend generates a summary from LLM knowledge.
```
language: "english"
context: "How LLMs work"
voice: "female"
```

### Response

```json
{
  "audio_url": "https://soundsuno.blob.core.windows.net/user-files/summaries/abc123.mp3",
  "summary_text": "The generated summary text...",
  "language": "hindi",
  "voice": "male",
  "file_type": "pdf"
}
```

| Field | Description |
|-------|-------------|
| `audio_url` | Direct URL to the MP3 file. Playable in any audio player |
| `summary_text` | The text summary (useful to show as transcript) |
| `language` | The language used |
| `voice` | The voice used |
| `file_type` | `"pdf"`, `"image"`, or `"topic"` |

### Available Voices

| Value | Actual TTS Voice | Description |
|-------|------------------|-------------|
| `"male"` | onyx | Deep, clear male voice |
| `"female"` | nova | Warm, clear female voice |

### Available Languages

`english`, `hindi`, `bengali`, `tamil`, `telugu`, `marathi`, `gujarati`, `kannada`, `malayalam`, `punjabi`, `urdu`, `nepali`

### Error Responses

| Status | When |
|--------|------|
| `400` | No file and no context / unsupported file type / file too large / invalid voice |
| `401` | Missing or invalid Bearer token |
| `422` | PDF uploaded but no text could be extracted |
| `500` | Internal processing error |

---

## Key Notes for Flutter Dev

1. **Auth first** — user must be logged in. Store the JWT access token securely
2. **File is optional** — the generate button should work with just a topic typed in the context field
3. **Show loading state** — the backend does OCR + LLM + TTS. Show a progress indicator
4. **Audio URL is persistent** — stored in Azure Blob, can be replayed anytime
5. **`summary_text`** — use this to show a transcript alongside the audio player
6. **Voice** — just two options: `male` and `female`. Default `female`. Use a toggle, not a dropdown
7. **Language** — 12 options, use a dropdown: `english`, `hindi`, `bengali`, `tamil`, `telugu`, `marathi`, `gujarati`, `kannada`, `malayalam`, `punjabi`, `urdu`, `nepali`
8. **Max file size** — 20MB. Validate on client side before uploading
9. **Coming Soon features** — show them greyed out / locked. Just the cards, no backend yet
