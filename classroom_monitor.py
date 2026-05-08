"""
Classroom Monitor — Polls Google Classroom for new Google Meet links.

Uses the official Google Classroom API to read announcements and coursework,
then extracts meet.google.com links from post text and materials.
"""

import re
import logging
from datetime import datetime, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from pathlib import Path

logger = logging.getLogger("ClassroomMonitor")

# Regex to find Google Meet links
MEET_LINK_RE = re.compile(r"https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}", re.IGNORECASE)


class ClassroomMonitor:
    """Monitors Google Classroom courses for new Google Meet links."""

    def __init__(self, config, course_filter: list[str] | None = None):
        self.config = config
        self.course_filter = course_filter  # optional list of course IDs to watch
        self.service = None
        self._courses_cache: dict[str, str] = {}  # id → name
        self._last_check: datetime | None = None
        self._seen_post_ids: set[str] = set()

        # Try to authenticate with saved token
        self._try_load_credentials()

    # ──────────────────────────────────────────────────────────
    # Authentication
    # ──────────────────────────────────────────────────────────

    def _try_load_credentials(self):
        """Load saved credentials if they exist."""
        token_path = Path(self.config.TOKEN_FILE)
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), self.config.SCOPES)
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                self._save_token(creds)
            if creds and creds.valid:
                self.service = build("classroom", "v1", credentials=creds)
                logger.info("Loaded saved credentials successfully.")

    def authenticate(self):
        """Run the full OAuth2 flow (opens a browser for consent)."""
        creds_path = Path(self.config.CREDENTIALS_FILE)
        if not creds_path.exists():
            raise FileNotFoundError(
                f"credentials.json not found at {creds_path.resolve()}.\n"
                "Download it from Google Cloud Console → APIs & Services → Credentials.\n"
                "See README.md for detailed instructions."
            )

        flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), self.config.SCOPES)
        creds = flow.run_local_server(port=0)
        self._save_token(creds)
        self.service = build("classroom", "v1", credentials=creds)
        logger.info("Authentication successful.")

    def _save_token(self, creds):
        with open(self.config.TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    # ──────────────────────────────────────────────────────────
    # Course discovery
    # ──────────────────────────────────────────────────────────

    def _get_courses(self) -> dict[str, str]:
        """Fetch active courses. Returns {course_id: course_name}."""
        if self._courses_cache:
            return self._courses_cache

        if not self.service:
            self.authenticate()

        results = self.service.courses().list(
            courseStates=["ACTIVE"],
            pageSize=50,
        ).execute()

        courses = results.get("courses", [])
        for c in courses:
            cid = c["id"]
            if self.course_filter and cid not in self.course_filter:
                continue
            self._courses_cache[cid] = c.get("name", f"Course {cid}")

        logger.info(f"Monitoring {len(self._courses_cache)} course(s): "
                     + ", ".join(self._courses_cache.values()))
        return self._courses_cache

    # ──────────────────────────────────────────────────────────
    # Link extraction
    # ──────────────────────────────────────────────────────────

    def _extract_meet_links(self, text: str) -> list[str]:
        """Pull all meet.google.com links from a text string."""
        return list(set(MEET_LINK_RE.findall(text or "")))

    def _extract_from_materials(self, materials: list[dict]) -> list[str]:
        """Extract Meet links from post materials (attachments)."""
        links = []
        for mat in (materials or []):
            link_obj = mat.get("link", {})
            url = link_obj.get("url", "")
            if "meet.google.com" in url:
                links.append(url)
            # Also check driveFile alternateLink, form URL, etc.
            for key in ("driveFile", "youtubeVideo", "form"):
                nested = mat.get(key, {})
                alt = nested.get("alternateLink", "") or nested.get("url", "")
                if "meet.google.com" in alt:
                    links.append(alt)
        return links

    # ──────────────────────────────────────────────────────────
    # Polling
    # ──────────────────────────────────────────────────────────

    def check_for_new_links(self) -> list[dict]:
        """
        Poll all monitored courses for new Meet links.

        Returns a list of dicts:
            [{"link": "https://meet.google.com/...",
              "course_name": "Physics 101",
              "course_id": "12345",
              "text": "original post text",
              "post_id": "abc123"}]
        """
        if not self.service:
            self.authenticate()

        courses = self._get_courses()
        found = []

        for course_id, course_name in courses.items():
            # Check announcements
            found += self._check_announcements(course_id, course_name)
            # Check coursework
            found += self._check_coursework(course_id, course_name)
            # Check course Meet link (some teachers set a recurring link)
            found += self._check_course_meet_link(course_id, course_name)

        self._last_check = datetime.now(timezone.utc)
        return found

    def _check_announcements(self, course_id: str, course_name: str) -> list[dict]:
        results = []
        try:
            resp = self.service.courses().announcements().list(
                courseId=course_id,
                pageSize=5,
                orderBy="updateTime desc",
            ).execute()

            for post in resp.get("announcements", []):
                post_id = post["id"]
                if post_id in self._seen_post_ids:
                    continue
                self._seen_post_ids.add(post_id)

                text = post.get("text", "")
                links = self._extract_meet_links(text)
                links += self._extract_from_materials(post.get("materials", []))

                for link in set(links):
                    results.append({
                        "link": link,
                        "course_name": course_name,
                        "course_id": course_id,
                        "text": text,
                        "post_id": post_id,
                        "source": "announcement",
                    })
        except Exception as e:
            logger.warning(f"Error checking announcements for {course_name}: {e}")

        return results

    def _check_coursework(self, course_id: str, course_name: str) -> list[dict]:
        results = []
        try:
            resp = self.service.courses().courseWork().list(
                courseId=course_id,
                pageSize=5,
                orderBy="updateTime desc",
            ).execute()

            for post in resp.get("courseWork", []):
                post_id = post["id"]
                if post_id in self._seen_post_ids:
                    continue
                self._seen_post_ids.add(post_id)

                text = post.get("description", "")
                links = self._extract_meet_links(text)
                links += self._extract_from_materials(post.get("materials", []))

                for link in set(links):
                    results.append({
                        "link": link,
                        "course_name": course_name,
                        "course_id": course_id,
                        "text": text,
                        "post_id": post_id,
                        "source": "coursework",
                    })
        except Exception as e:
            logger.warning(f"Error checking coursework for {course_name}: {e}")

        return results

    def _check_course_meet_link(self, course_id: str, course_name: str) -> list[dict]:
        """Some courses have a persistent Meet link in course settings."""
        results = []
        try:
            course = self.service.courses().get(id=course_id).execute()
            # The alternateLink or course description may have a Meet link
            for field in ("alternateLink", "descriptionHeading", "description"):
                text = course.get(field, "")
                links = self._extract_meet_links(text)
                for link in links:
                    key = f"course_link_{course_id}_{link}"
                    if key not in self._seen_post_ids:
                        self._seen_post_ids.add(key)
                        results.append({
                            "link": link,
                            "course_name": course_name,
                            "course_id": course_id,
                            "text": f"Course persistent Meet link",
                            "post_id": key,
                            "source": "course_settings",
                        })
        except Exception:
            pass  # Not critical

        return results
