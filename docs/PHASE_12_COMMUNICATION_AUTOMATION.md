# Phase 12 — Communication & Automation

Phase 12 adds a multi-channel communication layer and deterministic automation
on top of the InternIQ BD student, recruiter, admin and university workspaces:

- In-app notification inbox with unread counts, read state, categories,
  deep links, per-channel delivery records and delivery retries.
- Per-user notification preferences: email on/off, WhatsApp opt-in with a
  validated phone number, and category toggles for application updates,
  interview reminders and message alerts.
- Optional email and WhatsApp delivery copies. Both work without external
  credentials in a clearly-labelled development log mode; real delivery is
  attempted only when provider settings are configured.
- Application-scoped recruiter–student message threads with unread tracking,
  close/reopen and plan-metered recruiter messages.
- Deterministic automation sweeps: upcoming interview reminders and saved or
  in-progress application deadline reminders, driven by a single-instance
  worker container or an audited admin trigger.
- Admin **Communication & automations** console for delivery observability,
  delivery retries, automation run history and manual sweep triggers.

All behaviour is deterministic and provider-free by default: no AI provider,
payment provider or external service is required. The implementation builds
on the existing FastAPI + SQLAlchemy + Alembic API (`apps/api`) and Next.js 15
/ React 19 frontend (`apps/web`).

> Status: delivered contract. Verification results are recorded at the bottom of
> this document.

## 1. Scope

### In scope

1. Notification inbox metadata: read state, category, action URL and
   idempotency key on existing `notifications` rows; existing
   `/api/v1/notifications/me` keeps returning a JSON list with the existing
   notification `type` strings.
2. Notification preferences (one row per user, created lazily with defaults)
   and WhatsApp number validation/opt-in timestamp.
3. Per-channel delivery records (`notification_deliveries`) for email and
   WhatsApp with status, attempts, provider message id, last error and retry.
4. WhatsApp adapter: Meta WhatsApp Cloud API when `WHATSAPP_PHONE_NUMBER_ID`
   and `WHATSAPP_ACCESS_TOKEN` are configured, otherwise a development log
   mode that records `logged` status.
5. Inbox APIs: summary counts, category/unread filters, mark-one-read,
   mark-all-read, per-notification retry, and an admin path for retrying
   another user's failed delivery (audited).
6. Application-scoped recruiter–student messaging: threads, messages, unread
   counts, mark-read, close/reopen, and message-received notifications that
   never copy message text into email or WhatsApp alerts.
7. Plan quotas: `recruiter_messages_per_month` and
   `whatsapp_notifications_per_month` on Free/Plus/Pro, enforced through the
   shared `check_entitlement` helper.
8. Deterministic automations: `interview_reminders` and
   `application_reminders` sweeps with stable dedupe keys, an
   `automation_runs` observability table, an admin trigger (audited as
   `automation.run_triggered`) and a poll-loop worker
   (`python -m app.notification_worker`).
9. Admin communication summary, delivery list/filters and delivery retry
   endpoints plus the admin **Communication & automations** console.
10. Migration `0010_communication_automation` (guarded, additive), Phase 12
    pytest coverage, student/recruiter/admin UI and documentation updates.

### Out of scope / limitations

- No payment provider, billing or invoicing. Plan quotas are enforced on the
  existing manual Free/Plus/Pro plan assignment.
- No verified real-world SMTP or Meta Cloud API delivery in this environment:
  with blank credentials both channels run in `dev_log` mode and deliveries
  are recorded as `logged` (not `sent`). HTTP failures from a configured
  provider are recorded as `failed` and can be retried.
- WhatsApp template messages, media attachments, inbound WhatsApp webhooks,
  delivery receipts/webhooks and opt-out keyword handling are not
  implemented. Only short plain-text notification bodies are sent.
- No attachments, read receipts beyond per-message `read_at`, typing
  indicators, blocking/reporting or message editing/deletion in messaging.
  Threads are one-per-application and cannot be started for applications in
  `saved`, `preparing` or `withdrawn` status.
