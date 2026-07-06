# Auto Class Joiner — Setup & Usage Guide

## Quick Start (if already set up)

```bash
# Normal run — no schedule, joins every detected/manual link
python main.py

# Normal run with a recurring weekly timetable
python main.py --schedule schedule.json

# Test mode (detect links but don't join)
python main.py --schedule schedule.json --dry-run

# Test the meeting pipeline (recording + AI notes)
python test_pipeline.py

# Test chat messaging
python test_chat.py

# Test AI note generation from an existing transcript
python test_notes.py

# Login to bot's browser (if session expired)
python meet_joiner.py
```

Manual one-off meetings (`manual_meetings.json`) and the Telegram bot (if
configured) run automatically alongside any of the above — no extra flags
needed. To send a chat message or leave a meeting from the terminal instead
of Telegram, write directly to the signal files the bot polls every 2
seconds: `leave_signal.txt` (any content), `chat_signal.txt` (message text),
`join_signal.txt` (a Meet link).

---

## First Time Setup

### 1. Install Python Packages

```bash
pip install -r requirements.txt
playwright install chromium
```

For recording & AI notes, also install:

```bash
pip install PyAudioWPatch openai-whisper google-genai
```

And install ffmpeg (needed by Whisper):

```bash
winget install ffmpeg
```

### 2. Google Cloud Setup (for Classroom API)

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project
3. Go to **APIs & Services → Library** → search **Google Classroom API** → Enable
4. Go to **APIs & Services → OAuth consent screen** → set up → add yourself as Test User
5. Go to **APIs & Services → Credentials** → Create Credentials → **OAuth client ID**
6. Choose **Desktop app** → Download JSON → rename to `credentials.json` → put in project folder

### 3. Authenticate with Google

```bash
python main.py --setup
```

This opens a browser — log in with your school Google account. Token is saved to `token.json`.

### 4. Set Chrome Profile Path

Open Chrome, go to `chrome://version`, find the **Profile Path** line. Put that in `config.json`.

### 5. Telegram Bot Setup

1. Open Telegram → message **@BotFather** → send `/newbot`
2. Give it a name and username → copy the token
3. Put token in `config.json`
4. Run the bot, message it `/id` to get your user ID
5. Add your ID to `telegram_allowed_users` in `config.json`

### 6. Gemini API (free, for AI notes)

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
2. Create an API key (free, no credit card)
3. Put it in `config.json`

---

## config.json — Full Example

```json
{
    "poll_interval": 30,
    "credentials_file": "credentials.json",
    "token_file": "token.json",
    "chrome_profile_dir": "C:\\Users\\admin\\AppData\\Local\\Google\\Chrome\\User Data\\Profile 1",
    "chrome_binary": "",
    "headless": false,
    "mute_mic": true,
    "camera_off": true,
    "join_timeout": 30,
    "max_meeting_duration": 0,
    "notifications_enabled": false,
    "auto_chat_message": "",

    "telegram_bot_token": "7123456789:AAHxxxxx",
    "telegram_fixed_chat_message": "Assalam o Alaikum sir",
    "telegram_allowed_users": [123456789, 987654321],
    "telegram_allowed_groups": [],

    "recording_enabled": true,
    "whisper_model": "base",
    "whisper_language": null,
    "ai_provider": "gemini",
    "gemini_api_key": "AIzaSy_xxxxx",
    "ai_model": "gemini-2.0-flash",

    "scopes": [
        "https://www.googleapis.com/auth/classroom.courses.readonly",
        "https://www.googleapis.com/auth/classroom.announcements.readonly",
        "https://www.googleapis.com/auth/classroom.course-work.readonly",
        "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly"
    ]
}
```

`ai_provider` can be `"anthropic"` (default), `"openai"`, or `"gemini"` — set the
matching key (`anthropic_api_key`, `openai_api_key`, or `gemini_api_key`).
Gemini is shown above since it has a free tier.

---

## Commands

### Main Program

| Command | What it does |
|---------|-------------|
| `python main.py --schedule schedule.json` | Run the bot with your timetable |
| `python main.py --schedule schedule.json --dry-run` | Detect links but don't join |
| `python main.py --setup` | First-time Google login |
| `python main.py --poll-interval 15` | Check Classroom every 15 seconds |
| `python main.py --courses 123 456` | Only monitor specific course IDs |

### Testing

| Command | What it does |
|---------|-------------|
| `python test_pipeline.py` | Join a test meeting, record, transcribe, get AI notes |
| `python test_chat.py` | Join a test meeting and test chat messaging |
| `python test_notes.py` | Generate AI notes from an existing transcript file |
| `python meet_joiner.py` | Open bot's browser to log in manually |

### Telegram Bot Commands

| Command | What it does |
|---------|-------------|
| `/send` | Send the fixed message in Meet chat |
| `/status` | Check if bot is in a meeting + recording status |
| `/leave` | Leave the current meeting |
| `/join <link>` | Join a Meet link right now |
| `/addmeeting <link> <YYYY-MM-DD> <HH:MM> [title]` | Schedule a one-off meeting to join later |
| `/meetings` | List upcoming manually-scheduled meetings |
| `/cancelmeeting <id>` | Cancel a manually-scheduled meeting |
| `/schedule` | Show today's classes |
| `/id` | Show your Telegram user/chat ID |
| Any message | Also triggers the fixed chat message |

