# InternIQ BD — Phase 11 Build Status

## Included

Phases 1–10 plus **Phase 11 University & Campus Integration**: verified
university career-services accounts, student affiliation verification,
published career services, university-only internship listings under admin
verification, and campus recruitment programs with capacity-managed
registrations. Deterministic and provider-free. See
`docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md`.

- University accounts: `/api/v1/universities/register` creates a
  `university`-role user and linked university in `pending_review` state;
  duplicate email and case-insensitive duplicate name return 409, website must
  start with `https://` or `http://`, and description requires 30+ characters.
  Only admins (`GET /api/v1/admin/universities`,
  `PATCH /api/v1/admin/universities/{id}/verification`) can approve or revoke;
  changes are audited as `university.verification_changed` and admin overview
  includes university/pending counts.
- Student verification: students submit one active affiliation request to an
  approved university (`POST /api/v1/students/me/university-verification`);
  duplicates return 409, cross-university active affiliation returns 409,
  rejected requests are edited in place and resubmitted (200), and decisions
  are scoped to the owning university (404 otherwise). Approval sets
  `StudentProfile.university` and sends in-app/email notifications; rejection
  includes the reviewer reason.
- Career services: university CRUD with `workshop|advising|resource|event`
  types, HTTPS URL validation, optional ISO-8601 schedule, publish/unpublish
  and delete; only published services for the student's verified university are
  returned by `/api/v1/campus/*`.
- Campus listings: university-created listings require an active verified
  partner company, start `pending`/`open` with `visibility="university_only"`,
  are excluded from public discovery/detail/company profiles/AI assistant, and
  need admin listing verification. Content edits reset verification to pending;
  status-only changes preserve it. Verified students of the owning approved
  university can list/detail/match/save/apply; unverified students get 403 and
  cross-university records are hidden/denied. Expired listings are excluded
  and cannot be applied to/matched.
- Campus programs: draft/published/closed/archived workflow with
  `career_fair|recruitment_drive|hackathon|mentorship|workshop|other` types,
  validated starts_at/ends_at ordering, optional verified partner company and
  capacity (1–10000). Verified students register/cancel; capacity, duplicate
  registration, closed/ended program and re-registration rules are enforced;
  roster access is scoped to the owning university.
- Frontend: dedicated `/university` portal
  (`apps/web/app/university/UniversityPortal.tsx`), student **Campus &
  university** view (`CampusHub.tsx`), admin **Universities** console
  (`AdminUniversities.tsx`) and admin overview university cards. Root sign-in
  redirects `university`-role accounts to `/university`.
- Migration `0009_university_campus_integration` adds five Phase 11 tables and
  `internships.university_id`/`visibility` with guarded operations; SQLite
  uses batch mode for the internship columns on upgrade and downgrade.

Earlier Phase 10 scope remains included: recruiter-created assessments with
hidden answer keys and test cases, timed student attempts with deterministic
grading, restricted Python code runner with static fallback, AI mock interviews
with browser voice input and text fallback, structured interview reports, and
recruiter attempt review. See
`docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md`.

- Assessments: recruiter CRUD/list/publish/archive (verified companies only),
  listing-linked eligibility, question lock after attempts, student listing/
  detail/start/resume/submit/history, hidden keys and test cases before
  submission, timed attempts with late-submit flag, max-attempt enforcement and
  submit notification to the assessment creator.
- Deterministic grading: MCQ exact match; technical keyword coverage (75%) +
  answer depth (25%); coding pass ratio over hidden tests executed in a
  restricted Python subprocess runner (`-I -S`, minimal environment, timeout,
  temp directory, AST/builtin/attribute allowlists) or static checks when the
  runner is disabled. Production defaults `CODE_RUNNER_ENABLED=false`.
- AI mock interviews: deterministic question generation for HR/Behavioral/
  Business/Technical, text or voice sessions, browser speech-to-text + TTS
  read-aloud, typed fallback, per-question answer saves, deterministic report
  with relevance/depth/structure/clarity dimensions, STAR signals, voice WPM
  band, strengths, improvements, next steps, sample answers, recommended
  resources and optional LLM coach note only. No audio is uploaded or stored.
- Quotas/privacy: AI interviews share the legacy `mock_interview` monthly
  quota; validation/not-found failures do not consume quota; AI usage rows are
  recorded for assessment submissions and interview reports.
- Frontend: student **AI interviews** (`AiInterviews.tsx`) and **Assessment
  centre** (`AssessmentCentre.tsx`) views; recruiter assessment builder and
  attempt viewer (`company/RecruiterAssessments.tsx`) embedded in `/company`.
- Migration `0008_assessment_interview_platform` adds `assessments`,
  `assessment_questions`, `assessment_attempts` and `interview_sessions` with
  guarded table/index operations and downgrade.

Earlier Phase 9 scope remains included: personalized career
roadmaps, explainable skill-gap analysis, approved learning-resource
recommendations, day-by-day study plans, skill assessments and progress
tracking. See `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`.

- Career roadmaps: deterministic role/listing/explicit-skill resolution,
  2–24 week horizons, 2/3/4+ phases, milestone completion with skill
  progress updates, shared monthly `ai_plan` quota; optional LLM coaching
  note only.
