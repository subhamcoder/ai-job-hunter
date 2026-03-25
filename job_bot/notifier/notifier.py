"""
Notifier — Telegram (free) + Email via Gmail SMTP (free)
Sends job summaries, approval requests, and application results.
"""
import os
import json
import smtplib
import requests
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import quote
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GMAIL_USER = os.getenv("GMAIL_USER")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")


# ─── Telegram ────────────────────────────────────────────────────────────────

def send_telegram(message: str) -> bool:
    """Send a Telegram message (free)."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[Notifier] Telegram not configured. Skipping.")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }

    try:
        response = requests.post(url, json=payload, timeout=15)
        if response.status_code == 200:
            print(f"[Notifier] ✅ Telegram sent: {message[:60]}...")
            return True
        else:
            print(f"[Notifier] ⚠️ Telegram failed: {response.status_code} {response.text[:100]}")
            return False
    except Exception as e:
        print(f"[Notifier] Telegram error: {e}")
        return False


# ─── Email ───────────────────────────────────────────────────────────────────

def send_email(subject: str, html_body: str) -> bool:
    """Send an email via Gmail SMTP (free with app password)."""
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        print("[Notifier] Gmail not configured. Skipping.")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = GMAIL_USER
        msg["To"] = GMAIL_USER  # Send to yourself

        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_USER, GMAIL_USER, msg.as_string())

        print(f"[Notifier] ✅ Email sent: {subject}")
        return True
    except Exception as e:
        print(f"[Notifier] Email error: {e}")
        return False


# ─── Message Builders ────────────────────────────────────────────────────────

def send_telegram_with_keyboard(message: str, job_index: int) -> bool:
    """Send a Telegram message with Inline Keyboard for a specific job."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    
    # Create Inline Keyboard
    reply_markup = {
        "inline_keyboard": [
            [
                {"text": "✅ Apply", "callback_data": f"apply_{job_index}"},
                {"text": "❌ Skip", "callback_data": f"skip_{job_index}"}
            ]
        ]
    }

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown",
        "reply_markup": reply_markup
    }

    try:
        response = requests.post(url, json=payload, timeout=15)
        if response.status_code == 200:
            return True
        else:
            print(f"[Notifier] ⚠️ Telegram failed: {response.text}")
            return False
    except Exception as e:
        print(f"[Notifier] Telegram error: {e}")
        return False


def notify_shortlist(shortlisted: list[dict]) -> None:
    """Send shortlisted jobs to Telegram individually with approval buttons."""
    if not shortlisted:
        return

    # Send a header message
    send_telegram(f"🤖 *Job Bot Found {len(shortlisted)} Matching Jobs (≥80%)*")

    # Send each job individually with Inline Buttons (Fixes the 4096 character limit)
    for i, job in enumerate(shortlisted):
        text = (
            f"*{job.get('title', 'Unknown')}*\n"
            f"🏢 {job.get('company', '')}\n"
            f"📍 {job.get('location', '')}\n"
            f"📊 Match: *{job.get('match_score', 0)}%*\n\n"
            f"💡 _{job.get('match_reason', '')}_\n\n"
            f"🔗 [View Job]({job.get('url', '')})"
        )
        send_telegram_with_keyboard(text, i)
def format_results_telegram(log: list[dict]) -> str:
    """Format the application results into a Telegram-friendly markdown message."""
    if not log:
        return "🤖 *Application Cycle Finished*\n\nNo jobs were processed."
    
    success_count = sum(1 for entry in log if entry.get("status") == "success")
    failed_count = sum(1 for entry in log if entry.get("status", "").startswith("fail"))
    manual_count = sum(1 for entry in log if entry.get("status") == "manual")
    
    msg_parts = [
        "🤖 *Application Report*\n",
        f"✅ Applied: {success_count}",
        f"❌ Failed: {failed_count}",
        f"⚠️ Manual: {manual_count}\n",
        "_" + "-" * 20 + "_\n"
    ]
    
    for entry in log:
        title = entry.get("job_title", "Unknown Role")
        company = entry.get("company", "Unknown Company")
        status = entry.get("status", "unknown").upper()
        
        icon = "✅" if status == "SUCCESS" else "❌" if "FAIL" in status else "⚠️"
        msg_parts.append(f"{icon} *{company}* ({title})\n`{status}`")
        
    return "\n".join(msg_parts)


def notify_results(log: list[dict], shortlisted: list[dict]) -> None:
    """Send final application results via Telegram + Email."""
    telegram_msg = format_results_telegram(log)
    send_telegram(telegram_msg)

    email_html = format_results_email(log, shortlisted)
    send_email("🤖 Job Bot Daily Report", email_html)
