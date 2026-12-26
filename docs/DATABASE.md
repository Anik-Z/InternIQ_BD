# InternIQ BD — Database specification

## Current tables
- users
- student_profiles
- companies
- internships
- applications
- preparation_plans
- mock_interviews
- subscription_plans
- user_subscriptions
- usage_records
- resources (learning-resource catalogue; Phase 9 metadata documented below)
- career_roadmaps
- study_plans
- skill_assessments
- skill_progress
- assessments (recruiter-created timed assessments; Phase 10)
- assessment_questions
- assessment_attempts
- interview_sessions (AI mock interviews; Phase 10)
- notification_preferences, notification_deliveries (Phase 12 notification preferences and per-channel delivery records)
- message_threads, messages (Phase 12 application-scoped recruiter–student messaging)
- automation_runs (Phase 12 reminder sweep observability)

## Planned tables for the next schema iteration
Note: Phase 9 delivers the learning catalogue as `resources`, roadmaps as `career_roadmaps`, and assessments/progress as `skill_assessments`/`skill_progress`; Phase 10 delivers recruiter assessments/questions/attempts and AI mock-interview sessions as `assessments`, `assessment_questions`, `assessment_attempts` and `interview_sessions` (legacy `mock_interviews` remains unchanged). The remaining items below are planned.
- roles and user_roles (replace the initial single role field)
- skills, student_skills, internship_skills
- career_categories and student_interests
- sources, company_sources, internship_sources
- company_evidence and recruitment_stages
- candidate_experiences and moderation_events
- learning_resources and roadmap_resources
- question_bank and adaptive-testing extensions
- payment_transactions (notifications and admin audit logs are delivered)

## Data rules
Use UUID primary keys, UTC timestamps, foreign keys, unique constraints and indexes on search/filter columns. Preserve original source provenance for each listing. Never delete source history when merging duplicates. Personal CV files must be private and access-controlled.

The initial API uses SQLAlchemy models and creates tables for local development. A production migration history should be generated and reviewed with Alembic before deployment.


## Content lifecycle fields

- `companies.is_active` supports soft archival without destroying company history.
- `internships.moderation_reason` stores the administrator's moderation note.
- `internships.reviewed_by_user_id` and `reviewed_at` identify the reviewer and review time.
- `internships.expires_at` is an optional timezone-aware expiry timestamp. Public discovery excludes expired listings, and administrators can run the expiry sweep to mark them closed and audit the change.

## Phase 4 feed intelligence fields

`internship_sources` now stores `consecutive_failures`, `last_success_at`, `next_sync_at`, `last_http_status`, `last_item_count` and `total_imported` to support scheduled polling and source-health reporting. `internships.source_fingerprint` is a nullable, unique SHA-256 fingerprint of the canonical source URL. Null values preserve compatibility with administrator-created and older listings.

Alembic revision `0003_feed_intelligence` adds these columns and indexes. The feed worker closes expired open listings and writes a system audit event in `admin_audit_logs` with a null actor ID.

### Phase 5 tables

- `ai_knowledge_documents`: title, content, source URL, category, approval state, creator and timestamp. Only approved records are eligible for RAG.
- `ai_usage_logs`: user, feature, provider mode, input/output character counts and timestamp. It intentionally does not store prompts or CV contents.


## Phase 7 schema changes
Migration `0005_recruiter_portal` adds `companies.owner_user_id` (nullable FK to users) and `companies.is_verified` (boolean). A recruiter account owns one company profile in this release. Existing admin-managed companies can be marked verified by admin workflow.

## Phase 8 schema additions

Migration `0006_application_intelligence` adds `interview_schedules` and `notifications` tables, application matching/shortlist fields (`match_score`, `matched_skills`, `missing_skills`, `match_computed_at`, `cv_upload_id`, `is_shortlisted`, `shortlisted_at`, `status_changed_at`) and identity/CV tables/columns added to the models for refresh tokens, MFA, email verification, password reset, CV uploads and resource metadata. Raw CV text is not stored (`cv_uploads` keeps a text hash and extracted skills only). All steps are guarded so databases where the `0001` baseline already created newer tables still upgrade cleanly. See `PHASE_8_APPLICATION_INTELLIGENCE.md`.

## Phase 9 career development tables

Migration `0007_career_development` (revises `0006_application_intelligence`):

- `career_roadmaps`: id, user_id, target_role, internship_id (nullable), horizon_weeks, current/required/matched/missing skills (JSON), readiness_percent, milestones (JSON), recommended_resource_ids (JSON), summary, source, status, created_at, updated_at. Indexed on `user_id` and `status`.
- `study_plans`: id, user_id, roadmap_id (nullable), target_role, title, duration_days, daily_minutes, focus_skills (JSON), tasks (JSON), coaching_tip, source, status, created_at, updated_at. Indexed on `user_id`, `roadmap_id` and `status`.
- `skill_assessments`: id, user_id, target_role, skill, difficulty, questions (JSON), answers (JSON), max_score, score (nullable), level, feedback (JSON), source, status, created_at, completed_at (nullable). Indexed on `user_id` and `status`.
- `skill_progress`: id, user_id, skill, skill_key, target_role, target_role_key, status, mastery (0-100), evidence, created_at, updated_at. Unique constraint `uq_skill_progress_user_skill_role` on (`user_id`, `skill_key`, `target_role_key`); indexed on `user_id` and `skill_key`.

