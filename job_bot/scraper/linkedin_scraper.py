"""
LinkedIn Scraper — Phase 1
Searches LinkedIn Jobs using resume_profile.json keywords.
Uses Crawl4AI with LLM-based extraction for dynamic content.

NOTE: LinkedIn is JavaScript-heavy, so we use LLM extraction strategy
to reliably parse content without brittle CSS selectors.
"""
import os
import json
import asyncio
from urllib.parse import urlencode, quote_plus
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
from crawl4ai.extraction_strategy import LLMExtractionStrategy, LLMConfig
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

MAX_JOBS = int(os.getenv("MAX_JOBS_PER_RUN", "50")) // 2  # Share quota with Naukri


def build_linkedin_urls(profile: dict) -> list[str]:
    """
    Auto-generate LinkedIn job search URLs from resume profile.
    Uses LinkedIn's public job search (no login required for browsing).
    """
    titles = profile.get("target_titles", [])[:2]
    locations = profile.get("locations", ["India"])[:2]
    exp_years = profile.get("experience_years", 0)

    # Map experience to LinkedIn's f_E parameter
    # 1=Internship, 2=Entry, 3=Associate, 4=Mid-Senior, 5=Director, 6=Executive
    if exp_years <= 1:
        exp_filter = "2"
    elif exp_years <= 3:
        exp_filter = "3"
    elif exp_years <= 6:
        exp_filter = "4"
    else:
        exp_filter = "5"

    urls = []
    for title in titles:
        for location in locations:
            params = {
                "keywords": title,
                "location": location,
                "f_E": exp_filter,
                "f_TPR": "r86400",  # Posted in last 24 hours
                "position": 1,
                "pageNum": 0,
            }
            url = f"https://www.linkedin.com/jobs/search/?{urlencode(params)}"
            urls.append(url)

    return urls


class GeminiLLMConfig:
    """Config class for Crawl4AI's LLMExtractionStrategy using Gemini."""
    provider = "gemini/gemini-flash-latest"
    api_token = None  # set dynamically

    def __init__(self):
        self.api_token = os.getenv("GEMINI_API_KEY")


async def scrape_linkedin_url(url: str, crawler: AsyncWebCrawler) -> list[dict]:
    """Scrape a single LinkedIn job search page using standard CSS extraction."""
    from crawl4ai.extraction_strategy import JsonCssExtractionStrategy
    
    schema = {
        "name": "LinkedIn Jobs",
        "baseSelector": "div.base-card",
        "fields": [
            {"name": "title", "selector": "h3.base-search-card__title", "type": "text"},
            {"name": "company", "selector": "h4.base-search-card__subtitle", "type": "text"},
            {"name": "location", "selector": "span.job-search-card__location", "type": "text"},
            {"name": "url", "selector": "a.base-card__full-link", "type": "attribute", "attribute": "href"},
            {"name": "posted_date", "selector": "time.job-search-card__listdate", "type": "text"}
        ]
    }

    extraction = JsonCssExtractionStrategy(schema, verbose=False)

    config = CrawlerRunConfig(
        extraction_strategy=extraction,
        cache_mode=CacheMode.BYPASS,
        page_timeout=35000,
        wait_for="css:body",
        js_code="window.scrollTo(0, document.body.scrollHeight * 0.6);",
    )

    result = await crawler.arun(url=url, config=config)

    if not result.success:
        print(f"[LinkedInScraper] ⚠️  Failed: {result.error_message}")
        return []

    try:
        jobs = json.loads(result.extracted_content)
        if isinstance(jobs, list):
            for job in jobs:
                job["source"] = "linkedin"
                job["title"] = job.get("title", "").strip()
                job["company"] = job.get("company", "").strip()
            return [j for j in jobs if j.get("title") and j.get("url")]
    except Exception as e:
        print(f"[LinkedInScraper] Parse error: {e}")

    return []


async def scrape_linkedin(profile: dict) -> list[dict]:
    """Main LinkedIn scraper. Returns list of job dicts."""
    urls = build_linkedin_urls(profile)
    print(f"[LinkedInScraper] Generated {len(urls)} LinkedIn search queries")

    browser_config = BrowserConfig(
        headless=True,
        verbose=False,
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    )

    all_jobs = []
    seen_urls = set()

    async with AsyncWebCrawler(config=browser_config) as crawler:
        for url in urls:
            print(f"[LinkedInScraper] Scraping: {url}")
            jobs = await scrape_linkedin_url(url, crawler)

            for job in jobs:
                if job.get("url") and job["url"] not in seen_urls:
                    seen_urls.add(job["url"])
                    all_jobs.append(job)

            if len(all_jobs) >= MAX_JOBS:
                break

            await asyncio.sleep(3)  # Longer delay for LinkedIn

    print(f"[LinkedInScraper] ✅ Found {len(all_jobs)} unique jobs from LinkedIn")

    # Filter out jobs already seen in previous runs (SQLite dedup)
    from database import filter_new_jobs, mark_seen, init_db
    init_db()
    new_jobs = filter_new_jobs(all_jobs)
    if new_jobs:
        mark_seen(new_jobs)

    return new_jobs[:MAX_JOBS]


def run_linkedin_scraper(profile: dict) -> list[dict]:
    """Synchronous wrapper."""
    return asyncio.run(scrape_linkedin(profile))


if __name__ == "__main__":
    from agents.tools.resume_parser import load_or_parse_resume
    profile = load_or_parse_resume(os.getenv("RESUME_PATH", "data/resume.pdf"))
    jobs = run_linkedin_scraper(profile)
    print(f"\nFound {len(jobs)} LinkedIn jobs:")
    for j in jobs[:5]:
        print(f"  - {j['title']} @ {j['company']} [{j.get('location', '')}]")
