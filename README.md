# 🚀 LinkedIn AI Auto Publisher

An intelligent, production-ready system that automatically generates professional LinkedIn posts using **Google Gemini AI** and routes them through a **Telegram approval workflow** before publishing via **Playwright** automation.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🤖 AI Content | Gemini 1.5 Flash (free tier) |
| 📋 Topic Bank | 100+ curated topics across 9 categories |
| 🗄️ Database | SQLite (drafts, posts, topics, error logs) |
| 📬 Approval | Telegram bot with Approve / Regenerate / Skip |
| 🖼️ Images | 30% chance — Unsplash auto-download |
| 🌐 Automation | Playwright (Chromium) |
| ⏱️ Scheduler | Random 2–4 hour intervals |
| 📝 Logging | File + coloured console logs |
| 🔁 Retry | Tenacity-based automatic retries |
| 📸 Debug | Auto-screenshots on failures |

---

## 📁 Project Structure

```
linkedin_ai_publisher/
│
├── main.py               # Entry point & CLI
├── scheduler.py          # Main loop & orchestration
├── content_generator.py  # Gemini AI post generation
├── image_generator.py    # Unsplash image download
├── linkedin_poster.py    # Playwright LinkedIn automation
├── telegram_bot.py       # Telegram approval workflow
├── database.py           # SQLite data layer
├── config.py             # Typed config from .env
│
├── requirements.txt
├── .env.example
├── README.md
│
├── logs/                 # Daily log files + error screenshots
│   └── screenshots/
├── images/               # Downloaded post images
└── database/
    ├── linkedin_publisher.db
    └── linkedin_cookies.json   # Saved browser session
```

---

## 🚦 Workflow

```
Every 2–4 hours
     │
     ▼
[Generate Post]  ←  Gemini AI + 100+ topic bank
     │
     ▼
[Maybe Image]    ←  30% probability → Unsplash download
     │
     ▼
[Save Draft]     →  SQLite database
     │
     ├─── MANUAL MODE (default) ──────────────────────┐
     │         │                                       │
     │    [Telegram Bot]                               │
     │    ┌────┴────┐                                  │
     │  Approve  Regenerate  Skip                      │
     │    │                                            │
     │  [LinkedIn]  ←  Playwright automation           │
     │    │                                            │
     └────┴────────────────────────────────────────────┘
          │
     [Log Success / Error]
```

---

## ⚙️ Setup & Installation

### Prerequisites

