# InternIQ BD — Product Requirements Document (PRD)

**Document status:** Living product baseline for the MVP / private beta  
**Product:** InternIQ BD  
**Primary market:** Bangladesh  
**Last updated:** 22 December 2026 — Phase 3 content lifecycle update

## 1. Executive summary

InternIQ BD is a Bangladesh-focused internship discovery, company intelligence and career-preparation platform. It helps university students and fresh graduates find internship opportunities, understand the source and verification status of each listing, prepare for target roles, practise interviews, and track applications. Administrators manage users, companies, opportunities, data sources, verification decisions and subscription entitlements.

The product is currently an MVP foundation. It includes working student, recruiter, university and admin experiences, REST API, database-backed core flows, manual and worker-driven RSS/Atom ingestion, deterministic career/assessment/communication features and subscription quotas. It does **not** yet include payment collection, provider-verified SMTP/WhatsApp delivery in production, a required live LLM, or a production deployment pipeline. These are roadmap items, not current capabilities.

## 2. Product goals and non-goals

### 2.1 Goals
- Provide one reliable place to discover internships in Bangladesh.
- Make vacancy provenance and verification status understandable.
- Support both technical and business internship paths.
- Help students prepare through role-oriented plans and practice.
- Let students track saved and applied opportunities.
- Give administrators controlled moderation and platform operations.
- Establish a secure, auditable foundation for future AI, payments and integrations.

### 2.2 Non-goals for the current MVP
- Guarantee that every listed vacancy is still open or that a student will receive an interview.
- Automatically scrape every company website or bypass access restrictions.
- Provide legally binding career, hiring or compensation advice.
- Collect subscription payments or process refunds.
- Claim that the current starter mock-interview score measures answer correctness.
- Store CVs, identity documents or other private uploads.
- Provide employer self-service accounts or a full applicant tracking system for companies.

## 3. Users, roles and permissions

### 3.1 Student
A student can register and sign in, maintain their own profile, browse public companies and eligible internship listings, save opportunities, manage their own application tracker, generate preparation plans, complete text-based mock interviews, view subscription information and usage.

### 3.2 Administrator
An administrator can access a separate admin workspace, view platform metrics, manage student account status, assign a plan manually, create companies and internship listings, review/verify/reject listings, change listing lifecycle status, register/pause/sync RSS/Atom sources and inspect administrator audit events.

### 3.3 Authorization rules
- Registration creates a student account only. Public registration must never accept a client-selected admin role.
- Student data endpoints derive the owner from the authenticated token; a student cannot select another user ID to access their records.
- Admin endpoints require an admin or superadmin role on the server. Hiding a menu item in the UI is not authorization.
- Suspended accounts cannot sign in or use authenticated endpoints.
- Manual subscription assignment is an administrative entitlement action and is not proof of payment.

## 4. Product modules and functional requirements

### 4.1 Identity and account
- Register with name, email, password and optional department.
- Sign in and retrieve the current account/profile.
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes, never plaintext.
- Account status is controlled by administrators.
- Planned: email verification, forgot/reset password, refresh-token rotation, user-initiated account deletion and session revocation.

### 4.2 Student profile
- View and update university, department, graduation year, interests and skills.
- Profile changes are limited to the authenticated user's profile.
- Planned: profile completeness, CV parsing and private CV upload after secure storage and retention controls exist.

### 4.3 Company directory
- Browse companies and search by company name.
- View company profile and associated internships.
- Admin creates company records with name, industry, website, location and description.
- Admin can edit company details, soft-archive and restore companies. Archiving hides a company from public discovery and archives its open/sample listings. Duplicate merge, company claim/verification and company intelligence history remain planned.

### 4.4 Internship discovery
- Browse eligible listings and filter by keyword, category, location and work mode.
- Listing detail displays company, role, category, location, work mode, stipend, duration, deadline, description, skills, source and verification state.
- Public discovery exposes only verified/open opportunities and clearly labelled sample records.
- Pending, rejected, closed and archived listings are excluded from student discovery.
- Unknown stipend/deadline values must remain “Not disclosed” / “Not specified”; the system must not infer them.
- Each imported listing preserves source name and source URL. Imported records enter pending moderation.
- Public discovery supports bounded offset pagination (`limit`/`offset`) and exposes the total matching count in `X-Total-Count`.
- Admin can edit, archive and update listing lifecycle. Optional ISO-8601 expiry timestamps are stored; public discovery and application creation exclude expired listings. Admin can run an expiry sweep to close due listings.
- Planned: sorting, saved-search alerts, scheduled expiry worker and listing freshness labels.

### 4.5 Application tracker
- A student can save an internship and update their own application status and notes.
- One application record per student/internship pair.
- Planned statuses include saved, preparing, applied, assessment, interview, offer, rejected and withdrawn. The current API supports a basic status field; strict status validation and richer timeline events remain a follow-up.
- Planned: reminders, timeline, attachments and export.