---

## Schedule Format (schedule.json)

```json
[
    {
        "name": "AI",
        "day": "Monday",
        "start": "09:05",
        "end": "10:05"
    }
]
```

- `name` is fuzzy matched — "AI" matches "AI-2002 AI Spring 2026"
- More specific names win — "AI Lab" beats "AI" for "AI Lab 6th Sem"
- Grace period: bot joins from 10 min before start until class end
- Links posted hours early are ignored

---

## Manual Meetings Format (manual_meetings.json)

For one-off meetings that aren't posted to Classroom (guest lectures, makeup
classes, personal calls) — add a link + a specific date/time and the bot
joins automatically, records, and generates notes exactly like a normal class.

Two ways to add one:
- **Telegram**: `/addmeeting <link> <YYYY-MM-DD> <HH:MM> [title]`
- **Hand-edit** `manual_meetings.json` directly (see `manual_meetings_example.json`):

```json
[
    {
        "id": "a1b2c3d4",
        "link": "https://meet.google.com/abc-defg-hij",
        "title": "Guest Lecture",
        "join_at": "2026-07-06T14:00:00",
        "duration_minutes": 60,
        "status": "pending"
    }
]
```

- Bot joins 2 min before `join_at` and leaves `duration_minutes` after
- `status` moves `pending → joined → processing → done` (`processing` = left
  the meeting, transcribing/summarizing; `missed`/`failed` if the window
  elapsed with the bot offline, or the pipeline errored out)
- `/meetings` lists upcoming ones; `/cancelmeeting <id>` removes one

---

## Web UI

A third way to add manual meetings — and the only way to see their AI
summary/notes in a browser instead of Telegram. Two pieces, both optional
and independent of the bot process:

- **`webapp.py`** — a small FastAPI backend. Reads/writes the same
  `manual_meetings.json` the bot uses, and serves the built frontend.
- **`frontend/`** — a React (Vite) single-page app: a form to add a meeting
  (name, Meet link, date/time, optional duration) and a live-updating list of
  meetings grouped by status, with an expandable summary/notes view for
  completed ones.

**Development** (hot-reloading frontend + API on separate ports):
```bash
python webapp.py                # API on http://127.0.0.1:8787
cd frontend && npm install && npm run dev   # UI on http://localhost:5173, proxies /api to 8787
```

**Production** (single process, one port):
```bash
cd frontend && npm run build    # writes frontend/dist
cd .. && python webapp.py       # now serves the built UI directly at http://127.0.0.1:8787
```

The web UI only manages *manual* meetings — Classroom-detected ones aren't
listed there, same as `/meetings` in Telegram.

---

## How It All Works

```
1. Bot polls Google Classroom every 30 seconds
2. Finds a Meet link → checks schedule → within grace period?
3. Opens Chrome with your profile → mutes mic/cam → clicks Join
4. Starts recording system audio
5. Telegram commands work every 2 seconds (chat, leave, status)
6. Class ends → stops recording → Whisper transcribes → Gemini writes notes
7. Notes delivered via Telegram
```

---

## Folder Structure

```
auto-class-joiner/
├── main.py                     # Main bot / orchestrator
├── classroom_monitor.py        # Google Classroom API polling
├── meet_joiner.py               # Playwright browser automation
├── scheduler.py                 # Recurring weekly schedule
├── manual_meetings.py           # One-off meetings (link + time)
├── telegram_bot.py              # Telegram remote control
├── webapp.py                     # Web UI backend (FastAPI)
├── frontend/                     # Web UI frontend (React/Vite)
├── meeting_pipeline.py          # Record → transcribe → summarize → deliver
├── audio_recorder.py            # System audio recording
├── transcriber.py                # Whisper transcription
├── ai_summarizer.py              # AI lecture notes
├── config.json                   # Your settings
├── credentials.json              # Google OAuth (you provide)
├── token.json                    # Saved Google auth (auto-created)
├── schedule.json                 # Your recurring timetable
├── manual_meetings.json          # One-off meetings (link + time)
├── recordings/                   # WAV audio files
├── transcripts/                  # Raw transcripts
├── notes/                        # AI-generated lecture notes
└── auto_joiner.log               # Log file
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Browser opens but not logged in | Close Chrome first, or run `python meet_joiner.py` to log in |
| "credentials.json not found" | Download from Google Cloud Console |
| Telegram /id not working | Check token in config.json, run `pip install python-telegram-bot` |
| Chat message not sending | Replace meet_joiner.py with latest version |
| "Access denied" on Google login | Add yourself as Test User in OAuth consent screen |
| Whisper is slow | Use `"whisper_model": "tiny"` for faster (less accurate) results |
| No audio recorded | Make sure speakers/headphones are connected |
| Joins wrong class | Check schedule.json names — more specific names prevent mismatches |
| Manual meeting never joined | Check `manual_meetings.json` — if `join_at` fully elapsed while the bot was offline, status flips to `missed` instead of joining late |

---

## Important Notes

- **Close Chrome** before running the bot (can't share profile)
- **Keep PC running** — bot needs to be active to join classes
- Recording captures ALL system audio — don't play other stuff during class
- Whisper `base` model is fine for English. Use `medium` for Urdu/mixed languages
- Gemini free tier: 15 requests/min, 1M tokens/day — plenty for all lectures