The existing `resources` table supplies the learning catalogue. Migration `0007` adds `skills`, `is_approved`, `reviewed_by_user_id` and `reviewed_at` only when an older database lacks those columns. `downgrade()` drops the four new tables and intentionally leaves those additive `resources` columns in place to avoid data loss on re-apply. All table/column/index operations are guarded for SQLite and PostgreSQL.

## Phase 10 assessment and interview tables

Migration `0008_assessment_interview_platform` (revises `0007_career_development`) adds four new tables only; existing `mock_interviews` (Phase 3) and `interview_schedules` (Phase 8) are unchanged.

- `assessments`: id, created_by_user_id (FK users, cascade), company_id (nullable FK companies, set null), internship_id (nullable FK internships, set null), title, description, assessment_type (`mcq|technical|coding|mixed`), difficulty, duration_minutes, pass_score, max_attempts, skills (JSON), status (`draft|published|archived`), created_at, updated_at. Indexed on `created_by_user_id`, `company_id`, `internship_id` and `status`.
- `assessment_questions`: id, assessment_id (FK assessments, cascade), order_index, question_type, prompt, points, options (JSON), correct_option (nullable int), expected_keywords (JSON), model_answer, starter_code, language (default `python`), function_name, test_cases (JSON), created_at. Indexed on `assessment_id`. Answer keys and test cases live only here and are stripped from student-facing payloads before submission.
- `assessment_attempts`: id, assessment_id (FK assessments, cascade), user_id (FK users, cascade), application_id (nullable FK applications, set null), status (`in_progress|completed`), answers (JSON — normalized submitted answers), result (JSON — deterministic grading report including per-question breakdown and review data), score (nullable), max_score, passed (nullable), started_at, expires_at (nullable), submitted_at (nullable), created_at. Indexed on `assessment_id`, `user_id`, `application_id` and `status`.
- `interview_sessions`: id, user_id (FK users, cascade), internship_id (nullable FK internships, set null), role_title, interview_type, difficulty, mode (`text|voice`), questions (JSON — includes private `expected_keywords` for grading, stripped from public responses), answers (JSON — transcript text, input mode, optional self-reported duration, saved_at; no audio), status (`in_progress|completed`), score (nullable), report (JSON — stored completed report), source (`deterministic_rubric|llm_enriched`), created_at, completed_at (nullable), updated_at. Indexed on `user_id` and `status`.

No audio blobs, files or raw CV text are added by this migration. `AIUsageLog` rows reuse the existing `ai_usage_logs` table with features `recruiter_assessment` and `ai_mock_interview_report`. `downgrade()` drops `interview_sessions`, `assessment_attempts`, `assessment_questions` and `assessments` (in that order) when present; `upgrade()` guards table and index creation. Migration `0008` was verified on SQLite (fresh upgrade → downgrade to `0007_career_development` → re-upgrade) and, as part of the Phase 11/12 PostgreSQL 16 rehearsal, the full upgrade chain through `0010_communication_automation` and the Phase 12 downgrade/re-upgrade cycle passed against PostgreSQL 16. See `docs/PHASE_10_ASSESSMENT_INTERVIEW_PLATFORM.md`.

## Phase 11 university and campus tables

Migration `0009_university_campus_integration` (revises `0008_assessment_interview_platform`) adds:

- `universities`: id, name (unique), location, website, description, logo_text, owner_user_id (nullable FK users, set null), is_verified (default false), is_active (default false), created_at. Indexed on `name` and `owner_user_id`.
- `university_student_verifications`: id, university_id (FK universities, cascade), student_user_id (FK users, cascade), student_identifier, department, graduation_year (nullable), note, status (`pending|verified|rejected`), review_reason, reviewed_by_user_id (nullable FK users, set null), reviewed_at (nullable), created_at, updated_at. Unique constraint `uq_university_student_verification` on (`university_id`, `student_user_id`); indexed on `university_id`, `student_user_id` and `status`. Students hold at most one pending or verified affiliation across universities (enforced in application logic).
- `university_career_services`: id, university_id (FK universities, cascade), created_by_user_id (nullable FK users, set null), title, service_type (`workshop|advising|resource|event`), description, url, location, scheduled_at (nullable), is_published (default true), created_at, updated_at. Indexed on `university_id` and `is_published`.
- `campus_programs`: id, university_id (FK universities, cascade), created_by_user_id (nullable FK users, set null), company_id (nullable FK companies, set null), title, description, program_type (`career_fair|recruitment_drive|hackathon|mentorship|workshop|other`), starts_at, ends_at (nullable), location, mode, capacity (nullable), skills (JSON), status (`draft|published|closed|archived`), created_at, updated_at. Indexed on `university_id`, `company_id` and `status`.
- `campus_program_registrations`: id, program_id (FK campus_programs, cascade), user_id (FK users, cascade), status (`registered|cancelled`), created_at, updated_at. Unique constraint `uq_campus_program_registration` on (`program_id`, `user_id`); indexed on `program_id`, `user_id` and `status`. Cancelling flips the row to `cancelled` and re-registering re-activates it.