### 4.6 Preparation roadmap
- Student selects a target internship and a duration (1–60 days).
- System creates a starter roadmap using role/skill context.
- Usage is counted against the student's monthly plan quota.
- Current generation is deterministic starter logic, not an LLM. UI and API must not represent it as live generative AI.
- Planned: provider-neutral LLM interface, prompt versioning, structured output validation, evaluation set, safety filters and source-grounded recommendations.

### 4.7 Mock interview practice
- Student starts a text practice session for a role and interview type.
- Student submits answers and can see completion feedback.
- Usage is counted against monthly quota.
- Current score is a completion/answer-length heuristic and is not a measure of correctness, employability or hiring likelihood.
- Planned: transparent role-specific rubrics, structured feedback, calibrated scoring, evaluation tests and optional voice practice only after privacy review.

### 4.8 Learning resources
- Subscription plan model contains a premium-resource entitlement.
- Phase 9 implements an approval-gated learning-resource catalogue in the existing `resources` table: title, category, skill level, access level (free/plus/pro), HTTPS source URL, description, skills, approval state and reviewer metadata.
- Students browse approved resources allowed by their plan (`free` < `plus` < `pro`); skill-gap analysis, roadmaps and study plans recommend approved accessible resources.
- Administrators create, edit and approve/unapprove resources, and mutations are recorded in the admin audit log.
- Not yet implemented: automated link-health checks, content licensing/reporting workflow and a resource delete endpoint.

### 4.9 Subscriptions and usage
- Plans: Free ৳0, Plus proposed ৳199/month, Pro proposed ৳399/month.
- Proposed quotas: Free 2 preparation plans and 2 mock interviews/month; Plus 15 and 12; Pro 60 and 60. Premium resources and advanced feedback are plan entitlements.
- Phase 9 roadmap and study-plan generation share the monthly preparation-plan (`ai_plan`) quota; skill-gap analysis, approved resource browsing/recommendations, skill assessments and progress do not consume monthly quotas.
- Prices and quotas are proposals and may be changed by configuration.
- Current release has no payment gateway. Admin plan assignment is manual and must clearly state that no payment was collected.
- Planned: provider adapter, signed webhook verification, idempotency, payment reconciliation, cancellation/expiry and invoices.

### 4.10 Admin operations and moderation
- Admin dashboard is separate from student dashboard.
- Admin can list students, suspend/reactivate accounts and assign a subscription plan.
- Admin can create companies and listings; newly created listings start pending.
- Admin can edit, verify, reject or return listings to pending; open/close/archive listing lifecycle.
- Rejection/moderation reason, reviewer ID and review timestamp are stored. The reason is visible in the admin listing interface.
- Admin can create, edit, archive and restore companies; company archive is soft-delete and preserves historical records.
- Admin can register, pause, resume and manually sync RSS/Atom sources.
- Admin audit log records key admin mutations: actor, action, entity type/ID, safe detail metadata and timestamp.
- Planned: dual approval for sensitive operations, bulk actions, audit export and scheduled feed/expiry jobs.

### 4.11 Source registry and ingestion
- Only admin-registered HTTPS RSS/Atom feeds are supported in the current MVP.
- Feed registration and each sync validate public DNS/IP destinations; redirects are disabled; standard HTTPS port only; request timeout 12 seconds; response body cap 2 MB; processing cap 100 items.
- Source URL is revalidated at sync time to reduce SSRF/DNS-rebinding risk.
- Entries are deduplicated by source URL and enter pending review; feed text is untrusted input.
- Current sync is manually triggered by an administrator. Scheduled workers, health monitoring, per-source extraction policies and fuzzy duplicate matching are planned.

