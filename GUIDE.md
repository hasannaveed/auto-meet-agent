# Auto Class Joiner — Setup & Usage Guide

## Quick Start (if already set up)

```bash
# Normal run
python main.py --schedule schedule.json

# Test mode (detect links but don't join)
python main.py --schedule schedule.json --dry-run

# Test the meeting pipeline (recording + AI notes)
python test_pipeline.py

# Test chat messaging
python test_chat.py

# Login to bot's browser (if session expired)
python meet_joiner.py

# Send chat via terminal
python send_chat.py "your message"
```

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
| `python meet_joiner.py` | Open bot's browser to log in manually |
| `python send_chat.py "message"` | Send a chat message to active meeting |

### Telegram Bot Commands

| Command | What it does |
|---------|-------------|
| `/send` | Send the fixed message in Meet chat |
| `/status` | Check if bot is in a meeting + recording status |
| `/leave` | Leave the current meeting |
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
├── main.py                  # Main bot
├── config.json              # Your settings
├── credentials.json         # Google OAuth (you provide)
├── token.json               # Saved Google auth (auto-created)
├── schedule.json            # Your timetable
├── recordings/              # WAV audio files
├── transcripts/             # Raw transcripts
├── notes/                   # AI-generated lecture notes
└── auto_joiner.log          # Log file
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

---

## Important Notes

- **Close Chrome** before running the bot (can't share profile)
- **Keep PC running** — bot needs to be active to join classes
- Recording captures ALL system audio — don't play other stuff during class
- Whisper `base` model is fine for English. Use `medium` for Urdu/mixed languages
- Gemini free tier: 15 requests/min, 1M tokens/day — plenty for all lectures
