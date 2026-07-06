# Auto Class Joiner

Automatically detects Google Meet links posted on Google Classroom (or added manually) and joins the meetings hands-free — then records, transcribes, and generates AI lecture notes, delivered straight to Telegram.

## How It Works

```
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Google Classroom │     │   Main Loop      │     │   Google Meet    │
│  API (polling)    │────▶│   (orchestrator) │────▶│   (Playwright)   │
│                   │     │                  │     │                  │
│  - Announcements  │     │  - Link detect   │     │  - Open link     │
│  - Coursework     │     │  - Schedule check│     │  - Mute mic/cam  │
│  - Course settings│     │  - Dedup links   │     │  - Click "Join"  │
└──────────────────┘     └──────────────────┘     └──────────────────┘
                                 │      ▲
                    ┌────────────┼──────┴───────────┐
                    ▼            ▼                  ▼
             ┌─────────────┐ ┌──────────────┐ ┌──────────────────┐
             │  Scheduler  │ │ Manual        │ │  Telegram Bot     │
             │  (optional  │ │ Meetings      │ │  (remote control) │
             │  weekly     │ │ (one-off      │ │                  │
             │  timetable) │ │ link + time)  │ │  /join, /addmeeting,
             │             │ │               │ │  /leave, /status...│
             └─────────────┘ └──────────────┘ └──────────────────┘
                                 │
                                 ▼
             ┌──────────────────────────────────────────────────┐
             │  Meeting Pipeline (once joined)                  │
             │  Record system audio → Whisper transcribe →      │
             │  AI notes (Anthropic/OpenAI/Gemini) → deliver    │
             │  via Telegram                                    │
             └──────────────────────────────────────────────────┘
```