### 4.12 Assessment and interview platform (Phase 10)
- Verified, active recruiters can create `mcq`, `technical`, `coding` or `mixed` assessments with prompt, points, answer keys, expected keywords, reference answers, starter code and hidden Python test cases; drafts stay private until published and archived assessments are hidden from students.
- Answer keys, expected keywords, reference answers and hidden test cases are never returned to students before submission. Questions lock once any attempt exists, while metadata, timing, pass score, attempt limit, skills and linked internship remain editable.
- Recruiters can optionally link an assessment to their own internship listing; linked assessments are visible and startable only by students with a non-`saved`/non-`withdrawn` application to that listing.
- Students see published eligible assessments with type, difficulty, duration, pass mark, attempt allowance and any active attempt, start or resume a timed attempt, answer MCQ/technical/coding questions, and submit exactly one answer per question. Late submissions are accepted and flagged `time_limit_exceeded`; the browser countdown is advisory.
- Grading is deterministic: MCQ exact match; technical 75% keyword coverage + 25% answer depth; coding pass ratio over hidden test cases in a restricted Python subprocess runner, or a clearly labelled static fallback when `CODE_RUNNER_ENABLED` is false. Production defaults the runner off. Feedback never exposes hidden test inputs/expected values or tracebacks.
- Recruiters can review attempts for their own assessments with per-candidate breakdowns; submitted answers are visible only to the student and the owning recruiter.
- Students can run AI mock interviews (HR, Behavioral, Business, Technical; beginner/intermediate/advanced; text or voice mode; 3–8 questions; optional linked internship). Questions are deterministic and role-aware. Voice mode uses the browser Web Speech API for speech-to-text and text-to-speech read-aloud, with typed fallback and editable transcripts; only transcript text and optional self-reported timing are stored — no audio is uploaded or saved.
- Interview reports include overall score, readiness level, recommendation, optional coach note, four weighted dimensions (relevance 35%, depth 25%, structure 20%, clarity 20%), STAR/structure signals, voice delivery stats (including average WPM against an 80–180 comfortable band), per-question feedback and sample answers, strengths, improvement areas, next steps, accessible recommended resources and a disclaimer. Practice feedback is not a hiring decision or guarantee.
- AI mock interviews share the legacy monthly `mock_interview` quota; validation/not-found failures do not consume quota. Legacy `/interviews/start` and `/interviews/{id}/submit` endpoints and the Practice studio remain unchanged.
- Not included in Phase 10: proctoring/anti-cheat, webcam or audio recording/storage, recruiter score overrides, rubric calibration, container/OS-isolated code execution, question-bank reuse/adaptive testing and recruiter access to student AI interview reports.

## 5. Key user journeys

### 5.1 Student journey
1. Student registers or signs in.
2. Student completes profile information.
3. Student browses companies and internships.
4. Student checks source and verification information.
5. Student saves an opportunity to the tracker.
6. Student generates a role preparation roadmap within quota.
7. Student practises a text mock interview within quota.
8. Student updates application progress and notes.

### 5.2 Admin listing workflow
1. Admin signs in to the admin workspace.
2. Admin creates a company if needed.
3. Admin creates a listing manually or triggers a registered feed sync.
4. New listing enters pending review.
5. Admin checks company/source evidence and listing content.
6. Admin verifies, rejects or leaves pending; decision is audit logged.
7. Verified + open listing becomes visible to students.
8. Admin closes or archives the listing when no longer available; it disappears from discovery.

### 5.3 Admin source workflow
1. Admin selects an existing company.
2. Admin registers a public HTTPS RSS/Atom URL.
3. System validates URL scheme, credentials, port and resolved IP addresses.
4. Admin triggers manual sync.
5. System fetches without following redirects, applies size/time/item limits, parses entries and deduplicates.
6. New entries enter pending moderation; source sync status is updated.

## 6. Information architecture

### Student navigation
Dashboard; Find internships; Companies; Campus & university; AI preparation; Practice studio; AI interviews; My applications; Messages; Career roadmap; Study plans; Assessments; Assessment centre; Learning library; My progress; Account/settings. The header bell opens the notification centre (inbox and notification preferences).

### Admin navigation
Admin overview; Student accounts; Internship management; Companies & feeds; Universities; Learning resources; Subscriptions; Communication & automations; Audit log; AI intelligence; Account/settings.

## 7. Data model overview

- `users`: identity, role, active state and creation timestamp.
- `student_profiles`: university, department, graduation year, interests and skills.
- `companies`: company identity, industry, website, location, description and active/archive state.
- `internships`: role information, source provenance, verification state, lifecycle status, moderator reason/reviewer/time and optional expiry timestamp.
- `applications`: student/internship relationship, status and notes; unique per user/listing.
- `preparation_plans`: owner, target internship, duration and task list.
- `mock_interviews`: owner, role, type, questions, answers, score and feedback (legacy Practice studio, unchanged).
- `assessments`, `assessment_questions`, `assessment_attempts`: Phase 10 recruiter-created assessments with hidden answer keys/test cases, timed attempts and deterministic grading reports.
- `interview_sessions`: Phase 10 AI mock interviews with role/type/difficulty/mode, generated question set (private expected keywords), saved transcript answers and timing, status and stored report; no audio.
- `career_roadmaps`, `study_plans`, `skill_assessments`, `skill_progress`: Phase 9 career development records (roadmap milestones, study tasks, rubric assessments and per-role skill mastery).
- `resources`: approval-gated, plan-gated learning-resource catalogue with reviewer metadata.
- `subscription_plans`: plan catalogue and entitlement JSON.
- `user_subscriptions`: user plan, status, lifecycle and provider metadata.
- `usage_records`: feature usage per user and month.
- `internship_sources`: company feed configuration and latest sync state.
- `admin_audit_logs`: administrator actor, action, entity, details and timestamp.
- `notifications`: in-app notification records with Phase 12 read state (`read_at`), `category`, `action_url`, `dedupe_key` and delivery summary fields. Legacy notification types are unchanged.
- `notification_preferences`, `notification_deliveries`: Phase 12 per-user channel preferences and per-channel (email/WhatsApp) delivery status/attempt/error rows.
- `message_threads`, `messages`: Phase 12 application-scoped recruiter–student conversations and message bodies (1–4000 chars, read state).
- `automation_runs`: Phase 12 reminder sweep observability rows (`run_type`, trigger user, scanned/sent/skipped counts, details).
- `coding_lab_submissions`: Phase 13 server-persisted Python coding-lab submissions (problem, source code, status, pass counts, runtime, sanitized result JSON, timestamps). Hidden tests and raw test outputs are never stored.
- `universities`, `university_student_verifications`, `university_career_services`, `campus_programs`, `campus_program_registrations`: Phase 11 university/campus records; `internships.university_id`/`visibility` mark campus-only listings.

