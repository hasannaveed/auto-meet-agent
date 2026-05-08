"""
Meet Joiner — Uses Playwright to automate joining a Google Meet session.

Handles:
  - Opening the Meet link in a real Chrome browser (with your logged-in profile)
  - Dismissing permission popups
  - Toggling mic/camera off
  - Clicking "Join now" / "Ask to join"
  - Detecting when you've been admitted
  - Leaving the meeting
"""

import logging
import time
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page, TimeoutError

logger = logging.getLogger("MeetJoiner")


class MeetJoiner:
    """Automates joining and leaving Google Meet sessions."""

    def __init__(self, config):
        self.config = config
        self._playwright = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._in_meeting = False

    # ──────────────────────────────────────────────────────────
    # Browser lifecycle
    # ──────────────────────────────────────────────────────────

    def _ensure_browser(self):
        """Launch a persistent browser context using the user's Chrome profile."""
        if self._context:
            return

        self._playwright = sync_playwright().start()

        profile_dir = self.config.chrome_profile_dir

        if not profile_dir:
            logger.warning(
                "No chrome_profile_dir set in config.json! "
                "The browser won't be logged into your Google account. "
                "Set this to your Chrome profile directory."
            )
            profile_dir = "/tmp/auto-joiner-profile"

        logger.info(f"Launching browser with profile: {profile_dir}")

        # Playwright's launch_persistent_context needs the FULL path to
        # the specific profile folder (e.g. "User Data/Profile 2"), NOT
        # just "User Data". It uses this folder directly as its profile.
        #
        # However, Chrome normally locks this folder when running.
        # So we need to either:
        #   a) Make sure Chrome is closed, OR
        #   b) Use a copied profile

        import os
        if not os.path.exists(profile_dir):
            logger.warning(f"Profile directory does not exist: {profile_dir}")
            logger.warning("Creating it — you'll need to log in manually on first run.")
            os.makedirs(profile_dir, exist_ok=True)

        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            "--disable-notifications",
            "--no-first-run",
            "--no-default-browser-check",
        ]

        chrome_binary = self.config.chrome_binary or None

        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=self.config.headless,
            executable_path=chrome_binary,
            args=launch_args,
            ignore_default_args=["--enable-automation"],
            channel="chrome",
            permissions=["camera", "microphone"],
            viewport={"width": 1280, "height": 720},
        )

        # Use existing page or create new one
        if self._context.pages:
            self._page = self._context.pages[0]
        else:
            self._page = self._context.new_page()

    # ──────────────────────────────────────────────────────────
    # Join meeting
    # ──────────────────────────────────────────────────────────

    def join_meeting(self, meet_link: str) -> bool:
        """
        Navigate to a Meet link and click Join.

        Returns True if we successfully joined (or are in the waiting room).
        """
        try:
            self._ensure_browser()
            page = self._page

            # Sanitize the link
            meet_link = meet_link.strip()
            if not meet_link.startswith("http"):
                meet_link = "https://" + meet_link

            logger.info(f"Navigating to {meet_link}")
            page.goto(meet_link, wait_until="networkidle", timeout=30000)
            time.sleep(3)  # Let Meet JS initialize

            # ── Handle "Got it" / cookie / permission dialogs ──
            self._dismiss_popups(page)

            # ── Toggle mic and camera OFF ──
            if self.config.mute_mic:
                self._toggle_mic_off(page)
            if self.config.camera_off:
                self._toggle_camera_off(page)

            time.sleep(1)

            # ── Click "Join now" or "Ask to join" ──
            joined = self._click_join_button(page)

            if joined:
                logger.info("Successfully clicked Join button!")

                # Wait and check if we're in the meeting or waiting room
                time.sleep(5)
                if self._check_if_in_meeting(page):
                    self._in_meeting = True
                    logger.info("Confirmed: we are in the meeting.")
                    return True

                # We might be in the waiting room — poll until admitted or timeout
                logger.info("Waiting room detected — waiting for host to admit...")
                max_wait = 300  # wait up to 5 minutes for admission
                waited = 0
                while waited < max_wait:
                    time.sleep(5)
                    waited += 5

                    # Check if admitted
                    if self._check_if_in_meeting(page):
                        self._in_meeting = True
                        logger.info(f"Admitted to meeting after {waited}s!")
                        return True

                    # Check if we got rejected (kicked back to pre-join screen)
                    rejected_indicators = [
                        'text="You can\'t join this call"',
                        'text="The meeting hasn\'t started yet"',
                        'text="You\'ve been removed"',
                        'text="This meeting has ended"',
                    ]
                    for sel in rejected_indicators:
                        try:
                            if page.locator(sel).first.is_visible(timeout=500):
                                logger.warning("Admission denied or meeting ended.")
                                return False
                        except Exception:
                            continue

                    if waited % 30 == 0:
                        logger.info(f"Still waiting for admission... ({waited}s)")

                logger.warning(f"Timed out waiting for admission after {max_wait}s.")
                return False
            else:
                logger.warning("Could not find the Join button.")
                return False

        except Exception as e:
            logger.exception(f"Error joining meeting: {e}")
            return False

    def _dismiss_popups(self, page: Page):
        """Click through common pre-join popups."""
        popup_selectors = [
            'button:has-text("Got it")',
            'button:has-text("Dismiss")',
            'button:has-text("Close")',
            'button:has-text("Accept")',
            '[aria-label="Close"]',
        ]
        for sel in popup_selectors:
            try:
                btn = page.locator(sel).first
                if btn.is_visible(timeout=1000):
                    btn.click()
                    logger.debug(f"Dismissed popup: {sel}")
                    time.sleep(0.5)
            except Exception:
                pass

    def _toggle_mic_off(self, page: Page):
        """Mute the microphone on the pre-join screen."""
        try:
            # Meet uses aria-label for mic button
            mic_selectors = [
                '[aria-label*="microphone" i][data-is-muted="false"]',
                '[aria-label*="Turn off microphone" i]',
                '[data-tooltip*="microphone" i][aria-pressed="false"]',
            ]
            for sel in mic_selectors:
                try:
                    btn = page.locator(sel).first
                    if btn.is_visible(timeout=1500):
                        btn.click()
                        logger.info("Muted microphone.")
                        return
                except Exception:
                    continue

            # Fallback: use keyboard shortcut Ctrl+D
            page.keyboard.press("Control+d")
            logger.info("Sent Ctrl+D to mute mic.")
        except Exception as e:
            logger.debug(f"Mic toggle: {e}")

    def _toggle_camera_off(self, page: Page):
        """Turn off the camera on the pre-join screen."""
        try:
            cam_selectors = [
                '[aria-label*="camera" i][data-is-muted="false"]',
                '[aria-label*="Turn off camera" i]',
                '[data-tooltip*="camera" i][aria-pressed="false"]',
            ]
            for sel in cam_selectors:
                try:
                    btn = page.locator(sel).first
                    if btn.is_visible(timeout=1500):
                        btn.click()
                        logger.info("Turned off camera.")
                        return
                except Exception:
                    continue

            # Fallback: keyboard shortcut Ctrl+E
            page.keyboard.press("Control+e")
            logger.info("Sent Ctrl+E to turn off camera.")
        except Exception as e:
            logger.debug(f"Camera toggle: {e}")

    def _click_join_button(self, page: Page) -> bool:
        """Find and click the Join / Ask to join button."""
        join_selectors = [
            'button:has-text("Join now")',
            'button:has-text("Ask to join")',
            'button:has-text("Join")',
            # Sometimes the button uses a span inside
            'button span:has-text("Join now")',
            'button span:has-text("Ask to join")',
            # Fallback: data attribute
            '[data-idom-class*="join"]',
            '[jsname="Qx7uuf"]',  # known jsname for join button (may change)
        ]

        timeout = self.config.join_timeout * 1000

        for sel in join_selectors:
            try:
                btn = page.locator(sel).first
                btn.wait_for(state="visible", timeout=timeout)
                btn.click()
                return True
            except TimeoutError:
                continue
            except Exception:
                continue

        # Last resort: look for any visible button with "join" text
        try:
            buttons = page.locator("button").all()
            for btn in buttons:
                text = btn.inner_text().lower()
                if "join" in text and btn.is_visible():
                    btn.click()
                    return True
        except Exception:
            pass

        return False

    def _check_if_in_meeting(self, page: Page) -> bool:
        """Check if we're actually in the meeting (vs waiting room)."""
        in_meeting_indicators = [
            '[data-meeting-title]',
            '[aria-label="Leave call"]',
            'button:has-text("Present now")',
            '[data-tooltip="Leave call"]',
        ]
        for sel in in_meeting_indicators:
            try:
                if page.locator(sel).first.is_visible(timeout=2000):
                    return True
            except Exception:
                continue
        return False

    # ──────────────────────────────────────────────────────────
    # Chat
    # ──────────────────────────────────────────────────────────

    def send_chat_message(self, message: str) -> bool:
        """
        Open the Meet chat panel and send a message.
        Returns True if the message was sent successfully.
        """
        if not self._in_meeting or not self._page:
            logger.warning("Cannot send chat — not in a meeting.")
            return False

        try:
            page = self._page

            # Bring the page to focus first
            page.bring_to_front()
            time.sleep(0.5)

            # Step 1: Open the chat panel using keyboard shortcut (most reliable)
            logger.info("Opening chat panel...")
            page.keyboard.press("Control+Shift+c")
            time.sleep(2)

            # Step 2: Try to find the chat input field
            input_selectors = [
                '[aria-label="Send a message to everyone"]',
                '[aria-label="Send a message"]',
                'textarea[aria-label*="message" i]',
                '[data-tooltip*="Send a message" i]',
                'textarea[placeholder*="message" i]',
                '[contenteditable="true"][aria-label*="message" i]',
                '[contenteditable="true"]',
            ]

            for sel in input_selectors:
                try:
                    input_el = page.locator(sel).first
                    if input_el.is_visible(timeout=2000):
                        logger.info(f"Found chat input with: {sel}")
                        input_el.click()
                        time.sleep(0.3)
                        input_el.fill(message)
                        time.sleep(0.3)
                        input_el.press("Enter")
                        logger.info(f"Chat message sent: {message}")
                        return True
                except Exception as e:
                    logger.debug(f"Selector {sel} failed: {e}")
                    continue

            # Fallback: try clicking the chat button first, then retry
            logger.info("Input not found with shortcut, trying chat button...")
            chat_button_selectors = [
                '[aria-label="Chat with everyone"]',
                '[aria-label="Chat"]',
                '[data-tooltip="Chat with everyone"]',
                'button:has-text("Chat")',
                '[aria-label="Open chat"]',
            ]
            for sel in chat_button_selectors:
                try:
                    btn = page.locator(sel).first
                    if btn.is_visible(timeout=2000):
                        btn.click()
                        logger.info(f"Opened chat with button: {sel}")
                        time.sleep(2)
                        break
                except Exception:
                    continue

            # Try input selectors again after button click
            for sel in input_selectors:
                try:
                    input_el = page.locator(sel).first
                    if input_el.is_visible(timeout=2000):
                        logger.info(f"Found chat input (retry) with: {sel}")
                        input_el.click()
                        time.sleep(0.3)
                        input_el.fill(message)
                        time.sleep(0.3)
                        input_el.press("Enter")
                        logger.info(f"Chat message sent: {message}")
                        return True
                except Exception:
                    continue

            # Last resort: just type blindly
            logger.info("Trying blind type fallback...")
            page.keyboard.type(message, delay=30)
            page.keyboard.press("Enter")
            logger.info(f"Chat message sent (blind fallback): {message}")
            return True

        except Exception as e:
            logger.exception(f"Error sending chat message: {e}")
            return False

    # ──────────────────────────────────────────────────────────
    # Leave meeting
    # ──────────────────────────────────────────────────────────

    def leave_meeting(self):
        """Leave the current meeting."""
        if not self._in_meeting or not self._page:
            return

        try:
            page = self._page
            leave_selectors = [
                '[aria-label="Leave call"]',
                'button:has-text("Leave")',
                '[data-tooltip="Leave call"]',
            ]
            for sel in leave_selectors:
                try:
                    btn = page.locator(sel).first
                    if btn.is_visible(timeout=2000):
                        btn.click()
                        logger.info("Left the meeting.")
                        self._in_meeting = False
                        time.sleep(2)
                        return
                except Exception:
                    continue

            # Fallback: close the tab
            page.goto("about:blank")
            self._in_meeting = False
            logger.info("Closed meeting tab.")

        except Exception as e:
            logger.warning(f"Error leaving meeting: {e}")
            self._in_meeting = False

    # ──────────────────────────────────────────────────────────
    # Cleanup
    # ──────────────────────────────────────────────────────────

    def cleanup(self):
        """Close browser and Playwright."""
        try:
            if self._context:
                self._context.close()
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._context = None
        self._page = None
        self._playwright = None
        logger.info("Browser cleaned up.")


if __name__ == "__main__":
    """
    Run this file directly to open the bot's browser and log in manually.
    Usage:  python meet_joiner.py
    
    This opens Chrome with the profile from config.json.
    Log into your Google/school account, then press Enter to save and close.
    """
    from config import Config
    config = Config()
    print(f"\nOpening browser with profile: {config.chrome_profile_dir}")
    print("Log into your Google account in the browser window.")
    print("When done, come back here and press Enter to save.\n")
    
    joiner = MeetJoiner(config)
    joiner._ensure_browser()
    input("✅ Press Enter after you've logged in to save and close...")
    joiner.cleanup()
    print("Done! Your login is saved. The bot will use this session from now on.")