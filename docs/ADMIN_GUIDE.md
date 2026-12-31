# InternIQ BD — Administration Guide

## Role separation

Student accounts see the student workspace: dashboard, internship discovery, company directory, campus & university hub, preparation, legacy interview practice, AI mock interviews, applications, messages, career roadmap, study plans, skill assessments, recruiter assessment centre, learning library and progress. The header bell opens the notification centre.

Administrator accounts see a separate administration console. Student navigation and student dashboard content are not shown to administrators.

University representatives use the dedicated `/university` portal (not the student/admin dashboard). University accounts start pending and cannot manage students or campus content until approved by an administrator; student verification must be completed from a student account.

## Admin console capabilities

- **Overview:** student, company, internship, university and pending-review counts.
- **Student accounts:** list student accounts, inspect department and membership, suspend/reactivate access, and manually assign Free, Plus or Pro.
- **Internship management:** create listings, filter by verification status, verify/reject listings, and open/close/archive listings. Campus-only listings submitted by universities appear here for admin verification before students can see them.
- **Companies & feeds:** add companies to the directory used by students.
- **Universities:** review pending university registrations, add a university and its representative account directly with **Add university** (name, location, website, description, representative name/email/temporary password, optional approve-immediately), see per-university student/service/listing/program counts, and approve or revoke accounts. Creation is audited as `university.created`; approval/revocation is audited as `university.verification_changed`. Revocation hides that university's campus content from students and blocks management immediately.
- **RSS source registry:** register public HTTPS feeds, sync them, and pause/resume sources.
- **Learning resources:** create, edit and approve/unapprove student learning resources; new resources stay hidden until approved. Tag resources with suggested roles so students can filter the learning library by career goal.
- **Subscriptions:** review plan entitlements and manually assign plans to students.
- **Communication & automations:** monitor notification/delivery/messaging counts, channel modes, run reminder sweeps, inspect automation run history and retry failed or quota-skipped deliveries.

Suspending a student blocks login and invalidates authenticated access on subsequent API requests. Re-activation restores access. Subscription assignment is administrative only; it does not charge a payment method.

## Publication rules

A listing is visible in student discovery only when its verification status is `verified` (or it is clearly labelled sample seed data) and its status is `open` (or sample seed data). Pending, rejected, closed and archived listings are hidden from students.

## Responsive layout

The app uses a fixed, independently scrollable desktop sidebar, a sticky translucent page header, a tablet-width sidebar, and a mobile slide-in navigation drawer with a dismissible backdrop. Admin tables/cards wrap controls on narrow screens. Layout breakpoints cover desktop, tablet and mobile widths.

## Demo accounts

- Student: `student@interniq.bd`
- Admin: `admin@interniq.bd`
- Password for both: `InternIQ123!`

Change demo credentials and the JWT secret before any public deployment. Do not use the demo credentials in production.

## Phase 4 feed operations

The Internship management page shows active feed health counts, last sync outcome, consecutive failures, total imported items and the next scheduled check. Use **Sync feed** for an immediate one-source run. The worker checks due active feeds automatically. Imported items always enter the pending moderation queue; administrators must verify them before students can see them.

A feed marked stale has not succeeded within `FEED_STALE_AFTER_HOURS` (default 36). An error status means the latest attempt failed; inspect the stored message and confirm that the registered URL is a public HTTPS RSS/Atom endpoint. Pause sources that are no longer trusted or maintained. The worker also closes listings after their configured expiry timestamp.

## AI knowledge and usage (Phase 5)

Use the authenticated admin API to add knowledge documents with `POST /api/v1/admin/ai/knowledge`. New records default to unapproved; set `is_approved` true only after reviewing source accuracy and rights to use the content. Change approval through `PATCH /api/v1/admin/ai/knowledge/{id}/approval` with `{ "is_approved": true }`. Review aggregate usage with `GET /api/v1/admin/ai/usage`.

