# InternIQ BD Implementation Roadmap

## Phase 1 — Core platform and role separation
- Student discovery, applications, preparation plans and mock interview starter workflow.
- Separate admin dashboard and moderation controls.
- Company/internship/source management and administrator audit trail.
- Responsive web layout.

## Phase 2 — Security hardening and migration baseline (current)
- [x] JWT header/signature/expiry/issued-at validation and bounded token lifetime.
- [x] Production secret validation; production demo seeding disabled.
- [x] CORS allowlist and basic API request throttling.
- [x] Typed validation for sensitive admin/application mutation payloads.
- [x] Alembic baseline and migration-first Docker startup.
- [x] Security and dependency documentation updated.
- [ ] Redis/gateway rate limiting for multi-worker deployment.
- [ ] Admin MFA, password reset, token revocation/refresh rotation.
- [ ] Run full vulnerability and container scans.

## Phase 3 — Data integrity and content lifecycle (implemented)
- [x] Add a forward migration for company activation, moderation metadata and internship expiry fields.
- [x] Add offset pagination and `X-Total-Count` headers to public company and internship discovery endpoints.
- [x] Add company edit and soft-archive workflows; archiving a company archives its open/sample listings.
- [x] Add internship edit and archive workflows with administrator audit records.
- [x] Capture moderator, review timestamp and rejection/moderation reason.
- [x] Add explicit expiry timestamps, public expiry filtering and an admin expiry sweep endpoint.
- [x] Add regression tests for content lifecycle, pagination, moderation and authorization.
- [ ] Add automated PostgreSQL integration tests and migration upgrade/downgrade CI against a real PostgreSQL service.
- [ ] Add fuzzy/semantic duplicate matching for imported opportunities; URL deduplication currently remains the ingestion baseline.

## Phase 4 — Vacancy ingestion and trust
- [ ] Scheduled feed sync worker with retry/backoff and distributed locking.
- [ ] Feed health dashboard, last-success timestamps and alerting.
- [ ] Strong outbound network isolation and parser resource controls.
- [ ] Source attribution, freshness labels and expired-vacancy detection.

## Phase 5 — AI preparation
- [ ] Provider abstraction and secure key management.
- [ ] RAG over approved role/skill resources with source citations.
- [ ] Rubric-based interview evaluation; never equate answer length with correctness.
- [ ] Evaluation dataset, safety tests and cost/usage monitoring.

## Phase 6 — Billing and launch readiness
- [ ] Payment provider sandbox and webhook signature verification.
- [ ] Subscription state machine, idempotency and reconciliation.
- [ ] Privacy policy, retention/deletion and user support workflows.
- [ ] Monitoring, backups/restore drills, CI/CD and staged production release.

## Phase 4 — Vacancy intelligence and trust (implemented baseline)
- [x] Add a dedicated worker container that polls active registered feeds on a configurable schedule.
- [x] Retry transient fetch failures up to three times; schedule subsequent retries with exponential backoff capped at 24 hours.
- [x] Add source health telemetry: last success, next sync, last HTTP status, feed item count, consecutive failures and cumulative imports.
- [x] Add an administrator source-health summary and manual due-feed batch sync endpoint.
- [x] Canonicalize URLs and store unique SHA-256 fingerprints to suppress duplicates across feeds.
- [x] Restrict feed content types, timeouts, redirects, response size and per-run entry count.
- [x] Automatically expire due vacancies in the worker and record system audit events.
- [x] Expose a freshness label based on listing age; labels do not imply employer reconfirmation.
- [ ] Add distributed worker lease/locking before scaling beyond one worker replica.
- [ ] Add connection-level DNS pinning/egress firewall, fuzzy duplicate matching and outbound alert delivery.
- [ ] Add live PostgreSQL integration/concurrency tests, CI scans and browser end-to-end tests.

## Phase 5 — AI Preparation Intelligence

- [x] Optional OpenAI-compatible provider adapter with timeout and deterministic fallback.
- [x] Lexical RAG over approved knowledge documents and verified/open internships.
- [x] Authenticated career assistant API and student UI.
- [x] Pasted-text CV skill-gap analyzer with non-persistence of CV text.
- [x] Rubric-based interview feedback with local heuristic fallback.
- [x] Admin knowledge approval and usage-count endpoints.
- [x] Database migration, environment documentation, security/PRD/API updates.
- [ ] Semantic embedding/vector retrieval (future phase).
- [ ] CV PDF/DOCX extraction and secure upload lifecycle (future phase).
- [ ] Provider token/currency cost reconciliation and automated evaluation benchmark (future phase).