There are three ways a meeting gets joined:
1. **Classroom detection** — polls Classroom announcements/coursework/course settings for Meet links, optionally gated by a recurring weekly `schedule.json` timetable.
2. **Manual one-off meetings** — a link + specific date/time added via `/addmeeting` in Telegram or by hand-editing `manual_meetings.json` (for guest lectures, makeup classes, or anything not posted to Classroom). See [Manual Meetings Format](#manual-meetings-format) below.
3. **Instant join** — `/join <link>` in Telegram joins a link immediately.

Once in a meeting, recording/transcription/AI notes work identically regardless of how it was joined.

## Prerequisites

- **Python 3.10+**
- **Google Chrome** installed on your machine
- **Google Cloud project** with Classroom API enabled (free)
- **ffmpeg** (only needed if you enable recording — required by Whisper)
- Optional: a **Telegram bot** (for remote control + note delivery) and an **AI API key** (Anthropic, OpenAI, or Gemini — for lecture notes)

## Setup (one time)

### Step 1: Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Go to **APIs & Services → Library**
4. Search for **Google Classroom API** and click **Enable**
5. Go to **APIs & Services → OAuth consent screen** and add yourself as a **Test User**
6. Go to **APIs & Services → Credentials**
7. Click **Create Credentials → OAuth client ID**
8. Choose **Desktop app** as the application type
9. Download the JSON file and save it as `credentials.json` in this project folder

### Step 2: Install Dependencies

```bash
pip install -r requirements.txt

# Install Playwright's browser binaries
playwright install chromium
```

`requirements.txt` covers Classroom API access, Playwright, Telegram control, audio recording (Windows WASAPI loopback), Whisper transcription, and AI summarization clients (Anthropic + Gemini by default; uncomment `openai` if you use that provider instead).

If you enable recording, also install ffmpeg (Whisper needs it):
```bash
winget install ffmpeg   # Windows
```

### Step 3: Configure

Edit `config.json` (auto-created on first run) and set at least your Chrome profile path:

```json
{
  "chrome_profile_dir": "C:\\Users\\<you>\\AppData\\Local\\Google\\Chrome\\User Data\\Profile 1",
  "poll_interval": 30,
  "mute_mic": true,
  "camera_off": true
}
```

**Finding your Chrome profile path:** open Chrome, go to `chrome://version`, and copy the **Profile Path** line.

> ⚠️ **Important:** Close Chrome before running the bot. Playwright needs exclusive
> access to the profile directory.

For Telegram remote control and AI lecture notes (both optional but recommended), see the full config reference and step-by-step setup in **[GUIDE.md](GUIDE.md)**.

### Step 4: Authenticate with Google

```bash
python main.py --setup
```

This opens a browser window — log in with your school Google account and grant Classroom read access. The token is saved locally in `token.json`.

## Usage

### Basic (join every detected link immediately)
```bash
python main.py
```

### With a class schedule (only join during scheduled times)
```bash
python main.py --schedule schedule_example.json
```

### Dry run (detect links but don't join)
```bash
python main.py --dry-run
```

### Monitor specific courses only
```bash
python main.py --courses 123456789 987654321
```

### Custom poll interval
```bash
python main.py --poll-interval 15
```

Manual one-off meetings (`manual_meetings.json`) and the Telegram bot are always active if configured — they don't require any extra CLI flags.

## Schedule Format

Create a `schedule.json` for recurring weekly classes:

```json
[
    {
        "name": "Physics 101",
        "day": "Monday",
        "start": "09:00",
        "end": "10:30"
    },
    {
        "name": "Calculus II",
        "day": "Tuesday",
        "start": "11:00",
        "end": "12:30"
    }
]
```

The `name` field is matched fuzzily against Classroom course names. If a detected Meet link doesn't match any scheduled class, it joins by default (safe fallback).

## Manual Meetings Format

For one-off meetings that never get posted to Classroom, add a link + a specific date/time to `manual_meetings.json` (see `manual_meetings_example.json`), or use `/addmeeting <link> <YYYY-MM-DD> <HH:MM> [title]` in Telegram:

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

The bot joins ~2 minutes before `join_at`, leaves after `duration_minutes`, and records/transcribes/summarizes exactly like a normal class. `status` is managed automatically. Full details, including all Telegram commands, are in **[GUIDE.md](GUIDE.md)**.

## Web UI

A browser-based alternative to Telegram for manual meetings: a form to add a meeting (name, link, time) and a live list of meetings by status, with completed ones expandable to show the AI summary and full notes. Two pieces — `python webapp.py` (FastAPI backend) and `frontend/` (React/Vite app) — both optional and independent of the bot process. See [GUIDE.md](GUIDE.md#web-ui) for dev vs. production run instructions.

## Telegram Remote Control

Once `telegram_bot_token` is set in `config.json` (see GUIDE.md for creating a bot), you can control the agent from your phone: check status, leave a meeting, force-join a link, schedule/cancel manual meetings, and receive transcripts/notes as they're generated. Full command list in [GUIDE.md](GUIDE.md#telegram-bot-commands).

## Recording, Transcription & AI Notes

If `recording_enabled` is set in `config.json`, every joined meeting (Classroom-detected, scheduled, or manual) is recorded via Windows system-audio loopback, transcribed locally with OpenAI Whisper, and summarized into lecture notes by your configured AI provider (Anthropic, OpenAI, or Gemini). Output files land in `recordings/`, `transcripts/`, and `notes/`, and notes are also delivered via Telegram if configured. See GUIDE.md for the full config keys and provider setup.

## Project Structure

```
auto-class-joiner/
├── main.py                     # Entry point & main loop (orchestrates everything below)
├── config.py                   # Configuration loader
├── classroom_monitor.py        # Google Classroom API polling
├── meet_joiner.py               # Playwright browser automation (join/leave/chat)
├── scheduler.py                 # Recurring weekly class schedule
├── manual_meetings.py           # One-off meetings (link + time), independent of Classroom
├── telegram_bot.py              # Telegram remote control & note delivery
├── webapp.py                     # Web UI backend (FastAPI)
├── frontend/                     # Web UI frontend (React/Vite)
├── meeting_pipeline.py          # Orchestrates record → transcribe → summarize → deliver
├── audio_recorder.py            # Windows WASAPI loopback audio recording
├── transcriber.py               # Local OpenAI Whisper transcription
├── ai_summarizer.py             # AI lecture notes (Anthropic / OpenAI / Gemini)
├── notifier.py                  # Desktop notifications
├── test_pipeline.py             # Manual test: join + record + transcribe + notes
├── test_chat.py                 # Manual test: join + send a Meet chat message
├── test_notes.py                # Manual test: summarize an existing transcript file
├── config.json                  # Your settings (auto-created)
├── credentials.json             # Google OAuth credentials (you provide)
├── token.json                   # Saved auth token (auto-created)
├── schedule_example.json        # Example recurring timetable
├── manual_meetings_example.json # Example one-off meeting entry
├── requirements.txt              # Python dependencies
├── recordings/                   # WAV audio files (if recording enabled)
├── transcripts/                  # Raw Whisper transcripts
├── notes/                        # AI-generated lecture notes (Markdown)
└── auto_joiner.log               # Runtime log file
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "credentials.json not found" | Download OAuth credentials from Google Cloud Console (Step 1) |
| Browser opens but isn't logged in | Set `chrome_profile_dir` in config.json to your actual Chrome profile |
| "Join now" button not found | Google may have changed the UI. Check `meet_joiner.py` selectors |
| CAPTCHA or "unusual activity" | Google detected automation. Wait a few hours, reduce poll frequency |
| Browser crashes on launch | Close all other Chrome windows first, or copy your profile to a new dir |
| Meeting requires admission | The bot clicks "Ask to join" — your teacher still needs to admit you |
| No audio recorded | Make sure speakers/headphones are connected; recording captures system audio, not mic |
| Whisper is slow | Set `"whisper_model": "tiny"` in config.json for faster (less accurate) results |
| Telegram commands not responding | Check `telegram_bot_token` in config.json and that `python-telegram-bot` is installed |

More troubleshooting (Telegram, AI notes, schedule matching) is in **[GUIDE.md](GUIDE.md#troubleshooting)**.

## Important Notes

- **Google Meet requires a visible browser window.** The bot cannot run headless because Meet verifies media capabilities. You can minimize the window, but it must exist.
- **Google's ToS:** Automated access to Google Meet is a gray area. Use this for personal convenience and be aware that Google could flag or restrict your account.
- **This runs locally on your machine.** Nothing is sent to external servers except the AI provider you configure (for note generation) and Telegram (if configured). Your Google credentials stay on your computer.
- **Keep Chrome closed** while the bot is running, since two processes can't share the same Chrome profile simultaneously.
- **Keep the PC running** — the bot only joins/records while the process is active.
