"""
Audio Recorder — Captures system audio (loopback) during Google Meet sessions.

Uses pyaudiowpatch on Windows to record what's playing through the speakers,
which includes all meeting audio. Saves to WAV files in a recordings/ directory.

Usage:
    recorder = AudioRecorder(config)
    recorder.start_recording("Physics_101_2026-03-11")
    # ... meeting happens ...
    filepath = recorder.stop_recording()
    # filepath = "recordings/Physics_101_2026-03-11.wav"
"""

import logging
import threading
import wave
import time
import os
from pathlib import Path
from datetime import datetime

logger = logging.getLogger("AudioRecorder")

# Recording directory
RECORDINGS_DIR = Path("recordings")
RECORDINGS_DIR.mkdir(exist_ok=True)


class AudioRecorder:
    """Records system audio using Windows WASAPI loopback."""

    def __init__(self, config):
        self.config = config
        self._recording = False
        self._thread = None
        self._frames = []
        self._filepath = None
        self._sample_rate = 44100
        self._channels = 2
        self._chunk_size = 1024
        self._pyaudio = None
        self._stream = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def current_filepath(self) -> str | None:
        return str(self._filepath) if self._filepath else None

    def start_recording(self, session_name: str = "") -> bool:
        """
        Start recording system audio.
        
        Args:
            session_name: Name for the recording file (e.g. "Physics_101_2026-03-11")
                         If empty, uses timestamp.
        Returns:
            True if recording started successfully.
        """
        if self._recording:
            logger.warning("Already recording!")
            return False

        # Generate filename
        if not session_name:
            session_name = datetime.now().strftime("meeting_%Y-%m-%d_%H-%M-%S")
        
        # Clean filename
        safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in session_name)
        safe_name = safe_name.strip().replace(" ", "_")
        self._filepath = RECORDINGS_DIR / f"{safe_name}.wav"

        try:
            import pyaudiowpatch as pyaudio

            self._pyaudio = pyaudio.PyAudio()

            # Find the default WASAPI loopback device
            wasapi_info = None
            default_speakers = None

            try:
                # Get default WASAPI output device
                wasapi_info = self._pyaudio.get_host_api_info_by_type(pyaudio.paWASAPI)
            except OSError:
                logger.error("WASAPI not available on this system.")
                return False

            # Get default speakers info
            default_speakers_idx = wasapi_info["defaultOutputDevice"]
            default_speakers = self._pyaudio.get_device_info_by_index(default_speakers_idx)

            # Find the loopback device for the default speakers
            loopback_device = None
            for i in range(self._pyaudio.get_device_count()):
                dev = self._pyaudio.get_device_info_by_index(i)
                if dev.get("isLoopbackDevice", False):
                    # Match by name — loopback devices have "[Loopback]" suffix
                    if default_speakers["name"] in dev["name"]:
                        loopback_device = dev
                        break

            if not loopback_device:
                # Fallback: use any loopback device
                for i in range(self._pyaudio.get_device_count()):
                    dev = self._pyaudio.get_device_info_by_index(i)
                    if dev.get("isLoopbackDevice", False):
                        loopback_device = dev
                        break

            if not loopback_device:
                logger.error("No loopback audio device found!")
                logger.error("Make sure you have speakers/headphones connected.")
                return False

            logger.info(f"Recording from: {loopback_device['name']}")

            self._sample_rate = int(loopback_device["defaultSampleRate"])
            self._channels = int(loopback_device["maxInputChannels"])

            self._stream = self._pyaudio.open(
                format=pyaudio.paInt16,
                channels=self._channels,
                rate=self._sample_rate,
                input=True,
                input_device_index=loopback_device["index"],
                frames_per_buffer=self._chunk_size,
            )

            self._frames = []
            self._recording = True

            # Start recording in background thread
            self._thread = threading.Thread(target=self._record_loop, daemon=True)
            self._thread.start()

            logger.info(f"🎙️ Recording started → {self._filepath}")
            return True

        except ImportError:
            logger.error(
                "pyaudiowpatch not installed! Run: pip install pyaudiowpatch\n"
                "This is required for recording system audio on Windows."
            )
            return False
        except Exception as e:
            logger.exception(f"Failed to start recording: {e}")
            self._cleanup_stream()
            return False

    def _record_loop(self):
        """Background thread that captures audio frames."""
        logger.info("Recording thread started.")
        while self._recording:
            try:
                data = self._stream.read(self._chunk_size, exception_on_overflow=False)
                self._frames.append(data)
            except Exception as e:
                if self._recording:  # Only log if we didn't intentionally stop
                    logger.warning(f"Audio capture error: {e}")
                break

        logger.info("Recording thread stopped.")

    def stop_recording(self) -> str | None:
        """
        Stop recording and save to WAV file.
        
        Returns:
            Path to the saved WAV file, or None if no recording was active.
        """
        if not self._recording:
            logger.warning("Not currently recording.")
            return None

        self._recording = False

        # Wait for recording thread to finish
        if self._thread:
            self._thread.join(timeout=5)

        self._cleanup_stream()

        # Save to WAV
        if not self._frames:
            logger.warning("No audio frames captured!")
            return None

        try:
            filepath = str(self._filepath)
            with wave.open(filepath, "wb") as wf:
                wf.setnchannels(self._channels)
                wf.setsampwidth(2)  # 16-bit = 2 bytes
                wf.setframerate(self._sample_rate)
                wf.writeframes(b"".join(self._frames))

            duration_sec = len(self._frames) * self._chunk_size / self._sample_rate
            duration_min = duration_sec / 60
            file_size_mb = os.path.getsize(filepath) / (1024 * 1024)

            logger.info(
                f"🎙️ Recording saved: {filepath} "
                f"({duration_min:.1f} min, {file_size_mb:.1f} MB)"
            )

            self._frames = []
            return filepath

        except Exception as e:
            logger.exception(f"Failed to save recording: {e}")
            return None

    def _cleanup_stream(self):
        """Close the audio stream and PyAudio instance."""
        try:
            if self._stream:
                self._stream.stop_stream()
                self._stream.close()
        except Exception:
            pass
        try:
            if self._pyaudio:
                self._pyaudio.terminate()
        except Exception:
            pass
        self._stream = None
        self._pyaudio = None

    def get_recording_duration(self) -> float:
        """Return current recording duration in seconds."""
        if not self._recording:
            return 0
        return len(self._frames) * self._chunk_size / self._sample_rate
