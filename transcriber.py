"""
Transcriber — Converts audio recordings to text using OpenAI Whisper.

Supports:
    - Local Whisper (free, runs on your machine)
    - Multiple model sizes: tiny, base, small, medium, large
    - Auto language detection or forced language
    - Chunking long recordings for memory management

Usage:
    transcriber = Transcriber(config)
    text = transcriber.transcribe("recordings/Physics_101.wav")
"""

import logging
import os
import time
from pathlib import Path

logger = logging.getLogger("Transcriber")

# Transcripts directory
TRANSCRIPTS_DIR = Path("transcripts")
TRANSCRIPTS_DIR.mkdir(exist_ok=True)


class Transcriber:
    """Transcribes audio files using OpenAI Whisper."""

    def __init__(self, config):
        self.config = config
        self.model_size = config._data.get("whisper_model", "base")
        self.language = config._data.get("whisper_language", None)  # None = auto-detect
        self._model = None

    def _load_model(self):
        """Load the Whisper model (lazy loading — only on first use)."""
        if self._model is not None:
            return

        try:
            import whisper

            logger.info(f"Loading Whisper model: {self.model_size}")
            logger.info("(This may take a moment on first run as it downloads the model...)")

            start = time.time()
            self._model = whisper.load_model(self.model_size)
            elapsed = time.time() - start

            logger.info(f"Whisper model loaded in {elapsed:.1f}s")

        except ImportError:
            logger.error(
                "openai-whisper not installed! Run:\n"
                "  pip install openai-whisper\n"
                "You also need ffmpeg installed:\n"
                "  Windows: choco install ffmpeg  OR  download from ffmpeg.org\n"
                "  Linux: sudo apt install ffmpeg"
            )
            raise

    def transcribe(self, audio_path: str) -> dict:
        """
        Transcribe an audio file.
        
        Args:
            audio_path: Path to the WAV/MP3 audio file.
            
        Returns:
            Dict with keys:
                - "text": Full transcript as a single string
                - "segments": List of segments with timestamps
                - "language": Detected language
                - "transcript_path": Path to saved transcript file
        """
        audio_path = str(audio_path)
        if not os.path.exists(audio_path):
            logger.error(f"Audio file not found: {audio_path}")
            return {"text": "", "segments": [], "language": "unknown", "transcript_path": None}

        file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
        logger.info(f"Transcribing: {audio_path} ({file_size_mb:.1f} MB)")

        self._load_model()

        try:
            start = time.time()

            # Transcribe with Whisper
            options = {
                "verbose": False,
                "fp16": False,  # Use fp32 for CPU compatibility
            }

            if self.language:
                options["language"] = self.language

            result = self._model.transcribe(audio_path, **options)
            elapsed = time.time() - start

            text = result.get("text", "").strip()
            segments = result.get("segments", [])
            language = result.get("language", "unknown")

            logger.info(
                f"Transcription complete in {elapsed:.1f}s — "
                f"{len(text)} chars, {len(segments)} segments, "
                f"language: {language}"
            )

            # Save transcript to file
            transcript_path = self._save_transcript(audio_path, text, segments, language)

            return {
                "text": text,
                "segments": segments,
                "language": language,
                "transcript_path": transcript_path,
            }

        except Exception as e:
            logger.exception(f"Transcription failed: {e}")
            return {"text": "", "segments": [], "language": "unknown", "transcript_path": None}

    def _save_transcript(self, audio_path: str, text: str, segments: list, language: str) -> str:
        """Save transcript to a text file with timestamps."""
        base_name = Path(audio_path).stem
        transcript_path = TRANSCRIPTS_DIR / f"{base_name}_transcript.txt"

        with open(transcript_path, "w", encoding="utf-8") as f:
            f.write(f"Transcript: {base_name}\n")
            f.write(f"Language: {language}\n")
            f.write(f"{'=' * 60}\n\n")

            # Write full text
            f.write("FULL TEXT:\n")
            f.write(f"{text}\n\n")

            # Write timestamped segments
            f.write(f"{'=' * 60}\n")
            f.write("TIMESTAMPED SEGMENTS:\n\n")

            for seg in segments:
                start_time = self._format_time(seg["start"])
                end_time = self._format_time(seg["end"])
                seg_text = seg["text"].strip()
                f.write(f"[{start_time} → {end_time}]  {seg_text}\n")

        logger.info(f"Transcript saved: {transcript_path}")
        return str(transcript_path)

    @staticmethod
    def _format_time(seconds: float) -> str:
        """Convert seconds to HH:MM:SS format."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"
