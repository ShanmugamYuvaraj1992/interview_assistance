"""Free-tier model configuration — single fast model for all roles."""

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_MODEL_FAST = "gemini-2.5-flash"
GEMINI_MODEL_QUALITY = "gemini-2.5-flash"
GEMINI_MODEL_FALLBACK = "gemini-2.0-flash"

# maxOutputTokens by question type (fast/streaming — room for full spoken answers)
FAST_TOKEN_CAPS = {
    "definition_or_yes_no": 512,
    "how_it_works": 640,
    "behavioral_or_experience": 768,
    "design_or_scenario": 896,
    "coding": 640,
}

FAST_TARGET_SECONDS = {
    "definition_or_yes_no": 35,
    "how_it_works": 55,
    "behavioral_or_experience": 75,
    "design_or_scenario": 95,
    "coding": 60,
}
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

RETRYABLE_HINTS = (
    "high demand",
    "overloaded",
    "resource exhausted",
    "resource_exhausted",
    "try again later",
    "rate limit",
    "quota",
    "503",
    "429",
)

RESUME_MAX_CHARS = 8000
JD_MAX_CHARS = 500
