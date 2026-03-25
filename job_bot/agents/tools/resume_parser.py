"""
Phase 0 - Resume Parser
Reads resume.pdf and extracts structured profile using Gemini.
This profile drives all job searches (no hardcoded keywords).
"""
import os
import json
import fitz  # PyMuPDF
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract all text from a PDF file."""
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    doc.close()
    return text.strip()


def parse_resume(pdf_path: str) -> dict:
    """
    Parse a resume PDF and return a structured profile using Gemini.
    Output drives all job searches - zero hardcoded keywords.
    """
    print(f"[ResumeParser] Reading {pdf_path}...")
    raw_text = extract_text_from_pdf(pdf_path)

    model = genai.GenerativeModel("gemini-flash-latest")

    prompt = f"""
You are an expert resume analyst. Analyze the following resume and extract structured information.

Return ONLY a valid JSON object with this exact schema:
{{
    "full_name": "string",
    "email": "string",
    "phone": "string",
    "target_titles": ["list of job titles this person is targeting, infer from experience"],
    "skills": ["list of all technical and soft skills"],
    "experience_years": number (total years of experience),
    "experience_level": "fresher | junior | mid-level | senior | lead",
    "current_role": "string (most recent job title)",
    "locations": ["list of preferred work locations, include Remote if applicable"],
    "industries": ["list of relevant industries based on experience"],
    "education": "highest degree and field",
    "summary": "2-line professional summary"
}}

Resume text:
{raw_text}

Return only the JSON, no markdown, no explanation.
"""

    response = model.generate_content(prompt)
    response_text = response.text.strip()

    # Clean up if wrapped in markdown code fences
    if response_text.startswith("```"):
        response_text = response_text.split("```")[1]
        if response_text.startswith("json"):
            response_text = response_text[4:]

    profile = json.loads(response_text)
    print(f"[ResumeParser] ✅ Extracted profile for: {profile.get('full_name', 'Unknown')}")
    print(f"[ResumeParser] Target titles: {profile.get('target_titles', [])}")
    print(f"[ResumeParser] Skills: {len(profile.get('skills', []))} found")
    return profile


def load_or_parse_resume(pdf_path: str, cache_path: str = "data/resume_profile.json") -> dict:
    """Load cached profile or re-parse if resume changed."""
    os.makedirs("data", exist_ok=True)

    # Check if cache exists and is newer than the resume
    if os.path.exists(cache_path) and os.path.exists(pdf_path):
        resume_mtime = os.path.getmtime(pdf_path)
        cache_mtime = os.path.getmtime(cache_path)
        if cache_mtime > resume_mtime:
            print("[ResumeParser] Loading cached profile...")
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)

    # Parse fresh
    profile = parse_resume(pdf_path)

    # Save to cache
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)
    print(f"[ResumeParser] Saved profile to {cache_path}")

    return profile


if __name__ == "__main__":
    resume_path = os.getenv("RESUME_PATH", "data/resume.pdf")
    profile = load_or_parse_resume(resume_path)
    print("\n--- Resume Profile ---")
    print(json.dumps(profile, indent=2))
