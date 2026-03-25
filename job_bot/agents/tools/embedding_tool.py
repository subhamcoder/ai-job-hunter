"""
Embedding Tool
Uses Gemini's embedding model to convert text into vectors.
Used for semantic job-resume matching.
"""
import os
import numpy as np
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

EMBEDDING_MODEL = "models/gemini-embedding-001"


def get_embedding(text: str) -> list[float]:
    """Get a single embedding vector for a text string."""
    result = genai.embed_content(
        model=EMBEDDING_MODEL,
        content=text,
        task_type="RETRIEVAL_DOCUMENT"
    )
    return result["embedding"]


def get_query_embedding(text: str) -> list[float]:
    """Get embedding for a query (resume) — uses RETRIEVAL_QUERY task."""
    result = genai.embed_content(
        model=EMBEDDING_MODEL,
        content=text,
        task_type="RETRIEVAL_QUERY"
    )
    return result["embedding"]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two vectors. Returns 0.0 to 1.0."""
    vec1 = np.array(vec_a)
    vec2 = np.array(vec_b)
    if np.linalg.norm(vec1) == 0 or np.linalg.norm(vec2) == 0:
        return 0.0
    # Calculate cosine similarity
    score = float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))
    
    # Gemini text-embedding-001 vectors are heavily clustered. 
    # Even distinct concepts sit around 0.60, and near-perfect matches hit 0.75.
    # We apply min-max scaling so raw 0.72+ represents a great fit (>80%).
    MIN_RAW = 0.60
    MAX_RAW = 0.72
    
    normalized_score = (score - MIN_RAW) / (MAX_RAW - MIN_RAW)
    return max(0.0, min(1.0, normalized_score))


def build_resume_text(profile: dict) -> str:
    """Convert resume profile dict into a rich text for embedding."""
    return f"""
Professional Profile:
Name: {profile.get('full_name', '')}
Current Role: {profile.get('current_role', '')}
Experience: {profile.get('experience_years', 0)} years ({profile.get('experience_level', '')})
Target Titles: {', '.join(profile.get('target_titles', []))}
Skills: {', '.join(profile.get('skills', []))}
Industries: {', '.join(profile.get('industries', []))}
Education: {profile.get('education', '')}
Summary: {profile.get('summary', '')}
""".strip()


def build_job_text(job: dict) -> str:
    """Convert a job listing dict into text for embedding."""
    return f"""
Job Title: {job.get('title', '')}
Company: {job.get('company', '')}
Location: {job.get('location', '')}
Description: {job.get('description', '')}
Required Skills: {job.get('skills', '')}
Experience Required: {job.get('experience_required', '')}
""".strip()


def score_job_match(resume_profile: dict, job: dict) -> float:
    """
    Score a job using a hybrid approach:
    1. Semantic similarity (Gemini Embeddings mapped from 0.60-0.75).
    2. Direct keyword overlap (Target titles & Skills).
    Returns a unified score 0.0 to 1.0.
    """
    # Build text representations
    job_text = build_job_text(job)
    resume_text = build_resume_text(resume_profile)
    
    # Semantic Score
    v_resume = get_embedding(resume_text)
    v_job = get_embedding(job_text)
    
    vec1 = np.array(v_resume)
    vec2 = np.array(v_job)
    
    if np.linalg.norm(vec1) == 0 or np.linalg.norm(vec2) == 0:
        semantic_score = 0.0
    else:
        raw_cosine = float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))
        # Map Gemini's typical [0.60 - 0.75] range to [0.0 - 1.0]
        semantic_score = max(0.0, min(1.0, (raw_cosine - 0.60) / (0.75 - 0.60)))
        
    # Keyword Score (Title exact/partial match gives a massive boost)
    job_title_lower = job.get("title", "").lower()
    keyword_score = 0.0
    for target in resume_profile.get("target_titles", []):
        target_lower = target.lower()
        if target_lower in job_title_lower or job_title_lower in target_lower:
            keyword_score = 1.0
            break
            
    # Hybrid calculation (70% Semantic, 30% Keyword exact text)
    final_score = (semantic_score * 0.7) + (keyword_score * 0.3)
    
    return final_score


if __name__ == "__main__":
    # Quick test
    test_profile = {
        "full_name": "John Doe",
        "current_role": "Python Developer",
        "experience_years": 3,
        "experience_level": "mid-level",
        "target_titles": ["Python Developer", "Backend Engineer"],
        "skills": ["Python", "FastAPI", "SQL", "Docker"],
        "industries": ["SaaS", "FinTech"],
        "education": "B.Tech Computer Science",
        "summary": "Experienced Python developer with 3 years in backend systems"
    }
    test_job = {
        "title": "Python Backend Developer",
        "company": "TechCorp",
        "location": "Bangalore",
        "description": "Looking for a Python developer with FastAPI and SQL experience to build scalable backend systems.",
        "skills": "Python, FastAPI, PostgreSQL, Docker",
        "experience_required": "2-4 years"
    }
    score = score_job_match(test_profile, test_job)
    print(f"Match score: {score:.2%}")
