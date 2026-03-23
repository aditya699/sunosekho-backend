# Daily News Feed - Flutter UI Documentation

## Overview

A personalized daily news feed where users select 1-5 topics and receive audio news summaries. Each topic becomes an individual news card with its own audio player.

---

## User Flow

```
1. First-time user → Topic Selection Screen
2. Topics saved → News Feed Screen (empty state if not generated)
3. User taps "Generate" → Loading state → Feed populates
4. Returning user (same day) → Shows cached feed instantly
5. Next day → Can generate fresh feed
```

---

## Screens

### Screen 1: Topic Selection

**Route:** `/news/topics`

**Purpose:** Let users pick 1-5 news topics they care about.

#### UI Elements

| Element | Description |
|---------|-------------|
| Header | "What interests you?" or "Your News Topics" |
| Topic chips/tags | Predefined suggestions (AI, Tech, Sports, Politics, Business, Health, Entertainment, Science, World News, etc.) |
| Custom input | Text field to add custom topics |
| Selected topics | Show as highlighted chips with "X" to remove |
| Counter | "2/5 topics selected" |
| Save button | Disabled until 1+ topics selected |

#### Validation Rules
- Minimum: 1 topic
- Maximum: 5 topics
- Each topic: minimum 2 characters
- Duplicates auto-removed (case-insensitive)

#### States
- **Empty:** No topics selected yet
- **Partial:** 1-4 topics selected
- **Full:** 5 topics selected (hide add option)
- **Saving:** Button shows loading spinner

---

### Screen 2: News Feed (Main Screen)

**Route:** `/news/feed`

**Purpose:** Display today's personalized news cards with audio.

#### Layout Structure

```
┌─────────────────────────────────┐
│  Header: "Your Daily Brief"    │
│  Subtitle: "February 1, 2026"  │
│  [Edit Topics button]          │
├─────────────────────────────────┤
│                                 │
│  ┌─────────────────────────┐   │
│  │ Topic: AI               │   │
│  │ ───────────────────────│   │
│  │ Title: "OpenAI..."     │   │
│  │                         │   │
│  │ Summary text preview... │   │
│  │                         │   │
│  │ [▶ Play] advancement bar│  │
│  └─────────────────────────┘   │
│                                 │
│  ┌─────────────────────────┐   │
│  │ Topic: Cricket          │   │
│  │ ───────────────────────│   │
│  │ Title: "India vs..."   │   │
│  │ ...                     │   │
│  └─────────────────────────┘   │
│                                 │
│  (Scrollable list of cards)    │
│                                 │
└─────────────────────────────────┘
```

#### News Card Component

Each topic = 1 card. Design as individual news article cards.

| Element | Description |
|---------|-------------|
| Topic badge | Small colored label at top (e.g., "AI", "Sports") |
| Title | Bold, 1-2 lines, generated headline |
| Summary preview | 2-3 lines of summary text, expandable |
| Audio player | Play/pause button + progress bar + duration |
| Expand button | "Read more" to show full summary text |
| Timestamp | "Generated at 9:30 AM" (optional) |

#### Card Visual Style (News Feed Vibe)
- Clean white/dark cards with subtle shadow
- Rounded corners (12-16px)
- Topic badge with category color coding
- Generous padding (16-20px)
- Clear visual hierarchy: Topic → Title → Summary → Audio
- Spacing between cards (12-16px)

#### Audio Player Design
- Circular play/pause button
- Linear progress bar showing playback position
- Duration display (e.g., "2:34 / 5:12")
- Optional: playback speed (1x, 1.5x, 2x)

---

## Screen States

### Feed Screen States

#### 1. No Topics Set
```
┌─────────────────────────────────┐
│                                 │
│      [Icon: Newspaper]         │
│                                 │
│   "Set up your news feed"      │
│                                 │
│   Choose topics you care about │
│   to get personalized news.    │
│                                 │
│   [Choose Topics] button       │
│                                 │
└─────────────────────────────────┘
```

#### 2. Topics Set, No Feed Yet
```
┌─────────────────────────────────┐
│                                 │
│      [Icon: Sparkles]          │
│                                 │
│   "Ready to generate"          │
│                                 │
│   Your topics: AI, Cricket,    │
│   Technology                   │
│                                 │
│   [Generate Today's Feed]      │
│                                 │
└─────────────────────────────────┘
```

#### 3. Generating (Loading)
```
┌─────────────────────────────────┐
│                                 │
│   "Creating your news brief"   │
│                                 │
│   [Animated progress]          │
│                                 │
│   ✓ AI - Done                  │
│   ◐ Cricket - Generating...    │
│   ○ Technology - Waiting       │
│                                 │
│   This may take a moment...    │
│                                 │
└─────────────────────────────────┘
```
**Note:** Generation takes 30-60 seconds. Show per-topic progress if possible, or a general loading animation.

#### 4. Feed Generated (Success)
- Show scrollable list of news cards
- Pull-to-refresh disabled (once per day)
- Show "Generated at [time]" in header

#### 5. Partial Success
- Some cards show normally
- Failed topics show error card:
```
┌─────────────────────────────┐
│ Topic: Politics             │
│ ─────────────────────────── │
│ [Error icon]                │
│ "Couldn't load this topic"  │
│ [Retry] button (optional)   │
└─────────────────────────────┘
```

#### 6. Complete Failure
```
┌─────────────────────────────────┐
│                                 │
│      [Icon: Error]             │
│                                 │
│   "Something went wrong"       │
│                                 │
│   We couldn't generate your    │
│   news feed. Please try again. │
│                                 │
│   [Try Again] button           │
│                                 │
└─────────────────────────────────┘
```

