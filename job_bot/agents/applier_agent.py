"""
Job Auto-Applier (Phase 2)
Navigates to shortlisted jobs and auto-applies where possible.
Uses a persistent Chrome profile so you only need to log in once.
Runs off-screen to avoid interrupting your workflow.
"""
import os
import asyncio
from playwright.async_api import async_playwright

async def auto_apply_to_jobs(jobs: list[dict]):
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome_path):
        chrome_path = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"

    # Ensure profile is always loaded from the root 'job_bot/data/' folder
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    profile_dir = os.path.join(BASE_DIR, "data", "chrome_profile")
    os.makedirs(profile_dir, exist_ok=True)
    
    print(f"[AutoApplier] Launching Chrome (Profile: {profile_dir})")

    async with async_playwright() as p:
        # Launch persistent context off-screen
        context = await p.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            executable_path=chrome_path,
            headless=False,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--window-position=-32000,-32000' # Runs completely off-screen
            ],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        
        page = context.pages[0]
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined}); window.chrome = { runtime: {} };")
        
        for job in jobs:
            if job.get("status") == "applied":
                continue
                
            url = job.get("url")
            source = job.get("source", "unknown")
            print(f"[AutoApplier] Attempting to apply to {source.title()} job: {job.get('title')}...")
            
            try:
                await page.goto(url, wait_until="domcontentloaded")
                await page.wait_for_timeout(4000)
                
                # Check for login requirement
                title = await page.title()
                if "Login" in title or "Sign In" in title:
                    print(f"  ❌ Failed: You need to log into {source.title()} first.")
                    print(f"     -> Run 'python agents/setup_login.py' once to log in manually.")
                    break # Stop applying if session expired
                
                # Simple Naukri Application Logic
                if source == "naukri":
                    # Click apply if it exists
                    apply_btn = page.locator("button.apply-message, button:has-text('Apply')").first
                    if await apply_btn.count() > 0:
                        await apply_btn.click()
                        await page.wait_for_timeout(2000)
                        
                        # Handle basic chat/bot forms by trying to click "Continue" or "Submit" if they pop up
                        submit_btn = page.locator("button:has-text('Submit'), button:has-text('Continue')").first
                        if await submit_btn.count() > 0:
                            await submit_btn.click()
                            
                        print(f"  ✅ Triggered Apply for {job['title']}")
                    else:
                        print(f"  ⚠️ No standard 'Apply' button found or already applied.")
                
                # Simple LinkedIn Easy Apply Logic
                elif source == "linkedin":
                    easy_apply = page.locator("button:has-text('Easy Apply')").first
                    if await easy_apply.count() > 0:
                        await easy_apply.click()
                        await page.wait_for_timeout(1000)
                        # Normally would need form handling here, but this is Phase 2 skeleton
                        print(f"  ✅ Clicked Easy Apply for {job['title']}")
                    else:
                        print(f"  ⚠️ Not an Easy Apply job or already applied.")
            
            except Exception as e:
                print(f"  ❌ Error applying: {e}")
                
        await context.close()

if __name__ == "__main__":
    import sqlite3
    try:
        conn = sqlite3.connect('data/jobs.db')
        c = conn.cursor()
        c.execute("SELECT url FROM seen_jobs WHERE source='naukri' LIMIT 1")
        row = c.fetchone()
        if row:
            test_jobs = [{"title": "Test Auth Job", "url": row[0], "source": "naukri"}]
            print(f"Testing against real job: {row[0]}")
            asyncio.run(auto_apply_to_jobs(test_jobs))
        else:
            print("No naukri jobs in database to test with.")
    except Exception as e:
        print(f"Test setup failed: {e}")
