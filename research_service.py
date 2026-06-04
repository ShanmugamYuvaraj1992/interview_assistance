from datetime import datetime, timezone

from gemini_client import GeminiError, generate, parse_json_response
from profile_compact import build_compact
from prompts import RESEARCH_SYSTEM, build_research_user_message


def offline_research_fallback(company, target_role, skills):
    """No API — common topics so user can still practice."""
    role = target_role.lower()
    base = [
        "Tell me about yourself",
        f"Why do you want to join {company}?",
        "Walk me through your recent project",
        "How do you handle tight deadlines?",
        "Describe a difficult bug you fixed",
        "How do you work with developers / PMs?",
    ]
    if any(k in role for k in ("qa", "test", "sdet", "automation")):
        base.extend([
            "Explain your test automation framework",
            "How do you handle flaky tests?",
            "API testing approach",
            "CI/CD and Jenkins experience",
            "Difference between implicit and explicit wait",
        ])
    if any(k in role for k in ("java", "backend", "developer", "engineer")):
        base.extend([
            "OOP concepts — inheritance vs composition",
            "Collections and exception handling",
            "System design basics for your level",
        ])
    for skill in (skills or [])[:5]:
        base.append(f"Experience with {skill}")
    return {
        "topics": base[:15],
        "focusAreas": (skills or [])[:5] or ["role fundamentals", "behavioral", "experience deep-dive"],
        "notes": (
            f"Offline fallback list for {target_role} at {company}. "
            "Gemini was busy — paste questions from Glassdoor/LinkedIn into Setup, or retry Fetch later."
        ),
        "cachedAt": datetime.now(timezone.utc).isoformat(),
        "source": "offline_fallback",
    }


def _parse_research(raw):
    data = parse_json_response(raw)
    if not data:
        raise GeminiError("Could not parse research results", 502)
    return {
        "topics": data.get("topics") or [],
        "focusAreas": data.get("focusAreas") or [],
        "notes": data.get("notes") or "",
        "cachedAt": datetime.now(timezone.utc).isoformat(),
        "source": "gemini",
    }


def research_role(api_key, profile, use_search=False):
    compact = build_compact(profile, "")
    company = profile.get("company") or compact.get("company")
    target_role = profile.get("targetRole") or compact.get("targetRole")
    skills = compact.get("skills") or []

    if not company or not target_role:
        raise GeminiError("Company and target role are required for research", 400)

    user_text = build_research_user_message(
        company,
        target_role,
        compact.get("jdFocus") or "",
        skills,
    )

    # 1) Fast path: no Google Search (less load on busy models)
    try:
        raw, _ = generate(
            api_key,
            system_instruction=RESEARCH_SYSTEM,
            user_text=user_text
            + "\n\nUse your knowledge of typical interviews for this role. Do not claim live web results.",
            temperature=0.3,
            max_output_tokens=1024,
            json_mode=True,
            use_search=False,
            max_retries=3,
        )
        result = _parse_research(raw)
        result["notes"] = (result["notes"] + " (Generated without live web search.)").strip()
        return result
    except GeminiError as first_err:
        last_err = first_err

    # 2) Optional live search only if client asked
    if use_search:
        try:
            raw, _ = generate(
                api_key,
                system_instruction=RESEARCH_SYSTEM,
                user_text=user_text,
                temperature=0.3,
                max_output_tokens=1024,
                use_search=True,
                json_mode=True,
                max_retries=2,
            )
            result = _parse_research(raw)
            result["source"] = "gemini_search"
            return result
        except GeminiError as e:
            last_err = e

    # 3) Offline fallback — never hard-fail prep
    fallback = offline_research_fallback(company, target_role, skills)
    fallback["notes"] = (
        f"{fallback['notes']} Last error: {last_err}"
    )
    return fallback