## 8. API and system interfaces

Base API prefix: `/api/v1`.

| Area | Main endpoints | Purpose |
|---|---|---|
| Health | `GET /health` | Service health |
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Identity |
| Profile | `GET/PATCH /students/me` | Current student profile |
| Companies | `GET /companies`, `GET /companies/{id}` | Public company directory |
| Internships | `GET /internships`, `GET /internships/{id}` | Public eligible listings |
| Applications | `POST/GET /applications`, `PATCH /applications/{id}` | Student tracker |
| Preparation | `POST/GET /preparation/plans` | Roadmaps |
| Interviews | `POST /interviews/start`, `POST /interviews/{id}/submit` | Legacy Practice studio sessions |
| AI interviews (Phase 10) | `POST/GET /ai-interviews`, `GET /ai-interviews/{id}`, `POST /ai-interviews/{id}/answers`, `POST /ai-interviews/{id}/complete`, `GET /ai-interviews/{id}/report` | Structured mock interviews and reports |
| Assessments (Phase 10) | `GET /assessments`, `GET /assessments/{id}`, `POST /assessments/{id}/attempts`, `GET /assessments/attempts`, `GET /assessments/attempts/{attempt_id}`, `POST /assessments/attempts/{attempt_id}/submit` | Student assessment attempts and grading |
| Recruiter assessments (Phase 10) | `GET/POST /recruiter/assessments`, `GET/PATCH /recruiter/assessments/{id}`, `GET /recruiter/assessments/{id}/attempts`, `GET /recruiter/assessments/{id}/attempts/{attempt_id}` | Assessment builder and attempt review |
| Subscription | `GET /subscriptions/plans`, `/me`, `/usage` | Plan and quota info |
| Notifications & messaging (Phase 12) | `GET /notifications/me`, `/notifications/me/summary`, `GET/PATCH /notifications/preferences`, `POST /notifications/read-all`, `/notifications/{id}/read`, `/notifications/{id}/retry`; `GET/POST /messages/threads`, `GET /messages/threads/{id}`, `POST /messages/threads/{id}/read`, `POST /messages/threads/{id}/messages`, `PATCH /messages/threads/{id}` | In-app inbox, delivery preferences/retries, recruiter–student threads |
| Admin communication (Phase 12) | `/admin/communication/summary`, `/admin/notifications/deliveries`, `/admin/notifications/deliveries/{id}/retry`, `/admin/automations/run`, `/admin/automations/runs` | Delivery observability, retries and reminder sweeps |
| Coding lab (Phase 13) | `GET/POST /coding-lab/problems*`, `GET /coding-lab/submissions*`, `GET /coding-lab/progress` | Server-backed practice catalog, progressive hints, Python run/submit, progress and history |
| University & campus (Phase 11) | `/universities/*`, `/university/*`, `/campus/*`, `/admin/universities/*`, `/students/me/university-verification` | University portal, student verification and campus content |
| Admin | `/admin/overview`, `/admin/users`, `/admin/companies`, `/admin/internships`, `/admin/sources`, `/admin/audit-logs` | Administration and moderation |

All admin routes require server-side admin authorization. Authenticated routes require a valid bearer access token.

## 9. Non-functional requirements

### Security and privacy
- JWT uses HS256 with signature, fixed header, `iat` and `exp` validation; token lifetime is configurable and capped at 24 hours.
- Production requires a unique JWT secret of at least 48 characters and disables demo account/data seeding.
- CORS uses an explicit origin allowlist; API throttling currently applies 30 auth requests/minute and 180 other requests/minute per source IP in a single process.
- Sensitive mutation endpoints use typed request schemas and enum constraints.
- Alembic owns production schema upgrades; API production startup does not create tables automatically.
- TLS in production; secrets injected through a secret manager/environment, never committed.
- Salted password hashing, strict role checks, owner-scoped data access and admin audit events.
- Validate and constrain all inputs; avoid leaking stack traces or sensitive details.
- CORS allowlist must be explicit in production.
- The current in-process rate limiter is not sufficient for multi-worker deployment; Redis/gateway enforcement, email verification, secure reset flows, admin MFA and refresh-token rotation/revocation remain launch blockers.
- Private data must not be placed in public object storage or logs.

