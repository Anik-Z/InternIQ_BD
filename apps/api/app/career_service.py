"""Phase 9: AI career development services.

Every generator has a deterministic, provider-free fallback so the platform
works without an external LLM key. When an OpenAI-compatible provider is
configured (`AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`), it is used only to
enrich coaching text — scores, scores' inputs and structure stay
deterministic and reproducible, mirroring the Phase 5 evaluation approach.

Nothing here persists data; callers (app.main) own database writes.
"""
from __future__ import annotations

import math
import re
from typing import Any

from .ai_service import provider, retrieve, tokens
from .matching import canonical_skill

# Role -> starter required skills used when no listing/explicit list is given.
ROLE_SKILL_PRESETS: dict[str, list[str]] = {
    "software engineer": ["Python", "Git", "SQL", "REST API", "Problem Solving", "Data Structures"],
    "frontend": ["HTML", "CSS", "JavaScript", "React", "Git", "REST API"],
    "backend": ["Python", "SQL", "REST API", "Git", "Docker", "Database Design"],
    "full stack": ["HTML", "CSS", "JavaScript", "React", "Node.js", "SQL", "Git"],
    "data analyst": ["SQL", "MS Excel", "Data Analysis", "Power BI", "Communication", "Statistics"],
    "data scientist": ["Python", "SQL", "Machine Learning", "Data Analysis", "Statistics", "Communication"],
    "qa": ["Manual Testing", "API Testing", "SQL", "Problem Solving", "Communication"],
    "quality assurance": ["Manual Testing", "API Testing", "SQL", "Problem Solving", "Communication"],
    "business": ["Communication", "Market Research", "MS Excel", "Business Development", "Negotiation", "Presentation"],
    "marketing": ["Digital Marketing", "Content Writing", "Social Media", "SEO", "Market Research", "MS Excel"],
    "devops": ["Linux", "Git", "Docker", "CI/CD", "Cloud Fundamentals", "Scripting"],
    "cyber": ["Networking", "Linux", "Problem Solving", "Python", "Security Fundamentals"],
    "mobile": ["Dart", "Flutter", "Git", "REST API", "UI/UX Design", "Problem Solving"],
}

RESOURCE_FALLBACK_SKILLS = ["Communication", "Problem Solving", "Git", "SQL"]


def infer_required_skills(target_role: str, explicit: list[str] | None = None,
                          listing_skills: list[str] | None = None) -> list[str]:
    """Pick required skills: listing/explicit first, then role preset, then generic."""
    picked: list[str] = []
    seen: set[str] = set()

    def add(values):
        for value in values or []:
            label = str(value).strip()
            key = canonical_skill(label)
            if label and key and key not in seen:
                seen.add(key)
                picked.append(label)

    add(listing_skills)
    add(explicit)
    if not picked:
        role = (target_role or "").lower()
        for key, skills in ROLE_SKILL_PRESETS.items():
            if key in role:
                add(skills)
                break
    if not picked:
        add(RESOURCE_FALLBACK_SKILLS)
    return picked[:20]


def analyze_skill_gap(target_role: str, required: list[str], candidate: list[str]) -> dict:
    """Explainable skill-gap snapshot for a role."""
    candidate_keys = {canonical_skill(s) for s in candidate or [] if str(s).strip()}
    matched = [s for s in required if canonical_skill(s) in candidate_keys]
    missing = [s for s in required if canonical_skill(s) not in candidate_keys]
    readiness = round(len(matched) / len(required) * 100) if required else None
    priorities = [
        {"skill": skill, "priority": "high" if index < 2 else "medium",
         "order": index + 1,
         "reason": "Core requirement not evidenced in your profile or CV." if index < 2
         else "Supporting requirement not evidenced yet."}
        for index, skill in enumerate(missing)
    ]
    return {
        "target_role": target_role,
        "required_skills": required,
        "matched_skills": matched,
        "missing_skills": missing,
        "skills_ready_percent": readiness,
        "priorities": priorities,
        "summary": (
            f"You evidence {len(matched)} of {len(required)} required skills for {target_role}."
            + (f" Focus first on: {', '.join(s for s in missing[:3])}." if missing
               else " No gaps against the listed requirements — deepen depth and portfolio evidence.")
        ),
    }