- Python **3.11** or higher
- A **Google Gemini API key** (free at [ai.google.dev](https://ai.google.dev))
- A **LinkedIn account**
- A **Telegram bot** (optional, but highly recommended for manual mode)

---

### 1. Clone / Download the project

```bash
# If using git
git clone https://github.com/yourname/linkedin-ai-publisher.git
cd linkedin-ai-publisher

# Or just place the folder anywhere and cd into it
cd linkedin_ai_publisher
```

### 2. Create a virtual environment

**Windows:**
```cmd
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Install Playwright browsers

```bash
playwright install chromium
```

### 5. Configure environment

```bash
# Copy the example file
cp .env.example .env

# Open .env in your editor and fill in values
notepad .env          # Windows
nano .env             # Linux/macOS
```

**Minimum required settings in `.env`:**

```env
GEMINI_API_KEY=your_key_here
LINKEDIN_EMAIL=you@email.com
LINKEDIN_PASSWORD=yourpassword
```

**For full Telegram approval workflow:**

```env
TELEGRAM_BOT_TOKEN=123456:ABCdef...
TELEGRAM_CHAT_ID=your_chat_id
POSTING_MODE=manual
```

---

## 🤖 Getting a Telegram Bot Token

1. Open Telegram → search for **@BotFather**
2. Send `/newbot` and follow the steps
3. Copy the **HTTP API token**
4. To get your **Chat ID**: message **@userinfobot** or send a message and visit:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`

---

## ▶️ Running the Application

### Run the full scheduler (continuous):
```bash
python main.py
```

### Generate a single draft and send to Telegram:
```bash
python main.py --once
```

### Publish a specific draft by ID:
```bash
python main.py --publish 42
```

### List recent drafts:
```bash
python main.py --list
```

### Check system status:
```bash
python main.py --status
```

---

## 🪟 Running on Windows

**Option A — Run in a terminal window (simple):**
```cmd
cd C:\path\to\linkedin_ai_publisher
venv\Scripts\activate
python main.py
```
Keep the terminal window open.

**Option B — Windows Task Scheduler (runs on boot):**

1. Open Task Scheduler → Create Basic Task
2. Trigger: At system startup (or daily)
3. Action: Start a program
   - Program: `C:\path\to\linkedin_ai_publisher\venv\Scripts\python.exe`
   - Arguments: `main.py`
   - Start in: `C:\path\to\linkedin_ai_publisher`

**Option C — Run as a Windows Service with NSSM:**
```cmd
# Download NSSM from nssm.cc
nssm install LinkedInPublisher "C:\path\to\venv\Scripts\python.exe" "C:\path\to\main.py"
nssm start LinkedInPublisher
```

---

## 🌍 Running 24/7 on a Server (Linux VPS)

### Using systemd (recommended):

Create `/etc/systemd/system/linkedin-publisher.service`:

```ini
[Unit]
Description=LinkedIn AI Auto Publisher
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/linkedin_ai_publisher
ExecStart=/home/ubuntu/linkedin_ai_publisher/venv/bin/python main.py
Restart=always
RestartSec=30
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable linkedin-publisher
sudo systemctl start linkedin-publisher
sudo systemctl status linkedin-publisher

# View live logs
journalctl -u linkedin-publisher -f
```

### Using screen (quick alternative):
```bash
screen -S linkedin-publisher
python main.py
# Press Ctrl+A then D to detach
# Reattach: screen -r linkedin-publisher
```

### Using pm2:
```bash
npm install -g pm2
pm2 start "python main.py" --name linkedin-publisher
pm2 save
pm2 startup
```

---

## 🔧 Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *required* | Google Gemini API key |
| `LINKEDIN_EMAIL` | *required* | Your LinkedIn email |
| `LINKEDIN_PASSWORD` | *required* | Your LinkedIn password |
| `TELEGRAM_BOT_TOKEN` | optional | Telegram bot token |
| `TELEGRAM_CHAT_ID` | optional | Your Telegram chat ID |
| `POSTING_MODE` | `manual` | `manual` or `auto` |
| `SCHEDULE_MIN_HOURS` | `2` | Minimum wait between posts |
| `SCHEDULE_MAX_HOURS` | `4` | Maximum wait between posts |
| `IMAGE_PROBABILITY` | `0.3` | Chance of generating an image (0–1) |
| `HEADLESS` | `true` | Run browser in headless mode |
| `MAX_RETRIES` | `3` | Retry attempts on failure |
| `RETRY_DELAY_SECONDS` | `5` | Delay between retries |

---

## 📊 Topic Categories

| Category | Topics |
|---|---|
| Playwright | 10 topics |
| Selenium | 10 topics |
| Software Testing | 10 topics |
| QA Automation | 10 topics |
| Python | 10 topics |
| AI Tools | 10 topics |
| Software Development | 10 topics |
| SDET | 10 topics |
| DevOps Basics | 10 topics |
| Career Growth | 12 topics |

**Total: 102 built-in topics.** Add more in `database.py → TOPICS`.

---

## 📂 Logs & Debugging

- **Daily log file**: `logs/publisher_YYYYMMDD.log`
- **Error screenshots**: `logs/screenshots/`
- **Images**: `images/`
- **Database**: `database/linkedin_publisher.db` (open with DB Browser for SQLite)

---

## ⚠️ Important Notes

1. **LinkedIn ToS**: Use responsibly. High-frequency automation may trigger LinkedIn security checks. The 2–4 hour interval is intentionally conservative.
2. **Headless mode**: LinkedIn may occasionally require CAPTCHA solving. Set `HEADLESS=false` to debug.
3. **Cookie persistence**: After first login, session cookies are saved to avoid repeated logins.
4. **Rate limits**: Gemini free tier has generous limits (60 requests/minute). This app makes ~1 request per cycle.

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---|---|
| `Login timed out` | Set `HEADLESS=false`, check credentials, solve CAPTCHA manually |
| `Could not find Post button` | LinkedIn may have updated UI — check `logs/screenshots/` for clues |
| `Gemini API error` | Verify `GEMINI_API_KEY` is valid and not rate-limited |
| `Telegram not delivering` | Check `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` |
| `Image download failed` | Unsplash has occasional rate limits — posts continue without images |

---

## 📜 License

MIT — use freely, contribute back improvements!
