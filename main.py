#!/usr/bin/env python3
"""
Auto Class Joiner — Automatically joins Google Meet classes posted on Google Classroom.

Usage:
    1. First run setup:   python main.py --setup
    2. Start the bot:     python main.py
    3. With schedule:     python main.py --schedule schedule.json
    4. Test mode:         python main.py --dry-run
"""

import argparse
import json
import logging
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

from config import Config
from classroom_monitor import ClassroomMonitor
from meet_joiner import MeetJoiner
from scheduler import ClassScheduler
from manual_meetings import ManualMeetingStore
from notifier import Notifier
from telegram_bot import TelegramController
from meeting_pipeline import MeetingPipeline

# ──────────────────────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("auto_joiner.log"),
    ],
)
logger = logging.getLogger("AutoClassJoiner")

# ──────────────────────────────────────────────────────────────
# Graceful shutdown
# ──────────────────────────────────────────────────────────────
shutdown_requested = False


def handle_signal(signum, frame):
    global shutdown_requested
    logger.info("Shutdown signal received. Finishing current cycle...")
    shutdown_requested = True


signal.signal(signal.SIGINT, handle_signal)
signal.signal(signal.SIGTERM, handle_signal)

# ──────────────────────────────────────────────────────────────
# Main loop
# ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Auto Class Joiner")
    parser.add_argument("--setup", action="store_true", help="Run first-time setup (Google OAuth)")
    parser.add_argument("--schedule", type=str, help="Path to schedule.json for time-based joining")
    parser.add_argument("--dry-run", action="store_true", help="Detect links but don't join")
    parser.add_argument("--poll-interval", type=int, default=None, help="Override poll interval (seconds)")
    parser.add_argument("--courses", nargs="*", help="Only monitor these course IDs")
    args = parser.parse_args()

    config = Config()

    # ── First-time setup ──
    if args.setup:
        logger.info("Running first-time setup...")
        monitor = ClassroomMonitor(config)
        monitor.authenticate()
        logger.info("✅ Authentication complete! credentials are saved.")
        logger.info("You can now run:  python main.py")
        return

    # ── Load optional schedule ──
    scheduler = None
    if args.schedule:
        schedule_path = Path(args.schedule)
        if not schedule_path.exists():
            logger.error(f"Schedule file not found: {args.schedule}")
            sys.exit(1)
        scheduler = ClassScheduler(schedule_path)
        logger.info(f"Loaded schedule with {len(scheduler.entries)} entries")

    # ── Load manual (one-off) meetings ──
    manual_store = ManualMeetingStore(Path("manual_meetings.json"))
    logger.info(f"Loaded {len(manual_store.meetings)} manual meeting(s) from manual_meetings.json")

    # ── Initialize components ──
    poll_interval = args.poll_interval or config.POLL_INTERVAL
    monitor = ClassroomMonitor(config, course_filter=args.courses)
    joiner = MeetJoiner(config)
    notifier = Notifier(config)

    # ── Start Telegram bot ──
    telegram = TelegramController(config, scheduler=scheduler, manual_store=manual_store)
    if telegram.is_configured:
        telegram.start()

    # ── Initialize meeting pipeline (recording + AI notes) ──
    pipeline = MeetingPipeline(config)
    recording_enabled = config._data.get("recording_enabled", False)

    # Wire pipeline → telegram for delivering notes
    if telegram.is_configured:
        telegram.set_pipeline(pipeline)
        pipeline.set_telegram_callback(telegram.send_notification)

    # Wire pipeline → manual_store so results attach back to the right meeting
    pipeline.set_result_callback(lambda mid, result: manual_store.attach_result(mid, **result))

    logger.info("=" * 60)
    logger.info("  AUTO CLASS JOINER — STARTED")
    logger.info(f"  Poll interval : {poll_interval}s")
    logger.info(f"  Dry run       : {args.dry_run}")
    logger.info(f"  Schedule      : {args.schedule or 'None (join immediately)'}")
    logger.info(f"  Telegram      : {'Enabled' if telegram.is_configured else 'Disabled'}")
    logger.info(f"  Recording     : {'Enabled' if recording_enabled else 'Disabled'}")
    logger.info(f"  AI Notes      : {'Enabled' if pipeline.summarizer.is_configured else 'Disabled'}")
    logger.info("=" * 60)

    # Track links we've already processed
    joined_links: set[str] = set()
    # Track the link we're currently in a meeting for
    active_meeting: str | None = None
    active_course: str | None = None  # course name for current meeting
    active_manual_id: str | None = None  # set if active_meeting came from manual_store
    # Pending links
    pending_links: dict[str, dict] = {}

    # ── Signal files ──
    chat_signal_file = Path("chat_signal.txt")
    leave_signal_file = Path("leave_signal.txt")
    join_signal_file = Path("join_signal.txt")
    auto_chat_message = config._data.get("auto_chat_message", "")

    if auto_chat_message:
        logger.info(f"Auto chat on join: \"{auto_chat_message}\"")

    def check_signals():
        """Check for Telegram signal files. Called every 2 seconds."""
        nonlocal active_meeting, active_manual_id

        # ── Check for leave signal ──
        if leave_signal_file.exists():
            try:
                leave_signal_file.unlink()
                if active_meeting:
                    logger.info("🚪 Leave signal received.")
                    was_recording = recording_enabled and pipeline.is_recording
                    if was_recording:
                        pipeline.stop_and_process(active_course or "Unknown", meeting_id=active_manual_id)
                    joiner.leave_meeting()
                    if active_manual_id:
                        manual_store.mark_status(active_manual_id, "processing" if was_recording else "done")
                        active_manual_id = None
                    active_meeting = None
                    active_course = None
                    telegram.update_meeting_status(None)
            except Exception as e:
                logger.warning(f"Error processing leave signal: {e}")

        # ── Check for join signal ──
        if join_signal_file.exists():
            try:
                link = join_signal_file.read_text().strip()
                join_signal_file.unlink()
                if link and not args.dry_run:
                    logger.info(f"🔗 Join signal received: {link}")
                    if active_meeting:
                        joiner.leave_meeting()
                        time.sleep(3)
                    success = joiner.join_meeting(link)
                    if success:
                        active_meeting = link
                        telegram.update_meeting_status(link)
                        if auto_chat_message:
                            time.sleep(5)
                            joiner.send_chat_message(auto_chat_message)
            except Exception as e:
                logger.warning(f"Error processing join signal: {e}")

        # ── Check for chat signal ──
        if active_meeting and chat_signal_file.exists():
            try:
                msg = chat_signal_file.read_text().strip()
                chat_signal_file.unlink()
                if msg:
                    logger.info(f"💬 Chat signal received: {msg}")
                    joiner.send_chat_message(msg)
            except Exception as e:
                logger.warning(f"Error reading chat signal: {e}")

    # ── Main loop ──
    last_poll_time = 0

    while not shutdown_requested:
        try:
            now = datetime.now()

            # ── Always check signals (fast — just file existence check) ──
            check_signals()

            # ── If using a schedule, check if we should be in class right now ──
            if scheduler and not active_manual_id:
                expected = scheduler.get_current_class(now)
                if expected is None and active_meeting:
                    logger.info("Scheduled class ended. Leaving meeting.")
                    if recording_enabled and pipeline.is_recording:
                        pipeline.stop_and_process(active_course or "Unknown")
                    joiner.leave_meeting()
                    active_meeting = None
                    active_course = None
                    telegram.update_meeting_status(None)

            # ── Manual (one-off) meetings: join/leave by their own join_at/duration ──
            manual_store.sweep_missed(now)

            if active_manual_id:
                entry = manual_store.get_by_id(active_manual_id)
                if entry and now > entry.end_at:
                    logger.info(f"Manual meeting '{entry.title}' duration elapsed. Leaving.")
                    was_recording = recording_enabled and pipeline.is_recording
                    if was_recording:
                        pipeline.stop_and_process(active_course or "Unknown", meeting_id=active_manual_id)
                    joiner.leave_meeting()
                    manual_store.mark_status(active_manual_id, "processing" if was_recording else "done")
                    active_meeting = None
                    active_course = None
                    active_manual_id = None
                    telegram.update_meeting_status(None)
            elif not active_meeting:
                due = manual_store.get_due(now)
                if due:
                    entry = due[0]
                    if args.dry_run:
                        logger.info(f"[DRY RUN] Would join manual meeting: {entry.title} ({entry.link})")
                        manual_store.mark_status(entry.id, "done")
                    else:
                        logger.info(f"📅 Joining manual meeting: {entry.title}")
                        success = joiner.join_meeting(entry.link)
                        if success:
                            active_meeting = entry.link
                            active_course = entry.title
                            active_manual_id = entry.id
                            manual_store.mark_status(entry.id, "joined")
                            telegram.update_meeting_status(entry.link)
                            logger.info(f"✅ Joined manual meeting: {entry.title}")

                            if recording_enabled:
                                pipeline.start_recording(entry.title)

                            if auto_chat_message:
                                time.sleep(5)
                                joiner.send_chat_message(auto_chat_message)
                        else:
                            logger.warning(f"❌ Failed to join manual meeting: {entry.title}")

            # ── Poll Classroom only every poll_interval seconds ──
            seconds_since_poll = time.time() - last_poll_time
            if seconds_since_poll >= poll_interval:
                last_poll_time = time.time()

                new_links = monitor.check_for_new_links()

                for link_info in new_links:
                    link = link_info["link"]
                    if link not in joined_links and link not in pending_links:
                        course = link_info.get("course_name", "Unknown")
                        logger.info(f"🔗 New Meet link found for [{course}]: {link}")
                        link_info["detected_at"] = now
                        pending_links[link] = link_info

                # ── Try to join pending links ──
                joined_this_cycle = []
                expired_links = []
                for link, link_info in list(pending_links.items()):
                    if link in joined_links:
                        joined_this_cycle.append(link)
                        continue

                    course = link_info.get("course_name", "Unknown")

                    detected_at = link_info.get("detected_at", now)
                    age_minutes = (now - detected_at).total_seconds() / 60
                    if age_minutes > 20:
                        logger.info(f"🗑️ Expiring old link for [{course}] (detected {int(age_minutes)}m ago)")
                        expired_links.append(link)
                        continue

                    if active_meeting:
                        continue

                    should_join = True
                    if scheduler:
                        should_join = scheduler.should_join_now(now, course)
                        if not should_join:
                            continue

                    if args.dry_run:
                        logger.info(f"[DRY RUN] Would join: {link}")
                        joined_links.add(link)
                        joined_this_cycle.append(link)
                        continue

                    success = joiner.join_meeting(link)
                    if success:
                        active_meeting = link
                        active_course = course
                        joined_links.add(link)
                        joined_this_cycle.append(link)
                        telegram.update_meeting_status(link)
                        logger.info(f"✅ Joined meeting for [{course}]")

                        # Start recording
                        if recording_enabled:
                            pipeline.start_recording(course)

                        if auto_chat_message:
                            time.sleep(5)
                            joiner.send_chat_message(auto_chat_message)
                    else:
                        logger.warning(f"❌ Failed to join meeting for [{course}]")

                for link in joined_this_cycle + expired_links:
                    pending_links.pop(link, None)

        except Exception as e:
            logger.exception(f"Error in main loop: {e}")

        # ── Short sleep — signals are checked every 2 seconds ──
        for _ in range(2):
            if shutdown_requested:
                break
            time.sleep(1)

    # ── Cleanup ──
    logger.info("Shutting down...")
    if active_meeting:
        joiner.leave_meeting()
    joiner.cleanup()
    logger.info("Goodbye!")


if __name__ == "__main__":
    main()