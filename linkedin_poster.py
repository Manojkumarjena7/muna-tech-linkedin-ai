"""
linkedin_poster.py — Playwright-based LinkedIn automation.

Handles:
  - Secure login (with cookie persistence to avoid repeated logins)
  - Publishing a text post
  - Uploading an image attachment
  - Screenshots on failure
  - Retry logic
"""

import logging
import time
import traceback
from pathlib import Path
from typing import Optional
from datetime import datetime

from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext, TimeoutError as PWTimeoutError
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type

import config
import database as db

logger = logging.getLogger(__name__)

COOKIES_FILE = Path(__file__).parent / "database" / "linkedin_cookies.json"
SCREENSHOT_DIR = config.LOGS_DIR / "screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


def _screenshot(page: Page, label: str) -> str:
    """Save a screenshot and return its path."""
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    path = SCREENSHOT_DIR / f"{label}_{ts}.png"
    try:
        page.screenshot(path=str(path), full_page=True)
        logger.info("Screenshot saved: %s", path.name)
    except Exception as exc:
        logger.warning("Could not save screenshot: %s", exc)
    return str(path)


class LinkedInPoster:
    """Manages a Playwright browser session for LinkedIn posting."""

    def __init__(self):
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def start(self) -> None:
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=config.HEADLESS,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        self._context = self._browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        # Load saved cookies if available
        if COOKIES_FILE.exists():
            try:
                import json
                cookies = json.loads(COOKIES_FILE.read_text())
                self._context.add_cookies(cookies)
                logger.info("Loaded %d saved cookies.", len(cookies))
            except Exception as exc:
                logger.warning("Could not load cookies: %s", exc)

        self._page = self._context.new_page()

    def stop(self) -> None:
        try:
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception as exc:
            logger.warning("Error during browser shutdown: %s", exc)

    def _save_cookies(self) -> None:
        import json
        cookies = self._context.cookies()
        COOKIES_FILE.write_text(json.dumps(cookies))
        logger.info("Session cookies saved.")

    # ── Login ──────────────────────────────────────────────────────────────

    def _is_logged_in(self) -> bool:
        """Check if the current session is already authenticated."""
        try:
            self._page.goto(config.LINKEDIN_FEED_URL, wait_until="domcontentloaded", timeout=15_000)
            return "feed" in self._page.url
        except Exception:
            return False

    def login(self) -> bool:
        """Log in to LinkedIn. Returns True on success."""
        logger.info("Checking LinkedIn session...")

        if self._is_logged_in():
            logger.info("Already logged in (cookies valid).")
            return True

        logger.info("Logging in to LinkedIn...")
        try:
            self._page.goto(config.LINKEDIN_LOGIN_URL, wait_until="domcontentloaded", timeout=20_000)
            self._page.fill("#username", config.LINKEDIN_EMAIL)
            self._page.fill("#password", config.LINKEDIN_PASSWORD)
            self._page.click('[data-litms-control-urn="login-submit"]')

            # Wait for redirect to feed
            self._page.wait_for_load_state("networkidle")
            time.sleep(5)
            logger.info("Logged in URL: %s", self._page.url)

            if "feed" not in self._page.url:
                    logger.error("Login failed. Current URL: %s", self._page.url)
                    _screenshot(self._page, "login_failed")
                    return False

            logger.info("Login successful.")
            self._save_cookies()
            return True

            logger.info("Login successful.")

            self._save_cookies()
            return True

        except PWTimeoutError:
            screenshot = _screenshot(self._page, "login_timeout")
            logger.error("Login timed out. Screenshot: %s", screenshot)
            db.log_error("linkedin_poster", "Login timed out", "TimeoutError", screenshot=screenshot)
            return False
        except Exception as exc:
            screenshot = _screenshot(self._page, "login_error")
            logger.exception("Login failed: %s", exc)
            db.log_error(
                "linkedin_poster",
                f"Login failed: {exc}",
                type(exc).__name__,
                traceback=traceback.format_exc(),
                screenshot=screenshot,
            )
            return False

    # ── Posting ────────────────────────────────────────────────────────────

    def _open_post_dialog(self) -> bool:
        """Navigate to feed and open the 'Start a post' dialog."""
        self._page.goto(config.LINKEDIN_FEED_URL, wait_until="domcontentloaded", timeout=20_000)
        time.sleep(2)
        logger.info("URL after goto: %s", self._page.url)

        # Click "Start a post" button (various selectors LinkedIn has used)
       # Click "Start a post" button
        selectors = [
            "button[aria-label*='Start a post']",
            "button.share-box-feed-entry__trigger",
            "button:has-text('Start a post')",
            "[role='button']:has-text('Start a post')",
            "div.share-box-feed-entry",
]
        for sel in selectors:
            try:
                self._page.click(sel, timeout=5_000)
                time.sleep(1.5)
                return True
            except Exception:
                continue

        logger.error("Could not find 'Start a post' button.")
        return False

    def _type_content(self, content: str) -> None:
        """Type post content into the editor."""
        editor_selectors = [
            ".ql-editor",
            "[data-placeholder='What do you want to talk about?']",
            ".share-creation-state__editor div[contenteditable='true']",
            "div[contenteditable='true']",
        ]
        for sel in editor_selectors:
            try:
                editor = self._page.wait_for_selector(sel, timeout=8_000)
                editor.click()
                time.sleep(0.5)
                # Type the content character by character for reliability
                self._page.keyboard.type(content, delay=10)
                logger.info("Post content typed (%d chars).", len(content))
                return
            except Exception:
                continue
        raise RuntimeError("Could not find LinkedIn post editor.")

    def _upload_image(self, image_path: str) -> bool:
        """Attach an image to the post."""
        try:
            # Click the photo/media button
            media_selectors = [
                "button[aria-label='Add a photo']",
                "button:has-text('Photo')",
                ".share-creation-state__toolbar button[aria-label*='photo' i]",
                "[data-control-name='share.attach_image']",
            ]
            clicked = False
            for sel in media_selectors:
                try:
                    self._page.click(sel, timeout=4_000)
                    clicked = True
                    break
                except Exception:
                    continue

            if not clicked:
                logger.warning("Could not find media upload button; skipping image.")
                return False

            time.sleep(1)

            # Use file chooser
            with self._page.expect_file_chooser() as fc_info:
                self._page.click(sel, timeout=3_000)
            file_chooser = fc_info.value
            file_chooser.set_files(image_path)
            time.sleep(3)   # wait for upload
            logger.info("Image uploaded: %s", image_path)
            return True

        except Exception as exc:
            logger.warning("Image upload failed: %s", exc)
            return False

    def _submit_post(self) -> bool:
        """Click the Post button to publish."""
        post_btn_selectors = [
            "button.share-actions__primary-action",
            "button[data-control-name='share.post']",
            "button:has-text('Post')",
            ".share-actions button.artdeco-button--primary",
        ]
        for sel in post_btn_selectors:
            try:
                self._page.click(sel, timeout=6_000)
                time.sleep(4)
                logger.info("Post submitted successfully.")
                return True
            except Exception:
                continue

        logger.error("Could not find Post submit button.")
        return False

    # ── Public interface ───────────────────────────────────────────────────

    @retry(
        stop=stop_after_attempt(config.MAX_RETRIES),
        wait=wait_fixed(config.RETRY_DELAY_SECONDS),
        reraise=True,
    )
    def publish(self, content: str, image_path: Optional[str] = None) -> bool:
        """
        Publish a post to LinkedIn.

        Args:
            content: Full post text (body + hashtags).
            image_path: Optional path to an image file.

        Returns:
            True on success, False otherwise.
        """
        logger.info("Current URL before posting: %s", self._page.url)

        page = self._page
        try:
            if not self._open_post_dialog():
                screenshot = _screenshot(page, "dialog_failed")
                raise RuntimeError("Failed to open post dialog.")

            if image_path and Path(image_path).exists():
                self._upload_image(image_path)
                time.sleep(1)

            self._type_content(content)
            time.sleep(1)

            if not self._submit_post():
                screenshot = _screenshot(page, "submit_failed")
                raise RuntimeError("Failed to submit post.")

            return True

        except Exception as exc:
            screenshot = _screenshot(page, "publish_error")
            logger.exception("Publish failed: %s", exc)
            db.log_error(
                "linkedin_poster",
                f"Publish failed: {exc}",
                type(exc).__name__,
                traceback=traceback.format_exc(),
                screenshot=screenshot,
            )
            raise   # let tenacity retry


def publish_draft(draft: dict) -> bool:
    """
    High-level helper: spin up a browser, log in, and publish the draft.

    Args:
        draft: Dict from database.get_draft()

    Returns:
        True on success.
    """
    poster = LinkedInPoster()
    try:
        poster.start()
        if not poster.login():
            return False

        full_text = draft["content"] + "\n\n" + " ".join(draft.get("hashtags", []))
        image_path = draft.get("image_path")

        success = poster.publish(full_text.strip(), image_path=image_path)
        return success

    finally:
        poster.stop()
