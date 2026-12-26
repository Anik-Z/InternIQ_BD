"""Phase 10: deterministic assessment and AI mock-interview services.

All grading is deterministic and provider-free. The optional OpenAI-compatible
provider (`AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`) is only used for a short
coaching note in interview reports, and never receives raw answers. Every
function here is pure (no database writes); callers own persistence.
"""
from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timezone
from typing import Any

from .career_service import recommend_resources
from .code_runner import code_execution_enabled, run_python_tests, validate_python_submission
from .ai_service import provider

PUBLIC_QUESTION_TYPES = ("mcq", "technical", "coding")
ASSESSMENT_TYPES = ("mcq", "technical", "coding", "mixed")
DIFFICULTIES = ("beginner", "intermediate", "advanced")
MAX_CODE_CHARS = 20000


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def normalize_text(value: str) -> str:
    """Lowercase and collapse punctuation/whitespace for phrase matching."""
    cleaned = re.sub(r"[^a-z0-9+#]+", " ", (value or "").lower())
    return " ".join(cleaned.split())


def _word_count(value: str) -> int:
    return len(re.findall(r"[a-zA-Z0-9+#']+", value or ""))


def match_keywords(answer: str, keywords: list[str]) -> tuple[list[str], list[str]]:
    """Case/punctuation-insensitive phrase match returning (matched, missing)."""
    normalized = normalize_text(answer)
    matched: list[str] = []
    missing: list[str] = []
    seen: set[str] = set()
    for keyword in keywords or []:
        display = str(keyword).strip()
        key = normalize_text(display)
        if not key or key in seen:
            continue
        seen.add(key)
        if key in normalized:
            matched.append(display)
        else:
            missing.append(display)
    return matched, missing


