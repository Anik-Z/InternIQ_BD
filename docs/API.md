# InternIQ BD — API outline

Base path: `/api/v1`

## Authentication
- POST `/auth/register`
- POST `/auth/login`
- GET `/auth/me`

## Student
- GET/PATCH `/students/me`
- GET `/applications`
- POST `/applications`
- PATCH `/applications/{id}`

## Discovery
- GET `/internships`
- GET `/internships/{id}`
- GET `/companies`
- GET `/companies/{id}`

## Preparation and practice
- POST/GET `/preparation/plans`
- POST `/interviews/start`
- POST `/interviews/{id}/submit`

## Subscription
- GET `/subscriptions/plans`
- GET `/subscriptions/me`
- GET `/subscriptions/usage`

## Administration
- GET `/admin/overview`
- GET `/admin/internships`
- POST `/admin/internships`
- POST `/admin/companies`
- PATCH `/admin/internships/{id}/verification`
- PATCH `/admin/users/{id}/subscription`

Interactive OpenAPI docs are served at `/docs` by FastAPI.

## Planned endpoints
Source connector administration, company evidence moderation and payment webhooks are planned for subsequent iterations. (Email verification, password reset, refresh-token rotation and learning-resource management are implemented; see the Phase 8/9 sections.)


### Admin source registry
- `GET /api/v1/admin/sources` — list registered feeds.
- `POST /api/v1/admin/sources` — register `{company_id, name, feed_url, category, location?, work_mode?}`. Only public HTTPS feeds are accepted.
- `PATCH /api/v1/admin/sources/{source_id}` — pause/resume with `{"is_active": false}` or rename with `{"name": "..."}`.
- `POST /api/v1/admin/sources/{source_id}/sync` — manually import RSS/Atom entries. New listings are always pending verification.

Feed sync is intentionally manual and admin-only. It does not crawl arbitrary HTML pages or automatically publish listings.

## Admin workspace controls

- `GET /api/v1/admin/users` — list student accounts and their profile/subscription summary.
- `PATCH /api/v1/admin/users/{user_id}/status` — activate or suspend a student (`{"is_active": true|false}`).
- `PATCH /api/v1/admin/users/{user_id}/subscription` — manually assign `free`, `plus` or `pro`; no payment is collected.
- `PATCH /api/v1/admin/internships/{internship_id}/status` — set `open`, `closed` or `archived`.
- `PATCH /api/v1/admin/internships/{internship_id}/verification` — set `pending`, `verified` or `rejected`.
- `POST /api/v1/admin/companies` — add a company to the student directory.
- `PATCH /api/v1/admin/sources/{source_id}` — pause/resume an RSS source or update its name.

All `/admin/*` routes require an authenticated administrator. The public internship endpoint only returns verified/open listings and clearly labelled sample seed listings.


## Phase 3 content lifecycle additions

- `GET /companies?q=&limit=50&offset=0` — active companies; includes `X-Total-Count` response header.
- `GET /admin/companies?limit=100&offset=0` — list active and archived company records for administrators.
- `PATCH /admin/companies/{company_id}` — update company fields or restore an archived company with `is_active: true`.
- `DELETE /admin/companies/{company_id}` — soft archive a company and archive its open/sample listings.
- `GET /internships?q=&category=&location=&work_mode=&limit=50&offset=0` — verified/sample open listings, excludes expired listings; includes `X-Total-Count`.
- `PATCH /admin/internships/{internship_id}` — update listing fields, including optional ISO-8601 `expires_at`.
- `DELETE /admin/internships/{internship_id}` — archive a listing without deleting its applications or audit trail.
- `PATCH /admin/internships/{internship_id}/verification` — accepts `verification_status` and optional `reason`; records reviewer and review time.
- `POST /admin/internships/expire` — close all open listings whose `expires_at` has passed and write audit records.

All admin endpoints require administrator authentication. Pagination uses `limit` (maximum 100) and zero-based `offset`; the response remains an array for compatibility and the total is returned in `X-Total-Count`.

## Phase 4 source intelligence
- `GET /admin/source-health` — admin-only summary and per-source health (healthy, stale, error, paused or never synced), including last success, next run, HTTP status, consecutive failures and import totals.
- `POST /admin/sources/{source_id}/sync` — manually sync one active feed using the shared ingestion service.
- `POST /admin/sources/sync-due` — admin-triggered batch sync of up to 25 due active feeds.
- Background worker: `python -m app.feed_worker`; it polls active feeds whose `next_sync_at` is due and closes expired open internships.

Feed imports are canonical-URL deduplicated using SHA-256 fingerprints and remain pending review. Default scheduled interval is 60 minutes (`FEED_SYNC_INTERVAL_MINUTES`); worker poll interval is 60 seconds (`FEED_WORKER_POLL_SECONDS`); stale threshold is 36 hours (`FEED_STALE_AFTER_HOURS`).