def recommend_resources(missing_skills: list[str], resources: list[dict[str, Any]],
                        limit: int = 5) -> list[dict[str, Any]]:
    """Rank approved learning resources by lexical overlap with missing skills."""
    if not missing_skills or not resources:
        return []
    query = " ".join(missing_skills)
    query_terms = set(tokens(query))
    scored = []
    for res in resources:
        body = " ".join(str(res.get(field) or "") for field in
                        ("title", "description", "category", "skill_level"))
        body += " " + " ".join(res.get("skills") or [])
        body_tokens = set(tokens(body))
        overlap = query_terms & body_tokens
        direct = [s for s in missing_skills
                  if s.lower() in " ".join(res.get("skills") or []).lower()
                  or s.lower() in (res.get("title") or "").lower()
                  or s.lower() in (res.get("description") or "").lower()]
        score = len(direct) * 3 + len(overlap)
        if score > 0:
            scored.append((score, {**res, "matched_skills": direct or sorted(overlap)[:4]}))
    scored.sort(key=lambda item: (-item[0], str(item[1].get("title") or "")))
    # If nothing overlaps lexically, fall back to a stable general ordering.
    if not scored:
        return [{**res, "matched_skills": []} for res in resources[:limit]]
    return [item[1] for item in scored[:limit]]


def _resource_ids_for(skill: str, resources: list[dict[str, Any]]) -> list[str]:
    return [str(r["id"]) for r in recommend_resources([skill], resources, limit=3)]


def _llm_note(system: str, user: str) -> str | None:
    if not provider.configured:
        return None
    try:
        return provider.complete(system, user, 320)
    except RuntimeError:
        return None