### Reliability and performance
- PostgreSQL is the production relational database; SQLite is for local tests/development only.
- Health endpoint supports orchestration checks.
- Database connection health checks are enabled.
- Public company and internship queries support bounded offset pagination (maximum 100 rows) and `X-Total-Count`; admin company/internship lists are also bounded.
- Planned: structured logs, metrics, alerting, backup/restore tests and worker retry policy.

### Accessibility and responsive design
- Student and admin experiences must work on desktop, tablet and mobile.
- Navigation remains usable at narrow widths; dialogs and actions must be keyboard reachable.
- Planned: formal WCAG 2.2 AA audit, semantic form/error states and screen-reader testing.

### Maintainability
- Modular monolith with domain boundaries; background workers may be extracted later.
- API schemas, migration history, automated tests and documented operational runbooks are required before public launch.

## 10. Analytics and success metrics

Track privacy-conscious aggregate metrics: registration completion, active students, internship detail views, saved-to-applied conversion, application tracker engagement, preparation plan completion, mock practice completion, listing verification time, stale/expired listing rate, feed sync success rate and report/moderation outcomes. Do not expose individual student activity to employers without explicit consent and a documented purpose.

## 11. Acceptance criteria

### Current MVP acceptance
- Students can register/sign in and access their own profile.
- Admin and student navigation/workspaces are role-separated.
- Admin-only endpoints reject unauthenticated/non-admin callers.
- Student discovery hides pending/rejected/closed/archived listings and labels sample data.
- Admin can create/edit/archive/restore companies and create/edit/verify/reject/close/archive internship listings.
- Moderation reason and reviewer metadata are persisted; expired listings can be closed through the admin expiry sweep and are hidden from public discovery.
- Admin can manage student access and plans and manage feed sources.
- Admin mutations are represented in the audit log.
- Public company and internship search support bounded pagination and total-count metadata.
- Student can save/track applications, generate starter preparation plans and submit text mock interviews within plan quotas.
- UI is responsive across mobile/tablet/desktop.

### Public beta release gates
- Alembic migration baseline is configured and the API container applies migrations before serving; future schema changes require reviewed migration scripts.
- Strong production secret validation and rotation procedure.
- Rate limiting and abuse controls on authentication and expensive endpoints.
- Email verification and password reset; session/token revocation strategy.
- Automated CI, dependency/security scanning, API authorization tests and frontend production build.
- Verified, fresh real vacancies with source evidence and moderation reason.
- Backup/restore drill and incident response contact/process.
- Privacy policy, terms, retention/deletion policy and consent flows reviewed.

## 12. Roadmap

1. **Security and operational hardening (Phase 2 baseline implemented):** JWT validation and bounded lifetime, production secret validation, demo-seed disablement in production, CORS allowlist, basic request throttling, typed mutation payloads, Alembic baseline, migration-first Docker startup and security/dependency documentation. Remaining launch work: Redis/gateway rate limiting, MFA, token revocation, email identity flows, CI and security scans.
2. **Content operations (Phase 3 implemented):** company/listing edit and soft archive, moderation reasons/reviewer metadata, expiry filtering and manual expiry sweep, bounded pagination and audit records. Next: scheduled expiry/feed workers, fuzzy duplicate matching, source health and live PostgreSQL CI.
3. **Student experience:** application timeline, reminders, saved filters and accessible UX; learning library and AI career development (roadmaps, study plans, assessments, progress) are delivered in Phase 9; recruiter assessments, timed assessment centre attempts and AI mock interviews with voice/text reports are delivered in Phase 10.
4. **AI preparation:** provider abstraction, rubric-based interview evaluation, RAG knowledge base, source citations, evaluations and safety.
5. **Monetization:** payment provider selection, signed/idempotent webhooks, subscription lifecycle and reconciliation.
6. **Launch:** monitoring, backups, deployment automation, privacy/legal review, penetration test and controlled beta.

## 13. Known limitations and truthfulness rules

