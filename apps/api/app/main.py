import os
import re
import json
import html
import socket
import ipaddress
import urllib.request
import urllib.error
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func, text
from .database import Base, engine, get_db
from .models import User, StudentProfile, Company, Internship, Application, PreparationPlan, MockInterview, SubscriptionPlan, UserSubscription, UsageRecord, InternshipSource, AdminAuditLog, AIKnowledgeDocument, AIUsageLog, CvUpload, InterviewSchedule, Notification, CareerRoadmap, StudyPlan, SkillAssessment, SkillProgress, Resource, Assessment, AssessmentQuestion, AssessmentAttempt, InterviewSession, University, UniversityStudentVerification, UniversityCareerService, CampusProgram, CampusProgramRegistration, NotificationPreference, NotificationDelivery, MessageThread, Message, AutomationRun, CodingLabSubmission
from .schemas import RegisterIn, LoginIn, ProfileUpdate, CompanyIn, CompanyUpdateIn, InternshipIn, InternshipUpdateIn, ApplicationIn, PlanIn, InterviewStartIn, InterviewSubmitIn, InternshipSourceIn, AccountStatusIn, ListingStatusIn, VerificationIn, ApplicationUpdateIn, SourceUpdateIn, SubscriptionAssignIn, AIChatIn, CVAnalyzeIn, AIKnowledgeIn, RecruiterRegisterIn, RecruiterListingIn, RecruiterListingUpdateIn, RecruiterApplicationStatusIn, VerifyEmailIn, ResendVerificationIn, ForgotPasswordIn, ResetPasswordIn, RefreshTokenIn, MfaVerifyIn, MfaDisableIn, CvSkillGapInV2, ShortlistIn, BulkShortlistIn, InterviewScheduleIn, InterviewUpdateIn, InterviewRespondIn, MatchRecomputeIn, CareerRoadmapIn, CareerRoadmapUpdateIn, CareerSkillGapIn, StudyPlanIn, StudyTaskUpdateIn, StudyPlanUpdateIn, SkillAssessmentIn, SkillAssessmentSubmitIn, LearningResourceIn, LearningResourceUpdateIn, LearningResourceApprovalIn, MilestoneProgressIn, AssessmentIn, AssessmentUpdateIn, AssessmentSubmitIn, AIInterviewStartIn, AIInterviewAnswerIn, UniversityRegisterIn, AdminUniversityVerificationIn, AdminUniversityCreateIn, StudentUniversityVerificationIn, UniversityVerificationDecisionIn, UniversityCareerServiceIn, UniversityCareerServiceUpdateIn, UniversityListingIn, UniversityListingUpdateIn, CampusProgramIn, CampusProgramUpdateIn, NotificationPreferenceUpdateIn, MessageThreadCreateIn, MessageCreateIn, MessageThreadUpdateIn, AutomationRunIn, CodingLabCodeIn
from .entitlements import PLANS, check_entitlement
from .security import hash_password, verify_password, create_token, current_user, admin_user
from . import email as email_service
from . import mfa as mfa_service
from . import notifications as notify_service
from . import whatsapp as whatsapp_service
from . import automations as automation_service
from .matching import compute_match, cv_text_hash, detect_skills, ensure_utc, extract_cv_text, required_skills_for, canonical_skill, COMMON_SKILLS
from .rate_limit import AUTH_LIMITER, API_LIMITER, RateLimiter
from .tokens import issue_refresh_token, revoke_all_sessions, rotate_refresh_token
from .feed_service import sync_source, validate_public_feed_url
from .ai_service import provider as ai_provider, retrieve as retrieve_knowledge, assistant_answer, analyze_cv, evaluate_answers
from .career_service import (
    analyze_skill_gap, build_assessment, build_roadmap, build_study_plan,
    grade_assessment, infer_required_skills, progress_level, public_questions,
    recommend_resources,
)
from .assessment_service import (
    generate_interview_questions, grade_assessment as grade_platform_assessment,
    grade_interview as build_interview_report, public_interview_questions,
    public_questions as platform_public_questions,
    validate_questions as validate_platform_questions,
)
from .code_runner import code_execution_enabled, run_python_tests
from .code_runner_languages import run_cpp_tests, run_java_tests
from .coding_lab_service import (
    DIFFICULTY_ORDER, catalog, catalog_by_id, filter_problems, get_problem,
    hint_at, problem_detail, problem_summary, runner_status,
    sanitized_submission_results, topics as coding_topics,
)

# OAuth token-type response label, not a credential.
TOKEN_TYPE_BEARER = "bearer"  # nosec B105

app = FastAPI(title="InternIQ BD API", version="0.2.0", description="Internship intelligence and preparation platform for Bangladesh")
origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"], max_age=600)

# Shared throttle: Redis-backed sliding window when REDIS_URL is set,
# otherwise the in-memory limiter from app.rate_limit (same 30/180 per-min limits).
RESEND_VERIFICATION_LIMITER = RateLimiter(limit=3, window_seconds=3600)
FORGOT_PASSWORD_LIMITER = RateLimiter(limit=5, window_seconds=3600)

@app.middleware("http")
async def request_rate_limit(request: Request, call_next):
    if request.url.path in ("/health", "/ready"):
        return await call_next(request)
    max_body = int(os.getenv("MAX_REQUEST_BODY_BYTES", "1048576"))
    # CV uploads are multipart and legitimately larger than the JSON body cap.
    if request.url.path == "/api/v1/cv/upload":
        max_body = max(max_body, int(os.getenv("CV_MAX_BYTES", str(10 * 1024 * 1024))) + 1024 * 1024)
    if request.url.path == "/api/v1/students/me/photo":
        max_body = max(max_body, int(os.getenv("PROFILE_PHOTO_MAX_BYTES", str(5 * 1024 * 1024))) + 1024 * 1024)
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_body:
                return JSONResponse(status_code=413, content={"detail": "Request body is too large"})
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
    ip = request.client.host if request.client else "unknown"
    bucket = "auth" if request.url.path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/recruiters/register", "/api/v1/universities/register") else "api"
    auth_header = request.headers.get("authorization", "")
    identity = auth_header[:48] if auth_header.startswith("Bearer ") else ip
    limiter = AUTH_LIMITER if bucket == "auth" else API_LIMITER
    allowed, retry_after = limiter.is_allowed(f"{identity}:{bucket}")
    if not allowed:
        return JSONResponse(status_code=429, content={"detail": "Too many requests. Please retry shortly."}, headers={"Retry-After": str(retry_after)})
    return await call_next(request)

@app.middleware("http")
async def production_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store" if request.url.path.startswith("/api/") else "no-cache")
    if os.getenv("APP_ENV", "development").lower() in {"production", "prod"}:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

@app.on_event("startup")
def startup():
    if os.getenv("APP_ENV", "development").lower() in {"production", "prod"}:
        if not origins or "*" in origins:
            raise RuntimeError("Production CORS_ORIGINS must contain explicit trusted HTTPS origins; wildcard is forbidden")
        if any(not origin.startswith("https://") for origin in origins):
            raise RuntimeError("Production CORS_ORIGINS must use HTTPS origins")
        return  # Production schema is managed explicitly by Alembic; demo accounts/data are disabled.
    Base.metadata.create_all(bind=engine)
    db = next(get_db())
    try:
        for code, item in PLANS.items():
            plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
            if not plan:
                db.add(SubscriptionPlan(code=code, name=item["name"], price_bdt=item["price_bdt"], entitlements=item["entitlements"]))
            else:
                plan.name = item["name"]
                plan.price_bdt = item["price_bdt"]
                plan.entitlements = item["entitlements"]
        if not db.scalar(select(User).where(User.email == "student@interniq.bd")):
            student = User(email="student@interniq.bd", full_name="Anik Rahman", password_hash=hash_password("InternIQ123!"), role="student")
            db.add(student); db.flush()
            db.add(StudentProfile(user_id=student.id, university="American International University-Bangladesh", department="CSE", graduation_year=2026, interests=["Software Engineering", "AI / ML"], skills=["HTML", "CSS", "JavaScript", "React", "Node.js", "MySQL"]))
            db.add(UserSubscription(user_id=student.id, plan_code="free", status="active"))
        if not db.scalar(select(User).where(User.email == "admin@interniq.bd")):
            admin = User(email="admin@interniq.bd", full_name="InternIQ Admin", password_hash=hash_password("InternIQ123!"), role="admin")
            db.add(admin); db.flush(); db.add(UserSubscription(user_id=admin.id, plan_code="pro", status="active"))
        db.flush()
        if db.scalar(select(func.count(Company.id))) == 0:
            companies = [
                Company(name="Brain Station 23", industry="Software & IT Services", website="https://brainstation-23.com", description="Bangladesh-based software engineering and technology services company.", logo_text="BS"),
                Company(name="BJIT", industry="Software & IT Services", website="https://bjitgroup.com", description="Technology services and software engineering company with operations in Bangladesh.", logo_text="BJ"),
                Company(name="ShopUp", industry="Commerce Technology", website="https://shopup.org", description="Technology-enabled commerce and logistics ecosystem.", logo_text="SU"),
                Company(name="Pathao", industry="Technology & Logistics", website="https://pathao.com", description="Bangladeshi technology company operating mobility, delivery and commerce services.", logo_text="PA"),
                Company(name="bKash", industry="Financial Technology", website="https://www.bkash.com", description="Mobile financial services provider in Bangladesh.", logo_text="BK"),
                Company(name="Grameenphone", industry="Telecommunications", website="https://www.grameenphone.com", description="Telecommunications provider in Bangladesh.", logo_text="GP")
            ]
            db.add_all(companies); db.flush()
            demo_jobs = [
                ("Software Engineer Intern", "Technology", companies[0], "React, JavaScript, REST API, Git", "৳10,000–15,000 (illustrative)", "Example listing for product demonstration."),
                ("Junior QA Intern", "Technology", companies[1], "Manual Testing, API Testing, SQL", "Not disclosed", "Example listing for product demonstration."),
                ("Business Development Intern", "Business", companies[2], "Communication, Market Research, Excel", "৳10,000 (illustrative)", "Example listing for product demonstration."),
                ("Marketing Intern", "Business", companies[3], "Content, Campaigns, Analytics", "Not disclosed", "Example listing for product demonstration."),
                ("Data & Insights Intern", "Technology", companies[4], "SQL, Excel, Data Analysis", "Not disclosed", "Example listing for product demonstration.")
            ]
            for title, cat, company, skills, stipend, desc in demo_jobs:
                db.add(Internship(company_id=company.id, title=title, category=cat, skills=[x.strip() for x in skills.split(",")], stipend=stipend, description=desc, source_name="Demo seed data - not a live vacancy", source_url=company.website, verification_status="sample", status="sample"))
        if db.scalar(select(func.count(Resource.id))) == 0:
            seed_admin = db.scalar(select(User).where(User.email == "admin@interniq.bd"))
            seed_reviewed_at = datetime.now(timezone.utc)
            demo_resources = [
                ("Python Official Tutorial", "Technology", "Beginner", "free", "https://docs.python.org/3/tutorial/", "Official tutorial covering Python syntax, data structures, modules, errors and classes.", ["Python", "Problem Solving"]),
                ("freeCodeCamp Responsive Web Design", "Technology", "Beginner", "free", "https://www.freecodecamp.org/learn/2022/responsive-web-design/", "Hands-on HTML and CSS lessons that build responsive page layouts.", ["HTML", "CSS"]),
                ("MDN JavaScript Guide", "Technology", "Beginner", "free", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide", "Comprehensive JavaScript language guide from MDN.", ["JavaScript", "Problem Solving"]),
                ("React Learn", "Technology", "Beginner", "free", "https://react.dev/learn", "Official React tutorials on components, state and effects.", ["React", "JavaScript"]),
                ("SQLBolt Interactive Lessons", "Technology", "Beginner", "free", "https://sqlbolt.com/", "Short interactive exercises for learning SQL queries.", ["SQL", "MySQL", "PostgreSQL"]),
                ("Pro Git Book", "Technology", "Beginner", "free", "https://git-scm.com/book/en/v2", "Free book covering Git basics, branching and collaboration.", ["Git"]),
                ("Docker Get Started", "Technology", "Beginner", "free", "https://docs.docker.com/get-started/", "Official introduction to containers, images and Compose.", ["Docker"]),
                ("MDN HTTP Overview", "Technology", "Beginner", "free", "https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview", "Explains HTTP requests, responses, methods and status codes.", ["REST API"]),
                ("Khan Academy Statistics and Probability", "Data", "Beginner", "free", "https://www.khanacademy.org/math/statistics-probability", "Lessons and practice on descriptive statistics, probability and inference.", ["Statistics", "Data Analysis"]),
                ("Moz Beginner's Guide to SEO", "Marketing", "Beginner", "free", "https://moz.com/beginners-guide-to-seo", "Practical guide to search fundamentals, keywords and content.", ["SEO", "Content Writing", "Digital Marketing"]),
                ("freeCodeCamp Relational Database Certification", "Technology", "Intermediate", "plus", "https://www.freecodecamp.org/learn/relational-database/", "Project-based course on SQL, PostgreSQL, Bash and Git.", ["SQL", "PostgreSQL", "Database Design", "Git"]),
                ("Full Stack Open", "Technology", "Intermediate", "plus", "https://fullstackopen.com/en/", "University-level course on React, Node.js, REST APIs and testing.", ["React", "Node.js", "REST API", "MongoDB", "JavaScript"]),
                ("Machine Learning Specialization", "Data", "Advanced", "pro", "https://www.coursera.org/specializations/machine-learning-introduction", "Course sequence on supervised learning, regression and neural networks.", ["Machine Learning", "Python", "Statistics"]),
                ("Meta Front-End Developer Certificate", "Technology", "Intermediate", "pro", "https://www.coursera.org/professional-certificates/meta-front-end-developer", "Professional certificate covering HTML, CSS, JavaScript, React and UI/UX.", ["HTML", "CSS", "JavaScript", "React", "UI/UX Design"]),
            ]
            for title, category, level, access, url, description, skills in demo_resources:
                db.add(Resource(title=title, category=category, skill_level=level, access_level=access,
                    source_url=url, description=description, skills=skills, is_approved=True,
                    reviewed_by_user_id=seed_admin.id if seed_admin else None, reviewed_at=seed_reviewed_at))
        seed_admin = db.scalar(select(User).where(User.email == "admin@interniq.bd"))
        reviewed_at = datetime.now(timezone.utc)
        youtube_courses = [
            ("CS50x: Introduction to Computer Science", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=Harvard+CS50x+full+course",
             "Harvard's free introductory computer science course, with problem sets in C, Python, SQL and web development.",
             ["Computer Science", "C", "Python", "SQL", "Web Development"],
             ["Software Engineer", "Frontend Developer", "Backend Developer", "Data Analyst"]),
            ("Python Programming Full Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+Python+full+course",
             "Search YouTube for freeCodeCamp's full Python programming course and follow along with coding exercises.",
             ["Python", "Programming", "Problem Solving"],
             ["Software Engineer", "Data Analyst", "Data Scientist", "QA Engineer"]),
            ("JavaScript Full Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+JavaScript+full+course",
             "Search for a long-form JavaScript course covering the language basics and practical projects.",
             ["JavaScript", "Programming", "Web Development"],
             ["Software Engineer", "Frontend Developer", "Backend Developer"]),
            ("React Full Course", "Technology", "Intermediate",
             "https://www.youtube.com/results?search_query=freeCodeCamp+React+full+course",
             "Practice building component-based interfaces with a full React course and project walkthrough.",
             ["React", "JavaScript", "Frontend"],
             ["Software Engineer", "Frontend Developer"]),
            ("HTML and CSS Full Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+HTML+CSS+full+course",
             "Learn semantic HTML, modern CSS and responsive layouts through a project-based course.",
             ["HTML", "CSS", "Responsive Design"],
             ["Software Engineer", "Frontend Developer", "UI/UX Designer"]),
            ("SQL Full Course", "Data", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+SQL+full+course",
             "Learn relational databases, SELECT queries, joins and aggregation with practical examples.",
             ["SQL", "Databases", "PostgreSQL"],
             ["Software Engineer", "Backend Developer", "Data Analyst", "Data Scientist", "Business Analyst"]),
            ("Excel for Data Analysis", "Data", "Beginner",
             "https://www.youtube.com/results?search_query=Excel+for+data+analysis+full+course",
             "Practice spreadsheet formulas, cleaning, pivot tables and charts for entry-level analysis work.",
             ["Excel", "Data Analysis", "Spreadsheets"],
             ["Data Analyst", "Business Analyst", "Finance Analyst"]),
            ("Power BI Full Course", "Data", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+Power+BI+full+course",
             "Build interactive dashboards and learn data modeling and visualization with a guided Power BI course.",
             ["Power BI", "Data Visualization", "SQL"],
             ["Data Analyst", "Business Analyst", "Finance Analyst"]),
            ("Python for Data Analysis with Pandas", "Data", "Intermediate",
             "https://www.youtube.com/results?search_query=freeCodeCamp+Pandas+data+analysis+full+course",
             "Work with tabular datasets using Python, pandas, cleaning and exploratory data analysis.",
             ["Python", "Pandas", "Data Analysis"],
             ["Data Analyst", "Data Scientist"]),
            ("Machine Learning Full Course", "Data", "Intermediate",
             "https://www.youtube.com/results?search_query=freeCodeCamp+machine+learning+full+course",
             "Study supervised learning, model evaluation and practical machine-learning workflows.",
             ["Python", "Machine Learning", "Statistics"],
             ["Data Scientist", "Software Engineer"]),
            ("Figma UI/UX Design Course", "Design", "Beginner",
             "https://www.youtube.com/results?search_query=Figma+UI+UX+design+full+course",
             "Practice user flows, wireframes, reusable components and interactive prototypes in Figma.",
             ["Figma", "UI/UX Design", "Prototyping"],
             ["UI/UX Designer", "Frontend Developer"]),
            ("Google Analytics 4 for Beginners", "Marketing", "Beginner",
             "https://www.youtube.com/results?search_query=Google+Analytics+4+beginner+course",
             "Learn web analytics terminology, reports and measurement basics for digital campaigns.",
             ["Google Analytics", "Digital Marketing", "Analytics"],
             ["Digital Marketer", "Marketing Analyst"]),
            ("SEO Fundamentals Course", "Marketing", "Beginner",
             "https://www.youtube.com/results?search_query=Ahrefs+SEO+course+for+beginners",
             "Explore keyword research, on-page SEO, technical SEO and content discovery with guided lessons.",
             ["SEO", "Content Marketing", "Keyword Research"],
             ["Digital Marketer", "Marketing Analyst", "Content Marketer"]),
            ("Digital Marketing Full Course", "Marketing", "Beginner",
             "https://www.youtube.com/results?search_query=digital+marketing+full+course+for+beginners",
             "Build a foundation in audience research, content, social channels and campaign measurement.",
             ["Digital Marketing", "Social Media", "Campaigns"],
             ["Digital Marketer", "Marketing Analyst", "Content Marketer"]),
            ("Manual Software Testing Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=manual+software+testing+full+course",
             "Learn test cases, bug reports, exploratory testing and core QA workflows.",
             ["Software Testing", "Test Cases", "Bug Reporting"],
             ["QA Engineer", "Software Engineer"]),
            ("Postman API Testing Course", "Technology", "Intermediate",
             "https://www.youtube.com/results?search_query=Postman+API+testing+full+course",
             "Practice HTTP requests, collections, environments and automated API checks in Postman.",
             ["API Testing", "Postman", "REST API"],
             ["QA Engineer", "Backend Developer", "Software Engineer"]),
            ("Git and GitHub Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=freeCodeCamp+Git+and+GitHub+course",
             "Practice version control, branches, commits and team collaboration with GitHub.",
             ["Git", "GitHub", "Collaboration"],
             ["Software Engineer", "Frontend Developer", "Backend Developer", "QA Engineer"]),
            ("Docker Full Course", "Technology", "Intermediate",
             "https://www.youtube.com/results?search_query=freeCodeCamp+Docker+full+course",
             "Learn container images, Dockerfiles, networking and Compose through guided examples.",
             ["Docker", "Containers", "DevOps"],
             ["Cloud/DevOps Engineer", "Backend Developer"]),
            ("AWS Cloud Practitioner Course", "Technology", "Beginner",
             "https://www.youtube.com/results?search_query=AWS+Cloud+Practitioner+full+course",
             "Study core cloud concepts, AWS services, security and pricing for an entry-level cloud foundation.",
             ["AWS", "Cloud Computing", "Cloud Fundamentals"],
             ["Cloud/DevOps Engineer", "Software Engineer"]),
            ("Business Analysis Fundamentals", "Business", "Beginner",
             "https://www.youtube.com/results?search_query=business+analyst+full+course+requirements+elicitation",
             "Practice stakeholder analysis, requirements gathering, process mapping and clear documentation.",
             ["Requirements Analysis", "Process Mapping", "Stakeholder Management"],
             ["Business Analyst", "Product Manager"]),
            ("Project Management Fundamentals", "Business", "Beginner",
             "https://www.youtube.com/results?search_query=project+management+full+course+for+beginners",
             "Learn project scope, planning, risk tracking, collaboration and delivery fundamentals.",
             ["Project Management", "Planning", "Communication"],
             ["Project Manager", "Business Analyst", "Product Manager"]),
            ("Financial Modeling with Excel", "Finance", "Intermediate",
             "https://www.youtube.com/results?search_query=financial+modeling+Excel+full+course",
             "Practice spreadsheet-based financial statements, forecasting and model structure.",
             ["Financial Modeling", "Excel", "Finance"],
             ["Finance Analyst", "Business Analyst"]),
            ("Data Structures and Algorithms Course", "Technology", "Intermediate",
             "https://www.youtube.com/results?search_query=freeCodeCamp+data+structures+algorithms+full+course",
             "Strengthen programming interviews with common data structures, algorithm patterns and complexity analysis.",
             ["Data Structures", "Algorithms", "Problem Solving"],
             ["Software Engineer", "Frontend Developer", "Backend Developer"]),
            ("Technical Interview Practice", "Career", "Beginner",
             "https://www.youtube.com/results?search_query=technical+interview+preparation+software+engineering+course",
             "Use guided interview walkthroughs to practice explaining solutions and structuring technical answers.",
             ["Interview Preparation", "Communication", "Problem Solving"],
             ["Software Engineer", "Frontend Developer", "Backend Developer", "QA Engineer"]),
        ]
        existing_youtube_urls = set(db.scalars(
            select(Resource.source_url).where(Resource.source_url.like("https://www.youtube.com/results?search_query=%"))
        ).all())
        for title, category, level, url, description, skills, roles in youtube_courses:
            if url in existing_youtube_urls:
                continue
            db.add(Resource(
                title=title, category=category, skill_level=level, access_level="free",
                source_url=url, description=description, skills=skills, target_roles=roles,
                is_approved=True, reviewed_by_user_id=seed_admin.id if seed_admin else None,
                reviewed_at=reviewed_at,
            ))
            existing_youtube_urls.add(url)
        db.commit()
    finally: db.close()

@app.get("/health")
def health():
    return {"status": "ok", "service": "interniq-bd-api"}

@app.get("/ready")
def readiness(db: Session = Depends(get_db)):
    """Readiness probe: confirms the process can reach its configured database."""
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "reachable"}
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")

@app.post("/api/v1/auth/register")
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)): raise HTTPException(409, "Email already registered")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user); db.flush()
    db.add(StudentProfile(user_id=user.id, department=payload.department))
    db.add(UserSubscription(user_id=user.id, plan_code="free", status="active"))
    refresh_token = issue_refresh_token(db, user)
    db.commit(); db.refresh(user)
    try:
        email_service.send_verification_email(user, db)
    except Exception:
        db.rollback()  # verification mail must never break registration
    return {"access_token":create_token(user.id), "refresh_token":refresh_token, "token_type":TOKEN_TYPE_BEARER, "user":user_dict(user)}

@app.post("/api/v1/auth/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not user or not verify_password(payload.password, user.password_hash): raise HTTPException(401, "Incorrect email or password")
    if not user.is_active: raise HTTPException(403, "This account has been suspended. Contact support.")
    refresh_token = issue_refresh_token(db, user); db.commit()
    return {"access_token":create_token(user.id), "refresh_token":refresh_token, "token_type":TOKEN_TYPE_BEARER, "user":user_dict(user)}

@app.post("/api/v1/auth/refresh")
@app.post("/auth/refresh")
def refresh_tokens(payload: RefreshTokenIn, db: Session = Depends(get_db)):
    user, new_refresh = rotate_refresh_token(db, payload.refresh_token)
    return {"access_token":create_token(user.id), "refresh_token":new_refresh, "token_type":TOKEN_TYPE_BEARER}

@app.post("/api/v1/auth/revoke-sessions")
@app.post("/auth/revoke-sessions")
def revoke_sessions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"revoked": revoke_all_sessions(db, user)}

@app.post("/api/v1/auth/verify-email")
@app.post("/auth/verify-email")
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    email_service.verify_email_token(payload.token, db)
    return {"verified": True}

@app.post("/api/v1/auth/resend-verification")
@app.post("/auth/resend-verification")
def resend_verification(payload: ResendVerificationIn, request: Request, db: Session = Depends(get_db)):
    key = f"{payload.email.lower().strip()}:{request.client.host if request.client else 'unknown'}"
    allowed, retry_after = RESEND_VERIFICATION_LIMITER.is_allowed(key)
    if not allowed:
        return JSONResponse(status_code=429, content={"detail": "Too many requests. Please retry later."}, headers={"Retry-After": str(retry_after)})
    email_service.resend_verification(payload.email, db)
    return {"sent": True}

@app.post("/api/v1/auth/forgot-password")
@app.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)):
    key = f"{payload.email.lower().strip()}:{request.client.host if request.client else 'unknown'}"
    allowed, retry_after = FORGOT_PASSWORD_LIMITER.is_allowed(key)
    if not allowed:
        return JSONResponse(status_code=429, content={"detail": "Too many requests. Please retry later."}, headers={"Retry-After": str(retry_after)})
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if user:
        try:
            email_service.send_password_reset(user, db)
        except Exception:
            db.rollback()
    return {"sent": True}

