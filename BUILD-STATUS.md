# InternIQ BD — Phase 12 Build Status

## Included

Phases 1–11 plus **Phase 12 Communication & Automation**: multi-channel
notifications (in-app inbox, optional email and WhatsApp copies), per-user
preferences, application-scoped recruiter–student messaging, deterministic
interview/deadline reminder sweeps with a single-instance worker, and admin
communication observability. See
`docs/PHASE_12_COMMUNICATION_AUTOMATION.md`.

- Notifications: every `notify()` call writes one in-app `Notification` row
  with `category`, `action_url`, read state and an optional `dedupe_key`.
  External copies follow `NotificationPreference` (email on/off, WhatsApp
  opt-in + normalized number, category toggles) and are recorded as
  `NotificationDelivery` rows (`email`/`whatsapp`, statuses
  `queued|sent|logged|failed|skipped`). Provider failures never break the
  calling workflow.
- Channels: email reuses the existing SMTP adapter; WhatsApp uses Meta Cloud
  API when `WHATSAPP_PHONE_NUMBER_ID` + `WHATSAPP_ACCESS_TOKEN` are set
  (`cloud_api`, status `sent`) and otherwise logs messages in `dev_log` mode
  (status `logged`). Numbers are normalized to `+digits` (BD local `01…` →
  `+880…`). Real provider delivery was not exercised here.
- Inbox/preferences API: `GET /api/v1/notifications/me` (existing list shape
  plus deliveries/category/read/action fields; `limit`, `category`,
  `unread_only`), `GET /notifications/me/summary`,
  `GET|PATCH /notifications/preferences`, `POST /notifications/read-all`,
  `POST /notifications/{id}/read`, `POST /notifications/{id}/retry`.
- Messaging: one `MessageThread` per application with messages, unread
  tracking, mark-read, close/reopen and a New-message composer over
  applications in messageable statuses (`saved`, `preparing`, `withdrawn` are
  blocked with 409). Recruiter messages consume the new `recruiter_message`
  monthly quota (Free 20 / Plus 150 / Pro 500); student replies are free.
  Message notifications never copy message text; students are linked to
  `/messages?thread={id}`, recruiters to `/company`.
- Quotas: `apps/api/app/entitlements.py` now owns `PLANS` and
  `check_entitlement`; Phase 12 adds `recruiter_messages_per_month` and
  `whatsapp_notifications_per_month` (Free 5 / Plus 60 / Pro 300). Over-quota
  WhatsApp copies are recorded as `skipped` and can be retried after upgrade.
- Automations: `interview_reminders` (scheduled/confirmed interviews within
  `INTERVIEW_REMINDER_HOURS`, default 24) and `application_reminders`
  (saved/preparing applications on open/sample listings with `expires_at`
  within `APPLICATION_DEADLINE_REMINDER_DAYS`, default 3), both idempotent via
  dedupe keys and recorded in `automation_runs`.
  `python -m app.notification_worker` runs both sweeps on a poll interval as
  `scheduled_sweep`; admins can trigger runs via `POST
  /api/v1/admin/automations/run` (audited `automation.run_triggered`).
- Admin operations: `GET /api/v1/admin/communication/summary`,
  `GET /api/v1/admin/notifications/deliveries`,
  `POST /api/v1/admin/notifications/deliveries/{id}/retry` (audited
  `notification.delivery_retried`), `GET /api/v1/admin/automations/runs`.
- Frontend: `NotificationCenter.tsx` (bell + unread badge, inbox filters,
  mark read/all read, delivery badges, retry, preferences form),
  `MessagesPanel.tsx` (student/recruiter threads, replies, close/reopen, new
  message), `AdminCommunication.tsx` (admin console **Communication &
  automations**), standalone `/messages` route, and integration into the
  student workspace, `/company` recruiter portal and admin nav.
- Migration `0010_communication_automation` adds `notification_preferences`,
  `notification_deliveries`, `message_threads`, `messages`,
  `automation_runs` and `notifications.read_at`/`action_url`/`category`/
  `dedupe_key` with guarded operations, SQLite batch mode, plan-entitlement
  backfill and full downgrade.