## Phase 5 — AI preparation endpoints

- `GET /api/v1/ai/status` (authenticated): reports whether an OpenAI-compatible provider is configured; never returns credentials.
- `POST /api/v1/ai/assistant` (authenticated): `{ "question": "..." }`. Retrieves from approved AI knowledge documents and verified open internship listings, then generates a grounded response when a provider is configured. Otherwise it returns a clearly labelled retrieval fallback.
- `POST /api/v1/ai/cv-analyze` (authenticated): accepts CV text, target role and required skills. CV text is not persisted by InternIQ; if an external provider is configured it is sent to that provider.
- `POST /api/v1/interviews/{id}/submit`: evaluates answers with a rubric. Uses an external model if configured, otherwise a transparent local rubric heuristic; fallback is not a correctness assessment.
- `GET /api/v1/admin/ai/knowledge` (admin): list knowledge records and approval state.
- `POST /api/v1/admin/ai/knowledge` (admin): add a knowledge record; records are excluded from RAG until approved.
- `PATCH /api/v1/admin/ai/knowledge/{id}/approval` (admin): approve or unapprove a knowledge record.
- `GET /api/v1/admin/ai/usage` (admin): request counts by feature and provider-configured state. Character counts are recorded, not token/currency billing.

Provider settings: `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`, `AI_TIMEOUT_SECONDS`. `AI_BASE_URL` is an OpenAI-compatible API base (for example `https://api.openai.com/v1`). Keep the API key server-side only. Blank provider settings activate deterministic fallback behavior.

Monthly AI quotas are enforced using the existing subscription entitlement mechanism: Free 10 assistant requests / 2 CV reviews, Plus 60 / 10, Pro 250 / 30. Existing preparation-plan and mock-interview quotas remain unchanged. AI provider requests also remain subject to the global API request throttle.


## Phase 7 recruiter endpoints
- `POST /api/v1/recruiters/register` — creates a recruiter and pending company profile.
- `GET /api/v1/recruiter/company` — own company profile and approval status.
- `GET /api/v1/recruiter/dashboard` — own company metrics and listings.
- `POST /api/v1/recruiter/listings` — submit listing; company must be approved.
- `PATCH /api/v1/recruiter/listings/{listing_id}` — edit own listing; returns to pending moderation.
- `GET /api/v1/recruiter/applications` — applicants for own company listings only.
- `PATCH /api/v1/recruiter/applications/{application_id}` — update own applicant stage.
- `PATCH /api/v1/admin/companies/{company_id}/verification` — admin-only company approval/revocation.

## Phase 8 — Application intelligence endpoints

Documented in `docs/PHASE_8_APPLICATION_INTELLIGENCE.md` (CV upload, matching, recruiter ranking/shortlisting, interview scheduling, notifications and analytics) with the full API reference in `docs/PHASE_8_API.md`.

## Phase 9 — AI career development endpoints

All `/career/*` endpoints require authentication and only expose or mutate the signed-in student's own records (foreign IDs return 404). Roadmap and study-plan creation consume the shared monthly `ai_plan` entitlement quota (Free 2, Plus 15, Pro 60 across preparation plans, career roadmaps and study plans); skill-gap, recommendations, resources, assessments and progress do not consume monthly quotas.

### Career roadmaps
- `POST /api/v1/career/roadmaps` — body `{target_role, internship_id?, required_skills[], horizon_weeks (2-24, default 8)}`. Creates a deterministic phased roadmap with readiness, matched/missing skills, milestones, recommended resources, `usage` and `notice`. 201; 404 for unknown internship; 402 `{code: "PLAN_LIMIT_REACHED"}` when the monthly plan quota is exhausted.
- `GET /api/v1/career/roadmaps` — list own roadmaps, newest first.
- `GET /api/v1/career/roadmaps/{id}` — roadmap detail with accessible recommended resources.
- `PATCH /api/v1/career/roadmaps/{id}` — update `status` (`active|paused|completed`) and/or rebuild milestones for a new `horizon_weeks`.
- `PATCH /api/v1/career/roadmaps/{id}/milestones/{phase}` — body `{done}`; toggles the 1-based milestone, updates skill progress (25% mastery floor) and marks the roadmap completed when all milestones are done.

### Skill gap and recommendations
- `POST /api/v1/career/skill-gap` — body `{target_role, required_skills[]?, internship_id?}`. Returns `matched_skills`, `missing_skills`, `skills_ready_percent`, `priorities`, `summary`, `recommendations`, `candidate_skills`, `candidate_skill_source` and `disclaimer`.
- `GET /api/v1/career/recommendations?target_role=&internship_id=&limit=` — ranked approved accessible resources for the role (limit 1-20, default 6).

