"""
CrewAI Matching Crew
Phase 2: Takes raw_jobs.json and resume_profile.json,
scores every job using Gemini embeddings, and returns
only jobs scoring >= MATCH_THRESHOLD (default 80%).
"""
import os
import json
from crewai import Agent, Task, Crew, Process
from crewai import LLM
from agents.tools.embedding_tool import score_job_match
from agents.tools.resume_parser import load_or_parse_resume
from dotenv import load_dotenv

load_dotenv()

MATCH_THRESHOLD = float(os.getenv("MATCH_THRESHOLD", "0.80"))


def get_gemini_llm():
    """Return configured Gemini LLM for CrewAI."""
    return LLM(
        model="gemini/gemini-flash-latest",
        api_key=os.getenv("GEMINI_API_KEY"),
        temperature=0.3,
    )


def build_matching_crew(resume_profile: dict, raw_jobs: list[dict]) -> list[dict]:
    """
    Run the matching crew to score and filter jobs.
    Returns shortlisted jobs with match_score and match_reason.
    """
    llm = get_gemini_llm()

    # ── Agent 1: Job Embedder & Scorer ────────────────────────────────────────
    scorer_agent = Agent(
        role="Job Match Analyst",
        goal=(
            "Score each job listing against the candidate's resume profile "
            "using semantic similarity and return only the best matches."
        ),
        backstory=(
            "You are an expert recruiter who precisely evaluates job-candidate fit "
            "by analyzing skills, experience level, job titles, and industry alignment. "
            "You are known for being fair, accurate, and explaining your reasoning."
        ),
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )

    # Pre-compute embedding scores (outside LLM to save tokens)
    print(f"[MatchingCrew] Scoring {len(raw_jobs)} jobs against resume...")
    scored_jobs = []
    for job in raw_jobs:
        try:
            score = score_job_match(resume_profile, job)
            job["match_score"] = round(score * 100, 1)
        except Exception as e:
            print(f"[MatchingCrew] Warning: Could not score job '{job.get('title', '?')}': {e}")
            job["match_score"] = 0.0
        scored_jobs.append(job)

    # Filter to only jobs above threshold
    shortlisted = [j for j in scored_jobs if j["match_score"] >= MATCH_THRESHOLD * 100]
    print(f"[MatchingCrew] {len(shortlisted)}/{len(scored_jobs)} jobs passed {MATCH_THRESHOLD:.0%} threshold")
    
    # Debug: Save all scores so we can tune the threshold
    with open("data/debug_scores.json", "w", encoding="utf-8") as f:
        json.dump(scored_jobs, f, indent=2, ensure_ascii=False)

    if not shortlisted:
        return []

    # ── Agent 2: Reason Writer ────────────────────────────────────────────────
    # Use LLM to write a human-readable explanation for each shortlisted match
    reason_task = Task(
        description=f"""
You are given a candidate's resume profile and a list of shortlisted jobs that scored >= {MATCH_THRESHOLD:.0%} similarity.

Candidate Profile:
- Name: {resume_profile.get('full_name', 'Candidate')}
- Current Role: {resume_profile.get('current_role', '')}
- Skills: {', '.join(resume_profile.get('skills', [])[:10])}
- Experience: {resume_profile.get('experience_years', 0)} years

For each job in the list below, write a concise 1-sentence match_reason explaining WHY this job is a good fit.

Jobs to analyze (JSON):
{json.dumps(shortlisted, indent=2, ensure_ascii=False)}

Return a JSON array with the same jobs, each having an added "match_reason" field (string).
Return ONLY valid JSON, no markdown, no explanation.
""",
        expected_output="A JSON array of job objects, each with a match_reason field added.",
        agent=scorer_agent,
    )

    crew = Crew(
        agents=[scorer_agent],
        tasks=[reason_task],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()

    # Parse result
    try:
        result_text = str(result).strip()
        if result_text.startswith("```"):
            result_text = result_text.split("```")[1]
            if result_text.startswith("json"):
                result_text = result_text[4:]
        enriched = json.loads(result_text)
    except Exception as e:
        print(f"[MatchingCrew] Warning: Could not parse LLM reasons: {e}. Using scores only.")
        enriched = shortlisted
        for job in enriched:
            job["match_reason"] = f"Semantic match score: {job['match_score']}%"

    return enriched


def run_matching(
    raw_jobs_path: str = "data/raw_jobs.json",
    resume_path: str = "data/resume.pdf",
    output_path: str = "data/shortlisted_jobs.json",
) -> list[dict]:
    """Main entry point for the matching phase."""
    os.makedirs("data", exist_ok=True)

    # Load resume profile
    resume_profile = load_or_parse_resume(resume_path)

    # Load raw jobs
    if not os.path.exists(raw_jobs_path):
        print(f"[MatchingCrew] No jobs file found at {raw_jobs_path}")
        return []

    with open(raw_jobs_path, "r", encoding="utf-8") as f:
        raw_jobs = json.load(f)

    if not raw_jobs:
        print("[MatchingCrew] No jobs to match.")
        return []

    # Run crew
    shortlisted = build_matching_crew(resume_profile, raw_jobs)

    # Save output
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(shortlisted, f, indent=2, ensure_ascii=False)

    print(f"[MatchingCrew] ✅ Saved {len(shortlisted)} shortlisted jobs to {output_path}")
    return shortlisted


if __name__ == "__main__":
    jobs = run_matching()
    print(f"\nShortlisted {len(jobs)} jobs:")
    for j in jobs:
        print(f"  [{j['match_score']}%] {j.get('title')} @ {j.get('company')} — {j.get('match_reason', '')}")