Earlier Phase 11 scope remains included: verified university career-services
accounts, student affiliation verification, published career services,
university-only internship listings under admin verification, and campus
recruitment programs with capacity-managed registrations. Deterministic and
provider-free. See
`docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md`.

- University accounts: `/api/v1/universities/register` creates a
  `university`-role user and linked university in `pending_review` state;
  duplicate email and case-insensitive duplicate name return 409, website must
  start with `https://` or `http://`, and description requires 30+ characters.
  Only admins (`GET /api/v1/admin/universities`,
  `POST /api/v1/admin/universities` to add a university + representative
  account, and `PATCH /api/v1/admin/universities/{id}/verification`) can
  create, approve or revoke; creation is audited as `university.created` and
  verification changes as `university.verification_changed`, and admin
  overview includes university/pending counts.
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
  `CODE_RUNNER_ENABLED=true` — **68 passed** (60 prior phases, including 6
  Phase 11 tests, + 8 Phase 12 tests in `tests/test_phase12.py`). The same
  suite passed against a fresh PostgreSQL 16 database (`67 passed` before the
  admin Add-university test was added; PostgreSQL re-run of the 68-test suite
  was not repeated for this small addition). Phase 11 now also covers direct
  admin creation of a university + representative account (403 for non-admins,
  validation, duplicates, immediate approval vs pending, representative login,
  public visibility and `university.created` audit). Phase 12 tests cover
  preference validation/WhatsApp opt-in, multi-channel delivery + read + retry,
  category gating, WhatsApp quota + upgrade retry, messaging flow/isolation,
  recruiter message quota with free student replies, interview/deadline
  automations with dedupe and worker sweep, and admin communication
  observability + retry.
- `python -m compileall apps/api/app apps/api/alembic` — passed.
- Alembic fresh SQLite cycle: upgrade to head
  (`0010_communication_automation`), downgrade to
  `0009_university_campus_integration`, re-upgrade to head — passed. All five
  Phase 12 tables and the four `notifications` columns/indexes were created,
  dropped and re-created.
- Alembic PostgreSQL 16 cycle (Docker `interniq_pg_verify`): `upgrade head` →
  `downgrade 0009_university_campus_integration` → `upgrade head` — passed,
  ending at `0010_communication_automation (head)`. The Phase 11 (`0009`) cycle
  and `0008` through `0009` upgrade had passed on the same PostgreSQL database.
  `alembic/env.py` widens `alembic_version.version_num` to `VARCHAR(128)` on
  PostgreSQL inside an explicitly committed transaction (revision IDs are
  unchanged).
- `npm run typecheck` and `npm run build` — passed (includes `/university` and
  `/messages`).
- Phase 11 live browser flow against temporary API/web servers passed
  (university registration → admin approval → student affiliation request →
  university approval → career service publication → student view); the only
  console errors were `/favicon.ico` 404s, fixed by adding
  `apps/web/app/icon.svg`. The admin **Universities → Add university** form was
  also verified live later (form submit created and approved a university +
  representative account, refreshed counts and showed the representative
  email).
- Phase 12 live browser flow against temporary API/web servers (ports 8012 /
  3012, separate temporary SQLite DB, stopped afterwards) passed: student
  notification bell/inbox with delivery badges, preferences validation
  (enabling WhatsApp without a number returned the expected 422 message, then
  `01712345678` normalized to `+8801712345678` and saved), student-started
  thread on an interview-stage application, recruiter reply with quota metering,
  message alerts omitting message text, notification **Open** deep link
  refreshing the active thread and clearing unread state, standalone
  `/messages?thread=…` route, close/reopen thread, admin **Communication &
  automations** summary/filters, manual sweep run (`sent 1/1`) and repeat run
  (`skipped 1`, deduped), simulated failed email delivery retry (toast `logged`,
  failed count 1 → 0) and audit entries `automation.run_triggered` /
  `notification.delivery_retried`. An in-browser issue found during this run —
  clicking a message notification while the same thread was already selected
  did not reload/mark it read, and notification deep links relied on a 60 ms
  timer — was fixed by passing the initial thread ID and reloading the thread
  on an `interniq:open-thread` event; typecheck/build and the deep-link flow
  were re-verified afterwards.
