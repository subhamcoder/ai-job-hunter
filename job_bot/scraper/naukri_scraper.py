"""
Naukri Scraper — Phase 1
Dynamically searches Naukri.com using keywords from resume_profile.json.
Uses Playwright with real Chrome footprint to bypass Akamai Bot Manager.
Includes SQLite deduplication — job URLs already seen are skipped.
"""
import os
import asyncio
from playwright.async_api import async_playwright
from dotenv import load_dotenv

load_dotenv()

MAX_JOBS = int(os.getenv("MAX_JOBS_PER_RUN", "50"))


def build_search_queries(profile: dict) -> list[str]:
    """Auto-generate Naukri search URLs from resume profile."""
    titles = profile.get("target_titles", [])[:3]           # top 3 titles
    locations = profile.get("locations", ["India"])[:2]     # top 2 locations
    exp_years = profile.get("experience_years", 0)

    queries = []
    invalid_slugs = ["india", "remote", "anywhere", "worldwide"]

    for title in titles:
        title_slug = title.lower().replace(" ", "-").replace("/", "-")
        for location in locations:
            loc_slug = location.lower().replace(" ", "-").replace(",", "")
            
            if loc_slug in invalid_slugs:
                url = f"https://www.naukri.com/{title_slug}-jobs?experienceDD={max(0, exp_years - 1)}&jobAge=3" 
            else:
                url = f"https://www.naukri.com/{title_slug}-jobs-in-{loc_slug}?experienceDD={max(0, exp_years - 1)}&jobAge=3" 
            queries.append(url)

    return list(set(queries))


async def scrape_naukri(profile: dict) -> list[dict]:
    """Main scraper: uses local Chrome to bypass Akamai and scrape jobs."""
    urls = build_search_queries(profile)
    print(f"[NaukriScraper] Generated {len(urls)} search queries from resume")

    # Locate user Chrome
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome_path):
        chrome_path = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
        if not os.path.exists(chrome_path):
            print("[NaukriScraper] ❌ Google Chrome not found! Playwright cannot bypass Akamai without it.")
            return []

    all_jobs = []
    seen_urls = set()

    async with async_playwright() as p:
        # Must run headed to match a real user TLS footprint for Akamai
        browser = await p.chromium.launch(
            headless=False,
            executable_path=chrome_path,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--window-position=-32000,-32000' # Runs completely off-screen!
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        # Spoof webdriver
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined}); window.chrome = { runtime: {} };")
        
        for url in urls:
            try:
                print(f"[NaukriScraper] Scraping: {url}")
                await page.goto(url, wait_until="networkidle")
                await page.wait_for_timeout(4000)  # Wait for React to render

                # Check if blocked
                title = await page.title()
                if "404" in title or "Access Denied" in title:
                    print(f"[NaukriScraper] ⚠️ Blocked by Akamai for URL: {url}")
                    continue

                # Extract Job Cards
                job_nodes = await page.locator("div.srp-jobtuple-wrapper").all()
                print(f"[NaukriScraper] Found {len(job_nodes)} jobs on page.")
                
                for j in job_nodes:
                    try:
                        job_title = await j.locator("a.title").inner_text() if await j.locator("a.title").count() else ""
                        company = await j.locator("a.comp-name").inner_text() if await j.locator("a.comp-name").count() else ""
                        job_url = await j.locator("a.title").get_attribute("href") if await j.locator("a.title").count() else ""
                        description = await j.inner_text() # Get all the skills, experience, location text
                        
                        if job_url and job_title and job_url not in seen_urls:
                            seen_urls.add(job_url)
                            all_jobs.append({
                                "title": job_title.strip(),
                                "company": company.strip(),
                                "url": job_url,
                                "description": description.strip().replace("\n", " | "),
                                "source": "naukri"
                            })
                    except Exception as loop_e:
                        pass
                        
            except Exception as e:
                print(f"[NaukriScraper] ⚠️ Failed on {url}: {e}")

            if len(all_jobs) >= MAX_JOBS:
                break
                
        await browser.close()

    print(f"[NaukriScraper] ✅ Found {len(all_jobs)} unique jobs from Naukri")

    # Filter out jobs already seen in previous runs (SQLite dedup)
    from database import filter_new_jobs, mark_seen, init_db
    init_db()
    new_jobs = filter_new_jobs(all_jobs)
    if new_jobs:
        mark_seen(new_jobs)

    return new_jobs[:MAX_JOBS]


def run_naukri_scraper(profile: dict) -> list[dict]:
    """Synchronous wrapper for the async scraper."""
    return asyncio.run(scrape_naukri(profile))


if __name__ == "__main__":
    from agents.tools.resume_parser import load_or_parse_resume
    
    profile = load_or_parse_resume(os.getenv("RESUME_PATH", "data/resume.pdf"))
    jobs = run_naukri_scraper(profile)
    print(f"\nFound {len(jobs)} jobs:")
    for j in jobs[:5]:
        print(f"  - {j['title']} @ {j['company']}")