### Learning resources
- `GET /api/v1/career/resources?skill=&category=&limit=` — approved resources accessible on the student's plan (`free` < `plus` < `pro`); limit 1-100, default 50.
- `GET /api/v1/career/resources/{id}` — resource detail; 404 if missing or unapproved, 403 `PREMIUM_RESOURCE` when the student's plan is below the resource access level.

### Study plans
- `POST /api/v1/career/study-plans` — body `{target_role, roadmap_id?, internship_id?, duration_days (1-30, default 14), daily_minutes (15-240, default 60), focus_skills[]?}`. Creates a day-by-day plan; shares the `ai_plan` quota. 201; 404 for unknown/foreign roadmap.
- `GET /api/v1/career/study-plans` — list own plans, newest first.
- `GET /api/v1/career/study-plans/{id}` — plan detail.
- `PATCH /api/v1/career/study-plans/{id}` — body `{status: active|paused|completed}`.
- `PATCH /api/v1/career/study-plans/{id}/tasks/{day}` — body `{done}`; toggles the task, records completion time and updates skill progress (25% mastery floor); 404 for an unknown day.

### Skill assessments
- `POST /api/v1/career/assessments` — body `{target_role, skill, difficulty (basic|beginner|intermediate|advanced, default intermediate), question_count (3-8, default 4)}`. Returns questions without rubric answers. 201; does not consume monthly plan quota.
- `GET /api/v1/career/assessments` — list own assessment summaries.
- `GET /api/v1/career/assessments/{id}` — detail; includes `feedback` only after completion.
- `POST /api/v1/career/assessments/{id}/submit` — body `{answers: [...]}` with exactly one answer per question. Returns score, level, status recommendation, rubric, per-question feedback, summary, scoring note and recommended resources. 400 wrong answer count; 409 already submitted.

### Progress
- `GET /api/v1/career/progress?target_role=` — aggregated progress summary, tracked skills, latest completed assessment, latest roadmap and disclaimer.

### Admin learning-resource management
All require an administrator. Mutations are recorded in the admin audit log (`resource.created`, `resource.updated`, `resource.approval_changed`).
- `GET /api/v1/admin/resources` — list all resources including unapproved.
- `POST /api/v1/admin/resources` — create an unapproved resource; body `{title, category, skill_level, access_level (free|plus|pro), source_url, description, skills[]}`. 201; 400 if a non-empty `source_url` is not HTTPS.
- `PATCH /api/v1/admin/resources/{id}` — update allowed resource fields; 400 for non-HTTPS URL.
- `PATCH /api/v1/admin/resources/{id}/approval` — body `{is_approved, reason?}`; sets reviewer and timestamp.

Deterministic generation is the default. When the optional provider is configured (`AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL`), LLM enrichment is limited to coaching notes/tips; `source`/`evaluation_type` reports `llm_enriched` or the deterministic mode and a `notice` explains it. Full details: `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`.

## Phase 10 — Assessment & Interview Platform endpoints

All endpoints below require authentication. Full contract, data model, grading rules and verification notes: `docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md`. Admin routes are unchanged in Phase 10. Legacy Phase 3 `/api/v1/interviews/start` and `/api/v1/interviews/{id}/submit` remain unchanged; Phase 10 AI interviews live under `/api/v1/ai-interviews` and share the monthly `mock_interview` quota.

### Recruiter assessment management
Requires a recruiter account whose company is verified and active (403 otherwise). Ownership is scoped to the recruiter's company (foreign IDs return 404; foreign `internship_id` returns 400).
- `GET /api/v1/recruiter/assessments` — list own assessments (summary fields incl. `status`, `question_count`, `total_points`, `attempts_count`, linked `internship_title`).
- `POST /api/v1/recruiter/assessments` — create a draft. Body: `{title, description?, assessment_type (mcq|technical|coding|mixed), difficulty (beginner|intermediate|advanced), duration_minutes (5-240), pass_score (0-100), max_attempts (1-5), skills[], internship_id?, questions[]}`. Each question: `{question_type, prompt (>=8 chars), points (1-100), options[]/correct_option for mcq, expected_keywords[] for technical, language=python + function_name + test_cases[] for coding, starter_code?, model_answer?}`. Validation errors return 400. Returns the full draft including hidden keys/test cases (owner only). 201.
- `GET /api/v1/recruiter/assessments/{assessment_id}` — own assessment detail with answer keys/test cases.
- `PATCH /api/v1/recruiter/assessments/{assessment_id}` — update metadata/status/questions. `status` is `draft|published|archived`. Sending `questions` after any attempt exists returns 409. Replacing questions is allowed before the first attempt.
- `GET /api/v1/recruiter/assessments/{assessment_id}/attempts` — list attempts for own assessment with student name/email, status, score, max score, percent, passed, level, time-limit flag and timestamps.
- `GET /api/v1/recruiter/assessments/{assessment_id}/attempts/{attempt_id}` — attempt detail with `answers`, public question rows, `result` (empty object while in progress) and attempt summary.