- Demo seed listings are not live vacancies.
- No payment is collected in this release.
- Preparation plans, career roadmaps and study plans are deterministic rule-based generators by default; an optional configured LLM provider enriches coaching text only. Scores and structure stay deterministic.
- Mock interview, AI interview and assessment/skill scores are practice rubrics, not measures of correctness, employability or hiring likelihood; assessment grading is deterministic and rule-based.
- Feed collection is automated for administrator-registered RSS/Atom feeds through a single worker replica; arbitrary HTML crawling, multi-worker locking and alert delivery are not implemented.
- Private CV upload (Phase 8) stores files outside the database and never persists raw CV text. Phase 9 provides an approval-gated, plan-gated learning-resource catalogue, but payments/invoices and automated resource link-health checks or reporting workflows are not implemented.
- Phase 10 AI interviews store transcript text and self-reported timing only; no audio is uploaded or stored. Browser speech recognition/TTS availability depends on the browser; typed answers always work. The Python code runner is a restricted AST/subprocess guard, not a container sandbox, and defaults to disabled in production; when disabled, coding answers receive a clearly labelled static review. No proctoring or anti-cheat is implemented.
- A feature must not be described as implemented until its API, UI, tests and operational dependencies are present.


## Phase 3 — Content lifecycle requirements and implementation status

### Company lifecycle
Administrators can create, edit and archive company profiles. Archiving is a soft-delete operation: company and internship history remains in the database, but the company is removed from public discovery and its open/sample listings are archived. Company records are never hard-deleted through the admin interface.

### Internship lifecycle and moderation
Administrators can create, edit, verify, reject, close and archive internship listings. Rejection requires a reason. Each review records the reviewing administrator and timestamp. Moderation history is also represented in the administrator audit log.

### Expiry and freshness
An administrator may provide an ISO-8601 expiry timestamp. Public discovery and application creation reject expired opportunities. An administrator-only expiry sweep marks due open listings closed and records an audit event. Phase 4 adds a dedicated worker that closes expired listings on its polling cycle; public discovery and application creation also independently reject expired listings.

### Search and pagination
Public company and internship endpoints accept bounded `limit` and `offset` parameters and return the total matching count in `X-Total-Count`. Search supports text, category, location and work-mode filters. Admin internship listing supports bounded pagination.

### Phase 3 acceptance status
Implemented: company edit/archive, internship edit/archive, moderation reason/reviewer metadata, expiry filtering and sweep, pagination metadata, audit records and API regression tests. Not yet implemented: fuzzy duplicate matching, scheduled expiry worker, live PostgreSQL CI and end-to-end browser tests.

## Phase 4 — Vacancy intelligence and source trust

### Automated feed collection
- A dedicated API-image worker process polls active, administrator-registered RSS/Atom sources. The Compose deployment runs one worker replica; do not scale this service horizontally until a PostgreSQL advisory-lock/lease mechanism is introduced.
- Each source is scheduled using `next_sync_at`; the default interval is 60 minutes and is configurable. A newly registered source is immediately due.
- Fetches use HTTPS only, public-IP DNS validation, no redirects, a 12-second timeout, a 2 MB response cap and an XML/RSS/Atom content-type allowlist.
- Transient fetch failures are retried up to three times with short exponential backoff. Failed sources receive a longer scheduled retry delay, capped at 24 hours.
- New items are always created as `pending`; automation never publishes a vacancy without administrator verification.

### Duplicate handling and source health
- URLs are canonicalized by lowercasing the hostname, removing fragments and common tracking parameters, and sorting remaining query parameters.
- A SHA-256 fingerprint is stored under a unique nullable database index to prevent duplicate imports across feeds. Exact source URL matching remains as a backward-compatible check for older records.
- Source records retain last attempt, last success, next scheduled run, last HTTP status, item count, consecutive failures and cumulative imports.
- The admin source-health endpoint summarizes healthy, stale, failed, paused and never-synced sources. Staleness is configurable and defaults to 36 hours.

### Scheduled vacancy expiry
- The background worker closes open listings whose configured `expires_at` has passed and writes a system audit event. Public discovery and application creation already exclude expired opportunities, so visibility is protected even if the worker is temporarily unavailable.
- Listing freshness is exposed as `new` (up to 3 days), `recent` (4–14 days) or `older` (over 14 days), based on record creation time. This is a platform freshness indicator, not a claim that the employer has reconfirmed the vacancy.

### Phase 4 acceptance and boundaries
- [x] Separate worker process with configurable polling and source interval.
- [x] Automatic retry/backoff, source-health telemetry and admin source-health summary.
- [x] Canonical URL fingerprints and unique database constraint for duplicate prevention.
- [x] Automatic expiry sweep and system audit trail.
- [x] Imported content remains pending until manual verification.
- [x] Feed tests use mocked responses; no external feeds are contacted during automated tests.
- [ ] Distributed worker lease/locking for multiple replicas.
- [ ] DNS pinning at the actual outbound connection layer and network egress firewall.
- [ ] Fuzzy title/company duplicate detection and real feed alert delivery (email/Slack).
- [ ] Live PostgreSQL concurrency tests and end-to-end browser tests.

## Phase 5 — AI Preparation Intelligence

