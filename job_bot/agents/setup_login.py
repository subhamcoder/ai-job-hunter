"""
One-Time Browser Login Setup
Run this script manually ONCE. It opens a visible Chrome browser.
Log into your Naukri and LinkedIn accounts, then close the browser.
Your session cookies will be saved so the background auto-applier can use them!
"""
import os
import asyncio
from playwright.async_api import async_playwright

async def run_setup():
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome_path):
        chrome_path = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"

    # Ensure profile is always saved to the root 'job_bot/data/' folder
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    profile_dir = os.path.join(BASE_DIR, "data", "chrome_profile")
    os.makedirs(profile_dir, exist_ok=True)
    
    print("=" * 50)
    print("🚀 ONE-TIME LOGIN SETUP")
    print("=" * 50)
    print(f"Launching Chrome using profile directory: {profile_dir}")
    print("\n1. A browser window will open.")
    print("2. Please log into Naukri and LinkedIn.")
    print("3. Check 'Remember Me' if the option is available.")
    print("4. Close the browser window when you are done.")
    print("=" * 50)

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            executable_path=chrome_path,
            headless=False,
            # Normal visible window position for setup
            args=['--disable-blink-features=AutomationControlled']
        )
        
        page = context.pages[0]
        # Open both tabs for convenience
        await page.goto("https://www.naukri.com/nlogin/login")
        await page.wait_for_timeout(2000)
        
        page2 = await context.new_page()
        await page2.goto("https://www.linkedin.com/login")
        
        # Wait indefinitely until the user manually closes the context
        try:
            while context.pages:
                await asyncio.sleep(1)
        except Exception:
            pass

    print("\n✅ Setup complete! The Auto-Applier can now run invisibly via n8n.")

if __name__ == "__main__":
    asyncio.run(run_setup())
