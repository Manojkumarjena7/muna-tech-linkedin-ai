"""
database.py — SQLite data layer
Handles all persistence: topics, drafts, published posts, error logs.
"""

import sqlite3
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import config

logger = logging.getLogger(__name__)


# ── Connection helper ───────────────────────────────────────────────────────

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(config.DATABASE_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")   # safer concurrent access
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


# ── Schema ──────────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    topic       TEXT NOT NULL UNIQUE,
    category    TEXT,
    used        INTEGER NOT NULL DEFAULT 0,
    last_used   TEXT
);

CREATE TABLE IF NOT EXISTS drafts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id        INTEGER REFERENCES topics(id),
    topic           TEXT NOT NULL,
    content         TEXT NOT NULL,
    hashtags        TEXT,                  -- JSON array
    image_path      TEXT,
    image_prompt    TEXT,
    status          TEXT NOT NULL DEFAULT 'pending',
                                           -- pending | approved | rejected | posted | skipped
    telegram_msg_id TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS published_posts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id    INTEGER REFERENCES drafts(id),
    topic       TEXT NOT NULL,
    content     TEXT NOT NULL,
    image_path  TEXT,
    published_at TEXT NOT NULL,
    mode        TEXT NOT NULL DEFAULT 'manual'  -- manual | auto
);

CREATE TABLE IF NOT EXISTS error_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    module      TEXT NOT NULL,
    error_type  TEXT,
    message     TEXT NOT NULL,
    traceback   TEXT,
    screenshot  TEXT,
    created_at  TEXT NOT NULL
);
"""


def init_db() -> None:
    """Create all tables and seed topics if first run."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        conn.commit()
    _seed_topics()
    logger.info("Database initialised at %s", config.DATABASE_PATH)


# ── Topic operations ────────────────────────────────────────────────────────

