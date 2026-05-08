"""
Class Scheduler — Determines when to join/leave classes based on a timetable.

Reads a schedule.json file like:

[
    {
        "name": "Physics 101",
        "day": "Monday",
        "start": "09:00",
        "end": "10:30",
        "course_id": "12345"        (optional — for exact matching)
    },
    {
        "name": "Math 201",
        "day": "Monday",
        "start": "11:00",
        "end": "12:30"
    },
    ...
]
"""

import json
import logging
from datetime import datetime, time as dtime
from pathlib import Path

logger = logging.getLogger("Scheduler")

DAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


class ScheduleEntry:
    def __init__(self, data: dict):
        self.name = data["name"]
        self.day = data["day"].lower()
        self.day_num = DAYS.get(self.day, -1)
        self.start = self._parse_time(data["start"])
        self.end = self._parse_time(data["end"])
        self.course_id = data.get("course_id")

    @staticmethod
    def _parse_time(t: str) -> dtime:
        parts = t.split(":")
        return dtime(int(parts[0]), int(parts[1]))

    def is_active(self, now: datetime) -> bool:
        """Check if this class should be active right now."""
        if now.weekday() != self.day_num:
            return False
        current_time = now.time()
        return self.start <= current_time <= self.end

    def is_within_grace_period(self, now: datetime, before_minutes: int = 10) -> bool:
        """
        Check if current time is within the join window for this class.
        Window: (class start - before_minutes) to (class end).
        e.g. class 8:00-9:00 with 10min grace → 7:50 to 9:00 returns True.
        """
        if now.weekday() != self.day_num:
            return False

        from datetime import timedelta
        class_start = now.replace(
            hour=self.start.hour,
            minute=self.start.minute,
            second=0, microsecond=0
        )
        class_end = now.replace(
            hour=self.end.hour,
            minute=self.end.minute,
            second=0, microsecond=0
        )
        window_start = class_start - timedelta(minutes=before_minutes)

        return window_start <= now <= class_end

    def matches_course(self, course_name: str) -> bool:
        """
        Check if this schedule entry matches a Classroom course name.
        Uses word-boundary matching to avoid false positives.
        """
        import re
        a = self.name.lower().strip()
        b = course_name.lower().strip()

        # Exact match
        if a == b:
            return True

        # Split schedule name into words
        schedule_words = a.split()

        # Tokenize course name: split on spaces, hyphens, underscores, parens
        course_tokens = re.split(r'[\s\-_()]+', b)
        course_tokens = [t for t in course_tokens if t]

        # Every word in the schedule name must appear as a token (or prefix of a token)
        for word in schedule_words:
            found = False
            for token in course_tokens:
                if token == word or token.startswith(word):
                    found = True
                    break
            if not found:
                return False
        return True

    def match_score(self, course_name: str) -> int:
        """
        Return how specific this match is (number of words matched).
        Higher = more specific. 0 = no match.
        """
        if not self.matches_course(course_name):
            return 0
        return len(self.name.split())

    def __repr__(self):
        return f"<{self.name} | {self.day} {self.start}-{self.end}>"


class ClassScheduler:
    def __init__(self, schedule_path: Path):
        with open(schedule_path) as f:
            data = json.load(f)

        self.entries = [ScheduleEntry(e) for e in data]
        logger.info(f"Loaded {len(self.entries)} schedule entries.")

    def get_current_class(self, now: datetime) -> ScheduleEntry | None:
        """Return the schedule entry that should be active right now, or None."""
        for entry in self.entries:
            if entry.is_active(now):
                return entry
        return None

    def should_join_now(self, now: datetime, course_name: str) -> bool:
        """
        Given a detected course, determine if we should join based on schedule.
        Uses the MOST SPECIFIC match — so "AI Lab" (2 words) beats "AI" (1 word)
        when matching "AI Lab 6th Sem".

        Only joins within a grace window around class start time (default 10 min
        before to 10 min after). Links posted hours early are ignored.
        """
        # Score all entries against this course name
        scored = [(e, e.match_score(course_name)) for e in self.entries]
        scored = [(e, s) for e, s in scored if s > 0]

        if not scored:
            logger.info(f"No schedule entry for '{course_name}', skipping.")
            return False

        # Pick the highest scoring (most specific) match
        best_entry, best_score = max(scored, key=lambda x: x[1])
        logger.info(f"Best match for '{course_name}' → '{best_entry.name}' (score={best_score})")

        # Only check entries with the best score (there may be multiple days)
        best_entries = [e for e, s in scored if s == best_score and e.name == best_entry.name]

        for entry in best_entries:
            if entry.is_within_grace_period(now, before_minutes=10):
                return True

        return False

    def get_next_class(self, now: datetime) -> tuple[ScheduleEntry | None, int]:
        """
        Find the next upcoming class and how many minutes until it starts.
        Returns (entry, minutes_until_start) or (None, -1).
        """
        best = None
        best_delta = float("inf")

        for entry in self.entries:
            # Calculate minutes until this entry's next occurrence
            days_ahead = (entry.day_num - now.weekday()) % 7
            if days_ahead == 0 and now.time() > entry.end:
                days_ahead = 7  # Already past today's occurrence

            target = now.replace(
                hour=entry.start.hour,
                minute=entry.start.minute,
                second=0,
                microsecond=0,
            )
            import datetime as dt
            target += dt.timedelta(days=days_ahead)
            delta = (target - now).total_seconds() / 60

            if delta < best_delta:
                best_delta = delta
                best = entry

        if best:
            return best, int(best_delta)
        return None, -1