"""Phase 8: explainable CV/profile-to-internship skill matching.

Deterministic and provider-free by design: the score is the share of the
internship's required skills the candidate evidences (profile skills or
skills extracted from their uploaded CV). No raw CV text is persisted by
callers of this module — only detected skill names and a text hash.
"""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import datetime, timezone
from defusedxml import ElementTree as ET

# Canonical skill name -> accepted variants (all compared lower-cased).
ALIASES = {
    "javascript": ["js", "java script"],
    "node.js": ["node", "nodejs", "node js"],
    "react": ["reactjs", "react.js", "react js"],
    "ui/ux": ["ux", "ui ux", "figma"],
    "machine learning": ["ml", "ai/ml"],
    "rest api": ["restful", "restapis", "api development"],
    "api testing": ["api test"],
    "manual testing": ["qa testing"],
    "data analysis": ["data analytics", "analytics"],
    "ms excel": ["excel", "microsoft excel"],
    "communication": ["communication skills"],
    "content writing": ["content creation", "copywriting"],
    "digital marketing": ["marketing"],
    "project management": ["project coordination"],
    "customer support": ["customer service"],
    "html": ["html5"],
    "css": ["css3"],
}

# Vocabulary used to detect skills in free CV / description text. Extendable;
# internship-declared skills are always matched even when not listed here.
COMMON_SKILLS = [
    "Python", "Java", "C++", "C#", "JavaScript", "TypeScript", "React", "Next.js",
    "Node.js", "Django", "FastAPI", "Laravel", "PHP", "SQL", "MySQL", "PostgreSQL",
    "MongoDB", "Git", "Docker", "REST API", "HTML", "CSS", "Tailwind", "Bootstrap",
    "Machine Learning", "Data Analysis", "Power BI", "Tableau", "MS Excel",
    "Communication", "Presentation", "Teamwork", "Leadership", "Problem Solving",
    "Manual Testing", "API Testing", "Quality Assurance", "UI/UX Design", "Figma",
    "Digital Marketing", "Content Writing", "Social Media", "SEO", "Market Research",
    "Business Development", "Customer Support", "Project Management", "Accounting",
    "Bookkeeping", "Negotiation",
]

MAX_CV_TEXT_CHARS = 200_000
CV_CONTENT_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
}


def canonical_skill(skill: str) -> str:
    name = " ".join((skill or "").strip().lower().split())
    name = name.strip(".,;:")
    for canonical, variants in ALIASES.items():
        if name == canonical or name in variants:
            return canonical
    return name


def _skill_variants(skill: str) -> set[str]:
    canonical = canonical_skill(skill)
    variants = {canonical, skill.strip().lower()}
    variants.update(ALIASES.get(canonical, []))
    return {v for v in variants if v}


def skill_in_text(skill: str, text_lower: str) -> bool:
    for variant in _skill_variants(skill):
        # Word-ish boundaries so "java" does not match inside "javascript".
        if re.search(r"(?<![a-z0-9+#.])" + re.escape(variant) + r"(?![a-z0-9+#.])", text_lower):
            return True
    return False


def detect_skills(text: str, vocabulary: list[str] | None = None) -> list[str]:
    """Return display-named skills from `vocabulary` evidenced in `text`."""
    lowered = (text or "").lower()
    if not lowered.strip():
        return []
    found: list[str] = []
    seen: set[str] = set()
    for skill in vocabulary if vocabulary is not None else COMMON_SKILLS:
        key = canonical_skill(skill)
        if key in seen:
            continue
        if skill_in_text(skill, lowered):
            found.append(skill.strip())
            seen.add(key)
    return found


def required_skills_for(internship) -> list[str]:
    """Declared listing skills plus common skills evidenced in its description."""
    declared = [str(s).strip() for s in (getattr(internship, "skills", None) or []) if str(s).strip()]
    seen = {canonical_skill(s) for s in declared}
    extra = [
        s for s in detect_skills(f"{getattr(internship, 'description', '') or ''}")
        if canonical_skill(s) not in seen
    ]
    return (declared + extra)[:30]


def compute_match(candidate_skills: list[str], internship) -> dict:
    """Score a candidate against an internship. Pure function of skill lists."""
    required = required_skills_for(internship)
    candidate_keys = {canonical_skill(s) for s in candidate_skills if str(s).strip()}
    matched = [s for s in required if canonical_skill(s) in candidate_keys]
    missing = [s for s in required if canonical_skill(s) not in candidate_keys]
    score = round(len(matched) / len(required) * 100) if required else None
    return {
        "score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_skills": required,
        "candidate_skills": sorted({str(s).strip() for s in candidate_skills if str(s).strip()}),
        "breakdown": {
            "required_count": len(required),
            "matched_count": len(matched),
            "missing_count": len(missing),
            "coverage_percent": score,
        },
    }


def extract_cv_text(filename: str, content_type: str, data: bytes) -> str:
    ctype = (content_type or "").split(";")[0].strip().lower()
    name = (filename or "").lower()
    if ctype == "text/plain" or name.endswith(".txt"):
        return data.decode("utf-8", errors="ignore")[:MAX_CV_TEXT_CHARS]
    if ctype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document" or name.endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", errors="ignore")
        root = ET.fromstring(xml)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
        return " ".join(node.text or "" for node in root.iter(ns))[:MAX_CV_TEXT_CHARS]
    if ctype == "application/pdf" or name.endswith(".pdf"):
        try:
            from pypdf import PdfReader  # optional at runtime; pinned in requirements
        except ImportError as exc:
            raise ValueError("PDF text extraction is unavailable on the server; upload DOCX/TXT or paste CV text instead") from exc
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return text[:MAX_CV_TEXT_CHARS]
    if ctype == "application/msword" or name.endswith(".doc"):
        raise ValueError("Legacy .doc files are not supported; save as .docx, .pdf or .txt and re-upload")
    raise ValueError("Unsupported CV file type; upload PDF, DOCX or TXT")


def cv_text_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
