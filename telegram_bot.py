"""
Telegram Bot — Remote control for Auto Class Joiner.

Commands:
    /start                              — Welcome message & list commands
    /status                             — Check if bot is in a meeting
    /chat <message>                     — Send a message in Meet chat
    /leave                              — Leave the current meeting
    /join <meet_link>                   — Force join a specific Meet link right now
    /addmeeting <link> <date> <time> [title]
                                         — Schedule a one-off meeting to join later
    /meetings                           — List upcoming manually-scheduled meetings
    /cancelmeeting <id>                 — Cancel a manually-scheduled meeting
    /schedule                           — Show today's remaining classes
    /help                               — Show all commands

Anyone in the allowed_users list (Telegram user IDs) can control the bot.
If allowed_users is empty, ANYONE who messages the bot can control it.
Set up a group chat and add the bot — all members can send commands.
"""

import asyncio
import logging
import threading
from pathlib import Path
from datetime import datetime

from classroom_monitor import MEET_LINK_RE

logger = logging.getLogger("TelegramBot")

# Signal files for communicating with the main loop
CHAT_SIGNAL = Path("chat_signal.txt")
LEAVE_SIGNAL = Path("leave_signal.txt")
JOIN_SIGNAL = Path("join_signal.txt")


class TelegramController:
    """Runs a Telegram bot in a background thread for remote control."""

    def __init__(self, config, scheduler=None, manual_store=None):
        self.token = config._data.get("telegram_bot_token", "")
        self.allowed_users = set(config._data.get("telegram_allowed_users", []))
        self.allowed_groups = set(config._data.get("telegram_allowed_groups", []))
        self.fixed_message = config._data.get("telegram_fixed_chat_message", "")
        self.scheduler = scheduler
        self.manual_store = manual_store
        self._thread = None
        self._app = None
        self._active_meeting = None
        self._pipeline = None  # set by main.py
        self._chat_ids = set()  # track chat IDs to send notifications to

        if not self.fixed_message:
            logger.warning("No telegram_fixed_chat_message set in config.json!")

        if not self.token:
            logger.warning(
                "No telegram_bot_token in config.json. Telegram control disabled.\n"
                "To enable: message @BotFather on Telegram, create a bot, "
                "and paste the token in config.json."
            )

    @property
    def is_configured(self) -> bool:
        return bool(self.token)

    def update_meeting_status(self, meeting_link: str | None):
        """Called by main loop to update current meeting status."""
        self._active_meeting = meeting_link

    def set_pipeline(self, pipeline):
        """Set reference to meeting pipeline for status checks."""
        self._pipeline = pipeline

    def send_notification(self, msg_type: str, content: str, caption: str = ""):
        """
        Send a notification to all known chat IDs.
        Called by MeetingPipeline via callback.
        
        Args:
            msg_type: "text" or "file"
            content: message text or file path
            caption: caption for files
        """
        if not self._app or not self._chat_ids:
            logger.debug("No Telegram app or chat IDs for notification.")
            return

        import asyncio

        for chat_id in self._chat_ids:
            try:
                if msg_type == "text":
                    future = asyncio.run_coroutine_threadsafe(
                        self._app.bot.send_message(chat_id=chat_id, text=content),
                        self._app.bot._loop if hasattr(self._app.bot, '_loop') else asyncio.get_event_loop(),
                    )
                elif msg_type == "file":
                    future = asyncio.run_coroutine_threadsafe(
                        self._app.bot.send_document(
                            chat_id=chat_id,
                            document=open(content, "rb"),
                            caption=caption,
                        ),
                        self._app.bot._loop if hasattr(self._app.bot, '_loop') else asyncio.get_event_loop(),
                    )
            except Exception as e:
                logger.warning(f"Failed to send Telegram notification to {chat_id}: {e}")

    # ──────────────────────────────────────────────────────────
    # Authorization
    # ──────────────────────────────────────────────────────────

    def _is_authorized(self, user_id: int, chat_id: int) -> bool:
        """Check if a user/group is allowed to control the bot."""
        # If no restrictions set, allow everyone
        if not self.allowed_users and not self.allowed_groups:
            return True

        if user_id in self.allowed_users:
            return True
        if chat_id in self.allowed_groups:
            return True

        return False

    # ──────────────────────────────────────────────────────────
    # Bot startup
    # ──────────────────────────────────────────────────────────

    def start(self):
        """Start the Telegram bot in a background thread."""
        if not self.is_configured:
            return

        self._thread = threading.Thread(target=self._run_bot, daemon=True)
        self._thread.start()
        logger.info("Telegram bot started in background thread.")

    def _run_bot(self):
        """Entry point for the bot thread."""
        try:
            asyncio.run(self._async_run())
        except Exception as e:
            logger.exception(f"Telegram bot crashed: {e}")

    async def _async_run(self):
        """Set up and run the Telegram bot using python-telegram-bot."""
        try:
            from telegram import Update, Bot
            from telegram.ext import (
                ApplicationBuilder,
                CommandHandler,
                MessageHandler,
                ContextTypes,
                filters,
            )
        except ImportError:
            logger.error(
                "python-telegram-bot not installed! "
                "Run: pip install python-telegram-bot"
            )
            return

        app = ApplicationBuilder().token(self.token).build()

        # Register handlers
        app.add_handler(CommandHandler("start", self._cmd_start))
        app.add_handler(CommandHandler("help", self._cmd_help))
        app.add_handler(CommandHandler("status", self._cmd_status))
        app.add_handler(CommandHandler("send", self._cmd_send))
        app.add_handler(CommandHandler("leave", self._cmd_leave))
        app.add_handler(CommandHandler("join", self._cmd_join))
        app.add_handler(CommandHandler("addmeeting", self._cmd_addmeeting))
        app.add_handler(CommandHandler("meetings", self._cmd_meetings))
        app.add_handler(CommandHandler("cancelmeeting", self._cmd_cancelmeeting))
        app.add_handler(CommandHandler("schedule", self._cmd_schedule))
        app.add_handler(CommandHandler("id", self._cmd_id))

        # Any non-command message also triggers the fixed message
        app.add_handler(MessageHandler(
            filters.ALL & ~filters.COMMAND,
            self._msg_as_chat,
        ))

        self._app = app
        logger.info("Telegram bot polling started.")

        await app.initialize()
        await app.start()
        await app.updater.start_polling()

        # Keep running until thread is killed
        while True:
            await asyncio.sleep(1)

    # ──────────────────────────────────────────────────────────
    # Command handlers
    # ──────────────────────────────────────────────────────────

    async def _cmd_start(self, update, context):
        """Welcome message."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ You're not authorized to use this bot.")
            return

        # Track this chat ID for notifications
        self._chat_ids.add(chat.id)

        await update.message.reply_text(
            f"👋 Hey {user.first_name}! I'm your Auto Class Joiner bot.\n\n"
            "Commands:\n"
            "/send — Send the fixed message in Meet chat\n"
            "/status — Am I in a meeting?\n"
            "/leave — Leave current meeting\n"
            "/join <link> — Join a Meet link right now\n"
            "/addmeeting <link> <YYYY-MM-DD> <HH:MM> [title] — Schedule a one-off meeting\n"
            "/meetings — List upcoming manually-scheduled meetings\n"
            "/cancelmeeting <id> — Cancel a manually-scheduled meeting\n"
            "/schedule — Today's classes\n"
            "/id — Show your user/chat ID\n\n"
            f"📝 Fixed message: \"{self.fixed_message}\"\n\n"
            "💡 You can also just send ANY message (or even a sticker) "
            "and I'll send the fixed message in Meet chat."
        )

    async def _cmd_help(self, update, context):
        """Show commands."""
        await self._cmd_start(update, context)

    async def _cmd_status(self, update, context):
        """Check current meeting status."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        # Track this chat ID for notifications
        self._chat_ids.add(chat.id)

        lines = []
        if self._active_meeting:
            lines.append(f"✅ In a meeting:\n{self._active_meeting}")
        else:
            lines.append("💤 Not in any meeting right now.")

        if self._pipeline:
            lines.append(f"\n📊 Pipeline: {self._pipeline.get_status()}")

        await update.message.reply_text("\n".join(lines))

    async def _cmd_send(self, update, context):
        """Send the fixed message in Meet chat."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self._active_meeting:
            await update.message.reply_text("❌ Not in a meeting. Message not sent.")
            return

        if not self.fixed_message:
            await update.message.reply_text("❌ No fixed message configured in config.json.")
            return

        CHAT_SIGNAL.write_text(self.fixed_message)
        logger.info(f"Telegram send trigger from {user.first_name}")
        await update.message.reply_text(f"💬 Sending: \"{self.fixed_message}\"")

    async def _cmd_leave(self, update, context):
        """Leave the current meeting."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self._active_meeting:
            await update.message.reply_text("💤 Not in any meeting.")
            return

        LEAVE_SIGNAL.write_text("leave")
        logger.info(f"Telegram leave signal from {user.first_name}")
        await update.message.reply_text("🚪 Leaving the meeting...")

    async def _cmd_join(self, update, context):
        """Force join a specific Meet link right now."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not context.args:
            await update.message.reply_text("Usage: /join <meet_link>")
            return

        link = context.args[0]
        if not MEET_LINK_RE.search(link):
            await update.message.reply_text("❌ That doesn't look like a valid Google Meet link.")
            return

        JOIN_SIGNAL.write_text(link)
        logger.info(f"Telegram join signal from {user.first_name}: {link}")
        await update.message.reply_text(f"🔗 Joining: {link}")

    async def _cmd_addmeeting(self, update, context):
        """Schedule a one-off meeting: /addmeeting <link> <YYYY-MM-DD> <HH:MM> [title...]"""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self.manual_store:
            await update.message.reply_text("❌ Manual meetings aren't available.")
            return

        args = context.args
        if len(args) < 3:
            await update.message.reply_text(
                "Usage: /addmeeting <link> <YYYY-MM-DD> <HH:MM> [title]\n"
                "Example: /addmeeting https://meet.google.com/abc-defg-hij 2026-07-06 14:00 Guest Lecture"
            )
            return

        link, date_str, time_str = args[0], args[1], args[2]
        title = " ".join(args[3:]) or None

        if not MEET_LINK_RE.search(link):
            await update.message.reply_text("❌ That doesn't look like a valid Google Meet link.")
            return

        try:
            join_at = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        except ValueError:
            await update.message.reply_text("❌ Couldn't parse date/time. Use YYYY-MM-DD and HH:MM (24h).")
            return

        if join_at < datetime.now():
            await update.message.reply_text("❌ That time is in the past.")
            return

        entry = self.manual_store.add(link, join_at, title=title)
        logger.info(f"Telegram addmeeting from {user.first_name}: {entry}")
        await update.message.reply_text(
            f"✅ Scheduled \"{entry.title}\" for {entry.join_at.strftime('%Y-%m-%d %H:%M')}\n"
            f"I'll join a couple minutes early and leave after {entry.duration_minutes} min.\n"
            f"id: {entry.id}"
        )

    async def _cmd_meetings(self, update, context):
        """List upcoming manually-scheduled meetings."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self.manual_store:
            await update.message.reply_text("❌ Manual meetings aren't available.")
            return

        upcoming = self.manual_store.upcoming(datetime.now())
        if not upcoming:
            await update.message.reply_text("📅 No manually-scheduled meetings.")
            return

        lines = ["📅 Upcoming manually-scheduled meetings:\n"]
        for m in upcoming:
            lines.append(f"  {m.join_at.strftime('%Y-%m-%d %H:%M')}  {m.title}  (id: {m.id})")
        await update.message.reply_text("\n".join(lines))

    async def _cmd_cancelmeeting(self, update, context):
        """Cancel a manually-scheduled meeting: /cancelmeeting <id>"""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self.manual_store:
            await update.message.reply_text("❌ Manual meetings aren't available.")
            return

        if not context.args:
            await update.message.reply_text("Usage: /cancelmeeting <id>")
            return

        meeting_id = context.args[0]
        if self.manual_store.remove(meeting_id):
            logger.info(f"Telegram cancelmeeting from {user.first_name}: {meeting_id}")
            await update.message.reply_text(f"🗑️ Cancelled meeting {meeting_id}")
        else:
            await update.message.reply_text(f"❌ No meeting found with id {meeting_id}")

    async def _cmd_schedule(self, update, context):
        """Show today's remaining classes."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            await update.message.reply_text("⛔ Not authorized.")
            return

        if not self.scheduler:
            await update.message.reply_text("📅 No schedule loaded.")
            return

        now = datetime.now()
        day_name = now.strftime("%A").lower()
        today_classes = [
            e for e in self.scheduler.entries
            if e.day == day_name
        ]

        if not today_classes:
            await update.message.reply_text("📅 No classes today! 🎉")
            return

        lines = [f"📅 Classes for {now.strftime('%A, %B %d')}:\n"]
        for e in sorted(today_classes, key=lambda x: x.start):
            status = "✅ NOW" if e.is_active(now) else ("⏰ Done" if now.time() > e.end else "⏳ Upcoming")
            lines.append(f"  {status}  {e.start.strftime('%H:%M')}-{e.end.strftime('%H:%M')}  {e.name}")

        await update.message.reply_text("\n".join(lines))

    async def _cmd_id(self, update, context):
        """Show the user's Telegram ID (for adding to allowed_users)."""
        user = update.effective_user
        chat = update.effective_chat
        await update.message.reply_text(
            f"Your user ID: {user.id}\n"
            f"This chat ID: {chat.id}\n\n"
            "Add these to telegram_allowed_users or "
            "telegram_allowed_groups in config.json to authorize."
        )

    async def _msg_as_chat(self, update, context):
        """Any message (text, sticker, anything) triggers the fixed message."""
        user = update.effective_user
        chat = update.effective_chat

        if not self._is_authorized(user.id, chat.id):
            return

        if not self._active_meeting:
            await update.message.reply_text("❌ Not in a meeting.")
            return

        if not self.fixed_message:
            await update.message.reply_text("❌ No fixed message configured.")
            return

        CHAT_SIGNAL.write_text(self.fixed_message)
        logger.info(f"Telegram trigger from {user.first_name}")
        await update.message.reply_text(f"💬 Sending: \"{self.fixed_message}\"")