# InternIQ BD

AI-powered internship intelligence and preparation platform for Bangladesh.

## What is included
- Next.js student-facing dashboard with a polished responsive UI.
- Student profile workspace for contact details, address, academic and professional information, social links, privacy, profile photo and PDF/DOCX/TXT CV uploads.
- FastAPI backend with JWT authentication, student profile, companies, internships, applications, preparation plans, mock interview sessions and subscription entitlements.
- AI career development (Phase 9): phased career roadmaps, skill-gap analysis, approved learning-resource library, day-by-day study plans, rubric-scored skill assessments and progress tracking. Deterministic by default; an optional OpenAI-compatible provider enriches coaching text only.
- Assessment & Interview Platform (Phase 10): recruiter-created MCQ/technical/coding assessments with hidden keys and test cases, timed student attempts with deterministic grading, restricted Python code runner with static fallback, AI mock interviews with browser voice input/output (transcript text only; no audio stored) and structured interview reports. Recruiter portals include an assessment builder and attempt review.
- University & Campus Integration (Phase 11): admin-approved university career-services accounts, student affiliation verification, published career services, university-only internships that still require admin listing verification, and campus recruitment programs with capacity-managed registration. Derived deterministically with no AI provider involved.
- Communication & Automation (Phase 12): notification centre with unread counts/categories/deep links and per-channel email/WhatsApp delivery records, per-user notification preferences (email, WhatsApp opt-in, category toggles), application-scoped recruiter–student messaging, deterministic interview/deadline reminder sweeps with a single-instance worker, and admin delivery/automation observability. Channels log in dev mode when provider credentials are blank; no AI provider is required.
- Coding Practice Lab (Phase 13): server-backed catalog of 180 DSA exercises with progressive hints, approach/complexity/constraints/edge cases, paginated filters, progress breakdowns and saved Python/Java/C++ submission history. Python, Java and C++ run/submit requests use the restricted server runners when available (Java/C++ require installed server toolchains and have no local fallback); Python falls back to a disposable Pyodide worker when offline or disabled, and JavaScript always runs locally in a browser worker. Includes assessment-centre answer caching, load retry and timeout hardening.
- Admin internship/company management plus an RSS/Atom source registry with manual feed sync, duplicate detection, source provenance and verification queue.
- Subscription-ready Free / Plus / Pro plans. Payment collection is intentionally deferred; plan assignment and entitlement checks already exist.
- PostgreSQL-ready SQLAlchemy models, SQLite fallback for quick local development.
- Seed data for Bangladeshi internship discovery demonstrations.

## Run with Docker
1. Copy `.env.example` to `.env`.
2. Edit `.env` and set unique values for `POSTGRES_PASSWORD` and `JWT_SECRET` (at least 48 characters).
3. Run `docker compose up --build`.
3. Open the web app at http://localhost:3000 and API docs at http://localhost:8000/docs.

Demo logins are created only in development mode (`APP_ENV=development`):
- Student: `student@interniq.bd` / `InternIQ123!`
- Admin: `admin@interniq.bd` / `InternIQ123!`

Never use demo credentials in a deployed environment. Set `APP_ENV=production` to disable demo seeding; production startup applies Alembic migrations before serving.

