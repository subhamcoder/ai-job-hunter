"""
main.py — Job Bot Pipeline Orchestrator
Runs the full pipeline: Resume Parse → Scrape → Match → Notify → Apply → Report
Can be triggered manually or via n8n's HTTP Request node.
"""
import os
import sys
import json
import asyncio

# ── Windows Fix: Playwright needs ProactorEventLoop to spawn subprocesses ──
# The default SelectorEventLoop on Windows does NOT support subprocess creation.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(
    title="Job Bot API",
    description="Agentic AI Job Application Bot — Powered by Gemini + CrewAI + Crawl4AI + Browser Use",
    version="1.0.0",
)

# ─── Helpers ────────────────────────────────────────────────────────────────

def load_json(path: str) -> list | dict:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ─── Phase 0: Parse Resume ───────────────────────────────────────────────────

@app.post("/parse-resume")
async def parse_resume_endpoint():
    """Phase 0: Parse resume and return structured profile."""
    from agents.tools.resume_parser import load_or_parse_resume
    resume_path = os.getenv("RESUME_PATH", "data/resume.pdf")
    if not os.path.exists(resume_path):
        raise HTTPException(status_code=404, detail=f"Resume not found at {resume_path}")
    try:
        profile = load_or_parse_resume(resume_path)
        return {"success": True, "profile": profile}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Phase 1: Scrape Jobs ────────────────────────────────────────────────────

@app.post("/scrape-jobs")
async def scrape_jobs_endpoint():
    """Phase 1: Scrape Naukri + LinkedIn using resume profile as search config."""
    from agents.tools.resume_parser import load_or_parse_resume
    from scraper.naukri_scraper import scrape_naukri       # async function
    from scraper.linkedin_scraper import scrape_linkedin    # async function

    resume_path = os.getenv("RESUME_PATH", "data/resume.pdf")
    profile = load_or_parse_resume(resume_path)

    # Await async scrapers directly — do NOT call asyncio.run() inside FastAPI
    naukri_jobs = await scrape_naukri(profile)
    linkedin_jobs = await scrape_linkedin(profile)

    all_jobs = naukri_jobs + linkedin_jobs

    # Deduplicate by URL
    seen = set()
    unique_jobs = []
    for j in all_jobs:
        key = j.get("url", "")
        if key and key not in seen:
            seen.add(key)
            unique_jobs.append(j)

    save_json("data/raw_jobs.json", unique_jobs)
    return {
        "success": True,
        "total": len(unique_jobs),
        "naukri": len(naukri_jobs),
        "linkedin": len(linkedin_jobs),
    }


# ─── Phase 2: Match Jobs ─────────────────────────────────────────────────────

@app.post("/match-jobs")
async def match_jobs_endpoint():
    """Phase 2: Score all scraped jobs against resume, return shortlisted (>=80%)."""
    import asyncio
    from agents.matching_crew import run_matching
    loop = asyncio.get_event_loop()
    # run_matching is synchronous (CrewAI); run it in a thread pool to not block the event loop
    shortlisted = await loop.run_in_executor(None, run_matching)
    return {
        "success": True,
        "shortlisted_count": len(shortlisted),
        "jobs": shortlisted,
    }


# ─── Phase 2.5: Send Telegram Approval Request ───────────────────────────────

@app.post("/notify-shortlist")
async def notify_shortlist_endpoint():
    """Send shortlisted jobs to Telegram for user approval."""
    from notifier import notify_shortlist
    shortlisted = load_json("data/shortlisted_jobs.json")
    if not shortlisted:
        return {"success": False, "message": "No shortlisted jobs found"}
    notify_shortlist(shortlisted)
    return {"success": True, "sent_count": len(shortlisted)}

# ─── Phase 2.6: Save Approved Jobs ───────────────────────────────────────────