- No multi-replica worker lease/locking. The notification worker and the admin
  trigger are both idempotent through `dedupe_key`, but only one worker
  replica should run until a distributed lease is added (same constraint as
  `feed_worker`).
- No push notifications, SMS, browser push or real-time websocket delivery;
  the UI polls the summary and thread list on a timer.
- No AI provider is used by Phase 12. Reminder selection and ordering are
  deterministic date-window queries.
- No CSV export or per-notification audit trail for user read actions; only
  admin mutations are audited (`admin_audit_logs`).

## 2. Data model

Migration `0010_communication_automation` revises
`0009_university_campus_integration`. It adds five tables
(`notification_preferences`, `notification_deliveries`, `message_threads`,
`messages`, `automation_runs`), new notification metadata columns/indexes and
merges the Phase 12 quota keys into existing plan catalog rows.

### Existing table changes: `notifications`

| Column | Type | Notes |
|---|---|---|
| `read_at` | DateTime(tz) nullable, indexed | null means unread |
| `action_url` | String(500), not null, default `""` | in-app deep link |
| `category` | String(40), not null, default `general`, indexed | `application`, `interview`, `messages`, `verification`, `assessment`, `campus`, `general` |
| `dedupe_key` | String(200) nullable, unique, indexed | automation/call idempotency |

Existing `channel`, `status`, `attempts`, `last_error` and `sent_at` remain as
a delivery summary: `attempts` is the sum of delivery attempts; `status` is
`in_app` when no external delivery exists, otherwise the email delivery status
if present, otherwise the first delivery's status. `Notification.type` values
from earlier phases are unchanged.

Indexes added: `ix_notifications_read_at`, `ix_notifications_category`,
`ix_notifications_dedupe_key` (unique).

### `notification_preferences`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | UUID |
| `user_id` | FK users.id CASCADE, unique, indexed | one row per user, created lazily |
| `email_enabled` | Boolean, default true | email copy toggle |
| `whatsapp_enabled` | Boolean, default false | requires a number |
| `whatsapp_number` | String(32), default `""` | normalized `+<digits>` |
| `whatsapp_opted_in_at` | DateTime(tz) nullable | set when enabling or number changes |
| `application_updates` | Boolean, default true | gates `application` category external copies |
| `interview_reminders` | Boolean, default true | gates `interview` category external copies |
| `recruiter_messages` | Boolean, default true | gates `messages` category external copies |
| `created_at`, `updated_at` | DateTime(tz) | |

Category toggles gate external copies and automation nudge eligibility; the
in-app notification record is always written.

### `notification_deliveries`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `notification_id` | FK notifications.id CASCADE, indexed | |
| `channel` | String(20), indexed | `email` or `whatsapp` |
| `status` | String(20), default `queued`, indexed | `queued`, `sent`, `logged`, `failed`, `skipped` |
| `attempts` | Integer, default 0 | increments on every attempt |
| `provider_message_id` | String(200), default `""` | provider id when returned |
| `last_error` | Text, default `""` | last failure/skip reason |
| `sent_at` | DateTime(tz) nullable | |
| `created_at`, `updated_at` | DateTime(tz) | |

Unique constraint `uq_notification_delivery_channel` on
(`notification_id`, `channel`); indexed on `notification_id`, `channel` and
`status`.

### `message_threads`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `application_id` | FK applications.id CASCADE, unique, indexed | one thread per application |
| `internship_id` | FK internships.id CASCADE, indexed | |
| `company_id` | FK companies.id SET NULL, nullable, indexed | |
| `recruiter_user_id` | FK users.id CASCADE, indexed | company owner at thread creation |
| `student_user_id` | FK users.id CASCADE, indexed | applicant |
| `subject` | String(220), default `""` | listing title |
| `status` | String(20), default `open`, indexed | `open` or `closed` |
| `last_message_at` | DateTime(tz) nullable, indexed | |
| `created_at`, `updated_at` | DateTime(tz) | |

Unique index `ix_message_threads_application_id`.