## Run without Docker
API:
```bash
cd apps/api
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Web:
```bash
cd apps/web
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1` in `apps/web/.env.local` if needed.

## Notes
- Seed content is illustrative sample data, not live verified vacancies. Each listing shows its source and verification status.
- RSS/Atom ingestion is admin-triggered only. Register public HTTPS feeds that you are authorized to use; sync imports at most 100 entries per run, rejects private-network destinations, does not follow redirects, and leaves every imported listing pending verification. Review the source provider's terms and robots policy before registering a feed.
- Payment providers are not connected. Subscription plans, entitlements and usage tracking are ready for later integration.

## Current implementation boundaries
- Preparation plans, career roadmaps and study plans use deterministic rule-based generation by default; an optional OpenAI-compatible provider can enrich coaching text only. RAG retrieval covers approved knowledge documents and verified listings (Phase 5).
- Legacy Practice studio mock-interview answers are scored with a rubric — an external model when configured, otherwise a transparent local heuristic. Phase 10 AI interviews (`/api/v1/ai-interviews`) are scored with a deterministic rubric (relevance, depth, structure, clarity) with an optional LLM coaching note only; report feedback is practice feedback, not a hiring decision or guarantee. Coding questions run in a restricted Python subprocess runner when `CODE_RUNNER_ENABLED` is enabled (default disabled in production) and fall back to static review otherwise; this runner is not a container sandbox. Phase 13 adds a per-process concurrency guard (`CODE_RUNNER_MAX_CONCURRENT`), separate coding-lab run/submit rate limits, and availability-gated Java/C++ practice-lab runners that compile and run candidate code in a temporary directory with API/header allowlists and short timeouts (`CODE_RUNNER_JAVAC`/`CODE_RUNNER_JAVA`, `CODE_RUNNER_CPP_COMPILER`); these are defense-in-depth guards, not container sandboxes.
- AI mock interview voice mode uses the browser Web Speech API when available and stores transcript text and reported timing only — no audio is uploaded or saved. Browsers without speech recognition fall back to typed answers. AI interviews share the legacy monthly `mock_interview` quota.
- Admins can register and manually sync public RSS/Atom feeds from the Internship review screen. Imports are deduplicated by source URL and require verification before publication. This is not a general-purpose crawler; company-specific connectors and scheduled sync jobs remain future work.
- Subscription entitlements and monthly usage limits are enforced. Phase 12 adds `recruiter_messages_per_month` (Free 20 / Plus 150 / Pro 500; student replies are free) and `whatsapp_notifications_per_month` (Free 5 / Plus 60 / Pro 300). Phase 13 adds `coding_submissions_per_month` (Free 60 / Plus 400 / Pro 1500) for server-persisted Python/Java/C++ coding-lab submissions; public-example runs, disabled runner requests and local JavaScript practice are free. Roadmap and study-plan generation share the monthly `ai_plan` quota with preparation plans. No payment is collected and no real payment provider is connected; invoices are not implemented.
- Learning-resource approval is an administrative review gate only; automated link-health checks, reporting workflows and delete endpoints are not implemented.
- Backend tests (85 passed on fresh SQLite and fresh PostgreSQL 19), SQLite and PostgreSQL 19 Alembic upgrade/downgrade cycles through `0013_coding_lab_submissions`, frontend typecheck and production build pass in this build environment; CI also runs `pip-audit`, Bandit and `npm audit` (all clean in this pass). Java/C++ coding-lab runners are availability-gated: the Java runner was exercised with an env-specified OpenJDK install and the generated C++ harness was compiled manually with MSVC BuildTools, while default `g++`/`clang++`/`c++` toolchains are not installed in this environment (so the normal local result for C++ is the explicit `runner_unavailable` response). Phase 11 and Phase 12 browser flows passed on temporary development servers; Phase 13 browser end-to-end interaction, Docker image/Compose builds, live SMTP/WhatsApp provider delivery, real browser speech recognition/TTS and production-stack browser smoke tests still need to be verified.
- University accounts on `/university` are separate from student and recruiter accounts. Campus-only listings are never returned by public discovery, public company profiles, public listing detail or the public AI assistant; they are visible only to verified students of the owning approved university after admin verification. Student verification is a career-services attestation based on submitted details (no documents are uploaded), and campus programs have no payment workflow.

## Role-specific workspaces

InternIQ BD now renders separate navigation and dashboard experiences by account role. Student accounts receive internship discovery and career-preparation tools. Admin accounts receive an administration console for student access, listing moderation and lifecycle, company creation, RSS source management, university approval and manual subscription assignment. University representatives use the dedicated `/university` portal. See [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md).

Student-facing internship discovery only returns verified open listings plus clearly marked sample seed data. Pending, rejected, closed and archived listings are hidden from students.

## Phase 2 security hardening

- JWT signature/header/expiry/issued-at checks and bounded access-token lifetime.
- Production secret validation, strict CORS, basic API throttling and typed mutation payload validation.
- Alembic migration baseline; production container applies migrations and skips demo seed data.
- Rate limiting is process-local for now; deploy Redis/API-gateway enforcement before running multiple workers.

## Product and security documentation

- [Product Requirements Document](docs/PRD.md) — complete product scope, roles, workflows, data model, API map, acceptance criteria and roadmap.
- [Security Design and Operations](docs/SECURITY.md) — current controls, threat boundaries, security requirements and public-beta release gates.
- [Admin Guide](docs/ADMIN_GUIDE.md) — administrator workflows.
- [Dependency Audit](docs/DEPENDENCY_AUDIT.md) — dependency and build verification status.


### Phase 3 content lifecycle

The administrator console supports company edits/archives, internship edits/archives, moderation reasons, reviewer metadata and a manual expired-vacancy sweep. Public discovery supports bounded offset pagination and excludes expired listings. See `docs/API.md`, `docs/DATABASE.md` and `docs/IMPLEMENTATION_PLAN.md` for the full workflow.


### Dependency installation

Backend runtime dependencies are in `apps/api/requirements.txt`; test/security tooling (`pytest`, `httpx`, `bandit`, `pip-audit`) is isolated in `apps/api/requirements-dev.txt`. Install the latter for development/testing. Frontend direct dependencies are pinned to exact versions in `apps/web/package.json`; `package-lock.json` is committed and used by CI and the Docker build via `npm ci`, and `npm audit --audit-level=high` runs in CI.

### Phase 4 — Automated vacancy intelligence

A dedicated `feed_worker` Compose service polls active registered RSS/Atom feeds, applies bounded retries/backoff, records source health, suppresses common URL duplicates and closes expired vacancies. Imported listings remain pending administrator verification. Configure `FEED_SYNC_INTERVAL_MINUTES`, `FEED_WORKER_POLL_SECONDS` and `FEED_STALE_AFTER_HOURS` in `.env`. Run only one worker replica until distributed locking is implemented. See `docs/PRD.md`, `docs/SECURITY.md` and `docs/API.md`.

### Phase 5 AI configuration (optional)

The AI assistant, CV analyzer and interview evaluator work in local fallback mode without an external AI key. To enable an OpenAI-compatible provider, set `AI_BASE_URL`, `AI_API_KEY` and `AI_MODEL` in `.env`, then restart the API:

```powershell
docker compose up -d --force-recreate api
```

Never put the provider key in `NEXT_PUBLIC_*` variables or commit `.env`. CV text is not stored by InternIQ, but it is transmitted to the configured provider; review its retention policy before enabling provider-based CV analysis. See `docs/SECURITY.md` and `docs/API.md`.

## Phase 6 — Production readiness

Phase 6 adds a database readiness probe, baseline security response headers, production CORS checks, a request-size guard, non-root API container execution, CI workflows, and PostgreSQL backup/restore scripts. See `docs/PHASE_6_PRODUCTION_READINESS.md` for release and rollback procedures and known limitations.


## Phase 8 — Application Intelligence

Students upload a CV (PDF/DOCX/TXT; raw text is never stored, only detected skills) and applications are scored against each internship's required skills at apply time. Recruiters get skill-ranked applicants, shortlisting (single and top-N bulk), consented CV download, and per-listing analytics. Every application/interview event emails the candidate and writes an in-app notification. Interviews can be scheduled, rescheduled, cancelled, and confirmed/declined from the recruiter portal (`/company`) and the student dashboard. Email verification, password reset, refresh-token rotation, MFA enrollment, and Redis-backed rate limiting are also wired. See `docs/PHASE_8_APPLICATION_INTELLIGENCE.md`. Local setup: use Python 3.12/3.13 for the venv (the pinned `psycopg` has no Python 3.15 wheel).

## Phase 7 — Recruiter Portal and Search Optimization
Open `/company` to register/sign in as a recruiter. Admins approve company profiles under **Companies & feeds** before recruiters can submit listings. Recruiter-submitted listings still require moderation. Public discovery pages: `/internships`, `/companies`, `/guides`. SEO endpoints: `/robots.txt`, `/sitemap.xml`, `/llms.txt`. Set `NEXT_PUBLIC_SITE_URL` and `NEXT_PUBLIC_API_URL` to your real production domain before deployment. See `docs/PHASE_7_RECRUITER_SEO_AEO.md`.

## Phase 9 — AI Career Development

Students can generate phased career roadmaps for a target role, analyze skill gaps from profile and CV-extracted skills, browse approved resources (Free < Plus < Pro), build day-by-day study plans, take rubric-scored skill assessments and track progress from the **Career roadmap**, **Study plans**, **Assessments**, **Learning library** and **My progress** views. The learning library includes role-tagged free YouTube course searches. Roadmap and study-plan generation share the monthly `ai_plan` quota; skill-gap analysis, resources, assessments and progress do not consume it. Admins manage resources under **Learning resources** (approval is required before students see them; mutations are audited and source URLs must use HTTPS). Development startup seeds approved reference resources and role-tagged YouTube courses; production seeds none. See `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`.

## Phase 10 — Assessment & Interview Platform

- **Assessment centre** (student view): published assessments appear with type, difficulty, duration, points, pass mark, attempts remaining and linked-internship eligibility. Students start or resume timed attempts, answer MCQ options, technical prompts and Python coding questions (starter code, 20,000-character cap), then see score, pass/fail, time-limit flag, per-question feedback, reference answers and attempt history. Assessments linked to an internship unlock only after applying to it. Grading is deterministic: MCQ exact match, technical keyword coverage (75%) + depth (25%), coding hidden-test pass ratio (or static review when the runner is disabled).
- **Coding practice lab** (student view → Assessment centre): 180 original DSA exercises across ten topics with three progressive hints each, approach/time/space complexity, tags, constraints, edge cases, two public examples formatted with named Input/Output lines (and optional Explanation), and starter code for JavaScript, Python, Java and C++, plus typed function signatures, paginated search/filtering, saved server-run submission history and progress breakdowns. Python, Java and C++ Run/Submit use the server runner when enabled and the required toolchain is available (server-side quota, rate limits and hidden tests); Java and C++ have no local browser fallback and report runner unavailability explicitly. Offline/disabled Python falls back to a disposable browser worker that loads Pyodide from jsDelivr; JavaScript always runs in a browser worker. Drafts and cached local solved state stay in the browser. Self-host the Pyodide assets before production if a strict CDN policy applies. This is a practice aid, not a secure sandbox, proctoring feature or graded recruiter assessment. See `docs/PHASE_13_CODING_PRACTICE_LAB.md`.
- **AI interviews** (student view): start text or voice mock interviews for HR, Behavioral, Business or Technical roles at beginner/intermediate/advanced difficulty, optionally linked to an internship. Questions are deterministic and role-aware. The active session offers TTS "Read question aloud", browser speech-to-text with a typed fallback and editable transcript, per-question saves and completion. Reports include overall score, readiness level, relevance/depth/structure/clarity dimensions, STAR signals, voice delivery stats (WPM, speaking time, no audio stored), strengths, improvement areas, next steps, per-question feedback, sample answers and accessible recommended resources. AI interviews share the monthly `mock_interview` quota with the legacy Practice studio.
- **Recruiter assessment builder** (`/company`): verified recruiters create drafts with mixed or single-type questions (MCQ options/correct answer, technical keywords/model answer, coding function name/starter code/hidden test cases JSON), link an assessment to their own internship listing, publish, archive/republish and edit metadata. Questions lock after the first attempt. Attempt lists and per-candidate graded reviews are available in the portal.
- **Code runner safety:** `apps/api/app/code_runner.py` validates Python AST/imports/dunder/attributes/builtins and executes submissions in a subprocess with `-I -S`, minimal environment, a temporary working directory and timeout. For the Coding Practice Lab, `apps/api/app/code_runner_languages.py` compiles Java/C++ candidate code in a temporary directory after Java API/class checks or C++ header/API allowlist checks, runs it with a short timeout and bounded concurrency, and returns `runner_unavailable` when the configured toolchain is missing. These are prototype guards, not container sandboxes: `CODE_RUNNER_ENABLED` defaults to disabled in production (`APP_ENV=production`) unless explicitly enabled.
- **Data/privacy:** migration `0008_assessment_interview_platform` adds `assessments`, `assessment_questions`, `assessment_attempts` and `interview_sessions`. Raw answers/code/transcripts are stored only where needed for grading/review; voice audio is never uploaded or stored. Legacy `/api/v1/interviews/*` endpoints remain unchanged.
- **Reliability (Phase 13):** assessment list/history loading has inline retry, abortable/timeboxed requests, per-attempt local answer drafts restored after pause/reload, and a `beforeunload` warning while an attempt is open. Code-runner capacity failures return explicit 429/503 errors rather than silently replacing server results.
- **Not included:** proctoring/anti-cheat, recruiter score overrides, live audio recording storage, container-isolated code execution and automated rubric calibration. See `docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md` for endpoints, schema, scoring details and verification status.

## Phase 11 — University & Campus Integration

- **University portal** (`/university`): university representatives register (account starts `pending_review`), wait for InternIQ BD admin approval, then sign in to review student verification requests, manage career services, submit campus-only listings and run campus recruitment programs with registration rosters. Pending/unapproved accounts see only their pending status; revoking an approved account blocks management immediately and hides its campus content from students.
- **Student campus hub** (student workspace → **Campus & university**): students submit one active affiliation request to an approved university, track pending/rejected/verified status, correct and resubmit a rejected request, and after approval see that university's career services, verified campus-only internships and published programs. Registration supports capacity limits, duplicate protection, cancellation and re-registration.
- **Admin** (admin console → **Universities**): add a university and its representative account directly (audited as `university.created`), approve or revoke university accounts (audited as `university.verification_changed`), see per-university counts, and continue to verify/reject campus-only listings through internship moderation. Admin overview adds university counts.
- **Visibility and ownership:** campus listings are linked to the owning university (`visibility="university_only"`) and require a verified active partner company; they remain `pending` until admin listing verification, disappear on content edits until re-verified (status-only changes preserve verification), and are excluded from public discovery, company profiles, listing detail and the AI assistant. Students must be verified at the owning approved university to list, open, match, save or apply to them. Cross-university management returns 404. Career services require HTTPS links and valid types/schedules.
- **Data/model:** migration `0009_university_campus_integration` adds `universities`, `university_student_verifications`, `university_career_services`, `campus_programs`, `campus_program_registrations` and `internships.university_id`/`internships.visibility`. No CV/document uploads, payments or AI-provider features are added in this phase. See `docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md` for endpoints, schema, workflows and verification results.

## Phase 12 — Communication & Automation

- **Notification centre** (header bell in the student workspace, `/company`, `/university`-adjacent student pages and `/messages`): unread badge, inbox with category and unread filters, mark read / mark all read, per-channel email and WhatsApp delivery badges, retry for failed or skipped copies, and an **Open** action for deep links. The **Preferences** tab controls email, WhatsApp opt-in with a validated number, and category toggles for application updates, interview reminders and message alerts. In-app notifications are always stored.
- **Channels:** email reuses the existing `SMTP_*` adapter; WhatsApp uses Meta Cloud API when `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_ACCESS_TOKEN` are set. With blank credentials both channels log in `dev_log` mode and deliveries are marked `logged`, not `sent`. Real provider delivery was not exercised here.
- **Messages** (student workspace nav **Messages**, recruiter `/company` panel, and standalone `/messages?thread={id}`): one thread per application with unread counts, replies, close/reopen and a new-message composer over messageable applications. Recruiter messages consume the monthly `recruiter_message` quota (Free 20 / Plus 150 / Pro 500); student replies are free. Message alerts never copy message text into email or WhatsApp.
- **Automations:** `python -m app.notification_worker` (Compose service `notification_worker`, one replica) runs idempotent `interview_reminders` (interviews within `INTERVIEW_REMINDER_HOURS`, default 24) and `application_reminders` (saved/preparing applications closing within `APPLICATION_DEADLINE_REMINDER_DAYS`, default 3). Admins can trigger sweeps manually under **Communication & automations** (audited as `automation.run_triggered`) and retry failed deliveries (audited as `notification.delivery_retried`).
- **Data/model:** migration `0010_communication_automation` adds `notification_preferences`, `notification_deliveries`, `message_threads`, `messages`, `automation_runs` and `notifications.read_at`/`action_url`/`category`/`dedupe_key`, and merges `recruiter_messages_per_month`/`whatsapp_notifications_per_month` into existing plan rows. Phase 12 is deterministic and provider-free by default. See `docs/PHASE_12_COMMUNICATION_AUTOMATION.md` for endpoints, schema, workflows and verification results.

## Phase 13 ? Coding Practice Lab & Hardening

- **Coding lab:** server catalog/detail/hints/run/submit/submissions/progress endpoints under `/api/v1/coding-lab`, plus `CodingLabProgress.tsx` for progress, monthly quota usage and paginated submission history with owned detail views. Hidden tests stay server-side; stored/submitted results are sanitized to `{passed, error}` only.
- **Execution and fallback:** Python, Java and C++ Run use public examples and include actual outputs where the server runner is enabled and available; Submit runs the hidden suite, enforces the monthly `coding_submission` quota and persists the submission and source code with its language for the owner. The runners return `runtime_ms` and bound per-process concurrency with `CODE_RUNNER_MAX_CONCURRENT` (default 4). The coding-lab example captions present named arguments and outputs in LeetCode-style Input/Output form (with Explanation when supplied). Disabled/offline/5xx Python falls back to a local browser worker; Java/C++ never fall back locally and surface disabled/unavailable runner messages; JavaScript stays browser-local. 402 quota and 429 rate-limit/runner-busy errors are surfaced without a local bypass.
- **Assessment reliability:** timed attempts cache drafts per user+attempt in `localStorage`, restore them on resume/reload, warn before unload and remove the cache only after a successful submit; failed load states show retry controls.
- **Data/model:** migration `0013_coding_lab_submissions` adds `coding_lab_submissions` (sanitized result JSON only) and composite indexes; `coding_submissions_per_month` is added to the Free/Plus/Pro plans. The guarded migration was verified on SQLite and PostgreSQL 19 with upgrade ? downgrade to `0012` ? re-upgrade.
- **Security/dependencies:** safe `defusedxml` parsing for RSS/DOCX XML, HTTPS validation for WhatsApp API base URL, Bandit-clean code, upgraded runtime packages, PostCSS 8.5.35 override, `package-lock.json` refresh and CI jobs for `pip-audit`, Bandit and `npm audit`. Full details, endpoints and verification: `docs/PHASE_13_CODING_PRACTICE_LAB.md`.