@app.post("/approve-single-job")
async def approve_single_job_endpoint(job_index: int):
    """
    Appends a single approved job to the approved list.
    Designed for Telegram Inline Button callbacks.
    """
    shortlisted = load_json("data/shortlisted_jobs.json")
    if not shortlisted or job_index >= len(shortlisted):
        raise HTTPException(status_code=404, detail="Invalid job index or no shortlist")

    approved_job = shortlisted[job_index]

    # Load existing approved jobs to append to them
    approved_jobs = load_json("data/approved_jobs.json")
    
    # Avoid duplicates
    if not any(j.get("url") == approved_job.get("url") for j in approved_jobs):
        approved_jobs.append(approved_job)
        save_json("data/approved_jobs.json", approved_jobs)
        return {"success": True, "message": f"Job {job_index} approved and appended.", "total_approved": len(approved_jobs)}
    
    return {"success": True, "message": "Job already approved.", "total_approved": len(approved_jobs)}


# ─── N8N Execution Wrappers (Bypass executeCommand) ──────────────────────────

import subprocess

@app.get("/run-linkedin")
async def run_linkedin():
    subprocess.Popen([sys.executable, "scraper/linkedin_scraper.py"])
    return {"status": "started linkedin trigger"}

@app.get("/run-naukri")
async def run_naukri():
    subprocess.Popen([sys.executable, "scraper/naukri_scraper.py"])
    return {"status": "started naukri trigger"}

@app.get("/run-matcher")
async def run_matcher():
    subprocess.Popen([sys.executable, "agents/matching_crew.py"])
    return {"status": "started matching trigger"}

@app.get("/run-applier-agent")
async def run_applier_agent():
    subprocess.Popen([sys.executable, "agents/applier_agent.py"])
    return {"status": "started applier trigger"}


# ─── Phase 3: Auto Apply ─────────────────────────────────────────────────────

@app.post("/apply-jobs")
async def apply_jobs_endpoint():
    """Phase 3: Auto-apply to all approved jobs."""
    from applier.auto_apply import apply_to_all
    from agents.tools.resume_parser import load_or_parse_resume
    resume_path = os.getenv("RESUME_PATH", "data/resume.pdf")

    if not os.path.exists("data/approved_jobs.json"):
        raise HTTPException(status_code=404, detail="No approved jobs file found. Call /approve-jobs first.")

    with open("data/approved_jobs.json", "r", encoding="utf-8") as f:
        approved_jobs = json.load(f)

    resume_profile = load_or_parse_resume(resume_path)

    # Run in background so the HTTP request returns immediately
    import asyncio
    asyncio.ensure_future(apply_to_all(approved_jobs, resume_profile))
    return {"success": True, "message": f"Auto-apply started for {len(approved_jobs)} jobs. Check /status for progress."}


# ─── Phase 4: Send Results ───────────────────────────────────────────────────

@app.post("/notify-results")
async def notify_results_endpoint():
    """Send final application summary via Telegram + Email."""
    from notifier import notify_results
    log = load_json("data/application_log.json")
    shortlisted = load_json("data/shortlisted_jobs.json")
    if not log:
        return {"success": False, "message": "No application log found"}
    notify_results(log, shortlisted)
    return {"success": True, "total_applications": len(log)}


# ─── Status ──────────────────────────────────────────────────────────────────

@app.get("/status")
async def status():
    """Get current state of all data files + SQLite database stats."""
    from database import get_stats, init_db
    os.makedirs("data", exist_ok=True)
    init_db()
    db_stats = get_stats()
    return {
        "pipeline": {
            "raw_jobs": len(load_json("data/raw_jobs.json")),
            "shortlisted_jobs": len(load_json("data/shortlisted_jobs.json")),
            "approved_jobs": len(load_json("data/approved_jobs.json")),
            "applications_today": len(load_json("data/application_log.json")),
            "resume_profile_ready": os.path.exists("data/resume_profile.json"),
        },
        "database": db_stats,
    }


@app.get("/")
async def root():
    return {
        "name": "Job Bot API",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": [
            "POST /parse-resume",
            "POST /scrape-jobs",
            "POST /match-jobs",
            "POST /notify-shortlist",
            "POST /approve-jobs",
            "POST /apply-jobs",
            "POST /notify-results",
            "GET  /status",
        ],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
