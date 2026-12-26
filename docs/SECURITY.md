# InternIQ BD Security Design & Operations

**Status:** Phase 2 baseline implemented; production review still required.

## 1. Security objectives
Protect student accounts and application data, keep administrative functions role-restricted, reduce abuse, and prevent unsafe external feed retrieval. Apply least privilege and avoid exposing secrets or private student data.

## 2. Identity and authentication
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes (210,000 iterations); plaintext passwords must never be logged or stored.
- JWTs are HMAC-SHA256 signed, have a bounded configurable lifetime (`ACCESS_TOKEN_MINUTES`, 5–1440 minutes), and validate the exact algorithm/type header, signature, subject, issued-at time and expiry.
- Production refuses to start with the development JWT secret or a secret shorter than 48 characters.
- Suspended accounts cannot log in or use authenticated endpoints.
- Demo credentials and demo data are disabled when `APP_ENV=production`.
- Future work: refresh-token rotation, server-side token revocation, MFA for administrators, password reset and breached-password screening.

## 3. Authorization
- Student endpoints require a valid active account.
- Admin endpoints require `admin` or `superadmin` role.
- Student-owned application and preparation records must be queried by both record ID and authenticated owner ID.
- Admin mutations are recorded in `admin_audit_logs`; avoid storing passwords, tokens or unnecessary personal data in audit details.

## 4. API abuse controls
- CORS is restricted to the configured `CORS_ORIGINS` allowlist and a limited set of methods/headers.
- An in-process throttle applies 30 requests/minute to login/register per source IP and 180 requests/minute to other API requests.
- This throttle is a single-process emergency guard, not a distributed production limiter. Replace it with Redis or gateway-level rate limiting before horizontal scaling; configure trusted proxy handling before relying on client IP.
- Request payloads for account status, listing state, verification, subscription assignment, application updates and feed source updates use typed validation.

## 5. Data protection
- Use TLS at the reverse proxy for all public traffic.
- Restrict database network access to the API service and use a unique strong database password.
- Keep `.env` out of source control; use a secrets manager in production.
- Back up PostgreSQL regularly, encrypt backups, restrict restore access and test restoration.
- Define retention/deletion procedures for student profiles and application records before public launch.

## 6. External feed / SSRF controls
- Feed URLs must use HTTPS and are checked against private, loopback, link-local and reserved IP ranges.
- DNS is revalidated before sync, redirects are disabled, request timeouts and a 2 MB response cap apply.
- Imported listings remain pending until an administrator verifies them.
- Future hardening: outbound egress firewall, DNS pinning/connection-level address enforcement, content-type allowlist, parser resource limits and scheduled feed monitoring.

## 7. Database changes
- Alembic is configured and an initial schema baseline is provided.
- Production startup does not create tables or seed demo accounts. The API container runs `alembic upgrade head` before starting.
- Review and test every future migration against a copy of production data; take a backup before applying destructive changes.

## 8. Logging and incident response
- Never log authorization headers, access tokens, passwords or full sensitive form submissions.
- Monitor repeated 401/403/429 responses, feed sync failures, admin changes and database errors.
- On suspected compromise: disable affected account/credentials, rotate JWT and database secrets, preserve logs, assess affected data, restore clean service and notify affected parties as legally required.

## 9. Production release checklist
- [ ] Unique JWT secret (48+ chars) and strong database password from a secrets manager.
- [ ] `APP_ENV=production`; demo accounts/data are absent.
- [ ] HTTPS and strict CORS origin configured.
- [ ] Redis/API gateway rate limiting replaces in-process throttle for multi-worker deployment.
- [ ] MFA and recovery process for admin accounts.
- [ ] Database backups and restore drill completed.
- [ ] Dependency vulnerability scan and container image scan passed.
- [ ] Security test, authorization test and migration test passed.
- [ ] Privacy notice, retention policy and incident contact published.


## Content lifecycle and administrative traceability

Companies and internship listings are archived rather than hard-deleted through administrator workflows. Listing moderation stores the reviewer, review timestamp and a reason. Mutations are written to the administrator audit log. Public company and internship discovery excludes inactive companies, non-approved/non-open listings and listings past their configured expiry timestamp. The expiry sweep is administrator-only.

Pagination is bounded to a maximum of 100 rows per request. PostgreSQL integration and real multi-worker rate limiting remain deployment validation tasks; the current request throttle is per process and must not be treated as a distributed abuse-prevention control.

