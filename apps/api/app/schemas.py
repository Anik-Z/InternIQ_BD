from pydantic import BaseModel, Field
from typing import Optional, Any

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: str
    password: str = Field(min_length=8, max_length=128)
    department: str = ""

class LoginIn(BaseModel):
    email: str
    password: str

class ProfileUpdate(BaseModel):
    university: Optional[str] = None
    department: Optional[str] = None
    graduation_year: Optional[int] = None
    interests: Optional[list[str]] = None
    skills: Optional[list[str]] = None
    full_name: Optional[str] = Field(default=None, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=32)
    alternate_email: Optional[str] = Field(default=None, max_length=255)
    date_of_birth: Optional[str] = Field(default=None, max_length=10)
    gender: Optional[str] = Field(default=None, max_length=30)
    address: Optional[str] = Field(default=None, max_length=500)
    district: Optional[str] = Field(default=None, max_length=100)
    division: Optional[str] = Field(default=None, max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    headline: Optional[str] = Field(default=None, max_length=180)
    bio: Optional[str] = Field(default=None, max_length=5000)
    website: Optional[str] = Field(default=None, max_length=700)
    linkedin: Optional[str] = Field(default=None, max_length=700)
    github: Optional[str] = Field(default=None, max_length=700)
    portfolio: Optional[str] = Field(default=None, max_length=700)
    languages: Optional[list[str]] = Field(default=None, max_length=30)
    education: Optional[list[Any]] = Field(default=None, max_length=30)
    experience: Optional[list[Any]] = Field(default=None, max_length=30)
    projects: Optional[list[Any]] = Field(default=None, max_length=30)
    visibility: Optional[str] = Field(default=None, pattern="^(private|applications_only|public)$")

class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    industry: str = Field(default="Technology", max_length=100)
    website: str = Field(default="", max_length=500)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    description: str = Field(default="", max_length=10000)

class CompanyUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    industry: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=500)
    location: Optional[str] = Field(default=None, max_length=180)
    description: Optional[str] = Field(default=None, max_length=10000)
    is_active: Optional[bool] = None

class InternshipIn(BaseModel):
    company_id: str
    title: str = Field(min_length=3, max_length=220)
    category: str = Field(min_length=2, max_length=80)
    location: str = "Dhaka, Bangladesh"
    work_mode: str = "On-site"
    stipend: str = "Not disclosed"
    duration: str = "Not specified"
    deadline: str = "Not disclosed"
    description: str = ""
    skills: list[str] = []
    source_url: str = ""
    source_name: str = "Company career page"
    expires_at: Optional[str] = None

class InternshipUpdateIn(BaseModel):
    company_id: Optional[str] = None
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    category: Optional[str] = Field(default=None, min_length=2, max_length=80)
    location: Optional[str] = Field(default=None, max_length=180)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    stipend: Optional[str] = Field(default=None, max_length=80)
    duration: Optional[str] = Field(default=None, max_length=80)
    deadline: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, max_length=20000)
    skills: Optional[list[str]] = None
    source_url: Optional[str] = Field(default=None, max_length=700)
    source_name: Optional[str] = Field(default=None, max_length=160)
    expires_at: Optional[str] = None

class ApplicationIn(BaseModel):
    internship_id: str
    status: str = "saved"
    notes: str = ""
    cv_upload_id: Optional[str] = None

class PlanIn(BaseModel):
    internship_id: str
    duration_days: int = Field(default=7, ge=1, le=60)

class InterviewStartIn(BaseModel):
    role_title: str
    interview_type: str = "HR"

class InterviewSubmitIn(BaseModel):
    answers: list[str]


class InternshipSourceIn(BaseModel):
    company_id: str
    name: str = Field(min_length=2, max_length=160)
    feed_url: str = Field(min_length=10, max_length=700)
    category: str = "Technology"
    location: str = "Dhaka, Bangladesh"
    work_mode: str = "Not specified"


class AccountStatusIn(BaseModel):
    is_active: bool

class ListingStatusIn(BaseModel):
    status: str = Field(pattern="^(open|closed|archived)$")

class VerificationIn(BaseModel):
    verification_status: str = Field(pattern="^(verified|rejected|pending)$")
    reason: str = Field(default="", max_length=2000)

