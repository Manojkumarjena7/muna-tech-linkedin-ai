"""
image_generator.py — Generates placeholder / AI images for LinkedIn posts.

For image generation we use a two-step approach:
  1. Generate an image PROMPT via Gemini (in content_generator.py)
  2. Download a relevant placeholder image from Unsplash (free, no key needed)
     OR optionally integrate a real image-generation API (Stability AI / Replicate).

The module returns the local path of the saved image.
"""

import logging
import random
import time
from pathlib import Path
from typing import Optional
from datetime import datetime

import httpx

import config
import database as db

logger = logging.getLogger(__name__)

# Unsplash source endpoint (free, no API key required)
# We use relevant search terms derived from the topic category
UNSPLASH_URL = "https://source.unsplash.com/1200x630/?{query}"

CATEGORY_QUERIES: dict[str, str] = {
    "Playwright":        "automation,coding,browser",
    "Selenium":          "automation,software,testing",
    "Software Testing":  "quality,technology,testing",
    "QA Automation":     "automation,robot,code",
    "Python":            "python,programming,snake",
    "AI Tools":          "artificial+intelligence,technology,future",
    "Software Development": "software,developer,workspace",
    "SDET":              "engineer,technology,code",
    "DevOps Basics":     "devops,server,cloud",
    "Career Growth":     "career,growth,success",
}

DEFAULT_QUERY = "technology,coding,software"


def _build_filename(topic: str) -> Path:
    """Create a unique filename for the image."""
    safe = "".join(c if c.isalnum() else "_" for c in topic[:40])
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    return config.IMAGES_DIR / f"{safe}_{ts}.jpg"


def _download_unsplash(query: str, dest: Path) -> bool:
    """Download a random Unsplash image matching the query."""
    url = UNSPLASH_URL.format(query=query)
    try:
        with httpx.Client(follow_redirects=True, timeout=30) as client:
            resp = client.get(url)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
            logger.info("Image downloaded: %s (%d bytes)", dest.name, len(resp.content))
            return True
    except Exception as exc:
        logger.warning("Unsplash download failed: %s", exc)
        return False


def generate_image(topic: str, category: str, image_prompt: Optional[str] = None) -> Optional[str]:
    """
    Download/generate an image for the given topic.

    Returns the local file path (str) or None if generation failed.
    """
    query = CATEGORY_QUERIES.get(category, DEFAULT_QUERY)

    # Append topic keywords to make query more specific
    topic_keywords = "+".join(topic.lower().split()[:3])
    full_query = f"{query},{topic_keywords}"

    dest = _build_filename(topic)

    logger.info("Generating image for topic='%s', category='%s'", topic, category)

    success = _download_unsplash(full_query, dest)
    if not success:
        # fallback with generic query
        success = _download_unsplash(DEFAULT_QUERY, dest)

    if success and dest.exists():
        return str(dest)

    logger.warning("Image generation failed for topic: %s", topic)
    db.log_error(
        module="image_generator",
        message=f"Failed to download image for topic: {topic}",
        error_type="ImageDownloadError",
    )
    return None


def should_generate_image() -> bool:
    """Return True with the configured probability."""
    return random.random() < config.IMAGE_PROBABILITY