## 10. Phase 4 feed worker and ingestion controls
- Automated collection runs in a dedicated worker container, not inside API request handlers. The provided Compose file starts one worker instance only; do not scale it to multiple replicas without a distributed lease/locking implementation.
- Only administrator-registered feeds are fetched. URLs require HTTPS on port 443, public DNS addresses and no embedded credentials. Redirects are rejected; fetch timeout is 12 seconds; response body is capped at 2 MB; known XML/RSS/Atom content types are accepted.
- Fetch retries are bounded to three attempts. Source-level retry scheduling uses exponential backoff capped at 24 hours to avoid tight failure loops.
- XML is parsed with the standard library; only the first 100 feed entries are considered. Imported descriptions are converted to plain text and bounded before storage. All imported opportunities remain pending for human review.
- Canonical URL fingerprints remove fragments and common tracking parameters and are protected by a unique index. This prevents common URL-based duplicates but does not identify semantically identical postings with different URLs.
- Source health tracks last success, last attempt, next run, HTTP status, consecutive failures and import counts. Admin health summaries are protected by admin authorization.
- DNS is checked before fetch, but the HTTP client does not pin the resolved address to the subsequent connection. Deploy an outbound egress firewall or connection-level DNS pinning before accepting arbitrary third-party feeds in a public production environment.
- A single worker performs scheduled vacancy expiry and writes system audit records. The API continues to filter expired listings independently, providing a safety net if the worker is down.

## Phase 5 AI and CV data handling

- AI endpoints require an authenticated account; knowledge administration and usage reporting require admin role.
- RAG uses only approved knowledge documents and verified, open internship listings. Pending/rejected listings and unapproved documents are excluded.
- Knowledge source URLs are HTTPS-only. Imported or authored knowledge is not trusted until an administrator approves it.
- Provider credentials are read only from backend environment variables and are never returned by status endpoints.
- CV text is not written to the InternIQ database or logs; only feature/provider labels and input/output character counts are recorded. When an external provider is configured, CV text is transmitted to that provider. Operators must review provider data retention and privacy terms and disclose this to users before enabling it.
- AI output is advisory. The assistant is instructed not to invent vacancy facts and to cite retrieved source URLs where available. Users must verify important information with employers.
- Local interview fallback uses answer structure/detail signals and is not an assessment of factual correctness. Provider-based feedback is still advisory and should be reviewed by a human.
- AI provider requests use a timeout and bounded prompt/response size. Configure upstream spending limits and provider-side rate limits. This phase records request counts and character volume, not actual token or currency cost.
- The lexical RAG retriever is a first implementation, not semantic vector search. It can miss paraphrases; pgvector/embedding indexing and retrieval evaluation remain future work.

## Phase 6 hardening additions

Phase 6 adds baseline response headers, HSTS in production, strict HTTPS CORS origin validation, a request Content-Length guard, and non-root API container execution. The in-process limiter remains a best-effort single-process control; deploy a shared edge/Redis limiter for multi-replica production. Feed DNS validation is not connection-pinned. Review `PHASE_6_PRODUCTION_READINESS.md` for launch blockers.

## Phase 7 recruiter controls
- Recruiter registration creates a recruiter role and a pending company; pending companies are inactive.
- Company verification is administrator-only. Recruiter listing submission is denied until the owned company is verified and active.
- Recruiter listing and applicant queries are scoped to the recruiter-owned company. Listing edits reset verification to pending.
- Public company detail responses include only verified, open and unexpired internships. Recruiter pages are excluded from search indexing.
- This release does not yet implement employer email-domain verification, company team roles, applicant document download or recruiter notification delivery.

