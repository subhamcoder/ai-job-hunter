import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    print("❌ TELEGRAM_BOT_TOKEN not found in .env")
    exit(1)

print("=" * 50)
print("📡 WAITING FOR YOUR MESSAGE ON TELEGRAM...")
print("Please send any message (like 'Hello') to your bot on Telegram.")
print("=" * 50)

url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"

while True:
    try:
        response = requests.get(url).json()
        if response.get("ok") and response.get("result"):
            # Get the most recent message
            last_message = response["result"][-1]
            if "message" in last_message:
                chat_id = last_message["message"]["chat"]["id"]
                first_name = last_message["message"]["chat"].get("first_name", "User")
                print(f"\n✅ Success! Received message from {first_name}.")
                print(f"👉 Your TELEGRAM_CHAT_ID is: {chat_id}")
                print("\nPlease add this ID to your .env file as TELEGRAM_CHAT_ID.")
                break
    except Exception as e:
        print(f"Error checking updates: {e}")
    
    time.sleep(2)
