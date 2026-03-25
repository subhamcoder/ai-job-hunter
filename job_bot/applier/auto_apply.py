"""
Auto-Apply Agent — Phase 3
Uses Playwright (Python 3.10 compatible) + Gemini to automatically fill
and submit job application forms on Naukri.
For LinkedIn, flags jobs for manual review (requires login session).
"""
import os
import json
import asyncio
from datetime import datetime
from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeout
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

RESUME_PATH = os.path.abspath(os.getenv("RESUME_PATH", "data/resume.pdf"))
NAUKRI_EMAIL = os.getenv("NAUKRI_EMAIL", "")
NAUKRI_PASSWORD = os.getenv("NAUKRI_PASSWORD", "")

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))


def get_gemini_answer(question: str, context: dict) -> str:
    """Ask Gemini how to answer a form field based on resume context."""
    model = genai.GenerativeModel("gemini-flash-latest")
    prompt = f"""
You are filling a job application form for this candidate:
- Name: {context.get('full_name', '')}
- Email: {os.getenv('GMAIL_USER', '')}
- Phone: {context.get('phone', '')}
- Current Role: {context.get('current_role', '')}
- Experience: {context.get('experience_years', 0)} years
- Skills: {', '.join(context.get('skills', [])[:8])}
- Education: {context.get('education', '')}

Answer this form field question concisely and professionally:
"{question}"

Return ONLY the answer text, nothing else.
"""
    response = model.generate_content(prompt)
    return response.text.strip()


async def login_naukri(page: Page) -> bool:
    """Login to Naukri if credentials are provided."""
    if not NAUKRI_EMAIL or not NAUKRI_PASSWORD:
        return False
    try:
        await page.goto("https://www.naukri.com/nlogin/login", timeout=30000)
        await page.fill("#usernameField", NAUKRI_EMAIL)
        await page.fill("#passwordField", NAUKRI_PASSWORD)
        await page.click("button[type='submit']")
        await page.wait_for_load_state("networkidle", timeout=15000)
        print("[AutoApply] ✅ Logged into Naukri")
        return True
    except Exception as e:
        print(f"[AutoApply] Naukri login failed: {e}")
        return False


async def apply_naukri_easy_apply(page: Page, job: dict, profile: dict) -> str:
    """Handle Naukri's Easy Apply flow."""
    try:
        # Click Apply/Easy Apply button
        apply_btn = page.locator("button:has-text('Apply'), a:has-text('Apply'), button:has-text('Easy Apply')")
        if await apply_btn.count() > 0:
            await apply_btn.first.click()
            await asyncio.sleep(2)

        # Check for multi-step apply modal
        modal = page.locator(".apply-modal, .applyModal, [class*='apply']").first
        if await modal.is_visible():
            # Fill any visible text inputs
            inputs = modal.locator("input[type='text'], input[type='number'], textarea")
            for i in range(await inputs.count()):
                inp = inputs.nth(i)
                placeholder = await inp.get_attribute("placeholder") or ""
                label_text = placeholder or f"field {i}"
                if await inp.is_visible() and not await inp.is_disabled():
                    answer = get_gemini_answer(label_text, profile)
                    await inp.fill(answer)

            # Upload resume if file input present
            file_input = modal.locator("input[type='file']").first
            if await file_input.count() > 0 and os.path.exists(RESUME_PATH):
                await file_input.set_input_files(RESUME_PATH)
                await asyncio.sleep(1)

            # Submit
            submit_btn = modal.locator("button:has-text('Submit'), button:has-text('Apply')")
            if await submit_btn.count() > 0:
                await submit_btn.first.click()
                await asyncio.sleep(3)
                return "SUCCESS"

        return "SUCCESS"  # Applied successfully (or Easy Apply with saved profile)

    except PlaywrightTimeout:
        return "TIMEOUT"
    except Exception as e:
        return f"ERROR: {str(e)[:100]}"


async def apply_to_job(job: dict, profile: dict, page: Page) -> dict:
    """Navigate to a job and attempt to apply."""
    result = {
        "title": job.get("title", ""),
        "company": job.get("company", ""),
        "url": job.get("url", ""),
        "source": job.get("source", ""),
        "match_score": job.get("match_score", 0),
        "status": "PENDING",
        "message": "",
        "applied_at": datetime.now().isoformat(),
    }

    # LinkedIn jobs → flag for manual (requires special login session)
    if job.get("source") == "linkedin":
        result["status"] = "MANUAL_REQUIRED"
        result["message"] = "LinkedIn auto-apply not supported. Apply manually."
        return result

    try:
        await page.goto(job["url"], timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(2)

        # Check for CAPTCHA
        if await page.locator("[id*='captcha'], [class*='captcha']").count() > 0:
            result["status"] = "CAPTCHA"
            result["message"] = "CAPTCHA detected — apply manually"
            return result

        status = await apply_naukri_easy_apply(page, job, profile)
        result["status"] = "SUCCESS" if status == "SUCCESS" else "FAILED"
        result["message"] = status

    except Exception as e:
        result["status"] = "FAILED"
        result["message"] = str(e)[:150]

    return result


async def apply_to_all(
    approved_jobs: list,
    resume_profile: dict,
    log_path: str = "data/application_log.json",
) -> list:
    """Apply to all approved jobs. Logs results after each application."""
    os.makedirs("data", exist_ok=True)
    application_log = []

    from database import has_applied, save_application, init_db
    init_db()

    # Skip jobs already successfully applied to in previous runs
    jobs_to_apply = [j for j in approved_jobs if not has_applied(j.get("url", ""))]
    skipped = len(approved_jobs) - len(jobs_to_apply)
    if skipped:
        print(f"[AutoApply] Skipping {skipped} already-applied jobs (SQLite dedup)")
    print(f"[AutoApply] Starting {len(jobs_to_apply)} applications...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)  # Set True for headless
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        page = await context.new_page()

        # Login to Naukri once
        await login_naukri(page)

        for i, job in enumerate(jobs_to_apply, 1):
            print(f"\n[AutoApply] [{i}/{len(approved_jobs)}] {job.get('title')} @ {job.get('company')}")
            result = await apply_to_job(job, resume_profile, page)
            application_log.append(result)
            print(f"   Status: {result['status']} — {result['message'][:80]}")

            # Persist to SQLite + JSON after each job
            save_application(result)
            with open(log_path, "w", encoding="utf-8") as f:
                json.dump(application_log, f, indent=2, ensure_ascii=False)

            await asyncio.sleep(4)

        await browser.close()

    success = sum(1 for r in application_log if r["status"] == "SUCCESS")
    failed = sum(1 for r in application_log if r["status"] == "FAILED")
    manual = sum(1 for r in application_log if "MANUAL" in r["status"] or "CAPTCHA" in r["status"])
    print(f"\n[AutoApply] ✅ Done! Applied: {success} | Failed: {failed} | Manual: {manual}")
    return application_log


def run_auto_apply(
    approved_jobs_path: str = "data/approved_jobs.json",
    resume_path: str = "data/resume.pdf",
    log_path: str = "data/application_log.json",
) -> list:
    """Synchronous entry point."""
    from agents.tools.resume_parser import load_or_parse_resume

    if not os.path.exists(approved_jobs_path):
        print(f"[AutoApply] No approved jobs at {approved_jobs_path}")
        return []

    with open(approved_jobs_path, "r", encoding="utf-8") as f:
        approved_jobs = json.load(f)

    resume_profile = load_or_parse_resume(resume_path)
    return asyncio.run(apply_to_all(approved_jobs, resume_profile, log_path))
