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
Email verification, password reset, refresh-token rotation, learning-resource management, source connector administration, company evidence moderation and payment webhooks are planned for subsequent iterations.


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
