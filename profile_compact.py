import re

from llm_config import JD_MAX_CHARS


def _split_lines(text):
    if not text:
        return []
    return [s.strip() for s in re.split(r"[,;\n]+", text) if s.strip()]


def _tokenize(text):
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _score_match(question_tokens, text):
    if not text:
        return 0
    text_tokens = _tokenize(text)
    if not text_tokens:
        return 0
    return len(question_tokens & text_tokens)


def _project_acronyms(name):
    if not name:
        return set()
    acronyms = set()
    for m in re.finditer(r"\(([A-Za-z]{2,12})\)", name):
        acronyms.add(m.group(1).lower())
    words = re.findall(r"[A-Za-z]{2,}", name)
    if len(words) >= 2:
        initials = "".join(w[0] for w in words if w[0].isalpha())
        if 2 <= len(initials) <= 12:
            acronyms.add(initials.lower())
    if len(words) == 1 and 2 <= len(words[0]) <= 12:
        acronyms.add(words[0].lower())
    return acronyms


def question_asks_about_interview_company(question, company=""):
    q = (question or "").lower()
    co = (company or "").strip().lower()
    if co and co in q and re.search(r"\bwhy\b", q):
        return True
    return bool(
        re.search(
            r"\b(?:why (?:do you want to|are you interested in|join)|"
            r"why this company|why (?:us|them)|"
            r"what (?:do you know|attracts you) about (?:us|the company|our company)|"
            r"tell me about (?:the company|our company)|"
            r"why (?:this role|the role) at)\b",
            q,
        )
    )


