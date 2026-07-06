"""
Manual Meetings — one-off meetings joined by link + time, independent of
Google Classroom and the recurring weekly schedule.json timetable.

Stored in manual_meetings.json (repo root) as a flat JSON array:

[
    {
        "id": "a1b2c3d4",
        "link": "https://meet.google.com/xxx-xxxx-xxx",
        "title": "Guest Lecture",
        "join_at": "2026-07-06T14:00:00",
        "duration_minutes": 60,
        "status": "pending",
        "summary": null,
        "notes_path": null,
        "transcript_path": null,
        "error": null
    }
]

status moves pending -> joined -> processing -> done
(or missed, if the whole join window elapsed while the app wasn't running;
or failed, if the recording/transcription/summary pipeline errored out).
"processing" means the bot left the meeting and is transcribing/summarizing;
"done" means summary/notes_path/transcript_path are populated.

This module has no dependency on Telegram or main.py's loop — it's a plain
store so a future frontend/API can add/list/cancel meetings the same way
the Telegram commands do.
"""

import json
import logging
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from classroom_monitor import MEET_LINK_RE

logger = logging.getLogger("ManualMeetings")


class ManualMeeting:
    def __init__(self, data: dict):
        self.id = data["id"]
        self.link = data["link"]
        self.title = data.get("title") or "Manual Meeting"
        self.join_at = datetime.fromisoformat(data["join_at"])
        self.duration_minutes = data.get("duration_minutes", 60)
        self.status = data.get("status", "pending")
        self.summary = data.get("summary")
        self.notes_path = data.get("notes_path")
        self.transcript_path = data.get("transcript_path")
        self.error = data.get("error")

    @property
    def end_at(self) -> datetime:
        return self.join_at + timedelta(minutes=self.duration_minutes)

    def is_due(self, now: datetime, before_minutes: int = 2) -> bool:
        """Whether this meeting should be joined right now."""
        if self.status != "pending":
            return False
        window_start = self.join_at - timedelta(minutes=before_minutes)
        return window_start <= now <= self.end_at

    def is_missed(self, now: datetime) -> bool:
        """Whether the whole join window elapsed without ever joining."""
        return self.status == "pending" and now > self.end_at

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "link": self.link,
            "title": self.title,
            "join_at": self.join_at.isoformat(),
            "duration_minutes": self.duration_minutes,
            "status": self.status,
            "summary": self.summary,
            "notes_path": self.notes_path,
            "transcript_path": self.transcript_path,
            "error": self.error,
        }

    def __repr__(self):
        return f"<ManualMeeting {self.title!r} @ {self.join_at} [{self.status}]>"


class ManualMeetingStore:
    def __init__(self, path: Path = Path("manual_meetings.json")):
        self.path = path
        self.meetings: list[ManualMeeting] = []
        self._load()

    def _load(self):
        if not self.path.exists():
            self.meetings = []
            return
        try:
            data = json.loads(self.path.read_text())
            self.meetings = [ManualMeeting(e) for e in data]
        except Exception as e:
            logger.warning(f"Failed to load {self.path}: {e}")
            self.meetings = []

    def _save(self):
        self.path.write_text(json.dumps([m.to_dict() for m in self.meetings], indent=2))

    def reload(self):
        """Re-read from disk, picking up hand-edits to the JSON file."""
        self._load()

    def add(self, link: str, join_at: datetime, title: str | None = None,
            duration_minutes: int = 60) -> ManualMeeting:
        if not MEET_LINK_RE.search(link):
            raise ValueError(f"Not a valid Google Meet link: {link}")

        entry = ManualMeeting({
            "id": uuid.uuid4().hex[:8],
            "link": link,
            "title": title or "Manual Meeting",
            "join_at": join_at.isoformat(),
            "duration_minutes": duration_minutes,
            "status": "pending",
        })
        self.meetings.append(entry)
        self._save()
        logger.info(f"Added manual meeting: {entry}")
        return entry

    def remove(self, meeting_id: str) -> bool:
        before = len(self.meetings)
        self.meetings = [m for m in self.meetings if m.id != meeting_id]
        if len(self.meetings) != before:
            self._save()
            return True
        return False

    def get_by_id(self, meeting_id: str) -> ManualMeeting | None:
        return next((m for m in self.meetings if m.id == meeting_id), None)

    def get_due(self, now: datetime) -> list[ManualMeeting]:
        self.reload()
        return sorted(
            (m for m in self.meetings if m.is_due(now)),
            key=lambda m: m.join_at,
        )

    def sweep_missed(self, now: datetime):
        """Mark pending entries whose window fully elapsed (e.g. app was offline)."""
        changed = False
        for m in self.meetings:
            if m.is_missed(now):
                logger.info(f"Manual meeting missed (window elapsed): {m}")
                m.status = "missed"
                changed = True
        if changed:
            self._save()

    def mark_status(self, meeting_id: str, status: str):
        m = self.get_by_id(meeting_id)
        if m:
            m.status = status
            self._save()

    def attach_result(self, meeting_id: str, *, status: str, summary: str | None = None,
                       notes_path: str | None = None, transcript_path: str | None = None,
                       error: str | None = None):
        """Record the pipeline's outcome (summary/notes/transcript) against a meeting."""
        m = self.get_by_id(meeting_id)
        if not m:
            logger.warning(f"attach_result: no manual meeting with id {meeting_id}")
            return
        m.status = status
        m.summary = summary
        m.notes_path = notes_path
        m.transcript_path = transcript_path
        m.error = error
        self._save()

    def upcoming(self, now: datetime) -> list[ManualMeeting]:
        self.reload()
        return sorted(
            (m for m in self.meetings if m.status == "pending"),
            key=lambda m: m.join_at,
        )

    def list_all(self, now: datetime) -> list[ManualMeeting]:
        """All meetings, in-progress/upcoming first (soonest first), then
        finished ones (most recently ended first)."""
        self.reload()
        active_statuses = {"pending", "joined", "processing"}

        def sort_key(m: ManualMeeting):
            if m.status in active_statuses:
                return (0, m.join_at)
            return (1, -m.join_at.timestamp())

        return sorted(self.meetings, key=sort_key)
