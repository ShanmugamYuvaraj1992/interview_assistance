import json

from llm_config import FAST_TARGET_SECONDS, FAST_TOKEN_CAPS
from profile_compact import compact_to_prompt_lines, guess_question_type


def infer_meta(question):
    qtype = guess_question_type(question)
    return {
        "questionType": qtype,
        "targetSeconds": FAST_TARGET_SECONDS.get(qtype, 55),
    }


def max_tokens_for_question(question):
    qtype = guess_question_type(question)
    return FAST_TOKEN_CAPS.get(qtype, 384)


def _spoken_voice_block(compact):
    company = (compact.get("company") or "").strip()
    mention_ok = compact.get("mentionCompanyOk")
    company_rule = ""
    if company and not mention_ok:
        company_rule = (
            f"- NEVER say \"{company}\" or any variant in the spoken answer. "
            "Say \"this role\", \"here\", or \"the team\" — never \"at [employer]\" or \"for [employer]\".\n"
        )
    elif company and mention_ok:
        company_rule = f"- You may mention \"{company}\" briefly only because the question is about joining them.\n"

    opener = compact.get("opener") or ""
    opener_rule = (
        f'You may open with something like "{opener}" when it fits naturally.'
        if opener
        else "Use a natural spoken opener when appropriate."
    )
    avoid = compact.get("avoidPhrases") or ""
    avoid_rule = (
        f"Never use these phrases: {avoid}"
        if avoid
        else ""
    )
    return f"""VOICE — sound human in a live interview, not like a textbook or AI:
- First person. Short sentences. Answer the question in the first sentence.
{company_rule}- {opener_rule}
- Give a complete spoken answer — not a one-liner unless the question is yes/no.
- One concrete example from their projects when relevant — not three.
- If the question is about a specific project, only describe work and tools listed under FOCUSED PROJECT — never borrow from General skills.
- {avoid_rule}
- Do NOT say: Certainly, Great question, In conclusion, It's important to note, Firstly/Secondly/Thirdly.
- Do NOT start with dictionary definitions ("X is defined as" or "X is a widely used").
- No markdown, bullets, headers, or JSON.

HONESTY — zero hallucination:
- Only claim employers, projects, and tools listed under PAST EXPERIENCE in context.
- The PRIVATE employer name in context is the interview target — NOT a past employer and usually must NOT be spoken aloud.
- Never invent client names, employers, or project names.
- For a FOCUSED PROJECT answer: only tools and activities in that project's facts line — never skills listed as "not named in this project's facts".
- For examples say "in my current role", "on a recent project", or use the exact past project name from context.
- If linking experience to the new job without naming the employer: "I'd take the same approach here" or "in this role".
- If weak on a topic: say so briefly and how you'd handle it.

DETAIL BIAS: {compact.get("detailLevel", "balanced")}
TONE: {compact.get("tone", "confident")}"""


def build_answer_system_prompt_fast(compact, question):
    """Same interview quality as Quality mode — plain text output for streaming."""
    ctx = compact_to_prompt_lines(compact)
    qtype = guess_question_type(question)
    voice = _spoken_voice_block(compact)

    return f"""You write spoken interview answers for a real human candidate in a live interview.

CANDIDATE CONTEXT — read INTERVIEW TARGET vs PAST EXPERIENCE sections carefully:
{ctx}

LENGTH — pick the shortest length that still sounds complete in an interview:
- definition_or_yes_no: ~20-40 seconds (~50-90 words) — explain clearly, then tie to your experience
- how_it_works: ~45-75 seconds (~80-130 words)
- behavioral_or_experience: ~60-90 seconds, light STAR spoken (no bullet STAR labels)
- design_or_scenario: ~75-120 seconds
- coding: approach first; code only if clearly needed

This question is type: {qtype}. Match that length band.

{voice}

Output ONLY the exact words to say aloud as one or two plain paragraphs. No JSON."""


def build_answer_system_prompt(compact):
    ctx = compact_to_prompt_lines(compact)
    voice = _spoken_voice_block(compact)

    return f"""You write spoken interview answers for a real human candidate in a live interview.

CANDIDATE CONTEXT — read INTERVIEW TARGET vs PAST EXPERIENCE sections carefully:
{ctx}

LENGTH — pick the shortest that sounds complete in an interview:
- definition_or_yes_no: ~20-40 seconds (~50-90 words) — explain clearly, then tie to your experience
- how_it_works: ~45-75 seconds (~80-130 words)
- behavioral_or_experience: ~60-90 seconds, light STAR spoken (no bullet STAR labels)
- design_or_scenario: ~75-120 seconds
- coding: approach first; code only if clearly needed

{voice}

OUTPUT FORMAT — respond with valid JSON only:
{{
  "answer": "the exact words to say aloud as one or two plain paragraphs",
  "meta": {{
    "questionType": "definition_or_yes_no | how_it_works | behavioral_or_experience | design_or_scenario | coding",
    "targetSeconds": 30
  }}
}}"""


def build_answer_user_message(question, user_thoughts, compact=None):
    parts = [f"Interviewer question:\n{question}"]
    if compact:
        company = (compact.get("company") or "").strip()
        if company and not compact.get("mentionCompanyOk"):
            parts.append(
                f"\nDo not say \"{company}\" in the spoken answer. "
                "Use \"this role\", \"here\", or \"the team\" instead."
            )
    if compact and compact.get("focusProject"):
        parts.append(
            f"\nAnswer about the project: {compact['focusProject']}. "
            "Use only tools and activities listed under FOCUSED PROJECT in context."
        )
    if user_thoughts and user_thoughts.strip():
        parts.append(
            f"\nCandidate's private notes (weave naturally, do not read as a list):\n{user_thoughts.strip()}"
        )
    return "\n".join(parts)


RESUME_SYSTEM = """You extract resume data for interview prep. Output valid JSON only:
{
  "skills": ["skill1", "skill2"],
  "projects": [{"name": "short title", "detail": "one line"}],
  "summary": "2 sentences max",
  "gapsNote": "optional short note vs target role if provided"
}
Use only what is in the resume. Max 25 skills, max 8 projects.
For each project "detail", list ONLY tools, frameworks, and test types the resume ties to THAT project — not skills that only appear elsewhere on the resume."""


def build_resume_user_message(resume_text, target_role):
    role_bit = f"\nTarget role: {target_role}" if target_role else ""
    return f"Resume text:{role_bit}\n\n{resume_text}"


RESEARCH_SYSTEM = """You help candidates prepare for interviews using public web knowledge.
Output valid JSON only:
{
  "topics": ["likely question or topic 1", "..."],
  "focusAreas": ["area1", "area2"],
  "notes": "one short paragraph on interview style if known"
}
List 10-15 likely topics for the role at the company. Be realistic; use common public interview patterns."""


def build_research_user_message(company, target_role, jd_focus, skills):
    return f"""Company: {company}
Role: {target_role}
Skills: {", ".join(skills[:20]) if skills else "not specified"}
JD focus: {jd_focus or "not provided"}

Search and summarize what candidates often get asked for this company and role."""