TOPICS: list[tuple[str, str]] = [
    # (topic, category)
    ("How to write robust Page Object Models in Playwright", "Playwright"),
    ("Playwright vs Selenium: Which should you choose in 2025?", "Playwright"),
    ("Setting up Playwright with pytest: A beginner guide", "Playwright"),
    ("Playwright auto-wait vs explicit waits explained", "Playwright"),
    ("How to handle iframes in Playwright", "Playwright"),
    ("Playwright network interception for API mocking", "Playwright"),
    ("Visual regression testing with Playwright", "Playwright"),
    ("Playwright tracing and debugging tips", "Playwright"),
    ("Running Playwright tests in parallel", "Playwright"),
    ("Playwright mobile emulation and device testing", "Playwright"),

    ("Selenium 4 new features you should know", "Selenium"),
    ("How to use Selenium Grid for distributed testing", "Selenium"),
    ("Selenium with Python: Best practices in 2025", "Selenium"),
    ("Handling dynamic elements in Selenium", "Selenium"),
    ("Selenium vs Cypress: Pros and cons", "Selenium"),
    ("How to take screenshots in Selenium for debugging", "Selenium"),
    ("Selenium Page Factory pattern explained", "Selenium"),
    ("Using Selenium with Docker for CI/CD", "Selenium"),
    ("Data-driven testing with Selenium and pytest", "Selenium"),
    ("Cross-browser testing strategies with Selenium", "Selenium"),

    ("Why every developer should learn software testing", "Software Testing"),
    ("Shift-left testing: What it means and why it matters", "Software Testing"),
    ("The testing pyramid: Unit vs Integration vs E2E", "Software Testing"),
    ("How to write good bug reports", "Software Testing"),
    ("Exploratory testing techniques every QA should know", "Software Testing"),
    ("Performance testing basics with Locust", "Software Testing"),
    ("Security testing essentials for QA engineers", "Software Testing"),
    ("API testing with pytest and requests library", "Software Testing"),
    ("Contract testing with Pact: An introduction", "Software Testing"),
    ("How to measure test coverage meaningfully", "Software Testing"),

    ("QA automation roadmap for 2025", "QA Automation"),
    ("Building a CI/CD pipeline for your test suite", "QA Automation"),
    ("How to choose the right automation framework", "QA Automation"),
    ("Test data management strategies in automation", "QA Automation"),
    ("Flaky tests: Root causes and how to fix them", "QA Automation"),
    ("BDD with Behave in Python: Practical guide", "QA Automation"),
    ("Automating REST APIs with Python requests", "QA Automation"),
    ("How to automate mobile apps with Appium", "QA Automation"),
    ("Reporting in test automation: Allure vs pytest-html", "QA Automation"),
    ("Integrating automation tests with Jira", "QA Automation"),

    ("Python virtual environments: venv vs conda vs poetry", "Python"),
    ("Python type hints: Why and how to use them", "Python"),
    ("Writing clean Python code with dataclasses", "Python"),
    ("Python logging best practices for automation", "Python"),
    ("Using Python generators for memory-efficient testing", "Python"),
    ("Python concurrency: Threading vs asyncio", "Python"),
    ("How to package and distribute a Python tool", "Python"),
    ("Python decorators you should know as a tester", "Python"),
    ("Writing custom pytest plugins", "Python"),
    ("Python f-strings and formatting tips", "Python"),

    ("How AI is changing the QA landscape", "AI Tools"),
    ("Using GitHub Copilot to write test cases faster", "AI Tools"),
    ("AI-powered test generation: Pros and cons", "AI Tools"),
    ("How to use ChatGPT for exploratory testing ideas", "AI Tools"),
    ("AI tools for test data generation", "AI Tools"),
    ("Gemini vs ChatGPT for developer productivity", "AI Tools"),
    ("Self-healing test automation: Is it ready?", "AI Tools"),
    ("AI code review tools for QA engineers", "AI Tools"),
    ("Using AI to analyse test failures", "AI Tools"),
    ("Prompt engineering for QA professionals", "AI Tools"),

    ("Git branching strategies for QA teams", "Software Development"),
    ("Code review best practices for testers", "Software Development"),
    ("Understanding microservices from a QA perspective", "Software Development"),
    ("REST vs GraphQL: Testing differences explained", "Software Development"),
    ("Agile ceremonies every SDET should master", "Software Development"),
    ("Clean code principles for test automation", "Software Development"),
    ("Design patterns useful in test automation", "Software Development"),
    ("How to read and understand application logs", "Software Development"),
    ("Database testing basics every QA should know", "Software Development"),
    ("Understanding Docker for QA engineers", "Software Development"),

    ("SDET career path: From manual QA to automation", "SDET"),
    ("Skills every SDET needs in 2025", "SDET"),
    ("How to prepare for an SDET interview", "SDET"),
    ("SDET salary trends and negotiation tips", "SDET"),
    ("Building your SDET portfolio on GitHub", "SDET"),
    ("Transitioning from developer to SDET", "SDET"),
    ("SDET vs QA Engineer: Key differences", "SDET"),
    ("How to grow from SDET to Tech Lead", "SDET"),
    ("Open-source contributions for SDET career growth", "SDET"),
    ("Certifications worth getting as an SDET", "SDET"),

    ("CI/CD basics every QA engineer must know", "DevOps Basics"),
    ("Introduction to GitHub Actions for testers", "DevOps Basics"),
    ("Jenkins pipeline setup for automated tests", "DevOps Basics"),
    ("Docker basics: Build, run, test", "DevOps Basics"),
    ("Kubernetes concepts a QA should understand", "DevOps Basics"),
    ("How to set up test environments with Docker Compose", "DevOps Basics"),
    ("Infrastructure as Code concepts for QA", "DevOps Basics"),
    ("Monitoring and observability for testers", "DevOps Basics"),
    ("Secrets management in CI/CD pipelines", "DevOps Basics"),
    ("How to trigger tests automatically on pull requests", "DevOps Basics"),

    ("How to build a personal brand as a QA engineer", "Career Growth"),
    ("LinkedIn tips for software testers", "Career Growth"),
    ("Writing technical blog posts as a QA professional", "Career Growth"),
    ("Public speaking for introverted engineers", "Career Growth"),
    ("Mentoring junior testers: Lessons learned", "Career Growth"),
    ("Setting learning goals as a software tester", "Career Growth"),
    ("How to negotiate a raise as a QA engineer", "Career Growth"),
    ("Remote work tips for automation engineers", "Career Growth"),
    ("How to handle imposter syndrome in tech", "Career Growth"),
    ("Building a side project as a QA engineer", "Career Growth"),
    ("Top YouTube channels for QA professionals", "Career Growth"),
    ("Books every software tester should read", "Career Growth"),
]


