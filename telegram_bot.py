"""
telegram_bot.py — Telegram integration for draft approval workflow.

Sends generated drafts to Telegram and listens for:
  ✅ Approve  →  publish the draft (auto or open for manual posting)
  🔄 Regenerate  →  create a new post on the same topic
  ⏭ Skip  →  mark draft as skipped
"""

import asyncio
import logging
import textwrap
from typing import Optional, Callable

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Bot
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)


import config
import database as db

logger = logging.getLogger(__name__)

# Callback data prefixes
CB_APPROVE = "approve"
CB_REGEN   = "regenerate"
CB_SKIP    = "skip"


def _keyboard(draft_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve & Post", callback_data=f"{CB_APPROVE}:{draft_id}"),
            InlineKeyboardButton("🔄 Regenerate",     callback_data=f"{CB_REGEN}:{draft_id}"),
        ],
        [
            InlineKeyboardButton("⏭ Skip",            callback_data=f"{CB_SKIP}:{draft_id}"),
        ],
    ])


def _format_message(draft: dict) -> str:
    """Format a draft as a readable Telegram message."""
    hashtags = " ".join(draft.get("hashtags", []))
    image_note = "🖼 Image attached" if draft.get("image_path") else "📝 Text only"
    words = len(draft["content"].split())

    return (
        f"📋 *New LinkedIn Draft*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🏷 *Topic:* {draft['topic']}\n"
        f"📊 *Words:* {words} | {image_note}\n"
        f"━━━━━━━━━━━━━━━━━━━\n\n"
        f"{draft['content']}\n\n"
        f"{hashtags}"
    )


async def send_draft_for_approval(
    draft_id: int,
    on_approve: Optional[Callable[[int], None]] = None,
    on_regenerate: Optional[Callable[[int], None]] = None,
    on_skip: Optional[Callable[[int], None]] = None,
) -> bool:
    """
    Send a draft to Telegram and set up approval callbacks.

    Returns True if message was sent successfully.
    """
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        logger.warning("Telegram not configured — skipping approval message.")
        return False

    draft = db.get_draft(draft_id)
    if not draft:
        logger.error("Draft %d not found.", draft_id)
        return False

    bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
    text = _format_message(draft)
    keyboard = _keyboard(draft_id)

    try:
        msg = await bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=text,
            

            reply_markup=keyboard,
        )
        db.update_draft_status(draft_id, "pending", telegram_msg_id=str(msg.message_id))
        logger.info("Draft %d sent to Telegram (msg_id=%d).", draft_id, msg.message_id)
        return True
    except Exception as exc:
        logger.exception("Failed to send Telegram message: %s", exc)
        db.log_error("telegram_bot", f"Failed to send draft {draft_id}: {exc}", type(exc).__name__)
        return False


# ── Bot application (handles button callbacks) ──────────────────────────────

class ApprovalBot:
    """
    Long-running Telegram bot that processes approval button presses.
    Runs in its own thread / event loop.
    """

    def __init__(
        self,
        on_approve: Optional[Callable[[int], None]] = None,
        on_regenerate: Optional[Callable[[int], None]] = None,
        on_skip: Optional[Callable[[int], None]] = None,
    ):
        self.on_approve = on_approve
        self.on_regenerate = on_regenerate
        self.on_skip = on_skip
        self._app = None

    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()

        data = query.data  # e.g. "approve:42"
        if not data or ":" not in data:
            return

        action, draft_id_str = data.split(":", 1)
        draft_id = int(draft_id_str)

        if action == CB_APPROVE:
            db.update_draft_status(draft_id, "approved")
            await query.edit_message_text(
                f"✅ *Draft {draft_id} APPROVED!*\n\nPublishing to LinkedIn...",
                
            )
            logger.info("Draft %d approved via Telegram.", draft_id)
            if self.on_approve:
                # Run in thread pool to avoid blocking async loop
                asyncio.get_event_loop().run_in_executor(None, self.on_approve, draft_id)

        elif action == CB_REGEN:
            db.update_draft_status(draft_id, "rejected")
            await query.edit_message_text(
                f"🔄 *Draft {draft_id} queued for regeneration.*",
                
            )
            logger.info("Draft %d flagged for regeneration.", draft_id)
            if self.on_regenerate:
                asyncio.get_event_loop().run_in_executor(None, self.on_regenerate, draft_id)

        elif action == CB_SKIP:
            db.update_draft_status(draft_id, "skipped")
            await query.edit_message_text(
                f"⏭ *Draft {draft_id} skipped.*",
                
            )
            logger.info("Draft %d skipped.", draft_id)
            if self.on_skip:
                asyncio.get_event_loop().run_in_executor(None, self.on_skip, draft_id)

    async def _start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(
            "👋 LinkedIn AI Publisher bot is running!\n"
            "Drafts will appear here for your approval."
        )

    def run(self) -> None:
                """Start polling (blocking call — run in a separate thread)."""
                if not config.TELEGRAM_BOT_TOKEN:
                    logger.warning("TELEGRAM_BOT_TOKEN not set — approval bot disabled.")
                    return

                # Create a dedicated event loop for this thread
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

                app = (
                    ApplicationBuilder()
                    .token(config.TELEGRAM_BOT_TOKEN)
                    .build()
                )

                app.add_handler(CommandHandler("start", self._start_command))
                app.add_handler(CallbackQueryHandler(self._handle_callback))

                logger.info("Telegram approval bot started.")

                try:
                    app.run_polling(drop_pending_updates=True)
                except Exception as exc:
                    logger.exception("Telegram bot crashed: %s", exc)


def notify_published(topic: str, mode: str) -> None:
    """Send a simple notification after a post is published."""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        return

    async def _send():
        bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
        await bot.send_message(
            chat_id=config.TELEGRAM_CHAT_ID,
            text=f"🚀 *Post published!*\n\nTopic: _{topic}_\nMode: {mode}",
            
        )

    asyncio.run(_send())