def build_roadmap(target_role: str, candidate_skills: list[str], required_skills: list[str],
                  horizon_weeks: int, resources: list[dict[str, Any]] | None = None) -> dict:
    """Generate a phased roadmap. Structure is deterministic; LLM may enrich summary."""
    resources = resources or []
    weeks = max(2, min(int(horizon_weeks or 8), 24))
    gap = analyze_skill_gap(target_role, required_skills, candidate_skills)
    matched, missing = gap["matched_skills"], gap["missing_skills"]
    focus_pool = missing or matched[:3] or ["Portfolio presentation"]
    milestones: list[dict[str, Any]] = []

    def add_milestone(phase_no: int, title: str, start_week: int, end_week: int,
                      skills: list[str], objectives: list[str], actions: list[str], deliverable: str):
        milestone = {
            "phase": phase_no, "title": title, "start_week": start_week, "end_week": end_week,
            "focus_skills": skills, "objectives": objectives, "actions": actions,
            "deliverable": deliverable,
            "resource_ids": sorted({rid for skill in skills for rid in _resource_ids_for(skill, resources)}),
            "completed": False,
        }
        milestones.append(milestone)

    chunk = max(1, math.ceil(len(focus_pool) / 2))
    first_skills, second_skills = focus_pool[:chunk], focus_pool[chunk:] or focus_pool[:1]

    practice_objectives = (
        [f"Apply {skill} in a realistic mini-task" for skill in second_skills]
        + [f"Reinforce {first_skills[0]}"]
    )
    practice_actions = [
        "Build a small feature or analysis end-to-end", "Ask for feedback from a peer or mentor",
        "Log errors and how you resolved them",
    ]
    interview_objectives = [
        f"Answer role-specific questions about {target_role}",
        "Practise structured behavioural answers",
    ]
    interview_actions = [
        "Run one mock interview in InternIQ BD", "Complete one skill assessment for your weakest gap",
        "Review feedback and revise answers",
    ]

    if weeks >= 4:
        p1_end = max(1, math.floor(weeks * 0.3))
        p2_end = max(p1_end + 1, math.floor(weeks * 0.55))
        p3_end = max(p2_end + 1, min(weeks - 1, math.floor(weeks * 0.75)))
        phases = [
            ("Foundation", 1, p1_end, first_skills,
             [f"Build working knowledge of {skill}" for skill in first_skills],
             [f"Complete one focused learning resource for {skill}" for skill in first_skills]
             + ["Write short notes you can reuse for interview answers"],
             "A one-page skill notes sheet and a small practice exercise per skill"),
            ("Applied practice", p1_end + 1, p2_end, second_skills + first_skills[:1],
             practice_objectives, practice_actions,
             "One working mini-project that demonstrates the target skills"),
            ("Portfolio & evidence", p2_end + 1, p3_end, focus_pool[:3],
             ["Turn your practice into evidence a recruiter can verify", "Present your work clearly and concisely"],
             ["Polish a CV section and a project README",
              "Prepare a 60-second walkthrough of your strongest project"],
             "Updated CV + portfolio README and a 60-second project walkthrough"),
            ("Interview readiness", p3_end + 1, weeks, focus_pool[:3],
             interview_objectives, interview_actions,
             "Mock interview score and an assessment result in your progress dashboard"),
        ]
    elif weeks == 3:
        phases = [
            ("Foundation", 1, 1, first_skills,
             [f"Build working knowledge of {skill}" for skill in first_skills],
             [f"Complete one focused learning resource for {skill}" for skill in first_skills],
             "Skill notes sheet and a small practice exercise"),
            ("Applied practice", 2, 2, second_skills + first_skills[:1], practice_objectives, practice_actions,
             "One working mini-project that demonstrates the target skills"),
            ("Portfolio & interview readiness", 3, 3, focus_pool[:3],
             interview_objectives + ["Polish your CV and project evidence"],
             interview_actions + ["Prepare a 60-second walkthrough of your strongest project"],
             "Updated CV, mock interview score and assessment result"),
        ]
    else:  # 2 weeks
        phases = [
            ("Foundation", 1, 1, first_skills,
             [f"Build working knowledge of {skill}" for skill in first_skills],
             [f"Complete one focused learning resource for {skill}" for skill in first_skills]
             + ["Write short notes you can reuse for interview answers"],
             "Skill notes sheet and a small practice exercise"),
            ("Applied practice & interview readiness", 2, 2, second_skills + first_skills[:1],
             practice_objectives + interview_objectives,
             practice_actions + interview_actions,
             "Mini-project, mock interview score and assessment result"),
        ]

    for index, (title, start, end, skills, objectives, actions, deliverable) in enumerate(phases, start=1):
        add_milestone(index, title, start, end, skills, objectives, actions, deliverable)

    summary = (
        f"{weeks}-week roadmap for {target_role}. "
        f"You currently evidence {len(matched)}/{len(required_skills)} required skills "
        f"({gap['skills_ready_percent'] if gap['skills_ready_percent'] is not None else 0}% readiness). "
        + (f"Priority gaps: {', '.join(missing)}. " if missing else "No listed gaps — focus on depth. ")
        + "Each milestone lists concrete actions and a deliverable."
    )
    note = _llm_note(
        "You are a careful career coach. Do not invent company facts, salaries or deadlines. "
        "Give a short, practical coaching note (max 80 words) based on the roadmap data.",
        f"ROLE: {target_role}\nMATCHED: {', '.join(matched)}\nMISSING: {', '.join(missing)}\nWEEKS: {weeks}",
    )
    source = "deterministic_fallback"
    if note:
        summary = f"{summary}\n\nCoach's note: {note.strip()}"
        source = "llm_enriched"
    return {
        "target_role": target_role, "horizon_weeks": weeks,
        "current_skills": sorted({str(s) for s in candidate_skills if str(s).strip()}),
        "required_skills": required_skills, "matched_skills": matched, "missing_skills": missing,
        "readiness_percent": gap["skills_ready_percent"], "priorities": gap["priorities"],
        "milestones": milestones, "summary": summary, "source": source,
    }


