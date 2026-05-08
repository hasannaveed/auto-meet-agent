"""
AI Summarizer — Generates detailed lecture notes from meeting transcripts.

Uses Claude API (Anthropic) or OpenAI API to produce structured notes
including key concepts, summaries, and action items.

Usage:
    summarizer = AISummarizer(config)
    notes = summarizer.generate_notes(transcript_text, course_name="Physics 101")
"""

import logging
import json
import time
from pathlib import Path
from datetime import datetime

logger = logging.getLogger("AISummarizer")

# Notes directory
NOTES_DIR = Path("notes")
NOTES_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────────────────────
# Prompts
# ──────────────────────────────────────────────────────────────

NOTES_PROMPT = """You are an expert note-taker and study assistant. You have been given a transcript of a university lecture/class. Generate comprehensive, well-structured lecture notes.

Course: {course_name}
Date: {date}

TRANSCRIPT:
{transcript}

---

Generate detailed lecture notes with the following structure:

# {course_name} — Lecture Notes ({date})

## Summary
A 3-5 sentence overview of what was covered in this lecture.

## Key Concepts
List and explain each major concept discussed. For each concept:
- Name/title of the concept
- Clear explanation in your own words
- Any examples or analogies the instructor used

## Detailed Notes
Chronological, detailed notes of everything covered. Use headings and subheadings to organize by topic. Include:
- Definitions given
- Formulas or equations mentioned
- Examples worked through
- Important distinctions or comparisons made

## Important Points
Bullet points of things the instructor emphasized, repeated, or explicitly said were important (e.g., "this will be on the exam").

## Questions & Discussions
Any questions asked by students and the instructor's answers.

## Action Items / Homework
Any assignments, readings, deadlines, or tasks mentioned.

---

Be thorough and detailed. These notes should be good enough that a student who missed the class could study from them. Use clear formatting with markdown. If parts of the transcript are unclear or garbled, note that and provide your best interpretation.
"""

SHORT_SUMMARY_PROMPT = """Summarize this lecture transcript in 3-4 sentences for a quick Telegram message.
Course: {course_name}
Transcript: {transcript}

Keep it concise — just the main topics covered and any important announcements."""