## Phase 10 assessment and interview controls
- **Recruiter authorization:** assessment CRUD and attempt review require a recruiter account whose owned company is verified and active (`403` otherwise). All queries are scoped to the recruiter's company; foreign assessment or attempt IDs return `404`, and linking to another company's internship returns `400`. Assessment creation/update/status/attempt routes are not exposed to students or admins.
- **Student isolation:** students only see published assessments; listing-linked assessments require an application to that listing with status not in `saved|withdrawn`. Student attempt detail/submit checks ownership (`404` for foreign attempts). AI interview sessions and reports are scoped to the owning user (`404` for foreign sessions); recruiters never see AI interview reports.
- **Answer-key confidentiality:** `correct_option`, `expected_keywords`, `model_answer` and `test_cases` are stripped from all pre-submission student payloads. Review fields are returned only after submission to the owning student and owning recruiter. Hidden test inputs/expected outputs are never returned; runtime failures are reduced to sanitized exception type names (e.g. `ValueError`) and static fallback is clearly labelled.
- **Python code runner:** `CODE_RUNNER_ENABLED` defaults to false when `APP_ENV=production|prod` and true otherwise unless explicitly set. Enabled submissions are AST-validated against node/import/dunder/attribute/builtin allowlists (cap on AST nodes) and executed in a subprocess with `-I -S`, a minimal environment, a temporary working directory, bounded test cases/input size and a timeout (`CODE_RUNNER_TIMEOUT_SECONDS`, default 4, allowed 1–10). This is defense-in-depth only — not a container, OS sandbox, seccomp or memory/CPU cgroup. Keep the runner disabled in production until isolated execution is available; do not treat it as safe for untrusted hostile code.
- **AI interview voice/privacy:** voice mode uses the browser Web Speech API; the backend stores transcript text, input mode and optional self-reported duration only. No audio is uploaded, stored or logged. The report `delivery.audio_stored` is always `false`. Raw answers are not sent to an external provider: when `AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL` are configured, only aggregate dimension scores and missing keywords may be used for `coach_note`.
- **Quotas and abuse:** AI interviews share the monthly `mock_interview` quota with legacy `/interviews/start`; validation and not-found failures occur before quota consumption. Assessment submissions and AI interview reports write `AIUsageLog` rows. Existing in-process request throttling applies; there is no per-attempt anti-automation or proctoring control.
- **Submission validation:** submission requires exactly one answer per question; MCQ option index is range-checked; technical/coding answers must be non-empty; code is capped at 20,000 characters; unknown question IDs, duplicates, missing answers and already-submitted attempts are rejected (`400`/`409`).
- **Migration safety:** `0008_assessment_interview_platform` is guarded (`has_table`/index checks) for SQLite and PostgreSQL and adds tables only; `downgrade()` drops the four Phase 10 tables in dependency order. It was exercised on SQLite and as part of the full PostgreSQL 16 upgrade chain through `0010_communication_automation`.

## Phase 11 university and campus controls

- **Role separation:** university accounts use the `university` role and are linked 1:1 to a `University` row. Admin endpoints (`/admin/universities*`) require an admin role; university management endpoints require an active `university` role belonging to an admin-approved university (`is_verified` and `is_active`). Students, recruiters and admins cannot use university management endpoints (403/404). University accounts cannot use student endpoints.
- **Approval gate and revocation:** registration creates a pending, inactive university and returns a token that can only read its own dashboard status. Admin approval sets both `is_verified` and `is_active`; revocation clears both inside the same audited action (`university.verification_changed`, reason truncated to 500 chars). Revocation immediately hides the university from the public directory and blocks its management endpoints and student campus access.
- **Ownership isolation:** university verification decisions, career services, listings, programs and rosters are queried by both record ID and the authenticated university ID; foreign records return 404. Student verification requests and campus registrations are scoped to the authenticated student. A student can hold only one active (pending or verified) university affiliation; approving a student already verified elsewhere is rejected (409).
- **Campus listing visibility:** `visibility="university_only"` listings are filtered out of public discovery, public listing detail, public company profiles and AI assistant retrieval. Campus listing creation requires an active verified company (unverified company returns 400), and every campus listing requires admin listing verification before students can see or act on it. Content edits reset verification to pending; status-only changes preserve it. Student detail, match and application actions enforce verified-student status, owning approved university, open status, non-expiry and active company, returning 403 or 404 without leaking record details. Cross-university listing access returns 404; unverified students get 403 on campus surfaces.
- **University content validation:** career-service URLs, when non-empty, must use HTTPS; `service_type` and `program_type` values are allow-listed; ISO-8601 date parsing errors return 422; program `ends_at` must be after `starts_at` (400). Optional partner companies must be active and verified. Capacity is bounded 1–10000; registration enforces published status, non-ended program, capacity and one active registration per student.
- **Student verification privacy:** requests store only the student's submitted identifier, department, graduation year and optional note — no identity documents or files. Decision and registration notifications are in-app/email via the existing notification service. Phase 11 does not store CV text, audio or payment data, and does not call any AI provider.
- **Migration safety:** `0009_university_campus_integration` uses guarded table/column/index checks. SQLite adds the FK-bound `internships.university_id` through batch mode with an explicitly named FK and drops both internship columns in batch mode on downgrade; PostgreSQL/other dialects use direct `ALTER TABLE`. Downgrade drops the five Phase 11 tables in dependency order. SQLite and PostgreSQL 16 upgrade → downgrade → re-upgrade cycles were verified.
- **Admin-create audit:** `POST /api/v1/admin/universities` requires an admin account, validates website/description/password, enforces unique email and case-insensitive university name, and stores `university.created` in `admin_audit_logs` with `{name, approved, owner_email}`. The temporary password is hashed and never returned by the API.