### `messages`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `thread_id` | FK message_threads.id CASCADE, indexed | |
| `sender_user_id` | FK users.id CASCADE, indexed | |
| `sender_role` | String(20) | `student` or `recruiter` |
| `body` | Text, default `""` | message text (1–4000 chars) |
| `read_at` | DateTime(tz) nullable, indexed | read by the recipient |
| `created_at` | DateTime(tz), indexed | |

### `automation_runs`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | |
| `run_type` | String(40), default `scheduled_sweep`, indexed | `all`, `interview_reminders`, `application_reminders` or `scheduled_sweep` |
| `triggered_by_user_id` | FK users.id SET NULL, nullable, indexed | null for worker runs |
| `scanned` | Integer, default 0 | candidates examined |
| `sent` | Integer, default 0 | notifications created |
| `skipped` | Integer, default 0 | deduped, disabled, missing recipient or duplicate candidates |
| `details` | JSON | `ran_at`, reminder windows and per-sweep counts |
| `created_at` | DateTime(tz), indexed | |

### Migration notes

- Table, column and index creation is guarded with SQLAlchemy inspection so
  databases where the baseline already created model tables upgrade cleanly.
- SQLite adds/drops the four `notifications` columns through
  `batch_alter_table`; PostgreSQL and other dialects use direct `ALTER TABLE`.
- `upgrade()` merges `recruiter_messages_per_month` and
  `whatsapp_notifications_per_month` defaults into existing `free`, `plus` and
  `pro` `subscription_plans` rows (missing rows are left for startup seeding).
- `downgrade()` drops `automation_runs`, `messages`, `message_threads`,
  `notification_deliveries` and `notification_preferences`, the three new
  notification indexes and the four Phase 12 notification columns.
- On PostgreSQL, `alembic/env.py` widens `alembic_version.version_num` to
  `VARCHAR(128)` inside an explicit committed transaction before running
  migrations. Fixing that helper to close its inspection transaction reliably
  was required for PostgreSQL migrations to commit rather than roll back on
  connection close.

## 3. Plans, quotas and environment

`apps/api/app/entitlements.py` now owns `PLANS` and `check_entitlement`
(previously in `main.py`) so routes and background services share the same
meters. Phase 12 adds two monthly quotas:

| Plan | `recruiter_messages_per_month` | `whatsapp_notifications_per_month` |
|---|---|---|
| Free | 20 | 5 |
| Plus | 150 | 60 |
| Pro | 500 | 300 |

- `recruiter_message` quota is consumed when a recruiter creates a thread,
  adds a recruiter message to an existing thread, or continues an existing
  thread through the create-thread endpoint. Student messages and replies are
  exempt and never consume the quota.
- `whatsapp_notification` quota is consumed when a WhatsApp delivery copy is
  actually attempted. When the quota is exhausted the notification is still
  stored in-app and a `skipped` WhatsApp delivery row is recorded with the
  reason; retrying after upgrading the plan re-attempts the skipped copy.
- Exhausted quota returns the existing HTTP 402
  `{code: "PLAN_LIMIT_REACHED", ...}` shape and does not create the message
  or send the external copy.

Environment variables (documented in `.env.example` and passed to the `api`
and `notification_worker` Compose services):

| Variable | Default | Purpose |
|---|---|---|
| `WHATSAPP_PHONE_NUMBER_ID` | blank | Meta Cloud API phone number id; blank = `dev_log` |
| `WHATSAPP_ACCESS_TOKEN` | blank | Meta Cloud API access token |
| `WHATSAPP_API_VERSION` | `v20.0` | Graph API version |
| `WHATSAPP_TIMEOUT_SECONDS` | `10` | Graph API request timeout |
| `INTERVIEW_REMINDER_HOURS` | `24` | reminder look-ahead window (min 1) |
| `APPLICATION_DEADLINE_REMINDER_DAYS` | `3` | deadline look-ahead window (min 0.5) |
| `NOTIFICATION_WORKER_POLL_SECONDS` | `300` | worker sweep interval (min 30) |

`WHATSAPP_GRAPH_BASE` (defaults to `https://graph.facebook.com`) can be
overridden for a compatible gateway or tests. Email continues to use the
existing `SMTP_*` settings (`email.delivery_mode()` returns `smtp` only when
`SMTP_HOST` is set and not `localhost`, otherwise `dev_log`).

