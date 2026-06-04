from io import BytesIO

from gemini_client import GeminiError, generate, parse_json_response
from llm_config import RESUME_MAX_CHARS
from prompts import RESUME_SYSTEM, build_resume_user_message

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


def extract_pdf_text(file_bytes):
    if PdfReader is None:
        raise ValueError("pypdf is not installed. Run: pip install pypdf")
    reader = PdfReader(BytesIO(file_bytes))
    parts = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    text = "\n".join(parts).strip()
    if not text:
        raise ValueError("Could not extract text from PDF. Try a text-based PDF.")
    truncated = len(text) >= RESUME_MAX_CHARS
    if truncated:
        text = text[:RESUME_MAX_CHARS]
    return text, truncated


def analyze_resume(api_key, file_bytes, target_role=""):
    text, truncated = extract_pdf_text(file_bytes)
    raw, _ = generate(
        api_key,
        system_instruction=RESUME_SYSTEM,
        user_text=build_resume_user_message(text, target_role),
        temperature=0.2,
        max_output_tokens=2048,
        json_mode=True,
    )
    data = parse_json_response(raw)
    if not data:
        raise GeminiError("Could not parse resume analysis", 502)
    return {
        "skills": data.get("skills") or [],
        "projects": data.get("projects") or [],
        "summary": data.get("summary") or "",
        "gapsNote": data.get("gapsNote") or "",
        "truncated": truncated,
    }