class AISummarizer:
    """Generates lecture notes from transcripts using AI."""

    def __init__(self, config):
        self.config = config
        self.provider = config._data.get("ai_provider", "anthropic")  # "anthropic", "openai", or "gemini"
        self.anthropic_key = config._data.get("anthropic_api_key", "")
        self.openai_key = config._data.get("openai_api_key", "")
        self.gemini_key = config._data.get("gemini_api_key", "")
        self.model = config._data.get("ai_model", "")

        # Set defaults based on provider
        if not self.model:
            if self.provider == "anthropic":
                self.model = "claude-sonnet-4-20250514"
            elif self.provider == "gemini":
                self.model = "gemini-2.0-flash"
            else:
                self.model = "gpt-4o-mini"

    @property
    def is_configured(self) -> bool:
        if self.provider == "anthropic":
            return bool(self.anthropic_key)
        elif self.provider == "gemini":
            return bool(self.gemini_key)
        return bool(self.openai_key)

    def generate_notes(self, transcript: str, course_name: str = "Lecture") -> dict:
        """
        Generate detailed lecture notes from a transcript.
        
        Args:
            transcript: The full text transcript.
            course_name: Name of the course.
            
        Returns:
            Dict with keys:
                - "notes": Full markdown notes
                - "summary": Short summary for Telegram
                - "notes_path": Path to saved notes file
        """
        if not self.is_configured:
            logger.error(
                f"AI not configured! Add '{self.provider}_api_key' to config.json.\n"
                "Get an API key from:\n"
                "  Anthropic: https://console.anthropic.com/\n"
                "  OpenAI: https://platform.openai.com/"
            )
            return {"notes": "", "summary": "AI not configured.", "notes_path": None}

        if not transcript or len(transcript.strip()) < 50:
            logger.warning("Transcript too short for meaningful notes.")
            return {
                "notes": "Transcript was too short to generate notes.",
                "summary": "Recording too short.",
                "notes_path": None,
            }

        date_str = datetime.now().strftime("%B %d, %Y")

        # Truncate very long transcripts to fit context window
        max_chars = 100000  # ~25k tokens — safe for most models
        if len(transcript) > max_chars:
            logger.warning(f"Transcript truncated from {len(transcript)} to {max_chars} chars")
            transcript = transcript[:max_chars] + "\n\n[... transcript truncated due to length ...]"

        # Generate detailed notes
        logger.info(f"Generating lecture notes for [{course_name}]...")
        notes_prompt = NOTES_PROMPT.format(
            course_name=course_name,
            date=date_str,
            transcript=transcript,
        )
        notes = self._call_ai(notes_prompt)

        # Generate short summary for Telegram
        logger.info("Generating short summary...")
        summary_prompt = SHORT_SUMMARY_PROMPT.format(
            course_name=course_name,
            transcript=transcript[:5000],  # Only need beginning for summary
        )
        summary = self._call_ai(summary_prompt)

        # Save notes to file
        notes_path = self._save_notes(course_name, date_str, notes)

        return {
            "notes": notes,
            "summary": summary,
            "notes_path": notes_path,
        }

    def _call_ai(self, prompt: str) -> str:
        """Call the AI provider and return the response text."""
        try:
            if self.provider == "anthropic":
                return self._call_anthropic(prompt)
            elif self.provider == "gemini":
                return self._call_gemini(prompt)
            else:
                return self._call_openai(prompt)
        except Exception as e:
            logger.exception(f"AI API call failed: {e}")
            return f"Error generating notes: {e}"

    def _call_anthropic(self, prompt: str) -> str:
        """Call Claude API."""
        try:
            import anthropic
        except ImportError:
            logger.error("anthropic package not installed! Run: pip install anthropic")
            return "Error: anthropic package not installed."

        client = anthropic.Anthropic(api_key=self.anthropic_key)

        start = time.time()
        response = client.messages.create(
            model=self.model,
            max_tokens=8000,
            messages=[{"role": "user", "content": prompt}],
        )
        elapsed = time.time() - start

        text = response.content[0].text
        logger.info(f"Claude response: {len(text)} chars in {elapsed:.1f}s")
        return text

    def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API."""
        try:
            import openai
        except ImportError:
            logger.error("openai package not installed! Run: pip install openai")
            return "Error: openai package not installed."

        client = openai.OpenAI(api_key=self.openai_key)

        start = time.time()
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=8000,
        )
        elapsed = time.time() - start

        text = response.choices[0].message.content
        logger.info(f"OpenAI response: {len(text)} chars in {elapsed:.1f}s")
        return text

    def _call_gemini(self, prompt: str) -> str:
        """Call Google Gemini API."""
        try:
            from google import genai
        except ImportError:
            logger.error(
                "google-genai package not installed! Run: pip install google-genai"
            )
            return "Error: google-genai package not installed."

        client = genai.Client(api_key=self.gemini_key)

        start = time.time()
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
        )
        elapsed = time.time() - start

        text = response.text
        logger.info(f"Gemini response: {len(text)} chars in {elapsed:.1f}s")
        return text

    def _save_notes(self, course_name: str, date_str: str, notes: str) -> str:
        """Save notes to a markdown file."""
        safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in course_name)
        safe_name = safe_name.strip().replace(" ", "_")
        date_file = datetime.now().strftime("%Y-%m-%d")
        notes_path = NOTES_DIR / f"{safe_name}_{date_file}_notes.md"

        with open(notes_path, "w", encoding="utf-8") as f:
            f.write(notes)

        logger.info(f"Notes saved: {notes_path}")
        return str(notes_path)