### Student assessments
Student-facing question payloads never include `correct_option`, `expected_keywords`, `model_answer` or `test_cases` before submission.
- `GET /api/v1/assessments` — published assessments visible to the student. Assessments linked to an internship are included only when the student has an application to that listing with status not in `saved|withdrawn`. Each row includes `my_attempts: {attempts_used, attempts_remaining, max_attempts, active_attempt_id, best_score, can_start, latest_attempt}`.
- `GET /api/v1/assessments/{assessment_id}` — detail with public questions; 404 if unpublished/unknown; 403 if linked and not eligible.
- `POST /api/v1/assessments/{assessment_id}/attempts` — start an attempt (201) or resume the active in-progress attempt (200). 403 if not eligible; 409 if max attempts reached. Returns attempt with `expires_at`, `questions` (public) and empty `answers`.
- `GET /api/v1/assessments/attempts` — own attempt history.
- `GET /api/v1/assessments/attempts/{attempt_id}` — own attempt detail. While in progress, `questions` are public and `result` is null. After completion, `questions` is empty, `answers` contains submitted answers and `result` contains the grading report (score, max_score, percent, pass_score, passed, level, summary, time_spent_seconds, time_limit_exceeded, per-question breakdown with feedback/review, evaluation_type `deterministic_rubric`, disclaimer, completed_at).
- `POST /api/v1/assessments/attempts/{attempt_id}/submit` — body `{answers: [{question_id, selected_option?, answer?, code?}]}` with exactly one answer per question. 400 for missing/duplicate/unknown questions, invalid option index, empty technical/coding answers or code > 20,000 chars; 409 if already submitted; 404 for foreign attempts. Grading is deterministic; late submission is accepted and flagged via `time_limit_exceeded`. Submission notifies the assessment creator and writes an `AIUsageLog` row (`recruiter_assessment`).

Grading: MCQ exact match; technical = 75% keyword coverage + 25% answer depth (>=20 words full depth); coding = pass ratio across hidden test cases in the restricted Python runner, or a static fallback when `CODE_RUNNER_ENABLED` is false (AST validation, return statement, logic/loop/conditional usage, and call/comparison/operator checks, plus a 0.20 baseline; clearly labelled `mode: "static"`, `executed: false`). Test inputs/expected values are never included in feedback; only pass counts and sanitized error type names (e.g. `ZeroDivisionError`) are returned. `CODE_RUNNER_ENABLED` defaults to false when `APP_ENV=production|prod` and true otherwise unless explicitly set; `CODE_RUNNER_TIMEOUT_SECONDS` defaults to 4 (clamped 1–10).

### AI mock interviews
- `POST /api/v1/ai-interviews` — start a session. Body: `{role_title, interview_type (HR|Behavioral|Business|Technical), difficulty (beginner|intermediate|advanced), mode (text|voice), question_count (3-8), internship_id?}`. Uses deterministic role/type/difficulty question pools (role skills inferred from the profile, linked listing or role presets) and returns public questions (no `expected_keywords`), `usage` and a `notice`. Consumes one monthly `mock_interview` quota unit (shared with legacy `/interviews/start`); 404 for unknown `internship_id`; 402 `{code: "PLAN_LIMIT_REACHED"}` when exhausted. Validation happens before quota consumption. 201.
- `GET /api/v1/ai-interviews` — list own sessions (summary with status, score, answered_count, readiness_level).
- `GET /api/v1/ai-interviews/{session_id}` — own session detail with public questions, saved answers and `report` (null until completed). Foreign IDs return 404.
- `POST /api/v1/ai-interviews/{session_id}/answers` — body `{question_index, answer (1-6000 chars), input_mode (text|voice), duration_seconds?}`. Saves/replaces the answer for that question; 404 for out-of-range index; 422 for blank answer; 409 after completion. Only transcript text and timing metadata are stored — no audio.
- `POST /api/v1/ai-interviews/{session_id}/complete` — requires every question to have a saved answer; otherwise 400 with `detail: {code: "MISSING_ANSWERS", message, missing_question_numbers}`. Returns and stores the report: `overall_score`, `readiness_level` (`strong|developing|needs_practice`), `recommendation`, `coach_note`, `dimensions` (relevance 35%, depth 25%, structure 20%, clarity 20% with labels/scores/feedback), `question_feedback` (score, excerpt, matched/missing keywords, structure signals, feedback, sample answer), `strengths`, `improvement_areas`, `next_steps`, `delivery` (`voice_answers`, `text_answers`, `total_speaking_seconds`, `average_words_per_minute`, `audio_stored: false`, note), accessible `recommended_resources`, `source`, `evaluation_type: "deterministic_rubric"`, `disclaimer`, `generated_at`. 409 if already completed; writes an `AIUsageLog` row (`ai_mock_interview_report`).
- `GET /api/v1/ai-interviews/{session_id}/report` — completed report; 409 if not ready.