- Skill-gap analysis and recommendations: matched/missing skills, readiness
  percent, prioritized gaps, lexical ranking over approved resources, and a
  disclaimer that readiness is not a hiring probability.
- Learning library: approved, plan-gated (`free` < `plus` < `pro`) resources
  using the existing `resources` table; 14 approved resources seeded in
  development only when the table is empty (none in production).
- Study plans: 1–30 day tasks with learn/practice/build rotation, weekly
  checkpoints, final review, task toggles updating skill progress, shared
  `ai_plan` quota; optional LLM tip only.
- Assessments: 3–8 short-answer questions from a deterministic question
  bank, hidden answer keys before submission, keyword-coverage rubric
  scoring, per-question feedback, progress update and recommended next
  resources.
- Progress: aggregated roadmaps, tasks, milestones, assessments and skill
  mastery with a disclaimer that it is not a hiring prediction.
- Admin: learning-resource create/edit/approval, approval gate, HTTPS URL
  validation and audit logs (`resource.created`, `resource.updated`,
  `resource.approval_changed`); admin console **Learning resources** view.
- Frontend: student **Career roadmap**, **Study plans**, **Assessments**,
  **Learning library** and **My progress** views; dashboard readiness now
  reflects the latest roadmap readiness instead of a hard-coded sample value.

Earlier Phase 8 scope remains included: CV-based candidate matching,
skill-based recruiter ranking, shortlisting, application analytics,
email/in-app notifications, interview scheduling, and identity/security
fixes (see `docs/PHASE_8_APPLICATION_INTELLIGENCE.md`).

## Checks completed for this build

- `pytest apps/api/tests -q` on a fresh SQLite DB with
  `CODE_RUNNER_ENABLED=true` — **59 passed** (33 pre-existing + 9 Phase 8 +
  6 Phase 9 + 6 Phase 10 + 5 Phase 11 tests in `tests/test_phase11.py`). The
  Phase 10 tests exercise the Python runner path, code-runner safety
  rejections, timeout and static fallback; Phase 11 tests cover university
  approval/audit/role isolation, verification workflow, career services,
  campus listing visibility/verification/access and campus programs.
- `python -m compileall apps/api/app` — passed.
- Alembic fresh SQLite cycle: upgrade to head
  (`0009_university_campus_integration`), downgrade to
  `0008_assessment_interview_platform`, re-upgrade to head — passed. All five
  Phase 11 tables and the two `internships` columns/index were created, dropped
  and re-created. SQLite uses batch mode for adding/dropping the FK-bound
  `university_id` column; other operations are guarded for existing schema.
- `npm run typecheck` and `npm run build` — passed (including `/university`).
- Local venv note: use Python 3.12/3.13 (`py -3.13 -m venv .venv`). The
  previously created Python 3.15 venv could not install
  `psycopg[binary]==3.2.6` (no cp315 wheel) and has been recreated on 3.13.

## Not verified here

- Docker image builds and live PostgreSQL (Docker unavailable here).
  `docker-compose.yml` includes `redis` and a persistent CV volume; the feed
  worker still needs single-replica operation. A PostgreSQL migration
  rehearsal of `0007_career_development`,
  `0008_assessment_interview_platform` and
  `0009_university_campus_integration` is still required.
- Real SMTP delivery and Stripe payments/invoices — payments remain
  **unimplemented**; plan assignment is a manual admin action. Learning
  resources are implemented in Phase 9 with approval and plan gating, but
  without delete/reporting workflows or automated link-health checks.
- MFA enforcement on sensitive admin actions (enrollment works; gating is a
  follow-up to avoid admin lockout before rollout).
- Browser end-to-end run against a live API (typecheck/build only). In
  particular, real microphone speech recognition and browser TTS were not
  exercised in a live browser; typed fallback paths are implemented.
- Live LLM enrichment path (`AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL`) was not
  exercised against a real provider in Phase 9 or Phase 10 verification
  (Phase 10 uses it only for an optional interview `coach_note`); deterministic
  fallbacks are covered by tests.
- The Phase 10 Python code runner is a restricted subprocess/static-analysis
  guard, not a container or OS-level sandbox. It defaults to disabled in
  production unless explicitly enabled; enable it in production only after
  isolated execution is provided. No proctoring, anti-cheat, recruiter score
  override or audio storage is implemented.
- Phase 11 has no live browser end-to-end run; student verification is an
  attestation based on submitted details (no document upload/verification
  provider) and campus programs have no payment or attendance check-in
  workflow. Live PostgreSQL rehearsal of migration `0009` remains required.

## Required before public launch

1. Set `NEXT_PUBLIC_SITE_URL`/`NEXT_PUBLIC_API_URL`, real `SMTP_*` settings,
   and keep `CV_STORAGE_DIR` on persistent, non-public storage.
2. Configure HTTPS/reverse proxy, backups (including the CV volume), and
   decide a CV retention/deletion period; communicate to students that
   recruiters see a CV only on applications where they attached it.
3. Run the full test suite plus a PostgreSQL migration rehearsal
   (upgrade through `0009_university_campus_integration`).
4. Review seeded development learning resources and replace or extend them
   with your own vetted resources before any public launch (production does
   not seed resources). Keep `CODE_RUNNER_ENABLED=false` in production until
   the coding runner can be isolated at the container/host level; review AI
   interview and assessment privacy notices for your institution.