### Goals
Provide an authenticated career assistant, grounded retrieval over approved platform information, CV-to-role skill-gap feedback, and rubric-based interview evaluation while preserving deterministic behavior when no AI provider credentials are configured.

### Functional requirements
1. Career assistant retrieves context only from administrator-approved knowledge documents and verified/open internship listings.
2. Assistant responses distinguish platform evidence from general guidance and expose retrieved source titles/URLs.
3. CV analyzer accepts pasted CV text, target role and skill requirements; returns matched skills, potential gaps and practical editing advice.
4. CV text is not persisted in InternIQ tables. If a provider is enabled, text is transmitted to that external provider and its retention terms must be reviewed.
5. Interview evaluation scores relevance, role/technical accuracy, evidence, structure and clarity when a provider is configured. The local fallback gives transparent heuristic feedback and must not claim verified correctness.
6. Admins can add knowledge records and approve/unapprove them before retrieval.
7. Admins can inspect request counts by AI feature and provider mode.
8. Provider configuration is backend-only and optional. Missing credentials must not break the application.

### Non-goals / limitations in this release
- No uploaded PDF/DOCX parsing; CV analysis accepts pasted text only.
- No embeddings/vector database; retrieval is lexical and deterministic.
- No real token/currency billing telemetry or provider-side cost reconciliation.
- No automatic web crawling of external career content.
- No claim that AI output is factual or hiring advice; users must verify important details.
- No LLM configured by default. A real provider requires operator-supplied credentials.

### Acceptance criteria
- Authenticated access enforced on AI endpoints; admin-only knowledge controls and usage report.
- RAG excludes unapproved content and non-verified/closed internships.
- Provider secrets are never returned to the client.
- CV text is absent from persistent application records.
- Local fallback works with no provider credentials.
- AI provider failures return a safe error without exposing secrets or raw upstream details.
- Automated tests cover retrieval, authentication, fallback assistant and CV skill matching.

### Monthly AI usage limits
- Free: 10 career assistant requests and 2 CV analyses per month.
- Plus: 60 career assistant requests and 10 CV analyses per month.
- Pro: 250 career assistant requests and 30 CV analyses per month.
These are application-level request quotas. They do not represent provider token or currency billing.

## Phase 6 — Non-functional requirements

The platform must expose liveness and database readiness separately; enforce production HTTPS-origin CORS configuration; return baseline browser security headers; cap request bodies; run application containers without root; retain auditable admin operations; and provide repeatable CI, backup, restore, and rollback procedures. Production readiness does not imply security certification.


## Phase 7 — Recruiter Portal and Discoverability
- Recruiter accounts can register company profiles that remain inactive until admin verification.
- Approved recruiters can submit and edit internship listings; edits reset moderation to pending.
- Recruiters can review applications for their own company and update candidate stages. Cross-company access is denied.
- Public SEO pages expose verified live internships and company profiles, with canonical metadata, sitemap, robots rules and Schema.org structured data.
- AEO guide and llms.txt describe platform scope and trust labels.

## Phase 10 — Assessment & Interview Platform

- Verified active recruiters manage assessments (`mcq`, `technical`, `coding`, `mixed`) from the `/company` portal: create drafts, edit, publish, move to draft or archive, link to their own listings, and review attempts/results. Pending/unverified recruiters are blocked (403), and cross-company access returns 404 or 400 as appropriate.
- Published assessments are visible to eligible students in **Assessment centre**; linked assessments require an active application (`saved` and `withdrawn` do not count). Students can start or resume a timed attempt, submit all answers, and review deterministic per-question feedback and attempt history. `max_attempts` is enforced; late submissions are accepted and flagged.
- Hidden answer keys, expected keywords, reference answers and test cases never appear in student responses before submission. After submission, feedback includes the correct option/explanation for MCQ, keyword model answer for technical, and sanitized coding review/reference solution.
- Phase 10 AI mock interviews are available in **AI interviews** with text and browser voice input/output; legacy Practice studio endpoints remain unchanged. Reports use a deterministic rubric with an optional LLM `coach_note` generated only from aggregate scores and missing keywords (never raw answers) when a provider is configured.
- Submission of an assessment notifies the assessment creator; assessment submissions and AI interview reports write `AIUsageLog` rows (`recruiter_assessment`, `ai_mock_interview_report`). Full details, schema, grading and verification status: `docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md`.

## Phase 11 — University & Campus Integration