Optional LLM enrichment: when `AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL` are configured, only the interview `coach_note` may be generated by the provider from aggregate dimension scores and missing keywords (never raw answers); `source` becomes `llm_enriched`. Scoring remains deterministic. Frontend voice uses the browser Web Speech API; transcripts are editable and typed input always remains available.

## Phase 11 — University & Campus Integration endpoints

All Phase 11 features are deterministic and do not call an AI provider.

### Public university directory and registration
- `POST /api/v1/universities/register` — body `{full_name, email, password (10–128), university_name, location?, website, description (30+ chars)}`. Website must start with `https://` or `http://`. Creates a `university`-role user and linked university in `pending_review` (`is_verified=false`, `is_active=false`) and returns `access_token`, `refresh_token`, `user`, `university` and `university_status: "pending_review"`. 409 for an existing email or case-insensitive university name; 422 for validation failures. Uses the auth rate-limit bucket.
- `GET /api/v1/universities?q=&limit=&offset=` — public directory of approved active universities only.
- `GET /api/v1/universities/{university_id}` — approved active university detail; 404 for pending, revoked or unknown IDs.

### Admin university oversight (admin role)
- `GET /api/v1/admin/universities` — all university accounts with owner info, approval status and counts (`verified_students`, `pending_verifications`, `career_services`, `campus_listings`, `programs`).
- `POST /api/v1/admin/universities` — body `{name, location?, website, description (30+ chars), owner_full_name, owner_email, owner_password (10–128), approved? (default true)}`. Creates the university profile and a linked `university`-role representative account in one step; `approved=true` sets `is_verified`/`is_active` immediately, `approved=false` starts `pending_review`. Returns 201 with the admin university row. 409 for an existing representative email or case-insensitive university name; 422 for validation failures (website must start with `http://` or `https://`, short description/password). Records admin audit event `university.created` with `{name, approved, owner_email}`.
- `PATCH /api/v1/admin/universities/{university_id}/verification` — body `{approved, reason?}`. Sets `is_verified` and `is_active` together, records admin audit event `university.verification_changed` with `{approved, reason}`, and returns the admin row. 404 for unknown university.
- `GET /api/v1/admin/overview` additionally returns `universities` and `pending_universities` counts.

### University portal (verified active `university` role unless noted)
- `GET /api/v1/university/dashboard` — any `university` role account. Returns own `university`, `metrics` (`verified_students`, `pending_verifications`, `career_services`, `published_services`, `campus_listings`, `open_campus_listings`, `pending_campus_listings`, `programs`, `published_programs`) and latest 10 pending verifications. Unapproved accounts can read this but receive 403 on management endpoints below.
- `GET /api/v1/university/verifications?status=pending|verified|rejected` — own university verification requests.
- `PATCH /api/v1/university/verifications/{verification_id}` — body `{status: "verified"|"rejected", reason?}`. 404 for another university's request. Approving sets `StudentProfile.university` and notifies the student (`university_verification_approved`); rejecting notifies the student (`university_verification_rejected`) with the reason. 409 if the student is already verified elsewhere.
- `GET /api/v1/university/career-services` — all own services (draft + published).
- `POST /api/v1/university/career-services` — body `{title (3+), service_type (workshop|advising|resource|event), description (10+), url?, location?, scheduled_at? (ISO-8601 or null/blank), is_published? (default true)}`. Non-empty `url` must be HTTPS; invalid schedule or URL returns 422. 201.
- `PATCH /api/v1/university/career-services/{id}` — partial update; required fields cannot be null; blank `scheduled_at` clears it. 404 for foreign/unknown IDs.
- `DELETE /api/v1/university/career-services/{id}` — deletes own service; 404 for foreign/unknown IDs.
- `GET /api/v1/university/listings` — own university-only listings in all statuses.
- `POST /api/v1/university/listings` — body `{company_id, title, category, location?, work_mode?, stipend?, duration?, deadline, description (30+), skills?, source_url?, expires_at?}`. Company must exist and be active (404) and verified (400). Creates an `open` listing with `visibility="university_only"`, `university_id` set to the caller's university and `verification_status="pending"`. 201.
- `PATCH /api/v1/university/listings/{id}` — partial update of own campus listing; 404 for unknown/foreign/non-campus listings. Any change other than `status` resets `verification_status` to `pending` and clears moderation fields; status-only changes (`open|closed|archived`) preserve verification. Invalid `expires_at` returns 422.
- `GET /api/v1/university/programs` — all own campus programs.
- `POST /api/v1/university/programs` — body `{title, description (20+), program_type (career_fair|recruitment_drive|hackathon|mentorship|workshop|other), starts_at (ISO-8601, required), ends_at?, location?, mode?, capacity? (1–10000), skills?, company_id?, status? (draft|published|closed|archived, default draft)}`. Optional company must exist and be verified/active; invalid/no company returns 404 or 400 as appropriate. `ends_at <= starts_at` returns 400. 201.
- `PATCH /api/v1/university/programs/{id}` — partial update of own program with the same validation; 404 for foreign/unknown IDs.
- `GET /api/v1/university/programs/{id}/registrations` — registration roster for own program (404 otherwise).