---

## API Reference

### Base URL
```
/api/v1/news
```

### Authentication
All endpoints require Bearer token in header:
```
Authorization: Bearer <access_token>
```

---

### 1. Get Topics

**Endpoint:** `GET /topics`

**Response:**
```json
{
  "topics": ["AI", "Cricket", "Technology"],
  "updated_at": "2026-02-01T10:30:00Z"
}
```

**Empty state:**
```json
{
  "topics": [],
  "updated_at": null
}
```

---

### 2. Update Topics

**Endpoint:** `PUT /topics`

**Request:**
```json
{
  "topics": ["AI", "Cricket", "Technology"]
}
```

**Response:**
```json
{
  "topics": ["AI", "Cricket", "Technology"],
  "updated_at": "2026-02-01T10:30:00Z"
}
```

**Validation Errors (422):**
```json
{
  "detail": [
    {
      "loc": ["body", "topics"],
      "msg": "At least 1 valid topic required (min 2 characters each)",
      "type": "value_error"
    }
  ]
}
```

---

### 3. Generate Daily Feed

**Endpoint:** `POST /feed/generate`

**Response (Fresh generation):**
```json
{
  "message": "Generated 3/3 topic summaries",
  "was_cached": false,
  "feed": {
    "feed_date": "2026-02-01",
    "total_topics": 3,
    "successful_count": 3,
    "created_at": "2026-02-01T10:35:00Z",
    "summaries": [
      {
        "topic": "AI",
        "title": "OpenAI Announces Major Breakthrough",
        "summary_text": "In a significant development today...",
        "audio_url": "https://blob.azure.../ai-summary.mp3",
        "success": true,
        "error": null
      },
      {
        "topic": "Cricket",
        "title": "India Secures Victory in Test Match",
        "summary_text": "The Indian cricket team achieved...",
        "audio_url": "https://blob.azure.../cricket-summary.mp3",
        "success": true,
        "error": null
      }
    ]
  }
}
```

**Response (Cached - already generated today):**
```json
{
  "message": "Today's feed already generated",
  "was_cached": true,
  "feed": { ... }
}
```

**Response (Partial success):**
```json
{
  "message": "Generated 2/3 topic summaries",
  "was_cached": false,
  "feed": {
    "summaries": [
      { "topic": "AI", "success": true, ... },
      { "topic": "Cricket", "success": true, ... },
      {
        "topic": "Politics",
        "title": null,
        "summary_text": null,
        "audio_url": null,
        "success": false,
        "error": "API rate limit exceeded"
      }
    ]
  }
}
```

**Error - No topics set (400):**
```json
{
  "detail": "No topics configured. Please set topics first using PUT /api/v1/news/topics"
}
```

---

### 4. Get Today's Feed

**Endpoint:** `GET /feed/today`

**Response (Feed exists):**
```json
{
  "feed_date": "2026-02-01",
  "total_topics": 3,
  "successful_count": 3,
  "created_at": "2026-02-01T10:35:00Z",
  "summaries": [ ... ]
}
```

**Response (No feed yet - 404):**
```json
{
  "detail": "No feed generated for today. Use POST /api/v1/news/feed/generate to create one."
}
```

---

## Implementation Notes

### Caching Behavior
- Feed is generated **once per day** per user
- Calling generate again same day returns cached version (`was_cached: true`)
- Use `GET /feed/today` to check if feed exists without generating
- New day = new feed can be generated

### Recommended Flow

```
App Launch
    │
    ▼
GET /topics
    │
    ├── Empty? → Show "Choose Topics" screen
    │
    ▼
GET /feed/today
    │
    ├── 404? → Show "Generate" button
    │
    ├── 200? → Display feed cards
    │
    ▼
User taps "Generate"
    │
    ▼
POST /feed/generate
    │
    ├── Show loading (30-60 sec)
    │
    ▼
Display feed cards
```

### Audio Playback
- Audio URLs are direct MP3 links from Azure Blob Storage
- Support streaming playback
- Consider background audio support
- Save playback position if user navigates away

### Topic Color Coding (Suggestion)
Assign colors to common topics for visual distinction:

| Topic | Color |
|-------|-------|
| AI / Technology | Blue |
| Sports / Cricket | Green |
| Politics | Red |
| Business | Orange |
| Entertainment | Purple |
| Health | Teal |
| Science | Indigo |
| World News | Gray |

---

## Component Checklist

### Topic Selection Screen
- [ ] Topic input field
- [ ] Suggested topic chips
- [ ] Selected topics display (with remove)
- [ ] Topic counter (X/5)
- [ ] Save button with loading state
- [ ] Validation error messages

### News Feed Screen
- [ ] Header with date
- [ ] Edit topics button
- [ ] News card list (scrollable)
- [ ] Empty state (no topics)
- [ ] Ready state (topics set, no feed)
- [ ] Loading state (generating)
- [ ] Error state (generation failed)
- [ ] Pull-to-refresh (only if no feed today)

### News Card Component
- [ ] Topic badge with color
- [ ] Title text
- [ ] Summary text (expandable)
- [ ] Audio player (play/pause)
- [ ] Progress bar
- [ ] Duration display
- [ ] Error state variant

### Audio Player
- [ ] Play/pause toggle
- [ ] Progress bar (seekable)
- [ ] Current time / total time
- [ ] Loading state while buffering
- [ ] Optional: speed control