## 4. Notifications: inbox, preferences and delivery

### How `notify()` works

`apps/api/app/notifications.py` exposes `notify(db, user, *, type, subject,
body, application_id=None, interview_schedule_id=None, category=None,
action_url="", dedupe_key=None)`:

1. If `dedupe_key` already exists on any notification, the existing row is
   returned unchanged and nothing new is delivered.
2. One in-app `Notification` row is always written with the resolved category
   (explicit `category` or derived from `type`: `application_*` →
   `application`, `interview_*` → `interview`, message types → `messages`,
   `university_*` → `verification`, `assessment_*` → `assessment`,
   `campus_*` → `campus`, otherwise `general`).
3. Email: if `email_enabled` and the category toggle is on, one `email`
   delivery row is attempted immediately. Success records `sent` in `smtp`
   mode or `logged` in `dev_log` mode; exceptions are caught and recorded as
   `failed` without breaking the calling workflow.
4. WhatsApp: if `whatsapp_enabled`, a normalized number exists, the category
   toggle is on, and `whatsapp_notification` quota is available, one
   `whatsapp` delivery row is attempted (`sent` in `cloud_api` mode, `logged`
   in `dev_log` mode). When the quota is exhausted a `skipped` delivery row is
   recorded with a human-readable reason and no provider call is made.
5. The summary fields on `notifications` are synchronised from the delivery
   rows.

Delivery statuses are `queued`, `sent`, `logged`, `failed` and `skipped`.

### Templates

Existing Phase 8 call sites keep their notification `type` strings and now
carry categories and deep links:
`application_status_changed`, `application_shortlisted`,
`application_received`, `application_withdrawn`, `interview_*` (scheduled,
rescheduled, cancelled, confirmed, declined, completed and recruiter-side
events), `assessment_submitted`, Phase 11 `university_*` and `campus_*`
types. Message alerts use `recruiter_message` (to the student, `action_url`
`/messages?thread={thread_id}`) and `student_message` (to the recruiter,
`action_url` `/company`). Message alert bodies never include the message
text.

`message_received()` intentionally omits the message body from the
notification body and subject; only the sender display name and listing title
are included.

### Inbox and preference endpoints

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/notifications/me?limit=&category=&unread_only=` | any authenticated | Own notifications (list) with deliveries, category, read and action fields |
| GET | `/api/v1/notifications/me/summary` | any authenticated | `{total, unread, by_category: {category: {total, unread}}}` |
| GET | `/api/v1/notifications/preferences` | any authenticated | Own preferences (creates defaults on first read) |
| PATCH | `/api/v1/notifications/preferences` | any authenticated | Partial preference update |
| POST | `/api/v1/notifications/read-all?category=` | any authenticated | Mark own unread notifications read; returns `{marked_read}` |
| POST | `/api/v1/notifications/{id}/read` | owner (or admin) | Mark one notification read; returns the notification |
| POST | `/api/v1/notifications/{id}/retry` | owner or admin | Retry failed/skipped deliveries for one notification |

Details:

- `/notifications/me` keeps the Phase 8 list shape: `id`, `user_id`,
  `application_id`, `interview_schedule_id`, `type`, `subject`, `body`,
  `channel`, `status`, `attempts`, `last_error`, `sent_at`, `created_at`, and
  adds `category`, `read_at`, `is_read`, `action_url`, `dedupe_key` and
  `deliveries` (list of delivery rows). `limit` is 1–250 (default 50);
  `category` is an exact match when given; `unread_only=true` filters unread.
- `PATCH /notifications/preferences` accepts any subset of `email_enabled`,
  `whatsapp_enabled`, `whatsapp_number`, `application_updates`,
  `interview_reminders` and `recruiter_messages`.
  - A non-empty `whatsapp_number` is normalized: spaces/dashes/parentheses are
    stripped; a leading `+` or `00` is removed; a Bangladesh local
    `01[3-9]\d{8}` becomes `+8801…`; `8801[3-9]\d{8}` becomes `+8801…`;
    generic `[1-9]\d{7,14}` digits become `+digits`; anything else returns
    422 with no changes saved.
  - Enabling WhatsApp with no stored/provided number returns 422
    (`Add a WhatsApp number before enabling WhatsApp notifications`).
  - Clearing the number while WhatsApp remains enabled returns 422 without
    partial side effects.
  - `whatsapp_opted_in_at` is set when WhatsApp becomes enabled or the number
    changes while enabled.
- `POST /notifications/{id}/retry` retries `failed` delivery rows; for
  `skipped` WhatsApp rows it re-attempts only when the user is still opted in
  with a number and quota is available. Legacy notifications with no delivery
  rows get one email attempt. When an admin retries a notification owned by
  another user, `notification.retried_for_user` is written to the admin audit
  log.
- Non-owners (and admins only on the retry endpoint) receive 404 for unknown
  or foreign notification IDs.

## 5. Recruiter–student messaging

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/messages/threads?status=open\|closed` | student or recruiter | Own threads (student = participant student, recruiter = participant recruiter) |
| POST | `/api/v1/messages/threads` | student or recruiter | Start (or continue) the thread for an application; 201 new, 200 existing |
| GET | `/api/v1/messages/threads/{id}` | participant | Thread detail with messages |
| POST | `/api/v1/messages/threads/{id}/read` | participant | Mark counterpart messages read |
| POST | `/api/v1/messages/threads/{id}/messages` | participant | Send a reply message (201) |
| PATCH | `/api/v1/messages/threads/{id}` | participant | Close or reopen (`{status: "open"\|"closed"}`) |