### Student verification and campus access (student role)
- `GET /api/v1/students/me/university-verification` — own verification request rows, newest first.
- `POST /api/v1/students/me/university-verification` — body `{university_id, student_identifier (3–80), department?, graduation_year? (1990–2100), note?}`. University must exist (404) and be approved/active (400). Creates a `pending` request (201) and notifies the university owner (`university_verification_requested`). Submitting again for the same university while pending/verified returns 409; a rejected request for the same university is updated in place and resubmitted with 200. Any pending or verified request at a different university returns 409. A student has at most one active affiliation.
- `GET /api/v1/campus/overview` — returns `is_verified`, current/most recent `verification`, `verified_university`, and (when verified) published `career_services`, verified open non-expired `listings`, published `programs` with `registered_count`/`my_registration_status`, plus `disclaimer`. Arrays are empty for unverified students.
- `GET /api/v1/campus/internships?q=` — 403 unless verified at an approved active university; returns only verified/open/non-expired campus listings of that university.
- `GET /api/v1/campus/internships/{listing_id}` — same access rules; 404 if not an eligible listing of the student's university.
- `GET /api/v1/campus/career-services` — published services of the student's verified university; 403 otherwise.
- `GET /api/v1/campus/programs` — published programs of the student's verified university with own registration state; 403 otherwise.
- `POST /api/v1/campus/programs/{program_id}/register` — 403 unless verified; 404 for foreign/unknown program; 409 if not published, already ended (`ends_at` in past), already registered by this student, or at capacity. Cancelled rows are re-activated; successful registration notifies the university owner (`campus_program_registration`). 201.
- `DELETE /api/v1/campus/programs/{program_id}/register` — sets the student's active registration to `cancelled` (404 if none active) and frees a capacity seat.

### Visibility and existing-endpoint integration
- Campus-only internships (`visibility="university_only"`) are excluded from public `GET /api/v1/internships`, public listing detail `/api/v1/internships/{id}`, public company profiles `GET /api/v1/companies/{id}` and AI assistant retrieval. They remain subject to admin internship moderation (`PATCH /api/v1/admin/internships/{id}/verification`).
- Student actions on a campus listing (`POST /api/v1/applications`, `GET /api/v1/internships/{id}/match`, detail) require a verified student at the owning approved active university; otherwise 403 or 404 according to the endpoint. Closed, archived, expired, unverified or revoked-university listings are inaccessible.
- `internship_dict` responses add `visibility`, `university_id` and `university_name` (null for public listings).

## Phase 12 — Communication & Automation endpoints

All endpoints below require authentication. Full contract, schema, delivery/retry rules, automation windows and verification results: `docs/PHASE_12_COMMUNICATION_AUTOMATION.md`. Notification `type` strings from earlier phases are unchanged; in-app rows are always stored regardless of external channel preferences.

