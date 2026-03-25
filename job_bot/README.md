# AI Auto Job Hunter Bot (V1)
> Automatically scrapes jobs from Naukri and LinkedIn, scores them against your resume (≥80%), and auto-applies to them. Uses a 100% Free Stack running locally.

## 🛠️ The Framework Stack
| Framework | Purpose | Cost |
| --- | --- | --- |
| **n8n** | Visual Orchestration & Cron Scheduling | Free (Local execution) |
| **Crawl4AI** | Asynchronous, AI-native structured web scraping (LinkedIn) | Free |
| **Playwright** | Native Chrome automation to bypass **Akamai Bot Manager** (Naukri) | Free |
| **CrewAI** | Multi-agent orchestration to score jobs against your resume | Free |
| **Google Gemini API** | LLM Brain & Embeddings (`gemini-1.5-flash` / `gemini-embedding-001`) | Free Tier |
| **Telegram API** | Sending daily Human-in-the-Loop approval digests | Free |

---

## 📂 Architecture: What each file does
- **`workflow.json`**: The n8n automation blueprint. Imports into n8n to connect all Python scripts sequentially.
- **`main.py` & `run.py`**: The FastAPI server. Currently used for debugging or triggering endpoints manually.
- **`scraper/naukri_scraper.py`**: A complex Playwright script that mounts your real off-screen Chrome profile to bypass enterprise Anti-Bot walls.
- **`scraper/linkedin_scraper.py`**: Uses Crawl4AI to parse LinkedIn searches directly into structured JSON.
- **`agents/tools/resume_parser.py`**: Extracts skills, titles, and target locations from your local `data/resume.pdf` to generate dynamic search queries.
- **`agents/tools/embedding_tool.py`**: Calls the Gemini Embeddings API to compare Job text semantics directly against your Resume text semantics. 
- **`agents/matching_crew.py`**: The CrewAI orchestrator that delegates the scoring jobs, merging Semantic vectors (70% weight) with exact Keyword overlap (30% weight) to filter for ≥80% matches only.
- **`agents/applier_agent.py`**: The unseen Auto-Applier. Reuses the Playwright persistent session to click "Apply" on matching jobs without triggering login pages.
- **`notifier/notifier.py`**: Converts the JSON logs into beautiful Markdown text and hits the Telegram API to alert you on your phone.

---

## 🚀 Setup Instructions

### 1. Install Dependencies
```bash
# Clone the repository
git clone <repository_url>
cd job_bot

# Install requirements (Requires Python 3.10+)
pip install -r requirements.txt
```

### 2. Configure Telegram (The Bot Token)
To receive daily job digests directly on your phone:
1. Open the Telegram app and search for **`@BotFather`**.
2. Send the message `/newbot` and give it a name and username (e.g., `MyJobBot`).
3. BotFather will reply with an HTTP API Token (Looks like `123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`).
4. Rename `.env.example` to `.env`.
5. Paste that token next to `TELEGRAM_BOT_TOKEN=` in your `.env`.
6. Start a chat with your new bot and say "Hello".
7. Run `python agents/get_telegram_id.py` terminal. It will detect your message and print your `TELEGRAM_CHAT_ID`. Put this in your `.env`.

### 3. Add Your Credentials
Inside `.env`, ensure the following are filled out:
- `GEMINI_API_KEY`: Get this for free from [Google AI Studio](https://aistudio.google.com/).
- `GMAIL_USER` / `GMAIL_APP_PASSWORD` (Optional - only if you want Email summaries).

### 4. Setup Local Chrome Sessions (Run Once)
The bot needs to steal your session cookies so it doesn't get blocked by Naukri logins or LinkedIn 2FA.
```bash
python agents/setup_login.py
```
A browser will open. Log into all your job boards. Check "Remember Me". Close the browser. You never have to do this again.

### 5. Add Your Resume
Place your actual PDF resume in the `data/` folder and name it `resume.pdf`. The AI will read this to generate your search queries automatically!

---

## ⚡ Running the Bot (V3 HyperAPI Architecture)

Because this bot requires webhooks to read interactive buttons from Telegram, you must run it across 3 separate terminal spaces:

### Terminal 1: The FastAPI Orchestrator
This runs all the internal Python scripts securely so n8n doesn't get blocked by Windows permissions.
```bash
python run.py
```

### Terminal 2: The Cloudflare Webhook Tunnel
Telegram demands a strict `HTTPS` address. Cloudflare provides this instantly for localhost:5678.
```powershell
Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile "cloudflared.exe"
.\cloudflared.exe tunnel --url http://127.0.0.1:5678
```
*(Copy the `https://[random-words].trycloudflare.com` URL it prints inside the large ASCII box on your screen!)*

### Terminal 3: The n8n Automations Engine
Pass the Cloudflare URL you just copied into n8n as its primary Webhook URL, then start the engine!
```powershell
$env:WEBHOOK_URL="https://[YOUR_CLOUDFLARE_URL].trycloudflare.com"; npx --yes n8n
```

### Finalization:
1. Open `http://localhost:5678` in your browser.
2. Click **Workflow -> Import from File**, and select `workflow.json`. 
3. Double-click the Telegram node in the bottom left, add your Bot Credential, and hit **Execute Workflow** (or toggle it to Active in the top right).

The bot will autonomously wake up every morning at 9:00 AM, discover jobs, rate them against your resume (≥80%), and send interactive `[ ✅ Apply ]` cards directly to your Telegram chat. Tapping the button silently deploys Chrome in the background to apply to the job!