## Phase 12 communication and automation controls

- **In-app notifications are always stored:** user preference toggles only gate optional external email/WhatsApp copies. `notify()` catches provider exceptions and records them on the delivery row so notification failures never break application, interview, assessment or verification workflows.
- **Notification ownership:** `GET /notifications/me`, summary, preferences, read-all and mark-read are scoped to the authenticated user; mark-read returns 404 for foreign or unknown notification IDs. `POST /notifications/{id}/retry` permits only the owner or an admin; an admin retrying another user's notification is audited as `notification.retried_for_user`. Admin delivery retry requires an admin account and is audited as `notification.delivery_retried`.
- **WhatsApp consent and validation:** WhatsApp copies are sent only when the user explicitly enabled WhatsApp and stored a normalized number (`+digits`; Bangladesh local/international formats accepted, invalid input returns 422). Enabling WhatsApp without a number or clearing the number while enabled returns 422 with no partial changes. `whatsapp_opted_in_at` records opt-in/changed number time. There is no inbound WhatsApp webhook or opt-out keyword handling in this phase; users disable WhatsApp in preferences.
- **Channel privacy:** notification bodies contain only short notification text and never raw CVs, answers, audio or documents. Message alerts (`recruiter_message`/`student_message`) deliberately omit the message body and only tell the recipient to open Messages; message content is delivered in-app only and is not sent through email or WhatsApp. Message body text is stored only in `messages` for the two thread participants.
- **Messaging authorization and isolation:** only `student` and `recruiter` roles may use `/messages/*` (403 otherwise). Thread list/detail/message/read/patch queries require the caller to be the participant student or recruiter; non-participants and unknown IDs receive 404. Foreign applications on create return 404. Applications in `saved`, `preparing` or `withdrawn` cannot start or continue messaging through thread creation; closed threads reject new messages (409). There is no admin endpoint to read message content. Message bodies are whitespace-trimmed and capped at 4,000 characters.
- **Quota enforcement:** `recruiter_message` and `whatsapp_notification` use the shared `check_entitlement` meter (Free/Plus/Pro monthly limits). Quota exhaustion returns 402 `PLAN_LIMIT_REACHED`; over-quota WhatsApp copies are recorded as `skipped` rather than sent, and retry only proceeds when quota is available and the user remains opted in. Student message replies never consume quota.
- **Automation safety and abuse limits:** admin sweep trigger and run history require an admin role; manual triggers are audited as `automation.run_triggered`. Sweeps are deterministic, bounded by `INTERVIEW_REMINDER_HOURS`/`APPLICATION_DEADLINE_REMINDER_DAYS` windows and idempotent via unique `dedupe_key` values (a rescheduled interview or changed listing expiry produces a new key). Students with the relevant category disabled are skipped.
- **Worker operation:** `notification_worker` runs as a separate single-replica Compose service with no inbound network port. Run one replica only until a distributed lease exists; dedupe keys prevent duplicate notifications, but concurrent sweeps can still race on the same candidate row. The worker requires no AI provider or payment credentials.
- **External delivery configuration:** Meta WhatsApp Cloud API credentials (`WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`) and `SMTP_*` belong in server-side environment variables only, never in `NEXT_PUBLIC_*` variables or committed files. Blank credentials keep both channels in `dev_log` mode (deliveries recorded as `logged`, not `sent`). Provider requests use a bounded timeout (`WHATSAPP_TIMEOUT_SECONDS`, default 10) and only plain-text notification bodies.
- **Migration safety:** `0010_communication_automation` uses guarded table/column/index checks. SQLite alters the four `notifications` columns through `batch_alter_table`; PostgreSQL/other dialects use direct `ALTER TABLE`. `downgrade()` drops the five Phase 12 tables, the three new notification indexes and the four notification columns; plan-entitlement backfill is not reversed. SQLite and PostgreSQL 16 `upgrade head` → `downgrade 0009_university_campus_integration` → `upgrade head` cycles passed. On PostgreSQL, `alembic/env.py` widens `alembic_version.version_num` to `VARCHAR(128)` inside an explicitly committed transaction before migrations run.