def build_study_plan(target_role: str, duration_days: int, daily_minutes: int,
                     focus_skills: list[str], matched_skills: list[str],
                     resources: list[dict[str, Any]] | None = None) -> dict:
    """Generate a day-by-day study plan. Structure is deterministic; LLM may add a tip."""
    resources = resources or []
    days = max(1, min(int(duration_days or 14), 30))
    minutes = max(15, min(int(daily_minutes or 60), 240))
    pool = [s for s in focus_skills if str(s).strip()] or [s for s in matched_skills if str(s).strip()] or ["Role fundamentals"]
    tasks = []
    for day in range(1, days + 1):
        skill = pool[(day - 1) % len(pool)]
        resource_ids = _resource_ids_for(skill, resources)
        is_checkpoint = day % 7 == 0 and day != days
        is_final = day == days
        if is_final:
            task_type = "review"
            title = f"Final revision & mock interview for {target_role}"
            description = (f"Review your notes on {', '.join(pool[:4])}, run one mock interview, "
                           "and complete a skill assessment for your weakest area.")
        elif is_checkpoint:
            task_type = "checkpoint"
            title = f"Weekly checkpoint: consolidate {skill}"
            description = (f"Re-do one practice task from earlier this week and answer 3 self-test "
                           f"questions on {skill} without notes.")
        else:
            pattern = ["learn", "practice", "build"][(day - 1) % 3]
            if pattern == "learn":
                task_type = "learn"
                title = f"Learn: {skill}"
                description = (f"Spend {minutes} minutes on the recommended material for {skill}. "
                               "Write 3 key takeaways in your own words.")
            elif pattern == "practice":
                task_type = "practice"
                title = f"Practice: {skill}"
                description = (f"Solve one focused exercise using {skill}. Log what was hard and why.")
            else:
                task_type = "build"
                title = f"Apply: {skill}"
                description = (f"Add a small feature or example using {skill} to your practice project.")
        tasks.append({
            "day": day, "title": title, "focus_skill": skill, "task_type": task_type,
            "description": description, "estimated_minutes": minutes,
            "resource_ids": resource_ids, "done": False, "completed_at": None,
        })
    tip = _llm_note(
        "You are a disciplined study coach. Give one practical study tip (max 60 words). "
        "Do not promise outcomes or invent resources.",
        f"ROLE: {target_role}\nDAYS: {days}\nDAILY_MINUTES: {minutes}\nFOCUS: {', '.join(pool)}",
    )
    source = "deterministic_fallback"
    coaching_tip = (f"Keep each session focused: {minutes} minutes, one skill, one tangible output. "
                    "Mark tasks done as you go so your progress stays accurate.")
    if tip:
        coaching_tip = tip.strip()
        source = "llm_enriched"
    return {
        "title": f"{days}-day study plan for {target_role}",
        "target_role": target_role, "duration_days": days, "daily_minutes": minutes,
        "focus_skills": pool, "tasks": tasks, "coaching_tip": coaching_tip, "source": source,
    }


# ----------------------------- Skill assessments -----------------------------