### Notifications inbox and preferences
- `GET /api/v1/notifications/me?limit=&category=&unread_only=` — own notifications as a JSON list, newest first. `limit` 1–250 (default 50); `category` exact match (`application|interview|messages|verification|assessment|campus|general`); `unread_only=true` filters unread. Each row keeps the Phase 8 fields (`id`, `user_id`, `application_id`, `interview_schedule_id`, `type`, `subject`, `body`, `channel`, `status`, `attempts`, `last_error`, `sent_at`, `created_at`) and adds `category`, `read_at`, `is_read`, `action_url`, `dedupe_key` and `deliveries` (per-channel rows: `id`, `notification_id`, `channel` `email|whatsapp`, `status` `queued|sent|logged|failed|skipped`, `attempts`, `provider_message_id`, `last_error`, `sent_at`, timestamps).
- `GET /api/v1/notifications/me/summary` — `{total, unread, by_category: {category: {total, unread}}}`.
- `GET /api/v1/notifications/preferences` — own preferences (created with defaults on first read): `email_enabled` (true), `whatsapp_enabled` (false), `whatsapp_number` (`""`), `whatsapp_opted_in_at`, `application_updates`/`interview_reminders`/`recruiter_messages` (true), `updated_at`.
- `PATCH /api/v1/notifications/preferences` — body may contain any subset of `email_enabled`, `whatsapp_enabled`, `whatsapp_number`, `application_updates`, `interview_reminders`, `recruiter_messages`. The number is normalized to `+digits` (BD local `01[3-9]XXXXXXXX` → `+8801…`, `8801…` → `+8801…`, generic 8–15 digits → `+digits`; spaces/dashes/parentheses stripped). 422 for an invalid number, for enabling WhatsApp without a number, or for clearing the number while WhatsApp remains enabled (no partial changes). `whatsapp_opted_in_at` is set when WhatsApp becomes enabled or the number changes while enabled.
- `POST /api/v1/notifications/read-all?category=` — marks the caller's unread notifications read (optionally within one category); returns `{marked_read}`.
- `POST /api/v1/notifications/{id}/read` — marks one own notification read; returns the notification row with deliveries. 404 for unknown/foreign IDs.
- `POST /api/v1/notifications/{id}/retry` — retries failed deliveries for one notification (and previously quota-`skipped` WhatsApp copies when the user is still opted in with a number and quota is available; legacy rows without delivery records attempt one email). Owner or admin; 404 for other users. An admin retrying another user's notification is audited as `notification.retried_for_user`. Returns the updated notification.

### Recruiter–student messaging (student or recruiter role)
- `GET /api/v1/messages/threads?status=open|closed` — own threads (student participant / recruiter participant), newest activity first, without message lists. Each row includes `id`, `application_id`, `internship_id`, `job_title`, `company_name`, `application_status`, participant IDs, `counterpart: {user_id, name, role, email?}` (email only for the recruiter viewer), `subject`, `status`, `unread_count`, `message_count`, `last_message_at`, `last_message_preview` (160 chars), `last_sender_role`, timestamps.
- `POST /api/v1/messages/threads` — body `{application_id, body (1–4000)}`. Student must own the application; recruiter must own the listing's company; foreign applications return 404. 409 if the application status is `saved`, `preparing` or `withdrawn` or the listing is gone; 409 if the existing thread is closed; 409 when a student starts a thread for a listing whose company has no attached recruiter. Creates the thread and first message (201) or appends to the existing open thread (200). Recruiter calls consume one `recruiter_message` quota unit (402 `PLAN_LIMIT_REACHED` when exhausted); student calls are free. Notifies the counterpart with type `recruiter_message` (to student, action `/messages?thread={id}`) or `student_message` (to recruiter, action `/company`) — the message body is never copied into the notification/email/WhatsApp alert. Returns the thread with messages.
- `GET /api/v1/messages/threads/{id}` — thread detail with `messages` (oldest first: `id`, `thread_id`, `sender_user_id`, `sender_role`, `body`, `read_at`, `created_at`). 404 for non-participants/unknown IDs.
- `POST /api/v1/messages/threads/{id}/read` — marks counterpart unread messages read; returns `{thread_id, marked_read, unread_count: 0}`.
- `POST /api/v1/messages/threads/{id}/messages` — body `{body (1–4000)}`; 409 if the thread is closed; 422 for blank body; recruiter messages consume quota, student replies do not. Notifies the counterpart without message text. Returns the created message (201).
- `PATCH /api/v1/messages/threads/{id}` — body `{status: "open"|"closed"}`; closes or reopens the thread. Closed threads reject new messages (409) until reopened. Returns the thread with messages.

### Admin communication and automation operations (admin role)
- `GET /api/v1/admin/communication/summary` — `notifications_total`, `notifications_unread`, `deliveries_by_channel` (`{channel: {status: count}}`), `failed_deliveries`, `threads_total`, `threads_open`, `messages_total`, `email_mode` (`smtp|dev_log`), `whatsapp_mode` (`cloud_api|dev_log`), `reminder_window_hours`, `deadline_window_days`.
- `GET /api/v1/admin/notifications/deliveries?status=&channel=&limit=` — delivery rows newest first (`status` `queued|sent|logged|failed|skipped`, `channel` `email|whatsapp`, `limit` 1–250 default 100) with `notification_type`, `notification_subject`, `recipient_user_id`, `recipient_email`.
- `POST /api/v1/admin/notifications/deliveries/{id}/retry` — retries one delivery row (quota-`skipped` WhatsApp rows only proceed when the recipient is still opted in and quota is available, otherwise the row is returned unchanged); audited as `notification.delivery_retried`; 404 for unknown IDs.
- `POST /api/v1/admin/automations/run` — body `{run_type: "all"|"interview_reminders"|"application_reminders"}` (default `all`). Runs the selected deterministic sweeps, writes an `AutomationRun`, audits `automation.run_triggered` and returns the run (`id`, `run_type`, `triggered_by_user_id`, `scanned`, `sent`, `skipped`, `details`, `created_at`).
- `GET /api/v1/admin/automations/runs?limit=` — recent automation runs (limit 1–250, default 50) including worker `scheduled_sweep` rows.