Rules:

- Only `student` and `recruiter` accounts can use messaging; other roles
  receive 403. Non-participants and unknown thread IDs receive 404 (no
  existence leak).
- Thread creation requires `{application_id, body}`. Students must own the
  application; recruiters must own the company that owns the listing. Foreign
  applications return 404.
- Messaging is blocked with 409 (`Messaging opens once an application has
  been submitted`) when the application status is `saved`, `preparing` or
  `withdrawn`, or when the listing no longer exists. Once a student has
  applied, a student-initiated thread also requires the listing's company to
  have an owner account (409 otherwise).
- There is one thread per application (unique index). Posting through the
  create endpoint when a thread already exists returns 200 for the existing
  thread, appends a message, and returns 409 if that thread is closed.
- A recruiter message (new thread via the create endpoint, continuing an
  existing thread through it, or replying) consumes one `recruiter_message`
  quota unit. Student messages and replies are free. Quota exhaustion returns
  402 and creates no message/thread.
- Message bodies are 1–4000 characters after trimming (`MessageCreateIn`);
  blank bodies return 422.
- Sending a message notifies the counterpart without copying the message
  text: the student gets type `recruiter_message` with
  `action_url=/messages?thread={thread_id}`, the recruiter gets type
  `student_message` with `action_url=/company`. Notifications go through the
  normal preferences/email/WhatsApp pipeline (category `messages`).
- `GET` thread detail returns thread metadata (`application_id`,
  `internship_id`, `job_title`, `company_name`, `application_status`,
  `recruiter_user_id`, `student_user_id`, `counterpart` with name and role —
  email only visible to the recruiter side — `subject`, `status`,
  `unread_count` for the viewer, `message_count`, `last_message_at`,
  `last_message_preview` (160 chars), `last_sender_role`, timestamps) and,
  with `include_messages`, `messages` ordered oldest first. The create, get
  and patch endpoints include messages; the list endpoint does not.
- Marking a thread read sets `read_at` on counterpart messages that are
  unread and returns `{thread_id, marked_read, unread_count: 0}`.
- Closing (`PATCH status=closed`) preserves history and blocks new messages
  (409) until reopened. Either participant can close or reopen.

## 6. Deterministic automations

`apps/api/app/automations.py` implements two idempotent sweeps. `run_automations`
flushes but does not commit; the caller owns the transaction.

### `interview_reminders`

