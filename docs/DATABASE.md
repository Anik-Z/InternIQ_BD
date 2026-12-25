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

## Planned tables for the next schema iteration
- roles and user_roles (replace the initial single role field)
- skills, student_skills, internship_skills
- career_categories and student_interests
- sources, company_sources, internship_sources
- company_evidence and recruitment_stages
- candidate_experiences and moderation_events
- learning_resources and roadmap_resources
- question_bank, assessments, assessment_questions and assessment_attempts
- notifications, audit_logs and payment_transactions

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
