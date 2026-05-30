"""
main.py — Entry point for LinkedIn AI Auto Publisher.

Usage:
    python main.py              # Run the full scheduler
    python main.py --once       # Generate one draft and send for approval (no loop)
    python main.py --publish 42 # Manually publish a specific draft by ID
    python main.py --list       # List recent drafts
    python main.py --status     # Show system status
"""

import argparse
import sys
import logging
from pathlib import Path
from datetime import datetime


# ── Logging setup (must happen before importing other modules) ──────────────

def setup_logging() -> None:
    """Configure file + console logging with colours."""
    try:
        import colorlog
        console_formatter = colorlog.ColoredFormatter(
            "%(log_color)s%(asctime)s [%(levelname)-8s]%(reset)s %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            log_colors={
                "DEBUG":    "cyan",
                "INFO":     "green",
                "WARNING":  "yellow",
                "ERROR":    "red",
                "CRITICAL": "bold_red",
            },
        )
    except ImportError:
        console_formatter = logging.Formatter(
            "%(asctime)s [%(levelname)-8s] %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    import config  # imported here so logging is set before config side-effects
    log_file = config.LOGS_DIR / f"publisher_{datetime.utcnow().strftime('%Y%m%d')}.log"

    file_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(file_formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(console_formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    logging.info("Logging initialised. Log file: %s", log_file)


# ── CLI commands ────────────────────────────────────────────────────────────

def cmd_run() -> None:
    """Start the full scheduler loop."""
    from scheduler import Scheduler
    scheduler = Scheduler()
    try:
        scheduler.run_forever()
    except KeyboardInterrupt:
        logging.info("Shutting down scheduler...")
        scheduler.stop()


def cmd_once() -> None:
    """Generate one draft and send to Telegram (or print if Telegram not configured)."""
    import asyncio
    import config
    import database as db
    import content_generator as cg
    import image_generator as ig
    import telegram_bot as tgbot

    db.init_db()
    logging.info("Running single-cycle mode...")

    post = cg.generate_post_from_db()
    if not post:
        logging.error("Failed to generate post.")
        sys.exit(1)

    topic    = post["topic"]
    category = post.get("category", "Software Testing")

    image_path = None
    image_prompt = None
    if ig.should_generate_image():
        try:
            image_prompt = cg.generate_image_prompt(topic)
            image_path = ig.generate_image(topic, category, image_prompt)
        except Exception as exc:
            logging.warning("Image skipped: %s", exc)

    draft_id = db.save_draft(
        topic=topic,
        content=post["content"],
        hashtags=post["hashtags"],
        image_path=image_path,
        image_prompt=image_prompt,
        topic_id=post.get("topic_id"),
    )

    print("\n" + "=" * 60)
    print(f"DRAFT ID: {draft_id}")
    print(f"TOPIC:    {topic}")
    print(f"WORDS:    {post['word_count']}")
    print(f"IMAGE:    {image_path or 'None'}")
    print("=" * 60)
    print(post["full_text"])
    print("=" * 60 + "\n")

    if config.TELEGRAM_BOT_TOKEN:
        success = asyncio.run(
            tgbot.send_draft_for_approval(draft_id)
        )
        if success:
            logging.info("Draft sent to Telegram for approval.")
        else:
            logging.warning("Telegram delivery failed. Draft saved with id=%d.", draft_id)
    else:
        logging.info("Telegram not configured. Draft saved locally with id=%d.", draft_id)


def cmd_publish(draft_id: int) -> None:
    """Manually publish a specific draft."""
    import database as db
    import linkedin_poster as lp

    db.init_db()
    draft = db.get_draft(draft_id)
    if not draft:
        logging.error("Draft %d not found.", draft_id)
        sys.exit(1)

    logging.info("Publishing draft %d: %s", draft_id, draft["topic"])
    success = lp.publish_draft(draft)

    if success:
        db.update_draft_status(draft_id, "posted")
        db.save_published_post(
            draft_id=draft_id,
            topic=draft["topic"],
            content=draft["content"],
            image_path=draft.get("image_path"),
            mode="manual",
        )
        logging.info("✅ Draft %d published successfully.", draft_id)
    else:
        logging.error("❌ Failed to publish draft %d.", draft_id)
        sys.exit(1)


def cmd_list() -> None:
    """List recent drafts."""
    import database as db
    db.init_db()

    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT id, topic, status, created_at FROM drafts ORDER BY id DESC LIMIT 20"
        ).fetchall()

    if not rows:
        print("No drafts found.")
        return

    print(f"\n{'ID':>4}  {'STATUS':<12}  {'CREATED':<20}  TOPIC")
    print("-" * 80)
    for r in rows:
        print(f"{r['id']:>4}  {r['status']:<12}  {r['created_at'][:19]:<20}  {r['topic'][:50]}")
    print()


def cmd_status() -> None:
    """Show system status."""
    import config
    import database as db
    db.init_db()

    with db.get_connection() as conn:
        total_topics   = conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        used_topics    = conn.execute("SELECT COUNT(*) FROM topics WHERE used > 0").fetchone()[0]
        total_drafts   = conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0]
        pending_drafts = conn.execute("SELECT COUNT(*) FROM drafts WHERE status='pending'").fetchone()[0]
        published      = conn.execute("SELECT COUNT(*) FROM published_posts").fetchone()[0]
        errors         = conn.execute("SELECT COUNT(*) FROM error_logs").fetchone()[0]

    print("\n" + "=" * 50)
    print("  LinkedIn AI Publisher — System Status")
    print("=" * 50)
    print(f"  Mode:            {config.POSTING_MODE.upper()}")
    print(f"  Topics total:    {total_topics}")
    print(f"  Topics used:     {used_topics}")
    print(f"  Drafts total:    {total_drafts}")
    print(f"  Pending drafts:  {pending_drafts}")
    print(f"  Posts published: {published}")
    print(f"  Error log count: {errors}")
    print(f"  Database:        {config.DATABASE_PATH}")
    print("=" * 50 + "\n")


# ── Entry point ─────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="LinkedIn AI Auto Publisher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--once",    action="store_true", help="Generate one draft and exit")
    group.add_argument("--publish", type=int, metavar="DRAFT_ID", help="Publish a specific draft by ID")
    group.add_argument("--list",    action="store_true", help="List recent drafts")
    group.add_argument("--status",  action="store_true", help="Show system status")
    return parser.parse_args()


if __name__ == "__main__":
    setup_logging()
    args = parse_args()

    if args.once:
        cmd_once()
    elif args.publish:
        cmd_publish(args.publish)
    elif args.list:
        cmd_list()
    elif args.status:
        cmd_status()
    else:
        cmd_run()