- Scans `interview_schedules` with status `scheduled` or `confirmed` whose
  `scheduled_at` is after now and within `INTERVIEW_REMINDER_HOURS` (default
  24, minimum 1).
- Dedupe key: `interview_reminder:{schedule_id}:{scheduled_at ISO}`. A
  rescheduled interview gets a new key and can be reminded again.
- Skips (counts as skipped) when the student is missing/inactive, when
  `interview_reminders` is disabled in preferences, or when the dedupe key
  already exists.
- Creates a notification with type `interview_reminder`, category
  `interview`, `application_id`, `interview_schedule_id`, `action_url`
  `/interviews`.

### `application_reminders`

- Scans `applications` with status `saved` or `preparing` joined to
  internships with status `open` or `sample` and a non-null `expires_at` after
  now and within `APPLICATION_DEADLINE_REMINDER_DAYS` (default 3, minimum
  0.5).
- Dedupe key:
  `application_deadline_reminder:{application_id}:{expires_at ISO}`.
- Skips when the student is missing/inactive, when `application_updates` is
  disabled in preferences, or when the dedupe key already exists.
- Creates a notification with type `application_deadline_reminder`, category
  `application`, `application_id`, `action_url` `/applications/{application_id}`.

### Runs, admin trigger and worker

- Every sweep invocation writes an `automation_runs` row with `run_type`,
  `triggered_by_user_id` (null for worker), `scanned`, `sent`, `skipped` and
  `details` (`ran_at`, the active windows and per-sweep counts).
- Admin endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/admin/automations/run` | Body `{run_type: "all"\|"interview_reminders"\|"application_reminders"}`; runs sweeps, writes `automation_runs`, audits `automation.run_triggered`, returns the run row |
| GET | `/api/v1/admin/automations/runs?limit=` | Recent run rows (limit 1–250, default 50), newest first |

- Worker: `apps/api/app/notification_worker.py` runs `run_once()` (both
  sweeps with `run_type="scheduled_sweep"`) every
  `NOTIFICATION_WORKER_POLL_SECONDS` (default 300, minimum 30) until
  SIGTERM/SIGINT. Compose defines a `notification_worker` service built from
  the API image with SMTP, WhatsApp and automation environment variables.
  Run only one replica: sweeps are deduplicated through `dedupe_key`, but
  there is no distributed lease, so concurrent sweeps can still race on the
  same candidate. The feed worker's single-replica constraint is unchanged.
- `run_once()` is importable and is exercised by tests without starting the
  poll loop.

## 7. Admin communication operations

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/admin/communication/summary` | Counts and channel modes |
| GET | `/api/v1/admin/notifications/deliveries?status=&channel=&limit=` | Delivery rows with notification and recipient context |
| POST | `/api/v1/admin/notifications/deliveries/{id}/retry` | Retry one delivery; audited `notification.delivery_retried` |
| POST | `/api/v1/admin/automations/run` | Run sweeps; audited `automation.run_triggered` |
| GET | `/api/v1/admin/automations/runs` | Automation run history |

Summary fields: `notifications_total`, `notifications_unread`,
`deliveries_by_channel` (`{channel: {status: count}}`), `failed_deliveries`,
`threads_total`, `threads_open`, `messages_total`, `email_mode`
(`smtp|dev_log`), `whatsapp_mode` (`cloud_api|dev_log`),
`reminder_window_hours` and `deadline_window_days`.

Delivery list rows include the delivery fields plus `notification_type`,
`notification_subject`, `recipient_user_id` and `recipient_email`. `status`
filters `queued|sent|logged|failed|skipped`; `channel` filters
`email|whatsapp`; `limit` is 1–250 (default 100). Admin retry of a failed row
re-attempts delivery; retry of a quota-`skipped` WhatsApp row only proceeds
when the user is still opted in with a number and quota is available, and
otherwise returns the row unchanged. All five endpoints require an admin
account.

## 8. Frontend