def _seed_topics() -> None:
    """Insert default topics if table is empty."""
    with get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT OR IGNORE INTO topics (topic, category) VALUES (?, ?)",
                TOPICS,
            )
            conn.commit()
            logger.info("Seeded %d topics into database.", len(TOPICS))


def get_random_unused_topic() -> Optional[dict]:
    """Return a random topic that hasn't been used recently (last 20 posts)."""
    with get_connection() as conn:
        # Get topics used in the last 20 published posts to avoid repetition
        recent = conn.execute(
            "SELECT topic FROM published_posts ORDER BY id DESC LIMIT 20"
        ).fetchall()
        recent_topics = {r["topic"] for r in recent}

        # Pick random from unused
        rows = conn.execute(
            "SELECT * FROM topics ORDER BY RANDOM() LIMIT 50"
        ).fetchall()

        for row in rows:
            if row["topic"] not in recent_topics:
                return dict(row)

        # If all topics exhausted, pick least-recently-used
        row = conn.execute(
            "SELECT * FROM topics ORDER BY last_used ASC NULLS FIRST LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def mark_topic_used(topic_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE topics SET used = used + 1, last_used = ? WHERE id = ?",
            (datetime.utcnow().isoformat(), topic_id),
        )
        conn.commit()


# ── Draft operations ────────────────────────────────────────────────────────

def save_draft(
    topic: str,
    content: str,
    hashtags: list[str],
    image_path: Optional[str] = None,
    image_prompt: Optional[str] = None,
    topic_id: Optional[int] = None,
) -> int:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO drafts
               (topic_id, topic, content, hashtags, image_path, image_prompt, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
            (topic_id, topic, content, json.dumps(hashtags), image_path, image_prompt, now, now),
        )
        conn.commit()
        draft_id = cur.lastrowid
        logger.info("Draft saved (id=%d) for topic: %s", draft_id, topic)
        return draft_id


def update_draft_status(draft_id: int, status: str, telegram_msg_id: Optional[str] = None) -> None:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            "UPDATE drafts SET status = ?, updated_at = ?, telegram_msg_id = COALESCE(?, telegram_msg_id) WHERE id = ?",
            (status, now, telegram_msg_id, draft_id),
        )
        conn.commit()


def get_draft(draft_id: int) -> Optional[dict]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if row:
            d = dict(row)
            d["hashtags"] = json.loads(d["hashtags"] or "[]")
            return d
        return None


def get_pending_drafts() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM drafts WHERE status = 'pending' ORDER BY created_at DESC"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["hashtags"] = json.loads(d["hashtags"] or "[]")
            result.append(d)
        return result


# ── Published post operations ───────────────────────────────────────────────

def save_published_post(draft_id: int, topic: str, content: str, image_path: Optional[str], mode: str) -> int:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO published_posts (draft_id, topic, content, image_path, published_at, mode)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (draft_id, topic, content, image_path, now, mode),
        )
        conn.commit()
        logger.info("Published post recorded (id=%d).", cur.lastrowid)
        return cur.lastrowid


def get_recent_published(limit: int = 10) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM published_posts ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ── Error log operations ────────────────────────────────────────────────────

def log_error(
    module: str,
    message: str,
    error_type: Optional[str] = None,
    traceback: Optional[str] = None,
    screenshot: Optional[str] = None,
) -> None:
    now = datetime.utcnow().isoformat()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO error_logs (module, error_type, message, traceback, screenshot, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (module, error_type, message, traceback, screenshot, now),
            )
            conn.commit()
    except Exception as e:
        logger.error("Failed to log error to database: %s", e)