## Phase 6 — completed baseline

Completed: database-aware readiness probe, browser security headers, strict production CORS validation, configurable request-body size guard, non-root API container, CI workflows, backup/restore scripts, and deployment/rollback documentation. Remaining launch gates are listed in `PHASE_6_PRODUCTION_READINESS.md`.


## Phase 7 delivered
Recruiter registration, company approval, recruiter listing and applicant workflows, recruiter dashboard, company verification controls, SEO metadata, crawlable index/detail pages, sitemap, robots, structured data, AEO FAQ guide and llms.txt. Remaining launch work is documented in `PHASE_7_RECRUITER_SEO_AEO.md`.

## Phase 8 delivered — Application intelligence
- [x] CV upload (PDF/DOCX/TXT, ≤10 MB) with skill extraction; raw CV text is never stored.
- [x] Deterministic profile+CV skill matching stored on each application at apply time.
- [x] Recruiter skill-based ranking, shortlist toggle and top-N bulk shortlist.
- [x] Student/recruiter/admin application analytics.
- [x] Email + in-app notifications for application and interview events, with retry.
- [x] Interview scheduling, rescheduling, cancellation and candidate confirm/decline.
- [x] Fixed dormant Phase 8 stubs: email identity flows, refresh-token rotation, MFA verification (was accepting any code), Redis-backed rate limiter.
- [ ] Payments/invoices and learning-resources endpoints (spec retained in `PHASE_8_MONETIZATION_IDENTITY.md`; needs provider sandbox). Payment/invoice work remains open; learning resources are delivered in Phase 9 below.
- [ ] MFA enforcement on sensitive admin actions; CV virus-scan hook and retention sweeps.

## Phase 9 delivered — AI career development

- [x] Personalized career roadmaps (2–24 week horizons, 2/3/4+ phases, milestone completion, pause/resume/complete).
- [x] Explainable skill-gap analysis from profile, CV-extracted skills and tracked progress, with prioritized gaps.
- [x] Approved, plan-gated learning-resource library and ranked recommendations; admin create/edit/approval with audit logs and HTTPS validation.
- [x] Day-by-day AI study plans with learn/practice/build rotation, checkpoints, task toggles and progress updates.
- [x] Deterministic rubric-scored skill assessments with hidden answer keys, per-question feedback and resource suggestions.
- [x] Consolidated progress view (roadmaps, milestones, study tasks, assessments, skill mastery).
- [x] Deterministic-first generators with optional LLM enrichment for coaching text only; roadmap/study-plan generation shares the monthly `ai_plan` quota.
- [x] Migration `0007_career_development` (guarded), Phase 9 tests, student/admin UI and documentation.
- [ ] Payments/invoices remain unimplemented; resource link-health checks, reporting workflow, delete endpoint and assessment resume UI are follow-ups.

## Phase 10 delivered — Assessment & Interview Platform

- [x] Recruiter-created assessments (`mcq`, `technical`, `coding`, `mixed`) with hidden answer keys/test cases, publish/archive workflow, listing-linked eligibility and question lock after attempts.
- [x] Timed student assessment attempts with resume, attempt limits, late-submit flag, deterministic grading (exact MCQ; keyword coverage + depth; hidden-test pass ratio), per-question feedback and history.
- [x] Restricted Python code runner with AST/builtin/attribute allowlists, isolated-flag subprocess, timeout and temp directory; static fallback when disabled; production defaults disabled.
- [x] AI mock interviews (HR/Behavioral/Business/Technical; text/voice) with deterministic question generation, browser TTS + speech-to-text and typed fallback, per-question saves, deterministic four-dimension reports, voice delivery metrics, recommended resources and optional aggregate-only LLM coach note.
- [x] Shared `mock_interview` quota with legacy Practice studio; quota-preserving validation failures; usage log rows; creator notification on assessment submission.
- [x] Migration `0008_assessment_interview_platform` (guarded), six Phase 10 test functions, student Assessment centre / AI interviews views and recruiter assessment builder/attempt viewer in `/company`.
- [x] Documentation updated across API, database, PRD, admin guide, security and Phase 10 spec; 54 backend tests pass; SQLite migration cycle, compileall, typecheck and production build pass.
- [ ] Follow-ups: production code execution in a container/OS sandbox, browser end-to-end/real microphone verification, proctoring/anti-cheat, recruiter score override, and survey/adaptive question bank (no `question_bank` table yet). `0008` and the Phase 10 tests passed as part of the later PostgreSQL 16 migration/test runs.

