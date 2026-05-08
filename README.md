# Auto Class Joiner

Automatically detects Google Meet links posted on Google Classroom and joins the meetings — hands-free.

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
                                 │
                          ┌──────┴───────┐
                          │  Scheduler   │
                          │  (optional)  │
                          │              │
                          │ Only join if │
                          │ class is now │
                          └──────────────┘
```

## Prerequisites

- **Python 3.10+**
- **Google Chrome** installed on your machine
- **Google Cloud project** with Classroom API enabled (free)

## Setup (one time)

### Step 1: Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Go to **APIs & Services → Library**
4. Search for **Google Classroom API** and click **Enable**
5. Go to **APIs & Services → Credentials**
6. Click **Create Credentials → OAuth client ID**
7. Choose **Desktop app** as the application type
8. Download the JSON file and save it as `credentials.json` in this project folder

### Step 2: Install Dependencies

```bash
pip install -r requirements.txt

# Install Playwright's browser binaries
playwright install chromium
```

### Step 3: Configure

Edit `config.json` (auto-created on first run) and set your Chrome profile path:

```json
{
  "chrome_profile_dir": "/home/yourname/.config/google-chrome/Default",
  "poll_interval": 30,
  "mute_mic": true,
  "camera_off": true
}
```

**Finding your Chrome profile path:**
- **Linux:** `~/.config/google-chrome/Default`
- **macOS:** `~/Library/Application Support/Google/Chrome/Default`
- **Windows:** `C:\Users\<you>\AppData\Local\Google\Chrome\User Data`

> ⚠️ **Important:** Close Chrome before running the bot. Playwright needs exclusive
> access to the profile directory. Alternatively, copy your profile to a new directory.

### Step 4: Authenticate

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

## Schedule Format

Create a `schedule.json`:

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

## Project Structure

```
auto-class-joiner/
├── main.py                 # Entry point & main loop
├── config.py               # Configuration loader
├── classroom_monitor.py    # Google Classroom API polling
├── meet_joiner.py          # Playwright browser automation
├── scheduler.py            # Time-based class schedule
├── notifier.py             # Desktop notifications
├── config.json             # Your settings (auto-created)
├── credentials.json        # Google OAuth credentials (you provide)
├── token.json              # Saved auth token (auto-created)
├── schedule_example.json   # Example timetable
├── requirements.txt        # Python dependencies
└── auto_joiner.log         # Runtime log file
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

## Important Notes

- **Google Meet requires a visible browser window.** The bot cannot run headless because Meet verifies media capabilities. You can minimize the window, but it must exist.
- **Google's ToS:** Automated access to Google Meet is a gray area. Use this for personal convenience and be aware that Google could flag or restrict your account.
- **This runs locally on your machine.** Nothing is sent to external servers. Your credentials stay on your computer.
- **Keep Chrome closed** while the bot is running, since two processes can't share the same Chrome profile simultaneously.
