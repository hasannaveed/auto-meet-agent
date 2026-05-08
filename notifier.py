"""
Notifier — Sends desktop notifications and optional sound alerts.

Cross-platform: uses plyer on all platforms, falls back to print.
"""

import logging
import subprocess
import sys

logger = logging.getLogger("Notifier")


class Notifier:
    """Send desktop notifications when classes are detected or joined."""

    def __init__(self, config):
        self.enabled = config.notifications_enabled
        self._backend = self._detect_backend()

    def _detect_backend(self) -> str:
        """Find the best notification method available."""
        if not self.enabled:
            return "none"

        # Try plyer (cross-platform)
        try:
            from plyer import notification  # noqa: F401
            return "plyer"
        except ImportError:
            pass

        # Linux: try notify-send
        if sys.platform == "linux":
            try:
                subprocess.run(["which", "notify-send"], capture_output=True, check=True)
                return "notify-send"
            except (subprocess.CalledProcessError, FileNotFoundError):
                pass

        # macOS: osascript
        if sys.platform == "darwin":
            return "osascript"

        # Windows: fallback to print
        return "print"

    def notify(self, title: str, message: str):
        """Send a desktop notification."""
        if not self.enabled:
            return

        logger.info(f"📢 {title}: {message}")

        try:
            if self._backend == "plyer":
                from plyer import notification
                notification.notify(
                    title=title,
                    message=message,
                    app_name="Auto Class Joiner",
                    timeout=10,
                )

            elif self._backend == "notify-send":
                subprocess.run(
                    ["notify-send", "-a", "Auto Class Joiner", title, message],
                    timeout=5,
                )

            elif self._backend == "osascript":
                script = f'display notification "{message}" with title "{title}"'
                subprocess.run(["osascript", "-e", script], timeout=5)

            else:
                # Fallback
                print(f"🔔 [{title}] {message}")

        except Exception as e:
            logger.debug(f"Notification error: {e}")
            print(f"🔔 [{title}] {message}")