Existing table changes:
- `internships.university_id` — nullable FK to `universities.id` with `ON DELETE SET NULL` (named `fk_internships_university_id`), indexed as `ix_internships_university_id`.
- `internships.visibility` — non-null string default `public`; campus listings use `university_only`. Existing rows remain public.

`upgrade()` guards table/column/index creation. On SQLite, adding the FK-bound `university_id` uses `batch_alter_table` with an explicitly named FK, and `downgrade()` similarly rebuilds `internships` in batch mode to drop `university_id` and `visibility`; non-SQLite dialects use direct `ALTER TABLE`. `downgrade()` drops the five Phase 11 tables in dependency order (`campus_program_registrations`, `campus_programs`, `university_career_services`, `university_student_verifications`, `universities`). Migration `0009` was verified on SQLite and on PostgreSQL 16 (upgrade to head, downgrade to `0008`/`0009` as part of the Phase 12 cycle, and re-upgrade). See `docs/PHASE_11_UNIVERSITY_CAMPUS_INTEGRATION.md`.

## Phase 12 communication and automation tables

Migration `0010_communication_automation` (revises `0009_university_campus_integration`) adds:

- `notification_preferences`: id, user_id (unique FK users, cascade), email_enabled (default true), whatsapp_enabled (default false), whatsapp_number (default `""`; normalized `+digits`), whatsapp_opted_in_at (nullable), application_updates / interview_reminders / recruiter_messages (default true), created_at, updated_at. One row per user, created lazily. Indexed uniquely on `user_id`.
- `notification_deliveries`: id, notification_id (FK notifications, cascade), channel (`email|whatsapp`), status (`queued|sent|logged|failed|skipped`, default `queued`), attempts (default 0), provider_message_id, last_error, sent_at (nullable), created_at, updated_at. Unique constraint `uq_notification_delivery_channel` on (`notification_id`, `channel`); indexed on `notification_id`, `channel` and `status`.
- `message_threads`: id, application_id (unique FK applications, cascade), internship_id (FK internships, cascade), company_id (nullable FK companies, set null), recruiter_user_id (FK users, cascade), student_user_id (FK users, cascade), subject, status (`open|closed`, default `open`), last_message_at (nullable), created_at, updated_at. Unique index `ix_message_threads_application_id`; indexed on `internship_id`, `company_id`, `recruiter_user_id`, `student_user_id`, `status` and `last_message_at`.
- `messages`: id, thread_id (FK message_threads, cascade), sender_user_id (FK users, cascade), sender_role (`student|recruiter`), body, read_at (nullable), created_at. Indexed on `thread_id`, `sender_user_id`, `read_at` and `created_at`.
- `automation_runs`: id, run_type (default `scheduled_sweep`; `all|interview_reminders|application_reminders|scheduled_sweep`), triggered_by_user_id (nullable FK users, set null), scanned, sent, skipped, details (JSON: `ran_at`, reminder windows, per-sweep counts), created_at. Indexed on `run_type`, `triggered_by_user_id` and `created_at`.

Existing table changes:
- `notifications.read_at` (nullable DateTime, indexed) — unread when null; existing rows are unread.
- `notifications.action_url` (String(500), not null, default `""`).
- `notifications.category` (String(40), not null, default `general`, indexed) — `application|interview|messages|verification|assessment|campus|general`.
- `notifications.dedupe_key` (String(200), nullable, unique index `ix_notifications_dedupe_key`) — automation/call idempotency.
- `subscription_plans.entitlements` for `free`, `plus` and `pro` rows are merged with `recruiter_messages_per_month` (20/150/500) and `whatsapp_notifications_per_month` (5/60/300).

`upgrade()` guards table/column/index creation and uses SQLite `batch_alter_table` for the four notification columns (direct `ALTER TABLE` elsewhere). `downgrade()` drops `automation_runs`, `messages`, `message_threads`, `notification_deliveries`, `notification_preferences`, the three new notification indexes and the four new notification columns (batch mode on SQLite); plan-entitlement backfill is not reversed. Verified on SQLite and PostgreSQL 16 with a fresh `upgrade head` → `downgrade 0009_university_campus_integration` → `upgrade head` cycle. On PostgreSQL, `alembic/env.py` widens `alembic_version.version_num` to `VARCHAR(128)` in an explicitly committed transaction before running migrations. See `docs/PHASE_12_COMMUNICATION_AUTOMATION.md`.