class ApplicationUpdateIn(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(saved|preparing|applied|assessment|interview|offered|rejected|withdrawn)$")
    notes: Optional[str] = Field(default=None, max_length=5000)

class SourceUpdateIn(BaseModel):
    is_active: Optional[bool] = None
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)


class SubscriptionAssignIn(BaseModel):
    plan_code: str = Field(pattern="^(free|plus|pro)$")


# --- Phase 8: Email identity ---

class VerifyEmailIn(BaseModel):
    token: str


class ResendVerificationIn(BaseModel):
    email: str


class ForgotPasswordIn(BaseModel):
    email: str


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=128)


# --- Phase 8: Refresh tokens / sessions ---

class RefreshTokenIn(BaseModel):
    refresh_token: str


class RevokeSessionsIn(BaseModel):
    pass


# --- Phase 8: MFA ---

class MfaEnrollIn(BaseModel):
    pass


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class MfaDisableIn(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=6)


# --- Phase 8: Payments ---

class CheckoutIn(BaseModel):
    plan_code: str = Field(pattern="^(free|plus|pro)$")


class CancelSubscriptionIn(BaseModel):
    pass


class ReactivateSubscriptionIn(BaseModel):
    pass


# --- Phase 8: CV ---

class CvSkillGapIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    required_skills: list[str] = []


# --- Phase 8: Learning resources ---