QUESTION_BANK: dict[str, list[dict[str, Any]]] = {
    "python": [
        {"prompt": "What is the difference between a Python list and a tuple?",
         "expected_keywords": ["mutable", "immutable", "order", "syntax"],
         "rubric": "Mentions mutability difference and appropriate use case.",
         "model_answer": "Lists are mutable (can change after creation); tuples are immutable, often used for fixed records and dict keys."},
        {"prompt": "How do you handle exceptions in Python, and why is a bare except discouraged?",
         "expected_keywords": ["try", "except", "specific", "error"],
         "rubric": "Explains try/except and why catching specific exceptions matters.",
         "model_answer": "Use try/except with specific exception types; a bare except hides bugs and catches system-exiting errors."},
        {"prompt": "Explain what a dictionary comprehension does with an example.",
         "expected_keywords": ["dict", "key", "value", "loop"],
         "rubric": "Describes concise key:value construction from an iterable.",
         "model_answer": "{k: v for k, v in pairs} builds a dictionary in one expression from an iterable of pairs."},
        {"prompt": "What is the difference between `==` and `is` in Python?",
         "expected_keywords": ["equality", "identity", "value", "object"],
         "rubric": "Distinguishes value equality from object identity.",
         "model_answer": "`==` compares values; `is` checks whether both names refer to the same object."},
    ],
    "javascript": [
        {"prompt": "What is the difference between `let`, `const` and `var`?",
         "expected_keywords": ["block", "scope", "reassign", "hoisting"],
         "rubric": "Covers block scoping and reassignment.",
         "model_answer": "`let` is block-scoped and reassignable, `const` is block-scoped and not reassignable, `var` is function-scoped."},
        {"prompt": "Explain how promises and async/await work together.",
         "expected_keywords": ["promise", "await", "async", "asynchronous"],
         "rubric": "Explains async/await as syntax over promises.",
         "model_answer": "An async function returns a promise; `await` pauses inside it until the awaited promise settles."},
        {"prompt": "What does `===` check compared to `==`?",
         "expected_keywords": ["strict", "type", "comparison", "equality"],
         "rubric": "Strict equality including type.",
         "model_answer": "`===` compares value and type without coercion; `==` performs type coercion."},
    ],
    "react": [
        {"prompt": "What problem do React hooks like useState solve?",
         "expected_keywords": ["state", "function", "component", "rerender"],
         "rubric": "Explains local state in function components.",
         "model_answer": "useState lets function components hold state and trigger re-renders when it changes."},
        {"prompt": "Why should list items in React have stable `key` props?",
         "expected_keywords": ["reconciliation", "identity", "list", "reuse"],
         "rubric": "Mentions reconciliation and stable identity.",
         "model_answer": "Keys help React match elements between renders so it can preserve or update them correctly."},
        {"prompt": "How would you fetch data from an API inside a component?",
         "expected_keywords": ["useeffect", "fetch", "loading", "error"],
         "rubric": "Mentions useEffect/fetch and loading/error states.",
         "model_answer": "Use useEffect to call fetch, track loading and error state, and guard state updates after unmount."},
    ],
    "sql": [
        {"prompt": "What is the difference between INNER JOIN and LEFT JOIN?",
         "expected_keywords": ["matching", "all rows", "null", "left"],
         "rubric": "Explains preserved rows on the left for LEFT JOIN.",
         "model_answer": "INNER JOIN returns only matching rows; LEFT JOIN keeps every left-table row and fills NULLs when there is no match."},
        {"prompt": "How would you find the second highest salary in a table?",
         "expected_keywords": ["order", "limit", "offset", "distinct"],
         "rubric": "Describes ordering and limiting/offset or subquery.",
         "model_answer": "SELECT DISTINCT salary FROM employees ORDER BY salary DESC LIMIT 1 OFFSET 1;"},
        {"prompt": "What does GROUP BY do and when is HAVING used?",
         "expected_keywords": ["aggregate", "group", "filter", "count"],
         "rubric": "Groups rows for aggregates; HAVING filters groups.",
         "model_answer": "GROUP BY collapses rows for aggregates; HAVING filters aggregated groups after grouping."},
    ],
    "communication": [
        {"prompt": "How would you explain a technical problem to a non-technical stakeholder?",
         "expected_keywords": ["simple", "impact", "jargon", "outcome"],
         "rubric": "Focus on plain language, impact and next steps.",
         "model_answer": "Avoid jargon, describe the impact and what you are doing about it, and confirm understanding."},
        {"prompt": "Describe how you would give a teammate constructive feedback.",
         "expected_keywords": ["specific", "example", "behavior", "respect"],
         "rubric": "Specific, behaviour-focused, respectful feedback.",
         "model_answer": "Use specific examples, describe the behaviour rather than the person, and agree on a next step."},
    ],
    "data analysis": [
        {"prompt": "How do you decide whether a data finding is reliable?",
         "expected_keywords": ["sample", "source", "bias", "verify"],
         "rubric": "Mentions data quality, sample size and bias checks.",
         "model_answer": "Check the source and collection method, sample size, missing data and possible bias before trusting the result."},
        {"prompt": "Explain the difference between correlation and causation with an example.",
         "expected_keywords": ["relationship", "causes", "confounding", "example"],
         "rubric": "Clearly distinguishes association from cause.",
         "model_answer": "Correlation means two variables move together; causation requires evidence one causes the other and rules out confounders."},
    ],
    "manual testing": [
        {"prompt": "What is the difference between a test case and a test scenario?",
         "expected_keywords": ["high level", "steps", "expected", "detail"],
         "rubric": "Scenario is high-level; test case has steps and expected result.",
         "model_answer": "A test scenario is a high-level thing to verify; a test case documents detailed steps, data and expected results."},
        {"prompt": "How do you write a clear bug report?",
         "expected_keywords": ["steps", "expected", "actual", "environment"],
         "rubric": "Includes reproduction steps, expected vs actual, environment.",
         "model_answer": "Include a clear title, environment, reproduction steps, expected and actual result, and evidence such as screenshots or logs."},
    ],
    "git": [
        {"prompt": "What is the difference between `git fetch` and `git pull`?",
         "expected_keywords": ["merge", "remote", "download", "working"],
         "rubric": "Fetch downloads; pull fetches and integrates.",
         "model_answer": "`git fetch` downloads remote changes without touching your work; `git pull` fetches then merges/rebases into your branch."},
        {"prompt": "How would you undo a commit that was already pushed?",
         "expected_keywords": ["revert", "history", "safe", "reset"],
         "rubric": "Prefers git revert for shared history.",
         "model_answer": "Use `git revert` to create a new commit that reverses the change; avoid rewriting shared history with reset."},
    ],
    "marketing": [
        {"prompt": "How would you measure the success of a small social media campaign?",
         "expected_keywords": ["reach", "engagement", "conversion", "metric"],
         "rubric": "Names relevant metrics and a goal.",
         "model_answer": "Define a goal such as leads, then track reach, engagement and conversion against a baseline."},
    ],
    "api": [
        {"prompt": "What makes a REST API well designed?",
         "expected_keywords": ["resource", "status", "validation", "consistent"],
         "rubric": "Mentions resource naming, status codes, validation and consistency.",
         "model_answer": "Clear resources, correct HTTP methods/status codes, input validation, consistent errors and predictable versioning."},
        {"prompt": "How would you debug an API endpoint that returns a 500 error?",
         "expected_keywords": ["logs", "reproduce", "stack", "validation"],
         "rubric": "Mentions reproducing, reading logs and checking inputs.",
         "model_answer": "Reproduce with the failing request, inspect server logs/traceback, check input validation, and fix the root cause before adding a regression test."},
    ],
}