Automation rules: `interview_reminders` selects `scheduled`/`confirmed` interviews starting within `INTERVIEW_REMINDER_HOURS` (default 24, min 1); `application_reminders` selects `saved`/`preparing` applications on `open`/`sample` listings with `expires_at` within `APPLICATION_DEADLINE_REMINDER_DAYS` (default 3, min 0.5). Dedupe keys are `interview_reminder:{schedule_id}:{scheduled_at}` and `application_deadline_reminder:{application_id}:{expires_at}`. Students who disabled the matching category preference are skipped.

## Phase 13 — Coding Practice Lab endpoints

All routes require authentication and operate only on the caller's own submissions/progress. The catalog contains 180 problems across ten topics. Full contract and error semantics: `docs/PHASE_13_CODING_PRACTICE_LAB.md`.

- `GET /api/v1/coding-lab/problems?search=&topic=&difficulty=&status=solved|unsolved&page=&page_size=` — paginated catalog (`page_size` 1–50, default 25). Returns `items` (summary with `signature`, solved/attempts/accepted/last_status) and `meta` (`total`, `page`, `page_size`, `pages`, `total_problems`, `solved_count`, `topics`, `difficulties`). Invalid `status`/`difficulty` returns 400.
- `GET /api/v1/coding-lab/problems/{problem_id}` — detail with prompt, `signature`, up to two public examples (`args`, `expected`, optional `explanation`), details (`approach`, `time_complexity`, `space_complexity`, `tags`, `constraints`, `edge_cases`), `hints_total` and own stats. Hidden `tests` are never returned. 404 for unknown IDs.
- `GET /api/v1/coding-lab/problems/{problem_id}/hints/{index}` — `{problem_id, index, total, hint}`; negative index 400, missing problem/hint 404.
- `POST /api/v1/coding-lab/problems/{problem_id}/run` — body `{language: "python" | "java" | "cpp", code}` (1–20,000 chars). Runs public examples only and returns `language`, `enabled`, `evaluated`, `status`, `passed`, `total`, `runtime_ms`, `error`, `detail`, `outcomes[]` (`index`, `args`, `expected`, `actual`, `passed`, `error`). JavaScript returns 400. Disabled runner returns 200 with `enabled=false`, `status="runner_disabled"`; missing Java/C++ toolchains raise 503 `CODE_RUNNER_UNAVAILABLE`. Rate limit 429 `RATE_LIMITED` with `Retry-After`; capacity 429 `CODE_RUNNER_BUSY`.
- `POST /api/v1/coding-lab/problems/{problem_id}/submit` — body `{language: "python" | "java" | "cpp", code}`. Runs the hidden suite, enforces monthly `coding_submissions_per_month` quota through `check_entitlement` (402 `PLAN_LIMIT_REACHED`), stores the submission/source code and its `language`, and returns `language`, sanitized `results[]` (`{passed, error}` only), `submission`, `solved` and `progress {solved_count, total_problems}`. Hidden inputs, expected outputs, candidate outputs and tracebacks are never persisted or returned. Disabled runner returns 200 `evaluated=false` with no submission/quota use; JavaScript returns 400. Rate limit 429 `RATE_LIMITED`; capacity 429 `CODE_RUNNER_BUSY` / 503 `CODE_RUNNER_UNAVAILABLE` without persistence or quota consumption.
- `GET /api/v1/coding-lab/submissions?problem_id=&status=&page=&page_size=` — own paginated summaries (newest first, default 20, max 50), including `language`; statuses `accepted|wrong_answer|runtime_error|time_limit_exceeded|invalid_submission` (other values 400). Summaries exclude source code and per-test detail.
- `GET /api/v1/coding-lab/submissions/{submission_id}` — own submission detail adding `code`, sanitized `results` and `timed_out`; foreign/unknown IDs return 404.
- `GET /api/v1/coding-lab/progress` — `total_problems`, `solved_count`, `solved_ids` (ordered by problem number), `attempts_total`, `accepted_submissions`, `by_topic[]`, `by_difficulty[]`, `monthly_submissions {plan_code, limit, used, remaining}` and `recent_submissions[]`.

Coding-lab rate limits are separate per-user limiters: run 30/min (`RATE_LIMIT_CODING_RUN_PER_MINUTE`) and submit 15/min (`RATE_LIMIT_CODING_SUBMIT_PER_MINUTE`). Submitted source code is stored for the owner's history detail; test results are reduced to pass/error categories and `timed_out` only.