class ResourceIn(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    category: str = Field(default="Technology", max_length=80)
    skill_level: str = Field(default="Beginner", max_length=40)
    access_level: str = Field(default="free", pattern="^(free|plus|pro)$")
    source_url: str = Field(default="", max_length=700)
    description: str = Field(default="", max_length=10000)


class ResourceUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    category: Optional[str] = Field(default=None, max_length=80)
    skill_level: Optional[str] = Field(default=None, max_length=40)
    access_level: Optional[str] = Field(default=None, pattern="^(free|plus|pro)$")
    source_url: Optional[str] = Field(default=None, max_length=700)
    description: Optional[str] = Field(default=None, max_length=10000)
    is_approved: Optional[bool] = None


class ResourceApproveIn(BaseModel):
    is_approved: bool
    reason: str = Field(default="", max_length=2000)

class AIChatIn(BaseModel):
    question: str = Field(min_length=5, max_length=4000)

class CVAnalyzeIn(BaseModel):
    cv_text: str = Field(min_length=80, max_length=16000)
    target_role: str = Field(min_length=2, max_length=180)
    required_skills: list[str] = Field(default_factory=list, max_length=40)

class AIKnowledgeIn(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    content: str = Field(min_length=30, max_length=20000)
    source_url: str = Field(default="", max_length=700)
    category: str = Field(default="career", max_length=80)
    is_approved: bool = False


class RecruiterRegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: str
    password: str = Field(min_length=10, max_length=128)
    company_name: str = Field(min_length=2, max_length=180)
    industry: str = Field(default="Technology", max_length=100)
    website: str = Field(min_length=8, max_length=500)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    description: str = Field(min_length=30, max_length=10000)

class RecruiterListingIn(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    category: str = Field(min_length=2, max_length=80)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    work_mode: str = Field(default="On-site", max_length=40)
    stipend: str = Field(default="Not disclosed", max_length=80)
    duration: str = Field(default="Not specified", max_length=80)
    deadline: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=50, max_length=20000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    source_url: str = Field(default="", max_length=700)
    expires_at: Optional[str] = None

class RecruiterListingUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    category: Optional[str] = Field(default=None, min_length=2, max_length=80)
    location: Optional[str] = Field(default=None, max_length=180)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    stipend: Optional[str] = Field(default=None, max_length=80)
    duration: Optional[str] = Field(default=None, max_length=80)
    deadline: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, min_length=50, max_length=20000)
    skills: Optional[list[str]] = Field(default=None, max_length=40)
    source_url: Optional[str] = Field(default=None, max_length=700)
    expires_at: Optional[str] = None

class RecruiterApplicationStatusIn(BaseModel):
    status: str = Field(pattern="^(assessment|interview|offered|rejected|shortlisted)$")
    notes: str = Field(default="", max_length=2000)


# --- Phase 8: Application intelligence ---

class CvSkillGapInV2(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    required_skills: list[str] = Field(default_factory=list, max_length=40)
    internship_id: Optional[str] = None


class ShortlistIn(BaseModel):
    shortlisted: bool
    notes: str = Field(default="", max_length=2000)


class BulkShortlistIn(BaseModel):
    limit: int = Field(default=5, ge=1, le=50)
    min_score: Optional[int] = Field(default=None, ge=0, le=100)


class InterviewScheduleIn(BaseModel):
    application_id: str
    scheduled_at: str = Field(min_length=10, max_length=60)
    duration_minutes: int = Field(default=30, ge=15, le=240)
    mode: str = Field(default="Online", pattern="^(Online|On-site|Phone)$")
    location: str = Field(default="", max_length=500)
    title: str = Field(default="Interview", min_length=2, max_length=220)
    notes: str = Field(default="", max_length=2000)


class InterviewUpdateIn(BaseModel):
    scheduled_at: Optional[str] = Field(default=None, min_length=10, max_length=60)
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=240)
    mode: Optional[str] = Field(default=None, pattern="^(Online|On-site|Phone)$")
    location: Optional[str] = Field(default=None, max_length=500)
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    notes: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[str] = Field(default=None, pattern="^(completed|cancelled)$")


class InterviewRespondIn(BaseModel):
    response: str = Field(pattern="^(confirmed|declined)$")


class MatchRecomputeIn(BaseModel):
    cv_upload_id: Optional[str] = None


# --- Phase 9: AI Career Development ---

class CareerRoadmapIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    internship_id: Optional[str] = None
    required_skills: list[str] = Field(default_factory=list, max_length=30)
    horizon_weeks: int = Field(default=8, ge=2, le=24)


class CareerRoadmapUpdateIn(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(active|paused|completed)$")
    horizon_weeks: Optional[int] = Field(default=None, ge=2, le=24)


class MilestoneProgressIn(BaseModel):
    done: bool


class CareerSkillGapIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    required_skills: list[str] = Field(default_factory=list, max_length=30)
    internship_id: Optional[str] = None


class StudyPlanIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    roadmap_id: Optional[str] = None
    internship_id: Optional[str] = None
    duration_days: int = Field(default=14, ge=1, le=30)
    daily_minutes: int = Field(default=60, ge=15, le=240)
    focus_skills: list[str] = Field(default_factory=list, max_length=20)


class StudyTaskUpdateIn(BaseModel):
    done: bool


class StudyPlanUpdateIn(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(active|paused|completed)$")


class SkillAssessmentIn(BaseModel):
    target_role: str = Field(min_length=2, max_length=180)
    skill: str = Field(min_length=2, max_length=120)
    difficulty: str = Field(default="intermediate", pattern="^(basic|beginner|intermediate|advanced)$")
    question_count: int = Field(default=4, ge=3, le=8)


class SkillAssessmentSubmitIn(BaseModel):
    answers: list[str] = Field(min_length=1, max_length=8)


class LearningResourceIn(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    category: str = Field(default="Technology", max_length=80)
    skill_level: str = Field(default="Beginner", max_length=40)
    access_level: str = Field(default="free", pattern="^(free|plus|pro)$")
    source_url: str = Field(default="", max_length=700)
    description: str = Field(default="", max_length=10000)
    skills: list[str] = Field(default_factory=list, max_length=30)
    target_roles: list[str] = Field(default_factory=list, max_length=20)


class LearningResourceUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    category: Optional[str] = Field(default=None, max_length=80)
    skill_level: Optional[str] = Field(default=None, max_length=40)
    access_level: Optional[str] = Field(default=None, pattern="^(free|plus|pro)$")
    source_url: Optional[str] = Field(default=None, max_length=700)
    description: Optional[str] = Field(default=None, max_length=10000)
    skills: Optional[list[str]] = Field(default=None, max_length=30)
    target_roles: Optional[list[str]] = Field(default=None, max_length=20)


class LearningResourceApprovalIn(BaseModel):
    is_approved: bool
    reason: str = Field(default="", max_length=2000)


# --- Phase 10: Assessment & Interview Platform ---

class AssessmentQuestionIn(BaseModel):
    question_type: str = Field(pattern="^(mcq|technical|coding)$")
    prompt: str = Field(min_length=8, max_length=6000)
    points: int = Field(default=10, ge=1, le=100)
    options: list[str] = Field(default_factory=list, max_length=8)
    correct_option: Optional[int] = Field(default=None, ge=0, le=7)
    expected_keywords: list[str] = Field(default_factory=list, max_length=20)
    model_answer: str = Field(default="", max_length=4000)
    starter_code: str = Field(default="", max_length=6000)
    language: str = Field(default="python", max_length=20)
    function_name: str = Field(default="", max_length=80)
    test_cases: list[dict[str, Any]] = Field(default_factory=list, max_length=12)


class AssessmentIn(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    description: str = Field(default="", max_length=5000)
    assessment_type: str = Field(default="mixed", pattern="^(mcq|technical|coding|mixed)$")
    difficulty: str = Field(default="intermediate", pattern="^(beginner|intermediate|advanced)$")
    duration_minutes: int = Field(default=30, ge=5, le=240)
    pass_score: int = Field(default=60, ge=0, le=100)
    max_attempts: int = Field(default=1, ge=1, le=5)
    skills: list[str] = Field(default_factory=list, max_length=20)
    internship_id: Optional[str] = None
    questions: list[AssessmentQuestionIn] = Field(min_length=1, max_length=30)


class AssessmentUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    description: Optional[str] = Field(default=None, max_length=5000)
    assessment_type: Optional[str] = Field(default=None, pattern="^(mcq|technical|coding|mixed)$")
    difficulty: Optional[str] = Field(default=None, pattern="^(beginner|intermediate|advanced)$")
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    pass_score: Optional[int] = Field(default=None, ge=0, le=100)
    max_attempts: Optional[int] = Field(default=None, ge=1, le=5)
    skills: Optional[list[str]] = Field(default=None, max_length=20)
    internship_id: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|published|archived)$")
    questions: Optional[list[AssessmentQuestionIn]] = Field(default=None, min_length=1, max_length=30)


class AssessmentAnswerIn(BaseModel):
    question_id: str
    selected_option: Optional[int] = None
    answer: Optional[str] = Field(default=None, max_length=6000)
    code: Optional[str] = Field(default=None, max_length=20000)


class AssessmentSubmitIn(BaseModel):
    answers: list[AssessmentAnswerIn] = Field(min_length=1, max_length=30)


class AIInterviewStartIn(BaseModel):
    role_title: str = Field(min_length=2, max_length=180)
    interview_type: str = Field(default="HR", pattern="^(HR|Behavioral|Business|Technical)$")
    difficulty: str = Field(default="intermediate", pattern="^(beginner|intermediate|advanced)$")
    mode: str = Field(default="text", pattern="^(text|voice)$")
    question_count: int = Field(default=5, ge=3, le=8)
    internship_id: Optional[str] = None


class AIInterviewAnswerIn(BaseModel):
    question_index: int = Field(ge=0, le=20)
    answer: str = Field(min_length=1, max_length=6000)
    input_mode: str = Field(default="text", pattern="^(text|voice)$")
    duration_seconds: Optional[float] = Field(default=None, ge=0, le=3600)


# --- Phase 11: University & Campus Integration ---

class UniversityRegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: str
    password: str = Field(min_length=10, max_length=128)
    university_name: str = Field(min_length=2, max_length=180)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    website: str = Field(min_length=8, max_length=500)
    description: str = Field(min_length=30, max_length=10000)


class AdminUniversityCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    website: str = Field(min_length=8, max_length=500)
    description: str = Field(min_length=30, max_length=10000)
    owner_full_name: str = Field(min_length=2, max_length=160)
    owner_email: str = Field(min_length=3, max_length=255)
    owner_password: str = Field(min_length=10, max_length=128)
    approved: bool = True


class AdminUniversityVerificationIn(BaseModel):
    approved: bool
    reason: str = Field(default="", max_length=2000)


class StudentUniversityVerificationIn(BaseModel):
    university_id: str
    student_identifier: str = Field(min_length=3, max_length=80)
    department: str = Field(default="", max_length=100)
    graduation_year: Optional[int] = Field(default=None, ge=1990, le=2100)
    note: str = Field(default="", max_length=1000)


class UniversityVerificationDecisionIn(BaseModel):
    status: str = Field(pattern="^(verified|rejected)$")
    reason: str = Field(default="", max_length=2000)


class UniversityCareerServiceIn(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    service_type: str = Field(default="resource", pattern="^(workshop|advising|resource|event)$")
    description: str = Field(min_length=10, max_length=10000)
    url: str = Field(default="", max_length=700)
    location: str = Field(default="", max_length=180)
    scheduled_at: Optional[str] = Field(default=None, max_length=60)
    is_published: bool = True


class UniversityCareerServiceUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    service_type: Optional[str] = Field(default=None, pattern="^(workshop|advising|resource|event)$")
    description: Optional[str] = Field(default=None, min_length=10, max_length=10000)
    url: Optional[str] = Field(default=None, max_length=700)
    location: Optional[str] = Field(default=None, max_length=180)
    scheduled_at: Optional[str] = Field(default=None, max_length=60)
    is_published: Optional[bool] = None


class UniversityListingIn(BaseModel):
    company_id: str
    title: str = Field(min_length=3, max_length=220)
    category: str = Field(min_length=2, max_length=80)
    location: str = Field(default="Dhaka, Bangladesh", max_length=180)
    work_mode: str = Field(default="On-site", max_length=40)
    stipend: str = Field(default="Not disclosed", max_length=80)
    duration: str = Field(default="Not specified", max_length=80)
    deadline: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=30, max_length=20000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    source_url: str = Field(default="", max_length=700)
    expires_at: Optional[str] = None


class UniversityListingUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    category: Optional[str] = Field(default=None, min_length=2, max_length=80)
    location: Optional[str] = Field(default=None, max_length=180)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    stipend: Optional[str] = Field(default=None, max_length=80)
    duration: Optional[str] = Field(default=None, max_length=80)
    deadline: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, min_length=30, max_length=20000)
    skills: Optional[list[str]] = Field(default=None, max_length=40)
    source_url: Optional[str] = Field(default=None, max_length=700)
    expires_at: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(open|closed|archived)$")


class CampusProgramIn(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    description: str = Field(min_length=20, max_length=10000)
    program_type: str = Field(default="other", pattern="^(career_fair|recruitment_drive|hackathon|mentorship|workshop|other)$")
    starts_at: str = Field(min_length=10, max_length=60)
    ends_at: Optional[str] = Field(default=None, max_length=60)
    location: str = Field(default="", max_length=180)
    mode: str = Field(default="On-campus", max_length=40)
    capacity: Optional[int] = Field(default=None, ge=1, le=10000)
    skills: list[str] = Field(default_factory=list, max_length=30)
    company_id: Optional[str] = None
    status: str = Field(default="draft", pattern="^(draft|published|closed|archived)$")


class CampusProgramUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=220)
    description: Optional[str] = Field(default=None, min_length=20, max_length=10000)
    program_type: Optional[str] = Field(default=None, pattern="^(career_fair|recruitment_drive|hackathon|mentorship|workshop|other)$")
    starts_at: Optional[str] = Field(default=None, min_length=10, max_length=60)
    ends_at: Optional[str] = Field(default=None, max_length=60)
    location: Optional[str] = Field(default=None, max_length=180)
    mode: Optional[str] = Field(default=None, max_length=40)
    capacity: Optional[int] = Field(default=None, ge=1, le=10000)
    skills: Optional[list[str]] = Field(default=None, max_length=30)
    company_id: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|published|closed|archived)$")


# --- Phase 12: Communication & Automation ---

class NotificationPreferenceUpdateIn(BaseModel):
    email_enabled: Optional[bool] = None
    whatsapp_enabled: Optional[bool] = None
    whatsapp_number: Optional[str] = Field(default=None, max_length=32)
    application_updates: Optional[bool] = None
    interview_reminders: Optional[bool] = None
    recruiter_messages: Optional[bool] = None


class MessageThreadCreateIn(BaseModel):
    application_id: str = Field(min_length=1, max_length=36)
    body: str = Field(min_length=1, max_length=4000)


class MessageCreateIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class MessageThreadUpdateIn(BaseModel):
    status: str = Field(pattern="^(open|closed)$")


class AutomationRunIn(BaseModel):
    run_type: str = Field(default="all", pattern="^(all|interview_reminders|application_reminders)$")


# --- Phase 13: Coding Practice Lab ---

class CodingLabCodeIn(BaseModel):
    language: str = Field(default="python", pattern="^(python|javascript|java|cpp)$")
    code: str = Field(min_length=1, max_length=20000)
