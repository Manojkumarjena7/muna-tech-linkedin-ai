"""
scheduler.py — Core scheduling loop.

Orchestrates the full workflow:
  1. Wait for a random interval (2–4 hours by default)
  2. Generate post content + optional image
  3. Save draft to database
  4. Send to Telegram for approval (manual mode) OR publish directly (auto mode)
  5. On approval → publish via Playwright
  6. Log everything
"""

import logging
import random
import threading
import time
from typing import Optional

import config
import database as db
import content_generator as cg
import image_generator as ig
import linkedin_poster as lp
import telegram_bot as tgbot

logger = logging.getLogger(__name__)


class Scheduler:
    """Main scheduler that drives the entire pipeline."""

    def __init__(self):
        self._running = False
        self._tg_bot: Optional[tgbot.ApprovalBot] = None
        self._bot_thread: Optional[threading.Thread] = None

    # ── Internal workflow steps ────────────────────────────────────────────

    def _generate_and_save_draft(self) -> Optional[int]:
        """Generate content + image and save as a draft. Returns draft_id or None."""
        logger.info("=" * 60)
        logger.info("Starting post generation cycle...")

        # 1. Generate post
        post = cg.generate_post_from_db()
        if not post:
            logger.error("Content generation returned None. Skipping cycle.")
            return None

        topic     = post["topic"]
        category  = post.get("category", "Software Testing")
        content   = post["content"]
        hashtags  = post["hashtags"]
        topic_id  = post.get("topic_id")

        # 2. Maybe generate image
        image_path: Optional[str] = None
        image_prompt: Optional[str] = None

        if ig.should_generate_image():
            try:
                image_prompt = cg.generate_image_prompt(topic)
                image_path = ig.generate_image(topic, category, image_prompt)
            except Exception as exc:
                logger.warning("Image generation skipped due to error: %s", exc)

        # 3. Save draft
        draft_id = db.save_draft(
            topic=topic,
            content=content,
            hashtags=hashtags,
            image_path=image_path,
            image_prompt=image_prompt,
            topic_id=topic_id,
        )

        logger.info(
            "Draft saved | id=%d | topic=%s | words=%d | image=%s",
            draft_id, topic, post["word_count"], "yes" if image_path else "no",
        )
        return draft_id

    def _publish_draft(self, draft_id: int) -> None:
        """Publish an approved draft to LinkedIn."""
        draft = db.get_draft(draft_id)
        if not draft:
            logger.error("Draft %d not found for publishing.", draft_id)
            return

        logger.info("Publishing draft %d: %s", draft_id, draft["topic"])
        db.update_draft_status(draft_id, "posted")

        success = lp.publish_draft(draft)

        if success:
            db.save_published_post(
                draft_id=draft_id,
                topic=draft["topic"],
                content=draft["content"],
                image_path=draft.get("image_path"),
                mode=config.POSTING_MODE,
            )
            logger.info("✅ Post published successfully.")
            tgbot.notify_published(draft["topic"], config.POSTING_MODE)
        else:
            db.update_draft_status(draft_id, "pending")   # reset for retry
            logger.error("❌ Publishing failed for draft %d.", draft_id)

    def _regenerate_draft(self, old_draft_id: int) -> None:
        """Regenerate content for a rejected draft and send for approval again."""
        logger.info("Regenerating content for rejected draft %d.", old_draft_id)
        new_draft_id = self._generate_and_save_draft()
        if new_draft_id:
            self._send_for_approval(new_draft_id)

    def _send_for_approval(self, draft_id: int) -> None:
        """Send draft to Telegram for human approval."""
        import asyncio
        asyncio.run(
            tgbot.send_draft_for_approval(
                draft_id=draft_id,
                on_approve=self._publish_draft,
                on_regenerate=self._regenerate_draft,
                on_skip=lambda did: logger.info("Draft %d skipped by user.", did),
            )
        )

    # ── Main loop ──────────────────────────────────────────────────────────

    def _run_cycle(self) -> None:
        """Execute one full generation + distribution cycle."""
        draft_id = self._generate_and_save_draft()
        if not draft_id:
            return

        if config.AUTO_POST:
            # Auto mode: publish immediately without human review
            logger.info("AUTO mode: publishing draft %d immediately.", draft_id)
            db.update_draft_status(draft_id, "approved")
            self._publish_draft(draft_id)
        else:
            # Manual mode: send to Telegram and wait for approval
            logger.info("MANUAL mode: sending draft %d to Telegram for approval.", draft_id)
            self._send_for_approval(draft_id)

    def _start_telegram_bot(self) -> None:
        """Start the Telegram polling bot in a background thread."""
        if not config.TELEGRAM_BOT_TOKEN:
            logger.info("Telegram bot not configured — running without approval bot.")
            return

        self._tg_bot = tgbot.ApprovalBot(
            on_approve=self._publish_draft,
            on_regenerate=self._regenerate_draft,
            on_skip=lambda did: logger.info("Draft %d skipped.", did),
        )
        self._bot_thread = threading.Thread(
            target=self._tg_bot.run,
            daemon=True,
            name="TelegramBotThread",
        )
        self._bot_thread.start()
        logger.info("Telegram approval bot thread started.")

    def run_forever(self) -> None:
        """Main blocking loop. Run this from main.py."""
        logger.info("=" * 60)
        logger.info("LinkedIn AI Auto Publisher — STARTING")
        logger.info("Mode: %s", config.POSTING_MODE.upper())
        logger.info("Interval: %.1f–%.1f hours", config.SCHEDULE_MIN_HOURS, config.SCHEDULE_MAX_HOURS)
        logger.info("=" * 60)

        # Initialise database
        db.init_db()

        # Start Telegram bot in background (for manual approval)
        if not config.AUTO_POST:
            self._start_telegram_bot()

        self._running = True

        # Run first cycle immediately on startup
        try:
            self._run_cycle()
        except Exception as exc:
            logger.exception("First cycle failed: %s", exc)

        while self._running:
            # Random wait between cycles
            wait_seconds = random.uniform(
                config.SCHEDULE_MIN_HOURS * 3600,
                config.SCHEDULE_MAX_HOURS * 3600,
            )
            wait_hours = wait_seconds / 3600
            logger.info(
                "Next cycle in %.2f hours (%.0f minutes).",
                wait_hours, wait_seconds / 60,
            )

            try:
                time.sleep(wait_seconds)
                self._run_cycle()
            except KeyboardInterrupt:
                logger.info("Scheduler stopped by user.")
                self._running = False
            except Exception as exc:
                logger.exception("Cycle error: %s", exc)
                db.log_error("scheduler", str(exc), type(exc).__name__)
                # Brief pause before retrying
                time.sleep(60)

    def stop(self) -> None:
        self._running = False