## Phase 11 delivered — University & Campus Integration

- [x] Admin-approved university accounts linked 1:1 to `universities`, public approved-university directory, admin approval/revocation with audit log and overview counts, and role isolation.
- [x] Student affiliation verification workflow (single active request, cross-university isolation, reject/resubmit, approval updates profile, notifications).
- [x] University career services CRUD with service types, HTTPS URL validation, schedule parsing, publish/unpublish and student visibility for the verified university only.
- [x] Campus-only internship listings tied to the owning university and a verified partner company, pending admin listing verification, content-edit re-verification, public-surface exclusion, and verified-student-only listing/detail/match/application access.
- [x] Campus recruitment programs with validation, draft/published/closed/archived workflow, capacity, duplicate/cancel/re-register handling, ended/closed enforcement, owner-scoped rosters and notifications.
- [x] Migration `0009_university_campus_integration` (guarded; SQLite batch mode for `internships` FK columns), `/university` portal, student **Campus & university** view, admin **Universities** console, root university login redirect and admin overview cards.
- [x] Documentation updated across README, build status, API, database, PRD, admin guide, security and Phase 11 spec; 59 backend tests pass; compileall, SQLite migration cycle, typecheck and production build pass.
- [x] Follow-up verification: PostgreSQL 16 migration cycle passed for `0009_university_campus_integration` (and the full suite passed against PostgreSQL 16); live browser flow (university registration → admin approval → student verification → career service publication → student view) passed; `/favicon.ico` 404 fixed with `apps/web/app/icon.svg`.
- [ ] Follow-ups: document-based verification provider, program payment/attendance workflows and careers-services analytics.

## Phase 12 delivered — Communication & Automation

- [x] Notification inbox metadata (`read_at`, `action_url`, `category`, `dedupe_key`) with the existing `/api/v1/notifications/me` list shape preserved and legacy notification types unchanged.
- [x] Per-user notification preferences (email, WhatsApp opt-in with normalized `+digits` number and opt-in timestamp, category toggles) with 422 validation and no partial side effects.
- [x] Per-channel delivery records (`email`/`whatsapp`; `queued|sent|logged|failed|skipped`) and retry by owner (`POST /notifications/{id}/retry`) or admin (`POST /admin/notifications/deliveries/{id}/retry`, audited `notification.delivery_retried`).
- [x] WhatsApp adapter: Meta Cloud API when credentials are configured, otherwise `dev_log` (`logged`); email reuses the existing SMTP/dev-log adapter.
- [x] Entitlements moved to `apps/api/app/entitlements.py` with `recruiter_messages_per_month` (20/150/500) and `whatsapp_notifications_per_month` (5/60/300); over-quota WhatsApp copies are `skipped` and retryable after upgrade; recruiter messages are metered and student replies are free.
- [x] Recruiter–student messaging: one application-scoped thread, messages (1–4000 chars), unread/read state, close/reopen, message notifications without copying message text, student **Messages** view, recruiter panel, standalone `/messages` route.
- [x] Deterministic automations: idempotent `interview_reminders` and `application_reminders` sweeps, `automation_runs` observability, audited admin trigger `automation.run_triggered`, single-instance `notification_worker` service and `run_once()`.
- [x] Admin **Communication & automations** console and admin APIs (summary, delivery list/filters/retry, automation run/list).
- [x] Migration `0010_communication_automation` (guarded, SQLite batch mode, plan-entitlement backfill, full downgrade), eight Phase 12 tests, docs updated across README, build status, API, database, PRD, admin guide, security and Phase 12 spec.
- [x] Verification: compileall, 67 backend tests on fresh SQLite and PostgreSQL 16 (extended to 68 on fresh SQLite after adding the admin Add-university test), SQLite and PostgreSQL 16 `upgrade head` → `downgrade 0009` → `upgrade head` cycles, `npm run typecheck` and `npm run build`.
- [ ] Follow-ups: real SMTP/Meta Cloud API delivery verification, multi-replica worker lease, WhatsApp templates/webhooks/receipts, message attachments/real-time updates, payment provider integration; Phase 12 live browser flow passed on temporary dev servers (see build status), while production/Compose browser smoke tests, worker poll-loop run and real provider delivery remain outstanding.