GENERIC_TEMPLATES = [
    {"prompt": "In your own words, explain the most important concept you know in {skill} and give an example.",
     "expected_keywords": ["example", "concept", "because", "use"],
     "rubric": "Demonstrates understanding with a concrete example.",
     "model_answer": "A strong answer defines the concept, explains why it matters and gives a concrete example."},
    {"prompt": "Describe a practical task you would complete using {skill} for a {role} role.",
     "expected_keywords": ["step", "result", "task", "role"],
     "rubric": "Shows a practical workflow and outcome.",
     "model_answer": "Outline the goal, the steps you would take, the tools you would use and how you'd verify the result."},
    {"prompt": "What is a common mistake beginners make in {skill}, and how would you avoid it?",
     "expected_keywords": ["mistake", "avoid", "check", "practice"],
     "rubric": "Names a realistic pitfall and mitigation.",
     "model_answer": "Name a specific pitfall, explain the consequence and describe the habit or check that prevents it."},
    {"prompt": "How would you keep improving your {skill} skills after this assessment?",
     "expected_keywords": ["practice", "project", "feedback", "learn"],
     "rubric": "Describes deliberate practice and feedback.",
     "model_answer": "Set a small weekly goal, build a project, get feedback and review what did not work."},
    {"prompt": "Which tool or workflow do you associate with {skill}, and why is it useful?",
     "expected_keywords": ["tool", "workflow", "useful", "because"],
     "rubric": "Names a relevant tool and justifies its use.",
     "model_answer": "Name a tool used for the skill, describe the workflow step it supports and the benefit it provides."},
    {"prompt": "A task in {skill} is failing for a {role}. Walk through how you would diagnose it.",
     "expected_keywords": ["reproduce", "check", "logs", "fix"],
     "rubric": "Shows a structured debugging or diagnosis process.",
     "model_answer": "Reproduce the issue, inspect logs or inputs, isolate the cause, apply a fix and verify it with a test."},
    {"prompt": "Explain a trade-off you might make when applying {skill} in a real project.",
     "expected_keywords": ["trade-off", "time", "quality", "constraint"],
     "rubric": "Identifies a realistic trade-off and how to decide.",
     "model_answer": "Describe a constraint such as time or complexity, the options available and how you would choose based on impact."},
    {"prompt": "What evidence would convince an interviewer that you can apply {skill}?",
     "expected_keywords": ["project", "result", "example", "measure"],
     "rubric": "Points to concrete, verifiable evidence.",
     "model_answer": "A concrete project example with your contribution, the decisions you made and a measurable or observable result."},
]