- **`apps/web/app/NotificationCenter.tsx`**: bell button with unread badge
  (polls `/notifications/me/summary` every 60 seconds while visible), modal
  with **Inbox** and **Preferences** tabs. Inbox supports category filter,
  unread-only toggle, refresh, mark-all-read, per-item mark-read, delivery
  channel/status badges with error text, retry for failed/skipped items and
  an **Open** action that follows `action_url` (or calls an `onNavigate`
  callback for in-app sections). Preferences edits email/WhatsApp toggles,
  WhatsApp number and the three category toggles, showing server validation
  errors.
- **Student workspace** (`apps/web/app/page.tsx`): header bell replaced with
  `NotificationCenter`; new WORKSPACE nav item **Messages** rendering
  `MessagesPanel` (role `student`); notification deep links for `/messages`,
  `/applications`, `/interviews` and `/campus` switch the active section
  in-app.
- **Recruiter portal** (`apps/web/app/company/page.tsx`): `NotificationCenter`
  in the header and `MessagesPanel` (role `recruiter`) embedded above the
  assessments section; recruiter notifications link back to the messages
  panel.
- **`apps/web/app/MessagesPanel.tsx`**: thread list with unread badges and
  last-message preview, conversation view with message bubbles, mark-read on
  open, reply composer, close/reopen controls, and a **New message** composer
  that lists messageable applications from `/applications` (student) or
  `/recruiter/applications` (recruiter). Accepts an `initialThreadId` (used by
  `/messages?thread=…` and in-workspace notification deep links), polls the
  thread list every 45 seconds while visible, and listens for
  `interniq:open-thread` events. If the requested thread is already selected
  (for example, a notification opened while viewing Messages), it reloads the
  conversation and list so new replies are fetched and marked read. The student
  workspace stores the pending thread ID when a notification is opened and
  clears it when Messages is chosen from the sidebar.
- **`apps/web/app/messages/page.tsx`**: standalone `/messages?thread={id}`
  route used by student notification deep links and recruiter links; reads
  `interniq_token` first, then `interniq_recruiter_token`, and redirects
  navigation back to `/` or `/company`.
- **Admin console**: new **Communication & automations** nav item rendering
  `apps/web/app/AdminCommunication.tsx` with summary cards, channel modes,
  per-channel status counts, sweep trigger buttons (all / interview /
  deadline), run history and a filterable delivery list with retry. The admin
  overview quick-link list also includes the new section.

## 9. Tests

Phase 12 tests (`apps/api/tests/test_phase12.py`) cover:

- `test_notification_preferences_validation_and_whatsapp_opt_in` —
  defaults, number normalization, 422 rules for enabling without a number or
  clearing an enabled number, opt-in timestamp.
- `test_multi_channel_delivery_inbox_read_and_retry` — in-app row plus email
  and WhatsApp deliveries, summary counts, read/mark-all-read, filters,
  retry, and cross-user isolation (404).
- `test_notification_preferences_gate_external_channels_not_in_app` —
  disabling email/WhatsApp and category toggles suppresses external delivery
  rows while in-app notifications remain.
- `test_whatsapp_quota_enforced_via_check_entitlement` — WhatsApp copies over
  the plan quota become `skipped`; upgrading the plan allows retry to deliver.
- `test_recruiter_student_messaging_flow_and_isolation` — start/reply
  conversation, unread counts, mark-read, close/reopen (409 while closed),
  blocking saved/withdrawn applications, non-participant 404 and notifications
  that omit the message body.
- `test_recruiter_message_quota_and_student_reply_exemption` — recruiter
  messages consume `recruiter_message` quota and return 402 when exhausted;
  student replies remain free.
- `test_interview_reminders_and_application_deadline_automations` — both
  sweeps create the expected notifications and `AutomationRun` rows, dedupe
  repeats, honor preference toggles, and the worker's `run_once()` records a
  `scheduled_sweep`; the admin trigger is audited.
- `test_admin_communication_observability_and_delivery_retry` — admin
  summary/delivery listing/filters, delivery retry and audit entries, and
  non-admin access rejection.

Run the full suite:

```powershell
$env:PYTHONPATH="apps/api"
$env:DATABASE_URL="sqlite:///C:/Users/HP/AppData/Local/Temp/opencode/_verify12.db"
$env:CV_STORAGE_DIR="C:/Users/HP/AppData/Local/Temp/opencode/_cvverify12"
$env:CODE_RUNNER_ENABLED="true"
.\.venv\Scripts\python.exe -m pytest apps/api/tests -q
```