- University career-services representatives register at `/university`; the account and linked university stay pending until an InternIQ BD admin approves them. Admins can also add a university together with its representative account directly from the Universities section (optionally approving it immediately; audited as `university.created`). Admin approval/revocation is audited (`university.verification_changed`); revoking blocks management and hides campus content immediately.
- Students submit one active affiliation verification request to an approved university from **Campus & university**. Universities review requests only for their own institution; approval sets the student's profile university and unlocks campus content; rejection includes a reason and allows editing/resubmission.
- Approved universities publish career services (workshop, advising, resource, event; HTTPS links and ISO schedules validated), manage campus-only internship listings (verified partner companies only; admin listing verification required; content edits reset verification) and run campus recruitment programs (draft/published/closed/archived, capacity and registration rules, rosters).
- Campus-only listings are excluded from public discovery, public listing detail, company profiles and the AI assistant, and are accessible only to verified students of the owning approved university for listing/detail/match/application actions. Cross-university management and review return 404.
- Phase 11 is deterministic and provider-free; it adds no document uploads, payments, attendance check-in or AI-provider calls. Full endpoints, schema, workflows, tests and verification results: `docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md`.

## Phase 12 — Communication & Automation

- **Notification centre:** a header bell with unread count opens an inbox (category/unread filters, mark read/all read, delivery status badges, retry, deep links) and a preferences tab (email on/off, WhatsApp opt-in with validated `+digits` number, category toggles for application updates, interview reminders and message alerts). Every in-app notification is stored even when external channels are disabled.
- **Delivery channels:** email copies use the existing SMTP adapter; WhatsApp copies use Meta Cloud API when `WHATSAPP_PHONE_NUMBER_ID`/`WHATSAPP_ACCESS_TOKEN` are configured. With blank credentials both channels work in `dev_log` mode (`logged`, not `sent`); failures never break the calling workflow and can be retried by the owner or an admin. The `whatsapp_notification` quota (Free 5 / Plus 60 / Pro 300) is enforced through `check_entitlement`; over-quota copies are recorded as `skipped` and can be retried after upgrade.
- **Messaging:** application-scoped single-thread conversations between the applicant and the recruiter company owner, with unread counts, mark-read, replies, close/reopen, a **Messages** student view, a recruiter panel in `/company` and a standalone `/messages?thread=` route. Applications in `saved`/`preparing`/`withdrawn` cannot start threads. Recruiter messages consume the `recruiter_message` quota (Free 20 / Plus 150 / Pro 500); student replies are free. Message notifications never copy message text.
- **Automations:** deterministic, idempotent reminders for upcoming `scheduled`/`confirmed` interviews (within `INTERVIEW_REMINDER_HOURS`, default 24) and closing `saved`/`preparing` applications (within `APPLICATION_DEADLINE_REMINDER_DAYS`, default 3), recorded in `automation_runs` and run by the single-replica `notification_worker` service or an audited admin trigger. Admin **Communication & automations** exposes counts, channel modes, automation run history and delivery retry.
- **Limits:** no payment changes, WhatsApp templates/webhooks/receipts, attachments, real-time websocket updates, message moderation/reading by admins or multi-replica worker lease. Real SMTP and WhatsApp provider delivery was not exercised in this environment. Full endpoints, schema, workflows, tests and verification results: `docs/PHASE_12_COMMUNICATION_AUTOMATION.md`.

## Phase 13 ? Coding Practice Lab & Hardening

- **Coding practice lab:** 100 server-catalogued DSA problems across ten topics with three progressive hints each, approach/time/space complexity, tags, constraints, edge cases, public examples, JavaScript/Python starter code, paginated search/filtering, server-persisted Python submissions with sanitized per-test results and progress breakdowns. Python runs against public examples and submits against hidden tests when the server runner is enabled; disabled/offline fallback runs locally in a browser worker (Pyodide for Python, loaded from jsDelivr). JavaScript always runs locally. Drafts and cached solved state remain per user in browser storage.
- **Quotas, limits and reliability:** monthly `coding_submissions_per_month` (Free 60 / Plus 400 / Pro 1500) is consumed only by persisted server submissions; separate per-user run (30/min) and submit (15/min) limiters return 429 with `Retry-After`, and runner capacity failures return 429/503 without saving submissions or quota. The restricted Python runner bounds per-process concurrency (`CODE_RUNNER_MAX_CONCURRENT`, default 4) and returns `runtime_ms`. Assessment centre attempts cache drafts locally across pause/reload with a `beforeunload` warning and inline load retry.
- **Data/privacy:** migration `0013_coding_lab_submissions` adds `coding_lab_submissions` with composite indexes; saved source code is visible only to its owner, and hidden tests/inputs/expected outputs/candidate outputs/tracebacks are never returned or stored. No audio/document/CV data or AI provider is added.
- **Security/dependencies:** defusedxml for RSS/DOCX XML, HTTPS validation for WhatsApp API base URL, upgraded Python packages, PostCSS 8.5.35 override, refreshed lockfile, and CI `pip-audit`/Bandit/`npm audit`. The Python runner remains a restricted subprocess guard, not a container sandbox; production should keep it disabled or run it in an isolated, resource-limited execution service. Full details: `docs/PHASE_13_CODING_PRACTICE_LAB.md`.