DIFFICULTY_COUNTS = {"basic": 3, "beginner": 3, "intermediate": 4, "advanced": 5}


def _question_bank_for(skill: str) -> list[dict[str, Any]]:
    key = (skill or "").lower()
    for bank_key, items in QUESTION_BANK.items():
        if bank_key in key or key in bank_key:
            return items
    return []


def build_assessment(target_role: str, skill: str, difficulty: str, count: int) -> list[dict[str, Any]]:
    """Build deterministic assessment questions with hidden rubric metadata."""
    bank = _question_bank_for(skill)
    templates = list(bank) if bank else []
    generic = [dict(t, prompt=t["prompt"].format(skill=skill, role=target_role)) for t in GENERIC_TEMPLATES]
    pool = templates + generic
    # Advanced assessments add a second vocabulary layer for deeper answers.
    count = max(3, min(int(count or DIFFICULTY_COUNTS.get(difficulty, 4)), 8))
    questions = []
    for index in range(count):
        base = pool[index % len(pool)]
        questions.append({
            "id": f"q{index + 1}",
            "prompt": base["prompt"],
            "question_type": "short_answer",
            "points": 10,
            "expected_keywords": list(base["expected_keywords"]),
            "rubric": base["rubric"],
            "model_answer": base["model_answer"],
        })
    return questions