- Local venv note: use Python 3.12/3.13 (`py -3.13 -m venv .venv`). The
  previously created Python 3.15 venv could not install
  `psycopg[binary]==3.2.6` (no cp315 wheel) and has been recreated on 3.13.

## Not verified here

- Docker image builds were not run in this environment (Docker Desktop was
  available for the PostgreSQL 16 verification container; the Compose stack
  including the new `notification_worker` service was not built or started).
  `docker-compose.yml` includes `redis`, the notification worker and a
  persistent CV volume; both `feed_worker` and `notification_worker` still
  need single-replica operation.
- Real SMTP delivery and real Meta WhatsApp Cloud API delivery — both channels
  are verified only in `dev_log` mode (status `logged`) with mocked failure
  paths in tests. Stripe payments/invoices remain **unimplemented**; plan
  assignment is a manual admin action. Learning resources are implemented in
  Phase 9 with approval and plan gating, but without delete/reporting
  workflows or automated link-health checks.
- MFA enforcement on sensitive admin actions (enrollment works; gating is a
  follow-up to avoid admin lockout before rollout).
- Real microphone speech recognition and browser TTS were not exercised in a
  live browser; typed fallback paths are implemented. Phase 12 browser flow was
  run in development mode against a temporary API; a production build/Compose
  stack browser smoke test and the `notification_worker` poll loop were not run
  live.
- Live LLM enrichment path (`AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL`) was not
  exercised against a real provider in Phase 9 or Phase 10 verification
  (Phase 10 uses it only for an optional interview `coach_note`); deterministic
  fallbacks are covered by tests.
- The Phase 10 Python code runner is a restricted subprocess/static-analysis
  guard, not a container or OS-level sandbox. It defaults to disabled in
  production unless explicitly enabled; enable it in production only after
  isolated execution is provided. No proctoring, anti-cheat, recruiter score
  override or audio storage is implemented.
- Phase 11 student verification is an attestation based on submitted details
  (no document upload/verification provider) and campus programs have no
  payment or attendance check-in workflow; career-services analytics are not
  implemented.
- Phase 12 has no payment changes, WhatsApp template messages, inbound
  WhatsApp webhooks, delivery receipts, message attachments or real-time
  websocket updates. The notification worker's poll loop and Compose service
  were not exercised live; `run_once()` and dedupe behaviour are covered by
  tests.

## Required before public launch

1. Set `NEXT_PUBLIC_SITE_URL`/`NEXT_PUBLIC_API_URL`, real `SMTP_*` settings,
   and keep `CV_STORAGE_DIR` on persistent, non-public storage. To deliver
   WhatsApp copies for real, set `WHATSAPP_PHONE_NUMBER_ID` and
   `WHATSAPP_ACCESS_TOKEN` (and review Meta's template/consent requirements);
   otherwise the channel stays in log-only `dev_log` mode.
2. Configure HTTPS/reverse proxy, backups (including the CV volume), and
   decide a CV retention/deletion period; communicate to students that
   recruiters see a CV only on applications where they attached it.
3. Run the full test suite plus a PostgreSQL migration rehearsal
   (upgrade through `0010_communication_automation`).
4. Run one `feed_worker` replica and one `notification_worker` replica only
   until distributed locking is added; review delivery retry/error logs and
   `automation_runs` after launch.
5. Review seeded development learning resources and replace or extend them
   with your own vetted resources before any public launch (production does
   not seed resources). Keep `CODE_RUNNER_ENABLED=false` in production until
   the coding runner can be isolated at the container/host level; review AI
   interview and assessment privacy notices for your institution.