def scrub_interview_company_from_answer(text, company, allow_mention=False):
    """Remove interview employer name from spoken answer when not a 'why join' question."""
    if not text or not company or allow_mention:
        return text
    co = re.escape(company.strip())
    if not co:
        return text
    replacements = [
        (rf"\bat\s+{co}\b", "in this role"),
        (rf"\bfor\s+{co}\b", "for this role"),
        (rf"\bwith\s+{co}\b", "with the team"),
        (rf"\bjoining\s+{co}\b", "joining the team"),
        (rf"\bto\s+{co}\b", "to this team"),
        (rf"\bfrom\s+{co}\b", "from this team"),
        (rf"\b{co}\b", "the team"),
    ]
    out = text
    for pattern, repl in replacements:
        out = re.sub(pattern, repl, out, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", out).strip()


def _is_project_specific_question(question):
    q = (question or "").lower()
    return bool(
        re.search(
            r"\b(your role|role in|on the .+ project|about (the )?project|"
            r"project (you|at|in)|worked on|tell me about .+ project|"
            r"experience (on|with|in) .+ project)\b",
            q,
        )
    )


def _find_focus_project(question, projects):
    if not projects:
        return None
    q_lower = (question or "").lower()
    q_tokens = _tokenize(question)
    best_score = 0
    best = None
    for p in projects:
        if isinstance(p, str):
            p = {"name": "Project", "detail": p}
        name = (p.get("name") or "").strip()
        detail = (p.get("detail") or "").strip()
        blob = f"{name} {detail}"
        score = _score_match(q_tokens, blob)
        name_lower = name.lower()
        if name_lower and name_lower in q_lower:
            score += 8
        for acr in _project_acronyms(name):
            if acr in q_tokens or re.search(rf"\b{re.escape(acr)}\b", q_lower):
                score += 12
        if score > best_score:
            best_score = score
            best = p
    if best_score < 2:
        return None
    return best


def _parse_project_clarifications(text):
    """Lines like 'ProjectName | extra facts' or 'ProjectName: extra facts'."""
    out = {}
    if not text:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            key, _, note = line.partition("|")
        elif ":" in line:
            key, _, note = line.partition(":")
        else:
            continue
        key = key.strip().lower()
        note = note.strip()
        if key and note:
            out[key] = note
    return out


def _clarification_for_project(clarifications, project):
    if not clarifications or not project:
        return ""
    name = (project.get("name") or "").strip().lower()
    if name in clarifications:
        return clarifications[name]
    for key, note in clarifications.items():
        if key in name or name.startswith(key):
            return note
        for acr in _project_acronyms(project.get("name") or ""):
            if key == acr:
                return note
    return ""


def build_compact(profile, question):
    question = question or ""
    q_tokens = _tokenize(question)

    manual_skills = _split_lines(profile.get("manualSkills") or "")
    resume = profile.get("resume") or {}
    resume_skills = resume.get("skills") or []
    if isinstance(resume_skills, str):
        resume_skills = _split_lines(resume_skills)

    skills = []
    seen = set()
    for s in resume_skills + manual_skills:
        key = s.lower()
        if key and key not in seen:
            seen.add(key)
            skills.append(s)
    skills = skills[:30]

    projects = resume.get("projects") or []
    if isinstance(projects, str):
        projects = [{"name": "Experience", "detail": projects}]

    scored_projects = []
    for p in projects:
        if isinstance(p, str):
            p = {"name": "Project", "detail": p}
        blob = f"{p.get('name', '')} {p.get('detail', '')}"
        scored_projects.append((_score_match(q_tokens, blob), p))
    scored_projects.sort(key=lambda x: x[0], reverse=True)
    all_projects = [p for _, p in scored_projects]

    clarifications = _parse_project_clarifications(profile.get("projectClarifications") or "")
    project_q = _is_project_specific_question(question)
    focus = _find_focus_project(question, projects) if project_q or question else None
    if not focus and question:
        focus = _find_focus_project(question, projects)

    if focus:
        extra = _clarification_for_project(clarifications, focus)
        if extra:
            focus = {
                **focus,
                "detail": f"{focus.get('detail', '').strip()} | Candidate notes: {extra}".strip(" |"),
            }
        top_projects = [focus]
    else:
        top_projects = all_projects[:2]

    research = profile.get("research") or {}
    topics = list(research.get("topics") or [])
    if isinstance(topics, str):
        topics = _split_lines(topics)

    manual_q = research.get("manualQuestions") or ""
    if manual_q:
        for line in manual_q.split("\n"):
            line = line.strip()
            if line and line not in topics:
                topics.append(line)

    scored_topics = [(_score_match(q_tokens, t), t) for t in topics]
    scored_topics.sort(key=lambda x: x[0], reverse=True)
    research_hints = [t for _, t in scored_topics[:3]]
    if not research_hints and topics:
        research_hints = topics[:3]

    jd = (profile.get("jd") or "").strip()
    jd_focus = jd[:JD_MAX_CHARS] if jd else ""

    style = profile.get("style") or {}
    applying_company = (profile.get("company") or "").strip()

    return {
        "profileName": profile.get("profileName") or "",
        "currentRole": profile.get("currentRole") or "",
        "targetRole": profile.get("targetRole") or "",
        "company": applying_company,
        "mentionCompanyOk": question_asks_about_interview_company(question, applying_company),
        "yearsExperience": profile.get("yearsExperience") or "",
        "skills": skills,
        "projects": top_projects,
        "focusProject": (focus.get("name") if focus else "") or "",
        "projectQuestion": project_q or bool(focus),
        "researchHints": research_hints,
        "jdFocus": jd_focus,
        "tone": style.get("tone") or "confident",
        "detailLevel": style.get("detailLevel") or "balanced",
        "opener": style.get("opener") or "",
        "avoidPhrases": style.get("avoidPhrases") or "",
        "resumeSummary": (resume.get("summary") or "")[:400],
    }


def guess_question_type(question):
    q = (question or "").lower()
    if re.search(r"\b(code|algorithm|complexity|implement|write a function|leetcode)\b", q):
        return "coding"
    if re.search(
        r"\b(tell me about|describe a time|experience when|conflict|challenge you|situation where|"
        r"your role|role in|what was your role|worked on)\b",
        q,
    ):
        return "behavioral_or_experience"
    if re.search(r"\b(how would you|design|approach to test|strategy|scenario)\b", q):
        return "design_or_scenario"
    if re.search(r"\b(how does|how do|explain how|walk me through|difference between|vs\.?)\b", q):
        return "how_it_works"
    if re.search(r"\b(what is|what are|define|meaning of|yes or no|have you used)\b", q):
        return "definition_or_yes_no"
    return "how_it_works"


def _skills_absent_from_project_detail(skills, project_detail):
    """Skills in profile that do not appear in this project's facts text."""
    detail_tokens = _tokenize(project_detail)
    absent = []
    for skill in skills or []:
        skill_tokens = _tokenize(skill)
        if not skill_tokens:
            continue
        if not (skill_tokens <= detail_tokens or skill_tokens & detail_tokens):
            absent.append(skill)
    return absent[:15]


def compact_to_prompt_lines(compact):
    skills_list = (compact.get("skills") or [])[:30]
    skills = ", ".join(skills_list[:12])
    projects = compact.get("projects") or []
    focus_name = (compact.get("focusProject") or "").strip()
    project_question = compact.get("projectQuestion")

    applying_company = (compact.get("company") or "").strip()
    applying_role = (compact.get("targetRole") or "").strip()

    company_ok = compact.get("mentionCompanyOk")
    company_speech = (
        "You may say the company name once if the question is clearly about joining them."
        if company_ok
        else (
            f"DO NOT say the employer name '{applying_company}' (or any shortened form) in the spoken answer. "
            "The interviewer already knows who they work for. Use 'this role', 'here', or 'the team' instead. "
            "Do not end with 'at [employer]' or 'for [employer]'."
        )
    )
    lines = [
        "=== INTERVIEW TARGET (background only — not past employer) ===",
        f"Role applying for: {applying_role or '?'}",
        f"Employer name (PRIVATE — for your context only): {applying_company or '?'}",
        "CRITICAL: The candidate has NOT worked at this employer unless it appears under PAST PROJECTS below.",
        "Never imply past employment at the interview employer.",
        company_speech,
        "",
        "=== PAST EXPERIENCE ONLY (cite examples from here) ===",
        f"Current/most recent role: {compact.get('currentRole') or '?'}",
        f"Years experience: {compact.get('yearsExperience') or '?'}",
    ]

    if focus_name and projects:
        p = projects[0] if isinstance(projects[0], dict) else {"name": focus_name, "detail": str(projects[0])}
        name = (p.get("name") or focus_name).strip()
        detail = (p.get("detail") or "").strip()
        absent = _skills_absent_from_project_detail(skills_list, detail)
        lines.extend([
            f"=== FOCUSED PROJECT: {name} (question is about THIS project) ===",
            f"Facts for this project only: {detail[:500] or '(no detail — stay high level, no invented tools)'}",
            "TOOL RULE: Mention only tools, frameworks, and test types named in that project's facts line above.",
        ])
        if absent:
            lines.append(
                "Profile skills not named in this project's facts (do NOT attribute to this project): "
                + ", ".join(absent)
            )
        elif skills:
            lines.append(
                f"Broader profile skills (only use for this answer if they appear in the facts line above): {skills}"
            )
    else:
        proj_bits = []
        for p in projects[:2]:
            if isinstance(p, dict):
                pname = (p.get("name") or "").strip()
                pdetail = (p.get("detail") or "").strip()
                proj_bits.append(f"{pname}: {pdetail}"[:200] if pname else pdetail[:200])
        proj_str = " | ".join(proj_bits) if proj_bits else "(none listed — use generic phrasing, no employer names)"
        lines.append(f"Past projects: {proj_str}")
        if skills:
            lines.append(f"Skills: {skills}")
    if compact.get("resumeSummary"):
        lines.append(f"Resume summary: {compact['resumeSummary'][:250]}")
    if compact.get("jdFocus"):
        lines.append(
            f"Job description (background only — do not quote the employer name from here in the answer): "
            f"{compact['jdFocus'][:250]}"
        )
    return "\n".join(ln for ln in lines if ln)