def public_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip answer keys and rubric details before sending to the student."""
    return [{"id": q["id"], "prompt": q["prompt"], "question_type": q.get("question_type", "short_answer"),
             "points": q.get("points", 10)} for q in questions]


def grade_assessment(questions: list[dict[str, Any]], answers: list[str],
                     target_role: str = "", skill: str = "") -> dict:
    """Score answers against expected-keyword rubrics; never length alone."""
    rows = []
    total_awarded = 0
    total_possible = 0
    keyword_hits = 0
    keyword_total = 0
    for question, raw_answer in zip(questions, answers):
        answer = (raw_answer or "").strip()
        lowered = answer.lower()
        answer_tokens = tokens(answer)
        keywords = [str(k).lower() for k in question.get("expected_keywords") or []]
        matched = []
        for keyword in keywords:
            if keyword in lowered or any(tok == keyword or keyword in tok for tok in answer_tokens):
                matched.append(keyword)
        keyword_total += len(keywords)
        keyword_hits += len(matched)
        points = int(question.get("points") or 10)
        total_possible += points
        if not answer:
            awarded = 0
        else:
            coverage = len(matched) / len(keywords) if keywords else 0.0
            depth = min(1.0, len(answer_tokens) / 20)
            awarded = round(points * (0.8 * coverage + 0.2 * depth))
        awarded = max(0, min(points, awarded))
        total_awarded += awarded
        if awarded >= points * 0.8:
            feedback = "Strong answer covering the key rubric points."
        elif awarded >= points * 0.5:
            feedback = "Partly correct — add the missing key points:" if keywords else "Partly complete."
            missing = [k for k in keywords if k not in matched]
            if missing:
                feedback += " " + ", ".join(missing) + "."
        elif answer:
            feedback = "Answer is too thin or misses the rubric. Review the model answer and try again."
        else:
            feedback = "No answer submitted."
        rows.append({
            "question_id": question.get("id"), "prompt": question.get("prompt"),
            "score": awarded, "max_score": points,
            "matched_keywords": matched,
            "missing_keywords": [k for k in keywords if k not in matched],
            "feedback": feedback,
            "model_answer": question.get("model_answer", ""),
        })
    percent = round(total_awarded / total_possible * 100) if total_possible else 0
    if percent >= 80:
        level, status = "advanced", "proficient"
    elif percent >= 55:
        level, status = "intermediate", "practicing"
    elif percent >= 30:
        level, status = "developing", "learning"
    else:
        level, status = "beginner", "not_started"
    keyword_coverage = round(keyword_hits / keyword_total * 100) if keyword_total else None
    strengths = [r["prompt"] for r in rows if r["max_score"] and r["score"] >= r["max_score"] * 0.8][:3]
    improvements = [r["prompt"] for r in rows if r["max_score"] and r["score"] < r["max_score"] * 0.5][:3]
    summary = (
        f"Score {percent}% ({level}). "
        + (f"Keyword coverage {keyword_coverage}%. " if keyword_coverage is not None else "")
        + ("Strengths: " + "; ".join(strengths) + ". " if strengths else "")
        + ("Improve: " + "; ".join(improvements) + "." if improvements else "Keep practising to sustain this level.")
    )
    source = "deterministic_rubric"
    note = _llm_note(
        "You are a fair skills assessor. Give two short, concrete improvement suggestions "
        "(max 70 words) from the score breakdown. Do not judge identity or background.",
        f"ROLE: {target_role}\nSKILL: {skill}\nLEVEL: {level}\nRESULTS: " + "; ".join(
            f"{r['score']}/{r['max_score']} {r['prompt']}" for r in rows),
    )
    if note:
        summary = f"{summary}\n\nCoach's note: {note.strip()}"
        source = "llm_enriched"
    return {
        "score": percent, "level": level, "status_recommendation": status,
        "keyword_coverage_percent": keyword_coverage,
        "question_feedback": rows,
        "summary": summary,
        "evaluation_type": source,
        "rubric": ["keyword/rubric coverage (80%)", "answer depth (20%)"],
        "scoring_note": ("Deterministic rubric scoring checks expected concepts per question. "
                         "Keyword matching can miss equivalent wording, so review model answers."),
    }


def progress_level(mastery: int) -> str:
    if mastery >= 80:
        return "proficient"
    if mastery >= 55:
        return "practicing"
    if mastery >= 25:
        return "learning"
    return "not_started"