Configure the optional provider in the API service environment (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`). Restart the API after changing values. Do not place provider keys in frontend variables or commit them. With blank settings the platform uses local retrieval/rubric fallbacks.

## Phase 6 operational checks

Use `/health` for process liveness and `/ready` for database readiness. Before releases, take a PostgreSQL backup with `scripts/backup-postgres.ps1`; restore only after confirming the destructive prompt. Review worker logs and source-health metrics after deployment.

## Learning resources and career development (Phase 9)

The **Learning resources** admin page lists all resources, including unapproved ones. New resources start unapproved and are hidden from students, recommendations and roadmaps until you approve them. Source URLs, when provided, must use `https://`; plain HTTP, FTP and other schemes are rejected. Available access levels are `free`, `plus` and `pro` — students only see approved resources at or below their current plan (Free < Plus < Pro).

- UI: enter title, category, skill level, access level, HTTPS source URL, skills, suggested roles (comma separated) and description, then **Save for review**. Use **Approve/Unapprove** to toggle visibility and **Edit** to update title, access level, source URL, skills or roles.
- API: `GET/POST /api/v1/admin/resources`, `PATCH /api/v1/admin/resources/{id}` and `PATCH /api/v1/admin/resources/{id}/approval` (`{"is_approved": true|false, "reason": "..."}`). Resources may include a `target_roles` array. Approval records the reviewer ID and timestamp.
- Audit: creation, edits and approval changes are written to the admin audit log (`resource.created`, `resource.updated`, `resource.approval_changed`).
- Development startup seeds approved reference resources and idempotently adds free YouTube course searches tagged to roles such as software engineering, data analysis, design, marketing, QA, cloud and business. Search URLs show current third-party results; review links and course quality before public launch. Production seeds no demo resources.

Student career features (roadmaps, skill-gap analysis, study plans, assessments and progress) are described in `docs/PHASE_9_AI_CAREER_DEVELOPMENT.md`. Roadmap and study-plan generation share the monthly `ai_plan` quota with preparation plans. Resource approval is a review gate only; there is no delete endpoint, automated link-health check or reporting workflow yet.

## Assessment and interview platform operations (Phase 10)

Assessment authoring, publishing and attempt review are recruiter self-service, not an admin console screen. A recruiter must be attached to a verified, active company (`verified`/`active`) before the **Assessments** builder appears in `/company`; pending, rejected, suspended or unverified recruiters receive `403`. Administrators verify/reactivate the company as usual. Recruiters see only their own company's assessments and attempts; admins have no assessment CRUD or candidate answer access in Phase 10.

- **Student visibility:** only `published` assessments appear in **Assessment centre**. Assessments linked to an internship listing are visible and startable only for students with an application to that listing whose status is not `saved` or `withdrawn`. Drafts and archived assessments are hidden.
- **Attempts and timing:** each attempt has `expires_at` derived from `duration_minutes`. The browser countdown is advisory; the server accepts a late submission and sets `time_limit_exceeded` in the result. `max_attempts` (1–5) is enforced server-side. While an attempt is in progress the student can resume the same attempt.
- **Grading:** deterministic and rule-based (MCQ exact; technical keyword coverage 75% + depth 25%; coding hidden-test pass ratio). Keys/test cases are stripped from student payloads until after submission. Recruiters see the full breakdown for their own assessments; candidates see their own results and feedback.
- **Code runner:** `CODE_RUNNER_ENABLED` controls live Python execution for coding questions. It defaults to **disabled** when `APP_ENV=production` (or `prod`) and enabled otherwise unless explicitly set. When disabled, coding answers receive a clearly labelled static review (AST validation, return/logic checks). `CODE_RUNNER_TIMEOUT_SECONDS` defaults to 4 (allowed 1–10). The runner uses a restricted AST/builtin/attribute allowlist and a subprocess with `-I -S`, minimal environment, temporary directory and timeout; it is **not** a container or OS sandbox. Keep it disabled in production until you can isolate execution at the container/host level. Phase 13 adds a per-process concurrency bound (`CODE_RUNNER_MAX_CONCURRENT`, default 4) and coding-lab run/submit rate limits (`RATE_LIMIT_CODING_RUN_PER_MINUTE` default 30, `RATE_LIMIT_CODING_SUBMIT_PER_MINUTE` default 15); these supplement, but do not replace, isolated execution for production.
- **AI mock interviews:** students start them under **AI interviews** for HR, Behavioral, Business or Technical roles. Each session consumes one monthly `mock_interview` credit shared with the legacy Practice studio; failed validation or unknown internship IDs do not consume quota. Voice input/output uses the browser Web Speech API with typed fallback; only transcript text and optional self-reported timing are stored, never audio. Reports are deterministic; if `AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL` are configured, the provider may generate only the `coach_note` from aggregate scores and missing keywords (never raw answers).
- **Usage and notifications:** assessment submissions and completed interview reports write `AIUsageLog` rows (`recruiter_assessment`, `ai_mock_interview_report`). Submitting an assessment creates a notification for the assessment creator.
- **Data tables:** `assessments`, `assessment_questions`, `assessment_attempts`, `interview_sessions` (migration `0008_assessment_interview_platform`). Legacy `mock_interviews` and `interview_schedules` are unchanged. Review retention/deletion expectations for submitted answers, code and interview transcripts before launch.
- **Not provided:** proctoring/anti-cheat, recruiter score overrides, audio recording storage, container-isolated code execution, question-bank reuse/adaptive testing and admin moderation of assessments. See `docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md`.

## University and campus integration operations (Phase 11)

- **Approving universities:** under **Universities**, review pending accounts and click **Approve university** (optional note is audited). Revoking requires a prompt reason; it sets `is_verified` and `is_active` false, hides the university from the public directory and campus endpoints, and immediately blocks all university management endpoints except the dashboard status view.
- **Adding a university from admin:** click **Add university** in the Universities section. Enter the university name, location, website (`https://…`), description (30+ characters), and a representative's full name, email and temporary password (10+ characters). Keep **Approve immediately** checked to make the university active and public at once (the representative can sign in at `/university` with the email/password); uncheck it to leave the account in `pending_review` for later approval. Duplicate representative emails or university names return 409. The action is audited as `university.created` and the temporary password is never shown again after creation, so share it with the representative securely.
- **Verifying campus-only listings:** university-submitted listings are created with `visibility="university_only"`, `verification_status="pending"` and the university attached. Approve/reject them in **Internship management** like other listings. Content edits by the university reset verification to pending; status-only changes (`open`/`closed`/`archived`) preserve verification. Campus listings never appear in public discovery, public company profiles or the public AI assistant.
- **Student verification:** students request affiliation from **Campus & university** in their workspace. The university's **Verification queue** shows only its own requests; approve/reject actions are scoped by ownership (foreign rows return 404). Approval updates the student's profile university and notifies them; rejection includes a reason and allows in-place resubmission. Students can hold one active (pending or verified) affiliation. Verification is an attestation based on submitted details; no documents are uploaded or stored.
- **Career services and programs:** approved universities manage career services (workshop/advising/resource/event; non-empty links must be HTTPS; optional ISO-8601 schedule) and campus programs (`career_fair|recruitment_drive|hackathon|mentorship|workshop|other`; optional verified partner company; capacity 1–10000). Draft programs and unpublished services are hidden from students. Registration is limited to verified students of the owning university, rejects closed/ended/full/duplicate registrations and notifies the university owner; rosters are owner-scoped.
- **Public/student visibility:** `/api/v1/campus/*` endpoints require a verified student at an approved active university. `/api/v1/campus/overview` returns only that university's published services, verified open non-expired listings and published programs; unverified students receive empty arrays on overview and 403 on direct campus endpoints.
- **Data tables:** `universities`, `university_student_verifications`, `university_career_services`, `campus_programs`, `campus_program_registrations`, plus `internships.university_id` and `internships.visibility` (migration `0009_university_campus_integration`). Phase 11 is deterministic; no AI provider, payment or document upload is involved. See `docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md`.

## Communication and automation operations (Phase 12)

- **Student/recruiter surfaces:** the header bell opens the notification centre (Inbox and Preferences tabs). Students use **Messages**; recruiters use the **Messages** panel in `/company`. A deep link such as `/messages?thread={id}` opens the standalone messages page and selects that conversation.
- **Notification centre:** inbox filters by category and unread state; users can mark one or all read, open the notification's deep link, see per-channel email/WhatsApp delivery badges and retry failed or skipped copies. Preferences control email, WhatsApp opt-in with a validated number (Bangladesh local `01…` or international format; stored as `+digits`) and category toggles for application updates, interview reminders and message alerts. In-app notifications are always stored regardless of channel toggles.
- **Delivery modes:** email uses `SMTP_*` (status `sent` in `smtp` mode, `logged` in `dev_log` mode). WhatsApp uses Meta Cloud API when `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_ACCESS_TOKEN` are set (`cloud_api`, status `sent`) and otherwise logs messages (`dev_log`, status `logged`). With blank provider settings nothing leaves the server; treat `logged` as not delivered.
- **Quotas:** `whatsapp_notification` copies are capped per month by plan (Free 5 / Plus 60 / Pro 300) through `check_entitlement`. When the limit is reached the in-app notification is still created and the WhatsApp delivery row is `skipped`; after a student upgrades, retry the row from the inbox or admin console. Recruiter-originated messages consume `recruiter_message` quota (Free 20 / Plus 150 / Pro 500); student replies are free.
- **Admin screen (`Communication & automations`):** summary cards (notifications, unread, failed deliveries, threads, messages), channel modes, per-channel status counts, sweep buttons (**Run all sweeps**, **Interview reminders**, **Deadline reminders**), automation run history and a filterable delivery list (status/channel) with per-row **Retry**.
- **Automations:** `interview_reminders` reminds students with `scheduled`/`confirmed` interviews within `INTERVIEW_REMINDER_HOURS` (default 24) of an upcoming interview; `application_reminders` reminds students with `saved`/`preparing` applications on open/sample listings whose `expires_at` falls within `APPLICATION_DEADLINE_REMINDER_DAYS` (default 3). Both honor the student's category preferences, deduplicate by stable keys (a rescheduled interview or changed expiry gets a new reminder) and never send the same reminder twice. Manual admin runs are audited as `automation.run_triggered`.
- **Worker:** the Compose `notification_worker` service runs `python -m app.notification_worker`, performing both sweeps every `NOTIFICATION_WORKER_POLL_SECONDS` (default 300, minimum 30) and recording `scheduled_sweep` runs. Run **one** replica only; dedupe keys prevent repeat reminders but there is no distributed worker lease. Workers do not need an AI provider.
- **Admin APIs (`/api/v1/admin/...`):** `GET /communication/summary`, `GET /notifications/deliveries?status=&channel=&limit=`, `POST /notifications/deliveries/{id}/retry` (audited `notification.delivery_retried`), `POST /automations/run` with `{run_type: "all"|"interview_reminders"|"application_reminders"}` and `GET /automations/runs`. An admin retrying a user's whole notification through `POST /api/v1/notifications/{id}/retry` is audited as `notification.retried_for_user`.
- **Messaging:** one open/closed thread per application; threads cannot be started for `saved`, `preparing` or `withdrawn` applications, and closed threads reject new messages until reopened. Participants only (non-participants get 404). Message alerts never copy the message text; they only tell the recipient to open Messages. Message bodies (up to 4,000 characters) are stored in `messages` only and are not sent through email or WhatsApp. There is no admin message-reading endpoint.
- **Data tables:** `notification_preferences`, `notification_deliveries`, `message_threads`, `messages`, `automation_runs`, plus `notifications.read_at`/`action_url`/`category`/`dedupe_key` (migration `0010_communication_automation`).
- **Not provided:** real SMTP/WhatsApp delivery is only verified in `dev_log` mode here; WhatsApp templates, inbound webhooks/receipts, attachments, websocket real-time updates, worker leases and payments/invoices are not implemented. See `docs/PHASE_12_COMMUNICATION_AUTOMATION.md`.
