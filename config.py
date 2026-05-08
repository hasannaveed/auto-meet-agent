"""
Configuration for Auto Class Joiner.
Loads from config.json with sensible defaults.
"""

import json
from pathlib import Path


DEFAULT_CONFIG = {
    # How often to check Classroom for new links (seconds)
    "poll_interval": 30,

    # Path to Google OAuth credentials file (downloaded from Cloud Console)
    "credentials_file": "credentials.json",

    # Path where the OAuth token will be saved after first login
    "token_file": "token.json",

    # Path to Chrome/Chromium user data directory (your logged-in profile)
    # On Linux:   ~/.config/google-chrome/Default
    # On macOS:   ~/Library/Application Support/Google/Chrome/Default
    # On Windows: C:\\Users\\<you>\\AppData\\Local\\Google\\Chrome\\User Data
    "chrome_profile_dir": "C:\\Users\\admin\\AppData\\Local\\Google\\Chrome\\User Data\\Profile 1",

    # Path to Chrome/Chromium binary (leave empty for auto-detect)
    "chrome_binary": "",

    # Whether to run browser in headless mode (set False — Meet needs visible browser)
    "headless": False,

    # Auto-mute microphone before joining
    "mute_mic": True,

    # Auto-turn-off camera before joining
    "camera_off": True,

    # Maximum time (seconds) to wait for the Join button to appear
    "join_timeout": 30,

    # How long to stay in a meeting before auto-leaving (seconds, 0 = unlimited)
    "max_meeting_duration": 0,

    # Desktop notifications
    "notifications_enabled": True,

    # Google Classroom API scopes
    "scopes": [
        "https://www.googleapis.com/auth/classroom.courses.readonly",
        "https://www.googleapis.com/auth/classroom.announcements.readonly",
        "https://www.googleapis.com/auth/classroom.course-work.readonly",
        "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly",
    ],
}


class Config:
    """Loads config.json and exposes values as attributes."""

    def __init__(self, path: str = "config.json"):
        self._data = dict(DEFAULT_CONFIG)
        config_path = Path(path)
        if config_path.exists():
            with open(config_path) as f:
                user_config = json.load(f)
            self._data.update(user_config)
        else:
            # Write default config so user can edit it
            with open(config_path, "w") as f:
                json.dump(DEFAULT_CONFIG, f, indent=2)

    def __getattr__(self, name):
        key = name.lower()
        if key in self._data:
            return self._data[key]
        raise AttributeError(f"Config has no setting '{name}'")

    # Allow dict-style access too
    def __getitem__(self, key):
        return self._data[key]

    @property
    def POLL_INTERVAL(self):
        return self._data["poll_interval"]

    @property
    def CREDENTIALS_FILE(self):
        return self._data["credentials_file"]

    @property
    def TOKEN_FILE(self):
        return self._data["token_file"]

    @property
    def SCOPES(self):
        return self._data["scopes"]