def _clean_list(values: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        label = str(value).strip()
        key = label.lower()
        if label and key not in seen:
            seen.add(key)
            cleaned.append(label)
    return cleaned


# ---------------------------------------------------------------------------
# Assessment validation
# ---------------------------------------------------------------------------

def validate_questions(questions: list[dict[str, Any]], assessment_type: str) -> list[dict[str, Any]]:
    """Validate and clean assessment questions. Raises ValueError on bad input."""
    if assessment_type not in ASSESSMENT_TYPES:
        raise ValueError("assessment_type must be mcq, technical, coding or mixed")
    if not questions:
        raise ValueError("At least one question is required")
    if len(questions) > 30:
        raise ValueError("An assessment can have at most 30 questions")
    cleaned: list[dict[str, Any]] = []
    coding_count = 0
    for index, raw in enumerate(questions, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"Question {index} is invalid")
        question_type = str(raw.get("question_type") or "").strip()
        if question_type not in PUBLIC_QUESTION_TYPES:
            raise ValueError(f"Question {index}: question_type must be mcq, technical or coding")
        if assessment_type != "mixed" and question_type != assessment_type:
            raise ValueError(f"Question {index}: question_type must match {assessment_type}")
        prompt = str(raw.get("prompt") or "").strip()
        if len(prompt) < 8:
            raise ValueError(f"Question {index}: prompt must be at least 8 characters")
        try:
            points = int(raw.get("points", 10))
        except (TypeError, ValueError):
            raise ValueError(f"Question {index}: points must be a number")
        if points < 1 or points > 100:
            raise ValueError(f"Question {index}: points must be between 1 and 100")

        row: dict[str, Any] = {
            "order_index": index,
            "question_type": question_type,
            "prompt": prompt[:6000],
            "points": points,
            "options": [],
            "correct_option": None,
            "expected_keywords": [],
            "model_answer": str(raw.get("model_answer") or "").strip()[:4000],
            "starter_code": "",
            "language": "python",
            "function_name": "",
            "test_cases": [],
        }

        if question_type == "mcq":
            options = []
            seen_options: set[str] = set()
            for option in raw.get("options") or []:
                label = str(option).strip()
                if not label:
                    raise ValueError(f"Question {index}: MCQ options cannot be empty")
                key = label.lower()
                if key in seen_options:
                    raise ValueError(f"Question {index}: MCQ options must be unique")
                seen_options.add(key)
                options.append(label[:600])
            if len(options) < 2 or len(options) > 6:
                raise ValueError(f"Question {index}: MCQ questions need 2-6 options")
            correct_option = raw.get("correct_option")
            if correct_option is None or isinstance(correct_option, bool) or not isinstance(correct_option, int):
                raise ValueError(f"Question {index}: correct_option is required for MCQ questions")
            if correct_option < 0 or correct_option >= len(options):
                raise ValueError(f"Question {index}: correct_option must point to a valid option")
            row["options"] = options
            row["correct_option"] = correct_option

        elif question_type == "technical":
            keywords = _clean_list(raw.get("expected_keywords"))
            if not keywords:
                raise ValueError(f"Question {index}: technical questions need at least one expected keyword")
            if len(keywords) > 15:
                raise ValueError(f"Question {index}: at most 15 expected keywords are allowed")
            row["expected_keywords"] = [k[:120] for k in keywords]

        else:  # coding
            coding_count += 1
            if coding_count > 10:
                raise ValueError("An assessment can have at most 10 coding questions")
            language = str(raw.get("language") or "python").strip().lower()
            if language != "python":
                raise ValueError(f"Question {index}: only Python coding questions are supported")
            row["language"] = "python"
            function_name = str(raw.get("function_name") or "").strip()
            if (not function_name or len(function_name) > 80 or "__" in function_name
                    or not function_name.isidentifier()):
                raise ValueError(f"Question {index}: function_name must be a plain Python identifier")
            row["function_name"] = function_name
            row["starter_code"] = str(raw.get("starter_code") or "")[:6000]
            cases = raw.get("test_cases") or []
            if not isinstance(cases, list) or not cases:
                raise ValueError(f"Question {index}: coding questions need at least one test case")
            if len(cases) > 10:
                raise ValueError(f"Question {index}: at most 10 test cases are allowed")
            cleaned_cases: list[dict[str, Any]] = []
            for case_index, case in enumerate(cases, start=1):
                if not isinstance(case, dict) or "expected" not in case:
                    raise ValueError(f"Question {index}: test case {case_index} needs args and expected")
                args = case.get("args", [])
                if not isinstance(args, list):
                    raise ValueError(f"Question {index}: test case {case_index} args must be a list")
                try:
                    encoded = json.dumps({"args": args, "expected": case["expected"]}, ensure_ascii=False)
                except (TypeError, ValueError):
                    raise ValueError(f"Question {index}: test case {case_index} must be JSON-serializable")
                if len(encoded) > 4000:
                    raise ValueError(f"Question {index}: test case {case_index} is too large")
                cleaned_cases.append({"args": args, "expected": case["expected"]})
            row["test_cases"] = cleaned_cases

        cleaned.append(row)
    return cleaned


def public_question(question: dict[str, Any], *, include_answers: bool = False) -> dict[str, Any]:
    """Student-facing question. Answer keys/test cases only with include_answers."""
    data: dict[str, Any] = {
        "id": question["id"],
        "order": question.get("order_index", 1),
        "question_type": question["question_type"],
        "prompt": question["prompt"],
        "points": question["points"],
        "options": list(question.get("options") or []) if question["question_type"] == "mcq" else [],
        "starter_code": question.get("starter_code", "") if question["question_type"] == "coding" else "",
        "language": question.get("language", "python") if question["question_type"] == "coding" else "",
        "function_name": question.get("function_name", "") if question["question_type"] == "coding" else "",
    }
    if include_answers:
        data.update({
            "correct_option": question.get("correct_option"),
            "expected_keywords": list(question.get("expected_keywords") or []),
            "model_answer": question.get("model_answer", ""),
            "test_cases": list(question.get("test_cases") or []),
        })
    return data


def public_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [public_question(q) for q in questions]


# ---------------------------------------------------------------------------
# Deterministic assessment grading
# ---------------------------------------------------------------------------

def _grade_mcq(question: dict[str, Any], selected_option: int | None, points: int) -> tuple[int, str, dict]:
    options = list(question.get("options") or [])
    correct = question.get("correct_option")
    is_correct = isinstance(selected_option, int) and selected_option == correct
    awarded = points if is_correct else 0
    if is_correct:
        feedback = "Correct."
    else:
        answer_text = options[correct] if isinstance(correct, int) and 0 <= correct < len(options) else ""
        feedback = f"Incorrect. The correct answer is: {answer_text}." if answer_text else "Incorrect."
    review = {
        "selected_option": selected_option,
        "correct_option": correct,
        "correct_answer": options[correct] if isinstance(correct, int) and 0 <= correct < len(options) else "",
        "model_answer": question.get("model_answer", ""),
    }
    return awarded, feedback, review


def _grade_technical(question: dict[str, Any], answer: str, points: int) -> tuple[int, str, dict]:
    answer = (answer or "").strip()
    keywords = list(question.get("expected_keywords") or [])
    matched, missing = match_keywords(answer, keywords)
    if not answer:
        return 0, "No answer submitted.", {
            "expected_keywords": keywords, "matched_keywords": [], "missing_keywords": keywords,
            "model_answer": question.get("model_answer", ""),
        }
    coverage = len(matched) / len(keywords) if keywords else 0.0
    words = _word_count(answer)
    depth = min(1.0, words / 20)
    awarded = int(round(points * (0.75 * coverage + 0.25 * depth)))
    awarded = max(0, min(points, awarded))
    if awarded >= points * 0.8:
        feedback = "Strong answer covering the key rubric points."
    elif awarded >= points * 0.5:
        feedback = "Partly correct."
        if missing:
            feedback += " Add the missing key points: " + ", ".join(missing) + "."
    elif coverage > 0:
        feedback = "Answer is thin or misses key points. Review the expected points: " + ", ".join(missing) + "."
    else:
        feedback = "Answer misses the rubric points. Review the expected points: " + ", ".join(missing) + "."
    review = {
        "expected_keywords": keywords,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "model_answer": question.get("model_answer", ""),
    }
    return awarded, feedback, review


def _static_coding_check(code: str, function_name: str, points: int) -> tuple[int, str, dict]:
    ok, message = validate_python_submission(code, function_name)
    if not ok:
        return 0, f"Static review: {message}", {
            "mode": "static", "executed": False, "checks_passed": [], "checks_total": 3,
            "error": message[:240],
        }
    try:
        tree = ast.parse(code)
    except SyntaxError:  # pragma: no cover - validate_python_submission already parsed it
        return 0, "Static review: syntax error.", {
            "mode": "static", "executed": False, "checks_passed": [], "checks_total": 3,
        }
    target = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            target = node
            break
    body_nodes: list[ast.AST] = []
    if target is not None:
        for statement in target.body:
            body_nodes.extend(ast.walk(statement))
    has_return = any(isinstance(node, ast.Return) for node in body_nodes)
    has_logic = any(isinstance(node, (ast.For, ast.While, ast.If, ast.Try, ast.ListComp,
                                     ast.SetComp, ast.DictComp, ast.GeneratorExp))
                    for node in body_nodes)
    has_computation = any(isinstance(node, (ast.Call, ast.BinOp, ast.Compare))
                          for node in body_nodes)
    checks = {
        "uses_return": has_return,
        "uses_logic_or_loop": has_logic,
        "uses_computation": has_computation,
    }
    fraction = (0.2 + (0.3 if has_return else 0.0)
                + (0.25 if has_logic else 0.0)
                + (0.25 if has_computation else 0.0))
    awarded = int(round(points * min(1.0, fraction)))
    awarded = max(0, min(points, awarded))
    passed_names = [name for name, value in checks.items() if value]
    feedback = (
        f"Static review mode (code execution is disabled): {len(passed_names)}/3 structure checks passed "
        "and the submission is syntactically valid. Hidden tests were not executed."
    )
    summary = {
        "mode": "static",
        "executed": False,
        "checks_passed": passed_names,
        "checks_total": 3,
        "estimated": True,
        "error": None,
    }
    return awarded, feedback, summary


def _grade_coding(question: dict[str, Any], code: str, points: int) -> tuple[int, str, dict]:
    code = code or ""
    function_name = str(question.get("function_name") or "")
    test_cases = list(question.get("test_cases") or [])
    review: dict[str, Any] = {
        "starter_code": question.get("starter_code", ""),
        "model_answer": question.get("model_answer", ""),
        "function_name": function_name,
        "hidden_tests_executed": False,
    }
    if not code.strip():
        review["test_summary"] = {"mode": "static", "executed": False, "checks_passed": [],
                                  "checks_total": 3, "error": "Code is empty"}
        return 0, "No code submitted.", review

    if not code_execution_enabled():
        awarded, feedback, summary = _static_coding_check(code, function_name, points)
        review["test_summary"] = summary
        return awarded, feedback, review

    outcome = run_python_tests(code, function_name, test_cases)
    if not outcome.get("enabled", True):
        awarded, feedback, summary = _static_coding_check(code, function_name, points)
        review["test_summary"] = summary
        return awarded, feedback, review

    if not outcome.get("ok"):
        error = str(outcome.get("error") or "runtime_error")
        detail = str(outcome.get("detail") or "")
        if error == "invalid_submission":
            feedback = f"Submission rejected by the code runner: {detail}"
        elif error == "time_limit_exceeded":
            feedback = detail or "Code did not finish within the time limit."
        else:
            feedback = f"Code could not be executed against the hidden tests ({error})."
        review["test_summary"] = {
            "mode": "python", "executed": bool(outcome.get("enabled")), "error": error,
            "detail": detail[:240], "timed_out": bool(outcome.get("timed_out")),
            "passed": 0, "total": int(outcome.get("total") or len(test_cases)),
        }
        return 0, feedback, review

    passed = int(outcome.get("passed") or 0)
    total = int(outcome.get("total") or len(test_cases))
    errors = sorted({str(row.get("error")) for row in (outcome.get("results") or [])
                     if isinstance(row, dict) and row.get("error")})
    awarded = int(round(points * (passed / total))) if total else 0
    awarded = max(0, min(points, awarded))
    if passed == total and total:
        feedback = f"Passed all {total} hidden test{'s' if total != 1 else ''}."
    else:
        feedback = f"Passed {passed} of {total} hidden tests."
        if errors:
            feedback += " Some tests raised: " + ", ".join(errors) + "."
    review["hidden_tests_executed"] = True
    review["test_summary"] = {
        "mode": "python", "executed": True, "passed": passed, "total": total,
        "errors": errors, "error": None, "timed_out": False,
    }
    return awarded, feedback, review


def grade_assessment(
    questions: list[dict[str, Any]],
    answers: list[dict[str, Any]],
    *,
    pass_score: int = 60,
    time_spent_seconds: int = 0,
    time_limit_exceeded: bool = False,
    title: str = "",
    assessment_type: str = "",
    difficulty: str = "",
) -> dict[str, Any]:
    """Grade a complete attempt. Returns a deterministic report dict."""
    answer_map = {str(a.get("question_id")): a for a in answers if isinstance(a, dict)}
    breakdown: list[dict[str, Any]] = []
    total_awarded = 0
    total_possible = 0
    for question in sorted(questions, key=lambda q: int(q.get("order_index") or 0)):
        qid = str(question.get("id"))
        answer = answer_map.get(qid) or {}
        points = int(question.get("points") or 10)
        total_possible += points
        qtype = question.get("question_type")
        if qtype == "mcq":
            awarded, feedback, review = _grade_mcq(question, answer.get("selected_option"), points)
        elif qtype == "technical":
            awarded, feedback, review = _grade_technical(question, answer.get("answer") or "", points)
        else:
            awarded, feedback, review = _grade_coding(question, answer.get("code") or "", points)
        awarded = max(0, min(points, int(awarded)))
        total_awarded += awarded
        breakdown.append({
            "question_id": qid,
            "order": int(question.get("order_index") or len(breakdown) + 1),
            "question_type": qtype,
            "prompt": question.get("prompt", ""),
            "points": points,
            "awarded": awarded,
            "feedback": feedback,
            "review": review,
        })
    percent = int(round(total_awarded / total_possible * 100)) if total_possible else 0
    passed = percent >= int(pass_score)
    if percent >= 85:
        level = "strong"
    elif passed:
        level = "passed"
    else:
        level = "needs_practice"
    summary = (
        f"You scored {total_awarded}/{total_possible} ({percent}%). "
        + (f"Pass mark: {int(pass_score)}% — passed. " if passed else f"Pass mark: {int(pass_score)}% — below the pass mark. ")
        + ("The time limit was exceeded; the attempt was still graded. " if time_limit_exceeded else "")
        + "Review the per-question feedback to plan your next practice."
    )
    return {
        "assessment_id": None,  # filled by the route
        "title": title,
        "assessment_type": assessment_type,
        "difficulty": difficulty,
        "score": total_awarded,
        "max_score": total_possible,
        "percent": percent,
        "pass_score": int(pass_score),
        "passed": passed,
        "level": level,
        "summary": summary,
        "time_spent_seconds": max(0, int(time_spent_seconds)),
        "time_limit_exceeded": bool(time_limit_exceeded),
        "breakdown": breakdown,
        "evaluation_type": "deterministic_rubric",
        "disclaimer": ("Auto-graded practice/screening result. It is not an accredited certification "
                       "or a guarantee of hiring outcomes."),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# AI mock interview: deterministic question generation
# ---------------------------------------------------------------------------

GUIDANCE = {
    "beginner": "Answer in 3-5 clear sentences. Name one concrete example and the outcome.",
    "intermediate": "Use a specific example: context, your own action, the result and what you learned.",
    "advanced": "Cover context, decisions, trade-offs, measurable results and lessons learned.",
}
TIME_LIMITS = {"beginner": 90, "intermediate": 120, "advanced": 150}

QUESTION_POOLS: dict[str, list[dict[str, Any]]] = {
    "HR": [
        {"prompt": "Tell me about yourself and why you are interested in the {role} role.",
         "kind": "motivation", "keywords": ["experience", "skills", "motivation", "role"]},
        {"prompt": "What makes you a strong fit for this {role} opportunity, and what do you want to learn?",
         "kind": "motivation", "keywords": ["strength", "example", "learn", "{skill}"]},
        {"prompt": "Describe a challenge you faced and how you handled it.",
         "kind": "behavioral", "keywords": ["challenge", "action", "result", "learned"]},
        {"prompt": "How do you manage competing priorities and deadlines?",
         "kind": "behavioral", "keywords": ["priority", "deadline", "plan", "communication"]},
        {"prompt": "Tell me about a time you worked in a team to deliver a result.",
         "kind": "behavioral", "keywords": ["team", "role", "communication", "result"]},
        {"prompt": "Where do you see yourself growing in the next two years?",
         "kind": "motivation", "keywords": ["growth", "skills", "goal", "learning"]},
        {"prompt": "Why should we select you for this role?",
         "kind": "motivation", "keywords": ["strength", "example", "value", "role"]},
        {"prompt": "How do you respond to feedback or criticism?",
         "kind": "behavioral", "keywords": ["feedback", "improve", "action", "learn"]},
    ],
    "Behavioral": [
        {"prompt": "Tell me about a time you took ownership of a problem. What was the situation, your action and the result?",
         "kind": "behavioral", "keywords": ["situation", "action", "result", "ownership"]},
        {"prompt": "Describe a time you made a mistake or failed at something. How did you respond?",
         "kind": "behavioral", "keywords": ["mistake", "learn", "action", "result"]},
        {"prompt": "Tell me about a time you disagreed with a teammate. How did you resolve it?",
         "kind": "behavioral", "keywords": ["listen", "communication", "solution", "result"]},
        {"prompt": "Describe a situation where you had to learn something new quickly.",
         "kind": "behavioral", "keywords": ["learning", "action", "result", "skills"]},
        {"prompt": "Tell me about a time you improved a process or delivered more than expected.",
         "kind": "behavioral", "keywords": ["improve", "action", "result", "impact"]},
        {"prompt": "Describe a time you handled a difficult stakeholder or customer.",
         "kind": "behavioral", "keywords": ["stakeholder", "listen", "solution", "result"]},
        {"prompt": "Tell me about a goal you set and how you achieved it.",
         "kind": "behavioral", "keywords": ["goal", "plan", "action", "result"]},
        {"prompt": "Describe a time you made a decision with incomplete information.",
         "kind": "behavioral", "keywords": ["decision", "reasoning", "action", "result"]},
    ],
    "Business": [
        {"prompt": "How would you research a potential customer segment in Bangladesh for a {role} role?",
         "kind": "business", "keywords": ["research", "customer", "market", "data"]},
        {"prompt": "How would you qualify a business lead?",
         "kind": "business", "keywords": ["budget", "need", "decision", "timeline"]},
        {"prompt": "How would you handle a prospect who is not responding?",
         "kind": "business", "keywords": ["follow", "value", "channel", "timeline"]},
        {"prompt": "How would you measure the success of a small outreach campaign?",
         "kind": "business", "keywords": ["metric", "response", "conversion", "result"]},
        {"prompt": "Propose a simple go-to-market plan for a new product or service.",
         "kind": "business", "keywords": ["audience", "channel", "message", "budget"]},
        {"prompt": "How would you prioritise features or offers with limited resources?",
         "kind": "business", "keywords": ["impact", "effort", "priority", "data"]},
        {"prompt": "What would you do if a client asked for a discount?",
         "kind": "business", "keywords": ["value", "negotiation", "margin", "alternative"]},
        {"prompt": "How would you use {skill} in a practical business project?",
         "kind": "business", "keywords": ["{skill}", "analysis", "decision", "result"]},
    ],
    "Technical": [
        {"prompt": "Walk us through a project you built and the technical decisions you made.",
         "kind": "technical", "keywords": ["project", "decision", "tradeoff", "result"]},
        {"prompt": "Explain how you would use {skill} to solve a practical problem in this role.",
         "kind": "technical", "keywords": ["{skill}", "example", "steps", "result"]},
        {"prompt": "How would you debug an API that returns an unexpected response?",
         "kind": "problem_solving", "keywords": ["logs", "reproduce", "test", "fix"]},
        {"prompt": "Describe how you would design and test a simple CRUD feature.",
         "kind": "technical", "keywords": ["data", "endpoint", "test", "validation"]},
        {"prompt": "Explain an important concept in {skill} and give a practical example.",
         "kind": "technical", "keywords": ["{skill}", "concept", "example", "result"]},
        {"prompt": "How do you ensure code quality and reliability in your work?",
         "kind": "technical", "keywords": ["test", "review", "documentation", "quality"]},
        {"prompt": "Explain a technical trade-off you considered in a recent project.",
         "kind": "technical", "keywords": ["tradeoff", "option", "decision", "reason"]},
        {"prompt": "How would you break down an unfamiliar technical requirement?",
         "kind": "problem_solving", "keywords": ["requirement", "plan", "component", "test"]},
    ],
}


def generate_interview_questions(role_title: str, interview_type: str, difficulty: str,
                                 question_count: int, skills: list[str]) -> list[dict[str, Any]]:
    """Deterministic role/type/difficulty-aware interview question set."""
    role = (role_title or "Intern").strip()[:180]
    kind_key = interview_type if interview_type in QUESTION_POOLS else "HR"
    difficulty = difficulty if difficulty in DIFFICULTIES else "intermediate"
    pool = QUESTION_POOLS[kind_key]
    skills_clean = [str(s).strip() for s in (skills or []) if str(s).strip()] or ["your core skill"]
    offset_seed = sum(ord(ch) for ch in f"{role}|{kind_key}|{difficulty}") + len(skills_clean)
    offset = offset_seed % len(pool)
    count = max(1, min(int(question_count or 5), len(pool)))
    questions: list[dict[str, Any]] = []
    for index in range(count):
        template = pool[(offset + index) % len(pool)]
        skill = skills_clean[index % len(skills_clean)]
        prompt = template["prompt"].format(role=role, skill=skill)
        keywords: list[str] = []
        seen_kw: set[str] = set()
        for raw_keyword in template["keywords"]:
            keyword = str(raw_keyword).format(role=role, skill=skill).strip()
            key = normalize_text(keyword)
            if keyword and key not in seen_kw:
                seen_kw.add(key)
                keywords.append(keyword)
        if difficulty == "advanced":
            prompt = f"{prompt} Discuss trade-offs, risks and measurable outcomes."
            for extra in ("tradeoff", "risk", "result"):
                if extra not in seen_kw:
                    seen_kw.add(extra)
                    keywords.append(extra)
        questions.append({
            "index": index,
            "prompt": prompt,
            "kind": template["kind"],
            "guidance": GUIDANCE[difficulty],
            "expected_keywords": keywords[:10],
            "time_limit_seconds": TIME_LIMITS[difficulty],
        })
    return questions


def public_interview_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{
        "index": int(q.get("index", idx)),
        "prompt": q.get("prompt", ""),
        "kind": q.get("kind", "behavioral"),
        "guidance": q.get("guidance", ""),
        "time_limit_seconds": int(q.get("time_limit_seconds") or 120),
    } for idx, q in enumerate(questions or [])]


# ---------------------------------------------------------------------------
# AI mock interview: deterministic evaluation report
# ---------------------------------------------------------------------------

_CONTEXT_RE = re.compile(
    r"\b(when|while|during|after|before|situation|challenge|problem|project|task|team|role|"
    r"at my|at the|in my|in a|in the)\b")
_ACTION_RE = re.compile(
    r"\bi\s+(?:built|led|created|designed|implemented|analy[sz]ed|managed|organi[sz]ed|wrote|"
    r"developed|coordinated|researched|solved|improved|tested|planned|took|handled|worked|made|"
    r"set|initiated|proposed|reduced|increased|delivered|fixed|debugged|learned|asked|met|"
    r"contacted|presented|prioriti[sz]ed|decided|supported|helped|reviewed)\b")
_RESULT_RE = re.compile(
    r"\b(result|outcome|impact|improved|reduced|increased|delivered|achieved|success|saved|won|"
    r"completed|learned|metric|percent)\b|\d")
_REASON_RE = re.compile(
    r"\b(first|then|next|because|therefore|so that|for example|specifically|however|finally|"
    r"as a result|in order to|which meant|so i|thus)\b")
_FILLER_RE = re.compile(r"\b(?:um|uh|you know|basically|actually|sort of|kind of|literally)\b")

DIMENSION_WEIGHTS = {"relevance": 0.35, "depth": 0.25, "structure": 0.20, "clarity": 0.20}
DIMENSION_LABELS = {
    "relevance": "Role relevance",
    "depth": "Depth & evidence",
    "structure": "Answer structure",
    "clarity": "Clarity & delivery",
}


def _structure_score(answer: str) -> tuple[int, list[str]]:
    lowered = (answer or "").lower()
    signals = {
        "context": bool(_CONTEXT_RE.search(lowered)),
        "action": bool(_ACTION_RE.search(lowered)),
        "result": bool(_RESULT_RE.search(lowered)),
        "reasoning": bool(_REASON_RE.search(lowered)),
    }
    present = [name for name, value in signals.items() if value]
    return int(round(100 * len(present) / 4)), present


def _clarity_score(answer: str, input_mode: str, duration_seconds: float | None) -> int:
    words = re.findall(r"[a-zA-Z0-9+#']+", answer or "")
    count = len(words)
    if count == 0:
        return 0
    if count < 8:
        score = 35
    elif count < 20:
        score = 65
    elif count < 40:
        score = 85
    else:
        score = 92
    sentences = [part for part in re.split(r"[.!?]+", answer or "") if part.strip()]
    average_sentence = count / max(1, len(sentences))
    if average_sentence > 32:
        score -= 10
    if count > 220:
        score -= 8
    fillers = len(_FILLER_RE.findall((answer or "").lower()))
    score -= min(20, fillers * 3)
    if input_mode == "voice" and duration_seconds and duration_seconds > 0 and count >= 5:
        wpm = count / (duration_seconds / 60.0)
        if 80 <= wpm <= 180:
            score += 5
        elif 60 <= wpm < 80 or 180 < wpm <= 220:
            score -= 10
        else:
            score -= 20
    return max(0, min(100, int(round(score))))


def _question_feedback_text(score: int, missing: list[str], structure_score: int,
                            depth_score: int) -> str:
    parts: list[str] = []
    if score >= 80:
        parts.append("Strong answer with clear relevance and delivery.")
    elif score >= 60:
        parts.append("Solid answer that covers part of the expected rubric.")
    else:
        parts.append("Answer needs more relevance, depth and structure.")
    if missing:
        parts.append("Include these expected concepts: " + ", ".join(missing[:6]) + ".")
    if depth_score < 60:
        parts.append("Add concrete detail: what you did, how, and the measurable outcome.")
    if structure_score < 75:
        parts.append("Use a STAR structure: situation/context, your action, the result, and your reasoning.")
    return " ".join(parts)


def _sample_answer(question: dict[str, Any]) -> str:
    keywords = list(question.get("expected_keywords") or [])
    focus = ", ".join(keywords[:4]) if keywords else "the key concepts"
    return (f"A strong answer uses a concrete example and clearly covers: {focus}. "
            "Structure it as context -> your own action -> result -> what you learned.")


def grade_interview(
    *,
    session_id: str,
    role_title: str,
    interview_type: str,
    difficulty: str,
    mode: str,
    questions: list[dict[str, Any]],
    answers: list[dict[str, Any]],
    resources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Grade a completed AI mock interview and return the stored report object."""
    answer_map = {int(a.get("question_index", -1)): a for a in answers if isinstance(a, dict)}
    feedback_rows: list[dict[str, Any]] = []
    dimension_totals = {name: 0 for name in DIMENSION_WEIGHTS}
    missing_pool: list[str] = []
    delivered_resources = resources or []

    voice_answers = 0
    text_answers = 0
    total_speaking_seconds = 0.0
    voice_word_total = 0

    for index, question in enumerate(questions or []):
        answer_row = answer_map.get(index) or {}
        answer = str(answer_row.get("answer") or "").strip()
        input_mode = str(answer_row.get("input_mode") or "text")
        if input_mode not in ("text", "voice"):
            input_mode = "text"
        duration_raw = answer_row.get("duration_seconds")
        try:
            duration = float(duration_raw) if duration_raw is not None else None
        except (TypeError, ValueError):
            duration = None
        if duration is not None and duration < 0:
            duration = None

        keywords = [str(k) for k in (question.get("expected_keywords") or []) if str(k).strip()]
        matched, missing = match_keywords(answer, keywords)
        relevance = int(round(100 * len(matched) / len(keywords))) if keywords else 0
        words = _word_count(answer)
        depth = min(100, int(round(words / 40 * 100)))
        structure, signals = _structure_score(answer)
        clarity = _clarity_score(answer, input_mode, duration)

        total_weight = sum(DIMENSION_WEIGHTS.values())
        q_score = int(round(
            (DIMENSION_WEIGHTS["relevance"] * relevance
             + DIMENSION_WEIGHTS["depth"] * depth
             + DIMENSION_WEIGHTS["structure"] * structure
             + DIMENSION_WEIGHTS["clarity"] * clarity) / total_weight))
        q_score = max(0, min(100, q_score))

        dimension_totals["relevance"] += relevance
        dimension_totals["depth"] += depth
        dimension_totals["structure"] += structure
        dimension_totals["clarity"] += clarity

        for keyword in missing:
            if keyword not in missing_pool:
                missing_pool.append(keyword)

        if input_mode == "voice":
            voice_answers += 1
            if duration is not None:
                total_speaking_seconds += duration
                if duration > 0:
                    voice_word_total += words
        else:
            text_answers += 1

        excerpt = answer[:240] + ("..." if len(answer) > 240 else "")
        feedback_rows.append({
            "question_index": index,
            "prompt": question.get("prompt", ""),
            "kind": question.get("kind", "behavioral"),
            "score": q_score,
            "answer_excerpt": excerpt,
            "matched_keywords": matched,
            "missing_keywords": missing,
            "expected_keywords": keywords,
            "structure_signals": signals,
            "feedback": _question_feedback_text(q_score, missing, structure, depth),
            "sample_answer": _sample_answer(question),
        })

    question_total = max(1, len(questions or []))
    dimension_scores = {
        name: max(0, min(100, int(round(dimension_totals[name] / question_total))))
        for name in DIMENSION_WEIGHTS
    }
    overall_score = int(round(sum(DIMENSION_WEIGHTS[name] * dimension_scores[name]
                                  for name in DIMENSION_WEIGHTS)))
    overall_score = max(0, min(100, overall_score))

    if overall_score >= 80:
        readiness_level = "strong"
        recommendation = ("You are interview-ready for this role level. Keep practising to maintain "
                          "consistent, structured answers.")
    elif overall_score >= 60:
        readiness_level = "developing"
        recommendation = ("Good foundation. Tighten your weakest dimensions and add concrete examples "
                          "before your next real interview.")
    else:
        readiness_level = "needs_practice"
        recommendation = ("Focus on structured, relevant examples and practise regularly before "
                          "interviewing for this role.")

    relevance_missing_note = (f" Missing concepts included: {', '.join(missing_pool[:6])}." if missing_pool else "")
    dimension_feedback = {
        "relevance": (
            "Answers covered most expected role concepts." if dimension_scores["relevance"] >= 70
            else "Several expected role concepts were not covered." + relevance_missing_note),
        "depth": (
            "Answers used specific examples with enough detail." if dimension_scores["depth"] >= 70
            else "Answers were brief. Expand with concrete actions, technical detail and outcomes."),
        "structure": (
            "Answers followed a clear context, action, result structure." if dimension_scores["structure"] >= 70
            else "Use a STAR structure: situation, your action, the result and your reasoning."),
        "clarity": (
            "Delivery was clear and appropriately paced." if dimension_scores["clarity"] >= 70
            else "Keep answers concise, avoid filler words, and aim for a steady speaking pace."),
    }
    dimensions = [{
        "name": name,
        "label": DIMENSION_LABELS[name],
        "weight": DIMENSION_WEIGHTS[name],
        "score": dimension_scores[name],
        "feedback": dimension_feedback[name],
    } for name in ("relevance", "depth", "structure", "clarity")]

    strengths: list[str] = []
    for name in sorted(DIMENSION_WEIGHTS, key=lambda n: -dimension_scores[n]):
        if dimension_scores[name] >= 70:
            strengths.append(f"{DIMENSION_LABELS[name]}: {dimension_feedback[name]}")
        if len(strengths) >= 3:
            break
    if not strengths:
        best = max(DIMENSION_WEIGHTS, key=lambda n: dimension_scores[n])
        strengths.append(f"Your strongest area is {DIMENSION_LABELS[best]} "
                         f"({dimension_scores[best]}/100) — build on it in the next practice session.")

    improvement_areas: list[str] = []
    for name in sorted(DIMENSION_WEIGHTS, key=lambda n: dimension_scores[n]):
        if dimension_scores[name] < 70:
            improvement_areas.append(f"{DIMENSION_LABELS[name]} ({dimension_scores[name]}/100): "
                                     f"{dimension_feedback[name]}")
        if len(improvement_areas) >= 3:
            break
    if not improvement_areas:
        improvement_areas.append("Sustain this performance by practising new role-specific questions.")

    next_steps: list[str] = []
    if missing_pool:
        next_steps.append("Review and practise explaining: " + ", ".join(missing_pool[:5]) + ".")
    if dimension_scores["structure"] < 70:
        next_steps.append("Rewrite one answer using STAR: Situation/Task, Action, Result and learning.")
    else:
        next_steps.append("Record one fresh answer per question and keep each under two minutes.")
    if voice_answers:
        next_steps.append("Review your speaking pace and reduce filler words in the next voice attempt.")
    else:
        next_steps.append("Try voice mode to practise spoken clarity and pacing.")
    next_steps.append("Complete the recommended learning resources below, then retake this interview.")

    average_wpm = None
    if voice_answers and total_speaking_seconds > 0 and voice_word_total:
        average_wpm = int(round(voice_word_total / (total_speaking_seconds / 60.0)))
    delivery = {
        "voice_answers": voice_answers,
        "text_answers": text_answers,
        "total_speaking_seconds": round(total_speaking_seconds, 1),
        "average_words_per_minute": average_wpm,
        "audio_stored": False,
        "note": ("Browser voice input is transcribed in the browser; only transcript text and "
                 "self-reported timing are stored. No audio is uploaded or saved."),
    }

    # Resource recommendations based on missing concepts (or expected concepts if none missing).
    pool = missing_pool
    if not pool:
        for question in questions or []:
            for keyword in question.get("expected_keywords") or []:
                text = str(keyword).strip()
                if text and text not in pool:
                    pool.append(text)
    recommended = []
    if delivered_resources and pool:
        for item in recommend_resources(pool, delivered_resources, limit=4):
            recommended.append({
                "id": item.get("id"),
                "title": item.get("title"),
                "source_url": item.get("source_url"),
                "access_level": item.get("access_level"),
                "category": item.get("category"),
                "matched_skills": item.get("matched_skills") or [],
            })

    coach_note = (
        "Focus your next practice on "
        + (", ".join(missing_pool[:3]) if missing_pool else "adding concrete, measurable results")
        + " and keep each answer structured as context, action, result and learning."
    )
    source = "deterministic_rubric"
    if provider.configured:
        try:
            note = provider.complete(
                "You are a supportive interview coach. Give one short coaching note (max 70 words) "
                "based only on these aggregate scores and missing topics. Do not claim to have read "
                "the answers. Do not judge identity or background.",
                (f"ROLE: {role_title}\nTYPE: {interview_type}\nDIFFICULTY: {difficulty}\n"
                 f"DIMENSIONS: relevance={dimension_scores['relevance']}, depth={dimension_scores['depth']}, "
                 f"structure={dimension_scores['structure']}, clarity={dimension_scores['clarity']}\n"
                 f"MISSING_KEYWORDS: {', '.join(missing_pool[:12]) or 'none'}"),
                max_tokens=220,
            )
            if note and note.strip():
                coach_note = note.strip()[:1000]
                source = "llm_enriched"
        except RuntimeError:
            pass

    return {
        "session_id": session_id,
        "status": "completed",
        "role_title": role_title,
        "interview_type": interview_type,
        "difficulty": difficulty,
        "mode": mode,
        "overall_score": overall_score,
        "readiness_level": readiness_level,
        "recommendation": recommendation,
        "coach_note": coach_note,
        "dimensions": dimensions,
        "question_feedback": feedback_rows,
        "strengths": strengths,
        "improvement_areas": improvement_areas,
        "next_steps": next_steps,
        "delivery": delivery,
        "recommended_resources": recommended,
        "source": source,
        "evaluation_type": "deterministic_rubric",
        "disclaimer": "Practice feedback only; not a hiring decision or guarantee.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
