"""
content_generator.py — AI-powered LinkedIn post generation via Gemini API.
"""

import logging
import re
import time
from typing import Optional

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

import config
import database as db

logger = logging.getLogger(__name__)

# Configure Gemini
genai.configure(api_key=config.GEMINI_API_KEY)
_model = genai.GenerativeModel("gemini-2.5-flash")  # free-tier model


# ── Prompt templates ────────────────────────────────────────────────────────

SYSTEM_CONTEXT = """You are a Senior SDET / QA Automation Engineer with 10+ years of experience.
You write LinkedIn posts that are:
- Professional yet conversational and engaging
- Between {min_words} and {max_words} words (body text only, excluding hashtags)
- Packed with real insight, not fluff
- Written in first-person with occasional storytelling
- Ending with a question or call-to-action to boost engagement
- Followed by 8-12 relevant hashtags on a new line

Format your response EXACTLY like this:
[POST CONTENT HERE]

#hashtag1 #hashtag2 #hashtag3 ...
"""

POST_PROMPT_TEMPLATE = """Write a LinkedIn post about: "{topic}"

Category: {category}

Guidelines:
- Use emojis sparingly (2-4 max) to make it visually appealing
- Include a concrete tip, insight, or real-world example
- Mention specific tools/technologies where relevant
- End with an engaging question to drive comments
- Add 8-12 relevant hashtags at the end (on a separate line)
- Body must be {min_words}–{max_words} words (not counting hashtags)
- Do NOT use any markdown headers or bullet formatting — write flowing paragraphs

Return only the post text and hashtags. No preamble, no explanation.
"""

IMAGE_PROMPT_TEMPLATE = """Generate a concise DALL-E / Stable Diffusion image prompt (max 60 words) for a LinkedIn post about:
Topic: {topic}

The image should be:
- Professional and suitable for LinkedIn
- Illustrating a concept related to software testing / automation / coding
- Clean, modern aesthetic with a tech feel
- No text in the image
- Photorealistic or flat-vector illustration style

Return ONLY the image generation prompt. No explanation.
"""


# ── Core generation functions ───────────────────────────────────────────────

@retry(
    stop=stop_after_attempt(config.MAX_RETRIES),
    wait=wait_exponential(multiplier=1, min=config.RETRY_DELAY_SECONDS, max=30),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def _call_gemini(prompt: str) -> str:
    """Raw Gemini API call with retry logic."""
    response = _model.generate_content(prompt)
    return response.text.strip()


def _parse_post(raw: str) -> tuple[str, list[str]]:
    """Split raw Gemini output into (body, hashtags)."""
    lines = raw.strip().splitlines()

    hashtag_lines: list[str] = []
    body_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        # A line is considered hashtags if it starts with # and has mostly hashtag tokens
        tokens = stripped.split()
        if tokens and all(t.startswith("#") for t in tokens):
            hashtag_lines.extend(tokens)
        else:
            body_lines.append(line)

    body = "\n".join(body_lines).strip()

    # Also extract inline hashtags from body (sometimes Gemini mixes them)
    inline_tags = re.findall(r"#\w+", body)
    if inline_tags:
        # Remove inline hashtags from body
        body = re.sub(r"#\w+", "", body).strip()
        hashtag_lines.extend(inline_tags)

    # Deduplicate while preserving order
    seen: set[str] = set()
    hashtags: list[str] = []
    for tag in hashtag_lines:
        tag_lower = tag.lower()
        if tag_lower not in seen:
            seen.add(tag_lower)
            hashtags.append(tag)

    return body, hashtags[:12]   # cap at 12 hashtags


def generate_post(topic: str, category: str = "Software Testing") -> dict:
    """
    Generate a LinkedIn post for the given topic.

    Returns:
        {
            "topic": str,
            "category": str,
            "content": str,
            "hashtags": list[str],
            "full_text": str,    # content + hashtags (ready to paste)
            "word_count": int,
        }
    """
    logger.info("Generating post for topic: %s", topic)

    prompt = POST_PROMPT_TEMPLATE.format(
        topic=topic,
        category=category,
        min_words=config.POST_MIN_WORDS,
        max_words=config.POST_MAX_WORDS,
    )

    system = SYSTEM_CONTEXT.format(
        min_words=config.POST_MIN_WORDS,
        max_words=config.POST_MAX_WORDS,
    )

    raw = _call_gemini(f"{system}\n\n{prompt}")
    body, hashtags = _parse_post(raw)

    word_count = len(body.split())
    logger.info("Post generated: %d words, %d hashtags.", word_count, len(hashtags))

    hashtag_line = " ".join(hashtags)
    full_text = f"{body}\n\n{hashtag_line}".strip()

    return {
        "topic": topic,
        "category": category,
        "content": body,
        "hashtags": hashtags,
        "full_text": full_text,
        "word_count": word_count,
    }


def generate_image_prompt(topic: str) -> str:
    """Generate an image prompt for the given topic."""
    logger.info("Generating image prompt for: %s", topic)
    prompt = IMAGE_PROMPT_TEMPLATE.format(topic=topic)
    image_prompt = _call_gemini(prompt)
    logger.info("Image prompt: %s", image_prompt[:80])
    return image_prompt


def generate_post_from_db() -> Optional[dict]:
    """
    Pick a random unused topic from the DB, generate a post, and save the draft.

    Returns the draft dict with database id included, or None on failure.
    """
    topic_row = db.get_random_unused_topic()
    if not topic_row:
        logger.error("No topics available in the database!")
        return None

    topic = topic_row["topic"]
    category = topic_row.get("category", "Software Testing")
    topic_id = topic_row["id"]

    try:
        post = generate_post(topic, category)
        db.mark_topic_used(topic_id)
        return {**post, "topic_id": topic_id}
    except Exception as exc:
        logger.exception("Failed to generate post for topic '%s': %s", topic, exc)
        db.log_error(
            module="content_generator",
            message=f"Post generation failed for topic: {topic}",
            error_type=type(exc).__name__,
            traceback=str(exc),
        )
        return None
