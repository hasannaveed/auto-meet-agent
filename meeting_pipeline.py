"""
Meeting Pipeline — Orchestrates the full flow:
    Record audio → Transcribe with Whisper → Summarize with AI → Deliver via Telegram

This runs as a post-meeting process after the bot leaves a meeting.
"""

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from audio_recorder import AudioRecorder
from transcriber import Transcriber
from ai_summarizer import AISummarizer

logger = logging.getLogger("MeetingPipeline")


class MeetingPipeline:
    """Manages recording and post-meeting processing."""

    def __init__(self, config):
        self.config = config
        self.recorder = AudioRecorder(config)
        self.transcriber = Transcriber(config)
        self.summarizer = AISummarizer(config)
        self._processing = False
        self._telegram_callback = None  # Set by main.py to send results via Telegram
        self._result_callback = None  # Set by main.py to attach results to a manual meeting

    @property
    def is_recording(self) -> bool:
        return self.recorder.is_recording

    def set_telegram_callback(self, callback):
        """Set a callback function to send results via Telegram."""
        self._telegram_callback = callback

    def set_result_callback(self, callback):
        """
        Set a callback fn(meeting_id, result_dict) called once processing
        finishes for a meeting that was started with a meeting_id (manual
        meetings only — Classroom-detected meetings pass meeting_id=None).
        """
        self._result_callback = callback

    # ──────────────────────────────────────────────────────────
    # Start/Stop recording
    # ──────────────────────────────────────────────────────────

    def start_recording(self, course_name: str = ""):
        """Start recording audio for a meeting."""
        if self.recorder.is_recording:
            logger.warning("Already recording!")
            return

        date_str = datetime.now().strftime("%Y-%m-%d_%H-%M")
        safe_course = "".join(c if c.isalnum() or c in "-_ " else "_" for c in course_name)
        session_name = f"{safe_course}_{date_str}" if safe_course else date_str

        success = self.recorder.start_recording(session_name)
        if success:
            logger.info(f"🎙️ Recording started for [{course_name}]")
        else:
            logger.error(f"Failed to start recording for [{course_name}]")

    def stop_and_process(self, course_name: str = "", meeting_id: str | None = None):
        """
        Stop recording and start the transcription + summarization pipeline.
        Processing happens in a background thread so it doesn't block the main loop.

        meeting_id: if set (manual meetings only), the result callback fires
        with this id once processing finishes, so the caller can attach the
        summary/notes/transcript back to that specific meeting entry.
        """
        if not self.recorder.is_recording:
            logger.warning("No active recording to stop.")
            return

        # Stop recording
        audio_path = self.recorder.stop_recording()
        if not audio_path:
            logger.error("No audio file produced.")
            return

        duration = self.recorder.get_recording_duration()
        logger.info(f"Recording stopped. Starting post-meeting processing...")

        # Process in background thread
        thread = threading.Thread(
            target=self._process_recording,
            args=(audio_path, course_name, meeting_id),
            daemon=True,
        )
        thread.start()

    def _emit_result(self, meeting_id: str | None, status: str, *, summary: str | None = None,
                      notes_path: str | None = None, transcript_path: str | None = None,
                      error: str | None = None):
        """Report the pipeline outcome for a manual meeting, if it has an id."""
        if meeting_id and self._result_callback:
            try:
                self._result_callback(meeting_id, {
                    "status": status,
                    "summary": summary,
                    "notes_path": notes_path,
                    "transcript_path": transcript_path,
                    "error": error,
                })
            except Exception as e:
                logger.warning(f"Result callback failed: {e}")

    def _process_recording(self, audio_path: str, course_name: str, meeting_id: str | None = None):
        """Background thread: transcribe → summarize → deliver."""
        self._processing = True

        try:
            # Notify via Telegram that processing started
            self._send_telegram(
                f"📝 Processing recording for [{course_name}]...\n"
                f"This may take a few minutes."
            )

            # ── Step 1: Transcribe ──
            logger.info("Step 1/2: Transcribing audio...")
            self._send_telegram("🎧 Step 1/2: Transcribing audio with Whisper...")

            result = self.transcriber.transcribe(audio_path)
            transcript = result["text"]
            transcript_path = result["transcript_path"]
            language = result["language"]

            if not transcript:
                logger.error("Transcription produced no text!")
                self._send_telegram("❌ Transcription failed — no speech detected in recording.")
                self._emit_result(meeting_id, "failed", error="No speech detected in recording.")
                return

            logger.info(f"Transcript: {len(transcript)} chars, language: {language}")
            self._send_telegram(
                f"✅ Transcription complete ({len(transcript)} chars, {language})\n"
                f"🤖 Step 2/2: Generating lecture notes with AI..."
            )

            # ── Step 2: Generate notes ──
            logger.info("Step 2/2: Generating AI notes...")

            if not self.summarizer.is_configured:
                # No AI key — just deliver the raw transcript
                logger.warning("AI not configured, delivering raw transcript only.")
                self._send_telegram(
                    f"⚠️ No AI API key configured. Here's the raw transcript.\n"
                    f"Add 'anthropic_api_key' or 'openai_api_key' to config.json "
                    f"for AI-generated notes."
                )
                self._send_telegram_file(transcript_path, f"Transcript: {course_name}")
                self._emit_result(
                    meeting_id, "done",
                    summary="No AI API key configured — see the raw transcript.",
                    transcript_path=transcript_path,
                )
                return

            notes_result = self.summarizer.generate_notes(transcript, course_name)
            notes = notes_result["notes"]
            summary = notes_result["summary"]
            notes_path = notes_result["notes_path"]

            # ── Step 3: Deliver results ──
            logger.info("Delivering results...")

            # Send short summary
            self._send_telegram(f"✅ Notes ready for [{course_name}]!\n\n{summary}")

            # Send files
            if notes_path:
                self._send_telegram_file(notes_path, f"Lecture Notes: {course_name}")
            if transcript_path:
                self._send_telegram_file(transcript_path, f"Transcript: {course_name}")

            logger.info(f"✅ Pipeline complete for [{course_name}]")
            self._emit_result(
                meeting_id, "done",
                summary=summary, notes_path=notes_path, transcript_path=transcript_path,
            )

        except Exception as e:
            logger.exception(f"Pipeline error: {e}")
            self._send_telegram(f"❌ Error processing recording: {e}")
            self._emit_result(meeting_id, "failed", error=str(e))

        finally:
            self._processing = False

    # ──────────────────────────────────────────────────────────
    # Telegram delivery
    # ──────────────────────────────────────────────────────────

    def _send_telegram(self, message: str):
        """Send a text message via Telegram."""
        if self._telegram_callback:
            try:
                self._telegram_callback("text", message)
            except Exception as e:
                logger.warning(f"Telegram send failed: {e}")
        logger.info(f"📢 {message}")

    def _send_telegram_file(self, filepath: str, caption: str):
        """Send a file via Telegram."""
        if self._telegram_callback:
            try:
                self._telegram_callback("file", filepath, caption)
            except Exception as e:
                logger.warning(f"Telegram file send failed: {e}")

    # ──────────────────────────────────────────────────────────
    # Status
    # ──────────────────────────────────────────────────────────

    def get_status(self) -> str:
        """Get current pipeline status."""
        if self.recorder.is_recording:
            duration = self.recorder.get_recording_duration()
            minutes = duration / 60
            return f"🎙️ Recording ({minutes:.1f} min)"
        elif self._processing:
            return "⏳ Processing recording..."
        else:
            return "💤 Idle"