@app.post("/api/v1/auth/reset-password")
@app.post("/auth/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    user = email_service.reset_password(payload.token, payload.password, db)
    revoke_all_sessions(db, user)
    return {"reset": True}

@app.post("/api/v1/auth/mfa/enroll")
@app.post("/auth/mfa/enroll")
def mfa_enroll(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return mfa_service.enroll_mfa(user, db)

@app.post("/api/v1/auth/mfa/verify")
@app.post("/auth/mfa/verify")
def mfa_verify(payload: MfaVerifyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mfa_service.verify_mfa_code(user, payload.code, db)
    mfa_service.enable_mfa(user, db)
    return {"mfa_enabled": True}

@app.post("/api/v1/auth/mfa/disable")
@app.post("/auth/mfa/disable")
def mfa_disable(payload: MfaDisableIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Current password is incorrect")
    mfa_service.verify_mfa_code(user, payload.code, db)
    mfa_service.disable_mfa(user, db)
    return {"mfa_enabled": False}

@app.get("/api/v1/auth/me")
def me(user: User = Depends(current_user)): return user_dict(user)

def user_dict(user):
    profile = user.profile
    sub = user.subscription
    profile_data = None
    if profile:
        profile_data = {
            "university": profile.university, "department": profile.department,
            "graduation_year": profile.graduation_year, "interests": profile.interests,
            "skills": profile.skills, "full_name": profile.full_name or user.full_name,
            "phone": profile.phone, "alternate_email": profile.alternate_email,
            "date_of_birth": profile.date_of_birth, "gender": profile.gender,
            "address": profile.address, "district": profile.district,
            "division": profile.division, "postal_code": profile.postal_code,
            "headline": profile.headline, "bio": profile.bio,
            "website": profile.website, "linkedin": profile.linkedin,
            "github": profile.github, "portfolio": profile.portfolio,
            "languages": profile.languages, "education": profile.education,
            "experience": profile.experience, "projects": profile.projects,
            "visibility": profile.visibility,
            "profile_photo_url": "/api/v1/students/me/photo" if profile.profile_photo_key else "",
        }
    return {"id":user.id,"email":user.email,"full_name":user.full_name,"role":user.role,"profile":profile_data,"subscription":{"plan_code":sub.plan_code,"status":sub.status} if sub else {"plan_code":"free","status":"active"}}

def record_admin_action(db: Session, actor: User, action: str, entity_type: str, entity_id: str, details: dict | None = None):
    db.add(AdminAuditLog(actor_user_id=actor.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


@app.get("/api/v1/students/me")
def get_profile(user: User = Depends(current_user)): return user_dict(user)["profile"]

@app.patch("/api/v1/students/me")
def update_profile(payload: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.profile:
        user.profile = StudentProfile(user_id=user.id)
    changes = payload.model_dump(exclude_unset=True)
    if "full_name" in changes:
        user.full_name = changes["full_name"] or user.full_name
        setattr(user.profile, "full_name", changes["full_name"])
        changes.pop("full_name")
    for key, value in changes.items(): setattr(user.profile, key, value)
    db.commit(); return user_dict(user)["profile"]

PROFILE_PHOTO_EXTENSIONS = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}

def profile_photo_root() -> str:
    root = os.getenv("PROFILE_PHOTO_STORAGE_DIR", "profile_photos")
    os.makedirs(root, exist_ok=True)
    return root

@app.post("/api/v1/students/me/photo")
async def upload_profile_photo(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    max_bytes = int(os.getenv("PROFILE_PHOTO_MAX_BYTES", str(5 * 1024 * 1024)))
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "Profile photo exceeds the 5 MB limit")
    filename = os.path.basename(file.filename or "photo")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if ext not in PROFILE_PHOTO_EXTENSIONS or content_type not in PROFILE_PHOTO_EXTENSIONS.values():
        raise HTTPException(415, "Unsupported profile photo type. Upload a JPG, PNG or WEBP image.")
    if not data:
        raise HTTPException(400, "Profile photo is empty")
    import uuid as _uuid
    storage_key = f"{user.id}/{_uuid.uuid4()}-{re.sub(r'[^A-Za-z0-9._-]', '_', filename)[:120]}"
    path = os.path.join(profile_photo_root(), storage_key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    if not user.profile:
        user.profile = StudentProfile(user_id=user.id)
    old_key = user.profile.profile_photo_key
    if old_key:
        old_path = os.path.join(profile_photo_root(), old_key)
        if os.path.exists(old_path):
            os.remove(old_path)
    user.profile.profile_photo_key = storage_key
    db.commit(); db.refresh(user)
    return {"profile_photo_url": "/api/v1/students/me/photo", "content_type": content_type}

@app.get("/api/v1/students/me/photo")
def get_profile_photo(user: User = Depends(current_user)):
    if not user.profile or not user.profile.profile_photo_key:
        raise HTTPException(404, "Profile photo not uploaded")
    path = os.path.join(profile_photo_root(), user.profile.profile_photo_key)
    if not os.path.exists(path):
        raise HTTPException(404, "Profile photo file is missing")
    ext = path.rsplit(".", 1)[-1].lower()
    return FileResponse(path, media_type=PROFILE_PHOTO_EXTENSIONS.get(ext, "application/octet-stream"))

@app.delete("/api/v1/students/me/photo")
def delete_profile_photo(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.profile or not user.profile.profile_photo_key:
        raise HTTPException(404, "Profile photo not uploaded")
    path = os.path.join(profile_photo_root(), user.profile.profile_photo_key)
    if os.path.exists(path):
        os.remove(path)
    user.profile.profile_photo_key = ""
    db.commit()
    return {"deleted": True}

@app.get("/api/v1/companies")
def list_companies(q: str = "", limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), response: Response = None, db: Session = Depends(get_db)):
    stmt = select(Company).where(Company.is_active.is_(True)).order_by(Company.name.asc())
    if q.strip(): stmt = stmt.where((Company.name.ilike(f"%{q.strip()}%")) | (Company.industry.ilike(f"%{q.strip()}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if response is not None: response.headers["X-Total-Count"] = str(total)
    return [company_dict(c) for c in db.scalars(stmt.offset(offset).limit(limit)).all()]

def company_dict(c): return {"id":c.id,"name":c.name,"industry":c.industry,"website":c.website,"location":c.location,"description":c.description,"logo_text":c.logo_text,"is_active":c.is_active,"is_verified":getattr(c,"is_verified",False)}

@app.get("/api/v1/admin/companies")
def admin_list_companies(limit: int = Query(100, ge=1, le=250), offset: int = Query(0, ge=0), response: Response = None, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(Company).order_by(Company.name.asc())
    total = db.scalar(select(func.count(Company.id))) or 0
    if response is not None: response.headers["X-Total-Count"] = str(total)
    return [company_dict(c) for c in db.scalars(stmt.offset(offset).limit(limit)).all()]

@app.get("/api/v1/companies/{company_id}")
def company_detail(company_id: str, db: Session = Depends(get_db)):
    c = db.get(Company, company_id)
    if not c or not c.is_active: raise HTTPException(404, "Company not found")
    now = datetime.now(timezone.utc)
    public_jobs = [j for j in c.internships if j.verification_status == "verified" and j.status == "open" and (j.visibility or "public") == "public" and (j.expires_at is None or j.expires_at > now)]
    return {**company_dict(c), "internships":[internship_dict(j) for j in public_jobs]}

@app.get("/api/v1/internships")
def list_internships(q: str = "", category: str = "", location: str = "", work_mode: str = "", limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), response: Response = None, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    stmt = select(Internship).join(Company).where(
        Company.is_active.is_(True),
        Internship.visibility == "public",
        Internship.verification_status.in_(["verified", "sample"]),
        Internship.status.in_(["open", "sample"]),
        ((Internship.expires_at.is_(None)) | (Internship.expires_at > now))
    ).order_by(Internship.created_at.desc())
    if q.strip(): stmt = stmt.where((Internship.title.ilike(f"%{q.strip()}%")) | (Company.name.ilike(f"%{q.strip()}%")) | (Internship.description.ilike(f"%{q.strip()}%")))
    if category.strip(): stmt = stmt.where(Internship.category.ilike(f"%{category.strip()}%"))
    if location.strip(): stmt = stmt.where(Internship.location.ilike(f"%{location.strip()}%"))
    if work_mode.strip(): stmt = stmt.where(Internship.work_mode.ilike(f"%{work_mode.strip()}%"))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    if response is not None: response.headers["X-Total-Count"] = str(total)
    return [internship_dict(j) for j in db.scalars(stmt.offset(offset).limit(limit)).all()]

def parse_expiry(value: str | None):
    if not value: return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        raise HTTPException(422, "expires_at must be a valid ISO-8601 date/time")

def internship_dict(j):
    created = j.created_at
    age_days = max(0, (datetime.now(timezone.utc) - (created.replace(tzinfo=timezone.utc) if created and created.tzinfo is None else created)).days) if created else None
    freshness = "new" if age_days is not None and age_days <= 3 else "recent" if age_days is not None and age_days <= 14 else "older"
    university = getattr(j, "university", None)
    return {"id":j.id,"company_id":j.company_id,"company":company_dict(j.company),"title":j.title,"category":j.category,"location":j.location,"work_mode":j.work_mode,"stipend":j.stipend,"duration":j.duration,"deadline":j.deadline,"description":j.description,"skills":j.skills,"source_url":j.source_url,"source_name":j.source_name,"verification_status":j.verification_status,"status":j.status,"visibility":getattr(j,"visibility","public") or "public","university_id":getattr(j,"university_id",None),"university_name":university.name if university else None,"moderation_reason":j.moderation_reason,"reviewed_at":j.reviewed_at.isoformat() if j.reviewed_at else None,"expires_at":j.expires_at.isoformat() if j.expires_at else None,"created_at":j.created_at.isoformat() if j.created_at else None,"freshness_status":freshness}

@app.get("/api/v1/internships/{internship_id}")
def internship_detail(internship_id: str, db: Session = Depends(get_db)):
    j = db.get(Internship, internship_id)
    if not j or not j.company.is_active: raise HTTPException(404, "Internship not found")
    if (j.visibility or "public") != "public": raise HTTPException(404, "Internship not found")
    if j.verification_status not in ("verified", "sample") or j.status not in ("open", "sample"):
        raise HTTPException(404, "Internship not found")
    if j.expires_at and j.expires_at <= datetime.now(timezone.utc): raise HTTPException(404, "Internship has expired")
    return internship_dict(j)


def _ensure_listing_student_access(listing: Internship, user: User | None, db: Session) -> None:
    """Enforce university-only listing eligibility for authenticated users."""
    if (listing.visibility or "public") == "public":
        return
    if listing.verification_status != "verified" or listing.status != "open":
        raise HTTPException(404, "Open internship not found")
    if listing.expires_at and ensure_utc(listing.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(404, "Open internship not found")
    if not listing.company or not listing.company.is_active:
        raise HTTPException(404, "Open internship not found")
    university = db.get(University, listing.university_id) if listing.university_id else None
    if not university or not university.is_verified or not university.is_active:
        raise HTTPException(404, "Open internship not found")
    if not user or user.role != "student":
        raise HTTPException(403, "Verified university students only")
    verified = db.scalar(select(UniversityStudentVerification).where(
        UniversityStudentVerification.student_user_id == user.id,
        UniversityStudentVerification.university_id == university.id,
        UniversityStudentVerification.status == "verified"))
    if not verified:
        raise HTTPException(403, "Verify your student status with the partner university to access this opportunity")

APPLICATION_STATUSES = {"saved", "preparing", "applied", "assessment", "interview", "offered", "rejected", "withdrawn"}
# Students may only move their own application forward; never silently downgrade.
STATUS_RANK = {"saved": 0, "preparing": 1, "applied": 2, "assessment": 3, "interview": 4, "offered": 5, "rejected": 6, "withdrawn": 6}

def latest_cv(db: Session, user_id: str):
    return db.scalar(select(CvUpload).where(CvUpload.user_id == user_id).order_by(CvUpload.uploaded_at.desc()))

def candidate_skills_for(db: Session, user: User, cv: CvUpload | None = None):
    """Union of profile skills and CV-extracted skills, with provenance."""
    profile_skills = list(user.profile.skills or []) if user.profile else []
    cv_skills = list(cv.extracted_skills or []) if cv else []
    merged = list({s.lower(): s for s in profile_skills + cv_skills}.values())
    if profile_skills and cv_skills: source = "cv+profile"
    elif cv_skills: source = "cv"
    elif profile_skills: source = "profile"
    else: source = "none"
    return merged, source

def compute_and_store_match(db: Session, application: Application, user: User, cv: CvUpload | None = None) -> dict:
    listing = db.get(Internship, application.internship_id)
    if cv is None and application.cv_upload_id:
        cv = db.get(CvUpload, application.cv_upload_id)
    if cv is None:
        cv = latest_cv(db, user.id)
    skills, source = candidate_skills_for(db, user, cv)
    result = compute_match(skills, listing) if listing else {"score": None, "matched_skills": [], "missing_skills": [], "required_skills": []}
    application.match_score = result["score"]
    application.matched_skills = result["matched_skills"]
    application.missing_skills = result["missing_skills"]
    application.match_computed_at = datetime.now(timezone.utc)
    if cv is not None:
        application.cv_upload_id = cv.id
    db.flush()
    return {**result, "source": source}

@app.post("/api/v1/applications")
def create_application(payload: ApplicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if payload.status not in ("saved", "preparing", "applied"):
        raise HTTPException(422, "New applications can only be saved, prepared or submitted as applied")
    listing = db.get(Internship, payload.internship_id)
    if not listing or not listing.company.is_active or listing.verification_status not in ("verified", "sample") or listing.status not in ("open", "sample"):
        raise HTTPException(404, "Open internship not found")
    if listing.expires_at and ensure_utc(listing.expires_at) <= datetime.now(timezone.utc): raise HTTPException(409, "This internship has expired")
    _ensure_listing_student_access(listing, user, db)
    cv = None
    if payload.cv_upload_id:
        cv = db.get(CvUpload, payload.cv_upload_id)
        if not cv or cv.user_id != user.id: raise HTTPException(404, "CV not found")
    existing = db.scalar(select(Application).where(Application.user_id==user.id, Application.internship_id==payload.internship_id))
    if existing:
        if STATUS_RANK.get(payload.status, 0) > STATUS_RANK.get(existing.status, 0):
            existing.status = payload.status
            existing.status_changed_at = datetime.now(timezone.utc)
        if payload.notes: existing.notes = payload.notes
        if cv is not None: existing.cv_upload_id = cv.id
        compute_and_store_match(db, existing, user, cv)
        db.commit(); db.refresh(existing)
        return application_dict(existing, db)
    app_row = Application(user_id=user.id, internship_id=payload.internship_id, status=payload.status,
                          notes=payload.notes, cv_upload_id=cv.id if cv else None,
                          status_changed_at=datetime.now(timezone.utc))
    db.add(app_row); db.flush()
    compute_and_store_match(db, app_row, user, cv)
    if payload.status == "applied":
        owner = db.get(User, listing.company.owner_user_id) if listing.company and listing.company.owner_user_id else None
        notify_service.application_received(db, app_row, owner, user, listing.title, listing.company.name if listing.company else "")
    db.commit(); db.refresh(app_row)
    return application_dict(app_row, db)

def application_dict(a, db):
    j=db.get(Internship,a.internship_id)
    if not j:
        return {"id":a.id,"internship_id":a.internship_id,"title":"(listing removed)","company":"","status":a.status,"notes":a.notes,"created_at":a.created_at.isoformat() if a.created_at else None,"match_score":a.match_score,"matched_skills":a.matched_skills or [],"missing_skills":a.missing_skills or [],"is_shortlisted":bool(a.is_shortlisted),"cv_upload_id":a.cv_upload_id}
    return {"id":a.id,"internship_id":a.internship_id,"title":j.title,"company":j.company.name if j.company else "","company_id":j.company_id,"status":a.status,"notes":a.notes,"created_at":a.created_at.isoformat() if a.created_at else None,"match_score":a.match_score,"matched_skills":a.matched_skills or [],"missing_skills":a.missing_skills or [],"match_computed_at":a.match_computed_at.isoformat() if a.match_computed_at else None,"is_shortlisted":bool(a.is_shortlisted),"shortlisted_at":a.shortlisted_at.isoformat() if a.shortlisted_at else None,"cv_upload_id":a.cv_upload_id,"status_changed_at":a.status_changed_at.isoformat() if a.status_changed_at else None}

@app.get("/api/v1/applications")
def list_applications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [application_dict(a, db) for a in db.scalars(select(Application).where(Application.user_id==user.id).order_by(Application.created_at.desc())).all()]

@app.patch("/api/v1/applications/{application_id}")
def update_application(application_id: str, payload: ApplicationUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a=db.get(Application,application_id)
    if not a or a.user_id != user.id: raise HTTPException(404,"Application not found")
    changed = payload.status is not None and payload.status != a.status
    if payload.status is not None: a.status=payload.status
    if payload.notes is not None: a.notes=payload.notes
    if changed:
        a.status_changed_at = datetime.now(timezone.utc)
        listing = db.get(Internship, a.internship_id)
        if payload.status == "withdrawn" and listing and listing.company and listing.company.owner_user_id:
            owner = db.get(User, listing.company.owner_user_id)
            if owner:
                notify_service.notify(db, owner, type="application_withdrawn",
                    subject=f"Application withdrawn: {listing.title}",
                    body=f"{user.full_name} withdrew their application for {listing.title} at {listing.company.name}.",
                    application_id=a.id, category="application", action_url="/company")
    db.commit(); db.refresh(a); return application_dict(a,db)

@app.get("/api/v1/subscriptions/plans")
def subscription_plans(): return [{"code":k,**v} for k,v in PLANS.items()]

@app.get("/api/v1/subscriptions/me")
def my_subscription(user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub=user.subscription
    plan=PLANS.get(sub.plan_code if sub else "free", PLANS["free"])
    return {"plan_code":sub.plan_code if sub else "free","status":sub.status if sub else "active","plan":plan,"payment_integration":"not_connected"}

@app.post("/api/v1/preparation/plans")
def create_preparation(payload: PlanIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job=db.get(Internship,payload.internship_id)
    if not job: raise HTTPException(404,"Internship not found")
    usage=check_entitlement(user,"ai_plan",db)
    skill_tasks=[{"day":1,"title":"Understand the role and requirements","description":"Review the job description and identify the core expectations.","done":False},{"day":2,"title":f"Build foundations: {', '.join(job.skills[:2]) or 'role fundamentals'}","description":"Study the most important skills listed for this position.","done":False},{"day":3,"title":"Apply your knowledge","description":"Build or review a small practical example related to the role.","done":False},{"day":4,"title":"Explain your projects","description":"Prepare clear explanations of your contributions, decisions and challenges.","done":False},{"day":5,"title":"Practice technical or business questions","description":"Complete a focused question set for this position.","done":False},{"day":6,"title":"Prepare for HR questions","description":"Practice your introduction, motivation and behavioral examples.","done":False},{"day":7,"title":"Mock interview and review","description":"Complete a practice interview and revise weak areas.","done":False}]
    tasks=skill_tasks[:payload.duration_days] if payload.duration_days<7 else skill_tasks + [{"day":d,"title":"Revision and practice","description":"Revisit weak topics and complete a short practice session.","done":False} for d in range(8,payload.duration_days+1)]
    plan=PreparationPlan(user_id=user.id,internship_id=job.id,title=f"{job.title} preparation plan",duration_days=payload.duration_days,tasks=tasks)
    db.add(plan); db.commit(); db.refresh(plan)
    return {"id":plan.id,"title":plan.title,"duration_days":plan.duration_days,"tasks":plan.tasks,"usage":usage,"notice":"Starter roadmap generated from the listing skills. Connect an LLM provider for richer personalized coaching."}

@app.get("/api/v1/preparation/plans")
def list_preparation(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id":p.id,"title":p.title,"duration_days":p.duration_days,"tasks":p.tasks,"created_at":p.created_at.isoformat()} for p in db.scalars(select(PreparationPlan).where(PreparationPlan.user_id==user.id).order_by(PreparationPlan.created_at.desc())).all()]

@app.post("/api/v1/interviews/start")
def start_interview(payload: InterviewStartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    usage=check_entitlement(user,"mock_interview",db)
    qbank={"HR":["Tell me about yourself and your academic journey.","Why are you interested in this internship and this role?","Describe a challenge you faced and how you handled it.","How do you manage competing priorities and deadlines?"],"Technical":["Explain a project you have built and the technical decisions you made.","How would you debug an API that returns an unexpected response?","Describe how you would design and test a simple CRUD feature.","What is one technical concept you recently learned and applied?"],"Business":["How would you research a potential customer segment in Bangladesh?","How would you qualify a business lead?","Describe how you would handle a prospect who is not responding.","How would you measure the success of a small outreach campaign?"]}
    kind=payload.interview_type if payload.interview_type in qbank else "HR"
    session=MockInterview(user_id=user.id,role_title=payload.role_title,interview_type=kind,questions=qbank[kind])
    db.add(session); db.commit(); db.refresh(session)
    return {"id":session.id,"role_title":session.role_title,"interview_type":kind,"questions":session.questions,"usage":usage}

@app.post("/api/v1/interviews/{interview_id}/submit")
def submit_interview(interview_id: str, payload: InterviewSubmitIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session=db.get(MockInterview,interview_id)
    if not session or session.user_id!=user.id: raise HTTPException(404,"Interview session not found")
    if len(payload.answers)!=len(session.questions): raise HTTPException(400,"Please answer every question")
    quality=sum(1 for a in payload.answers if len(a.strip())>=45)
    score=round(quality/len(payload.answers)*100)
    result=evaluate_answers(session.questions, payload.answers)
    session.answers=payload.answers
    session.score=result.get("score")
    session.feedback=result["feedback"]
    db.add(AIUsageLog(user_id=user.id, feature="mock_interview_evaluation", provider=result["evaluation_type"], input_chars=sum(len(x) for x in payload.answers), output_chars=len(session.feedback)))
    db.commit()
    return {**result,"completed":True}

@app.get("/api/v1/ai/status")
def ai_status(user: User = Depends(current_user)):
    return {"provider_configured":ai_provider.configured,"provider_mode":"llm" if ai_provider.configured else "deterministic_fallback","model":ai_provider.model if ai_provider.configured else None,"rag_mode":"lexical_retrieval","notice":"No provider credentials are exposed by this endpoint."}

@app.post("/api/v1/ai/assistant")
def ai_assistant(payload: AIChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    usage=check_entitlement(user,"ai_assistant",db)
    docs=[]
    for doc in db.scalars(select(AIKnowledgeDocument).where(AIKnowledgeDocument.is_approved==True).order_by(AIKnowledgeDocument.created_at.desc()).limit(500)).all():
        docs.append({"id":doc.id,"title":doc.title,"content":doc.content,"source_url":doc.source_url,"category":doc.category})
    jobs=db.scalars(select(Internship).where(Internship.visibility=="public",Internship.verification_status=="verified",Internship.status=="open").order_by(Internship.created_at.desc()).limit(300)).all()
    for job in jobs:
        docs.append({"id":job.id,"title":f"{job.title} — {job.company.name if job.company else 'Company'}","content":f"Company: {job.company.name if job.company else 'Unknown'}\nCategory: {job.category}\nLocation: {job.location}\nWork mode: {job.work_mode}\nStipend: {job.stipend}\nDeadline: {job.deadline}\nSkills: {', '.join(job.skills or [])}\nDescription: {job.description}","source_url":job.source_url,"category":"verified_internship"})
    matches=retrieve_knowledge(payload.question,docs,5)
    answer,mode=assistant_answer(payload.question,matches)
    db.add(AIUsageLog(user_id=user.id,feature="career_assistant",provider=mode,input_chars=len(payload.question),output_chars=len(answer)))
    db.commit()
    return {"answer":answer,"mode":mode,"sources":[{"title":x["title"],"url":x.get("source_url") or "","category":x.get("category")} for x in matches],"usage":usage,"disclaimer":"AI output may be incomplete. Verify important vacancy details with the original employer source."}

@app.post("/api/v1/ai/cv-analyze")
def ai_cv_analyze(payload: CVAnalyzeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    usage=check_entitlement(user,"cv_analysis",db)
    result=analyze_cv(payload.cv_text,payload.target_role,payload.required_skills)
    db.add(AIUsageLog(user_id=user.id,feature="cv_analysis",provider=result["evaluation_mode"],input_chars=len(payload.cv_text),output_chars=len(result["feedback"])))
    db.commit()
    return {**result,"usage":usage}

@app.get("/api/v1/admin/ai/knowledge")
def admin_ai_knowledge(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    docs=db.scalars(select(AIKnowledgeDocument).order_by(AIKnowledgeDocument.created_at.desc()).limit(200)).all()
    return [{"id":d.id,"title":d.title,"content":d.content,"source_url":d.source_url,"category":d.category,"is_approved":d.is_approved,"created_at":d.created_at.isoformat()} for d in docs]

@app.post("/api/v1/admin/ai/knowledge")
def create_ai_knowledge(payload: AIKnowledgeIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if payload.source_url and not payload.source_url.startswith("https://"):
        raise HTTPException(400,"Knowledge source URLs must use HTTPS")
    doc=AIKnowledgeDocument(title=payload.title,content=payload.content,source_url=payload.source_url,category=payload.category,is_approved=payload.is_approved,created_by_user_id=user.id)
    db.add(doc); db.commit(); db.refresh(doc)
    record_admin_action(db,user,"ai.knowledge_created","ai_knowledge",doc.id,{"approved":doc.is_approved}); db.commit()
    return {"id":doc.id,"title":doc.title,"is_approved":doc.is_approved}

@app.patch("/api/v1/admin/ai/knowledge/{document_id}/approval")
def approve_ai_knowledge(document_id: str, payload: dict, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    doc=db.get(AIKnowledgeDocument,document_id)
    if not doc: raise HTTPException(404,"Knowledge document not found")
    approved=payload.get("is_approved")
    if not isinstance(approved,bool): raise HTTPException(400,"is_approved must be boolean")
    doc.is_approved=approved
    record_admin_action(db,user,"ai.knowledge_approval_changed","ai_knowledge",doc.id,{"approved":approved}); db.commit()
    return {"id":doc.id,"is_approved":doc.is_approved}

@app.get("/api/v1/admin/ai/usage")
def admin_ai_usage(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    total=db.scalar(select(func.count(AIUsageLog.id))) or 0
    by_feature=db.execute(select(AIUsageLog.feature,func.count(AIUsageLog.id)).group_by(AIUsageLog.feature)).all()
    return {"total_requests":total,"by_feature":[{"feature":k,"requests":v} for k,v in by_feature],"provider_configured":ai_provider.configured}

@app.get("/api/v1/admin/overview")
def admin_overview(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {"students":db.scalar(select(func.count(User.id)).where(User.role=="student")) or 0,"companies":db.scalar(select(func.count(Company.id))) or 0,"internships":db.scalar(select(func.count(Internship.id))) or 0,"pending":db.scalar(select(func.count(Internship.id)).where(Internship.verification_status=="pending")) or 0,"universities":db.scalar(select(func.count(University.id))) or 0,"pending_universities":db.scalar(select(func.count(University.id)).where(University.is_verified.is_(False))) or 0}

@app.get("/api/v1/admin/audit-logs")
def admin_audit_logs(limit: int = Query(100, ge=1, le=250), user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": row.id, "actor_user_id": row.actor_user_id, "action": row.action, "entity_type": row.entity_type, "entity_id": row.entity_id, "details": row.details, "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]


@app.get("/api/v1/admin/users")
def admin_users(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    users = db.scalars(select(User).where(User.role == "student").order_by(User.created_at.desc())).all()
    return [{**user_dict(item), "is_active": item.is_active, "created_at": item.created_at.isoformat() if item.created_at else None} for item in users]

@app.patch("/api/v1/admin/users/{user_id}/status")
def admin_update_user_status(user_id: str, payload: AccountStatusIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or target.role != "student": raise HTTPException(404, "Student account not found")
    target.is_active = payload.is_active
    record_admin_action(db, user, "student.status_changed", "student", target.id, {"is_active": target.is_active})
    db.commit()
    return {"id": target.id, "is_active": target.is_active}

@app.patch("/api/v1/admin/internships/{internship_id}/status")
def admin_update_internship_status(internship_id: str, payload: ListingStatusIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = db.get(Internship, internship_id)
    if not item: raise HTTPException(404, "Internship not found")
    status = payload.status
    item.status = status
    record_admin_action(db, user, "internship.status_changed", "internship", item.id, {"status": status})
    db.commit()
    return internship_dict(item)

@app.post("/api/v1/recruiters/register")
def recruiter_register(payload: RecruiterRegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    if db.scalar(select(Company).where(func.lower(Company.name) == payload.company_name.lower().strip())):
        raise HTTPException(409, "Company already exists. Contact support to request access.")
    website = payload.website.strip()
    if not website.startswith(("https://", "http://")):
        raise HTTPException(422, "Company website must start with https:// or http://")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password), role="recruiter")
    db.add(user); db.flush()
    company = Company(name=payload.company_name.strip(), industry=payload.industry.strip(), website=website,
        location=payload.location.strip(), description=payload.description.strip(), owner_user_id=user.id,
        is_active=False, is_verified=False, logo_text="".join(x[0] for x in payload.company_name.split()[:2]).upper())
    db.add(company); db.flush()
    refresh_token = issue_refresh_token(db, user)
    db.commit(); db.refresh(user)
    return {"access_token": create_token(user.id), "refresh_token":refresh_token, "token_type":TOKEN_TYPE_BEARER, "user":user_dict(user), "company_status":"pending_review"}

def recruiter_company(user: User, db: Session):
    if user.role != "recruiter": raise HTTPException(403, "Recruiter account required")
    company = db.scalar(select(Company).where(Company.owner_user_id == user.id))
    if not company: raise HTTPException(404, "Company profile not found")
    return company

@app.get("/api/v1/recruiter/company")
def recruiter_get_company(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    return {**company_dict(c), "approval_status":"approved" if c.is_verified and c.is_active else "pending_review"}

@app.get("/api/v1/recruiter/dashboard")
def recruiter_dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    jobs = db.scalars(select(Internship).where(Internship.company_id == c.id).order_by(Internship.created_at.desc())).all()
    job_ids = [j.id for j in jobs]
    applications = db.scalars(select(Application).where(Application.internship_id.in_(job_ids)).order_by(Application.created_at.desc())).all() if job_ids else []
    return {"company":{**company_dict(c),"approval_status":"approved" if c.is_verified and c.is_active else "pending_review"},
      "metrics":{"listings":len(jobs),"open_listings":sum(1 for j in jobs if j.status=="open"),"applications":len(applications),"new_applications":sum(1 for a in applications if a.status=="applied")},
      "listings":[internship_dict(j) for j in jobs]}

@app.post("/api/v1/recruiter/listings")
def recruiter_create_listing(payload: RecruiterListingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    if not c.is_verified or not c.is_active: raise HTTPException(403, "Company verification is required before publishing listings")
    values = payload.model_dump(); values["expires_at"] = parse_expiry(values.pop("expires_at", None))
    j = Internship(company_id=c.id, **values, verification_status="pending", status="open", source_name="Company recruiter portal")
    db.add(j); db.commit(); db.refresh(j)
    return internship_dict(j)

@app.patch("/api/v1/recruiter/listings/{listing_id}")
def recruiter_update_listing(listing_id: str, payload: RecruiterListingUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db); j = db.get(Internship, listing_id)
    if not j or j.company_id != c.id: raise HTTPException(404, "Listing not found")
    changes = payload.model_dump(exclude_unset=True)
    if "expires_at" in changes: changes["expires_at"] = parse_expiry(changes["expires_at"])
    for key,value in changes.items(): setattr(j,key,value.strip() if isinstance(value,str) else value)
    j.verification_status = "pending"; j.reviewed_at = None; j.reviewed_by_user_id = None
    db.commit(); db.refresh(j); return internship_dict(j)

def recruiter_application_row(a: Application, db: Session) -> dict:
    j = db.get(Internship, a.internship_id); student = db.get(User, a.user_id)
    profile_skills = list(student.profile.skills or []) if student and student.profile else []
    cv_row = db.get(CvUpload, a.cv_upload_id) if a.cv_upload_id else None
    return {"id": a.id, "internship_id": a.internship_id, "job_title": j.title if j else "",
      "student_id": a.user_id, "student_name": student.full_name if student else "Student",
      "student_email": student.email if student else "", "student_skills": profile_skills,
      "status": a.status, "notes": a.notes,
      "match_score": a.match_score, "matched_skills": a.matched_skills or [],
      "missing_skills": a.missing_skills or [],
      "match_computed_at": a.match_computed_at.isoformat() if a.match_computed_at else None,
      "is_shortlisted": bool(a.is_shortlisted),
      "shortlisted_at": a.shortlisted_at.isoformat() if a.shortlisted_at else None,
      "cv_upload_id": a.cv_upload_id,
      "cv_filename": cv_row.original_filename if cv_row else None,
      "created_at": a.created_at.isoformat() if a.created_at else None,
      "status_changed_at": a.status_changed_at.isoformat() if a.status_changed_at else None}

@app.get("/api/v1/recruiter/applications")
def recruiter_applications(sort: str = Query("recent", pattern="^(recent|ranked)$"), user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    rows = db.scalars(select(Application).join(Internship, Application.internship_id == Internship.id).where(Internship.company_id == c.id, Application.status.not_in(["saved", "withdrawn"])).order_by(Application.created_at.desc())).all()
    result = [recruiter_application_row(a, db) for a in rows]
    if sort == "ranked":
        result.sort(key=lambda r: (r["match_score"] is None, -(r["match_score"] or 0), r["created_at"] or ""))
    return result

@app.patch("/api/v1/recruiter/applications/{application_id}")
def recruiter_update_application(application_id: str, payload: RecruiterApplicationStatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    a = db.get(Application, application_id)
    listing = db.get(Internship, a.internship_id) if a else None
    if not a or not listing or listing.company_id != c.id:
        raise HTTPException(404, "Application not found")
    student = db.get(User, a.user_id)
    previous = a.status
    now = datetime.now(timezone.utc)
    if payload.status == "shortlisted":
        # Shortlisting is a flag, not a pipeline stage: keep the stage, set the flag.
        if not a.is_shortlisted:
            a.is_shortlisted = True; a.shortlisted_at = now
            if student:
                notify_service.application_shortlisted(db, a, student, listing.title, c.name)
    else:
        a.status = payload.status; a.status_changed_at = now
        if payload.status == "rejected":
            a.is_shortlisted = False; a.shortlisted_at = None
        if student and payload.status != previous:
            notify_service.application_status_changed(db, a, student, listing.title, c.name)
    if payload.notes.strip():
        a.notes = payload.notes.strip()
    db.commit(); db.refresh(a)
    return recruiter_application_row(a, db)

@app.patch("/api/v1/admin/companies/{company_id}/verification")
def admin_verify_company(company_id: str, payload: dict, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    c=db.get(Company,company_id)
    if not c: raise HTTPException(404,"Company not found")
    approved=bool(payload.get("approved"))
    c.is_verified=approved; c.is_active=approved
    record_admin_action(db,user,"company.verification_changed","company",c.id,{"approved":approved})
    db.commit(); return {**company_dict(c),"approval_status":"approved" if approved else "pending_review"}

@app.post("/api/v1/admin/companies")
def admin_create_company(payload: CompanyIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if db.scalar(select(Company).where(Company.name==payload.name)): raise HTTPException(409,"Company already exists")
    c=Company(**payload.model_dump(),is_verified=True,logo_text="".join(x[0] for x in payload.name.split()[:2]).upper()); db.add(c); db.flush()
    record_admin_action(db, user, "company.created", "company", c.id, {"name": c.name})
    db.commit(); db.refresh(c); return company_dict(c)

@app.patch("/api/v1/admin/companies/{company_id}")
def admin_update_company(company_id: str, payload: CompanyUpdateIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if not company: raise HTTPException(404, "Company not found")
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and db.scalar(select(Company).where(Company.name == changes["name"], Company.id != company_id)):
        raise HTTPException(409, "Another company already uses this name")
    for key, value in changes.items(): setattr(company, key, value.strip() if isinstance(value, str) else value)
    if "name" in changes: company.logo_text = "".join(x[0] for x in company.name.split()[:2]).upper()
    record_admin_action(db, user, "company.updated", "company", company.id, {"fields": list(changes)})
    db.commit(); db.refresh(company); return company_dict(company)

@app.delete("/api/v1/admin/companies/{company_id}")
def admin_archive_company(company_id: str, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if not company: raise HTTPException(404, "Company not found")
    company.is_active = False
    for listing in company.internships:
        if listing.status in ("open", "sample"): listing.status = "archived"
    record_admin_action(db, user, "company.archived", "company", company.id, {"name": company.name})
    db.commit(); return {"id": company.id, "is_active": False}

@app.post("/api/v1/admin/internships")
def admin_create_internship(payload: InternshipIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if not db.get(Company,payload.company_id): raise HTTPException(404,"Company not found")
    values = payload.model_dump(); values["expires_at"] = parse_expiry(values.pop("expires_at", None))
    j=Internship(**values,verification_status="pending",status="open"); db.add(j); db.flush()
    record_admin_action(db, user, "internship.created", "internship", j.id, {"title": j.title, "verification_status": "pending"})
    db.commit(); db.refresh(j); return internship_dict(j)

@app.patch("/api/v1/admin/internships/{internship_id}/verification")
def admin_verify_internship(internship_id: str, payload: VerificationIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    j=db.get(Internship,internship_id)
    if not j: raise HTTPException(404,"Internship not found")
    status=payload.verification_status
    j.verification_status=status
    j.moderation_reason = payload.reason.strip()
    j.reviewed_by_user_id = user.id
    j.reviewed_at = datetime.now(timezone.utc)
    record_admin_action(db, user, "internship.verification_changed", "internship", j.id, {"verification_status": status, "reason": j.moderation_reason})
    db.commit(); return internship_dict(j)

@app.get("/api/v1/admin/internships")
def admin_internships(limit: int = Query(100, ge=1, le=250), offset: int = Query(0, ge=0), response: Response = None, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(Internship).order_by(Internship.created_at.desc())
    total = db.scalar(select(func.count(Internship.id))) or 0
    if response is not None: response.headers["X-Total-Count"] = str(total)
    return [internship_dict(j) for j in db.scalars(stmt.offset(offset).limit(limit)).all()]

@app.patch("/api/v1/admin/internships/{internship_id}")
def admin_update_internship(internship_id: str, payload: InternshipUpdateIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = db.get(Internship, internship_id)
    if not item: raise HTTPException(404, "Internship not found")
    changes = payload.model_dump(exclude_unset=True)
    if "company_id" in changes and not db.get(Company, changes["company_id"]): raise HTTPException(404, "Company not found")
    if "expires_at" in changes: changes["expires_at"] = parse_expiry(changes["expires_at"])
    for key, value in changes.items(): setattr(item, key, value.strip() if isinstance(value, str) else value)
    record_admin_action(db, user, "internship.updated", "internship", item.id, {"fields": list(changes)})
    db.commit(); db.refresh(item); return internship_dict(item)

@app.delete("/api/v1/admin/internships/{internship_id}")
def admin_archive_internship(internship_id: str, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    item = db.get(Internship, internship_id)
    if not item: raise HTTPException(404, "Internship not found")
    item.status = "archived"
    record_admin_action(db, user, "internship.archived", "internship", item.id, {"title": item.title})
    db.commit(); return {"id": item.id, "status": "archived"}

@app.post("/api/v1/admin/internships/expire")
def admin_expire_internships(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    expired = db.scalars(select(Internship).where(Internship.status == "open", Internship.expires_at.is_not(None), Internship.expires_at <= now)).all()
    for item in expired:
        item.status = "closed"
        record_admin_action(db, user, "internship.auto_expired", "internship", item.id, {"expires_at": item.expires_at.isoformat() if item.expires_at else None})
    db.commit()
    return {"expired_count": len(expired), "checked_at": now.isoformat()}

@app.patch("/api/v1/admin/users/{user_id}/subscription")
def admin_assign_subscription(user_id: str, payload: SubscriptionAssignIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target: raise HTTPException(404, "User not found")
    code = payload.plan_code
    sub = target.subscription
    if not sub:
        sub = UserSubscription(user_id=target.id, plan_code=code, status="active", payment_provider="manual_admin")
        db.add(sub)
    else:
        sub.plan_code = code
        sub.status = "active"
        sub.payment_provider = "manual_admin"
    record_admin_action(db, user, "subscription.manually_assigned", "user", target.id, {"plan_code": code, "payment_collected": False})
    db.commit()
    return {"user_id": target.id, "plan_code": code, "status": "active", "note": "Manual administrative assignment; no payment was collected."}

@app.get("/api/v1/subscriptions/usage")
def subscription_usage(user: User = Depends(current_user), db: Session = Depends(get_db)):
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    records = db.scalars(select(UsageRecord).where(UsageRecord.user_id == user.id, UsageRecord.period_key == period)).all()
    return {"period": period, "usage": {r.feature: r.count for r in records}}


# ---- Internship source registry and RSS ingestion ----
def validate_public_feed_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(400, "Feed URL must be a public HTTPS URL without embedded credentials")
    if parsed.port not in (None, 443):
        raise HTTPException(400, "Only standard HTTPS port 443 is allowed")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except OSError:
        raise HTTPException(400, "Feed hostname could not be resolved")
    for item in addresses:
        ip = ipaddress.ip_address(item[4][0])
        if not ip.is_global:
            raise HTTPException(400, "Private or reserved network destinations are not allowed")
    return raw_url.strip()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def source_dict(source: InternshipSource, db: Session):
    company = db.get(Company, source.company_id)
    return {"id": source.id, "company_id": source.company_id, "company": company.name if company else "", "name": source.name, "feed_url": source.feed_url, "category": source.category, "location": source.location, "work_mode": source.work_mode, "is_active": source.is_active, "last_synced_at": source.last_synced_at.isoformat() if source.last_synced_at else None, "last_sync_status": source.last_sync_status, "last_sync_message": source.last_sync_message, "consecutive_failures": source.consecutive_failures, "last_success_at": source.last_success_at.isoformat() if source.last_success_at else None, "next_sync_at": source.next_sync_at.isoformat() if source.next_sync_at else None, "last_http_status": source.last_http_status, "last_item_count": source.last_item_count, "total_imported": source.total_imported}

def rss_text(node, names):
    for name in names:
        found = node.find(name)
        if found is not None and found.text:
            return " ".join(found.text.split())
    return ""

@app.get("/api/v1/admin/sources")
def admin_list_sources(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [source_dict(x, db) for x in db.scalars(select(InternshipSource).order_by(InternshipSource.created_at.desc())).all()]

@app.post("/api/v1/admin/sources")
def admin_create_source(payload: InternshipSourceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if not db.get(Company, payload.company_id):
        raise HTTPException(404, "Company not found")
    safe_url = validate_public_feed_url(payload.feed_url)
    if db.scalar(select(InternshipSource).where(InternshipSource.feed_url == safe_url)):
        raise HTTPException(409, "This feed URL is already registered")
    source = InternshipSource(**{**payload.model_dump(), "feed_url": safe_url})
    db.add(source); db.flush()
    record_admin_action(db, user, "source.created", "internship_source", source.id, {"name": source.name})
    db.commit(); db.refresh(source)
    return source_dict(source, db)

@app.patch("/api/v1/admin/sources/{source_id}")
def admin_update_source(source_id: str, payload: SourceUpdateIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    source = db.get(InternshipSource, source_id)
    if not source: raise HTTPException(404, "Source not found")
    if payload.is_active is not None: source.is_active = payload.is_active
    if payload.name is not None: source.name = payload.name.strip()
    record_admin_action(db, user, "source.updated", "internship_source", source.id, {"is_active": source.is_active, "name": source.name})
    db.commit(); return source_dict(source, db)

@app.post("/api/v1/admin/sources/{source_id}/sync")
def admin_sync_source(source_id: str, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    source = db.get(InternshipSource, source_id)
    if not source: raise HTTPException(404, "Source not found")
    try:
        result = sync_source(db, source)
        record_admin_action(db, user, "source.synced", "internship_source", source.id, result)
        db.commit()
        return result
    except HTTPException:
        raise

@app.get("/api/v1/admin/source-health")
def admin_source_health(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    sources = db.scalars(select(InternshipSource).order_by(InternshipSource.created_at.desc())).all()
    now = datetime.now(timezone.utc)
    stale_after = int(os.getenv("FEED_STALE_AFTER_HOURS", "36"))
    stale_before = now.timestamp() - stale_after * 3600
    items = []
    for source in sources:
        last = source.last_success_at or source.last_synced_at
        is_stale = bool(source.is_active and (last is None or last.timestamp() < stale_before))
        items.append({**source_dict(source, db), "is_stale": is_stale,
                      "health": "paused" if not source.is_active else "error" if source.last_sync_status == "error" else "stale" if is_stale else "healthy" if source.last_sync_status == "success" else "never_synced"})
    return {"summary": {"total": len(items), "active": sum(1 for x in items if x["is_active"]),
                         "healthy": sum(1 for x in items if x["health"] == "healthy"),
                         "stale": sum(1 for x in items if x["health"] == "stale"),
                         "errors": sum(1 for x in items if x["health"] == "error"),
                         "never_synced": sum(1 for x in items if x["health"] == "never_synced")},
            "sources": items, "stale_after_hours": stale_after}

@app.post("/api/v1/admin/sources/sync-due")
def admin_sync_due_sources(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    due = db.scalars(select(InternshipSource).where(InternshipSource.is_active.is_(True),
        (InternshipSource.next_sync_at.is_(None)) | (InternshipSource.next_sync_at <= now)).limit(25)).all()
    results = []
    for source in due:
        try:
            results.append(sync_source(db, source))
        except HTTPException as exc:
            results.append({"source_id": source.id, "error": exc.detail})
    record_admin_action(db, user, "sources.sync_due", "internship_source", "batch", {"processed": len(results)})
    db.commit()
    return {"processed": len(results), "results": results}


# ===================== Phase 8: Application Intelligence =====================

def cv_storage_root() -> str:
    root = os.getenv("CV_STORAGE_DIR", "cv_storage")
    os.makedirs(root, exist_ok=True)
    return root

def cv_dict(cv: CvUpload) -> dict:
    return {"id": cv.id, "original_filename": cv.original_filename, "content_type": cv.content_type,
            "size_bytes": cv.size_bytes, "extracted_skills": cv.extracted_skills or [],
            "uploaded_at": cv.uploaded_at.isoformat() if cv.uploaded_at else None}

CV_EXTENSIONS = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                 "doc": "application/msword", "txt": "text/plain"}

@app.post("/api/v1/cv/upload")
async def upload_cv(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    max_bytes = int(os.getenv("CV_MAX_BYTES", str(10 * 1024 * 1024)))
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "CV file exceeds the 10 MB limit")
    if not data:
        raise HTTPException(400, "CV file is empty")
    filename = os.path.basename(file.filename or "cv")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if ext not in CV_EXTENSIONS or (content_type and content_type not in CV_EXTENSIONS.values()):
        raise HTTPException(415, "Unsupported CV type. Upload a PDF, DOCX or TXT file.")
    try:
        text = extract_cv_text(filename, content_type or CV_EXTENSIONS.get(ext, ""), data)
    except ValueError as exc:
        raise HTTPException(415, str(exc))
    if len(text.strip()) < 20:
        raise HTTPException(422, "Could not extract readable text from this CV; it may be scanned/image-only")
    known = list({*COMMON_SKILLS, *[s for job in db.scalars(select(Internship.skills).where(Internship.status == "open")).all() for s in (job or [])]})
    detected = detect_skills(text, known)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[:120] or "cv"
    import uuid as _uuid
    storage_key = f"{user.id}/{_uuid.uuid4()}-{safe_name}"
    path = os.path.join(cv_storage_root(), storage_key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    cv = CvUpload(user_id=user.id, storage_key=storage_key, original_filename=filename,
                  content_type=content_type or CV_EXTENSIONS.get(ext, "application/octet-stream"),
                  size_bytes=len(data), parsed_text_hash=cv_text_hash(text), extracted_skills=detected)
    db.add(cv); db.commit(); db.refresh(cv)
    return {**cv_dict(cv), "privacy_note": "Raw CV text is not stored; only detected skills and a text hash are kept."}

@app.get("/api/v1/cv")
def list_my_cvs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [cv_dict(cv) for cv in db.scalars(select(CvUpload).where(CvUpload.user_id == user.id).order_by(CvUpload.uploaded_at.desc())).all()]

@app.get("/api/v1/cv/me")
def my_latest_cv(user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = latest_cv(db, user.id)
    return cv_dict(cv) if cv else {}

def _delete_cv_file(cv: CvUpload) -> None:
    try:
        path = os.path.join(cv_storage_root(), cv.storage_key)
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass

@app.delete("/api/v1/cv/me")
def delete_my_latest_cv(user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = latest_cv(db, user.id)
    if not cv:
        raise HTTPException(404, "No CV uploaded")
    _delete_cv_file(cv); db.delete(cv); db.commit()
    return {"deleted": True}

@app.delete("/api/v1/cv/{cv_id}")
def delete_cv(cv_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = db.get(CvUpload, cv_id)
    if not cv or cv.user_id != user.id:
        raise HTTPException(404, "CV not found")
    _delete_cv_file(cv); db.delete(cv); db.commit()
    return {"deleted": True}

@app.post("/api/v1/cv/skill-gap")
def cv_skill_gap(payload: CvSkillGapInV2, user: User = Depends(current_user), db: Session = Depends(get_db)):
    required = [s.strip() for s in payload.required_skills if s.strip()]
    listing = None
    if payload.internship_id:
        listing = db.get(Internship, payload.internship_id)
        if not listing:
            raise HTTPException(404, "Internship not found")
        if not required:
            required = required_skills_for(listing)
    cv = latest_cv(db, user.id)
    skills, source = candidate_skills_for(db, user, cv)
    if source == "none" and not required:
        raise HTTPException(400, "Add skills to your profile or upload a CV before skill-gap analysis")
    from .matching import canonical_skill
    candidate_keys = {canonical_skill(s) for s in skills}
    matched = [s for s in required if canonical_skill(s) in candidate_keys]
    missing = [s for s in required if canonical_skill(s) not in candidate_keys]
    score = round(len(matched) / len(required) * 100) if required else None
    return {"target_role": payload.target_role, "internship_id": payload.internship_id,
            "matched_skills": matched, "missing_skills": missing, "gap_score": score,
            "match_percentage": score, "source": source, "candidate_skills": skills,
            "required_skills": required,
            "advice": "Focus next on: " + (", ".join(missing) if missing else "no gaps against the listed skills") + "."}

@app.get("/api/v1/internships/{internship_id}/match")
def my_match_for_internship(internship_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = db.get(Internship, internship_id)
    if not listing:
        raise HTTPException(404, "Internship not found")
    _ensure_listing_student_access(listing, user, db)
    cv = latest_cv(db, user.id)
    skills, source = candidate_skills_for(db, user, cv)
    result = compute_match(skills, listing)
    return {"internship_id": listing.id, "title": listing.title, "source": source, **result}

@app.post("/api/v1/applications/{application_id}/match")
def recompute_application_match(application_id: str, payload: MatchRecomputeIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Application, application_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Application not found")
    cv = None
    if payload and payload.cv_upload_id:
        cv = db.get(CvUpload, payload.cv_upload_id)
        if not cv or cv.user_id != user.id:
            raise HTTPException(404, "CV not found")
        a.cv_upload_id = cv.id
    result = compute_and_store_match(db, a, user, cv)
    db.commit(); db.refresh(a)
    return {**application_dict(a, db), "match": result}

# --- Recruiter ranking, shortlisting, CV access ---

@app.get("/api/v1/recruiter/listings/{listing_id}/ranked-applicants")
def recruiter_ranked_applicants(listing_id: str, min_score: int | None = Query(None, ge=0, le=100),
                                shortlisted_only: bool = False, limit: int = Query(100, ge=1, le=250),
                                user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    listing = db.get(Internship, listing_id)
    if not listing or listing.company_id != c.id:
        raise HTTPException(404, "Listing not found")
    rows = db.scalars(select(Application).where(Application.internship_id == listing_id,
        Application.status.not_in(["saved", "withdrawn"]))).all()
    ranked = [recruiter_application_row(a, db) for a in rows]
    if min_score is not None:
        ranked = [r for r in ranked if r["match_score"] is not None and r["match_score"] >= min_score]
    if shortlisted_only:
        ranked = [r for r in ranked if r["is_shortlisted"]]
    ranked.sort(key=lambda r: (r["match_score"] is None, -(r["match_score"] or 0), r["created_at"] or ""))
    for index, row in enumerate(ranked[:limit], start=1):
        row["rank"] = index
    return {"listing_id": listing_id, "title": listing.title,
            "total_applicants": len(ranked), "applicants": ranked[:limit]}

@app.post("/api/v1/recruiter/applications/{application_id}/shortlist")
def recruiter_set_shortlist(application_id: str, payload: ShortlistIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    a = db.get(Application, application_id)
    listing = db.get(Internship, a.internship_id) if a else None
    if not a or not listing or listing.company_id != c.id:
        raise HTTPException(404, "Application not found")
    changed = bool(a.is_shortlisted) != payload.shortlisted
    a.is_shortlisted = payload.shortlisted
    a.shortlisted_at = datetime.now(timezone.utc) if payload.shortlisted else None
    if payload.notes.strip():
        a.notes = payload.notes.strip()
    if changed and payload.shortlisted:
        student = db.get(User, a.user_id)
        if student:
            notify_service.application_shortlisted(db, a, student, listing.title, c.name)
    db.commit(); db.refresh(a)
    return recruiter_application_row(a, db)

@app.post("/api/v1/recruiter/listings/{listing_id}/shortlist-top")
def recruiter_shortlist_top(listing_id: str, payload: BulkShortlistIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    listing = db.get(Internship, listing_id)
    if not listing or listing.company_id != c.id:
        raise HTTPException(404, "Listing not found")
    stmt = select(Application).where(Application.internship_id == listing_id,
        Application.status.not_in(["saved", "withdrawn", "rejected"]), Application.is_shortlisted.is_(False))
    rows = db.scalars(stmt).all()
    candidates = [a for a in rows if a.match_score is not None and (payload.min_score is None or a.match_score >= payload.min_score)]
    candidates.sort(key=lambda a: (-(a.match_score or 0), a.created_at or datetime.min.replace(tzinfo=timezone.utc)))
    selected = candidates[:payload.limit]
    for a in selected:
        a.is_shortlisted = True
        a.shortlisted_at = datetime.now(timezone.utc)
        student = db.get(User, a.user_id)
        if student:
            notify_service.application_shortlisted(db, a, student, listing.title, c.name)
    db.commit()
    return {"listing_id": listing_id, "shortlisted": len(selected),
            "application_ids": [a.id for a in selected]}

@app.get("/api/v1/recruiter/applications/{application_id}/cv")
def recruiter_download_application_cv(application_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Student consents to CV sharing by linking a CV to the application."""
    c = recruiter_company(user, db)
    a = db.get(Application, application_id)
    listing = db.get(Internship, a.internship_id) if a else None
    if not a or not listing or listing.company_id != c.id:
        raise HTTPException(404, "Application not found")
    if not a.cv_upload_id:
        raise HTTPException(404, "Candidate did not attach a CV to this application")
    cv = db.get(CvUpload, a.cv_upload_id)
    if not cv:
        raise HTTPException(404, "Attached CV is no longer available")
    path = os.path.join(cv_storage_root(), cv.storage_key)
    if not os.path.exists(path):
        raise HTTPException(404, "Attached CV file is missing")
    return FileResponse(path, media_type=cv.content_type, filename=cv.original_filename)

# --- Interview scheduling ---

def parse_schedule_time(value: str) -> datetime:
    parsed = parse_expiry(value)
    if parsed is None:
        raise HTTPException(422, "scheduled_at is required")
    return parsed

def interview_dict(s: InterviewSchedule, db: Session) -> dict:
    listing = db.get(Internship, s.internship_id)
    candidate = db.get(User, s.candidate_user_id)
    company = db.get(Company, s.company_id) if s.company_id else None
    start = ensure_utc(s.scheduled_at)
    return {"id": s.id, "application_id": s.application_id, "internship_id": s.internship_id,
            "job_title": listing.title if listing else "", "company": company.name if company else "",
            "candidate_user_id": s.candidate_user_id, "candidate_name": candidate.full_name if candidate else "",
            "recruiter_user_id": s.recruiter_user_id, "title": s.title, "scheduled_at": s.scheduled_at.isoformat() if s.scheduled_at else None,
            "ends_at": datetime.fromtimestamp(start.timestamp() + (s.duration_minutes or 30) * 60, tz=timezone.utc).isoformat() if start else None,
            "duration_minutes": s.duration_minutes, "mode": s.mode, "location": s.location,
            "notes": s.notes, "status": s.status,
            "responded_at": s.responded_at.isoformat() if s.responded_at else None,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "updated_at": s.updated_at.isoformat() if s.updated_at else None}

def _owned_interview(schedule_id: str, user: User, db: Session, *, recruiter: bool):
    s = db.get(InterviewSchedule, schedule_id)
    if not s:
        return None
    if recruiter:
        if s.recruiter_user_id != user.id:
            return None
    elif s.candidate_user_id != user.id:
        return None
    return s

@app.post("/api/v1/recruiter/interviews", status_code=201)
def schedule_interview(payload: InterviewScheduleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    a = db.get(Application, payload.application_id)
    listing = db.get(Internship, a.internship_id) if a else None
    if not a or not listing or listing.company_id != c.id:
        raise HTTPException(404, "Application not found")
    when = parse_schedule_time(payload.scheduled_at)
    if when <= datetime.now(timezone.utc):
        raise HTTPException(400, "scheduled_at must be in the future")
    schedule = InterviewSchedule(
        application_id=a.id, internship_id=listing.id, candidate_user_id=a.user_id,
        recruiter_user_id=user.id, company_id=c.id, title=payload.title.strip(),
        scheduled_at=when, duration_minutes=payload.duration_minutes,
        mode=payload.mode, location=payload.location.strip(), notes=payload.notes.strip(),
        status="scheduled")
    db.add(schedule)
    if a.status not in ("interview", "offered"):
        a.status = "interview"; a.status_changed_at = datetime.now(timezone.utc)
    db.flush()
    student = db.get(User, a.user_id)
    if student:
        notify_service.interview_event(db, schedule, student, listing.title, c.name, "scheduled")
    db.commit(); db.refresh(schedule)
    return interview_dict(schedule, db)

@app.get("/api/v1/recruiter/interviews")
def list_recruiter_interviews(user: User = Depends(current_user), db: Session = Depends(get_db)):
    recruiter_company(user, db)
    rows = db.scalars(select(InterviewSchedule).where(InterviewSchedule.recruiter_user_id == user.id)
                      .order_by(InterviewSchedule.scheduled_at.desc())).all()
    return [interview_dict(s, db) for s in rows]

@app.patch("/api/v1/recruiter/interviews/{schedule_id}")
def update_interview(schedule_id: str, payload: InterviewUpdateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    recruiter_company(user, db)
    s = _owned_interview(schedule_id, user, db, recruiter=True)
    if not s:
        raise HTTPException(404, "Interview not found")
    if s.status == "cancelled":
        raise HTTPException(409, "A cancelled interview cannot be edited; schedule a new one")
    changes = payload.model_dump(exclude_unset=True)
    event = None
    if "scheduled_at" in changes and changes["scheduled_at"]:
        when = parse_schedule_time(changes.pop("scheduled_at"))
        if when != ensure_utc(s.scheduled_at):
            if when <= datetime.now(timezone.utc):
                raise HTTPException(400, "scheduled_at must be in the future")
            s.scheduled_at = when; s.status = "scheduled"; s.responded_at = None
            event = "rescheduled"
    else:
        changes.pop("scheduled_at", None)
    new_status = changes.pop("status", None)
    for key, value in changes.items():
        setattr(s, key, value.strip() if isinstance(value, str) else value)
    if new_status:
        s.status = new_status
        event = "completed" if new_status == "completed" else "cancelled"
    db.flush()
    student = db.get(User, s.candidate_user_id); listing = db.get(Internship, s.internship_id); company = db.get(Company, s.company_id) if s.company_id else None
    if event and student and listing and company:
        notify_service.interview_event(db, s, student, listing.title, company.name, event)
    db.commit(); db.refresh(s)
    return interview_dict(s, db)

@app.get("/api/v1/students/me/interviews")
def list_my_interviews(user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(InterviewSchedule).where(InterviewSchedule.candidate_user_id == user.id)
                      .order_by(InterviewSchedule.scheduled_at.asc())).all()
    upcoming = [s for s in rows if s.status in ("scheduled", "confirmed") and (ensure_utc(s.scheduled_at) or now) >= now]
    past = [s for s in rows if s not in upcoming]
    return [interview_dict(s, db) for s in upcoming + list(reversed(past))]

@app.post("/api/v1/students/me/interviews/{schedule_id}/respond")
def respond_to_interview(schedule_id: str, payload: InterviewRespondIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _owned_interview(schedule_id, user, db, recruiter=False)
    if not s:
        raise HTTPException(404, "Interview not found")
    if s.status not in ("scheduled", "confirmed", "declined"):
        raise HTTPException(409, f"Cannot respond to an interview with status '{s.status}'")
    s.status = payload.response
    s.responded_at = datetime.now(timezone.utc)
    db.flush()
    listing = db.get(Internship, s.internship_id); company = db.get(Company, s.company_id) if s.company_id else None
    recruiter = db.get(User, s.recruiter_user_id)
    if recruiter:
        label = "confirmed" if payload.response == "confirmed" else "declined"
        notify_service.notify(db, recruiter, type=f"interview_{label}",
            subject=f"Candidate {label} interview: {listing.title if listing else 'Interview'}",
            body=f"{user.full_name} {label} the interview scheduled for {s.scheduled_at.isoformat() if s.scheduled_at else ''} at {company.name if company else ''}.",
            application_id=s.application_id, interview_schedule_id=s.id,
            category="interview", action_url="/company")
    db.commit(); db.refresh(s)
    return interview_dict(s, db)

# --- Notifications (Phase 8 + Phase 12) ---

def notification_dict(n: Notification, deliveries: list[NotificationDelivery] | None = None) -> dict:
    return {
        "id": n.id, "user_id": n.user_id, "application_id": n.application_id,
        "interview_schedule_id": n.interview_schedule_id, "type": n.type,
        "subject": n.subject, "body": n.body, "channel": n.channel, "status": n.status,
        "attempts": n.attempts, "last_error": n.last_error,
        "sent_at": n.sent_at.isoformat() if n.sent_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "category": n.category or "general",
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "is_read": n.read_at is not None,
        "action_url": n.action_url or "",
        "dedupe_key": n.dedupe_key,
        "deliveries": [notify_service.delivery_dict(d) for d in (deliveries or [])],
    }


def _notifications_with_deliveries(db: Session, rows: list[Notification]) -> list[dict]:
    grouped = notify_service.deliveries_for(db, [n.id for n in rows])
    return [notification_dict(n, grouped.get(n.id, [])) for n in rows]


def _notification_with_deliveries(db: Session, n: Notification) -> dict:
    grouped = notify_service.deliveries_for(db, [n.id])
    return notification_dict(n, grouped.get(n.id, []))


@app.get("/api/v1/notifications/me")
def my_notifications(limit: int = Query(50, ge=1, le=250), category: str = "",
                     unread_only: bool = False,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if category.strip():
        stmt = stmt.where(Notification.category == category.strip())
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit)).all()
    return _notifications_with_deliveries(db, rows)


@app.get("/api/v1/notifications/me/summary")
def my_notification_summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)).all()
    by_category: dict[str, dict] = {}
    for n in rows:
        bucket = by_category.setdefault(n.category or "general", {"total": 0, "unread": 0})
        bucket["total"] += 1
        if n.read_at is None:
            bucket["unread"] += 1
    return {
        "total": len(rows),
        "unread": sum(1 for n in rows if n.read_at is None),
        "by_category": by_category,
    }


@app.get("/api/v1/notifications/preferences")
def get_notification_preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pref = notify_service.get_preferences(db, user)
    db.commit(); db.refresh(pref)
    return notify_service.preference_dict(pref)


@app.patch("/api/v1/notifications/preferences")
def update_notification_preferences(payload: NotificationPreferenceUpdateIn,
                                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    pref = notify_service.get_preferences(db, user)
    changes = payload.model_dump(exclude_unset=True)
    normalized = pref.whatsapp_number or ""
    number_changed = False
    if "whatsapp_number" in changes:
        raw = (changes.get("whatsapp_number") or "").strip()
        if raw:
            try:
                normalized = whatsapp_service.normalize_number(raw)
            except ValueError as exc:
                raise HTTPException(422, str(exc))
        else:
            normalized = ""
        number_changed = normalized != (pref.whatsapp_number or "")
    now_enabled = bool(pref.whatsapp_enabled)
    if "whatsapp_enabled" in changes and changes["whatsapp_enabled"] is not None:
        now_enabled = bool(changes["whatsapp_enabled"])
    if now_enabled and not normalized:
        raise HTTPException(422, "Add a WhatsApp number before enabling WhatsApp notifications")
    for field in ("email_enabled", "application_updates", "interview_reminders", "recruiter_messages"):
        if field in changes and changes[field] is not None:
            setattr(pref, field, bool(changes[field]))
    was_enabled = bool(pref.whatsapp_enabled)
    now = datetime.now(timezone.utc)
    pref.whatsapp_number = normalized
    pref.whatsapp_enabled = now_enabled
    if now_enabled and (not was_enabled or number_changed):
        pref.whatsapp_opted_in_at = now
    pref.updated_at = now
    db.commit(); db.refresh(pref)
    return notify_service.preference_dict(pref)


@app.post("/api/v1/notifications/read-all")
def mark_all_notifications_read(category: str = "", unread_only: bool = True,
                                user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if category.strip():
        stmt = stmt.where(Notification.category == category.strip())
    rows = db.scalars(stmt).all()
    now = datetime.now(timezone.utc)
    for n in rows:
        n.read_at = now
    db.commit()
    return {"marked_read": len(rows)}


@app.post("/api/v1/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)
        db.commit(); db.refresh(n)
    return _notification_with_deliveries(db, n)


@app.post("/api/v1/notifications/{notification_id}/retry")
def retry_my_notification(notification_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or (n.user_id != user.id and user.role not in ("admin", "superadmin")):
        raise HTTPException(404, "Notification not found")
    notify_service.retry_notification(db, n)
    if user.role in ("admin", "superadmin") and n.user_id != user.id:
        record_admin_action(db, user, "notification.retried_for_user", "notification", n.id,
                            {"recipient_user_id": n.user_id, "status": n.status})
    db.commit(); db.refresh(n)
    return _notification_with_deliveries(db, n)


# --- Phase 12: recruiter-student messaging (application-scoped) ---

MESSAGING_BLOCKED_APPLICATION_STATUSES = {"saved", "preparing", "withdrawn"}


def _message_dict(message: Message) -> dict:
    return {
        "id": message.id, "thread_id": message.thread_id,
        "sender_user_id": message.sender_user_id, "sender_role": message.sender_role,
        "body": message.body,
        "read_at": message.read_at.isoformat() if message.read_at else None,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


def _thread_participant_role(thread: MessageThread, user: User) -> str | None:
    if user.role == "recruiter" and thread.recruiter_user_id == user.id:
        return "recruiter"
    if user.role == "student" and thread.student_user_id == user.id:
        return "student"
    return None


def _thread_for_user(thread_id: str, user: User, db: Session) -> tuple[MessageThread, str]:
    thread = db.get(MessageThread, thread_id)
    if not thread:
        raise HTTPException(404, "Conversation not found")
    role = _thread_participant_role(thread, user)
    if not role:
        raise HTTPException(404, "Conversation not found")
    return thread, role


def _thread_dict(thread: MessageThread, db: Session, viewer: User, *, include_messages: bool = False) -> dict:
    application = db.get(Application, thread.application_id)
    listing = db.get(Internship, thread.internship_id)
    company = db.get(Company, thread.company_id) if thread.company_id else (listing.company if listing else None)
    student = db.get(User, thread.student_user_id)
    recruiter = db.get(User, thread.recruiter_user_id)
    messages = db.scalars(select(Message).where(Message.thread_id == thread.id)
                          .order_by(Message.created_at.asc())).all()
    unread_count = sum(1 for m in messages if m.sender_user_id != viewer.id and m.read_at is None)
    counterpart = recruiter if viewer.role == "student" else student
    last = messages[-1] if messages else None
    data = {
        "id": thread.id, "application_id": thread.application_id,
        "internship_id": thread.internship_id,
        "job_title": listing.title if listing else "",
        "company_id": company.id if company else None,
        "company_name": company.name if company else "",
        "application_status": application.status if application else None,
        "recruiter_user_id": thread.recruiter_user_id,
        "student_user_id": thread.student_user_id,
        "counterpart": {
            "user_id": counterpart.id if counterpart else None,
            "name": counterpart.full_name if counterpart else "",
            "role": "recruiter" if viewer.role == "student" else "student",
            "email": counterpart.email if counterpart and viewer.role == "recruiter" else None,
        },
        "subject": thread.subject, "status": thread.status,
        "unread_count": unread_count, "message_count": len(messages),
        "last_message_at": thread.last_message_at.isoformat() if thread.last_message_at else None,
        "last_message_preview": (last.body[:160] if last else ""),
        "last_sender_role": last.sender_role if last else None,
        "created_at": thread.created_at.isoformat() if thread.created_at else None,
        "updated_at": thread.updated_at.isoformat() if thread.updated_at else None,
    }
    if include_messages:
        data["messages"] = [_message_dict(m) for m in messages]
    return data


@app.get("/api/v1/messages/threads")
def list_message_threads(status: str = Query("", pattern="^(|open|closed)$"),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in ("student", "recruiter"):
        raise HTTPException(403, "Student or recruiter account required")
    stmt = select(MessageThread)
    if user.role == "student":
        stmt = stmt.where(MessageThread.student_user_id == user.id)
    else:
        stmt = stmt.where(MessageThread.recruiter_user_id == user.id)
    if status:
        stmt = stmt.where(MessageThread.status == status)
    rows = db.scalars(stmt.order_by(MessageThread.last_message_at.desc(),
                                    MessageThread.created_at.desc())).all()
    return [_thread_dict(row, db, user) for row in rows]


@app.post("/api/v1/messages/threads", status_code=201)
def create_message_thread(payload: MessageThreadCreateIn, response: Response,
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in ("student", "recruiter"):
        raise HTTPException(403, "Student or recruiter account required")
    body = payload.body.strip()
    if not body:
        raise HTTPException(422, "Message body cannot be empty")
    application = db.get(Application, payload.application_id)
    if not application:
        raise HTTPException(404, "Application not found")
    listing = db.get(Internship, application.internship_id)
    company = listing.company if listing else None
    if user.role == "student":
        if application.user_id != user.id:
            raise HTTPException(404, "Application not found")
    else:
        if not company or company.owner_user_id != user.id:
            raise HTTPException(404, "Application not found")
    if not listing or application.status in MESSAGING_BLOCKED_APPLICATION_STATUSES:
        raise HTTPException(409, "Messaging opens once an application has been submitted")
    existing = db.scalar(select(MessageThread).where(MessageThread.application_id == application.id))
    if existing:
        if not _thread_participant_role(existing, user):
            raise HTTPException(404, "Conversation not found")
        if existing.status != "open":
            raise HTTPException(409, "This conversation is closed")
        thread = existing
        response.status_code = 200
        if user.role == "recruiter":
            check_entitlement(user, "recruiter_message", db)
    else:
        if user.role == "recruiter":
            check_entitlement(user, "recruiter_message", db)
            thread = MessageThread(
                application_id=application.id, internship_id=listing.id,
                company_id=company.id if company else None, recruiter_user_id=user.id,
                student_user_id=application.user_id, subject=listing.title[:220],
                status="open")
        else:
            if not company or not company.owner_user_id:
                raise HTTPException(409, "No recruiter is attached to this listing yet")
            thread = MessageThread(
                application_id=application.id, internship_id=listing.id,
                company_id=company.id, recruiter_user_id=company.owner_user_id,
                student_user_id=application.user_id, subject=listing.title[:220],
                status="open")
        db.add(thread); db.flush()
    now = datetime.now(timezone.utc)
    message = Message(thread_id=thread.id, sender_user_id=user.id,
                      sender_role=user.role, body=body)
    db.add(message); db.flush()
    thread.last_message_at = now
    thread.updated_at = now
    recipient = db.get(User, thread.student_user_id if user.role == "recruiter" else thread.recruiter_user_id)
    if recipient:
        notify_service.message_received(
            db, recipient,
            sender_name=(company.name if user.role == "recruiter" and company else user.full_name),
            job_title=listing.title, thread_id=thread.id,
            application_id=application.id, recipient_is_student=(user.role == "recruiter"))
    db.commit(); db.refresh(thread)
    return _thread_dict(thread, db, user, include_messages=True)


@app.get("/api/v1/messages/threads/{thread_id}")
def get_message_thread(thread_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    thread, _role = _thread_for_user(thread_id, user, db)
    return _thread_dict(thread, db, user, include_messages=True)


@app.post("/api/v1/messages/threads/{thread_id}/read")
def mark_message_thread_read(thread_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    thread, _role = _thread_for_user(thread_id, user, db)
    unread = db.scalars(select(Message).where(
        Message.thread_id == thread.id, Message.sender_user_id != user.id,
        Message.read_at.is_(None))).all()
    now = datetime.now(timezone.utc)
    for message in unread:
        message.read_at = now
    db.commit()
    return {"thread_id": thread.id, "marked_read": len(unread), "unread_count": 0}


@app.post("/api/v1/messages/threads/{thread_id}/messages", status_code=201)
def send_message(thread_id: str, payload: MessageCreateIn,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    thread, role = _thread_for_user(thread_id, user, db)
    if thread.status != "open":
        raise HTTPException(409, "This conversation is closed")
    body = payload.body.strip()
    if not body:
        raise HTTPException(422, "Message body cannot be empty")
    if role == "recruiter":
        check_entitlement(user, "recruiter_message", db)
    now = datetime.now(timezone.utc)
    message = Message(thread_id=thread.id, sender_user_id=user.id, sender_role=role, body=body)
    db.add(message); db.flush()
    thread.last_message_at = now
    thread.updated_at = now
    application = db.get(Application, thread.application_id)
    listing = db.get(Internship, thread.internship_id)
    company = db.get(Company, thread.company_id) if thread.company_id else None
    recipient_id = thread.student_user_id if role == "recruiter" else thread.recruiter_user_id
    recipient = db.get(User, recipient_id)
    if recipient and listing and application:
        notify_service.message_received(
            db, recipient,
            sender_name=(company.name if role == "recruiter" and company else user.full_name),
            job_title=listing.title, thread_id=thread.id,
            application_id=application.id, recipient_is_student=(role == "recruiter"))
    db.commit(); db.refresh(message)
    return _message_dict(message)


@app.patch("/api/v1/messages/threads/{thread_id}")
def update_message_thread(thread_id: str, payload: MessageThreadUpdateIn,
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    thread, _role = _thread_for_user(thread_id, user, db)
    thread.status = payload.status
    thread.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(thread)
    return _thread_dict(thread, db, user, include_messages=True)


# --- Phase 12: admin communication & automation operations ---

@app.get("/api/v1/admin/communication/summary")
def admin_communication_summary(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    delivery_rows = db.execute(select(
        NotificationDelivery.channel, NotificationDelivery.status,
        func.count(NotificationDelivery.id)).group_by(
        NotificationDelivery.channel, NotificationDelivery.status)).all()
    deliveries_by_channel: dict[str, dict[str, int]] = {}
    failed = 0
    for channel, status, count in delivery_rows:
        deliveries_by_channel.setdefault(channel, {})[status] = int(count)
        if status == "failed":
            failed += int(count)
    return {
        "notifications_total": db.scalar(select(func.count(Notification.id))) or 0,
        "notifications_unread": db.scalar(select(func.count(Notification.id)).where(Notification.read_at.is_(None))) or 0,
        "deliveries_by_channel": deliveries_by_channel,
        "failed_deliveries": failed,
        "threads_total": db.scalar(select(func.count(MessageThread.id))) or 0,
        "threads_open": db.scalar(select(func.count(MessageThread.id)).where(MessageThread.status == "open")) or 0,
        "messages_total": db.scalar(select(func.count(Message.id))) or 0,
        "email_mode": email_service.delivery_mode(),
        "whatsapp_mode": whatsapp_service.delivery_mode(),
        "reminder_window_hours": automation_service._interval_hours(),
        "deadline_window_days": automation_service._deadline_days(),
    }


def _admin_delivery_row(db: Session, delivery: NotificationDelivery) -> dict:
    row = db.get(Notification, delivery.notification_id)
    recipient = db.get(User, row.user_id) if row else None
    return {
        **notify_service.delivery_dict(delivery),
        "notification_type": row.type if row else "",
        "notification_subject": row.subject if row else "",
        "recipient_user_id": row.user_id if row else None,
        "recipient_email": recipient.email if recipient else "",
    }


@app.get("/api/v1/admin/notifications/deliveries")
def admin_notification_deliveries(status: str = Query("", pattern="^(|queued|sent|logged|failed|skipped)$"),
                                  channel: str = Query("", pattern="^(|email|whatsapp)$"),
                                  limit: int = Query(100, ge=1, le=250),
                                  user: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(NotificationDelivery)
    if status:
        stmt = stmt.where(NotificationDelivery.status == status)
    if channel:
        stmt = stmt.where(NotificationDelivery.channel == channel)
    rows = db.scalars(stmt.order_by(NotificationDelivery.created_at.desc()).limit(limit)).all()
    return [_admin_delivery_row(db, row) for row in rows]


@app.post("/api/v1/admin/notifications/deliveries/{delivery_id}/retry")
def admin_retry_notification_delivery(delivery_id: str, user: User = Depends(admin_user),
                                      db: Session = Depends(get_db)):
    delivery = db.get(NotificationDelivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "Delivery not found")
    notify_service.retry_delivery(db, delivery)
    record_admin_action(db, user, "notification.delivery_retried", "notification_delivery", delivery.id,
                        {"notification_id": delivery.notification_id, "channel": delivery.channel,
                         "status": delivery.status})
    db.commit(); db.refresh(delivery)
    return _admin_delivery_row(db, delivery)


@app.post("/api/v1/admin/automations/run")
def admin_run_automations(payload: AutomationRunIn, user: User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    run = automation_service.run_automations(
        db, sweep=payload.run_type, triggered_by_user_id=user.id, run_type=payload.run_type)
    record_admin_action(db, user, "automation.run_triggered", "automation_run", run.id,
                        {"run_type": run.run_type, "scanned": run.scanned,
                         "sent": run.sent, "skipped": run.skipped})
    db.commit(); db.refresh(run)
    return automation_service.automation_run_dict(run)


@app.get("/api/v1/admin/automations/runs")
def admin_automation_runs(limit: int = Query(50, ge=1, le=250),
                          user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AutomationRun).order_by(AutomationRun.created_at.desc()).limit(limit)).all()
    return [automation_service.automation_run_dict(run) for run in rows]

# --- Analytics ---

def _status_counts(rows) -> dict:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    return counts

@app.get("/api/v1/students/me/application-analytics")
def my_application_analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Application).where(Application.user_id == user.id)
                      .order_by(Application.created_at.desc())).all()
    scores = [a.match_score for a in rows if a.match_score is not None]
    now = datetime.now(timezone.utc)
    upcoming = db.scalars(select(InterviewSchedule).where(InterviewSchedule.candidate_user_id == user.id,
        InterviewSchedule.status.in_(["scheduled", "confirmed"]))).all()
    upcoming_interviews = sum(1 for s in upcoming if (ensure_utc(s.scheduled_at) or now) >= now)
    months: dict[str, int] = {}
    for a in rows:
        if a.created_at:
            key = ensure_utc(a.created_at).strftime("%Y-%m")
            months[key] = months.get(key, 0) + 1
    return {"total_applications": len(rows), "by_status": _status_counts(rows),
            "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
            "best_match_score": max(scores) if scores else None,
            "shortlisted_count": sum(1 for a in rows if a.is_shortlisted),
            "upcoming_interviews": upcoming_interviews,
            "applications_by_month": dict(sorted(months.items())),
            "applied_or_beyond": sum(1 for a in rows if a.status not in ("saved", "preparing"))}

@app.get("/api/v1/recruiter/analytics")
def recruiter_analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = recruiter_company(user, db)
    listings = db.scalars(select(Internship).where(Internship.company_id == c.id).order_by(Internship.created_at.desc())).all()
    now = datetime.now(timezone.utc)
    per_listing = []
    all_apps = []
    for listing in listings:
        apps = db.scalars(select(Application).where(Application.internship_id == listing.id)).all()
        all_apps.extend(apps)
        scores = [a.match_score for a in apps if a.match_score is not None]
        interviews = db.scalars(select(InterviewSchedule).where(InterviewSchedule.internship_id == listing.id)).all()
        funnel = _status_counts(apps)
        submitted = sum(v for k, v in funnel.items() if k not in ("saved", "preparing", "withdrawn"))
        per_listing.append({"listing_id": listing.id, "title": listing.title, "status": listing.status,
            "verification_status": listing.verification_status,
            "total_applications": len(apps), "by_status": funnel,
            "submitted": submitted,
            "shortlisted": sum(1 for a in apps if a.is_shortlisted),
            "shortlist_rate_percent": round(sum(1 for a in apps if a.is_shortlisted) / submitted * 100, 1) if submitted else None,
            "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
            "interviews_scheduled": len(interviews),
            "interviews_upcoming": sum(1 for s in interviews if s.status in ("scheduled", "confirmed") and (ensure_utc(s.scheduled_at) or now) >= now)})
    scores = [a.match_score for a in all_apps if a.match_score is not None]
    return {"company_id": c.id, "total_listings": len(listings), "total_applications": len(all_apps),
            "by_status": _status_counts(all_apps),
            "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
            "shortlisted": sum(1 for a in all_apps if a.is_shortlisted),
            "listings": per_listing}

@app.get("/api/v1/admin/analytics/applications")
def admin_application_analytics(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    apps = db.scalars(select(Application)).all()
    scores = [a.match_score for a in apps if a.match_score is not None]
    now = datetime.now(timezone.utc)
    interviews = db.scalars(select(InterviewSchedule)).all()
    notifications = db.scalars(select(Notification)).all()
    by_company: dict[str, int] = {}
    for a in apps:
        listing = db.get(Internship, a.internship_id)
        name = listing.company.name if listing and listing.company else "(unknown)"
        by_company[name] = by_company.get(name, 0) + 1
    return {"total_applications": len(apps), "by_status": _status_counts(apps),
            "average_match_score": round(sum(scores) / len(scores), 1) if scores else None,
            "shortlisted": sum(1 for a in apps if a.is_shortlisted),
            "applications_by_company": dict(sorted(by_company.items(), key=lambda kv: -kv[1])[:10]),
            "interviews_total": len(interviews),
            "interviews_upcoming": sum(1 for s in interviews if s.status in ("scheduled", "confirmed") and (ensure_utc(s.scheduled_at) or now) >= now),
            "notifications_by_status": _status_counts(notifications),
            "notifications_total": len(notifications)}


# ============================ Phase 9: AI Career Development ============================

PLAN_ACCESS_RANK = {"free": 0, "plus": 1, "pro": 2}


def _iso(value: datetime | None) -> str | None:
    return ensure_utc(value).isoformat() if value else None


def _user_plan_code(user: User) -> str:
    sub = user.subscription
    if sub and sub.status == "active" and sub.plan_code in PLANS:
        return sub.plan_code
    return "free"


def _clean_skills(values: list[str] | None, limit: int = 40) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        label = str(value).strip()
        key = canonical_skill(label)
        if label and key and key not in seen:
            seen.add(key)
            cleaned.append(label[:120])
        if len(cleaned) >= limit:
            break
    return cleaned


def _resource_dict(resource: Resource) -> dict:
    return {"id": resource.id, "title": resource.title, "category": resource.category,
            "skill_level": resource.skill_level, "access_level": resource.access_level,
            "source_url": resource.source_url, "description": resource.description,
            "skills": list(resource.skills or []), "target_roles": list(resource.target_roles or []),
            "is_approved": resource.is_approved,
            "reviewed_by_user_id": resource.reviewed_by_user_id,
            "reviewed_at": _iso(resource.reviewed_at), "created_at": _iso(resource.created_at)}


def _can_access_resource(user: User, resource: Resource) -> bool:
    plan_rank = PLAN_ACCESS_RANK.get(_user_plan_code(user), 0)
    resource_rank = PLAN_ACCESS_RANK.get(resource.access_level, 0)
    return resource_rank <= plan_rank


def _accessible_resources(db: Session, user: User) -> list[Resource]:
    rows = db.scalars(select(Resource).where(Resource.is_approved == True).order_by(Resource.title.asc())).all()
    return [row for row in rows if _can_access_resource(user, row)]


def _accessible_resource_dicts(db: Session, user: User) -> list[dict]:
    return [_resource_dict(row) for row in _accessible_resources(db, user)]


def _generation_notice(source: str) -> str:
    if source == "llm_enriched":
        return ("Milestones, tasks and scoring are deterministic and rule-based; only the coaching note "
                "was enriched by the configured LLM provider.")
    return ("Generated with a deterministic rule-based planner from your profile/CV skills and approved "
            "resources. No external LLM was used.")


def _career_candidate_skills(db: Session, user: User) -> tuple[list[str], str]:
    base, source = candidate_skills_for(db, user, latest_cv(db, user.id))
    merged = list(base)
    seen = {canonical_skill(skill) for skill in merged}
    progress_rows = db.scalars(select(SkillProgress).where(
        SkillProgress.user_id == user.id, SkillProgress.mastery >= 55)).all()
    added = False
    for row in sorted(progress_rows, key=lambda item: (item.skill.lower(), item.target_role_key)):
        key = canonical_skill(row.skill)
        if key and key not in seen:
            merged.append(row.skill)
            seen.add(key)
            added = True
    if added:
        source = "progress" if source == "none" else f"{source}+progress"
    return merged, source


def _resolve_required_skills(db: Session, target_role: str, explicit: list[str] | None,
                             internship_id: str | None) -> tuple[list[str], Internship | None]:
    listing = None
    if internship_id:
        listing = db.get(Internship, internship_id)
        if not listing:
            raise HTTPException(404, "Internship not found")
    explicit_clean = _clean_skills(explicit)
    if explicit_clean:
        return infer_required_skills(target_role, explicit_clean), listing
    if listing:
        return infer_required_skills(target_role, None, required_skills_for(listing)), listing
    return infer_required_skills(target_role), listing


def _upsert_skill_progress(db: Session, user: User, skill: str, target_role: str,
                           mastery: int, evidence: str) -> SkillProgress:
    mastery = max(0, min(100, int(mastery)))
    skill_display = (skill or "").strip()[:120]
    skill_key = canonical_skill(skill_display)[:120]
    role_display = (target_role or "").strip()[:180]
    role_key = role_display.lower()[:180]
    row = db.scalar(select(SkillProgress).where(
        SkillProgress.user_id == user.id, SkillProgress.skill_key == skill_key,
        SkillProgress.target_role_key == role_key))
    if not row:
        row = SkillProgress(user_id=user.id, skill=skill_display, skill_key=skill_key,
                            target_role=role_display, target_role_key=role_key,
                            status=progress_level(mastery), mastery=mastery,
                            evidence=evidence[:240])
        db.add(row)
    elif mastery > row.mastery:
        row.mastery = mastery
        row.status = progress_level(mastery)
        row.evidence = evidence[:240]
        row.skill = skill_display
    elif mastery == row.mastery and evidence:
        row.evidence = evidence[:240]
    return row


def _roadmap_dict(roadmap: CareerRoadmap, resources: list[dict] | None = None) -> dict:
    milestones = list(roadmap.milestones or [])
    completed = sum(1 for milestone in milestones if milestone.get("completed"))
    data = {
        "id": roadmap.id, "target_role": roadmap.target_role, "internship_id": roadmap.internship_id,
        "horizon_weeks": roadmap.horizon_weeks, "current_skills": list(roadmap.current_skills or []),
        "required_skills": list(roadmap.required_skills or []),
        "matched_skills": list(roadmap.matched_skills or []),
        "missing_skills": list(roadmap.missing_skills or []),
        "readiness_percent": roadmap.readiness_percent, "milestones": milestones,
        "recommended_resource_ids": list(roadmap.recommended_resource_ids or []),
        "summary": roadmap.summary, "source": roadmap.source, "status": roadmap.status,
        "milestones_total": len(milestones), "milestones_completed": completed,
        "completion_percent": round(completed / len(milestones) * 100) if milestones else 0,
        "created_at": _iso(roadmap.created_at), "updated_at": _iso(roadmap.updated_at),
    }
    if resources is not None:
        data["resources"] = resources
    return data


def _roadmap_resources(db: Session, user: User, roadmap: CareerRoadmap) -> list[dict]:
    wanted = set(roadmap.recommended_resource_ids or [])
    resources = [row for row in _accessible_resources(db, user) if row.id in wanted]
    order = {rid: index for index, rid in enumerate(roadmap.recommended_resource_ids or [])}
    resources.sort(key=lambda row: (order.get(row.id, 10_000), row.title))
    return [_resource_dict(row) for row in resources]


def _study_plan_dict(plan: StudyPlan) -> dict:
    tasks = list(plan.tasks or [])
    done = sum(1 for task in tasks if task.get("done"))
    return {
        "id": plan.id, "roadmap_id": plan.roadmap_id, "target_role": plan.target_role,
        "title": plan.title, "duration_days": plan.duration_days, "daily_minutes": plan.daily_minutes,
        "focus_skills": list(plan.focus_skills or []), "tasks": tasks,
        "coaching_tip": plan.coaching_tip, "source": plan.source, "status": plan.status,
        "tasks_done": done, "tasks_total": len(tasks),
        "completion_percent": round(done / len(tasks) * 100) if tasks else 0,
        "created_at": _iso(plan.created_at), "updated_at": _iso(plan.updated_at),
    }


def _assessment_summary(assessment: SkillAssessment) -> dict:
    return {"id": assessment.id, "target_role": assessment.target_role, "skill": assessment.skill,
            "difficulty": assessment.difficulty, "status": assessment.status,
            "score": assessment.score, "max_score": assessment.max_score, "level": assessment.level,
            "question_count": len(assessment.questions or []), "source": assessment.source,
            "created_at": _iso(assessment.created_at), "completed_at": _iso(assessment.completed_at)}


def _assessment_detail(assessment: SkillAssessment) -> dict:
    data = _assessment_summary(assessment)
    data["questions"] = public_questions(assessment.questions or [])
    if assessment.status == "completed":
        data["feedback"] = assessment.feedback or {}
    return data


def _owned_roadmap(db: Session, user: User, roadmap_id: str) -> CareerRoadmap:
    roadmap = db.get(CareerRoadmap, roadmap_id)
    if not roadmap or roadmap.user_id != user.id:
        raise HTTPException(404, "Career roadmap not found")
    return roadmap


def _owned_study_plan(db: Session, user: User, plan_id: str) -> StudyPlan:
    plan = db.get(StudyPlan, plan_id)
    if not plan or plan.user_id != user.id:
        raise HTTPException(404, "Study plan not found")
    return plan


def _owned_assessment(db: Session, user: User, assessment_id: str) -> SkillAssessment:
    assessment = db.get(SkillAssessment, assessment_id)
    if not assessment or assessment.user_id != user.id:
        raise HTTPException(404, "Skill assessment not found")
    return assessment


@app.post("/api/v1/career/roadmaps", status_code=201)
def create_career_roadmap(payload: CareerRoadmapIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target_role = payload.target_role.strip()
    required, listing = _resolve_required_skills(db, target_role, payload.required_skills, payload.internship_id)
    candidate, candidate_source = _career_candidate_skills(db, user)
    usage = check_entitlement(user, "ai_plan", db)
    resources = _accessible_resource_dicts(db, user)
    built = build_roadmap(target_role, candidate, required, payload.horizon_weeks, resources)
    recommended_ids: list[str] = []
    for milestone in built["milestones"]:
        for rid in milestone.get("resource_ids") or []:
            if rid not in recommended_ids:
                recommended_ids.append(rid)
    roadmap = CareerRoadmap(
        user_id=user.id, target_role=target_role, internship_id=listing.id if listing else None,
        horizon_weeks=built["horizon_weeks"], current_skills=built["current_skills"],
        required_skills=built["required_skills"], matched_skills=built["matched_skills"],
        missing_skills=built["missing_skills"], readiness_percent=built["readiness_percent"],
        milestones=built["milestones"], recommended_resource_ids=recommended_ids,
        summary=built["summary"], source=built["source"], status="active")
    db.add(roadmap)
    db.flush()
    db.add(AIUsageLog(user_id=user.id, feature="career_roadmap", provider=built["source"],
                      input_chars=len(target_role) + sum(len(skill) for skill in required),
                      output_chars=len(json.dumps(built["milestones"])) + len(built["summary"])))
    db.commit()
    db.refresh(roadmap)
    return {**_roadmap_dict(roadmap, _roadmap_resources(db, user, roadmap)), "usage": usage,
            "candidate_skill_source": candidate_source, "notice": _generation_notice(built["source"])}


@app.get("/api/v1/career/roadmaps")
def list_career_roadmaps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CareerRoadmap).where(CareerRoadmap.user_id == user.id)
                      .order_by(CareerRoadmap.created_at.desc())).all()
    return [_roadmap_dict(row) for row in rows]


@app.get("/api/v1/career/roadmaps/{roadmap_id}")
def get_career_roadmap(roadmap_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    roadmap = _owned_roadmap(db, user, roadmap_id)
    return _roadmap_dict(roadmap, _roadmap_resources(db, user, roadmap))


@app.patch("/api/v1/career/roadmaps/{roadmap_id}")
def update_career_roadmap(roadmap_id: str, payload: CareerRoadmapUpdateIn,
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    roadmap = _owned_roadmap(db, user, roadmap_id)
    if payload.status is not None:
        roadmap.status = payload.status
    if payload.horizon_weeks is not None and payload.horizon_weeks != roadmap.horizon_weeks:
        resources = _accessible_resource_dicts(db, user)
        built = build_roadmap(roadmap.target_role, list(roadmap.current_skills or []),
                              list(roadmap.required_skills or []), payload.horizon_weeks, resources)
        old_completed = {str(m.get("title", "")).lower(): bool(m.get("completed")) for m in roadmap.milestones or []}
        for milestone in built["milestones"]:
            milestone["completed"] = old_completed.get(str(milestone.get("title", "")).lower(), False)
        recommended_ids: list[str] = []
        for milestone in built["milestones"]:
            for rid in milestone.get("resource_ids") or []:
                if rid not in recommended_ids:
                    recommended_ids.append(rid)
        roadmap.horizon_weeks = built["horizon_weeks"]
        roadmap.milestones = built["milestones"]
        roadmap.recommended_resource_ids = recommended_ids
        roadmap.summary = built["summary"]
        roadmap.source = built["source"]
    db.commit()
    db.refresh(roadmap)
    return _roadmap_dict(roadmap, _roadmap_resources(db, user, roadmap))


@app.patch("/api/v1/career/roadmaps/{roadmap_id}/milestones/{phase}")
def update_roadmap_milestone(roadmap_id: str, phase: int, payload: MilestoneProgressIn,
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    if phase < 1:
        raise HTTPException(404, "Milestone not found")
    roadmap = _owned_roadmap(db, user, roadmap_id)
    milestones = [dict(item) for item in (roadmap.milestones or [])]
    if phase > len(milestones):
        raise HTTPException(404, "Milestone not found")
    milestone = milestones[phase - 1]
    milestone["completed"] = bool(payload.done)
    roadmap.milestones = milestones
    if payload.done:
        for skill in milestone.get("focus_skills") or []:
            _upsert_skill_progress(db, user, skill, roadmap.target_role, 25,
                                   f"Completed roadmap milestone: {milestone.get('title', '')}")
    all_done = bool(milestones) and all(item.get("completed") for item in milestones)
    if all_done:
        roadmap.status = "completed"
    elif roadmap.status == "completed":
        roadmap.status = "active"
    db.commit()
    db.refresh(roadmap)
    return _roadmap_dict(roadmap, _roadmap_resources(db, user, roadmap))


@app.post("/api/v1/career/skill-gap")
def career_skill_gap(payload: CareerSkillGapIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target_role = payload.target_role.strip()
    required, listing = _resolve_required_skills(db, target_role, payload.required_skills, payload.internship_id)
    candidate, candidate_source = _career_candidate_skills(db, user)
    gap = analyze_skill_gap(target_role, required, candidate)
    resources = _accessible_resource_dicts(db, user)
    focus = gap["missing_skills"] or gap["required_skills"]
    recommendations = recommend_resources(focus, resources, limit=6)
    return {**gap, "internship_id": listing.id if listing else None,
            "candidate_skills": sorted({str(skill) for skill in candidate if str(skill).strip()}),
            "candidate_skill_source": candidate_source, "recommendations": recommendations,
            "disclaimer": ("Skill readiness compares listed requirements with skills evidenced in your "
                           "profile, CV or verified progress. It is not a hiring probability.")}


@app.get("/api/v1/career/recommendations")
def career_recommendations(target_role: str = Query(..., min_length=2, max_length=180),
                           internship_id: str | None = None, limit: int = Query(6, ge=1, le=20),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    role = target_role.strip()
    required, listing = _resolve_required_skills(db, role, [], internship_id)
    candidate, candidate_source = _career_candidate_skills(db, user)
    gap = analyze_skill_gap(role, required, candidate)
    focus = gap["missing_skills"] or gap["matched_skills"] or required
    resources = _accessible_resource_dicts(db, user)
    recommendations = recommend_resources(focus, resources, limit=limit)
    return {"target_role": role, "internship_id": listing.id if listing else None,
            "focus_skills": focus, "matched_skills": gap["matched_skills"],
            "missing_skills": gap["missing_skills"], "recommendations": recommendations,
            "candidate_skill_source": candidate_source}


@app.get("/api/v1/career/resources")
def list_learning_resources(skill: str = "", category: str = "", role: str = "",
                            limit: int = Query(50, ge=1, le=100),
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = _accessible_resources(db, user)
    result = []
    for row in rows:
        if category and category.strip().lower() != "all" and row.category.lower() != category.strip().lower():
            continue
        if role and role.strip().lower() != "all" and row.target_roles:
            if role.strip().lower() not in {target.lower() for target in row.target_roles}:
                continue
        if skill:
            key = canonical_skill(skill)
            haystack = " ".join([row.title, row.description] + list(row.skills or [])).lower()
            if key not in haystack and skill.strip().lower() not in haystack:
                continue
        result.append(_resource_dict(row))
        if len(result) >= limit:
            break
    return result


@app.get("/api/v1/career/resources/{resource_id}")
def get_learning_resource(resource_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if not resource or not resource.is_approved:
        raise HTTPException(404, "Learning resource not found")
    if not _can_access_resource(user, resource):
        raise HTTPException(403, {"code": "PREMIUM_RESOURCE",
                                  "message": f"This resource requires a {resource.access_level.title()} plan."})
    return _resource_dict(resource)


@app.post("/api/v1/career/study-plans", status_code=201)
def create_study_plan(payload: StudyPlanIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target_role = payload.target_role.strip()
    roadmap = None
    if payload.roadmap_id:
        roadmap = db.get(CareerRoadmap, payload.roadmap_id)
        if not roadmap or roadmap.user_id != user.id:
            raise HTTPException(404, "Career roadmap not found")
    required, listing = _resolve_required_skills(db, target_role, [], payload.internship_id)
    candidate, candidate_source = _career_candidate_skills(db, user)
    gap = analyze_skill_gap(target_role, required, candidate)
    focus = _clean_skills(payload.focus_skills, limit=20)
    if not focus and roadmap:
        focus = list(roadmap.missing_skills or []) or list(roadmap.required_skills or [])[:8]
    if not focus:
        focus = list(gap["missing_skills"] or gap["required_skills"])[:8]
    usage = check_entitlement(user, "ai_plan", db)
    resources = _accessible_resource_dicts(db, user)
    built = build_study_plan(target_role, payload.duration_days, payload.daily_minutes, focus,
                             gap["matched_skills"], resources)
    plan = StudyPlan(user_id=user.id, roadmap_id=roadmap.id if roadmap else None,
                     target_role=target_role, title=built["title"], duration_days=built["duration_days"],
                     daily_minutes=built["daily_minutes"], focus_skills=built["focus_skills"],
                     tasks=built["tasks"], coaching_tip=built["coaching_tip"], source=built["source"],
                     status="active")
    db.add(plan)
    db.flush()
    db.add(AIUsageLog(user_id=user.id, feature="study_plan", provider=built["source"],
                      input_chars=len(target_role) + sum(len(skill) for skill in focus),
                      output_chars=len(json.dumps(built["tasks"])) + len(built["coaching_tip"])))
    db.commit()
    db.refresh(plan)
    return {**_study_plan_dict(plan), "usage": usage, "candidate_skill_source": candidate_source,
            "internship_id": listing.id if listing else None, "notice": _generation_notice(built["source"])}


@app.get("/api/v1/career/study-plans")
def list_study_plans(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(StudyPlan).where(StudyPlan.user_id == user.id)
                      .order_by(StudyPlan.created_at.desc())).all()
    return [_study_plan_dict(row) for row in rows]


@app.get("/api/v1/career/study-plans/{plan_id}")
def get_study_plan(plan_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _study_plan_dict(_owned_study_plan(db, user, plan_id))


@app.patch("/api/v1/career/study-plans/{plan_id}")
def update_study_plan(plan_id: str, payload: StudyPlanUpdateIn,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    plan = _owned_study_plan(db, user, plan_id)
    if payload.status is not None:
        plan.status = payload.status
    db.commit()
    db.refresh(plan)
    return _study_plan_dict(plan)


@app.patch("/api/v1/career/study-plans/{plan_id}/tasks/{day}")
def update_study_task(plan_id: str, day: int, payload: StudyTaskUpdateIn,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    plan = _owned_study_plan(db, user, plan_id)
    tasks = [dict(task) for task in (plan.tasks or [])]
    task = next((item for item in tasks if int(item.get("day", 0)) == day), None)
    if not task:
        raise HTTPException(404, "Study task not found")
    task["done"] = bool(payload.done)
    task["completed_at"] = datetime.now(timezone.utc).isoformat() if payload.done else None
    plan.tasks = tasks
    if payload.done:
        skill = task.get("focus_skill")
        if skill:
            done_for_skill = sum(1 for item in tasks
                                 if item.get("focus_skill") == skill and item.get("done"))
            _upsert_skill_progress(db, user, skill, plan.target_role, 25,
                                   f"Completed {done_for_skill} study task(s) in: {plan.title}")
    all_done = bool(tasks) and all(item.get("done") for item in tasks)
    if all_done:
        plan.status = "completed"
    elif plan.status == "completed":
        plan.status = "active"
    db.commit()
    db.refresh(plan)
    return _study_plan_dict(plan)


@app.post("/api/v1/career/assessments", status_code=201)
def start_skill_assessment(payload: SkillAssessmentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    target_role = payload.target_role.strip()
    skill = payload.skill.strip()
    questions = build_assessment(target_role, skill, payload.difficulty, payload.question_count)
    max_score = sum(int(question.get("points") or 10) for question in questions)
    assessment = SkillAssessment(user_id=user.id, target_role=target_role, skill=skill,
                                 difficulty=payload.difficulty, questions=questions,
                                 max_score=max_score, feedback={}, source="deterministic_rubric",
                                 status="in_progress")
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return {**_assessment_detail(assessment),
            "notice": ("Questions are generated deterministically from a skill question bank and role "
                       "templates. Answers are scored against a transparent rubric; no LLM is required.")}


@app.get("/api/v1/career/assessments")
def list_skill_assessments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.user_id == user.id)
                      .order_by(SkillAssessment.created_at.desc())).all()
    return [_assessment_summary(row) for row in rows]


@app.get("/api/v1/career/assessments/{assessment_id}")
def get_skill_assessment(assessment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _assessment_detail(_owned_assessment(db, user, assessment_id))


@app.post("/api/v1/career/assessments/{assessment_id}/submit")
def submit_skill_assessment(assessment_id: str, payload: SkillAssessmentSubmitIn,
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    assessment = _owned_assessment(db, user, assessment_id)
    if assessment.status == "completed":
        raise HTTPException(409, "Assessment already submitted")
    if len(payload.answers) != len(assessment.questions or []):
        raise HTTPException(400, "Please answer every question")
    answers = [str(answer) for answer in payload.answers]
    result = grade_assessment(assessment.questions or [], answers, assessment.target_role, assessment.skill)
    assessment.answers = answers
    assessment.score = result["score"]
    assessment.level = result["level"]
    assessment.feedback = result
    assessment.source = result["evaluation_type"]
    assessment.status = "completed"
    assessment.completed_at = datetime.now(timezone.utc)
    _upsert_skill_progress(db, user, assessment.skill, assessment.target_role, int(result["score"]),
                           f"Skill assessment: {result['score']}% ({result['level']})")
    db.add(AIUsageLog(user_id=user.id, feature="skill_assessment", provider=result["evaluation_type"],
                      input_chars=sum(len(answer) for answer in answers),
                      output_chars=len(result["summary"]) + len(json.dumps(result["question_feedback"]))))
    db.commit()
    db.refresh(assessment)
    resources = recommend_resources([assessment.skill], _accessible_resource_dicts(db, user), limit=3)
    return {**result, "assessment_id": assessment.id, "skill": assessment.skill,
            "target_role": assessment.target_role, "status": "completed",
            "completed_at": _iso(assessment.completed_at), "recommended_resources": resources}


@app.get("/api/v1/career/progress")
def career_progress(target_role: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    role_filter = target_role.strip().lower()
    roadmaps = db.scalars(select(CareerRoadmap).where(CareerRoadmap.user_id == user.id)
                          .order_by(CareerRoadmap.created_at.desc())).all()
    plans = db.scalars(select(StudyPlan).where(StudyPlan.user_id == user.id)
                       .order_by(StudyPlan.created_at.desc())).all()
    assessments = db.scalars(select(SkillAssessment).where(SkillAssessment.user_id == user.id)
                             .order_by(SkillAssessment.created_at.desc())).all()
    skills = db.scalars(select(SkillProgress).where(SkillProgress.user_id == user.id)
                        .order_by(SkillProgress.mastery.desc(), SkillProgress.skill.asc())).all()
    if role_filter:
        roadmaps = [row for row in roadmaps if row.target_role.lower() == role_filter]
        plans = [row for row in plans if row.target_role.lower() == role_filter]
        assessments = [row for row in assessments if row.target_role.lower() == role_filter]
        skills = [row for row in skills if row.target_role_key == role_filter]
    milestones = [milestone for roadmap in roadmaps for milestone in (roadmap.milestones or [])]
    tasks = [task for plan in plans for task in (plan.tasks or [])]
    completed_scores = [row.score for row in assessments if row.status == "completed" and row.score is not None]
    completed_assessments = [row for row in assessments if row.status == "completed"]
    latest_assessment = _assessment_summary(completed_assessments[0]) if completed_assessments else None
    latest_roadmap = roadmaps[0] if roadmaps else None
    active_roadmaps = [row for row in roadmaps if row.status == "active"]
    readiness_source = active_roadmaps[0] if active_roadmaps else latest_roadmap
    skill_counts = {"proficient": 0, "practicing": 0, "learning": 0, "not_started": 0}
    for row in skills:
        skill_counts[row.status if row.status in skill_counts else "not_started"] += 1
    tasks_done = sum(1 for task in tasks if task.get("done"))
    milestones_done = sum(1 for milestone in milestones if milestone.get("completed"))
    return {
        "target_role": target_role.strip() or None,
        "summary": {
            "roadmaps_total": len(roadmaps),
            "roadmaps_active": len(active_roadmaps),
            "roadmaps_completed": sum(1 for row in roadmaps if row.status == "completed"),
            "milestones_total": len(milestones), "milestones_completed": milestones_done,
            "study_plans_total": len(plans),
            "study_plans_completed": sum(1 for row in plans if row.status == "completed"),
            "study_tasks_total": len(tasks), "study_tasks_completed": tasks_done,
            "study_completion_percent": round(tasks_done / len(tasks) * 100) if tasks else 0,
            "assessments_total": len(assessments),
            "assessments_completed": len(completed_assessments),
            "assessment_average_score": round(sum(completed_scores) / len(completed_scores), 1) if completed_scores else None,
            "skills_tracked": len(skills), "skills_by_status": skill_counts,
            "roadmap_readiness_percent": readiness_source.readiness_percent if readiness_source else None,
        },
        "skills": [{"id": row.id, "skill": row.skill, "target_role": row.target_role,
                    "status": row.status, "mastery": row.mastery, "evidence": row.evidence,
                    "updated_at": _iso(row.updated_at)} for row in skills],
        "latest_assessment": latest_assessment,
        "latest_roadmap": _roadmap_dict(latest_roadmap) if latest_roadmap else None,
        "disclaimer": ("Progress reflects work recorded in InternIQ BD - completed study tasks, roadmap "
                       "milestones and rubric assessments. It is not a prediction of hiring outcomes."),
    }


# --- Phase 9: admin learning-resource management ---

@app.get("/api/v1/admin/resources")
def admin_list_resources(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Resource).order_by(Resource.created_at.desc(), Resource.title.asc())).all()
    return [_resource_dict(row) for row in rows]


@app.post("/api/v1/admin/resources", status_code=201)
def admin_create_resource(payload: LearningResourceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if payload.source_url and not payload.source_url.startswith("https://"):
        raise HTTPException(400, "Resource source URLs must use HTTPS")
    resource = Resource(title=payload.title.strip(), category=payload.category.strip(),
                        skill_level=payload.skill_level.strip(), access_level=payload.access_level,
                        source_url=payload.source_url.strip(), description=payload.description.strip(),
                        skills=_clean_skills(payload.skills), target_roles=_clean_skills(payload.target_roles, 20),
                        is_approved=False)
    db.add(resource)
    db.flush()
    record_admin_action(db, user, "resource.created", "resource", resource.id,
                        {"title": resource.title, "access_level": resource.access_level})
    db.commit()
    db.refresh(resource)
    return _resource_dict(resource)


@app.patch("/api/v1/admin/resources/{resource_id}")
def admin_update_resource(resource_id: str, payload: LearningResourceUpdateIn,
                          user: User = Depends(admin_user), db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if not resource:
        raise HTTPException(404, "Learning resource not found")
    changes = payload.model_dump(exclude_unset=True)
    fields = []
    for field, value in changes.items():
        if value is None:
            continue
        if field == "source_url":
            value = str(value).strip()
            if value and not value.startswith("https://"):
                raise HTTPException(400, "Resource source URLs must use HTTPS")
        elif field in {"skills", "target_roles"}:
            value = _clean_skills(value, 20 if field == "target_roles" else 40)
        else:
            value = str(value).strip()
        setattr(resource, field, value)
        fields.append(field)
    record_admin_action(db, user, "resource.updated", "resource", resource.id, {"fields": fields})
    db.commit()
    db.refresh(resource)
    return _resource_dict(resource)


@app.patch("/api/v1/admin/resources/{resource_id}/approval")
def admin_approve_resource(resource_id: str, payload: LearningResourceApprovalIn,
                           user: User = Depends(admin_user), db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if not resource:
        raise HTTPException(404, "Learning resource not found")
    resource.is_approved = bool(payload.is_approved)
    resource.reviewed_by_user_id = user.id
    resource.reviewed_at = datetime.now(timezone.utc)
    record_admin_action(db, user, "resource.approval_changed", "resource", resource.id,
                        {"approved": resource.is_approved, "reason": payload.reason})
    db.commit()
    db.refresh(resource)
    return _resource_dict(resource)
# ============================ Phase 10: Assessment & Interview Platform ============================


def _assessment_recruiter(user: User, db: Session) -> Company:
    company = recruiter_company(user, db)
    if not company.is_verified or not company.is_active:
        raise HTTPException(403, "Company verification is required to manage assessments")
    return company


def _assessment_listing(company: Company, internship_id: str | None, db: Session) -> Internship | None:
    if internship_id is None or str(internship_id).strip() == "":
        return None
    listing = db.get(Internship, str(internship_id).strip())
    if not listing or listing.company_id != company.id:
        raise HTTPException(400, "Linked internship listing must belong to your company")
    return listing


def _assessment_question_full(question: AssessmentQuestion) -> dict:
    return {
        "id": question.id, "order_index": question.order_index,
        "question_type": question.question_type, "prompt": question.prompt,
        "points": question.points, "options": list(question.options or []),
        "correct_option": question.correct_option,
        "expected_keywords": list(question.expected_keywords or []),
        "model_answer": question.model_answer, "starter_code": question.starter_code,
        "language": question.language, "function_name": question.function_name,
        "test_cases": list(question.test_cases or []),
    }


def _assessment_question_rows(assessment: Assessment) -> list[dict]:
    return [_assessment_question_full(q)
            for q in sorted(assessment.questions, key=lambda item: item.order_index)]


def _platform_assessment_summary(assessment: Assessment, db: Session, *, with_attempt_count: bool = True) -> dict:
    listing = db.get(Internship, assessment.internship_id) if assessment.internship_id else None
    company = db.get(Company, assessment.company_id) if assessment.company_id else None
    questions = list(assessment.questions or [])
    data = {
        "id": assessment.id, "title": assessment.title, "description": assessment.description,
        "assessment_type": assessment.assessment_type, "difficulty": assessment.difficulty,
        "duration_minutes": assessment.duration_minutes, "pass_score": assessment.pass_score,
        "max_attempts": assessment.max_attempts, "skills": list(assessment.skills or []),
        "status": assessment.status, "internship_id": assessment.internship_id,
        "internship_title": listing.title if listing else None,
        "company_id": assessment.company_id, "company_name": company.name if company else None,
        "question_count": len(questions),
        "total_points": sum(int(q.points or 0) for q in questions),
        "created_at": _iso(assessment.created_at), "updated_at": _iso(assessment.updated_at),
    }
    if with_attempt_count:
        data["attempts_count"] = db.scalar(
            select(func.count(AssessmentAttempt.id)).where(
                AssessmentAttempt.assessment_id == assessment.id)) or 0
    return data


def _assessment_recruiter_detail(assessment: Assessment, db: Session) -> dict:
    data = _platform_assessment_summary(assessment, db)
    data["questions"] = [_assessment_question_full(q) for q in
                         sorted(assessment.questions, key=lambda item: item.order_index)]
    return data


def _attempt_summary(attempt: AssessmentAttempt, assessment: Assessment, db: Session) -> dict:
    student = db.get(User, attempt.user_id)
    result = attempt.result if isinstance(attempt.result, dict) else {}
    percent = result.get("percent") if attempt.status == "completed" else None
    return {
        "id": attempt.id, "assessment_id": attempt.assessment_id,
        "assessment_title": assessment.title, "assessment_type": assessment.assessment_type,
        "student_id": attempt.user_id,
        "student_name": student.full_name if student else "Student",
        "student_email": student.email if student else "",
        "application_id": attempt.application_id, "status": attempt.status,
        "score": attempt.score, "max_score": attempt.max_score, "percent": percent,
        "passed": attempt.passed,
        "level": result.get("level") if attempt.status == "completed" and isinstance(attempt.result, dict) else None,
        "time_limit_exceeded": bool(result.get("time_limit_exceeded")) if isinstance(attempt.result, dict) else False,
        "started_at": _iso(attempt.started_at), "expires_at": _iso(attempt.expires_at),
        "submitted_at": _iso(attempt.submitted_at), "created_at": _iso(attempt.created_at),
    }


def _student_attempt_detail(attempt: AssessmentAttempt, assessment: Assessment, db: Session) -> dict:
    data = _attempt_summary(attempt, assessment, db)
    data["questions"] = (platform_public_questions(_assessment_question_rows(assessment))
                         if attempt.status == "in_progress" else [])
    data["answers"] = list(attempt.answers or [])
    data["result"] = attempt.result if attempt.status == "completed" else None
    return data


def _recruiter_attempt_detail(attempt: AssessmentAttempt, assessment: Assessment, db: Session) -> dict:
    data = _attempt_summary(attempt, assessment, db)
    data["answers"] = list(attempt.answers or [])
    data["result"] = attempt.result if isinstance(attempt.result, dict) else {}
    data["questions"] = platform_public_questions(_assessment_question_rows(assessment))
    return data


def _published_assessment_for_student(assessment_id: str, user: User, db: Session) -> tuple[Assessment, Application | None]:
    assessment = db.get(Assessment, assessment_id)
    if not assessment or assessment.status != "published":
        raise HTTPException(404, "Assessment not found")
    application = None
    if assessment.internship_id:
        listing = db.get(Internship, assessment.internship_id)
        if not listing:
            raise HTTPException(403, "The linked internship is no longer available")
        application = db.scalar(select(Application).where(
            Application.user_id == user.id,
            Application.internship_id == assessment.internship_id,
            Application.status.not_in(["withdrawn", "saved"])))
        if not application:
            raise HTTPException(403, "Apply to the linked internship to unlock this assessment")
    return assessment, application


def _student_assessment_state(assessment: Assessment, user: User, db: Session) -> dict:
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == assessment.id,
        AssessmentAttempt.user_id == user.id).order_by(AssessmentAttempt.created_at.desc())).all()
    active = next((row for row in attempts if row.status == "in_progress"), None)
    completed = [row for row in attempts if row.status == "completed"]
    percents = []
    for row in completed:
        result = row.result if isinstance(row.result, dict) else {}
        if result.get("percent") is not None:
            percents.append(int(result["percent"]))
        elif row.max_score:
            percents.append(int(round((row.score or 0) / row.max_score * 100)))
    latest = attempts[0] if attempts else None
    return {
        "attempts_used": len(completed),
        "attempts_remaining": max(0, assessment.max_attempts - len(completed)),
        "max_attempts": assessment.max_attempts,
        "active_attempt_id": active.id if active else None,
        "best_score": max(percents) if percents else None,
        "can_start": active is not None or len(completed) < assessment.max_attempts,
        "latest_attempt": {
            "id": latest.id, "status": latest.status, "score": latest.score,
            "max_score": latest.max_score,
            "percent": (latest.result or {}).get("percent") if isinstance(latest.result, dict) and latest.result else None,
            "passed": latest.passed,
            "started_at": _iso(latest.started_at), "submitted_at": _iso(latest.submitted_at),
        } if latest else None,
    }


def _assessment_student_summary(assessment: Assessment, user: User, db: Session) -> dict:
    data = _platform_assessment_summary(assessment, db, with_attempt_count=False)
    data["my_attempts"] = _student_assessment_state(assessment, user, db)
    return data


# --- Phase 10: recruiter assessment management ---

@app.get("/api/v1/recruiter/assessments")
def recruiter_assessment_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    rows = db.scalars(select(Assessment).where(Assessment.company_id == company.id)
                      .order_by(Assessment.created_at.desc())).all()
    return [_platform_assessment_summary(row, db) for row in rows]


@app.post("/api/v1/recruiter/assessments", status_code=201)
def recruiter_assessment_create(payload: AssessmentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    listing = _assessment_listing(company, payload.internship_id, db)
    try:
        rows = validate_platform_questions([q.model_dump() for q in payload.questions], payload.assessment_type)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    assessment = Assessment(
        created_by_user_id=user.id, company_id=company.id,
        internship_id=listing.id if listing else None,
        title=payload.title.strip(), description=payload.description.strip(),
        assessment_type=payload.assessment_type, difficulty=payload.difficulty,
        duration_minutes=payload.duration_minutes, pass_score=payload.pass_score,
        max_attempts=payload.max_attempts, skills=_clean_skills(payload.skills), status="draft")
    assessment.questions = [AssessmentQuestion(**row) for row in rows]
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return _assessment_recruiter_detail(assessment, db)


@app.get("/api/v1/recruiter/assessments/{assessment_id}")
def recruiter_assessment_detail(assessment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    assessment = db.get(Assessment, assessment_id)
    if not assessment or assessment.company_id != company.id:
        raise HTTPException(404, "Assessment not found")
    return _assessment_recruiter_detail(assessment, db)


@app.patch("/api/v1/recruiter/assessments/{assessment_id}")
def recruiter_assessment_update(assessment_id: str, payload: AssessmentUpdateIn,
                                user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    assessment = db.get(Assessment, assessment_id)
    if not assessment or assessment.company_id != company.id:
        raise HTTPException(404, "Assessment not found")
    changes = payload.model_dump(exclude_unset=True)
    new_type = changes.get("assessment_type", assessment.assessment_type)
    if new_type is None or new_type not in ("mcq", "technical", "coding", "mixed"):
        raise HTTPException(400, "Invalid assessment_type")
    if "internship_id" in changes:
        raw_listing = changes["internship_id"]
        if raw_listing is None or str(raw_listing).strip() == "":
            assessment.internship_id = None
        else:
            listing = _assessment_listing(company, str(raw_listing), db)
            assessment.internship_id = listing.id if listing else None
    if "questions" in changes:
        count = db.scalar(select(func.count(AssessmentAttempt.id)).where(
            AssessmentAttempt.assessment_id == assessment.id)) or 0
        if count:
            raise HTTPException(409, "Questions cannot be changed after an attempt has started")
        if changes["questions"] is None:
            raise HTTPException(400, "At least one question is required")
        try:
            rows = validate_platform_questions(changes["questions"], new_type)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        assessment.questions.clear()
        for row in rows:
            assessment.questions.append(AssessmentQuestion(**row))
    elif "assessment_type" in changes:
        try:
            validate_platform_questions([_assessment_question_full(q) for q in assessment.questions], new_type)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    for field in ("title", "description", "assessment_type", "difficulty", "duration_minutes", "pass_score", "max_attempts", "status"):
        if field not in changes or field == "questions":
            continue
        value = changes[field]
        if value is None:
            raise HTTPException(400, f"{field} cannot be null")
        if field == "title":
            value = str(value).strip()
            if len(value) < 3:
                raise HTTPException(400, "title must be at least 3 characters")
        elif field == "description":
            value = str(value).strip()
        setattr(assessment, field, value)
    if "skills" in changes:
        assessment.skills = _clean_skills(changes["skills"])
    assessment.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assessment)
    return _assessment_recruiter_detail(assessment, db)


@app.get("/api/v1/recruiter/assessments/{assessment_id}/attempts")
def recruiter_assessment_attempts(assessment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    assessment = db.get(Assessment, assessment_id)
    if not assessment or assessment.company_id != company.id:
        raise HTTPException(404, "Assessment not found")
    rows = db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.assessment_id == assessment.id)
                      .order_by(AssessmentAttempt.created_at.desc())).all()
    return [_attempt_summary(attempt, assessment, db) for attempt in rows]


@app.get("/api/v1/recruiter/assessments/{assessment_id}/attempts/{attempt_id}")
def recruiter_assessment_attempt_detail(assessment_id: str, attempt_id: str,
                                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    company = _assessment_recruiter(user, db)
    assessment = db.get(Assessment, assessment_id)
    if not assessment or assessment.company_id != company.id:
        raise HTTPException(404, "Assessment not found")
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt or attempt.assessment_id != assessment.id:
        raise HTTPException(404, "Attempt not found")
    return _recruiter_attempt_detail(attempt, assessment, db)


# --- Phase 10: student assessments / attempts ---

@app.get("/api/v1/assessments")
def student_assessment_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Assessment).where(Assessment.status == "published")
                      .order_by(Assessment.created_at.desc())).all()
    result = []
    for assessment in rows:
        if assessment.internship_id:
            application = db.scalar(select(Application).where(
                Application.user_id == user.id,
                Application.internship_id == assessment.internship_id,
                Application.status.not_in(["withdrawn", "saved"])))
            if not application:
                continue
        result.append(_assessment_student_summary(assessment, user, db))
    return result


@app.get("/api/v1/assessments/attempts")
def student_assessment_attempt_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.user_id == user.id)
                      .order_by(AssessmentAttempt.created_at.desc())).all()
    result = []
    for attempt in rows:
        assessment = db.get(Assessment, attempt.assessment_id)
        if assessment:
            result.append(_attempt_summary(attempt, assessment, db))
    return result


@app.get("/api/v1/assessments/attempts/{attempt_id}")
def student_assessment_attempt_detail(attempt_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    assessment = db.get(Assessment, attempt.assessment_id)
    if not assessment:
        raise HTTPException(404, "Assessment not found")
    return _student_attempt_detail(attempt, assessment, db)


@app.get("/api/v1/assessments/{assessment_id}")
def student_assessment_detail(assessment_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    assessment, _application = _published_assessment_for_student(assessment_id, user, db)
    data = _assessment_student_summary(assessment, user, db)
    data["questions"] = platform_public_questions(_assessment_question_rows(assessment))
    return data


@app.post("/api/v1/assessments/{assessment_id}/attempts", status_code=201)
def student_assessment_start_attempt(assessment_id: str, response: Response,
                                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    assessment, application = _published_assessment_for_student(assessment_id, user, db)
    active = db.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == assessment.id,
        AssessmentAttempt.user_id == user.id,
        AssessmentAttempt.status == "in_progress").order_by(AssessmentAttempt.created_at.desc()))
    if active:
        response.status_code = 200
        return _student_attempt_detail(active, assessment, db)
    completed_count = db.scalar(select(func.count(AssessmentAttempt.id)).where(
        AssessmentAttempt.assessment_id == assessment.id,
        AssessmentAttempt.user_id == user.id,
        AssessmentAttempt.status == "completed")) or 0
    if completed_count >= assessment.max_attempts:
        raise HTTPException(409, "Maximum attempts reached for this assessment")
    now = datetime.now(timezone.utc)
    attempt = AssessmentAttempt(
        assessment_id=assessment.id, user_id=user.id,
        application_id=application.id if application else None,
        status="in_progress", answers=[], result={}, started_at=now,
        expires_at=now + timedelta(minutes=assessment.duration_minutes))
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _student_attempt_detail(attempt, assessment, db)


@app.post("/api/v1/assessments/attempts/{attempt_id}/submit")
def student_assessment_submit_attempt(attempt_id: str, payload: AssessmentSubmitIn,
                                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if attempt.status == "completed":
        raise HTTPException(409, "Attempt already submitted")
    assessment = db.get(Assessment, attempt.assessment_id)
    if not assessment:
        raise HTTPException(404, "Assessment not found")
    questions = _assessment_question_rows(assessment)
    question_map = {q["id"]: q for q in questions}
    submitted: dict[str, object] = {}
    for answer in payload.answers:
        qid = answer.question_id
        if qid in submitted:
            raise HTTPException(400, "Duplicate answer submitted for a question")
        if qid not in question_map:
            raise HTTPException(400, "Unknown question in submission")
        submitted[qid] = answer
    missing = [str(index + 1) for index, q in enumerate(questions) if q["id"] not in submitted]
    if missing:
        raise HTTPException(400, "Missing answers for questions: " + ", ".join(missing))
    normalized: list[dict] = []
    for q in questions:
        answer = submitted[q["id"]]
        number = q["order_index"]
        if q["question_type"] == "mcq":
            if answer.selected_option is None:
                raise HTTPException(400, f"Question {number}: select an option")
            options = q.get("options") or []
            if answer.selected_option < 0 or answer.selected_option >= len(options):
                raise HTTPException(400, f"Question {number}: selected option is invalid")
            normalized.append({"question_id": q["id"], "selected_option": answer.selected_option})
        elif q["question_type"] == "technical":
            text = (answer.answer or "").strip()
            if not text:
                raise HTTPException(400, f"Question {number}: answer is required")
            normalized.append({"question_id": q["id"], "answer": text})
        else:
            code = answer.code or ""
            if not code.strip():
                raise HTTPException(400, f"Question {number}: code is required")
            if len(code) > 20000:
                raise HTTPException(400, f"Question {number}: code is too long")
            normalized.append({"question_id": q["id"], "code": code})
    now = datetime.now(timezone.utc)
    started = ensure_utc(attempt.started_at) or now
    expires = ensure_utc(attempt.expires_at) if attempt.expires_at else None
    time_spent = max(0, int((now - started).total_seconds()))
    time_limit_exceeded = bool(expires and now > expires)
    result = grade_platform_assessment(
        questions, normalized, pass_score=assessment.pass_score,
        time_spent_seconds=time_spent, time_limit_exceeded=time_limit_exceeded,
        title=assessment.title, assessment_type=assessment.assessment_type,
        difficulty=assessment.difficulty)
    result["assessment_id"] = assessment.id
    attempt.answers = normalized
    attempt.result = result
    attempt.score = result["score"]
    attempt.max_score = result["max_score"]
    attempt.passed = result["passed"]
    attempt.status = "completed"
    attempt.submitted_at = now
    input_chars = sum(len(row.get("answer") or row.get("code") or "") for row in normalized)
    db.add(AIUsageLog(user_id=user.id, feature="recruiter_assessment",
                      provider=result["evaluation_type"], input_chars=input_chars,
                      output_chars=len(json.dumps(result))))
    creator = db.get(User, assessment.created_by_user_id)
    if creator:
        listing = db.get(Internship, assessment.internship_id) if assessment.internship_id else None
        notify_service.notify(
            db, creator, type="assessment_attempt_submitted",
            subject=f"Assessment submitted: {assessment.title} ({user.full_name})",
            body=(f"{user.full_name} ({user.email}) completed \"{assessment.title}\""
                  + (f" for {listing.title}" if listing else "")
                  + f" with a score of {result['percent']}% "
                  + ("(passed)." if result["passed"] else "(did not meet the pass mark).")),
            application_id=attempt.application_id, category="assessment", action_url="/company")
    db.commit()
    db.refresh(attempt)
    return _student_attempt_detail(attempt, assessment, db)


# --- Phase 10: AI mock interviews with voice support ---

def _owned_ai_interview(session_id: str, user: User, db: Session) -> InterviewSession:
    session = db.get(InterviewSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(404, "Interview session not found")
    return session


def _ai_interview_summary(session: InterviewSession) -> dict:
    answers = [a for a in (session.answers or []) if isinstance(a, dict)]
    report = session.report if isinstance(session.report, dict) else {}
    return {
        "id": session.id, "role_title": session.role_title,
        "interview_type": session.interview_type, "difficulty": session.difficulty,
        "mode": session.mode, "status": session.status, "score": session.score,
        "question_count": len(session.questions or []),
        "answered_count": len({a.get("question_index") for a in answers if a.get("answer")}),
        "readiness_level": report.get("readiness_level") if session.status == "completed" else None,
        "source": session.source,
        "created_at": _iso(session.created_at), "completed_at": _iso(session.completed_at),
    }


def _ai_interview_detail(session: InterviewSession) -> dict:
    data = _ai_interview_summary(session)
    data["internship_id"] = session.internship_id
    data["questions"] = public_interview_questions(session.questions or [])
    data["answers"] = [a for a in (session.answers or []) if isinstance(a, dict)]
    data["report"] = session.report if session.status == "completed" and isinstance(session.report, dict) and session.report else None
    return data


@app.post("/api/v1/ai-interviews", status_code=201)
def ai_interview_start(payload: AIInterviewStartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    listing = None
    if payload.internship_id:
        listing = db.get(Internship, payload.internship_id)
        if not listing:
            raise HTTPException(404, "Internship not found")
    resolved_skills = infer_required_skills(
        payload.role_title, None, required_skills_for(listing) if listing else None)
    questions = generate_interview_questions(
        payload.role_title.strip(), payload.interview_type, payload.difficulty,
        payload.question_count, resolved_skills)
    usage = check_entitlement(user, "mock_interview", db)
    session = InterviewSession(
        user_id=user.id, internship_id=listing.id if listing else None,
        role_title=payload.role_title.strip(), interview_type=payload.interview_type,
        difficulty=payload.difficulty, mode=payload.mode, questions=questions,
        answers=[], status="in_progress", report={}, source="deterministic_rubric")
    db.add(session)
    db.commit()
    db.refresh(session)
    data = _ai_interview_detail(session)
    data["usage"] = usage
    data["notice"] = (
        "Questions and scoring are deterministic and rule-based. "
        + ("Voice mode captures your speech in the browser and stores transcript text only."
           if payload.mode == "voice" else "Type your answers or switch to voice mode."))
    return data


@app.get("/api/v1/ai-interviews")
def ai_interview_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(InterviewSession).where(InterviewSession.user_id == user.id)
                      .order_by(InterviewSession.created_at.desc())).all()
    return [_ai_interview_summary(row) for row in rows]


@app.get("/api/v1/ai-interviews/{session_id}")
def ai_interview_detail(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _ai_interview_detail(_owned_ai_interview(session_id, user, db))


@app.post("/api/v1/ai-interviews/{session_id}/answers")
def ai_interview_save_answer(session_id: str, payload: AIInterviewAnswerIn,
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = _owned_ai_interview(session_id, user, db)
    if session.status == "completed":
        raise HTTPException(409, "Interview session is already completed")
    questions = session.questions or []
    if payload.question_index < 0 or payload.question_index >= len(questions):
        raise HTTPException(404, "Question not found")
    text = payload.answer.strip()
    if not text:
        raise HTTPException(422, "Answer cannot be empty")
    entry = {
        "question_index": payload.question_index,
        "answer": text[:6000],
        "input_mode": payload.input_mode,
        "duration_seconds": round(float(payload.duration_seconds), 2) if payload.duration_seconds is not None else None,
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    answers = [a for a in (session.answers or [])
               if isinstance(a, dict) and a.get("question_index") != payload.question_index]
    answers.append(entry)
    answers.sort(key=lambda a: int(a.get("question_index", 0)))
    session.answers = answers
    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return {
        "session_id": session.id, "question_index": entry["question_index"], "answer": entry,
        "answered_count": len(answers), "question_count": len(questions), "status": session.status,
    }


@app.post("/api/v1/ai-interviews/{session_id}/complete")
def ai_interview_complete(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = _owned_ai_interview(session_id, user, db)
    if session.status == "completed":
        raise HTTPException(409, "Interview session already completed")
    questions = session.questions or []
    answers = [a for a in (session.answers or []) if isinstance(a, dict)]
    answered_indices = {int(a.get("question_index", -1)) for a in answers
                        if str(a.get("answer") or "").strip()}
    missing = [index + 1 for index in range(len(questions)) if index not in answered_indices]
    if missing:
        raise HTTPException(400, detail={
            "code": "MISSING_ANSWERS",
            "message": "Answer every question before completing the interview.",
            "missing_question_numbers": missing,
        })
    resources = _accessible_resource_dicts(db, user)
    report = build_interview_report(
        session_id=session.id, role_title=session.role_title,
        interview_type=session.interview_type, difficulty=session.difficulty,
        mode=session.mode, questions=questions, answers=answers, resources=resources)
    session.report = report
    session.score = report["overall_score"]
    session.status = "completed"
    session.source = report["source"]
    session.completed_at = datetime.now(timezone.utc)
    session.updated_at = datetime.now(timezone.utc)
    input_chars = sum(len(str(a.get("answer") or "")) for a in answers)
    db.add(AIUsageLog(user_id=user.id, feature="ai_mock_interview_report",
                      provider=report["source"], input_chars=input_chars,
                      output_chars=len(json.dumps(report))))
    db.commit()
    db.refresh(session)
    return report


@app.get("/api/v1/ai-interviews/{session_id}/report")
def ai_interview_report(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = _owned_ai_interview(session_id, user, db)
    if session.status != "completed" or not isinstance(session.report, dict) or not session.report:
        raise HTTPException(409, "Interview report is not ready yet")
    return session.report


# ============================ Phase 11: University & Campus Integration ============================

def _student_account(user: User) -> User:
    if user.role != "student":
        raise HTTPException(403, "Student account required")
    return user


def university_dict(university: University, *, include_owner: bool = False) -> dict:
    data = {
        "id": university.id, "name": university.name, "location": university.location,
        "website": university.website, "description": university.description,
        "logo_text": university.logo_text, "is_verified": bool(university.is_verified),
        "is_active": bool(university.is_active),
        "approval_status": "approved" if university.is_verified and university.is_active else "pending_review",
        "created_at": _iso(university.created_at),
    }
    if include_owner:
        data["owner_user_id"] = university.owner_user_id
    return data


def _admin_university_dict(university: University, db: Session) -> dict:
    owner = db.get(User, university.owner_user_id) if university.owner_user_id else None
    data = university_dict(university, include_owner=True)
    data.update({
        "owner_name": owner.full_name if owner else "",
        "owner_email": owner.email if owner else "",
        "verified_students": db.scalar(select(func.count(UniversityStudentVerification.id)).where(
            UniversityStudentVerification.university_id == university.id,
            UniversityStudentVerification.status == "verified")) or 0,
        "pending_verifications": db.scalar(select(func.count(UniversityStudentVerification.id)).where(
            UniversityStudentVerification.university_id == university.id,
            UniversityStudentVerification.status == "pending")) or 0,
        "career_services": db.scalar(select(func.count(UniversityCareerService.id)).where(
            UniversityCareerService.university_id == university.id)) or 0,
        "campus_listings": db.scalar(select(func.count(Internship.id)).where(
            Internship.university_id == university.id)) or 0,
        "programs": db.scalar(select(func.count(CampusProgram.id)).where(
            CampusProgram.university_id == university.id)) or 0,
    })
    return data


def university_account(user: User, db: Session, *, require_verified: bool = False) -> University:
    if user.role != "university":
        raise HTTPException(403, "University account required")
    university = db.scalar(select(University).where(University.owner_user_id == user.id))
    if not university:
        raise HTTPException(404, "University profile not found")
    if require_verified and not (university.is_verified and university.is_active):
        raise HTTPException(403, "University verification is required to manage campus operations")
    return university


def _parse_optional_datetime(value: str | None, field: str, *, required: bool = False) -> datetime | None:
    if value is None or str(value).strip() == "":
        if required:
            raise HTTPException(422, f"{field} is required")
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, f"{field} must be a valid ISO-8601 date/time")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _validate_service_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned and not cleaned.startswith("https://"):
        raise HTTPException(422, "Career service URL must use HTTPS")
    return cleaned


def _verification_dict(row: UniversityStudentVerification, db: Session) -> dict:
    student = db.get(User, row.student_user_id)
    university = db.get(University, row.university_id)
    profile = student.profile if student else None
    return {
        "id": row.id, "university_id": row.university_id,
        "university_name": university.name if university else "",
        "student_user_id": row.student_user_id,
        "student_name": student.full_name if student else "Student",
        "student_email": student.email if student else "",
        "student_current_university": profile.university if profile else "",
        "student_current_department": profile.department if profile else "",
        "student_identifier": row.student_identifier, "department": row.department,
        "graduation_year": row.graduation_year, "note": row.note,
        "status": row.status, "review_reason": row.review_reason,
        "reviewed_by_user_id": row.reviewed_by_user_id,
        "reviewed_at": _iso(row.reviewed_at), "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _career_service_dict(row: UniversityCareerService, db: Session) -> dict:
    university = db.get(University, row.university_id)
    return {
        "id": row.id, "university_id": row.university_id,
        "university_name": university.name if university else "",
        "created_by_user_id": row.created_by_user_id, "title": row.title,
        "service_type": row.service_type, "description": row.description,
        "url": row.url, "location": row.location,
        "scheduled_at": _iso(row.scheduled_at), "is_published": bool(row.is_published),
        "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
    }


def _program_registration_dict(row: CampusProgramRegistration, db: Session) -> dict:
    program = db.get(CampusProgram, row.program_id)
    student = db.get(User, row.user_id)
    profile = student.profile if student else None
    return {
        "id": row.id, "program_id": row.program_id,
        "program_title": program.title if program else "",
        "student_user_id": row.user_id,
        "student_name": student.full_name if student else "Student",
        "student_email": student.email if student else "",
        "department": profile.department if profile else "",
        "graduation_year": profile.graduation_year if profile else None,
        "university": profile.university if profile else "",
        "status": row.status, "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _program_dict(program: CampusProgram, db: Session, *, user_id: str | None = None) -> dict:
    university = db.get(University, program.university_id)
    company = db.get(Company, program.company_id) if program.company_id else None
    registered_count = db.scalar(select(func.count(CampusProgramRegistration.id)).where(
        CampusProgramRegistration.program_id == program.id,
        CampusProgramRegistration.status == "registered")) or 0
    my_status = None
    if user_id:
        registration = db.scalar(select(CampusProgramRegistration).where(
            CampusProgramRegistration.program_id == program.id,
            CampusProgramRegistration.user_id == user_id))
        my_status = registration.status if registration else None
    return {
        "id": program.id, "university_id": program.university_id,
        "university_name": university.name if university else "",
        "created_by_user_id": program.created_by_user_id,
        "company_id": program.company_id, "company_name": company.name if company else None,
        "title": program.title, "description": program.description,
        "program_type": program.program_type,
        "starts_at": _iso(program.starts_at), "ends_at": _iso(program.ends_at),
        "location": program.location, "mode": program.mode,
        "capacity": program.capacity, "skills": list(program.skills or []),
        "status": program.status, "registered_count": registered_count,
        "my_registration_status": my_status,
        "created_at": _iso(program.created_at), "updated_at": _iso(program.updated_at),
    }


def _verified_affiliation(user: User, db: Session) -> tuple[UniversityStudentVerification | None, University | None]:
    _student_account(user)
    row = db.scalar(select(UniversityStudentVerification).join(
        University, UniversityStudentVerification.university_id == University.id).where(
        UniversityStudentVerification.student_user_id == user.id,
        UniversityStudentVerification.status == "verified",
        University.is_verified.is_(True), University.is_active.is_(True)
    ).order_by(UniversityStudentVerification.updated_at.desc()))
    if not row:
        return None, None
    return row, db.get(University, row.university_id)


def _require_verified_student(user: User, db: Session) -> tuple[UniversityStudentVerification, University]:
    row, university = _verified_affiliation(user, db)
    if not row or not university:
        raise HTTPException(403, "University student verification required")
    return row, university


def _campus_listing_query(university_id: str):
    now = datetime.now(timezone.utc)
    return select(Internship).join(Company).where(
        Internship.university_id == university_id,
        Internship.visibility == "university_only",
        Internship.verification_status == "verified",
        Internship.status == "open",
        Company.is_active.is_(True),
        (Internship.expires_at.is_(None)) | (Internship.expires_at > now),
    ).order_by(Internship.created_at.desc())


def _program_company(company_id: str | None, db: Session) -> Company | None:
    if company_id is None or str(company_id).strip() == "":
        return None
    company = db.get(Company, str(company_id).strip())
    if not company or not company.is_active:
        raise HTTPException(404, "Partner company not found")
    if not company.is_verified:
        raise HTTPException(400, "Partner company must be verified")
    return company


# --- Phase 11: university registration, public directory and admin oversight ---

@app.post("/api/v1/universities/register")
def university_register(payload: UniversityRegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    name = payload.university_name.strip()
    if db.scalar(select(University).where(func.lower(University.name) == name.lower())):
        raise HTTPException(409, "University already exists. Contact support to request access.")
    website = payload.website.strip()
    if not website.startswith(("https://", "http://")):
        raise HTTPException(422, "University website must start with https:// or http://")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password), role="university")
    db.add(user); db.flush()
    logo = "".join(part[0] for part in name.split()[:2]).upper() or "UN"
    university = University(
        name=name, location=payload.location.strip(), website=website,
        description=payload.description.strip(), owner_user_id=user.id,
        is_verified=False, is_active=False, logo_text=logo[:8])
    db.add(university); db.flush()
    refresh_token = issue_refresh_token(db, user)
    db.commit(); db.refresh(user); db.refresh(university)
    return {
        "access_token": create_token(user.id), "refresh_token": refresh_token,
        "token_type": TOKEN_TYPE_BEARER, "user": user_dict(user),
        "university": university_dict(university), "university_status": "pending_review",
    }


@app.get("/api/v1/universities")
def list_universities(q: str = "", limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(University).where(University.is_verified.is_(True), University.is_active.is_(True)).order_by(University.name.asc())
    if q.strip():
        stmt = stmt.where(University.name.ilike(f"%{q.strip()}%") | University.location.ilike(f"%{q.strip()}%"))
    return [university_dict(row) for row in db.scalars(stmt.offset(offset).limit(limit)).all()]


@app.get("/api/v1/universities/{university_id}")
def university_public_detail(university_id: str, db: Session = Depends(get_db)):
    university = db.get(University, university_id)
    if not university or not university.is_verified or not university.is_active:
        raise HTTPException(404, "University not found")
    return university_dict(university)


@app.get("/api/v1/admin/universities")
def admin_universities(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(University).order_by(University.created_at.desc())).all()
    return [_admin_university_dict(row, db) for row in rows]


@app.post("/api/v1/admin/universities", status_code=201)
def admin_create_university(payload: AdminUniversityCreateIn, user: User = Depends(admin_user),
                            db: Session = Depends(get_db)):
    email = payload.owner_email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    name = payload.name.strip()
    if db.scalar(select(University).where(func.lower(University.name) == name.lower())):
        raise HTTPException(409, "University already exists")
    website = payload.website.strip()
    if not website.startswith(("https://", "http://")):
        raise HTTPException(422, "University website must start with https:// or http://")
    owner = User(email=email, full_name=payload.owner_full_name.strip(),
                 password_hash=hash_password(payload.owner_password), role="university")
    db.add(owner); db.flush()
    logo = "".join(part[0] for part in name.split()[:2]).upper() or "UN"
    approved = bool(payload.approved)
    university = University(
        name=name, location=payload.location.strip(), website=website,
        description=payload.description.strip(), owner_user_id=owner.id,
        is_verified=approved, is_active=approved, logo_text=logo[:8])
    db.add(university); db.flush()
    record_admin_action(db, user, "university.created", "university", university.id,
                        {"name": university.name, "approved": approved, "owner_email": email})
    db.commit(); db.refresh(university)
    return _admin_university_dict(university, db)


@app.patch("/api/v1/admin/universities/{university_id}/verification")
def admin_verify_university(university_id: str, payload: AdminUniversityVerificationIn,
                            user: User = Depends(admin_user), db: Session = Depends(get_db)):
    university = db.get(University, university_id)
    if not university:
        raise HTTPException(404, "University not found")
    approved = bool(payload.approved)
    university.is_verified = approved
    university.is_active = approved
    reason = payload.reason.strip()
    record_admin_action(db, user, "university.verification_changed", "university", university.id,
                        {"approved": approved, "reason": reason[:500]})
    db.commit(); db.refresh(university)
    return _admin_university_dict(university, db)


# --- Phase 11: university dashboard and scoped management ---

@app.get("/api/v1/university/dashboard")
def university_dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db)
    return {
        "university": university_dict(university),
        "metrics": {
            "verified_students": db.scalar(select(func.count(UniversityStudentVerification.id)).where(
                UniversityStudentVerification.university_id == university.id,
                UniversityStudentVerification.status == "verified")) or 0,
            "pending_verifications": db.scalar(select(func.count(UniversityStudentVerification.id)).where(
                UniversityStudentVerification.university_id == university.id,
                UniversityStudentVerification.status == "pending")) or 0,
            "career_services": db.scalar(select(func.count(UniversityCareerService.id)).where(
                UniversityCareerService.university_id == university.id)) or 0,
            "published_services": db.scalar(select(func.count(UniversityCareerService.id)).where(
                UniversityCareerService.university_id == university.id,
                UniversityCareerService.is_published.is_(True))) or 0,
            "campus_listings": db.scalar(select(func.count(Internship.id)).where(
                Internship.university_id == university.id)) or 0,
            "open_campus_listings": db.scalar(select(func.count(Internship.id)).where(
                Internship.university_id == university.id,
                Internship.status == "open")) or 0,
            "pending_campus_listings": db.scalar(select(func.count(Internship.id)).where(
                Internship.university_id == university.id,
                Internship.verification_status == "pending")) or 0,
            "programs": db.scalar(select(func.count(CampusProgram.id)).where(
                CampusProgram.university_id == university.id)) or 0,
            "published_programs": db.scalar(select(func.count(CampusProgram.id)).where(
                CampusProgram.university_id == university.id,
                CampusProgram.status == "published")) or 0,
        },
        "pending_verifications": [
            _verification_dict(row, db) for row in db.scalars(select(UniversityStudentVerification).where(
                UniversityStudentVerification.university_id == university.id,
                UniversityStudentVerification.status == "pending").order_by(
                UniversityStudentVerification.created_at.asc()).limit(10)).all()
        ],
    }


@app.get("/api/v1/university/verifications")
def university_verifications(status: str = Query("", pattern="^(|pending|verified|rejected)$"),
                             user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    stmt = select(UniversityStudentVerification).where(UniversityStudentVerification.university_id == university.id)
    if status:
        stmt = stmt.where(UniversityStudentVerification.status == status)
    rows = db.scalars(stmt.order_by(UniversityStudentVerification.updated_at.desc())).all()
    return [_verification_dict(row, db) for row in rows]


@app.patch("/api/v1/university/verifications/{verification_id}")
def university_decide_verification(verification_id: str, payload: UniversityVerificationDecisionIn,
                                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    row = db.get(UniversityStudentVerification, verification_id)
    if not row or row.university_id != university.id:
        raise HTTPException(404, "Verification request not found")
    previous = row.status
    if payload.status == "verified":
        other = db.scalar(select(UniversityStudentVerification).where(
            UniversityStudentVerification.student_user_id == row.student_user_id,
            UniversityStudentVerification.status == "verified",
            UniversityStudentVerification.id != row.id))
        if other:
            raise HTTPException(409, "Student is already verified with another university")
    now = datetime.now(timezone.utc)
    row.status = payload.status
    row.review_reason = payload.reason.strip()
    row.reviewed_by_user_id = user.id
    row.reviewed_at = now
    row.updated_at = now
    student = db.get(User, row.student_user_id)
    if payload.status == "verified" and student:
        if not student.profile:
            student.profile = StudentProfile(user_id=student.id)
        student.profile.university = university.name
        if previous != "verified":
            notify_service.notify(
                db, student, type="university_verification_approved",
                subject=f"University verification approved: {university.name}",
                body=(f"Hello {student.full_name},\n\nYour student affiliation with {university.name} has been verified."
                      + (f" Reviewer note: {row.review_reason}" if row.review_reason else "")
                      + "\n\nCampus listings, career services and programs are now available in InternIQ BD.\n"),
                category="verification", action_url="/campus")
    elif payload.status == "rejected" and student and previous != "rejected":
        notify_service.notify(
            db, student, type="university_verification_rejected",
            subject=f"University verification update: {university.name}",
            body=(f"Hello {student.full_name},\n\nYour student verification request for {university.name} was rejected."
                  + (f" Reason: {row.review_reason}" if row.review_reason else "")
                  + "\n\nYou can update your details and submit a new request.\n"),
            category="verification", action_url="/campus")
    db.commit(); db.refresh(row)
    return _verification_dict(row, db)


@app.get("/api/v1/university/career-services")
def university_career_services(user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    rows = db.scalars(select(UniversityCareerService).where(
        UniversityCareerService.university_id == university.id).order_by(
        UniversityCareerService.created_at.desc())).all()
    return [_career_service_dict(row, db) for row in rows]


@app.post("/api/v1/university/career-services", status_code=201)
def university_create_career_service(payload: UniversityCareerServiceIn,
                                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    scheduled = _parse_optional_datetime(payload.scheduled_at, "scheduled_at")
    row = UniversityCareerService(
        university_id=university.id, created_by_user_id=user.id,
        title=payload.title.strip(), service_type=payload.service_type,
        description=payload.description.strip(), url=_validate_service_url(payload.url),
        location=payload.location.strip(), scheduled_at=scheduled,
        is_published=payload.is_published)
    db.add(row); db.commit(); db.refresh(row)
    return _career_service_dict(row, db)


@app.patch("/api/v1/university/career-services/{service_id}")
def university_update_career_service(service_id: str, payload: UniversityCareerServiceUpdateIn,
                                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    row = db.get(UniversityCareerService, service_id)
    if not row or row.university_id != university.id:
        raise HTTPException(404, "Career service not found")
    changes = payload.model_dump(exclude_unset=True)
    for required_field in ("title", "service_type", "description", "is_published"):
        if required_field in changes and changes[required_field] is None:
            raise HTTPException(422, f"{required_field} cannot be null")
    if "title" in changes:
        changes["title"] = str(changes["title"]).strip()
    if "description" in changes:
        changes["description"] = str(changes["description"]).strip()
    if "url" in changes:
        changes["url"] = _validate_service_url(changes["url"] or "")
    if "location" in changes:
        changes["location"] = str(changes["location"] or "").strip()
    if "scheduled_at" in changes:
        changes["scheduled_at"] = _parse_optional_datetime(changes["scheduled_at"], "scheduled_at")
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(row)
    return _career_service_dict(row, db)


@app.delete("/api/v1/university/career-services/{service_id}")
def university_delete_career_service(service_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    row = db.get(UniversityCareerService, service_id)
    if not row or row.university_id != university.id:
        raise HTTPException(404, "Career service not found")
    db.delete(row); db.commit()
    return {"deleted": True, "id": service_id}


@app.get("/api/v1/university/listings")
def university_listings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    rows = db.scalars(select(Internship).where(
        Internship.university_id == university.id,
        Internship.visibility == "university_only").order_by(Internship.created_at.desc())).all()
    return [internship_dict(row) for row in rows]


@app.post("/api/v1/university/listings", status_code=201)
def university_create_listing(payload: UniversityListingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    company = db.get(Company, payload.company_id)
    if not company or not company.is_active:
        raise HTTPException(404, "Company not found")
    if not company.is_verified:
        raise HTTPException(400, "Company must be verified before campus listings can reference it")
    values = payload.model_dump(exclude={"company_id"})
    values["expires_at"] = parse_expiry(values.pop("expires_at", None))
    values["skills"] = _clean_skills(payload.skills)
    values["title"] = payload.title.strip(); values["category"] = payload.category.strip()
    listing = Internship(
        company_id=company.id, university_id=university.id, visibility="university_only",
        **values, verification_status="pending", status="open",
        source_name="University campus portal")
    db.add(listing); db.commit(); db.refresh(listing)
    return internship_dict(listing)


@app.patch("/api/v1/university/listings/{listing_id}")
def university_update_listing(listing_id: str, payload: UniversityListingUpdateIn,
                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    listing = db.get(Internship, listing_id)
    if not listing or listing.university_id != university.id or listing.visibility != "university_only":
        raise HTTPException(404, "Campus listing not found")
    changes = payload.model_dump(exclude_unset=True)
    non_nullable = ("title", "category", "location", "work_mode", "stipend", "duration", "deadline", "description", "source_url")
    for field in non_nullable:
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "expires_at" in changes:
        changes["expires_at"] = parse_expiry(changes["expires_at"])
    if "skills" in changes:
        if changes["skills"] is None:
            raise HTTPException(422, "skills cannot be null")
        changes["skills"] = _clean_skills(changes["skills"])
    for field in ("title", "category", "location", "work_mode", "stipend", "duration", "deadline", "description", "source_url"):
        if field in changes:
            changes[field] = str(changes[field]).strip()
    content_changed = bool(set(changes) - {"status"})
    for key, value in changes.items():
        setattr(listing, key, value)
    if content_changed:
        listing.verification_status = "pending"
        listing.reviewed_by_user_id = None
        listing.reviewed_at = None
        listing.moderation_reason = ""
    db.commit(); db.refresh(listing)
    return internship_dict(listing)


@app.get("/api/v1/university/programs")
def university_programs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    rows = db.scalars(select(CampusProgram).where(
        CampusProgram.university_id == university.id).order_by(CampusProgram.starts_at.desc())).all()
    return [_program_dict(row, db) for row in rows]


@app.post("/api/v1/university/programs", status_code=201)
def university_create_program(payload: CampusProgramIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    starts_at = _parse_optional_datetime(payload.starts_at, "starts_at", required=True)
    ends_at = _parse_optional_datetime(payload.ends_at, "ends_at")
    if starts_at is None:
        raise HTTPException(422, "starts_at is required")
    if ends_at and ends_at <= starts_at:
        raise HTTPException(400, "ends_at must be after starts_at")
    company = _program_company(payload.company_id, db)
    row = CampusProgram(
        university_id=university.id, created_by_user_id=user.id,
        company_id=company.id if company else None, title=payload.title.strip(),
        description=payload.description.strip(), program_type=payload.program_type,
        starts_at=starts_at, ends_at=ends_at, location=payload.location.strip(),
        mode=payload.mode.strip(), capacity=payload.capacity,
        skills=_clean_skills(payload.skills), status=payload.status)
    db.add(row); db.commit(); db.refresh(row)
    return _program_dict(row, db)


@app.patch("/api/v1/university/programs/{program_id}")
def university_update_program(program_id: str, payload: CampusProgramUpdateIn,
                              user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    program = db.get(CampusProgram, program_id)
    if not program or program.university_id != university.id:
        raise HTTPException(404, "Campus program not found")
    changes = payload.model_dump(exclude_unset=True)
    non_nullable = ("title", "description", "program_type", "mode", "status")
    for field in non_nullable:
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "starts_at" in changes:
        if changes["starts_at"] is None or str(changes["starts_at"]).strip() == "":
            raise HTTPException(422, "starts_at cannot be null")
        changes["starts_at"] = _parse_optional_datetime(changes["starts_at"], "starts_at", required=True)
    if "ends_at" in changes:
        changes["ends_at"] = _parse_optional_datetime(changes["ends_at"], "ends_at")
    new_start = changes.get("starts_at", program.starts_at)
    new_end = changes.get("ends_at", program.ends_at)
    if new_start and new_end and ensure_utc(new_end) <= ensure_utc(new_start):
        raise HTTPException(400, "ends_at must be after starts_at")
    if "company_id" in changes:
        company = _program_company(changes["company_id"], db)
        changes["company_id"] = company.id if company else None
    if "skills" in changes:
        if changes["skills"] is None:
            raise HTTPException(422, "skills cannot be null")
        changes["skills"] = _clean_skills(changes["skills"])
    for field in ("title", "description", "location", "mode"):
        if field in changes and changes[field] is not None:
            changes[field] = str(changes[field]).strip()
    if "location" in changes and changes["location"] is None:
        changes["location"] = ""
    for key, value in changes.items():
        setattr(program, key, value)
    program.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(program)
    return _program_dict(program, db)


@app.get("/api/v1/university/programs/{program_id}/registrations")
def university_program_registrations(program_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    university = university_account(user, db, require_verified=True)
    program = db.get(CampusProgram, program_id)
    if not program or program.university_id != university.id:
        raise HTTPException(404, "Campus program not found")
    rows = db.scalars(select(CampusProgramRegistration).where(
        CampusProgramRegistration.program_id == program.id).order_by(
        CampusProgramRegistration.created_at.desc())).all()
    return [_program_registration_dict(row, db) for row in rows]


# --- Phase 11: student verification and campus experience ---

@app.get("/api/v1/students/me/university-verification")
def my_university_verifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _student_account(user)
    rows = db.scalars(select(UniversityStudentVerification).where(
        UniversityStudentVerification.student_user_id == user.id).order_by(
        UniversityStudentVerification.updated_at.desc())).all()
    return [_verification_dict(row, db) for row in rows]


@app.post("/api/v1/students/me/university-verification", status_code=201)
def submit_university_verification(payload: StudentUniversityVerificationIn, response: Response,
                                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    _student_account(user)
    university = db.get(University, payload.university_id)
    if not university:
        raise HTTPException(404, "University not found")
    if not university.is_verified or not university.is_active:
        raise HTTPException(400, "University is not approved for student verification")
    rows = db.scalars(select(UniversityStudentVerification).where(
        UniversityStudentVerification.student_user_id == user.id)).all()
    same = next((row for row in rows if row.university_id == university.id), None)
    if any(row.status == "verified" and row.university_id != university.id for row in rows):
        raise HTTPException(409, "You are already verified with another university")
    if any(row.status == "pending" and row.university_id != university.id for row in rows):
        raise HTTPException(409, "You already have a pending verification request with another university")
    if same:
        if same.status == "verified":
            raise HTTPException(409, "You are already verified with this university")
        if same.status == "pending":
            raise HTTPException(409, "Your verification request is already pending")
        now = datetime.now(timezone.utc)
        same.student_identifier = payload.student_identifier.strip()
        same.department = payload.department.strip()
        same.graduation_year = payload.graduation_year
        same.note = payload.note.strip()
        same.status = "pending"
        same.review_reason = ""
        same.reviewed_by_user_id = None
        same.reviewed_at = None
        same.updated_at = now
        record = same
        response.status_code = 200
    else:
        record = UniversityStudentVerification(
            university_id=university.id, student_user_id=user.id,
            student_identifier=payload.student_identifier.strip(),
            department=payload.department.strip(), graduation_year=payload.graduation_year,
            note=payload.note.strip(), status="pending")
        db.add(record)
    db.flush()
    owner = db.get(User, university.owner_user_id) if university.owner_user_id else None
    notify_service.notify(
        db, owner, type="university_verification_requested",
        subject=f"New student verification request: {user.full_name}",
        body=(f"Hello,\n\n{user.full_name} ({user.email}) requested student verification at {university.name} "
              f"with student identifier {record.student_identifier}.\n\n"
              "Review the request in the university portal.\n"),
        category="verification", action_url="/university")
    db.commit(); db.refresh(record)
    return _verification_dict(record, db)


@app.get("/api/v1/campus/overview")
def campus_overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _student_account(user)
    rows = db.scalars(select(UniversityStudentVerification).where(
        UniversityStudentVerification.student_user_id == user.id).order_by(
        UniversityStudentVerification.updated_at.desc())).all()
    verified_row, university = _verified_affiliation(user, db)
    current = verified_row or (rows[0] if rows else None)
    services: list[dict] = []
    listings: list[dict] = []
    programs: list[dict] = []
    if verified_row and university:
        service_rows = db.scalars(select(UniversityCareerService).where(
            UniversityCareerService.university_id == university.id,
            UniversityCareerService.is_published.is_(True)).order_by(
            UniversityCareerService.created_at.desc())).all()
        services = [_career_service_dict(row, db) for row in service_rows]
        listings = [internship_dict(row) for row in db.scalars(_campus_listing_query(university.id)).all()]
        program_rows = db.scalars(select(CampusProgram).where(
            CampusProgram.university_id == university.id,
            CampusProgram.status == "published").order_by(CampusProgram.starts_at.asc())).all()
        programs = [_program_dict(row, db, user_id=user.id) for row in program_rows]
    return {
        "is_verified": bool(verified_row),
        "verification": _verification_dict(current, db) if current else None,
        "verified_university": university_dict(university) if university else None,
        "career_services": services, "listings": listings, "programs": programs,
        "disclaimer": "University affiliation is verified by the university career services office. Campus listings, career services and programs are visible only to verified students.",
    }


@app.get("/api/v1/campus/internships")
def campus_internships(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    _verification, university = _require_verified_student(user, db)
    stmt = _campus_listing_query(university.id)
    if q.strip():
        stmt = stmt.where(Internship.title.ilike(f"%{q.strip()}%") | Company.name.ilike(f"%{q.strip()}%") | Internship.description.ilike(f"%{q.strip()}%"))
    return [internship_dict(row) for row in db.scalars(stmt).all()]


@app.get("/api/v1/campus/internships/{listing_id}")
def campus_internship_detail(listing_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _verification, university = _require_verified_student(user, db)
    listing = db.scalar(_campus_listing_query(university.id).where(Internship.id == listing_id))
    if not listing:
        raise HTTPException(404, "Campus listing not found")
    return internship_dict(listing)


@app.get("/api/v1/campus/career-services")
def campus_career_services(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _verification, university = _require_verified_student(user, db)
    rows = db.scalars(select(UniversityCareerService).where(
        UniversityCareerService.university_id == university.id,
        UniversityCareerService.is_published.is_(True)).order_by(
        UniversityCareerService.created_at.desc())).all()
    return [_career_service_dict(row, db) for row in rows]


@app.get("/api/v1/campus/programs")
def campus_programs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _verification, university = _require_verified_student(user, db)
    rows = db.scalars(select(CampusProgram).where(
        CampusProgram.university_id == university.id,
        CampusProgram.status == "published").order_by(CampusProgram.starts_at.asc())).all()
    return [_program_dict(row, db, user_id=user.id) for row in rows]


@app.post("/api/v1/campus/programs/{program_id}/register", status_code=201)
def campus_program_register(program_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    verified_row, university = _require_verified_student(user, db)
    program = db.get(CampusProgram, program_id)
    if not program or program.university_id != university.id:
        raise HTTPException(404, "Campus program not found")
    if program.status != "published":
        raise HTTPException(409, "Campus program is not open for registration")
    if program.ends_at and ensure_utc(program.ends_at) <= datetime.now(timezone.utc):
        raise HTTPException(409, "Campus program has ended")
    existing = db.scalar(select(CampusProgramRegistration).where(
        CampusProgramRegistration.program_id == program.id,
        CampusProgramRegistration.user_id == user.id))
    if existing and existing.status == "registered":
        raise HTTPException(409, "You are already registered for this program")
    active_count = db.scalar(select(func.count(CampusProgramRegistration.id)).where(
        CampusProgramRegistration.program_id == program.id,
        CampusProgramRegistration.status == "registered")) or 0
    if program.capacity is not None and active_count >= program.capacity:
        raise HTTPException(409, "Campus program is full")
    now = datetime.now(timezone.utc)
    if existing:
        existing.status = "registered"
        existing.updated_at = now
        registration = existing
    else:
        registration = CampusProgramRegistration(program_id=program.id, user_id=user.id, status="registered")
        db.add(registration)
    db.flush()
    owner = db.get(User, university.owner_user_id) if university.owner_user_id else None
    notify_service.notify(
        db, owner, type="campus_program_registration",
        subject=f"New program registration: {program.title} ({user.full_name})",
        body=(f"Hello,\n\n{user.full_name} ({user.email}) registered for {program.title} "
              f"({program.program_type}) at {university.name}.\n"),
        category="campus", action_url="/university")
    db.commit(); db.refresh(registration)
    return _program_registration_dict(registration, db)


@app.delete("/api/v1/campus/programs/{program_id}/register")
def campus_program_cancel(program_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_verified_student(user, db)
    registration = db.scalar(select(CampusProgramRegistration).where(
        CampusProgramRegistration.program_id == program_id,
        CampusProgramRegistration.user_id == user.id))
    if not registration or registration.status != "registered":
        raise HTTPException(404, "No active program registration found")
    registration.status = "cancelled"
    registration.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"cancelled": True, "program_id": program_id, "registration_id": registration.id}


# ============================ Phase 13: Coding Practice Lab ============================

CODING_RUN_LIMITER = RateLimiter(
    limit=int(os.getenv("RATE_LIMIT_CODING_RUN_PER_MINUTE", "30")), window_seconds=60)
CODING_SUBMIT_LIMITER = RateLimiter(
    limit=int(os.getenv("RATE_LIMIT_CODING_SUBMIT_PER_MINUTE", "15")), window_seconds=60)


def _check_coding_rate(limiter: RateLimiter, user: User, action: str) -> None:
    allowed, retry_after = limiter.is_allowed(f"coding:{action}:{user.id}")
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": f"Too many coding {action} requests. Try again shortly.",
                "retry_after_seconds": retry_after,
            },
            headers={"Retry-After": str(retry_after)},
        )


def _raise_coding_runner_capacity(status: str, result: dict) -> None:
    """Surface runner saturation/capacity failures instead of hiding them as results."""
    if status not in {"runner_busy", "runner_unavailable"}:
        return
    code = "CODE_RUNNER_BUSY" if status == "runner_busy" else "CODE_RUNNER_UNAVAILABLE"
    raise HTTPException(
        status_code=429 if status == "runner_busy" else 503,
        detail={"code": code, "message": result.get("detail") or "Code runner is unavailable"},
    )


def _run_coding_tests(
    language: str, code: str, function_name: str, signature: dict,
    test_cases: list, *, include_actual: bool,
) -> dict:
    """Dispatch server execution for Python, Java and C++ practice submissions."""
    if language == "python":
        return run_python_tests(code, function_name, test_cases, include_actual=include_actual)
    if language == "java":
        return run_java_tests(
            code, function_name, signature, test_cases, include_actual=include_actual)
    if language == "cpp":
        return run_cpp_tests(
            code, function_name, signature, test_cases, include_actual=include_actual)
    raise HTTPException(400, "Unsupported server execution language")


def _coding_solved_ids(db: Session, user_id: str) -> set[str]:
    known = catalog_by_id()
    rows = db.scalars(select(CodingLabSubmission.problem_id).where(
        CodingLabSubmission.user_id == user_id,
        CodingLabSubmission.status == "accepted").distinct()).all()
    return {problem_id for problem_id in rows if problem_id in known}


def _coding_submission_summary(submission: CodingLabSubmission) -> dict:
    problem = get_problem(submission.problem_id)
    return {
        "id": submission.id,
        "problem_id": submission.problem_id,
        "problem_title": problem["title"] if problem else submission.problem_id,
        "problem_number": problem["number"] if problem else None,
        "topic": problem["topic"] if problem else "",
        "difficulty": problem["difficulty"] if problem else "",
        "language": submission.language,
        "status": submission.status,
        "passed": submission.passed,
        "total": submission.total,
        "runtime_ms": submission.runtime_ms,
        "error_category": submission.error_category,
        "created_at": _iso(submission.created_at),
    }


def _coding_problem_stats(db: Session, user_id: str, problem_ids: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    if not problem_ids:
        return {}, {}
    counts = dict(db.execute(select(
        CodingLabSubmission.problem_id, func.count(CodingLabSubmission.id),
    ).where(
        CodingLabSubmission.user_id == user_id,
        CodingLabSubmission.problem_id.in_(problem_ids),
    ).group_by(CodingLabSubmission.problem_id)).all())
    accepted = dict(db.execute(select(
        CodingLabSubmission.problem_id, func.count(CodingLabSubmission.id),
    ).where(
        CodingLabSubmission.user_id == user_id,
        CodingLabSubmission.problem_id.in_(problem_ids),
        CodingLabSubmission.status == "accepted",
    ).group_by(CodingLabSubmission.problem_id)).all())
    return counts, accepted


def _coding_progress_payload(db: Session, user: User, solved_ids: set[str]) -> dict:
    total = len(catalog())
    by_topic = []
    for topic in coding_topics():
        rows = [row for row in catalog() if row["topic"] == topic]
        solved = sum(1 for row in rows if row["id"] in solved_ids)
        by_topic.append({"topic": topic, "total": len(rows), "solved": solved})
    by_difficulty = []
    for level in DIFFICULTY_ORDER:
        rows = [row for row in catalog() if row["difficulty"] == level]
        solved = sum(1 for row in rows if row["id"] in solved_ids)
        by_difficulty.append({"difficulty": level, "total": len(rows), "solved": solved})
    attempts_total = db.scalar(select(func.count(CodingLabSubmission.id)).where(
        CodingLabSubmission.user_id == user.id)) or 0
    accepted_total = db.scalar(select(func.count(CodingLabSubmission.id)).where(
        CodingLabSubmission.user_id == user.id,
        CodingLabSubmission.status == "accepted")) or 0
    plan_code = _user_plan_code(user)
    limit = int(PLANS.get(plan_code, PLANS["free"])["entitlements"].get(
        "coding_submissions_per_month", 0) or 0)
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    usage = db.scalar(select(UsageRecord).where(
        UsageRecord.user_id == user.id,
        UsageRecord.feature == "coding_submission",
        UsageRecord.period_key == period))
    used = usage.count if usage else 0
    recent = db.scalars(select(CodingLabSubmission).where(
        CodingLabSubmission.user_id == user.id,
    ).order_by(CodingLabSubmission.created_at.desc(), CodingLabSubmission.id.desc()).limit(5)).all()
    return {
        "total_problems": total,
        "solved_count": len(solved_ids),
        "solved_ids": sorted(solved_ids, key=lambda pid: catalog_by_id()[pid]["number"]),
        "attempts_total": int(attempts_total),
        "accepted_submissions": int(accepted_total),
        "by_topic": by_topic,
        "by_difficulty": by_difficulty,
        "monthly_submissions": {
            "plan_code": plan_code, "limit": limit, "used": used,
            "remaining": max(0, limit - used),
        },
        "recent_submissions": [_coding_submission_summary(row) for row in recent],
    }


@app.get("/api/v1/coding-lab/problems")
def coding_lab_problems(
    search: str = Query(default="", max_length=120),
    topic: str = Query(default="", max_length=60),
    difficulty: str = Query(default="", max_length=20),
    status: str = Query(default="", max_length=20),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=25, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    status_key = status.strip().lower()
    if status_key not in {"", "solved", "unsolved"}:
        raise HTTPException(400, "status must be solved or unsolved")
    difficulty_key = difficulty.strip()
    if difficulty_key and difficulty_key.lower() not in {level.lower() for level in DIFFICULTY_ORDER}:
        raise HTTPException(400, "difficulty must be Easy, Medium or Hard")
    solved_ids = _coding_solved_ids(db, user.id)
    filtered = filter_problems(
        search=search, topic=topic, difficulty=difficulty_key,
        status=status_key, solved_ids=solved_ids)
    total = len(filtered)
    pages = max(1, (total + page_size - 1) // page_size)
    start = (page - 1) * page_size
    page_rows = filtered[start:start + page_size]
    ids = [row["id"] for row in page_rows]
    counts, accepted = _coding_problem_stats(db, user.id, ids)
    items = [
        problem_summary(
            row,
            solved=row["id"] in solved_ids,
            attempts=counts.get(row["id"], 0),
            accepted=accepted.get(row["id"], 0),
        )
        for row in page_rows
    ]
    return {
        "items": items,
        "meta": {
            "total": total, "page": page, "page_size": page_size, "pages": pages,
            "total_problems": len(catalog()),
            "solved_count": len(solved_ids),
            "topics": list(coding_topics()),
            "difficulties": list(DIFFICULTY_ORDER),
        },
    }


@app.get("/api/v1/coding-lab/problems/{problem_id}")
def coding_lab_problem_detail(
    problem_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = get_problem(problem_id)
    if not row:
        raise HTTPException(404, "Coding problem not found")
    counts, accepted = _coding_problem_stats(db, user.id, [problem_id])
    last_status = db.scalar(select(CodingLabSubmission.status).where(
        CodingLabSubmission.user_id == user.id,
        CodingLabSubmission.problem_id == problem_id,
    ).order_by(CodingLabSubmission.created_at.desc(), CodingLabSubmission.id.desc()).limit(1))
    return problem_detail(
        row,
        solved=problem_id in _coding_solved_ids(db, user.id),
        attempts=counts.get(problem_id, 0),
        accepted=accepted.get(problem_id, 0),
        last_status=last_status,
    )


@app.get("/api/v1/coding-lab/problems/{problem_id}/hints/{index}")
def coding_lab_hint(
    problem_id: str, index: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = get_problem(problem_id)
    if not row:
        raise HTTPException(404, "Coding problem not found")
    if index < 0:
        raise HTTPException(400, "Hint index must be non-negative")
    hint = hint_at(row, index)
    if hint is None:
        raise HTTPException(404, "Hint not found")
    return {
        "problem_id": problem_id, "index": index,
        "total": len(row.get("hints") or []), "hint": hint,
    }


@app.post("/api/v1/coding-lab/problems/{problem_id}/run")
def coding_lab_run(
    problem_id: str,
    payload: CodingLabCodeIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = get_problem(problem_id)
    if not row:
        raise HTTPException(404, "Coding problem not found")
    if payload.language == "javascript":
        raise HTTPException(400, "JavaScript practice runs locally in your browser; the server runner supports Python, Java and C++")
    _check_coding_rate(CODING_RUN_LIMITER, user, "run")
    examples = list(row.get("examples") or [])[:2]
    result = _run_coding_tests(
        payload.language, payload.code, row["function_name"], row.get("signature") or {},
        examples, include_actual=True)
    status = runner_status(result)
    _raise_coding_runner_capacity(status, result)
    raw_results = result.get("results") if result.get("ok") else []
    outcomes = []
    if result.get("ok"):
        for position, case in enumerate(examples):
            item = raw_results[position] if position < len(raw_results) and isinstance(raw_results[position], dict) else {}
            outcomes.append({
                "index": position,
                "args": case.get("args", []),
                "expected": case.get("expected"),
                "actual": item.get("actual"),
                "passed": bool(item.get("passed")),
                "error": str(item.get("error"))[:60] if item.get("error") else None,
            })
    return {
        "problem_id": problem_id, "language": payload.language,
        "enabled": bool(result.get("enabled")),
        "evaluated": bool(result.get("enabled") and result.get("ok")),
        "status": status,
        "passed": int(result.get("passed") or 0),
        "total": int(result.get("total") or len(examples)),
        "runtime_ms": int(result.get("runtime_ms") or 0),
        "error": result.get("error"),
        "detail": result.get("detail") or "",
        "outcomes": outcomes,
    }


@app.post("/api/v1/coding-lab/problems/{problem_id}/submit")
def coding_lab_submit(
    problem_id: str,
    payload: CodingLabCodeIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    row = get_problem(problem_id)
    if not row:
        raise HTTPException(404, "Coding problem not found")
    if payload.language == "javascript":
        raise HTTPException(400, "JavaScript practice runs locally in your browser; the server runner supports Python, Java and C++")
    _check_coding_rate(CODING_SUBMIT_LIMITER, user, "submit")
    tests = list(row.get("tests") or [])
    if not code_execution_enabled():
        detail = (
            "Code execution is disabled on this server; Python can still be practiced in the browser fallback."
            if payload.language == "python"
            else "Code execution is disabled on this server; this language requires the server runner."
        )
        return {
            "problem_id": problem_id, "language": payload.language,
            "enabled": False, "evaluated": False,
            "status": "runner_disabled",
            "passed": 0, "total": len(tests), "runtime_ms": 0,
            "error": "runner_disabled",
            "detail": detail,
            "results": [], "submission": None,
            "solved": problem_id in _coding_solved_ids(db, user.id),
        }
    check_entitlement(user, "coding_submission", db)
    result = _run_coding_tests(
        payload.language, payload.code, row["function_name"], row.get("signature") or {},
        tests, include_actual=False)
    status = runner_status(result)
    _raise_coding_runner_capacity(status, result)
    sanitized = sanitized_submission_results(result)
    submission = CodingLabSubmission(
        user_id=user.id, problem_id=problem_id, language=payload.language,
        code=payload.code, status=status,
        passed=int(result.get("passed") or 0),
        total=int(result.get("total") or len(tests)),
        runtime_ms=int(result.get("runtime_ms") or 0),
        error_category=str(result.get("error") or "")[:80],
        result={"results": sanitized, "timed_out": bool(result.get("timed_out"))},
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    solved_ids = _coding_solved_ids(db, user.id)
    return {
        "problem_id": problem_id, "language": payload.language,
        "enabled": True, "evaluated": True,
        "status": status,
        "passed": submission.passed, "total": submission.total,
        "runtime_ms": submission.runtime_ms,
        "error": result.get("error"),
        "detail": result.get("detail") or "",
        "results": sanitized,
        "submission": _coding_submission_summary(submission),
        "solved": problem_id in solved_ids,
        "progress": {
            "solved_count": len(solved_ids),
            "total_problems": len(catalog()),
        },
    }


@app.get("/api/v1/coding-lab/submissions")
def coding_lab_submissions(
    problem_id: str = Query(default="", max_length=120),
    status: str = Query(default="", max_length=30),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    filters = [CodingLabSubmission.user_id == user.id]
    if problem_id.strip():
        filters.append(CodingLabSubmission.problem_id == problem_id.strip())
    if status.strip():
        if status.strip() not in {"accepted", "wrong_answer", "runtime_error", "time_limit_exceeded", "invalid_submission"}:
            raise HTTPException(400, "Invalid submission status filter")
        filters.append(CodingLabSubmission.status == status.strip())
    total = db.scalar(select(func.count(CodingLabSubmission.id)).where(*filters)) or 0
    pages = max(1, (total + page_size - 1) // page_size)
    rows = db.scalars(select(CodingLabSubmission).where(*filters).order_by(
        CodingLabSubmission.created_at.desc(), CodingLabSubmission.id.desc(),
    ).limit(page_size).offset((page - 1) * page_size)).all()
    return {
        "items": [_coding_submission_summary(row) for row in rows],
        "page": page, "page_size": page_size, "total": total, "pages": pages,
    }


@app.get("/api/v1/coding-lab/submissions/{submission_id}")
def coding_lab_submission_detail(
    submission_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    submission = db.get(CodingLabSubmission, submission_id)
    if not submission or submission.user_id != user.id:
        raise HTTPException(404, "Submission not found")
    data = _coding_submission_summary(submission)
    data["code"] = submission.code
    result = submission.result if isinstance(submission.result, dict) else {}
    data["results"] = list(result.get("results") or [])
    data["timed_out"] = bool(result.get("timed_out"))
    return data


@app.get("/api/v1/coding-lab/progress")
def coding_lab_progress(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return _coding_progress_payload(db, user, _coding_solved_ids(db, user.id))