## 10. Verification results

Verified in this build environment (Windows, Python 3.13):

- `python -m compileall apps/api/app apps/api/alembic` — passed.
- `pytest apps/api/tests -q` on a fresh SQLite database with
  `CODE_RUNNER_ENABLED=true` — **68 passed** (60 prior phases, including 6
  Phase 11 tests, + 8 Phase 12 tests in `tests/test_phase12.py`). The same
  suite passed against a fresh PostgreSQL 16 database (`67 passed` before the
  admin Add-university test was added; PostgreSQL was not re-run for that
  addition).
- Alembic cycle on SQLite: fresh `upgrade head` → `downgrade
  0009_university_campus_integration` → `upgrade head`, ending at
  `0010_communication_automation (head)`.
- Alembic cycle on PostgreSQL 16: `upgrade head` → `downgrade
  0009_university_campus_integration` → `upgrade head`, ending at
  `0010_communication_automation (head)`. The five Phase 12 tables and the
  four notification columns/indexes are created, dropped and re-created;
  `subscription_plans` rows for `free`, `plus` and `pro` receive the Phase 12
  quota keys; `alembic_version.version_num` is `VARCHAR(128)`.
- `npm run typecheck` and `npm run build` in `apps/web` — passed; the build
  output includes the new `/messages` route.
- **Live browser flow** (development servers, temporary API on port 8012 and
  web on 3012 against a temporary SQLite database, stopped afterwards):
  - Student: notification bell showed unread count; inbox listed the interview
    notification with `Email: logged`; enabling WhatsApp without a number
    showed the validation error; entering `01712345678` and saving stored
    `+8801712345678` with an opt-in timestamp; Messages → New message created a
    thread on an interview-stage application; message notifications showed
    `Email: logged` and `WhatsApp: logged` without copying message text.
  - Recruiter (`/company`): signed in, saw the student thread, the unread
    `student_message` notification (body omitted), and replied in the thread;
    the reply consumed recruiter messaging quota and created a message alert
    for the student.
  - Student notification **Open** on the new message navigated to the thread,
    fetched the new reply, marked it read and cleared the conversation unread
    badge. An issue found during this check (opening a notification for the
    already-selected thread did not refresh/mark it read, and deep links relied
    on a 60 ms timer) was fixed in `MessagesPanel.tsx`/`page.tsx` and the flow
    re-verified.
  - Standalone `/messages?thread={id}` loaded the conversation and header
    notification bell with the student token; **Close** disabled the composer
    and **Reopen** restored it.
  - Admin (`Communication & automations`): summary showed notification,
    delivery, thread and message counts with `dev_log` channel modes and
    per-channel status chips; delivery filters worked; **Run all sweeps**
    recorded `Scanned 1 - sent 1 - skipped 0` with an `interview_reminder` for
    the interview 6 hours ahead; a second run recorded `sent 0 - skipped 1`
    (deduped). After marking one email delivery `failed` in the temporary
    database, the failed count showed 1 and **Retry** returned it to `logged`
    (failed count 0, toast `Delivery retry finished - email: logged.`); audit
    logs contained `automation.run_triggered` (both runs) and
    `notification.delivery_retried`. No unexpected browser console errors were
    recorded (only the intentional 422 validation check).

Not verified / not included:

- Real SMTP delivery and real Meta WhatsApp Cloud API delivery were not
  exercised against live providers. Both channels run in `dev_log` mode in
  this environment; failures and retries are covered through mocked service
  functions in tests.
- The `notification_worker` Compose service was not started under Docker
  Compose here; `run_once()` and the sweep dedupe path are covered by tests.
  Multi-replica worker locking is not implemented.
- Payments/invoices remain unimplemented; plan assignment is a manual admin
  action.
- WhatsApp template messages, webhooks/inbound replies, delivery receipts,
  message attachments and real-time (websocket) updates are not implemented.
